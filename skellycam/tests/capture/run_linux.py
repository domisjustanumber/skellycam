"""The Linux part of the runs on the real cameras: the functions of `INTERFACE` of `run_platform.py`, which tells what each one gives.

The facts come from sysfs, `/proc`, the journal and the V4L2 source of the product. Nothing here opens a camera.
"""

import contextlib
import errno
import json
import os
import re
import struct
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from skellycam.core.camera.capture.v4l2 import detect
from skellycam.core.camera.capture.v4l2.abi import BUF_FLAG_ERROR
from skellycam.core.camera.capture.v4l2.source import CLOSE_TRIES_S, _streaming_interfaces
from skellycam.core.device_detection.usb_bandwidth import alternate_reservations
from skellycam.tests.capture.camera_guard import guard, port_and_id  # noqa: F401 - `port_and_id` is of `INTERFACE`
from skellycam.tests.capture.run_platform import FLAGGED, LINUX_MEASURES, PAIR, REFUSED, RESTARTED, ClockRows, Refused

NOT_MEASURED: dict[str, str] = {}
STEP_MODULE = "skellycam.core.camera.capture.v4l2.source"  # P0 tries to import it
MEASURES = LINUX_MEASURES
KERNEL_LINE = re.compile(r"not enough (bandwidth|host controller resources)", re.IGNORECASE)
NEAR_A_TRIP_C = 5.0  # another thermal zone this near its critical trip is hot too: there the computer turns itself off


# ----- the cameras: sysfs only -----

def real_system():
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    return V4L2System()


def guarded_app(monkeypatch, system, allowed: dict):
    from skellycam.tests.capture.capture_hardware import HardwareApp

    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    app = HardwareApp(monkeypatch)
    guard(monkeypatch, app, system, allowed)
    return app


def scan(system) -> list:
    return detect.scan(system, probe=False).cameras


def product_text(camera) -> str:
    """The name in sysfs. The driver can give a name two times: `DCXIN Camera: DCXIN Camera`."""
    return camera.name.split(":")[0].strip()


def speed_of(system, camera) -> float:
    return float(system.read_text(f"{camera.usb_dir}/speed") or 0)


def alt_paths(system, camera) -> list[str]:
    """`bAlternateSetting` of each VideoStreaming interface."""
    return [f"{path}/bAlternateSetting" for path in _streaming_interfaces(system, camera.usb_dir)]


def usb_facts(system, camera, name: str) -> dict:
    paths = alt_paths(system, camera)
    if len(paths) != 1:
        raise Refused(f"{name} has {len(paths)} VideoStreaming interfaces")
    return dict(alt_path=paths[0], reserved=reserved_mbit_s(system, camera.usb_dir, paths[0], name))


def _read_bytes(system, path: str) -> bytes:
    return system.read_bytes(path) if hasattr(system, "read_bytes") else Path(path).read_bytes()


def reserved_mbit_s(system, usb_dir: str, alt_path: str, name: str) -> dict:
    """{alternate setting: Mbit/s} of the VideoStreaming interface, with the parser of the product."""
    configuration, interface = map(int, os.path.dirname(alt_path).rpartition(":")[2].split("."))
    try:
        settings = alternate_reservations(_read_bytes(system, f"{usb_dir}/descriptors"),
                                          float(system.read_text(f"{usb_dir}/speed")), configuration)[interface]
    except (OSError, ValueError, KeyError, IndexError, struct.error) as error:
        raise Refused(f"the USB descriptors of {name} cannot be read: {type(error).__name__}") from None
    return {alt: round(bits / 1e6, 1) for alt, bits in settings.items()}


def usb_setting(system, alt_path: str) -> str | None:
    return system.read_text(alt_path)


def refuse_when_in_use(system, found, proc: str = "/proc") -> None:
    """`Refused` when a camera of the test, or another camera at USB 2 speed behind the hub, has an alternate setting that
    is not 0, or when a program of this user has a node of a camera of the test open. The open files of another user
    cannot be read; the alternate setting still shows a stream."""
    settings = {f"{camera.label} at {camera.port}": [camera.alt_path] for camera in found.cameras}
    settings |= {f"the held camera at {port}": paths for port, paths in found.neighbours.items()}
    for name, paths in settings.items():
        for path in paths:
            if (setting := system.read_text(path)) != "0":
                raise Refused(f"{name} has the alternate setting {setting}: it streams, or it keeps a reservation")
    nodes = {node: camera for camera in found.cameras for node in (camera.path, camera.meta_path) if node}
    for link in Path(proc).glob("[0-9]*/fd/*"):
        with contextlib.suppress(OSError):
            camera = nodes.get(os.readlink(link))
            if camera is not None:
                program = (link.parent.parent / "comm").read_text().strip()
                raise Refused(f"the program {program} has {camera.label} at {camera.port} open")


def refused_for_bandwidth(code, native_code, others_stream) -> bool:
    """The code `usb-bandwidth` has more than one `errno`. Only `ENOSPC` is a refusal for bandwidth."""
    return code == "usb-bandwidth" and native_code == errno.ENOSPC


def close_tries(t_close_ms) -> int:
    return sum(t_close_ms >= at * 1000 for at in CLOSE_TRIES_S)


# ----- the kernel -----

def system_version(system) -> str:
    return ".".join(system.kernel_release().split(".")[:2])


def system_lines(since_s: float, about: re.Pattern = KERNEL_LINE) -> list | str:
    """The lines of the kernel about USB bandwidth, or `about`, since a time (`time.time()`), or why they cannot be read. The JSON
    form of the journal has the text apart from the host name."""
    try:
        done = subprocess.run(["journalctl", "-k", "-o", "json", "--no-pager", "--since", f"@{since_s:.3f}"],
                              capture_output=True, text=True, timeout=20)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return f"the journal cannot be read: {type(error).__name__}"
    if done.returncode:
        return f"the journal cannot be read: exit code {done.returncode}"
    return parse_kernel_lines(done.stdout, about)


def parse_kernel_lines(text: str, about: re.Pattern = KERNEL_LINE) -> list:
    found, damaged = [], 0
    for line in text.splitlines():
        try:
            entry = json.loads(line)
            message = entry.get("MESSAGE")
            if isinstance(message, str) and about.search(message):
                at = datetime.fromtimestamp(int(entry["__REALTIME_TIMESTAMP"]) / 1e6, timezone.utc)
                found.append([at.isoformat(timespec="milliseconds"), message])
        except (ValueError, KeyError, TypeError, AttributeError):
            damaged += 1
    return found + ([f"{damaged} lines of the journal cannot be read"] if damaged else [])


# ----- the heat, the memory and the disk -----

def package_temperature(root: str = "/sys/class/thermal") -> float | None:
    for zone in Path(root).glob("thermal_zone*"):
        with contextlib.suppress(OSError, ValueError):
            if (zone / "type").read_text().strip() == "x86_pkg_temp":
                return int((zone / "temp").read_text()) / 1000
    return None


def zones_near_a_trip(root: str = "/sys/class/thermal") -> list[str]:
    """Each thermal zone, for example a sensor of the board, that is within `NEAR_A_TRIP_C` of its critical trip."""
    found = []
    for trip in sorted(Path(root).glob("thermal_zone*/trip_point_*_type")):
        with contextlib.suppress(OSError, ValueError):
            if trip.read_text().strip() == "critical":
                limit = int(trip.with_name(trip.name.replace("_type", "_temp")).read_text()) / 1000
                now = int((trip.parent / "temp").read_text()) / 1000
                if 0 < limit <= now + NEAR_A_TRIP_C:
                    found.append(f"the zone {(trip.parent / 'type').read_text().strip()} at {now:g} C (critical at {limit:g} C)")
    return found


def no_heat_stop() -> str | None:
    return "sysfs does not give the temperature of the processor" if package_temperature() is None else None


def on_ac_power(root: str = "/sys/class/power_supply") -> bool | None:
    found = []
    for path in Path(root).glob("*/online"):
        with contextlib.suppress(OSError):
            found.append(path.read_text().strip() != "0")
    return any(found) if found else None


@contextlib.contextmanager
def stay_awake(screen_on: bool = True):
    """`systemd-inhibit` holds the lock while its command runs, and `cat` runs until its input closes. The lock `idle` can keep the screen on in
    some desktops, so it is not there when the screen may go off. The lock `sleep` also holds against a sleep that the desktop asks for."""
    try:
        holder = subprocess.Popen(["systemd-inhibit", f"--what={'idle:' if screen_on else ''}sleep", "--who=skellycam", "--why=a test of the cameras", "cat"],
                                  stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    except OSError as error:
        raise Refused(f"nothing can keep the computer awake: {type(error).__name__}") from None
    try:
        with contextlib.suppress(subprocess.TimeoutExpired):
            holder.wait(0.5)
            raise Refused(f"systemd-inhibit ended with the code {holder.returncode}, so nothing keeps the computer awake")
        yield
    finally:
        holder.stdin.close()
        holder.wait(10)


def screen_on(root: str | Path = "/") -> bool | None:
    """The state that the kernel holds for each connector. With no connector, or with one that cannot be read, it is not known."""
    try:
        states = [path.read_text().strip() for path in Path(root).glob("sys/class/drm/*/dpms")]
    except OSError:
        return None
    return "On" in states if states else None


TELLS_SCREEN_TIME = False  # each desktop has its own setting


def screen_off_after() -> int | None:
    """Each desktop has its own setting for it, and this suite reads none of them."""
    return None


def memory_mb(names: dict, skip=()) -> dict:
    """{the name of a process: its part of the memory in MB} of this process and its children. Shared memory counts in parts."""
    import psutil

    found = {}
    for process in [psutil.Process(), *psutil.Process().children(recursive=True)]:
        if process.pid in skip:
            continue
        with contextlib.suppress(OSError, psutil.Error, StopIteration):
            text = Path(f"/proc/{process.pid}/smaps_rollup").read_text()
            kb = next(int(line.split()[1]) for line in text.splitlines() if line.startswith("Pss:"))
            name = "main" if process.pid == os.getpid() else names.get(process.pid, "other")
            found[name] = round(found.get(name, 0) + kb / 1024, 1)
    return found


def file_system(place: Path, mounts: str | None = None) -> str | None:
    """The type of the file system of a path: the longest mount point above it, and the last mount on that point."""
    best, kind = -1, None
    try:
        lines = Path(mounts or "/proc/self/mounts").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        _, point, found, *_ = line.split(" ")
        point = re.sub(r"\\([0-7]{3})", lambda code: chr(int(code[1], 8)), point)
        if place.is_relative_to(point) and len(point) >= best:
            best, kind = len(point), found
    return kind


def memory_folder() -> str:
    return "/dev/shm"


def lock(file) -> None:
    """The system frees the lock also when this process ends by force."""
    import fcntl

    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def sync_all(folder: Path) -> None:
    """Put each file and each folder below `folder` on the disk."""
    for path in [*Path(folder).rglob("*"), Path(folder), Path(folder).parent]:
        handle = os.open(path, os.O_RDONLY)
        try:
            os.fsync(handle)
        finally:
            os.close(handle)


class SystemLook:
    """The values of `COLUMNS`, from files of the kernel only. The counters count from the start of the computer."""

    def __init__(self, folder: Path, root: str = "/"):
        self.root = Path(root)
        device = os.stat(folder).st_dev
        place = Path(os.path.realpath(self.root / f"sys/dev/block/{os.major(device)}:{os.minor(device)}"))
        self.disk = place.parent.name if (place / "partition").exists() else place.name  # only a whole disk counts its flushes

    def _lines(self, name: str) -> list[list[str]]:
        return [line.split() for line in (self.root / "proc" / name).read_text().splitlines()]

    def row(self, celsius) -> list:
        now = time.monotonic_ns()
        disk = next(([int(value) for value in line[3:]] for line in self._lines("diskstats") if line[2] == self.disk), None)
        memory = {line[0]: int(line[1]) / 1000 for line in self._lines("meminfo") if line[0] in ("Dirty:", "Writeback:")}
        interrupts = sum(int(value) for line in self._lines("interrupts") if line and line[-1].startswith("xhci") for value in line[1:] if value.isdigit())
        busy = next(line for line in self._lines("stat") if line[0] == "cpu")[1:9]  # user, nice, system, idle, iowait, irq, softirq, steal
        busy_s = sum(int(value) for index, value in enumerate(busy) if index not in (3, 4)) / os.sysconf("SC_CLK_TCK")
        freed_and_swapped = (sum(int(line[1]) for line in self._lines("vmstat") if line[0] in names) * os.sysconf("SC_PAGE_SIZE") / 1e6
                              for names in (("pgsteal_kswapd", "pgsteal_direct"), ("pswpout",), ("pswpin",)))
        counts = [None] * 5 if disk is None else [disk[6] * 512 / 1e6, disk[2] * 512 / 1e6, disk[4], disk[15] if len(disk) > 15 else None, disk[8]]
        return [now, *counts, interrupts, memory.get("Dirty:"), memory.get("Writeback:"), celsius, screen_on(self.root), busy_s, *freed_and_swapped]


# ----- the clock data, in the camera process -----

class ClockData(ClockRows):
    """What the clock model of one open gets, for each buffer. The capture thread packs one row, and a `RowFile` writes. The
    product parses the metadata; this reads the result. In the kind `driver`, the product reads no metadata, so there is no PTS."""

    def __init__(self, source, path: Path):
        super().__init__(path)
        self.source, self.hooked, self.parts, self.pair = source, None, {}, None
        self._on_buffer, self._read_meta = source._on_buffer, source._read_meta
        source._on_buffer, source._read_meta = self.on_buffer, self.read_meta

    def _hook(self) -> None:
        """The stamps are new at each open."""
        stamps = self.source._stamps
        if self.hooked is stamps:
            return
        self.hooked, model = stamps, stamps.model
        add_meta, add = stamps.add_meta, model.add

        def meta_seen(sequence, data, flagged=False):
            add_meta(sequence, data, flagged)
            if sequence in stamps._parts:
                self.parts[sequence] = stamps._parts[sequence][0].pts
                while len(self.parts) > 64:
                    del self.parts[next(iter(self.parts))]

        def pair_seen(stc, ns):
            refused = model.rejected
            add(stc, ns)
            self.pair = stc, ns, PAIR | (REFUSED if model.rejected != refused else 0) | (RESTARTED if len(model.pairs) <= 1 else 0)
        stamps.add_meta, model.add = meta_seen, pair_seen

    def read_meta(self, meta_handle) -> None:
        self._hook()
        self._read_meta(meta_handle)

    def on_buffer(self, video, meta_handle, buffer, arrival_ns: int) -> None:
        self._hook()
        self.pair = None
        self._on_buffer(video, meta_handle, buffer, arrival_ns)
        began = time.perf_counter_ns()
        stc, ns, bits = self.pair or (-1, -1, 0)
        bits |= FLAGGED if buffer.flags & BUF_FLAG_ERROR else 0
        pts = self.parts.pop(buffer.sequence, None)
        self.add(began, buffer.sequence, arrival_ns, buffer.timestamp.tv_sec * 1_000_000_000 + buffer.timestamp.tv_usec * 1000,
                 -1 if pts is None else pts, stc, ns, bits)

"""The steps of the hub test T-UNX-142 (specs/unix-capture.md 6.3): the cameras at USB 2 speed behind one hub, each at
1280x720 and 30 fps in manual exposure.

`test_v4l2_hub.py` runs each part on the V4L2 fake (the dry part) and, with `SKELLYCAM_HARDWARE=1`, on the real cameras.
Nothing here opens a camera itself: the app does, after `find_set` took the cameras of the hub from sysfs. `guard` of
`camera_guard.py` lets only the cameras of the set pass at each open.

Each line of the results and of the log is on the disk before the run goes on, because the laptop of the measurements
stopped two times with no message. A camera has a letter and its model, for example `b-OV9281`: no serial and no
`camera_id`. Two cameras can have one USB id and one serial text, so the letters follow the USB ports.
"""

import contextlib
import errno
import json
import multiprocessing
import os
import re
import signal
import struct
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial
from itertools import permutations
from multiprocessing.connection import wait
from pathlib import Path

from skellycam.core.camera.capture import source as capture_source
from skellycam.core.camera.capture.failure_codes import CUT_CODES, WEDGE_CODES
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.core.camera.capture.v4l2.source import CLOSE_TRIES_S, _streaming_interfaces
from skellycam.core.device_detection.usb_bandwidth import alternate_reservations
from skellycam.tests.capture.camera_guard import EXCLUDED, MODELS, Refused, held_by_name, port_and_id
from skellycam.tests.capture.capture_hardware import first_read_ran

TEST = "T-UNX-142"
HARDWARE_TESTS = ("test_t_unx_142_the_hub_run", "test_t_unx_160_the_corrupt_run", "test_t_unx_170_the_night",
                  "test_t_unx_220_the_second_camera", "test_t_unx_221_the_fast_run")
LEAST, MOST = 2, 6  # cameras of a set; the parts C and D need 3
WIDTH, HEIGHT, RATE = 1280, 720, 30.0
END_STATES = ("ready", "too_slow", "failed", "dead")
# part -> its rounds. A1 to A6: one camera of the set each. C1 to C6: the orders of `orders`
PARTS = {**{f"A{n}": 3 for n in range(1, MOST + 1)}, "B1": 5, "B2": 5, **{f"C{n}": 2 for n in range(1, 7)}, "D1": 2, "D2": 2,
         "E1": 3, "F1": 5}
LOOK_S = {"F1": 6.0}  # each other part: 3 s
LOG_ROWS = 256  # of `frame_log`, 8 s at 30 fps; the dict of the diagnostics must stay under 32 KiB (T-UNX-142 measures it)
AROUND = 3  # the rows on each side of a damaged or early buffer
FRAME_KEYS = ("frames", "error_flag_frames", "sequence_gaps", "sequence_lost", "first_frames_dropped", "meta_flagged")
KERNEL_LINE = re.compile(r"not enough (bandwidth|host controller resources)", re.IGNORECASE)


class EndedByPerson(KeyboardInterrupt):
    """Ctrl-C or SIGTERM, and each camera then closed in a normal way: the next part can start."""


class Stopped(Exception):
    """A camera or the app did what the test does not allow. The run opens no camera after it."""


@dataclass(frozen=True)
class HubCamera:
    label: str
    camera_id: str
    usb_id: str
    port: str  # for example `1-2.4`
    usb3: bool  # behind the USB 3 half of the hub: it uses none of the USB 2 bandwidth
    path: str  # the capture node
    meta_path: str | None
    alt_path: str  # `bAlternateSetting` of the VideoStreaming interface
    reserved: dict  # alternate setting -> the Mbit/s that it reserves


@dataclass(frozen=True)
class HubSet:
    hub: str  # the port of the USB 2 half of the hub
    cameras: list[HubCamera]  # of the test; the USB 3 cameras come last
    neighbours: dict  # port -> the path of `bAlternateSetting` of each other camera at USB 2 speed behind the hub

    @property
    def allowed(self) -> dict:
        """port -> USB id: what the app can open."""
        return {camera.port: camera.usb_id for camera in self.cameras}

    @property
    def count(self) -> int:
        return sum(not camera.usb3 for camera in self.cameras)


def orders(count: int) -> list[tuple]:
    """The orders of C1 to C6. Three cameras: all six. More: the rotations, forward then backward, so that with four
    cameras each one is the first and the last at least one time."""
    if count == 3:
        return list(permutations(range(3)))
    forward = [tuple((first + step) % count for step in range(count)) for first in range(count)]
    return (forward + [order[::-1] for order in forward])[:6]


def not_for(part: str, count: int) -> str | None:
    """Why a set of `count` USB 2 cameras does not run this part, or None."""
    if part[0] == "A" and int(part[1]) > count:
        return f"the hub has {count} cameras of the test, and {part} is for camera {part[1]}"
    if part[0] in "CD" and count < 3:
        return f"{part} needs 3 cameras at USB 2 speed behind the hub, and it has {count}: only A, B, E1 and F1 run"
    return None


# ----- before the first open: no camera is touched -----

def one_part(items) -> None:
    """`Refused` when this pytest call has more than one part. After a stop, only a new call may start a part."""
    parts = [item.name for item in items if getattr(item, "originalname", None) in HARDWARE_TESTS]
    if len(parts) > 1:
        raise Refused(f"one pytest call runs one part, and this one has {len(parts)}: {', '.join(parts)}")


def files_of_the_run(environ, mounts: str = "/proc/self/mounts") -> "Files":
    """The results and the log that the environment names. `Refused` when they are not on a disk, because a freeze of the
    computer then loses them, or when they are inside a git repository."""
    results = environ.get("SKELLYCAM_HARDWARE_RESULTS")
    if not results:
        raise Refused("SKELLYCAM_HARDWARE_RESULTS is not set: give a file on a disk, outside the repository")
    log = environ.get("SKELLYCAM_HARDWARE_LOG") or f"{results}.log"
    if Path(results).resolve() == Path(log).resolve():
        raise Refused("the results and the log are one file")
    for what, path in (("results", results), ("log", log)):
        place = Path(path).resolve()
        if any((folder / ".git").exists() for folder in place.parents):
            raise Refused(f"the {what} would be inside a git repository")
        kind = _file_system(place, mounts)
        if kind in (None, "tmpfs", "ramfs"):
            raise Refused(f"the {what} would be on the file system {kind or '(unknown)'}: a freeze loses it")
    return Files(Path(results), Path(log))


def only_run(files: "Files"):
    """A lock on the results file, for the whole part (`with only_run(files):`). `Refused` when another run holds it. The
    system frees it also when this process ends by force."""
    import fcntl

    file = files.results.open("ab")
    try:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        file.close()
        raise Refused("another run uses this results file") from None
    return file


def _file_system(place: Path, mounts: str) -> str | None:
    """The type of the file system of a path: the longest mount point above it, and the last mount on that point."""
    best, kind = -1, None
    try:
        lines = Path(mounts).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        _, point, found, *_ = line.split(" ")
        point = re.sub(r"\\([0-7]{3})", lambda code: chr(int(code[1], 8)), point)
        if place.is_relative_to(point) and len(point) >= best:
            best, kind = len(point), found
    return kind


def refuse_after_a_stop(results: Path, test: str = TEST, beside: str | None = None) -> None:
    """`Refused` when a part in the results stopped, and no line of a person clears it: a line `stopped`, a part with no
    `end` line (a freeze, a kill), or a damaged line. The docstring of `test_v4l2_hub.py` tells how to clear it. `beside`: the part
    that another process can run at this time."""
    if not results.exists():
        return
    why = running = None
    for number, line in enumerate(results.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
            kind, ours = entry.get("kind"), entry.get("test") == test
        except (ValueError, AttributeError):
            why = f"line {number} is damaged: the run that wrote it did not end"
            continue
        if kind == "cleared":
            why = running = None
        elif ours and kind == "cameras":
            running = entry.get("part")
        elif ours and kind == "stopped":
            why = f"part {entry.get('part')} stopped: {entry.get('reason')}"
        elif ours and kind == "end":
            running = None
    running = None if running == beside else running
    if why or running:
        raise Refused(f"{why or f'part {running} has no end line: it did not end'}. Look at the cameras, then clear it "
                      f"(see the docstring of test_v4l2_hub.py)")


def _read_bytes(system, path: str) -> bytes:
    return system.read_bytes(path) if hasattr(system, "read_bytes") else Path(path).read_bytes()


def _hubs_of(port: str) -> list[str]:
    """The hubs above a port, from the port of the computer on: `1-2.1.3` has `1-2` and `1-2.1`; `1-2` has none."""
    parts = port.split(".")
    return [".".join(parts[:count]) for count in range(1, len(parts))]


def _other_half(system, hub: str) -> str | None:
    """The port of the USB 3 half of a hub from its USB 2 half, and the reverse. None: sysfs does not tell it."""
    half = f"{system.sys_root}/bus/usb/devices/{hub}/port/peer/device"
    return os.path.basename(system.realpath(half)) if system.exists(half) else None


def find_set(system, hub: str | None = None, usb3: bool = False, held_names=(), usb3_alone: bool = False) -> HubSet:
    """The cameras at speed 480 behind one hub: `hub` (its port), or the hub on a port of the computer with the most of
    them. `usb3` adds the cameras behind the USB 3 half of the same hub. `usb3_alone` too: the run opens only these, so the
    set can have fewer cameras at speed 480, and the hub is one with a camera at USB 3 speed. A camera of `EXCLUDED`, and a
    camera that `held_names` holds, is never in the set. It reads sysfs and opens no node. Raises `Refused`."""
    found, cameras = [], detect.scan(system, probe=False).cameras
    by_name = held_by_name(cameras, held_names)  # found: (port, USB id, at USB 2 speed, at USB 3 speed, held, the camera)
    for camera in cameras:
        port, usb_id = port_and_id(camera)
        if not port:
            continue
        speed = system.read_text(f"{camera.usb_dir}/speed") or "0"
        held = camera.path in by_name or usb_id in EXCLUDED
        found.append((port, usb_id, speed == "480", float(speed) >= 5000, held, camera))
    found.sort(key=lambda item: [int(number) for number in re.split(r"[-.]", item[0])])
    behind = {}  # hub -> its cameras of the test at USB 2 speed
    for item in found:
        for above in _hubs_of(item[0]):
            if item[2] and not item[4]:
                behind.setdefault(above, []).append(item)
    if hub is None:
        roots = {above: items for above, items in behind.items() if "." not in above}
        if usb3_alone:
            halves = {_other_half(system, _hubs_of(item[0])[0]) for item in found
                      if item[3] and not item[4] and _hubs_of(item[0])} - {None}
            if not halves:
                raise Refused("no camera of the test is behind the USB 3 half of a hub")
            roots = {half: roots.get(half, []) for half in sorted(halves)}
        hub = max(roots, key=lambda above: len(roots[above]), default=None)
    chosen = list(behind.get(hub, ()))
    neighbours = {item[0]: _alt_paths(system, item[5]) for item in found
                  if item[2] and hub in _hubs_of(item[0]) and item not in chosen}
    if not usb3_alone and not LEAST <= len(chosen) <= MOST:
        seen = ", ".join(f"{MODELS.get(usb_id) or EXCLUDED.get(usb_id, usb_id)} at {port} (USB {2 if slow else 3 if fast else 1}"
                         f"{', held' if held else ''})" for port, usb_id, slow, fast, held, _ in found)
        raise Refused(f"{LEAST} to {MOST} cameras at speed 480 behind one hub are needed; the hub {hub or '(none)'} has "
                      f"{len(chosen)}. Found: {seen or 'no camera'}")
    if usb3 or usb3_alone:
        half = _other_half(system, hub)
        if half is None:
            raise Refused(f"sysfs does not tell the USB 3 half of the hub {hub}")
        fast = [item for item in found if item[3] and half in _hubs_of(item[0]) and not item[4]]
        if not fast:
            raise Refused(f"no camera of the test is behind the USB 3 half {half} of the hub {hub}")
        chosen += fast
    cameras = []
    for letter, (port, usb_id, slow, _, _, camera) in zip("abcdefghijklmnop", chosen):
        if usb_id not in MODELS:
            raise Refused(f"the camera {usb_id} at {port} is not a known model: add it to MODELS or hold it by its name")
        paths = _alt_paths(system, camera)
        label = f"{letter}-{MODELS[usb_id]}"
        if len(paths) != 1:
            raise Refused(f"{label} at {port} has {len(paths)} VideoStreaming interfaces")
        cameras.append(HubCamera(label=label, camera_id=camera.camera_id, usb_id=usb_id, port=port, usb3=not slow,
                                 path=camera.path, meta_path=camera.meta_path, alt_path=paths[0],
                                 reserved=_reserved_mbit_s(system, camera.usb_dir, paths[0], f"{label} at {port}")))
    return HubSet(hub, cameras, neighbours)


def set_of_part(system, part: str, hub: str | None = None, usb3: bool = False, held_names=()) -> HubSet:
    """The set of `find_set` for one part. B adds the USB 3 cameras of the hub with `usb3`. F has only these: the cameras
    at USB 2 speed are then neighbours that stay closed."""
    if part[0] == "F" and not usb3:
        raise Refused(f"{part} needs SKELLYCAM_HUB_USB3=1: it opens the camera behind the USB 3 half of the hub")
    found = find_set(system, hub, usb3 and part[0] == "B", held_names, usb3_alone=part[0] == "F")
    if part[0] != "F":
        return found
    slow = {camera.port: [camera.alt_path] for camera in found.cameras if not camera.usb3}
    return HubSet(found.hub, [camera for camera in found.cameras if camera.usb3], found.neighbours | slow)


def _reserved_mbit_s(system, usb_dir: str, alt_path: str, name: str) -> dict:
    """{alternate setting: Mbit/s} of the VideoStreaming interface, with the parser of the product."""
    configuration, interface = map(int, os.path.dirname(alt_path).rpartition(":")[2].split("."))
    try:
        settings = alternate_reservations(_read_bytes(system, f"{usb_dir}/descriptors"),
                                          float(system.read_text(f"{usb_dir}/speed")), configuration)[interface]
    except (OSError, ValueError, KeyError, IndexError, struct.error) as error:
        raise Refused(f"the USB descriptors of {name} cannot be read: {type(error).__name__}") from None
    return {alt: round(bits / 1e6, 1) for alt, bits in settings.items()}


def _alt_paths(system, camera) -> list[str]:
    return [f"{path}/bAlternateSetting" for path in _streaming_interfaces(system, camera.usb_dir)]


def refuse_when_in_use(system, found: HubSet, proc: str = "/proc") -> None:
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


# ----- the kernel -----

def kernel_lines(since_s: float, about: re.Pattern = KERNEL_LINE) -> list | str:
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
                found.append([_utc(int(entry["__REALTIME_TIMESTAMP"]) / 1e6), message])
        except (ValueError, KeyError, TypeError, AttributeError):
            damaged += 1
    return found + ([f"{damaged} lines of the journal cannot be read"] if damaged else [])


def _utc(seconds: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if seconds is None else seconds, timezone.utc).isoformat(
        timespec="milliseconds")


# ----- the files and the processes of the run -----

class Files:
    """The results (one JSON object in each line) and the log. Each line is on the disk when the call returns. `names`
    ({`camera_id`: label}) keeps a `camera_id` out of a text that the app made."""

    def __init__(self, results: Path, log: Path | None = None, test: str = TEST):
        self.test = test
        self.results, self.log_path = Path(results), Path(log) if log else Path(f"{results}.log")
        self.names = {}
        self.results.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def named(self, text) -> str:
        return re.sub(r"\b[0-9a-f]{4}\b", lambda found: self.names.get(found[0], found[0]), str(text))

    def _append(self, path: Path, line: str) -> None:
        with path.open("ab+") as file:
            if file.seek(0, os.SEEK_END) and file.seek(-1, os.SEEK_END) is not None and file.read(1) != b"\n":
                line = "\n" + line  # a run that did not end left a part of a line
            file.write((line + "\n").encode())
            file.flush()
            os.fsync(file.fileno())

    def log(self, text: str) -> None:
        self._append(self.log_path, f"{_utc()} {text}")

    def record(self, **data) -> None:
        self._append(self.results, json.dumps(dict(test=self.test, utc=_utc(), **data), default=str))


@contextlib.contextmanager
def closed_at_the_end(app, files):
    """Give the app; at each end, also at a failure, Ctrl-C or SIGTERM, close it and leave no child process. Raises
    `Stopped` when a child still runs."""
    def stop(*_):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)  # `timeout` and `uv` can each send one: a second must not cut the close
        raise KeyboardInterrupt("SIGTERM")

    old = signal.signal(signal.SIGTERM, stop) if threading.current_thread() is threading.main_thread() else None
    try:
        yield app
    finally:
        try:
            files.log("the end: close the app")
            app.close()
        finally:
            ended, left = end_children()
            files.log(files.named(f"the app is closed; child processes ended by force: {', '.join(ended) or 'none'}; "
                                  f"still run: {', '.join(left) or 'none'}"))
            if old is not None:
                signal.signal(signal.SIGTERM, old)
            if left:
                raise Stopped(f"{len(left)} child processes still run after SIGKILL: {', '.join(left)}")


def _runs(child) -> bool:
    """`is_alive()` alone is not enough: on POSIX it stays True for a child whose exit code another call took, for example
    psutil (ADR-HQE5). The sentinel shows the end also then. Its pid can belong to another process: it must get no signal."""
    return child.is_alive() and not wait([child.sentinel], 0)


def end_children() -> tuple[list, list]:
    """End each child process that still runs. Gives the names of those that it ended, and of those that still run."""
    children = [child for child in multiprocessing.active_children() if _runs(child)]
    for end in ("terminate", "kill"):
        running = [child for child in children if _runs(child)]
        for child in running:
            getattr(child, end)()
        for child in running:
            child.join(3.0)
    left = [child.name for child in children if _runs(child)]
    return [child.name for child in children if child.name not in left], left


class Watch:
    """A thread that reads the alternate setting of each camera from sysfs and its state each 5 ms. `events` holds each
    change: (`perf_counter_ns`, label, "alt" or "state", value). The read of sysfs sends no request to a camera."""
    PERIOD_S = 0.005

    def __init__(self, app, system, cameras):
        self.app, self.system, self.cameras = app, system, cameras
        self.events, self.longest_ms, self.period_s = [], 0.0, self.PERIOD_S
        self._last = {}
        self._read()
        self._ended, self._wake = False, threading.Event()
        self._thread = threading.Thread(target=self._run, name="hub watch", daemon=True)
        self._thread.start()

    def _read(self):
        group = self.app.group_or_none()
        for camera in self.cameras:
            alt = self.system.read_text(camera.alt_path)
            status = group.cameras.orchestrator.camera_statuses.get(camera.camera_id) if group is not None else None
            for kind, value in (("alt", int(alt) if alt else None), ("state", status.state if status is not None else None)):
                if self._last.get((camera.label, kind)) != value:
                    self._last[camera.label, kind] = value
                    self.events.append((time.perf_counter_ns(), camera.label, kind, value))

    def _run(self):
        before = time.perf_counter_ns()
        while not self._ended:
            period_s = self.period_s
            self._wake.wait(period_s)
            self._wake.clear()
            with contextlib.suppress(Exception):  # the group closes while this reads it
                self._read()
            now = time.perf_counter_ns()
            if period_s == self.PERIOD_S:
                self.longest_ms = max(self.longest_ms, (now - before) / 1e6)
            before = now

    def pace(self, period_s: float) -> None:
        """Read each `period_s` from now on. A long recording needs few reads."""
        self.period_s = period_s
        self._wake.set()

    def since(self, mark_ns: int, label: str, kind: str) -> list:
        """[(ms after the mark, value)] of each change of one camera."""
        return [((at - mark_ns) / 1e6, value) for at, name, what, value in list(self.events)
                if at >= mark_ns and (name, what) == (label, kind)]

    def alt(self, label: str) -> int | None:
        """None: sysfs does not give it."""
        return self._last[label, "alt"]

    def stop(self):
        self._ended = True
        self._wake.set()
        self._thread.join(5)


# ----- the run -----

def with_long_log(factory, config):
    """A `source_factory` that keeps `LOG_ROWS` rows in `frame_log`. The product keeps 64: a buffer that is damaged in the
    start is then gone before the test reads the log. It changes the camera process only."""
    capture_source.FRAME_LOG_ROWS = LOG_ROWS
    return factory(config)


def run_part(app, system, found: HubSet, files: Files, part: str, on_run=None, kernel=kernel_lines, make=None,
             **options) -> list[str]:
    """Run one part and close the app. Gives its problems. After an error the results have a line `stopped`, written
    before the app closes. The last line of each part is `end`; `refuse_after_a_stop` reads both. `on_run` is for the dry
    part. `make`: the class of the run (default: `HubRun`)."""
    started = time.time()
    files.names = {camera.camera_id: camera.label for camera in found.cameras}
    files.record(part=part, kind="cameras", kernel=".".join(system.kernel_release().split(".")[:2]), hub=found.hub,
                 cameras={camera.label: dict(usb_id=camera.usb_id, port=camera.port, usb3=camera.usb3,
                                             reserved_mbit_s=camera.reserved) for camera in found.cameras})
    app.manager.source_factory = partial(with_long_log, app.manager.source_factory)
    run, reasons = (make or HubRun)(app, system, found.cameras, files, part, **options), []

    def stopped(error):
        if not reasons:  # the first error; an error of the close comes after it
            reasons.append(files.named(f"{type(error).__name__}: {error}"))
            files.record(part=part, kind="ended by a person" if isinstance(error, EndedByPerson) else "stopped",
                         reason=reasons[0])
    try:
        with closed_at_the_end(app, files):
            try:
                if on_run is not None:
                    on_run(run)
                run.detect()
                run.run()
            except BaseException as error:
                stopped(error)
                raise
    except BaseException as error:
        stopped(error)
        raise
    finally:
        try:
            run.after_the_close()
        finally:
            files.record(part=part, kind="end", problems=run.problems + reasons, seconds=round(time.time() - started, 1),
                         usb_alt={camera.label: system.read_text(camera.alt_path) for camera in found.cameras},
                         longest_read_gap_ms=round(run.watch.longest_ms, 1) if run.watch is not None else None,
                         kernel_lines=kernel(started))
    return run.problems


class HubRun:
    """The parts of the test through the app. Each request to the app has a line in the log before it. `rounds`, `look_s`,
    `gap_s` and `free_s` are smaller in the dry part."""

    def __init__(self, app, system, cameras, files, part, *, rounds=None, look_s=None, gap_s=1.0, limit_s=60.0, free_s=5.0):
        self.app, self.system, self.cameras, self.files, self.part = app, system, cameras, files, part
        self.rounds, self.look_s, self.gap_s = rounds or PARTS[part], look_s or LOOK_S.get(part, 3.0), gap_s
        self.limit_s, self.free_s = limit_s, free_s
        self.by_label = {camera.label: camera for camera in cameras}
        self.configs, self.problems, self.errnos, self.watch = {}, [], {}, None
        self.closing = None, set()  # the group that closes, and its cameras that ran
        self.rates = {}  # label -> the rates of the camera at 1280x720

    def detect(self) -> None:
        """The detection of the app. It opens the cameras of the test for their mode lists, and no other camera."""
        from skellycam.core.camera.config.camera_config import CameraConfig
        from skellycam.core.camera.config.image_resolution import ImageResolution
        from skellycam.tests.capture.capture_session import CaptureApp

        self.files.log(f"open: the detection reads the modes of {', '.join(self.by_label)}")
        found = {camera["camera_id"]: camera for camera in CaptureApp.detect(self.app)["cameras"]}
        ours = {camera.camera_id: camera.usb_id for camera in self.cameras}
        opened = [camera["name"] for camera_id, camera in found.items() if camera["modes_read"]
                  and ours.get(camera_id) != f"{camera['vendor_id'] or 0:04x}:{camera['product_id'] or 0:04x}"]
        if opened:
            raise Stopped(f"the detection opened cameras that are not in the test: {opened}")
        for camera in list(self.cameras):
            info = found.get(camera.camera_id)
            if info is None or not any((mode["width"], mode["height"]) == (WIDTH, HEIGHT) and RATE in mode["framerates"]
                                       for mode in info["supported_modes"]):
                self._no_mode(camera, info)
                continue
            self.rates[camera.label] = sorted({rate for mode in info["supported_modes"] for rate in mode["framerates"]
                                               if (mode["width"], mode["height"]) == (WIDTH, HEIGHT)})
            self.configs[camera.label] = CameraConfig(
                camera_id=camera.camera_id, camera_index=info["index"], camera_name=info["name"], framerate=RATE,
                exposure_mode="MANUAL", exposure=-7, resolution=ImageResolution(width=WIDTH, height=HEIGHT))

    def _no_mode(self, camera, info) -> None:
        """`info`: what the detection gave for the camera, or None."""
        raise Stopped(f"{camera.label} has no mode {WIDTH}x{HEIGHT} at {RATE:g} fps")

    def run(self) -> None:
        self.files.log(f"part {self.part}: {self.rounds} rounds")
        step = self._steps()
        self.watch = Watch(self.app, self.system, self.cameras)
        try:
            for number in range(1, self.rounds + 1):
                self.round, self.used = number, set()
                step(self.part, number)
                self._close()
                time.sleep(self.gap_s)
        finally:
            self.watch.stop()

    def after_the_close(self) -> None:
        """After the app closed the cameras, also after an error."""

    def _steps(self):
        """The method that runs one round: `(part, number)`."""
        return getattr(self, f"_part_{self.part[0].lower()}")

    # ----- the parts -----

    def _part_a(self, part, number):
        self._request("alone", [self.cameras[int(part[1]) - 1].label])
        self._look("alone")

    def _part_b(self, part, number):
        self._request("all at once", list(self.by_label))
        self._look("all at once")

    def _part_c(self, part, number):
        order = [self.cameras[index].label for index in orders(len(self.cameras))[int(part[1]) - 1]]
        for count in range(1, len(order) + 1):
            self._request(f"join {count}", order[:count], new=order[count - 1:count], order=order)
            self._look(f"join {count}")

    def _part_d(self, part, number):
        start = self._request("all at once", list(self.by_label))
        refused = [label for label, facts in start.items() if self._refused_by_the_bus(label, facts["code"])]
        running = [label for label, facts in start.items() if facts["state"] in ("ready", "too_slow")]
        if not refused or not running:
            self.files.record(part=part, round=number, kind="note", text="the bus refused no camera: nothing to retry"
                              if not refused else "no camera runs: nothing to unselect")
            return
        retry, stop = refused[0], running[(number - 1) % len(running)]
        if part == "D1":
            self._request("unselect and retry in one request", [retry], new=[retry], retry=[retry], unselect=[stop])
        else:
            self._request("unselect", [], new=[], unselect=[stop])
            self._request("retry", [retry], new=[retry], retry=[retry])
        self._look("after the retry")

    def _part_e(self, part, number):
        self._request("all at once", list(self.by_label))
        self._look("before the close")

    def _part_f(self, part, number):
        self._request("the USB 3 cameras", list(self.by_label))
        self._look("the USB 3 cameras")

    # ----- one request, one look, one close -----

    def _request(self, name, labels, new=None, retry=(), unselect=(), **more) -> dict:
        """One apply request, and the wait for the end state of each camera of `new` (default: `labels`)."""
        new = labels if new is None else new
        configs = [self.configs[label] for label in labels] + [
            self.configs[label].model_copy(update=dict(use_this_camera=False)) for label in unselect]
        self.used |= set(new)
        before = self._counters([label for label in self.used if label not in (*new, *unselect)])
        old = {label: self._diagnostics(label) for label in (*new, *unselect)}
        self.files.log(f"{'open' if new else 'request'}: part {self.part} round {self.round}, {name}: select "
                       f"{', '.join(labels) or 'none'}; retry {', '.join(retry) or 'none'}; unselect "
                       f"{', '.join(unselect) or 'none'}")
        mark = time.perf_counter_ns()
        response = self.app.apply(configs, retry=[self.by_label[label].camera_id for label in retry])
        if response.status_code != 200:
            raise Stopped(f"the apply gave {response.status_code}: {self.files.named(response.text[:300])}")
        for label in new:
            self.app.wait_state(self.by_label[label].camera_id, *END_STATES, timeout=self.limit_s)
        time.sleep(3 * Watch.PERIOD_S)  # the watch sees the last change
        facts = {label: self._start_facts(label, mark, old[label]) for label in new}
        self.errnos.update({label: facts[label]["errno"] for label in new})
        grants = sorted((facts[label]["grant_ms"], label) for label in new if facts[label]["grant_ms"] is not None)
        freed = {label: next((round(ms, 1) for ms, value in self.watch.since(mark, label, "alt") if value == 0), None)
                 for label in unselect}
        # the product keeps no dict of this camera for the close of the group (its config goes), so it is read here
        closed = {label: self._closed_dict(label, old[label]) for label in unselect}
        self.files.record(part=self.part, round=self.round, kind="request", name=name, cameras=facts, unselected_free_ms=freed,
                          unselected={label: _close_facts(data) for label, data in closed.items()},
                          grant_order=[label for _, label in grants], counters_before=before,
                          warnings=[item.get("kind") for item in response.json().get("warnings") or []], **more)
        self._check(new)
        wrong = [_restore_problem(label, data, ran=True) for label, data in closed.items()]
        if any(wrong):
            raise Stopped("; ".join(filter(None, wrong)))
        return facts

    def _closed_dict(self, label, old) -> dict:
        """The dict that an unselected camera sent at its close, from the group that is still open; `{}` when none comes."""
        end = time.monotonic() + 3.0
        while (data := self._diagnostics(label)) is old or data.get("t_close_ms") is None:
            if time.monotonic() > end:
                return {}
            time.sleep(0.02)
        return data

    def _start_facts(self, label, mark, old) -> dict:
        camera = self.by_label[label]
        status = self.app.status(camera.camera_id)
        failure = status.get("failure") or {}
        end = time.monotonic() + 3.0  # the diagnostics of this open come up to 1 s after the state
        while (data := self._diagnostics(label)) is old or not data.get("fail_code" if failure else "t_first_frame_ms"):
            if time.monotonic() > end:
                data = {}
                break
            time.sleep(0.02)
        alts, states = self.watch.since(mark, label, "alt"), self.watch.since(mark, label, "state")
        alt = data.get("usb_alt")
        return dict(
            state=status["state"], code=failure.get("code"), reason=self.files.named(failure.get("reason") or "") or None, errno=data.get("native_code"),
            measured_fps=status.get("measured_fps"), usb_alt=alt, usb_alt_mbit_s=camera.reserved.get(alt),
            grant_ms=next((round(ms, 1) for ms, value in alts if value), None),
            end_state_ms=next((round(ms, 1) for ms, value in reversed(states) if value in END_STATES), None),
            **{key: data.get(key) for key in ("t_open_ms", "t_set_mode_ms", "t_stream_on_ms", "t_first_frame_ms",
                                              *FRAME_KEYS)}, rows=rows_around(data.get("frame_log") or []))

    def _look(self, name) -> None:
        """Let the cameras stream, then record the counters of each camera that runs and the bytes that it sent."""
        time.sleep(self.look_s)
        self.files.record(part=self.part, round=self.round, kind="look", name=name, counters=self._counters(sorted(self.used), rows=True))
        self._check(sorted(self.used))
        for label in sorted(self.used):  # a USB 3 camera uses none of the USB 2 bandwidth: it must not see the others
            if self.by_label[label].usb3:
                state, data = self._state(label), self._diagnostics(label)
                lost = data.get("sequence_gaps"), data.get("sequence_lost")
                if self._code(label) != "rate-high" and (state not in ("ready", "too_slow") or lost != (0, 0)):
                    self.problems.append(f"part {self.part} round {self.round}: the USB 3 camera {label} is {state} with "
                                         f"(sequence_gaps, sequence_lost) {lost}")

    def _counters(self, labels, rows=False) -> dict:
        found = {}
        for label in labels:
            state, data = self._state(label), self._diagnostics(label)
            if state in ("ready", "too_slow"):
                alt = self.watch.alt(label)
                found[label] = dict(
                    state=state, usb_alt=alt, reserved_mbit_s=self.by_label[label].reserved.get(alt),
                    sent_mbit_s=sent_mbit_s((data.get("frame_log") or [])[-64:]),
                    measured_fps=self.app.status(self.by_label[label].camera_id).get("measured_fps"),
                    **{key: data.get(key) for key in FRAME_KEYS},
                    **(dict(rows=rows_around(data.get("frame_log") or [])) if rows else {}))
        return found

    def _close(self) -> None:
        """Close the group, then wait at most `free_s` until each alternate setting is 0: how long that takes is a result.
        The tries of 4.3.10 are counted from the time of the close: a try starts only after its wait. A forced close, a
        restore that failed or did not run (ADR-JHK0 rule 8) or a reservation that stays ends the run."""
        self.files.log(f"close: part {self.part} round {self.round}")
        held = {label: self.watch.alt(label) for label in sorted(self.used)}
        # a camera that failed its rate check gave frames, so its controls were set: its restore must have a result too
        ran = {label for label in held if self._state(label) in ("ready", "too_slow")
               or self._code(label) in ("rate-high", "rate-low")}
        # its dicts are of this round only: a new group starts with none. `manager.diagnostics()` keeps those of earlier groups
        group, mark = self.app.group_or_none(), time.perf_counter_ns()
        if group is not None:
            self.closing = group, ran
        else:  # Ctrl-C came in the close: the app has no group now, and the result of the restore is in the one that closed
            group, ran = self.closing
        response = self.app.client.delete("/skellycam/camera/group/close/all")
        close_s = (time.perf_counter_ns() - mark) / 1e9
        if response.status_code != 200:
            raise Stopped(f"the close gave {response.status_code}: {self.files.named(response.text[:300])}")
        time.sleep(3 * Watch.PERIOD_S)
        at_close = {label: self.watch.alt(label) for label in held}
        end = time.monotonic() + self.free_s
        while any(self.watch.alt(label) != 0 for label in held) and time.monotonic() < end:
            time.sleep(Watch.PERIOD_S)
        facts, wrong = {}, []
        for label, alt in held.items():
            data = group.diagnostics(self.by_label[label].camera_id) if group is not None else {}
            freed = [round(ms, 1) for ms, value in self.watch.since(mark, label, "alt") if value == 0]
            after = self.watch.alt(label)
            facts[label] = dict(usb_alt_before=alt, usb_alt_at_the_close=at_close[label], usb_alt_after=after,
                                free_ms=freed[-1] if freed and after == 0 else None, **_close_facts(data))
            problem = _restore_problem(label, data, ran=label in ran)
            if problem:
                wrong.append(problem)
            if after != 0:
                wrong.append(f"{label} has the alternate setting {after} {self.free_s:g} s after the close")
        # `closed_failures` also holds the cameras that the bus refused
        cut = {label: failure.get("code") for label, (_, failure) in self._memory().items()
               if (failure or {}).get("code") in (*CUT_CODES, *WEDGE_CODES)}
        if cut:
            wrong.append(f"the close ended a camera by force, or a camera hangs: {cut}")
        self.files.record(part=self.part, round=self.round, kind="close", close_s=round(close_s, 2), cameras=facts, cut=cut)
        if wrong:
            raise Stopped("; ".join(wrong))

    def _memory(self) -> dict:
        labels = {camera.camera_id: camera.label for camera in self.cameras}
        return {labels.get(camera_id, "another camera"): entry
                for camera_id, entry in self.app.manager.closed_failures.items()}

    def _state(self, label) -> str | None:
        try:
            return self.app.state(self.by_label[label].camera_id)
        except (KeyError, AssertionError):  # not in the group: unselected
            return None

    def _code(self, label) -> str | None:
        """The code of the failure of a camera of the group."""
        failed = self._state(label) in ("failed", "dead")
        return (self.app.status(self.by_label[label].camera_id).get("failure") or {}).get("code") if failed else None

    def _diagnostics(self, label) -> dict:
        group = self.app.group_or_none()
        return (group.diagnostics(self.by_label[label].camera_id) if group is not None else {}) or {}

    def _refused_by_the_bus(self, label, code) -> bool:
        """The code `usb-bandwidth` has more than one `errno`. Only `ENOSPC` is a refusal for bandwidth."""
        return code == "usb-bandwidth" and self.errnos.get(label) == errno.ENOSPC

    def _check(self, labels) -> None:
        """A refusal of the bus and a low rate are results. Too many frames are a problem of the part: that camera failed
        its rate check and closes in a normal way. Each other failure, and a camera that is dead, ends the run."""
        for label in labels:
            state = self._state(label)
            if state not in ("failed", "dead"):
                continue
            failure = self.app.status(self.by_label[label].camera_id).get("failure") or {}
            code = failure.get("code")
            if (state, code) == ("failed", "rate-high"):
                problem = self.files.named(f"part {self.part} round {self.round}: {label} is failed: {code} "
                                           f"({failure.get('reason')})")
                self.problems += [problem] if problem not in self.problems else []
                continue
            if state == "dead" or not (code == "rate-low" or self._refused_by_the_bus(label, code)):
                raise Stopped(f"{label} is {state}: {code} ({failure.get('reason')}; errno {self.errnos.get(label)})")


def _close_facts(data: dict) -> dict:
    """The keys of a close from the diagnostics of a camera."""
    t_close = data.get("t_close_ms")
    # with no `t_close_ms`, the diagnostics are from before the close, and so is `usb_alt_left`
    return dict(usb_alt_left=data.get("usb_alt_left") if t_close is not None else None, t_close_ms=t_close,
                tries=sum(t_close >= at * 1000 for at in CLOSE_TRIES_S) if t_close is not None else None,
                restore_ok=data.get("restore_ok"), failed_calls=data.get("failed_calls"))


def _restore_problem(label: str, data: dict, ran: bool) -> str | None:
    """ADR-JHK0 rule 8: the restore failed, or it gave no result for a camera that ran or whose controls were read."""
    if data.get("restore_ok") is False:
        return f"the restore of the controls of {label} failed"
    if data.get("restore_ok") is None and (ran or first_read_ran(data)):
        return f"{label} gave no result of the restore of its controls"
    return None


def rows_around(frame_log: list, around: int = AROUND) -> list:
    """The rows of `frame_log` near each damaged buffer (its size is negative) or empty buffer, and near each buffer whose
    time or arrival is less than half a period after the one before it. Two buffers of one frame would show in both. After
    a blocked read, only the arrivals are close together."""
    marked = [at for at, row in enumerate(frame_log)
              if row[4] <= 0 or at and any(row[time_] - frame_log[at - 1][time_] < 0.5e9 / RATE for time_ in (2, 3))]
    near = sorted({at for mark in marked for at in range(mark - around, mark + around + 1) if 0 <= at < len(frame_log)})
    return [list(frame_log[at]) for at in near]


def sent_mbit_s(frame_log: list) -> float | None:
    """The bytes of the last frames in Mbit/s: rows of (number, sequence, raw time, arrival in ns, bytes). A
    frame with the error flag has a negative size."""
    if len(frame_log) < 2 or frame_log[-1][3] <= frame_log[0][3]:
        return None
    sent = sum(abs(row[4]) for row in frame_log[1:])
    return round(sent * 8 / ((frame_log[-1][3] - frame_log[0][3]) / 1e9) / 1e6, 2)


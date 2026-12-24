"""The steps of the night T-UNX-170 (specs/unix-capture.md 6.3): recordings and many starts on the real cameras, with no
person at the computer.

`test_v4l2_night.py` tells how to run it. One step is one command. `CorruptRun` of `hub_corrupt_run.py` starts, watches and
closes the cameras. This module adds the choice of the cameras, the recordings and their checks, the load and the reads of
the USB stick.

    uv run python -m skellycam.tests.capture.night_run <results>.jsonl

prints the summary of a night as Markdown.
"""

import importlib.util
import json
import mmap
import os
import random
import re
import select
import shutil
import statistics
import subprocess
import sys
import threading
import time
import traceback
from collections import Counter
from contextlib import nullcontext, suppress
from dataclasses import dataclass
from functools import partial
from itertools import permutations
from pathlib import Path

from skellycam.core.camera.capture.failure_codes import CUT_CODES, WEDGE_CODES
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.core.camera.capture.v4l2.clock import _signed
from skellycam.tests.capture.camera_guard import EXCLUDED, MODELS, Refused, held_by_name, port_and_id
from skellycam.tests.capture.hub_corrupt_run import (
    MAIN, CorruptRun, lines_of, merged, name_of, paths_of_step, recorded_source)
from skellycam.tests.capture.hub_run import (
    RATE, EndedByPerson, HubCamera, HubSet, Stopped, _alt_paths, _hubs_of, _reserved_mbit_s, refuse_after_a_stop,
    refuse_when_in_use, run_part)
from skellycam.tests.take_recorder import sidecar_check

TEST = "T-UNX-170"
SECOND = "second-AR0234"
KNOWN = {**MODELS, "0bda:5521": "webcam"}  # the hub test does not open the camera in the laptop, and this run does
MB, GB = 1e6, 1e9
MOST_MB_S = 5.0  # of one camera at 1280x720 and 30 fps: 35 Mbit/s is the most that a run measured (ADR-V9AG)
KEEP_GB = 25.0
WINDOW_NS = 200_000_000  # recorder.md 7.8: a `sample_ns` is at most this long before its arrival
TIME_LIMIT_MS = 2.0  # of a camera time near a corrupt image
MEMORY_LIMIT_MB = 100.0
HOT_C, HOT_S = 97.0, 20.0
NEAR_A_TRIP_C = 5.0  # another thermal zone this near its critical trip is hot too: there the computer turns itself off
ARMS = {"alone": 0, "small reads": 4096, "large reads": 65536}  # bytes of one read of the stick each `READ_EACH_S`
READ_EACH_S = 0.002


@dataclass(frozen=True)
class Step:
    text: str
    cameras: str  # "all", or the labels
    seconds: float = 0.0  # of the recording
    buffers: bool = False  # write the lines of the buffers
    no_meta: bool = False
    formats: bool = False  # the checks of skellyspecs read each file as a whole: only for a short recording
    load: bool = False
    memory: bool = False  # the rule of `MEMORY_LIMIT_MB`: a short recording says nothing about it
    blocks: int = 0  # of N5: one start of each arm


STEPS = {
    "N1": Step("a recording of 30 s with each camera that starts", "all", 30.0, formats=True),
    "N2": Step("a recording of 5 min with the two AR0234, one of them on the hub", f"{MAIN} {SECOND}", 300.0, buffers=True),
    "N3": Step("a recording of 30 s of the C922 with no metadata node", "C922", 30.0, no_meta=True, formats=True),
    "N4": Step("a recording of 30 min with each camera that starts", "all", 1800.0, memory=True),
    "N5": Step("120 short starts of the AR0234 on the hub, with and without reads of the USB stick", MAIN, blocks=40),
    "N6": Step("5 starts and a recording of 5 min with the processor fully loaded", "all", 300.0, load=True)}
LOOK_S, STICK_LIMIT_S = 10.0, 42 * 60.0


class StepEnds(Exception):
    """The step cannot go on, and no camera needs help: a problem. The cameras close as always, and the next step can start."""


# ----- before the first open: sysfs only -----

def entries_of(results: Path) -> list[dict]:
    """The lines of the results. A line that a freeze cut is left out: `refuse_after_a_stop` reports it."""
    found = []
    for line in Path(results).read_text(encoding="utf-8", errors="replace").splitlines() if Path(results).exists() else ():
        with suppress(ValueError):
            found.append(json.loads(line))
    return [entry for entry in found if isinstance(entry, dict)]


def out_of_the_night(results: Path) -> dict:
    """{port: why} of each camera that failed in an earlier step and must not open again. A line `cleared` ends it."""
    out = {}
    for entry in entries_of(results):
        if entry.get("kind") == "cleared":
            out = {}
        elif entry.get("kind") == "out for the night":
            out[entry["port"]] = f"{entry['camera']} is out for the night: {entry['code']} in step {entry['part']}"
    return out


def set_of_night(system, step: str, held_names=(), out=None) -> tuple[HubSet, dict]:
    """(the cameras that the step opens, {port: why a camera stays closed}). `out`: of `out_of_the_night`. Raises `Refused`.
    It opens no node."""
    wanted, found, left, cameras = STEPS[step].cameras, [], {}, detect.scan(system, probe=False).cameras
    held = held_by_name(cameras, held_names)
    for camera in cameras:
        port, usb_id = port_and_id(camera)
        if not port:
            continue
        model, paths = KNOWN.get(usb_id), _alt_paths(system, camera)
        name = name_of(camera)
        label = model
        if model == "AR0234":  # two cameras of one model with one serial text: only the name tells them apart
            label = MAIN if name.startswith("DCXIN") else SECOND
        why = (f"{EXCLUDED[usb_id]}: never opened" if usb_id in EXCLUDED else "held" if camera.path in held else
               out[port] if out and port in out else
               f"{usb_id} is not a known model" if model is None else
               f"it has {len(paths)} VideoStreaming interfaces" if len(paths) != 1 else
               "not in this step" if wanted != "all" and label not in wanted.split() else None)
        if why:
            left[port] = why
        else:
            found.append((port, usb_id, label, camera, paths[0]))
    found.sort(key=lambda item: item[0])
    twice, seen, ours = Counter(item[2] for item in found), Counter(), []
    for port, usb_id, label, camera, path in found:
        seen[label] += 1
        name = label if twice[label] == 1 else f"{label}-{seen[label]}"
        ours.append(HubCamera(label=name, camera_id=camera.camera_id, usb_id=usb_id, port=port,
                              usb3=float(system.read_text(f"{camera.usb_dir}/speed") or 0) >= 5000, path=camera.path,
                              meta_path=camera.meta_path, alt_path=path,
                              reserved=_reserved_mbit_s(system, camera.usb_dir, path, f"{name} at {port}")))
    labels = {camera.label: camera for camera in ours}
    missing = [] if wanted == "all" else [label for label in wanted.split() if label not in labels]
    if missing or not ours:
        raise Refused(f"step {step} needs {', '.join(missing) or 'a camera'}. The cameras that stay closed: {left}")
    if MAIN in labels and step in ("N2", "N5") and not (labels[MAIN].usb3 and _hubs_of(labels[MAIN].port)):
        raise Refused(f"step {step} needs {MAIN} at USB 3 speed behind a hub, and it is at {labels[MAIN].port}")
    others = {port_and_id(camera)[0]: _alt_paths(system, camera) for camera in cameras if port_and_id(camera)[0] in left}
    main = labels.get(MAIN)
    return HubSet(_hubs_of(main.port)[0] if main and _hubs_of(main.port) else "none", ours, others), left


def refuse_with_no_room(folder: Path, step: str, cameras: int, free=lambda folder: shutil.disk_usage(folder).free) -> float:
    """The most GB that the step writes. `Refused` when less than `KEEP_GB` would stay free."""
    most = STEPS[step].seconds * cameras * MOST_MB_S * MB / GB
    if free(folder) / GB - most < KEEP_GB:
        raise Refused(f"step {step} can write {most:.0f} GB, and {free(folder) / GB:.0f} GB are free: {KEEP_GB:g} GB must stay")
    return round(most, 1)


def stick_on(hub: str, block: str = "/sys/block", mounts: str = "/proc/self/mounts") -> str:
    """The mount point of the USB stick in the same hub. `Refused` when there is none, or when it can be written to."""
    disks = [disk.name for disk in Path(block).glob("sd*") if f"/{hub}." in f"{os.path.realpath(disk)}"]
    for line in Path(mounts).read_text(encoding="utf-8", errors="replace").splitlines():
        device, point, _, options, *_ = line.split(" ")
        if any(device.startswith(f"/dev/{disk}") for disk in disks):
            if "ro" not in options.split(","):
                raise Refused("the USB stick is not mounted read-only")
            return re.sub(r"\\([0-7]{3})", lambda code: chr(int(code[1], 8)), point)
    raise Refused(f"no mounted USB stick is in the hub {hub}")


def check_step(system, results: Path, step: str, held_names=(), proc: str = "/proc", **options) -> tuple:
    """(the cameras, the facts of the step). `Refused` when the step cannot start. It opens no node."""
    if step not in STEPS:
        raise Refused(f"{step!r} is no step; the steps are {', '.join(STEPS)}")
    refuse_after_a_stop(results, TEST)
    found, left = set_of_night(system, step, held_names, out_of_the_night(results))
    refuse_when_in_use(system, found, proc)
    if STEPS[step].load and package_temperature() is None:
        raise Refused(f"step {step} needs the temperature of the processor, and sysfs does not give it")
    return found, dict(closed_cameras=left, most_gb=refuse_with_no_room(results.parent, step, len(found.cameras), **options))


# ----- the load and the heat -----

def package_temperature(root: str = "/sys/class/thermal") -> float | None:
    for zone in Path(root).glob("thermal_zone*"):
        with suppress(OSError, ValueError):
            if (zone / "type").read_text().strip() == "x86_pkg_temp":
                return int((zone / "temp").read_text()) / 1000
    return None


def zones_near_a_trip(root: str = "/sys/class/thermal") -> list[str]:
    """Each thermal zone, for example a sensor of the board, that is within `NEAR_A_TRIP_C` of its critical trip."""
    found = []
    for trip in sorted(Path(root).glob("thermal_zone*/trip_point_*_type")):
        with suppress(OSError, ValueError):
            if trip.read_text().strip() == "critical":
                limit = int(trip.with_name(trip.name.replace("_type", "_temp")).read_text()) / 1000
                now = int((trip.parent / "temp").read_text()) / 1000
                if 0 < limit <= now + NEAR_A_TRIP_C:
                    found.append(f"the zone {(trip.parent / 'type').read_text().strip()} at {now:g} C (critical at {limit:g} C)")
    return found


class Load:
    """One busy process for each processor, until `end`, until the parent ends, or until the package is at `hot_c` or another
    zone is near its critical trip for `hot_s`. A temperature of the package that cannot be read counts as hot."""
    BUSY = "import os, sys\nwhile os.getppid() == int(sys.argv[1]):\n    for _ in range(1_000_000): pass\n"

    def __init__(self, files, temperature=package_temperature, count=None, hot_c=HOT_C, hot_s=HOT_S, period_s=1.0,
                 zones=zones_near_a_trip):
        self.files, self.temperature, self.count = files, temperature, count or os.cpu_count()
        self.hot_c, self.hot_s, self.period_s, self.zones = hot_c, hot_s, period_s, zones
        self.processes, self.hottest, self.too_hot = [], None, None  # `too_hot`: what ended the load
        self._stop, self._thread = threading.Event(), None

    def __enter__(self):
        self.files.log(f"load: start {self.count} busy processes")
        try:
            for _ in range(self.count):
                self.processes.append(subprocess.Popen([sys.executable, "-I", "-c", self.BUSY, str(os.getpid())]))
            self._thread = threading.Thread(target=self._watch, name="heat watch", daemon=True)
            self._thread.start()
        except BaseException:
            self.end()
            raise
        return self

    def _watch(self) -> None:
        since = None
        while not self._stop.wait(self.period_s):
            try:
                now = self.temperature()
            except Exception:  # noqa: BLE001 - the load must not go on with no temperature
                now = None
            if now is not None:
                self.hottest = max(now, self.hottest or now)
            hot = ([] if now is not None and now < self.hot_c else [f"the processor at {now} C"]) + self.zones()
            if not hot:
                since = None
                continue
            since = time.monotonic() if since is None else since
            if time.monotonic() - since >= self.hot_s:
                self.too_hot = ", ".join(hot)
                self.end()
                self.files.log(f"load: stopped, because it was hot for {self.hot_s:g} s: {self.too_hot}")
                return

    def end(self) -> None:
        for process in self.processes:
            process.kill()
        for process in self.processes:
            process.wait(5)

    def __exit__(self, *_):
        self._stop.set()
        try:
            self.end()
        finally:
            if self._thread is not None:
                self._thread.join(5)
            self.files.log(f"load: ended; the hottest {self.hottest} C")


# ----- the reads of the USB stick -----

def largest_file(mount: str) -> str:
    sizes = []
    for folder, _, names in os.walk(mount):
        for name in names:
            path = os.path.join(folder, name)
            with suppress(OSError):
                if os.path.isfile(path) and not os.path.islink(path):
                    sizes.append((os.path.getsize(path), path))
    return max(sizes, default=(0, ""))[1]


def read_stick(mount: str) -> None:
    """The process of `Stick`. A line of its input is the bytes of one read (0: none), and each answer has the facts of the
    reads since the line before. The file is open for reading only, and no text has its name. The end of the input ends it."""
    try:
        path = largest_file(mount)
        size = os.path.getsize(path) if path else 0
        if size < 1 << 20:
            raise OSError(0, "it has no file of 1 MB or more")
        handle = os.open(path, os.O_RDONLY | os.O_DIRECT)
    except OSError as error:
        print(json.dumps(dict(error=error.strerror)), flush=True)
        return
    print(json.dumps(dict(file_mb=round(size / MB))), flush=True)
    buffer, block, at, took, due, error_text = mmap.mmap(-1, max(ARMS.values())), 0, 0, [], 0.0, None
    began = time.monotonic()
    while True:
        wait = None if not block else max(0.0, due - time.monotonic())
        if select.select([sys.stdin], [], [], wait)[0]:
            line = sys.stdin.readline()
            if not line.strip():
                return
            seconds = time.monotonic() - began
            print(json.dumps(dict(
                reads=len(took), median_ms=round(statistics.median(took) * 1000, 3) if took else None,
                longest_ms=round(max(took) * 1000, 1) if took else None, mb_s=round(len(took) * block / MB / seconds, 2),
                error=error_text)), flush=True)
            block, took, error_text, began = int(line), [], None, time.monotonic()
            due = began
            continue
        start = time.monotonic()
        try:
            if at + block > size:
                at = 0
            at += os.preadv(handle, [memoryview(buffer)[:block]], at)
        except OSError as error:
            block, error_text = 0, error.strerror
            continue
        now = time.monotonic()
        took.append(now - start)
        due = max(due + READ_EACH_S, now - READ_EACH_S)


class Stick:
    """The steady reads of the USB stick, in a process of its own."""

    def __init__(self, mount: str, answer_s: float = 20.0):
        self.answer_s = answer_s
        self.process = subprocess.Popen([sys.executable, "-m", "skellycam.tests.capture.night_run", "--read-stick", mount],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                        stderr=subprocess.DEVNULL)  # a reader that hangs must not hold the output of the step
        self.facts = self._answer()
        if self.facts.get("error"):
            self.close()
            raise Refused(f"the USB stick cannot be read: {self.facts['error']}")

    def _answer(self) -> dict:
        if not select.select([self.process.stdout], [], [], self.answer_s)[0] or not (line := self.process.stdout.readline()):
            self.close()
            raise StepEnds("the reader of the USB stick does not answer")
        return json.loads(line)

    def set(self, size: int) -> dict:
        """Read `size` bytes at each time from now on. Gives the facts of the reads until now."""
        try:
            self.process.stdin.write(f"{size}\n")
            self.process.stdin.flush()
        except OSError as error:
            raise StepEnds(f"the reader of the USB stick ended: {type(error).__name__}") from error
        return self._answer()

    def close(self) -> None:
        self.process.kill()
        with suppress(subprocess.TimeoutExpired):  # a read that hangs in the kernel
            self.process.wait(5)


# ----- the checks of a recording -----

PLAYER = """
const [, folder, files, reader] = process.argv;
const {nodeTakeFiles} = await import(files);
const {readTake} = await import(reader);
const {take, frameCount, cameras} = await readTake(await nodeTakeFiles(folder));
const keys = ['state', 'reason', 'rows', 'missingRows', 'deadFrom', 'damagedAt'];
console.log(JSON.stringify({...take, frameCount, cameras: cameras.map(c => Object.fromEntries(keys.map(k => [k, c.info[k]])))}));
"""


def player_reads(folder: Path) -> dict:
    """What the reader of the player gives for a take folder, or `{"error": text}`."""
    player = Path(__file__).resolve().parents[3] / "skellycam-ui" / "packages" / "player"
    paths = [(player / name).as_uri() for name in ("tests/fixtures/node-take-files.ts", "reader/take.ts")]
    try:
        done = subprocess.run(["node", "--experimental-strip-types", "--input-type=module", "-e", PLAYER, str(folder), *paths],
                              capture_output=True, text=True, encoding="utf-8", timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        return dict(error=type(error).__name__)
    if done.returncode:
        return dict(error=next((line for line in done.stderr.splitlines() if "Error" in line), "node failed")[:300])
    return json.loads(done.stdout)


def player_problems(read: dict, rows: int, missing: list[int]) -> list[str]:
    if read.get("error"):
        return [f"the reader of the player fails: {read['error']}"]
    good = (read["state"], read["manifest"], read["unfinished"], read["frameCount"]) == ("complete", "present", False, rows)
    found = [] if good else [f"the player reads {({key: read[key] for key in ('state', 'manifest', 'unfinished', 'frameCount')})}"]
    for camera, lost in zip(read["cameras"], missing):
        if (camera["state"], camera["rows"], camera["missingRows"], camera["deadFrom"], camera["damagedAt"]) != (
                "finished", rows, lost, None, None):
            found.append(f"the player reads a camera as {camera}")
    return found


def format_source() -> tuple[str, Path | None]:
    """(the commit of the format checks that T-REC-37 pins, the first folder that holds it or None)."""
    from skellycam.tests.take_recorder import test_skellyspecs as pins

    commit = next((suite["commit"] for suite in pins.TABLE["suite"] if suite["name"] == "recording-files" and "commit" in suite),
                  pins.TABLE["commit"])
    return commit, pins.source(commit)


def format_problems(folder: Path, place: Path) -> list[str]:
    """The checks of a finished recording from skellyspecs, at the commit that T-REC-37 pins. One rule is for the input of
    the tests of skellyspecs only: no APPn segment but JFIF. The OV9281 and the AR0234 write an APP1 segment of zeros into
    each image, and the app keeps the bytes of the camera. Thus the checks do not see an APPn segment that holds only zeros."""
    from skellycam.tests.take_recorder import test_skellyspecs as pins

    commit, source = format_source()
    if source is None:
        return ["no checkout holds the format checks of skellyspecs"]
    path = place / "checks_capture.py"
    path.write_bytes(pins.git(source, "show", f"{commit}:recording-files/tests/conformance/checks_capture.py").stdout)
    spec = importlib.util.spec_from_file_location("night_checks_capture", path)
    checks = sys.modules["night_checks_capture"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checks)
    segments = checks.jpeg_segments
    checks.jpeg_segments = lambda data: [(marker, start, end) for marker, start, end in segments(data)
                                         if not (0xE1 <= marker <= 0xEF and not any(data[start + 4:end]))]
    media, found = folder / "synchronized_videos", []
    for check, places in ((checks.check_names_and_layout, [folder]), (checks.check_no_overlay_file, [folder]),
                          (checks.check_manifest, [folder]), (checks.check_version_fields, [folder]),
                          (checks.check_video_sidecars, [folder]), (checks.check_sidecar_common, sorted(media.glob("*.csv"))),
                          (checks.check_camera_file, sorted(media.glob("*.mkv")))):
        for item in places:
            try:
                check(item)
            except Exception as error:  # noqa: BLE001 - each fault of a file is a result
                line = traceback.extract_tb(error.__traceback__)[-1]
                text = str(error).splitlines()[0] if str(error) else f"line {line.lineno}: {line.line}"
                found.append(f"{check.__name__}: {type(error).__name__}: {text[:200]}")
    return found


def is_black(jpeg: bytes) -> bool:
    import cv2
    import numpy

    image = cv2.imdecode(numpy.frombuffer(jpeg, numpy.uint8), cv2.IMREAD_COLOR)
    return image is not None and int(image.max()) <= 2


def camera_time_errors(lines: list[dict], rows, start_ns: int) -> dict:
    """The camera times of the good images near a corrupt one, against a straight line of the time of the driver over the
    clock of the camera (its PTS). `lines`: of the buffers of one start; they hold the 3 images on each side of a corrupt
    one. The line comes from the driver times, so an error of the clock model is not in it."""
    good = [line for line in lines if line["part_of"] == "image" and not line["flag"] and line["start_mark"] and line["end_mark"]
            and line["pts"]]
    rates = [(b["driver_ns"] - a["driver_ns"]) / _signed(b["pts"][-1] - a["pts"][-1]) for a, b in zip(good, good[1:])
             if b["number"] == a["number"] + 1 and _signed(b["pts"][-1] - a["pts"][-1]) > 0]
    if len(rates) < 5:
        return dict(images=0)
    tick_ns, points = statistics.median(rates), {}
    for line in good:
        after = line["driver_ns"] - good[0]["driver_ns"]
        guess = round(after / tick_ns)
        points[line["number"]] = guess + _signed(line["pts"][-1] - good[0]["pts"][-1] - guess), after
    slope, _ = statistics.linear_regression(*zip(*points.values()))
    near = [row for row in rows if row.source_frame_number in points and not row.missing]
    late = {row.source_frame_number: row.sample_ns + start_ns - good[0]["driver_ns"] - slope * points[row.source_frame_number][0]
            for row in near if row.sample_ns is not None}
    no_time = sum(row.sample_ns is None for row in near)
    if not late:
        return dict(images=0, no_time=no_time)
    middle = statistics.median(late.values())
    before_ms = statistics.median(points[number][1] - slope * points[number][0] for number in late) / 1e6 - middle / 1e6
    errors = sorted(abs(value - middle) / 1e6 for value in late.values())
    return dict(images=len(errors), no_time=no_time, driver_minus_camera_ms=round(before_ms, 2),
                error_p50_ms=round(errors[len(errors) // 2], 3), error_p99_ms=round(errors[int(len(errors) * 0.99)], 3),
                error_most_ms=round(errors[-1], 3), wrong=sum(error > TIME_LIMIT_MS for error in errors))


def check_camera(video: Path, timing: Path, *, data: dict, live: dict, states: set, count, warned: bool, gap_warnings: int,
                 seconds: float, lines=None, kind=None, rate: float = RATE) -> tuple[dict, list[str]]:
    """(the facts, what is wrong) of one camera of a recording. `data`: its diagnostics after the close. `live`: its status
    after the stop. `count`: of the stop answer. `lines`: of its buffers, or None. `kind`: the kind of time that it must have."""
    read, start_ns = sidecar_check.read(timing), None
    rows, end = read.rows, read.end
    start_ns = int(read.header["take_start_host_ns"])
    numbers = [row.source_frame_number for row in rows]
    lost = [row for row in rows if row.missing]
    corrupt = [row for row in lost if row.source_frame_number is not None]
    known = [number for number in numbers if number is not None]
    skipped = sum(b - a - 1 for a, b in zip(known, known[1:]) if b > a)
    marks = Counter("camera" if row.time_kind == 32 else "driver" if row.time_kind == 64 else "none" if not row.time_kind else "both"
                    for row in rows)
    delays = sorted((row.arrival_ns - row.sample_ns) / 1e6 for row in rows if row.sample_ns is not None)
    wrong_flags = sum(row.flags != sidecar_check.expected_flags(
        before.source_frame_number if before else None, row.source_frame_number, row.missing,
        None if row.sample_ns is None else data.get("ts_kind") if data.get("ts_kind") in sidecar_check.TIME_KINDS else None)
        for before, row in zip([None, *rows], rows))
    with video.open("rb") as file:
        def block(row, size):
            file.seek(row.byte_offset)
            return file.read(size)
        not_black = sum(not is_black(block(row, row.byte_size)) for row in lost)
        no_jpeg = sum(block(row, 2) != b"\xff\xd8" for row in rows)
    facts = dict(rows=len(rows), missing=len(lost), corrupt=len(corrupt), corrupt_in_the_answer=count, skipped=skipped,
                 replaced=live.get("replaced_count"), gap_warnings=gap_warnings, marks=dict(marks), states=sorted(map(str, states)),
                 warning=warned, delay_ms=[round(delays[int((len(delays) - 1) * part)], 2) for part in (0, 0.5, 1)] if delays else None,
                 fps=live.get("measured_fps"), size_mb=round(video.stat().st_size / MB),
                 **{key: data.get(key) for key in ("ts_kind", "ts_kind_reason", "frames", "sequence_gaps", "sequence_lost",
                                                   "error_flag_frames", "pts_missing", "pts_out_of_window", "restore_ok", "usb_alt_left")})
    checks = {
        "the strict read of the CSV": read.bad_row is None and not read.torn_bytes and end is not None and end["rows"] == len(rows)
        and end["missing"] == len(lost),
        "it is `recording` to the stop": states == {"recording"},
        f"rows for 90 % of the time at {rate:g} fps": len(rows) >= 0.9 * rate * seconds,
        "a time in the flags of each row, of one kind": not wrong_flags and data.get("ts_kind") in (
            (kind,) if kind else tuple(sidecar_check.TIME_KINDS)),
        # near a corrupt image the source can give no time
        "a `sample_ns` in 9 of 10 rows (with corrupt images: in half)": len(delays) >= (0.5 if corrupt else 0.9) * len(rows),
        "each `sample_ns` is 0 to 200 ms before its arrival": bool(delays) and delays[0] >= 0 and delays[-1] * 1e6 <= WINDOW_NS,
        "each lost row is a corrupt image and a black frame": len(lost) == len(corrupt) and not not_black,
        "a JPEG in each row": not no_jpeg,
        "the count of the stop answer is that of the rows": count == len(corrupt),
        "the driver lost no buffer": (data.get("sequence_gaps"), data.get("sequence_lost")) == (0, 0),
        "each skipped image is a replaced one, with a warning": live.get("replaced_count") is not None
        and skipped <= live["replaced_count"] and bool(gap_warnings) == bool(skipped),
        "the controls are back": data.get("restore_ok") is True,
        "no USB reservation after the close": data.get("usb_alt_left") == 0}
    if lines is not None:
        bad = {line["number"] for line in lines if line["part_of"] in ("image", "piece")
               and (line["flag"] or line["start_mark"] is False or line["end_mark"] is False)}
        in_the_take = bad & {number for number in known}
        facts |= dict(corrupt_images_of_the_buffers=len(in_the_take), camera_time=camera_time_errors(lines, rows, start_ns))
        checks["a lost row for each corrupt image, and for no other"] = in_the_take == {row.source_frame_number for row in corrupt}
        at = sorted(line["arrival_ns"] for line in lines if line["number"] in in_the_take and line["part_of"] == "image")
        if any(b - a < 8e9 for a, b in zip(at, at[1:])):  # the rule is 2 in 10 s
            checks["the warning of corrupt images"] = warned
        if facts["camera_time"]["images"]:
            checks[f"each camera time near a corrupt image is right within {TIME_LIMIT_MS:g} ms"] = (
                not facts["camera_time"]["wrong"] and abs(facts["camera_time"]["driver_minus_camera_ms"]) <= 1000 / RATE)  # it is constant: when the camera takes its PTS
    return facts, [what for what, good in checks.items() if not good]


def memory_mb(names: dict, skip=()) -> dict:
    """{the name of a process: its part of the memory in MB} of this process and its children. Shared memory counts in parts."""
    import psutil

    found = {}
    for process in [psutil.Process(), *psutil.Process().children(recursive=True)]:
        if process.pid in skip:
            continue
        with suppress(OSError, psutil.Error, StopIteration):
            text = Path(f"/proc/{process.pid}/smaps_rollup").read_text()
            kb = next(int(line.split()[1]) for line in text.splitlines() if line.startswith("Pss:"))
            name = "main" if process.pid == os.getpid() else names.get(process.pid, "other")
            found[name] = round(found.get(name, 0) + kb / 1024, 1)
    return found


def memory_change(samples: list[tuple], window_s: float = 300.0) -> dict | None:
    """The mean of each process in the first and the last `window_s` (at most a third of the time). `samples`: (s, `memory_mb`)."""
    if len(samples) < 3:
        return None
    window = min(window_s, samples[-1][0] / 3)
    parts = ([used for at, used in samples if at <= window], [used for at, used in samples if at >= samples[-1][0] - window])
    names = sorted({name for _, used in samples for name in used})
    found = {name: [round(statistics.mean(used.get(name, 0.0) for used in part), 1) for part in parts] for name in names}
    first, last = (sum(pair[index] for pair in found.values()) for index in (0, 1))
    return dict(processes=found, first_mb=round(first, 1), last_mb=round(last, 1), more_mb=round(last - first, 1))


# ----- one step -----

def arms_of_block(number: int) -> tuple:
    """Each 6 blocks have the 6 orders of the arms, in a mixed order. It is the same in each night."""
    orders = list(permutations(ARMS))
    random.Random((number - 1) // len(orders)).shuffle(orders)  # noqa: S311 - an order, no secret
    return orders[(number - 1) % len(orders)]


def with_no_meta(make, config):
    """A `source_factory` for a camera process: the source finds no metadata node."""
    detect._meta_path = lambda *_: None
    return make(config)


class NightRun(CorruptRun):
    MORE_STARTS, TABLE, fps = 0, STEPS, RATE
    LOOKS, LEAST_SEEN = 5, 3  # N2: the starts of the camera on the hub until one has 3 corrupt images

    def __init__(self, app, system, cameras, files, part, *, folder, stick=None, seconds=None, blocks=None, look_s=LOOK_S,
                 settle_s=3.0, sample_s=10.0, tick_s=1.0, starts=5, load=Load, free=lambda folder: shutil.disk_usage(folder).free, **options):
        self.step = self.TABLE[part]
        rounds = blocks or self.step.blocks or 1
        super().__init__(app, system, cameras, files, part, rounds=rounds, images=round(look_s * RATE * rounds), **options)
        self.folder, self.stick, self.seconds = Path(folder), stick, seconds or self.step.seconds
        self.look_s, self.settle_s, self.sample_s, self.load, self.free = look_s, settle_s, sample_s, load, free
        self.tick_s, self.starts = tick_s, starts  # of a recording: the time between two looks; of N6: the starts before it
        self.take, self.began, self.busy = None, time.monotonic(), None
        self.over, self.out = False, set()  # `out`: the cameras that failed, and must not open again in this night

    def _no_mode(self, camera, info) -> None:
        if self.step.cameras != "all":
            super()._no_mode(camera, info)
        if info is None or not info["modes_read"]:
            self._leave_out(camera, "modes-not-read", "the detection could not read its modes")
        else:
            self.files.record(part=self.part, kind="left out", cameras={camera.label: "it has no mode 1280x720 at 30 fps"})
        self.cameras.remove(camera)
        del self.by_label[camera.label]

    def _steps(self):
        return self._round

    def _round(self, part, number):
        if self.over:
            return
        try:
            (self._stick_block if self.step.blocks else self._recording)(part, number)
        except StepEnds as why:  # `run` then closes the cameras, with all its checks
            self.over = True
            self.problems.append(self.files.named(f"step {part} ended: {why}"))
            self.files.log(self.problems[-1])

    def _close(self) -> None:
        super()._close()
        for label in self.out & self.used:
            if (self.closing[0].diagnostics(self.by_label[label].camera_id) or {}).get("t_close_ms") is None:
                raise Stopped(f"{label} failed, and it gave no result of its close")

    def _names(self) -> list[str]:
        return [label for label in self.by_label if label not in self.out]

    def _check(self, labels) -> None:
        """A camera that failed, and that neither hangs nor had a close by force, is out for the rest of the night: a problem,
        and no stop. The next `_close` still stops the night when its restore is not good or its reservation stays."""
        super()._check([label for label in labels if not self._is_out(label)])

    def _is_out(self, label) -> bool:
        code = self._code(label)
        if (self._state(label) != "failed" or code in (None, "rate-high", "rate-low", "previous-process-alive", *WEDGE_CODES, *CUT_CODES)
                or self._refused_by_the_bus(label, code)):
            return False
        if label not in self.out:
            failure = self.app.status(self.by_label[label].camera_id).get("failure") or {}
            self.out.add(label)
            self._leave_out(self.by_label[label], code, self.files.named(failure.get("reason") or ""))
        return True

    def _leave_out(self, camera, code: str, reason: str) -> None:
        self.files.record(part=self.part, kind="out for the night", camera=camera.label, port=camera.port, usb_id=camera.usb_id,
                          start=self.start, code=code, reason=reason, errno=self.errnos.get(camera.label))
        self.problems.append(f"{camera.label} is out for the night: {code} ({reason})")

    # ----- the recordings -----

    def _recording(self, part, number):
        with (self.load(self.files) if self.step.load else nullcontext()) as self.busy:
            if self.step.load:
                for _ in range(self.starts):  # a false "too fast" at a start is a problem that `_check` writes
                    self._start(self._names())
                    self._again()
            names = self._start_together()
            if self.step.buffers:
                names = self._until_corrupt(names)
            self._record(names)

    def _again(self):
        self._close()
        self.used = set()
        time.sleep(self.gap_s)

    def _start(self, names) -> dict:
        """One start, and why each camera is not `ready` after it."""
        self.start += 1
        self.app.manager.source_factory = self._make()
        facts = self._request(f"start {self.start}", names, run=self.utc, start=self.start, fps=self.fps)
        time.sleep(self.settle_s)  # the check of the first 60 images, and the first fit of each clock
        self._check(names)
        down = {}
        for label in names:
            if (state := self._state(label)) != "ready":
                failure = self.app.status(self.by_label[label].camera_id).get("failure") or {}
                down[label] = dict(state=state, code=failure.get("code"), reason=self.files.named(failure.get("reason") or ""),
                                   bus=self._refused_by_the_bus(label, facts[label]["code"]))
        return down

    def _make(self):
        """The `source_factory` of one start."""
        make = self.factory
        if self.step.no_meta:
            make = partial(with_no_meta, make)
        if self.step.buffers:
            labels = {camera.camera_id: camera.label for camera in self.cameras}
            make = partial(recorded_source, make, self.buffers, labels, dict(part=self.part, run=self.utc, start=self.start, fps=RATE))
        return make

    def _start_together(self) -> list[str]:
        """Start all cameras, then all but those that did not start, until each one is `ready`: a recording needs that. A
        camera that the USB bus refuses stays out. Each other one gets one more try."""
        names, tries = self._names(), Counter()
        while True:
            if not names:
                raise StepEnds("no camera started")
            down = self._start(names)
            if not down:
                return names
            tries.update(list(down))
            out = [label for label, why in down.items() if why["bus"] or tries[label] > 1 or label in self.out]
            self.files.record(part=self.part, kind="left out", start=self.start, cameras=down, for_good=out)
            self.files.log(f"not started: {down}; left out: {', '.join(out) or 'none'}")
            self.problems += [f"{label}: the refusal of the USB bus has no text" for label in out
                              if down[label]["bus"] and not down[label]["reason"]]
            self.problems += [f"{label} did not start: {down[label]}" for label in out
                              if label not in self.out and (not down[label]["bus"] or self.step.cameras != "all")]
            if out and self.step.cameras != "all":
                raise StepEnds(f"it did not run, because it needs {', '.join(out)}")
            names = [label for label in names if label not in out]
            self._again()

    def _until_corrupt(self, names) -> list[str]:
        """Some starts have nearly no corrupt image, and a recording of such a start shows nothing."""
        for left in range(self.LOOKS - 1, -1, -1):
            time.sleep(self.look_s)
            seen = self._diagnostics(MAIN).get("error_flag_frames") or 0
            self.files.log(f"start {self.start}: {MAIN} has {seen} corrupt buffers after {self.look_s:g} s")
            if seen >= self.LEAST_SEEN or not left:
                return names
            self._again()
            names = self._start_together()

    def _record(self, names) -> None:
        self.files.log(f"record: start, {self.seconds:g} s with {', '.join(names)}")
        response = self.app.record_start(self.folder)
        if response.status_code != 200:
            raise StepEnds(f"the record start gave {response.status_code}: {self.files.named(response.text[:300])}")
        began, states, warned, samples, logged = time.monotonic(), {label: set() for label in names}, set(), [], 0.0
        skip = [process.pid for process in self.busy.processes] if self.busy is not None else ()
        try:
            while (now := time.monotonic() - began) < self.seconds:
                for label in names:
                    status = self.app.status(self.by_label[label].camera_id)
                    states[label].add(status["state"])
                    if any(item["kind"] == "corrupt_images" for item in status["warnings"] or []):
                        warned.add(label)
                self._check(names)
                if self.out & set(names):  # its close and its restore are checked now, not at the end of the time
                    self.problems.append(f"the recording ended after {now:.0f} s, because a camera failed")
                    break
                if not samples or now - samples[-1][0] >= self.sample_s:
                    samples.append((now, memory_mb(self._processes(), skip)))
                if now >= logged:
                    logged += 60
                    self.files.log(f"recording: {now:.0f} s, {sum(samples[-1][1].values()):.0f} MB of memory, "
                                   f"{package_temperature()} C, {self.free(self.folder) / GB:.0f} GB free")
                if self.free(self.folder) < KEEP_GB * GB:
                    self.problems.append(f"the recording ended after {now:.0f} s: less than {KEEP_GB:g} GB are free")
                    break
                time.sleep(min(self.tick_s, max(self.seconds - now, 0)))
        finally:
            seconds = time.monotonic() - began
            self.files.log("record: stop")
            response = self.app.record_stop()
            self.files.log(f"record: the stop gave {response.status_code}")
        if response.status_code != 200:
            raise StepEnds(f"the record stop gave {response.status_code}: {self.files.named(response.text[:300])}")
        live = {label: self.app.status(self.by_label[label].camera_id) for label in names}
        self.take = dict(names=names, states=states, warned=warned, samples=samples, seconds=seconds,
                         answer=response.json()[0], live=live)

    def _processes(self) -> dict:
        import multiprocessing

        return {child.pid: self.files.named(child.name) for child in multiprocessing.active_children()}

    def _after(self) -> None:
        """After the last close, which found each camera good. Thus an error of the checks is a problem, and no stop."""
        try:
            if self.take is not None:
                self._check_the_take()
            elif self.step.blocks:
                super()._after()
        except Exception as error:  # noqa: BLE001 - see above
            self.problems.append(self.files.named(f"the checks failed: {type(error).__name__}: {error}"))
        except KeyboardInterrupt:
            raise EndedByPerson("a person ended the step in the checks of its files") from None

    def _check_the_take(self) -> dict:
        """The checks of the recording. Gives the facts of each camera. The files stay where they are."""
        from skellycam.tests.capture.capture_session import take_files, take_warnings

        take, group = self.take, self.closing[0]
        counts = {item["camera_id"]: item["count"] for item in take["answer"]["corrupt_images"]}
        files, facts, problems = take_files(self.folder), {}, self.problems  # an error in a later check loses none
        buffers = [line for line in lines_of(self.buffers) if (line["run"], line["start"], line["kind"]) == (
            self.utc, self.start, "buffer")] if self.step.buffers else []
        self.files.log("read the recording")
        for label in take["names"]:
            camera_id = self.by_label[label].camera_id
            gaps = [item for item in take_warnings(self.folder, "camera_gap") if item["camera_key"].startswith(camera_id)]
            facts[label], wrong = check_camera(
                *files[camera_id], data=group.diagnostics(camera_id) or {}, live=take["live"][label], states=take["states"][label],
                count=counts.get(camera_id), warned=label in take["warned"], gap_warnings=len(gaps), seconds=take["seconds"],
                lines=[line for line in buffers if line["camera"] == label] if self.step.buffers else None,
                kind="driver" if self.step.no_meta else None, rate=self.configs[label].framerate)
            problems += [f"{label}: not true: {what}" for what in wrong]
        rows = {label: found["rows"] for label, found in facts.items()}
        if len(set(rows.values())) != 1:
            problems.append(f"the cameras have different counts of rows: {rows}")
        if self.step.buffers and not facts[MAIN]["corrupt"]:
            problems.append(f"{MAIN} had no corrupt image, so the recording does not show what the step is for")
        elif self.step.buffers and not facts[MAIN]["camera_time"]["images"]:
            problems.append(f"{MAIN} had corrupt images, but too few good images near them to check its camera time")
        player = player_reads(self.folder / "take")
        # the order of the take is that of the camera index, as in the request
        order = sorted(take["names"], key=lambda label: self.configs[label].camera_index)
        problems += player_problems(player, min(rows.values()), [facts[label]["missing"] for label in order])
        if self.step.formats:
            problems += [self.files.named(text) for text in format_problems(self.folder / "take", self.folder)]
        memory = memory_change(take["samples"])
        if self.step.memory and memory is not None and memory["more_mb"] > MEMORY_LIMIT_MB:
            problems.append(f"the processes use {memory['more_mb']:g} MB more memory at the end")
        if self.busy is not None and self.busy.too_hot:
            problems.append(f"the load stopped before the end of the recording, because it was too hot: {self.busy.too_hot}")
        self.files.record(part=self.part, kind="take", run=self.utc, folder=self.folder.name, seconds=round(take["seconds"], 1),
                          cameras=facts, memory=memory, player=player, hottest_c=self.busy.hottest if self.busy is not None else None,
                          load_ended_by=self.busy.too_hot if self.busy is not None else None)
        return facts

    # ----- N5 -----

    def _stick_block(self, part, number):
        if time.monotonic() - self.began > STICK_LIMIT_S:
            self.files.log(f"block {number}: not started, because the time of the step is over")
            return
        for arm in arms_of_block(number):
            if self.used:
                self._again()
            self.stick.set(ARMS[arm])
            self._arm(part, number)
            reads = self.stick.set(0)
            self.files.record(part=part, kind="arm", block=number, arm=arm, run=self.utc, start=self.start, reads=reads)
            if reads["error"] or bool(reads["reads"]) != bool(ARMS[arm]):
                self.problems.append(f"block {number}, {arm}: the reads of the stick are not as asked: {reads}")
            if self.out:
                raise StepEnds(f"it needs {', '.join(self.out)}")


def run_step(app, system, found: HubSet, facts: dict, files, step: str, stick=None, **options) -> list[str]:
    """Run one step and close the app. Gives its problems. A recording goes into a new folder beside the results."""
    _, buffers = paths_of_step(files.results, step)
    folder = files.results.parent / f"{step}-{time.strftime('%Y%m%dT%H%M%S')}"
    if STEPS[step].seconds:
        folder.mkdir()
    files.record(part=step, kind="step", text=STEPS[step].text, **facts)
    return run_part(app, system, found, files, step, make=partial(NightRun, buffers=buffers, folder=folder, stick=stick), **options)


# ----- the summary -----

def chance_of(pairs: list[tuple], turns: int = 4000) -> float:
    """How often chance alone gives a sum of differences as large as that of `pairs` (corrupt images of two starts of one
    block): a permutation test, because the share of the starts differs much."""
    draw, differ = random.Random(1), [a - b for a, b in pairs]
    seen = sum(abs(sum(value if draw.random() < 0.5 else -value for value in differ)) >= abs(sum(differ)) for _ in range(turns))
    return (seen + 1) / (turns + 1)


def stick_summary(results: Path) -> dict | None:
    """N5: the corrupt images of each arm, and each arm with reads against `alone` in the blocks where all starts ran."""
    entries = entries_of(results)
    whole = {(entry["run"], entry["start"]) for entry in entries if entry.get("kind") == "look" and entry["all_ran"]}
    counts = {(line["run"], line["start"]): line for line in lines_of(paths_of_step(results, "N5")[1]) if line["kind"] == "counts"}
    blocks = {}
    for entry in entries:
        key = entry.get("run"), entry.get("start")
        if entry.get("kind") == "arm" and key in whole and key in counts:
            blocks.setdefault((entry["run"], entry["block"]), {})[entry["arm"]] = counts[key], entry["reads"]
    blocks = [block for block in blocks.values() if len(block) == len(ARMS)]
    if not blocks:
        return None
    found = {}
    for arm in ARMS:
        total = merged([block[arm][0] for block in blocks])
        found[arm] = dict(starts=len(blocks), images=total["images"], corrupt=total["corrupt"], per_1000=total["per_1000"],
                          starts_with_none=sum(not block[arm][0]["corrupt"] for block in blocks),
                          mb_s=round(statistics.mean(block[arm][1]["mb_s"] for block in blocks), 2),
                          chance=None if arm == "alone" else round(chance_of(
                              [(block[arm][0]["corrupt"], block["alone"][0]["corrupt"]) for block in blocks]), 4))
    return found


def markdown(results: Path) -> str:
    entries = entries_of(results)
    out = ["| Step | Camera | Rows | Corrupt | In the answer | Skipped | Replaced | Marks | Delay ms: least, middle, most | MB |",
           "|" + "---|" * 10]
    for entry in entries:
        if entry.get("kind") == "take":
            for label, one in entry["cameras"].items():
                cells = (entry["part"], label, one["rows"], one["corrupt"], one["corrupt_in_the_answer"], one["skipped"],
                         one["replaced"], one["marks"], one["delay_ms"], one["size_mb"])
                out.append("| " + " | ".join(map(str, cells)) + " |")
    out.append("")
    for entry in entries:
        kind, part = entry.get("kind"), entry.get("part")
        if kind == "left out":
            out.append(f"- {part}, not started: {entry['cameras']}")
        elif kind == "take":
            memory = entry["memory"] or {}
            out.append(f"- {part}: memory {memory.get('first_mb')} MB, then {memory.get('last_mb')} MB; the hottest "
                       f"{entry['hottest_c']} C; folder {entry['folder']}")
            out += [f"- {part}, {label}, camera time near a corrupt image: {one['camera_time']}"
                    for label, one in entry["cameras"].items() if one.get("camera_time")]
        elif kind == "out for the night":
            out.append(f"- {part}, {entry['camera']} at {entry['port']} is out for the night: {entry['code']} ({entry['reason']})")
        elif kind in ("stopped", "refused", "ended by a person"):
            out.append(f"- {part} {kind}: {entry['reason']}")
        elif kind == "end":
            out.append(f"- {part}: {entry['seconds']:.0f} s. Problems: {'; '.join(entry['problems']) or 'none'}")
    found = stick_summary(results)
    if found is not None:
        out += ["", "| Reads of the stick | Starts | Images | Corrupt | for 1000 | Starts with none | MB/s | Chance of the difference |",
                "|" + "---|" * 8]
        out += ["| " + " | ".join(map(str, (arm, *one.values()))) + " |" for arm, one in found.items()]
        out += ["", "The chance is that of a difference to `alone` this large with no effect. Two comparisons: below 0.025 is clear."]
    return "\n".join(out)


if __name__ == "__main__":
    if sys.argv[1] == "--read-stick":
        read_stick(sys.argv[2])
    else:
        print(markdown(Path(sys.argv[1])))

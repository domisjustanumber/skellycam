"""The run T-UNX-221 (specs/unix-capture.md 6.3): recordings of up to 30 minutes above 30 fps with all cameras of the test straight
in the laptop. `test_v4l2_fast.py` tells how to run it, and `NightRun` of `night_run.py` starts, watches, closes and checks the cameras.

| Run | The cameras | Rate |
|---|---|---|
| F1 | all four at 1280x720 | 60 |
| F2 | all four at 1280x720 | 120 |
| F3 | the three USB 3 cameras at 1920x1080, the OV9281 at 1280x720 | 60 |
| F4 | as F3 | 120 |
| F5A and F5B | the two AR0234 and the OV9281 at 1280x720 and 120, and beside them the Global Shutter at 1280x720 and 200 | 120, 200 |

- **The places** (laptop port: camera): 1: OV9281, 2: AR0234 DCXIN, 3: Global Shutter, 4: AR0234 DECXIN. The DCXIN drops off port 1,
  probably because of the USB 3 link there. The OV9281 is a USB 2 camera and does not use the USB 3 wires. The cause is not proven, so
  a fault of the OV9281 can come from the port.
- **F5 has two apps.** One group has one rate (`group_rate_problem` refuses another request), and one manager takes no second
  group. So two test processes run at the same time, each with its own app, group and recording. The Global Shutter starts last
  and stops first: while it streams at 200 fps, the USB controller refuses each change of the bandwidth of another camera. A camera
  that stops can damage an image of each other one, so both recordings end before the first camera stops.
- **T1 to T5B are trials of 60 s.** A long run takes its cameras, its length and the use of the clock data from its trial.
- **The length** is 30 minutes, or what the disk holds with `KEEP_GB` free. Under 15 minutes the run does not start.
- **A refusal for bandwidth:** the refused camera is a USB 2 camera: it stays out. It is a USB 3 camera: the first camera of
  `LEAVE_OUT` that still runs stays out, and the others start again. The order: the camera that reserves the most goes first.
- **Exposure:** manual, 7.8 ms, which fits in 8.3 ms. The Global Shutter uses its own auto exposure: with a short manual exposure
  its images are almost black, and in auto exposure it kept 200 fps.

**What "reliable" means, written before the run.** A run is reliable when all of this is true. Else the summary gives each reason:

1. Each camera of the trial recorded for the whole time, and none failed, stalled or changed its state.
2. The driver lost no image, and no image is missing between two rows of a recording. The count `replaced` of the app is no measure: it
   also has the images from before the recording, while the app waits for the other cameras.
3. No image is corrupt.
4. Each image has a time. The one named cause of an image with no time is a corrupt image: at most 3 images for each.
5. The processes use at most 100 MB more memory in the last 5 minutes than in the first 5.
6. The controls are back and no USB reservation stays.
7. The heat did not end the run: 100 C for more than 60 s does.

A loss is a result and no fault of this script. After the checks, the timing files go to the folder `kept`, and the recording is
deleted, but not when a check failed that is not in `RESULTS`: then a person must look at the images.

    uv run python -m skellycam.tests.capture.fast_run <results>.jsonl

prints the summary as Markdown.
"""

import filecmp
import json
import os
import queue
import shutil
import statistics
import struct
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from skellycam.core.camera.capture.modes import same_rate_class
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture.camera_guard import Refused, port_and_id
from skellycam.tests.capture.hub_corrupt_run import MAIN, name_of, paths_of_step
from skellycam.tests.capture.hub_run import (
    HubCamera, HubRun, HubSet, Stopped, _alt_paths, _reserved_mbit_s, _utc, refuse_after_a_stop, refuse_when_in_use, run_part)
from skellycam.tests.capture.night_run import (
    GB, KEEP_GB, MB, MEMORY_LIMIT_MB, SECOND, NightRun, Step, StepEnds, entries_of, memory_change, memory_mb, out_of_the_night,
    package_temperature, zones_near_a_trip)
from skellycam.tests.take_recorder import sidecar_check

TEST = "T-UNX-221"
GLOBAL, OV = "Global-Shutter", "OV9281"
# label -> (USB id, name in sysfs or None, port, speed)
PLACES = {GLOBAL: ("32e4:5234", None, "2-3", 5000), MAIN: ("1bcf:2d50", "DCXIN Camera", "2-2", 5000),
          SECOND: ("1bcf:2d50", "DECXIN Camera", "2-4", 5000), OV: ("1bcf:2cd1", None, "1-1", 480)}
LEAVE_OUT = (SECOND, MAIN, GLOBAL)
HD, FULL = (1280, 720), (1920, 1080)
ALL_HD, ALL_FULL = dict.fromkeys(PLACES, HD), {**dict.fromkeys(PLACES, FULL), OV: HD}
TRIAL_S, LONG_S, LEAST_S = 60.0, 1800.0, 900.0
MARGIN = 1.15  # an image can become larger than in the trial
FULL_HEAT_C, FULL_HEAT_S = 100.0, 60.0
PEER_S, PEER_CLOSE_S = 240.0, 60.0  # F5: how long one app waits for the other: until it records, and until it is done at the end
NO_TIME_PER_CORRUPT = 3
# the checks of `check_camera` whose failure is a result of the run. After each other one, the recording stays for a person
RESULTS = ("the driver lost no buffer", "each skipped image is a replaced one, with a warning", "rows for 90 % of the time",
           "a `sample_ns` in 9 of 10 rows (with corrupt images: in half)", "more memory at the end", "the recording ended after")


@dataclass(frozen=True)
class Plan:
    text: str
    fps: float
    sizes: dict = field(hash=False)


PLANS = {"1": Plan("720p at 60 fps, all four", 60.0, ALL_HD), "2": Plan("720p at 120 fps, all four", 120.0, ALL_HD),
         "3": Plan("1080p at 60 fps, the OV9281 at 720p", 60.0, ALL_FULL),
         "4": Plan("1080p at 120 fps, the OV9281 at 720p", 120.0, ALL_FULL),
         "5A": Plan("720p at 120 fps beside F5B", 120.0, {label: HD for label in (MAIN, SECOND, OV)}),
         "5B": Plan("720p at 200 fps beside F5A", 200.0, {GLOBAL: HD})}
STEPS = {f"{kind}{number}": Step(f"{'a trial of 60 s' if kind == 'T' else 'the long run'}: {plan.text}", "all",
                                 TRIAL_S if kind == "T" else LONG_S, memory=kind == "F")
         for kind in "TF" for number, plan in PLANS.items()}


# ----- before the first open: sysfs only -----

def peer_of(results: Path, step: str) -> Path | None:
    """The results file of the other app of F5. F5B writes to `<name>-b.jsonl` beside the file of F5A."""
    if step[1:] == "5A":
        return results.with_name(f"{results.stem}-b{results.suffix}")
    if step[1:] == "5B":
        if not results.stem.endswith("-b"):
            raise Refused(f"step {step} needs a results file with the name <name>-b.jsonl, beside the file <name>.jsonl of {step[0]}5A")
        return results.with_name(f"{results.stem[:-2]}{results.suffix}")
    return None


def trial_of(results: Path, step: str) -> dict | None:
    """The last good trial of a long run."""
    return next((entry for entry in reversed(entries_of(results)) if entry.get("kind") == "trial" and entry["part"] == f"T{step[1:]}"),
                None)


def length_of(mb_s: float, free_gb: float) -> float:
    """The seconds of a long run that writes `mb_s`."""
    return min(LONG_S, max(0.0, (free_gb - KEEP_GB) * GB / (mb_s * MARGIN * MB)))


def free_of(folder: Path) -> int:
    return shutil.disk_usage(folder).free


def cameras_of(system, labels) -> HubSet:
    """The cameras `labels`, each in its place. Raises `Refused`. It opens no node."""
    ours = []
    seen = {port: (usb_id, camera) for camera in detect.scan(system, probe=False).cameras for port, usb_id in [port_and_id(camera)] if port}
    for label in labels:
        usb_id, name, port, speed = PLACES[label]
        found_id, camera = seen.pop(port, (None, None))
        if found_id != usb_id or name is not None and name_of(camera) != name:
            raise Refused(f"{label} is not at {port}. Found there: {name_of(camera) if camera else 'no camera'}")
        now = float(system.read_text(f"{camera.usb_dir}/speed") or 0)
        if now != speed:
            raise Refused(f"{label} at {port} runs at {now:g} Mbit/s, not at {speed}: push both plugs in fully")
        paths = _alt_paths(system, camera)
        if len(paths) != 1:
            raise Refused(f"{label} at {port} has {len(paths)} VideoStreaming interfaces")
        ours.append(HubCamera(label=label, camera_id=camera.camera_id, usb_id=usb_id, port=port, usb3=speed >= 5000, path=camera.path,
                              meta_path=camera.meta_path, alt_path=paths[0],
                              reserved=_reserved_mbit_s(system, camera.usb_dir, paths[0], f"{label} at {port}")))
    return HubSet("none", ours, {port: _alt_paths(system, camera) for port, (_, camera) in seen.items()})


def check_step(system, results: Path, step: str, proc: str = "/proc", free=free_of) -> tuple[HubSet, dict]:
    """(the cameras, the facts of the step). `Refused` when the step cannot start. It opens no node."""
    if step not in STEPS:
        raise Refused(f"{step!r} is no step; the steps are {', '.join(STEPS)}")
    refuse_after_a_stop(results, TEST)
    peer, plan, trial = peer_of(results, step), PLANS[step[1:]], None
    free_gb = free(results.parent) / GB
    facts = dict(seconds=TRIAL_S, clock=True, free_gb=round(free_gb, 1))
    out = {why.split(" is out")[0] for why in out_of_the_night(results).values()}
    labels = [label for label in plan.sizes if label not in out]
    if step[0] == "F":
        trial = trial_of(results, step)
        if trial is None:
            raise Refused(f"step {step} needs a good trial T{step[1:]} in the same results file")
        beside = trial_of(peer, f"F5{'B' if step[2] == 'A' else 'A'}") if peer else None
        if peer and beside is None:
            raise Refused(f"step {step} needs a good trial of the other app, in {peer.name}")
        mb_s = trial["mb_s"] + (beside["mb_s"] if beside else 0)
        labels = [label for label in labels if label in trial["cameras"]]
        facts |= dict(seconds=round(length_of(mb_s, free_gb)), clock=trial["clock"], mb_s=mb_s, disk_mb_s=trial["disk_mb_s"])
        if facts["seconds"] < LEAST_S:
            raise Refused(f"step {step} writes {mb_s:.0f} MB/s, and {free_gb:.0f} GB are free: with {KEEP_GB:g} GB kept, that is only "
                          f"{facts['seconds'] / 60:.0f} minutes. Ask the user")
        if trial["disk_mb_s"] < 2 * mb_s:
            raise Refused(f"the disk writes {trial['disk_mb_s']} MB/s, and step {step} needs 2 times {mb_s:.0f} MB/s")
    elif free_gb < KEEP_GB + 15:
        raise Refused(f"{free_gb:.0f} GB are free, and a trial can write 15 GB: {KEEP_GB:g} GB must stay")
    if not labels:
        raise Refused(f"step {step} has no camera left: {', '.join(sorted(out))} failed before")
    if package_temperature() is None:
        raise Refused("sysfs does not give the temperature of the processor")
    found = cameras_of(system, labels)
    if peer:  # the other app opens these cameras, before or after this check
        theirs = {PLACES[label][2] for label in PLANS["5B" if step[1:] == "5A" else "5A"].sizes}
        found = HubSet(found.hub, found.cameras, {port: paths for port, paths in found.neighbours.items() if port not in theirs})
    refuse_when_in_use(system, found, proc)
    return found, dict(facts, left_out=[label for label in plan.sizes if label not in labels])


def disk_speed(folder: Path, size_mb: int = 1000) -> float:
    """The MB/s of the disk, with the time until the data is on it. The file is new, and it goes again."""
    path, block, began = Path(folder) / f"disk-speed-{os.getpid()}.tmp", os.urandom(8_000_000), time.monotonic()
    with path.open("xb") as file:
        try:
            for _ in range(size_mb // 8):
                file.write(block)
            file.flush()
            os.fsync(file.fileno())
            return round(size_mb // 8 * 8 / (time.monotonic() - began), 1)
        finally:
            path.unlink()


# ----- the clock data, in the camera process -----

CLOCK_ROW = struct.Struct("<IqqqqqB")  # sequence, arrival, driver time, PTS, clock value of the SCR, its time in ns, bits. -1: none
PAIR, REFUSED, RESTARTED = 1, 2, 4  # the model got a pair; it did not use it; the model started again with it


class ClockData:
    """What the clock model of one open gets, for each buffer. The capture thread packs one row, and a thread of its own writes. The
    product parses the metadata; this reads the result. In the kind `driver`, the product reads no metadata, so there is no PTS."""

    def __init__(self, source, path: Path):
        self.source, self.path = source, Path(path)
        self.queue, self.thread, self.rows = queue.SimpleQueue(), None, bytearray()
        self.hooked, self.parts, self.pair = None, {}, None
        self.count = self.cost_ns = self.most_ns = 0
        self._on_buffer, self._read_meta, self._close = source._on_buffer, source._read_meta, source.close
        source._on_buffer, source._read_meta, source.close = self.on_buffer, self.read_meta, self.close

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
        pts = self.parts.pop(buffer.sequence, None)
        self.rows += CLOCK_ROW.pack(buffer.sequence, arrival_ns, buffer.timestamp.tv_sec * 1_000_000_000 + buffer.timestamp.tv_usec * 1000,
                                    -1 if pts is None else pts, stc, ns, bits)
        self.count += 1
        if self.count % 500 == 0:
            self._hand_over()
        cost = time.perf_counter_ns() - began
        self.cost_ns, self.most_ns = self.cost_ns + cost, max(self.most_ns, cost)

    def _hand_over(self) -> None:
        self.queue.put(bytes(self.rows))
        self.rows.clear()
        if self.thread is None:
            self.thread = threading.Thread(target=self._write, name="clock data", daemon=True)
            self.thread.start()

    def _write(self) -> None:
        with self.path.open("ab") as file:
            while (rows := self.queue.get()) is not None:
                file.write(rows)
                file.flush()

    def close(self, *arguments, **options) -> None:
        try:
            self._close(*arguments, **options)
        finally:
            if self.count:
                self._hand_over()
                self.queue.put(None)
                self.thread.join(1.0)  # the main process waits 3 s for the camera process
                self.thread = None
                facts = dict(rows=self.count, cost_us=round(self.cost_ns / self.count / 1000, 1), most_us=round(self.most_ns / 1000, 1))
                self.path.with_suffix(".json").write_text(json.dumps(facts))
                self.count = 0


def clocked_source(make, folder, start: int, labels: dict, config):
    """A `source_factory`: the source of `make` with `ClockData`."""
    source = make(config)
    ClockData(source, Path(folder) / f"clock-{start}-{labels[config.camera_id]}.bin")
    return source


def read_clock(path: Path) -> list[tuple]:
    data = Path(path).read_bytes()
    return list(CLOCK_ROW.iter_unpack(data[:len(data) // CLOCK_ROW.size * CLOCK_ROW.size]))


def clock_facts(path: Path) -> dict:
    """The counts of a file of `ClockData`, and what the writing cost for each buffer."""
    if not Path(path).exists():
        return dict(rows=0)
    bits = Counter(row[6] for row in read_clock(path))
    cost = Path(path).with_suffix(".json")
    return dict(json.loads(cost.read_text()) if cost.exists() else {}, rows=bits.total(), pairs=bits.total() - bits[0],
                refused=sum(count for bit, count in bits.items() if bit & REFUSED),
                restarts=sum(count for bit, count in bits.items() if bit & RESTARTED))


# ----- the checks that the night does not have -----

def intervals(rows, fps: float) -> dict:
    """The time between two images that follow each other, by the stamp and by the arrival, in ms. `long`: more than 1.5 of the
    period of the camera. `short`: less than half of it. `at`: the first long ones, as [s after the first row, ms]."""
    found, pairs = dict(no_time=sum(row.sample_ns is None and not row.missing for row in rows)), [
        (a, b) for a, b in zip(rows, rows[1:]) if not a.missing and not b.missing and b.source_frame_number == a.source_frame_number + 1]
    for name, key in (("stamp", "sample_ns"), ("arrival", "arrival_ns")):
        steps = [((getattr(b, key) - getattr(a, key)) / 1e6, getattr(b, key)) for a, b in pairs
                 if getattr(a, key) is not None and getattr(b, key) is not None]
        if not steps:
            found[name] = None
            continue
        values = sorted(value for value, _ in steps)
        middle, first = statistics.median(values), min(at for _, at in steps)
        long = [[round((at - first) / 1e9, 2), round(value, 2)] for value, at in steps if value > 1.5 * middle]
        found[name] = dict(median_ms=round(middle, 4), fps=round(1000 / middle, 3) if middle > 0 else None, least_ms=round(values[0], 3),
                           p1_ms=round(values[len(values) // 100], 3), p99_ms=round(values[int(len(values) * 0.99)], 3),
                           most_ms=round(values[-1], 3), long=len(long), short=sum(value < 0.5 * middle for value in values), at=long[:20])
    found["asked_ms"] = round(1000 / fps, 4)
    return found


def reasons_of(facts: dict, steps: dict, asked_s: float, ran_s: float, memory: dict | None, missing=()) -> list[str]:
    """Why the run is not reliable: the 7 points of the docstring. `facts`: of `check_camera`. `steps`: of `intervals`."""
    found = [f"{label} did not record" for label in missing]
    if ran_s < asked_s - 2:
        found.append(f"it recorded {ran_s:.0f} s of {asked_s:.0f} s")
    for label, one in facts.items():
        lost, no_time = one["sequence_lost"], steps[label]["no_time"]
        found += [f"{label}: {text}" for text, wrong in (
            (f"its states were {', '.join(one['states'])}", one["states"] != ["recording"]),
            (f"the driver lost {lost} images", lost != 0), (f"{one['skipped']} images are missing between the rows", one["skipped"] != 0),
            (f"{one['corrupt']} images are corrupt", one["corrupt"]),
            (f"{no_time} images have no time", no_time > NO_TIME_PER_CORRUPT * one["corrupt"]),
            ("its controls are not back", one["restore_ok"] is not True),
            ("a USB reservation stayed", one["usb_alt_left"] != 0)) if wrong]
    if memory is not None and memory["more_mb"] > MEMORY_LIMIT_MB:
        found.append(f"{memory['more_mb']:g} MB more memory at the end")
    return found


def spread(values: list) -> list | None:
    """[least, mean, most]"""
    known = [value for value in values if value is not None]
    return [round(min(known), 1), round(statistics.mean(known), 1), round(max(known), 1)] if known else None


# ----- the files of a recording -----

def keep_the_timing(folder: Path, kept: Path) -> list[str]:
    """Copy each file of a recording that is no video to `kept`, and compare each copy byte by byte. Gives their names."""
    names = []
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file() and not path.is_symlink() and path.suffix.lower() in (".csv", ".json"):
            target = Path(kept) / path.relative_to(folder)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            with target.open("rb") as file:
                os.fsync(file.fileno())
            if not filecmp.cmp(path, target, shallow=False):
                raise OSError(f"the copy of {path.name} is not equal")
            names.append(str(path.relative_to(folder)))
    if not any(name.endswith(".csv") for name in names):
        raise OSError("the recording has no CSV file to keep")
    return names


def delete_recording(folder: Path, inside: Path, made: list[Path]) -> int:
    """Delete one folder: one that this run made, straight in the folder of the results, with no link in it. Gives its bytes. A
    folder that is not so raises `ValueError`, and nothing is deleted."""
    folder, inside = Path(folder), Path(inside).resolve()
    if folder not in made or folder.is_symlink() or not folder.is_dir() or folder.resolve() != inside / folder.name:
        raise ValueError(f"{folder.name} is not a recording of this run")
    size = 0
    for root, folders, files in os.walk(folder, followlinks=False):
        for path in (Path(root, name) for name in [*folders, *files]):
            if path.is_symlink() or path.stat().st_dev != inside.stat().st_dev:
                raise ValueError(f"{folder.name} has a link or another file system in it")
            size += path.stat().st_size if path.is_file() else 0
    shutil.rmtree(folder)
    return size


# ----- one step -----

class FastRun(NightRun):
    TABLE = STEPS

    def __init__(self, app, system, cameras, files, part, *, facts, kept, peer=None, temperature=package_temperature,
                 zones=zones_near_a_trip, hot_s=FULL_HEAT_S, disk=disk_speed, **options):
        self.plan, self.trial, self.facts = PLANS[part[1:]], part[0] == "T", facts
        super().__init__(app, system, cameras, files, part, **{**dict(seconds=facts["seconds"], blocks=2 if self.trial else 1), **options})
        self.fps, self.clock, self.kept, self.peer = self.plan.fps, facts["clock"], Path(kept), peer
        self.temperature, self.zones, self.hot_s, self.disk = temperature, zones, hot_s, disk
        self.wanted, self.made, self.first, self.disk_mb_s = [camera.label for camera in cameras], [], None, None

    def detect(self) -> None:
        super().detect()
        for camera in list(self.cameras):
            modes = [((mode.width, mode.height), rate) for mode in self.app.manager.detected_cameras[camera.camera_id].supported_modes
                     for rate in mode.framerates]
            size = self.plan.sizes[camera.label]
            for wanted in (size, (1920, 1200)) if size == FULL else (size,):
                rate = next((rate for have, rate in modes if have == wanted and same_rate_class(rate, self.fps)), None)
                if rate is not None:
                    break
            if rate is None:
                rates = sorted({f"{have[0]}x{have[1]}@{rate:g}" for have, rate in modes})
                self.files.record(part=self.part, kind="left out", cameras={camera.label: f"no mode {size[0]}x{size[1]} at {self.fps:g} fps. "
                                                                           f"It has {', '.join(rates)}"})
                self.cameras.remove(camera)
                del self.by_label[camera.label], self.configs[camera.label]
                continue
            config = self.configs[camera.label]
            self.configs[camera.label] = config.model_copy(update=dict(
                framerate=rate, resolution=type(config.resolution)(width=wanted[0], height=wanted[1]),
                exposure_mode="CAMERA" if camera.label == GLOBAL else "MANUAL"))
        self.files.record(part=self.part, kind="modes", cameras={
            label: f"{config.resolution.width}x{config.resolution.height}@{config.framerate:g}, exposure {config.exposure_mode}"
            for label, config in self.configs.items()})

    def _request(self, name, labels, **more):
        for config in (self.configs[label] for label in labels):
            if config.resolution.width < 1280 or config.resolution.height < 720 or not same_rate_class(config.framerate, self.fps):
                raise Stopped(f"a mode at {config.framerate:g} fps is outside the plan of {self.part}")
        return HubRun._request(self, name, labels, **more)

    def _make(self):
        if not self.clock:
            return self.factory
        self._place().mkdir(parents=True, exist_ok=True)
        return partial(clocked_source, self.factory, self._place(), self.start, {camera.camera_id: camera.label for camera in self.cameras})

    def _place(self) -> Path:
        return self.kept / self.folder.name

    def _start_together(self) -> list[str]:
        """As in the night, but a refusal for bandwidth takes the next smaller set of `LEAVE_OUT`. A second trial starts with the
        cameras that the first one recorded."""
        names, tries = [label for label in self._names() if self.first is None or label in self.first["cameras"]], Counter()
        while names:
            down = self._start(names)
            if not down:
                return names
            tries.update(list(down))
            refused = [label for label, why in down.items() if why["bus"]]
            out = {label for label in down if label in refused and not self.by_label[label].usb3 or label in self.out
                   or label not in refused and tries[label] > 1}
            if any(self.by_label[label].usb3 for label in refused):
                out.add(next(label for label in LEAVE_OUT if label in names))
            self.files.record(part=self.part, kind="left out", start=self.start, cameras=down, for_good=sorted(out))
            self.files.log(f"not started: {down}; left out: {', '.join(sorted(out)) or 'none'}")
            self.problems += [f"{label} did not start: {down[label]}" for label in sorted(out - self.out)
                              if label not in refused and label in down]
            names = [label for label in names if label not in out]
            self._again()
        raise StepEnds("no camera started")

    def _recording(self, part, number):
        if number == 1:
            self.disk_mb_s = self.disk(self.folder.parent) if self.trial else self.facts["disk_mb_s"]
        else:  # a trial that lost images runs again with no clock data. In F5, only the long run then has none
            self._check_or_note()
            if self.first is None or not self.first["whole"] or not self.first["lost"]:
                return
            self.clock = False
            if self.peer is not None:
                return
        self.folder = self.folder.parent / f"{part}-{number}-{time.strftime('%Y%m%dT%H%M%S')}"
        self.folder.mkdir()
        self.made.append(self.folder)
        if part[1:] == "5B":
            self._wait_for_the_peer()
        self._record(self._start_together())

    # ----- F5: the two apps -----

    def _wait_for_the_peer(self) -> None:
        """F5B starts when F5A records."""
        end = time.monotonic() + PEER_S
        while time.monotonic() < end:
            last = next((entry for entry in reversed(entries_of(self.peer)) if entry.get("kind") in ("recording", "end", "refused")), None)
            if last is not None and last["kind"] == "recording":
                return
            time.sleep(1.0)
        raise StepEnds(f"the other app did not record in {PEER_S:g} s")

    def _close(self) -> None:
        super()._close()
        if self.take is not None:
            self.files.record(part=self.part, kind="cameras closed")

    def _peer_wrote(self, *kinds) -> bool:
        """The other app wrote one of these lines, or it ended, after this app began to record."""
        return any(entry["kind"] in (*kinds, "end", "refused") for entry in entries_of(self.peer) if entry["utc"] > self.since)

    def _peer_ended(self) -> bool:
        """F5A goes on until F5B has its recording, or until it is clear that F5B does not run."""
        if self._peer_wrote("recorded"):
            return True
        silent = not any(entry["utc"] > self.since for entry in entries_of(self.peer))
        return silent and time.time() - self.recording_since > PEER_S

    def _wait_before_the_close(self) -> None:
        """F5B closes its camera when F5A has its recording too, and F5A closes its cameras after F5B."""
        end = time.monotonic() + PEER_CLOSE_S
        while not self._peer_wrote("recorded" if self.part[1:] == "5B" else "cameras closed"):
            if time.monotonic() > end:
                self.files.log(f"the other app is not done after {PEER_CLOSE_S:g} s: close the cameras now")
                return
            time.sleep(0.2)

    # ----- the recording -----

    def _record(self, names) -> None:
        import psutil

        beside = self.part[1:] == "5A"
        self.files.log(f"record: start, {'until the other app ends' if beside else f'{self.seconds:g} s'}, with {', '.join(names)}")
        response = self.app.record_start(self.folder)
        if response.status_code != 200:
            raise StepEnds(f"the record start gave {response.status_code}: {self.files.named(response.text[:300])}")
        self.since, self.recording_since = _utc(), time.time()
        self.files.record(part=self.part, kind="recording", cameras=names, folder=self.folder.name)
        began, states, warned, samples = time.monotonic(), {label: set() for label in names}, set(), []
        cpu, heat, hot_since, ended_by, next_sample = [], [], None, None, 0.0
        most_s = self.seconds + 2 * PEER_S if beside else self.seconds
        psutil.cpu_percent(percpu=True)  # the first call gives no value
        try:
            while (now := time.monotonic() - began) < most_s:
                for label in names:
                    status = self.app.status(self.by_label[label].camera_id)
                    states[label].add(status["state"])
                    if any(item["kind"] == "corrupt_images" for item in status["warnings"] or []):
                        warned.add(label)
                self._check(names)
                if self.out & set(names):
                    ended_by = "a camera failed"
                elif self.free(self.folder) < KEEP_GB * GB:
                    ended_by = f"less than {KEEP_GB:g} GB are free"
                heat.append(self.temperature())
                near = [text for text in self.zones() if "x86_pkg_temp" not in text]
                if near or heat[-1] is None or heat[-1] >= FULL_HEAT_C:
                    hot_since = now if hot_since is None else hot_since
                    if now - hot_since > self.hot_s:
                        ended_by = f"it was hot for more than {self.hot_s:g} s: {', '.join([f'the processor at {heat[-1]} C', *near])}"
                else:
                    hot_since = None
                if now >= next_sample or ended_by:
                    next_sample = now + self.sample_s
                    cpu.append(psutil.cpu_percent(percpu=True))
                    samples.append((now, memory_mb(self._processes())))
                    self.files.log(self._state_line(now, names, cpu[-1], heat[-1], samples[-1][1]))
                if ended_by:
                    self.problems.append(f"the recording ended after {now:.0f} s: {ended_by}")
                    break
                if beside and self._peer_ended():
                    break
                time.sleep(min(self.tick_s, max(most_s - now, 0)))
        finally:
            seconds = time.monotonic() - began
            self.files.log("record: stop")
            response = self.app.record_stop()
            self.files.log(f"record: the stop gave {response.status_code}")
        if response.status_code != 200:
            raise StepEnds(f"the record stop gave {response.status_code}: {self.files.named(response.text[:300])}")
        live = {label: self.app.status(self.by_label[label].camera_id) for label in names}
        self.take = dict(names=names, states=states, warned=warned, samples=samples, seconds=seconds, answer=response.json()[0], live=live,
                         cpu=cpu, heat=heat, start=self.start, asked=seconds if beside and not ended_by else self.seconds)
        self.files.record(part=self.part, kind="recorded")
        if self.peer is not None:
            self._wait_before_the_close()

    def _state_line(self, now, names, cpu, heat, memory) -> str:
        """One line each 10 s, on the disk at once: after a freeze of the computer it is the last thing that is known."""
        cameras = []
        for label in names:
            status, data = self.app.status(self.by_label[label].camera_id), self._diagnostics(label)
            cameras.append(f"{label} {status['state']} {status.get('measured_fps')} fps, lost {data.get('sequence_lost')}, "
                           f"replaced {status.get('replaced_count')}, corrupt {data.get('error_flag_frames')}")
        return (f"recording: {now:.0f} s, {heat} C, CPU {statistics.mean(cpu):.0f} % (most {max(cpu):.0f}), {sum(memory.values()):.0f} MB, "
                f"{self.free(self.folder) / GB:.1f} GB free; {'; '.join(cameras)}")

    # ----- the checks, the copy and the delete -----

    def _after(self) -> None:
        if self.take is not None:
            self._check_or_note()
        if self.trial and self.first is not None and self.first["whole"]:
            self.files.record(part=self.part, kind="trial", **{key: self.first[key] for key in ("mb_s", "cameras", "lost")},
                              clock=self.clock, disk_mb_s=self.disk_mb_s)

    def _check_or_note(self) -> None:
        """An error of the checks is a problem, and no stop: each camera is closed and good. The recording then stays."""
        take, self.take = self.take, None
        if take is None:
            return
        try:
            self.take = take
            self._check_the_take()
        except Exception as error:  # noqa: BLE001 - see above
            self.problems.append(self.files.named(f"the checks failed, so the recording stays: {type(error).__name__}: {error}"))
        finally:
            self.take = None

    def _check_the_take(self) -> None:
        from skellycam.tests.capture.capture_session import take_files

        take, before = self.take, len(self.problems)
        facts = super()._check_the_take()
        files = take_files(self.folder)
        steps = {label: intervals(sidecar_check.read(files[self.by_label[label].camera_id][1]).rows, self.fps) for label in facts}
        memory = memory_change(take["samples"])
        reasons = reasons_of(facts, steps, take["asked"], take["seconds"], memory if self.step.memory else None,
                             [label for label in self.wanted if label not in facts])
        lost = sum(max(one["sequence_lost"] or 0, one["skipped"]) for one in facts.values())  # an image that the driver lost is in both
        sizes = {label: files[self.by_label[label].camera_id][0].stat().st_size for label in facts}
        result = dict(mb_s=round(sum(sizes.values()) / MB / take["seconds"], 2), cameras=list(facts), lost=lost)
        self.first = self.first or dict(result, whole=take["seconds"] >= take["asked"] - 2)  # else its heat or a fault ended it
        clock = {label: clock_facts(self._place() / f"clock-{take['start']}-{label}.bin") for label in facts} if self.clock else None
        self.files.record(part=self.part, kind="fast take", folder=self.folder.name, reliable=not reasons, reasons=reasons, **result,
                          seconds=round(take["seconds"], 1), intervals=steps, clock=clock, heat_c=spread(take["heat"]),
                          cpu=spread([statistics.mean(cores) for cores in take["cpu"]]), core=spread([max(cores) for cores in take["cpu"]]),
                          image_kb={label: round(sizes[label] / 1000 / one["rows"], 1) for label, one in facts.items() if one["rows"]})
        unexpected = [text for text in self.problems[before:] if not any(known in text for known in RESULTS)]
        if unexpected:
            self.files.log(f"the recording {self.folder.name} stays, because of: {'; '.join(unexpected)}")
            return
        names = keep_the_timing(self.folder, self._place())
        self.files.log(f"the copies of {len(names)} files are equal; delete the recording {self.folder.name}")
        size = delete_recording(self.folder, self.files.results.parent, self.made)
        self.files.record(part=self.part, kind="deleted", folder=self.folder.name, gb=round(size / GB, 2), kept=names)


def run_step(app, system, found: HubSet, facts: dict, files, step: str, **options) -> list[str]:
    """Run one step and close the app. Gives its problems."""
    _, buffers = paths_of_step(files.results, step)
    files.record(part=step, kind="step", text=STEPS[step].text, **facts)
    return run_part(app, system, found, files, step, make=partial(
        FastRun, buffers=buffers, facts=facts, folder=files.results.parent / step, kept=files.results.parent / "kept",
        peer=peer_of(files.results, step)), **options)


# ----- the summary -----

def markdown(results: Path) -> str:
    entries = [entry for path in (Path(results), Path(results).with_name(f"{Path(results).stem}-b{Path(results).suffix}"))
               for entry in entries_of(path)]
    out = ["| Step | Camera | Rows | Lost by the driver | Missing between rows | Corrupt | No time | Rate | Stamp ms: middle, most | Long | KB |",
           "|" + "---|" * 11]
    takes = {entry["folder"]: entry["cameras"] for entry in entries if entry.get("kind") == "take"}
    for entry in entries:
        if entry.get("kind") == "fast take":
            for label, one in takes[entry["folder"]].items():
                steps = entry["intervals"][label]
                stamp = steps["stamp"] or {}
                out.append("| " + " | ".join(map(str, (
                    entry["part"], label, one["rows"], one["sequence_lost"], one["skipped"], one["corrupt"], steps["no_time"],
                    stamp.get("fps"), f"{stamp.get('median_ms')}, {stamp.get('most_ms')}", stamp.get("long"),
                    entry["image_kb"].get(label)))) + " |")
    out.append("")
    for entry in entries:
        kind, part = entry.get("kind"), entry.get("part")
        if kind == "fast take":
            out.append(f"- {part}: {'RELIABLE' if entry['reliable'] else 'NOT RELIABLE: ' + '; '.join(entry['reasons'])}. "
                       f"{entry['seconds']:.0f} s, {entry['mb_s']} MB/s; [least, mean, most] heat {entry['heat_c']} C, CPU {entry['cpu']} %, "
                       f"busiest core {entry['core']} %")
        elif kind == "left out":
            out.append(f"- {part}, not started: {entry['cameras']}; left out: {entry.get('for_good')}")
        elif kind in ("stopped", "refused", "ended by a person"):
            out.append(f"- {part} {kind}: {entry['reason']}")
        elif kind == "end":
            out.append(f"- {part}: ended after {entry['seconds']:.0f} s. Problems: {'; '.join(entry['problems']) or 'none'}")
    return "\n".join(out)


if __name__ == "__main__":
    print(markdown(Path(sys.argv[1])))

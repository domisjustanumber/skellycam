"""The run T-UNX-221 (specs/unix-capture.md 6.3): recordings of up to 30 minutes above 30 fps with all cameras of the test straight
in the laptop. `test_v4l2_fast.py` tells how to run it, and `NightRun` of `night_run.py` starts, watches, closes and checks the cameras.

| Run | The cameras | Rate |
|---|---|---|
| F1 | all four at 1280x720 | 60 |
| F2 | all four at 1280x720 | 120 |
| F3 | the three USB 3 cameras at 1920x1080, the OV9281 at 1280x720 | 60 |
| F4 | as F3 | 120 |
| C4 | as F4, in 8 parts of up to 12 min: with a recording and with none, in turn. `corrupt_cause_run.py` has its plan. Linux only, as C5 to C7 | 120 |
| C5 | as C4, but beside the parts with no recording a small process writes to the disk what a recording writes | 120 |
| C6 | as C4, but each second recording goes to a folder in memory, and nothing of it reaches the disk | 120 |
| C7 | as C4, but 9 parts with a recording: as now, with an early write of each image, and with no `fsync` each second. `fsync_cause.py` has its plan | 120 |
| F5A and F5B | the two AR0234 and the OV9281 at 1280x720 and 120, and beside them the Global Shutter at 1280x720 and 200 | 120, 200 |

- **The cameras** come from `machine_profile.py`, with any number of cameras. The table and the next lines are for the laptop under Linux.
- **The places** (laptop port: camera): 1: OV9281, 2: AR0234 DCXIN, 3: Global Shutter, 4: AR0234 DECXIN. The DCXIN drops off port 1,
  probably because of the USB 3 link there. The OV9281 is a USB 2 camera and does not use the USB 3 wires. The cause is not proven, so
  a fault of the OV9281 can come from the port.
- **F5 has two apps.** One group has one rate (`group_rate_problem` refuses another request), and one manager takes no second
  group. So two test processes run at the same time, each with its own app, group and recording. F5A starts its cameras, then F5B
  starts the Global Shutter, and only then both record. The Global Shutter stops first, also when F5A ends early: while it streams at
  200 fps, the USB controller refuses each change of the bandwidth of another camera. A camera that stops can damage an image of each
  other one, so both recordings end before the first camera stops. When F5A ends with an error after its cameras started, it writes
  `leaving` and waits until the Global Shutter stopped.
- **T1 to T5B are trials of 60 s.** A long run takes its cameras and its length from its trial.
- **The length** is 30 minutes, or what the disk holds with `KEEP_GB` free. When that is under 15 minutes, the run has two parts of
  that length. Each part has its checks and its delete, and the result says "2 x N min, not continuous". Two parts of less than
  7.5 minutes do not start.
- **A refusal for bandwidth:** the refused camera is a USB 2 camera: it stays out. It is a USB 3 camera: the first camera of
  `LEAVE_OUT` that still runs stays out, and the others start again. The order: the camera that reserves the most goes first.
- **Exposure:** manual, 7.8 ms, which fits in 8.3 ms. The Global Shutter uses its own auto exposure: with a short manual exposure
  its images are almost black, and in auto exposure it kept 200 fps.

**What "reliable" means, written before the run.** A run is reliable when all of this is true. Else the summary gives each reason:

1. Each camera of the trial recorded for the whole time, and none failed, stalled or changed its state. F5: beside the other app. A camera
   that has no mode for the step is not in it, and the verdict names it.
2. The driver lost no image from the start to the stop of the recording.
3. The app skipped no image without a reason. The group takes the rate of its slowest camera, so the app skips images of each faster
   one. The difference of the two rates explains that number to `MOST_UNEXPLAINED` images.
4. Each camera kept its asked rate to `RATE_LIMIT`, by the arrival times of its own images.
   No time between two images is over `still_limit_ms`, by their stamps: a camera that stands still for a moment has a lower rate, and
   that rate would explain the skipped images of the others. The limit is 3 periods, and at least one period and 25 ms: at 30 fps an
   image of a good run came 15 ms late, which is 3 periods at 200 fps. The summary always gives the longest time.
5. No image is corrupt. Each other image that is decoded is not black, and no image is a copy of the one before it. The run keeps at
   most `KEPT_IMAGES` files of such images and of the images beside them.
6. Each image has a time. The one named cause of an image with no time is a corrupt image: at most 3 images for each.
7. The processes use at most 100 MB more memory in the last 5 minutes than in the first 5.
8. The controls are back and no USB reservation stays.
9. The heat did not end the run: 100 C for more than 60 s does. Only 10 s below 97 C start that time again. On a system that cannot measure
   the heat of the processor, a sign that the processor is throttled counts as 100 C. With no such sign, or with a heat sensor that did not
   move in the trial, only the trials of 60 s run (`refuse_with_no_heat_stop`). Sensors that give nothing for 60 s end a long run too.
10. Each other check of the night run holds: the CSV, equal row counts, the number of rows, the reader of the player.

A value that this system cannot measure (`NOT_MEASURED` of its module, see `run_platform.py`) is null and gives no reason. A run with such a
value and with no reason has the verdict "NO FAULT FOUND" with the names of these values, and `reliable` is null. Then two estimates help:
`lost_by_time`, the images that are missing by the stamps, and the warnings of the JPEG decoder for one image of each second.

**The screen.** Each recording has its state: on, off, changed (with the times), or not known. The summary has one table for each state. A
state that the system did not tell in the whole recording is "not known", and never "off".

A loss is a result and no fault of this script. After the checks, the timing files go to the folder `kept`, and the recording is
deleted, but not when a check failed that is not in `RESULTS`: then a person must look at the images.

    uv run python -m skellycam.tests.capture.fast_run <results>.jsonl

prints the summary as Markdown. When the checks of a long run failed after its line `take`, `judge <folder>` behind this command does
the checks again from the files and the lines of the run, and deletes nothing. `delete <folder>` then deletes a recording that can go.
`compare <other results>.jsonl <step>` prints the last recording of one step of both files side by side.
"""

import filecmp
import json
import os
import re
import shutil
import statistics
import struct
import subprocess
import sys
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from skellycam.core.camera.capture.camera_loop import CameraLoop
from skellycam.core.camera.capture.modes import same_rate_class
from skellycam.tests.capture.hub_corrupt_run import paths_of_step
from skellycam.tests.capture.hub_run import (
    EndedByPerson, Files, HubCamera, HubRun, HubSet, Stopped, _utc, least_mode, only_run, refuse_after_a_stop, run_part)
from skellycam.tests.capture.machine_profile import FULL, HD, cameras_of_this_machine
from skellycam.tests.capture.night_run import (
    GB, KEEP_GB, MB, MEMORY_LIMIT_MB, NightRun, Step, StepEnds, entries_of, memory_change, out_of_the_night)
from skellycam.tests.capture.run_platform import CLOCK_ROW, LINUX_MEASURES, MODULES, PAIR, REFUSED, RESTARTED, Refused, RowFile, here, safe_output
from skellycam.tests.take_recorder import sidecar_check

TEST = "T-UNX-221"
GLOBAL, OV = "Global-Shutter", "OV9281"
PLACES = {place.label: place for place in cameras_of_this_machine()}
LEAVE_OUT = tuple(place.label for place in reversed(PLACES.values()) if place.usb3)
TRIAL_S, LONG_S, LEAST_S = 60.0, 1800.0, 900.0
PART_S, PARTS, PARTS_OF = 720.0, 8, {"C7": 9}  # of a step C. C7 has three arms
TRIAL_GB = 15  # the most that a trial of four cameras writes
# the steps of `corrupt_cause_run.py`, on Linux only
CAUSE_STEPS = {"C4": "with and without a recording", "C5": "with a recording, and with other writes to the disk",
               "C6": "with a recording on the disk, and with one in memory",
               "C7": "with a recording, with an early write of each image, and with no fsync each second"}
MARGIN = 1.15  # an image can become larger than in the trial
FULL_HEAT_C, FULL_HEAT_S, COOL_C, COOL_S = 100.0, 60.0, 97.0, 10.0
# the saved runs of these cameras: 0.994 to 1.004 of the asked rate, and -2.4 to 0 images that the rates do not explain [ADR-Y9XC]
RATE_LIMIT, MOST_UNEXPLAINED = 0.01, 2.0
# F5: how long one app waits for the other: until it records, until it is done at the end, and until it records its second part
PEER_S, PEER_CLOSE_S, PEER_CHECK_S = 240.0, 60.0, 900.0
STALL_PERIODS, STALL_LATE_MS = 3.0, 25.0  # the longest time in the night run is 1.46 periods, 15 ms late [ADR-Y9XC]
SLOW_PASS = 1.25  # a camera waits at the gate for the slowest one, so a normal pass is a little longer than the period of a fast one
KEPT_IMAGES = 20
SCREEN = {True: "on", False: "off", None: "not known"}
LEFT = ("leaving", "end", "refused")  # the lines of an app of F5 that ends or that did not start
FAULTS = ("black", "broken", "repeated")  # of an image that is not marked as lost
BLOCK = 31  # images of `lost_by_time`. Odd, so that the middle is the value of one image
WATCH_S = 1.0  # the time between two reads of the watch in a recording
NO_TIME_PER_CORRUPT = 3
# the checks of `check_camera` whose failure is a result of the run. After each other one, the recording stays for a person
RESULTS = ("the driver lost no buffer", "each skipped image is a replaced one, with a warning", "rows for 90 % of the time",
           "a `sample_ns` in 9 of 10 rows (with corrupt images: in half)", "more memory at the end", "the recording ended after",
           "images are black", "images are broken", "images are repeated", "images give a decode warning")
# `reasons_of` has these checks itself. The first one counts from the open to the close, and not only in the recording
OWN = ("the driver lost no buffer", "it is `recording` to the stop", "the controls are back", "no USB reservation after the close",
       "more memory at the end")


@dataclass(frozen=True)
class Plan:
    text: str
    fps: float
    sizes: dict = field(hash=False)
    without: dict = field(default_factory=dict, hash=False)  # {label: why} of each camera that has no mode for it


def plans_of(places: dict) -> dict:
    """The steps for the cameras of a profile. Step 5 needs cameras for each of its two apps."""
    all_of_them = f"all {'four' if len(places) == 4 else len(places)}"
    hd, large = dict.fromkeys(places, HD), {label: place.large for label, place in places.items()}
    small = [label for label, place in places.items() if place.large == HD]
    full = "1080p at {} fps" + (f", the {', '.join(small)} at 720p" if small else "")

    def plan(text, fps, sizes) -> Plan:
        """A camera that has no mode for the step, by its profile, is not in it."""
        lacking = {label: f"no mode {width}x{height} at {fps:g} fps, by the profile" for label, (width, height) in sizes.items()
                   if f"{width}x{height}@{fps:g}" in places[label].lacks}
        return Plan(text, fps, {label: size for label, size in sizes.items() if label not in lacking}, lacking)
    plans = {"1": plan(f"720p at 60 fps, {all_of_them}", 60.0, hd), "2": plan(f"720p at 120 fps, {all_of_them}", 120.0, hd),
             "3": plan(full.format(60), 60.0, large), "4": plan(full.format(120), 120.0, large)}
    second = {label: place.second_app_fps for label, place in places.items() if place.second_app_fps is not None}
    if second and len(second) < len(places):
        fps = float(next(iter(second.values())))
        two = {"5A": plan("720p at 120 fps beside F5B", 120.0, {label: HD for label in places if label not in second}),
               "5B": plan(f"720p at {fps:g} fps beside F5A", fps, dict.fromkeys(second, HD))}
        plans |= two if all(one.sizes for one in two.values()) else {}
    return {number: one for number, one in plans.items() if one.sizes}


def steps_of(plans: dict) -> dict:
    steps = {f"{kind}{number}": Step(f"{'a trial of 60 s' if kind == 'T' else 'the long run'}: {plan.text}", "all",
                                     TRIAL_S if kind == "T" else LONG_S, memory=kind == "F")
             for kind in "TF" for number, plan in plans.items()}
    # `here()` would load the part of the system at the import
    if "4" in plans and MODULES.get(sys.platform) == "run_linux":
        steps |= {step: Step(f"{text}, in turn: {plans['4'].text}", "all", PART_S) for step, text in CAUSE_STEPS.items()}
    return steps


PLANS = plans_of(PLACES)
STEPS = steps_of(PLANS)


def plan_of(step: str) -> str:
    """The key of `PLANS`. Each step C has the cameras, the modes and the trial of F4."""
    return "4" if step[0] == "C" else step[1:]


# ----- before the first open: sysfs only -----

def both_files(results: Path) -> list[Path]:
    """The results of the first app and of the second app of F5."""
    stem = results.stem.removesuffix("-b")
    return [results.with_name(f"{stem}{end}{results.suffix}") for end in ("", "-b")]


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
    return next((entry for entry in reversed(entries_of(results)) if entry.get("kind") == "trial" and entry["part"] == f"T{plan_of(step)}"),
                None)


def length_of(mb_s: float, free_gb: float) -> float:
    """The seconds of a long run that writes `mb_s`."""
    return min(LONG_S, max(0.0, (free_gb - KEEP_GB) * GB / (mb_s * MARGIN * MB)))


def parts_and_seconds(mb_s: float, free_gb: float) -> tuple[int, float]:
    """(how many recordings, the length of each one) of a step F. 0: it does not start."""
    seconds = float(round(length_of(mb_s, free_gb)))
    return 1 if seconds >= LEAST_S else 2 if seconds * 2 >= LEAST_S else 0, seconds


def free_of(folder: Path) -> int:
    return shutil.disk_usage(folder).free


def cameras_of(system, labels) -> HubSet:
    """The cameras `labels`, each in its place. Raises `Refused`. It opens no node."""
    ours, system_part = [], here()
    seen = {port: (usb_id, camera) for camera in system_part.scan(system) for port, usb_id in [system_part.port_and_id(camera)] if port}
    for label in labels:
        place = PLACES[label]
        found_id, camera = seen.pop(place.port, (None, None))
        text = system_part.product_text(camera) if camera else "no camera"
        if found_id != place.usb_id or place.product is not None and text != place.product:
            raise Refused(f"{label} is not at {place.port}. Found there: {text}")
        now = system_part.speed_of(system, camera)
        if now != place.speed:
            raise Refused(f"{label} at {place.port} runs at {now:g} Mbit/s, not at {place.speed}: push both plugs in fully")
        ours.append(HubCamera(label=label, camera_id=camera.camera_id, usb_id=place.usb_id, port=place.port, usb3=place.usb3,
                              path=camera.path, meta_path=camera.meta_path,
                              **system_part.usb_facts(system, camera, f"{label} at {place.port}")))
    return HubSet("none", ours, {port: system_part.alt_paths(system, camera) for port, (_, camera) in seen.items()})


def refuse_with_no_heat_stop(results: Path, step: str) -> None:
    """No long run without a way to end it when the computer is too hot. A trial of 60 s can run where the system cannot measure the heat."""
    unknown, long = "heat" in here().NOT_MEASURED, step[0] in "FC"
    why = here().no_heat_stop()
    if why is None and unknown and long:
        trial = next((entry for entry in reversed(entries_of(results)) if entry.get("kind") == "fast take" and entry["part"] == f"T{plan_of(step)}"), None)
        heat = trial and trial["heat_c"]
        if not heat or heat[0] == heat[2]:
            why = f"the heat sensor gave one number in the whole trial T{plan_of(step)} ({heat[0] if heat else None} C), so it can be a fixed number"
    if why and (long or not unknown):
        raise Refused(f"{why}: only the trials of 60 s can run" if unknown else why)


def why_no_step(step: str) -> str:
    if step in CAUSE_STEPS and MODULES.get(sys.platform) != "run_linux":
        return (f"step {step} runs on Linux only: it counts the corrupt images by the error flag of the Linux driver, and "
                f"{'Windows' if sys.platform == 'win32' else sys.platform} has none")
    return f"{step!r} is no step; the steps are {', '.join(STEPS)}"


def check_step(system, results: Path, step: str, proc: str = "/proc", free=free_of, not_back=frozenset()) -> tuple[HubSet, dict]:
    """(the cameras, the facts of the step). `Refused` when the step cannot start. It opens no node. `not_back`: the cameras with controls
    that a dead run changed. They stay closed, and `closed` of the facts names them: also those that were closed in the trial."""
    if step not in STEPS:
        raise Refused(why_no_step(step))
    peer, plan, trial = peer_of(results, step), PLANS[plan_of(step)], None
    for path in both_files(results):  # a stop of one app also holds for each step of the other
        refuse_after_a_stop(path, TEST, beside=f"{step[0]}5{'B' if step[2:] == 'A' else 'A'}" if path == peer else None)
    free_gb = free(results.parent) / GB
    facts = dict(seconds=TRIAL_S, parts=1, clock=True, free_gb=round(free_gb, 1))
    out = {why.split(" is out")[0] for path in both_files(results) for why in out_of_the_night(path).values()}
    labels = [label for label in plan.sizes if label not in out and label not in not_back]
    if step[0] == "C" and out & set(plan.sizes):
        raise Refused(f"step {step} compares parts with the same cameras, and {', '.join(sorted(out))} failed before")
    if step[0] == "C" and set(not_back) & set(plan.sizes):
        raise Refused(f"step {step} compares parts with the same cameras, and the controls of {', '.join(sorted(not_back))} are not back")
    if step[0] in "FC":
        trial = trial_of(results, step)
        if trial is None:
            raise Refused(f"step {step} needs a good trial T{plan_of(step)} in the same results file")
        beside = trial_of(peer, f"F5{'B' if step[2] == 'A' else 'A'}") if peer else None
        if peer and beside is None:
            raise Refused(f"step {step} needs a good trial of the other app, in {peer.name}")
        mb_s = trial["mb_s"] + (beside["mb_s"] if beside else 0)
        labels = [label for label in labels if label in trial["cameras"]]
        parts, seconds = parts_and_seconds(mb_s, free_gb)
        facts |= dict(seconds=seconds, mb_s=mb_s, disk_mb_s=trial["disk_mb_s"])
        if step[0] == "C":
            facts |= dict(seconds=min(PART_S, facts["seconds"]), parts=PARTS_OF.get(step, PARTS))
        elif parts != 1:
            facts["parts"] = 2
        if facts["seconds"] * 2 < LEAST_S:
            raise Refused(f"step {step} writes {mb_s:.0f} MB/s, and {free_gb:.0f} GB are free: with {KEEP_GB:g} GB kept, that is only "
                          f"2 x {facts['seconds'] / 60:.0f} minutes. Ask the user")
        if trial["disk_mb_s"] < 2 * mb_s:
            raise Refused(f"the disk writes {trial['disk_mb_s']} MB/s, and step {step} needs 2 times {mb_s:.0f} MB/s")
    elif free_gb < KEEP_GB + (trial_gb := TRIAL_GB * max(1, len(labels) / 4)):
        raise Refused(f"{free_gb:.0f} GB are free, and a trial can write {trial_gb:.0f} GB: {KEEP_GB:g} GB must stay")
    if step[0] == "C" and labels != list(plan.sizes):
        raise Refused(f"step {step} needs all its cameras, and the trial had only {', '.join(labels)}")
    if not labels:
        raise Refused(f"step {step} has no camera left: {', '.join(sorted(out | set(not_back)))} failed before, or the controls are not back")
    refuse_with_no_heat_stop(results, step)
    found = cameras_of(system, labels)
    if peer:  # the other app opens these cameras, before or after this check
        theirs = {PLACES[label].port for label in PLANS["5B" if step[1:] == "5A" else "5A"].sizes}
        found = HubSet(found.hub, found.cameras, {port: paths for port, paths in found.neighbours.items() if port not in theirs})
    here().refuse_when_in_use(system, found, proc)
    closed = set(not_back) | set((trial or {}).get("closed", ()))
    return found, dict(facts, left_out=[label for label in plan.sizes if label not in labels],
                       closed=[label for label in plan.sizes if label in closed and label not in labels])


def disk_speed(folder: Path, size_mb: int = 1000) -> float:
    """The MB/s of the disk, with the time until the data is on it. The file is new, and it goes again."""
    path, block, began = Path(folder) / f"disk-speed-{os.getpid()}.tmp", os.urandom(8_000_000), time.monotonic()
    file = path.open("xb")
    try:
        with file:
            for _ in range(size_mb // 8):
                file.write(block)
            file.flush()
            os.fsync(file.fileno())
            return round(size_mb // 8 * 8 / (time.monotonic() - began), 1)
    finally:  # after the close: Windows deletes no open file
        path.unlink()


# ----- the slow passes of the camera loop, in the camera process -----

STEPS_OF_A_PASS = ("gate", "camera", "recorder", "ring", "log", "diagnostics", "updates", "other")
PASS_ROW = struct.Struct("<Iq10i")  # the number of the image, the end in ns, in us: the time, each step, the control calls beside it


class PassData:
    """Each image of the camera loop that took too long, with the time of each step, in one row. The product does not change: this puts
    a timer around some methods of the one loop of this process, and the loop itself counts its waits at the gate and for the camera.
    A row says why the app skipped images: the camera with the longest step that is not `gate` held each other one at the gate. That step
    can be `camera`: its image came late. So a pass is slow without the wait for the camera, or by its whole time."""

    def __init__(self, loop, path: Path, period_ns: float):
        self.loop, self.file, self.period_ns = loop, RowFile(path), period_ns
        self.spent, self.last, self.control = Counter(), None, (0, 0)
        self._process, self._give = loop._process, loop.take.give
        self._diagnostics, self._updates = loop._publish_diagnostics, loop._check_updates
        loop._process, loop.take.give = self.process, self.timed("recorder", self._give)
        loop._publish_diagnostics = self.timed("diagnostics", self._diagnostics)
        loop._check_updates = self.timed("updates", self._updates)
        loop._log_drops = self.timed("log", loop._log_drops)  # its line can wait for the disk
        self.writer = None
        self.file.path.touch()  # no file: not measured

    def timed(self, step: str, call):
        clock, spent, loop_thread = time.perf_counter_ns, self.spent, threading.get_ident()

        def run(*arguments, **options):
            began = clock()
            try:
                return call(*arguments, **options)
            finally:
                if threading.get_ident() == loop_thread:  # the control thread also sends the diagnostics
                    spent[step] += clock() - began
        return run

    def watch_controls(self, source) -> None:
        """The control thread calls the driver at the same time as the loop. So its calls are no step, but a sign beside it."""
        call, clock = source.set_controls, time.perf_counter_ns

        def run(*arguments, **options):
            began = clock()
            self.control = began, 0
            try:
                return call(*arguments, **options)
            finally:
                self.control = began, clock()
        source.set_controls = run

    def process(self, frame, *arguments, **options) -> None:
        if self.loop.ring_writer is not self.writer:  # new at each open
            self.writer = self.loop.ring_writer
            self.writer.write = self.timed("ring", self.writer.write)
        self._process(frame, *arguments, **options)
        now, gate, camera = time.perf_counter_ns(), self.loop.gate_total_ns, self.loop.read_total_ns
        if self.last is not None:
            began, old_gate, old_camera = self.last
            total, steps = now - began, dict(self.spent, gate=gate - old_gate, camera=camera - old_camera)
            if total - steps["camera"] > SLOW_PASS * self.period_ns or total > 1.5 * self.period_ns:
                steps["other"] = total - sum(steps.values())
                start, end = self.control
                beside = max(0, min(end or now, now) - max(start, began)) if start else 0
                self.file.add(PASS_ROW.pack(frame.source_frame_number & 0xFFFFFFFF, now, *(
                    min(value // 1000, 2**31 - 1) for value in (total, *(steps.get(step, 0) for step in STEPS_OF_A_PASS), beside))))
        self.last = now, gate, camera
        self.spent.clear()


def loop_of_this_call():
    """The camera loop that calls the source factory now, or None."""
    frame = sys._getframe(1)
    while frame is not None:
        if isinstance(loop := frame.f_locals.get("self"), CameraLoop):
            return loop
        frame = frame.f_back
    return None


def read_passes(path: Path) -> list[dict]:
    data = Path(path).read_bytes() if Path(path).exists() else b""
    return [dict(number=number, end_ns=end_ns, total=total, beside=beside, **dict(zip(STEPS_OF_A_PASS, steps)))
            for number, end_ns, total, *steps, beside in PASS_ROW.iter_unpack(data[:len(data) // PASS_ROW.size * PASS_ROW.size])]


def pass_facts(path: Path, rows) -> dict:
    """The slow passes in the recording: how many, by their longest step, and the longest ones as [s after the first row, ms, step, ms of
    that step, ms of a control call beside it]. `slow` is None when they were not measured. The number of the image joins a pass
    and its row: the CSV counts its times from the start of the recording."""
    if not rows or not Path(path).exists():
        return dict(slow=None, by_step={}, longest=[])
    times = {row.source_frame_number: row.arrival_ns - rows[0].arrival_ns for row in rows if row.source_frame_number is not None}
    found = [one for one in read_passes(path) if one["number"] in times]
    step = {id(one): max(STEPS_OF_A_PASS, key=one.get) for one in found}
    return dict(slow=len(found), by_step=dict(Counter(step.values())), longest=[
        [round(times[one["number"]] / 1e9, 3), one["total"] / 1000, step[id(one)], one[step[id(one)]] / 1000, one["beside"] / 1000]
        for one in sorted(found, key=lambda one: -one["total"])[:20]])


def clocked_source(make, folder, start: int, labels: dict, clock: bool, config):
    """A `source_factory`: the source of `make` with `PassData` around the loop that calls it, and with `clock` also `ClockData`. The main
    process waits 3 s for a camera process that ends. So both files get their last rows in one second."""
    source, loop, name = make(config), loop_of_this_call(), f"{start}-{labels[config.camera_id]}.bin"
    data = [here().ClockData(source, Path(folder) / f"clock-{name}")] if clock else []
    if loop is not None:
        passes = getattr(loop, "pass_data", None)  # a reopen gives a new source to the same loop
        if passes is None:
            passes = loop.pass_data = PassData(loop, Path(folder) / f"passes-{name}", 1e9 / config.framerate)
        passes.watch_controls(source)
        data.append(passes.file)
    close = source.close

    def close_all(*arguments, **options):
        try:
            close(*arguments, **options)
        finally:
            until = time.monotonic() + 1.0
            for one in data:
                one.close(until)
    source.close = close_all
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
    return dict(json.loads(cost.read_text()) if cost.exists() else {}, rows=bits.total(), pairs=sum(count for bit, count in bits.items() if bit & PAIR),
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


def still_limit_ms(fps: float) -> float:
    return max(STALL_PERIODS * 1000 / fps, 1000 / fps + STALL_LATE_MS)


def stalls(rows, fps: float) -> dict:
    """`longest`: the longest time between two images, by their stamps, as [s after the first row, ms]. `over`: each one over the limit.
    The numbers between the two rows are images that came, and each takes one period off."""
    period, own = 1e9 / fps, [row for row in rows if row.sample_ns is not None and row.source_frame_number is not None]
    times = [(b.sample_ns - a.sample_ns - (b.source_frame_number - a.source_frame_number - 1) * period, b) for a, b in zip(own, own[1:])]
    found = [[round((b.sample_ns - own[0].sample_ns) / 1e9, 2), round(time_ns / 1e6, 1)] for time_ns, b in times]
    limit = still_limit_ms(fps)
    return dict(limit_ms=round(limit, 1), longest=max(found, key=lambda one: one[1], default=None),
                over=[one for one in found if one[1] > limit])


def lost_by_time(rows) -> int | None:
    """How many images are missing by the stamps: an estimate for a system that gives no number of lost images. One gap tells little: the
    stamps under Linux come in steps of 4 ms, so at 120 fps a good gap is 8 or 12 ms. So this takes the images in blocks. In a block, the
    middle of (the images that the time asks for) - (the images that came) has no jitter. Each lost image makes this number larger by one in
    all blocks after it. `level` follows the slow drift of the camera clock. The period is the middle of the slopes of the blocks. An image
    that came and that the app skipped is not lost: its number is in the count. A loss in the first 15 or the last 15 images does not
    show: it is less than half of a block."""
    own = [row for row in rows if row.sample_ns is not None and row.source_frame_number is not None]
    if len(own) < 2 * BLOCK:
        return None
    points = [(row.source_frame_number - own[0].source_frame_number, row.sample_ns - own[0].sample_ns) for row in own]
    blocks = [points[at:at + BLOCK] for at in (*range(0, len(points) - BLOCK, BLOCK), len(points) - BLOCK)]
    period = statistics.median(statistics.linear_regression(*zip(*block)).slope for block in blocks)
    if period <= 0:
        return None
    lost, level = 0, None
    for block in blocks:
        late = statistics.median(time_ns / period - number for number, time_ns in block) - lost
        level = late if level is None else level
        new = round(late - level)
        lost, level = lost + new, level + (late - new - level) / 4
    return max(0, lost)


def losses(rows: dict, lost: dict) -> dict:
    """{label: what the camera gave and what the app skipped}. `rows`: of each camera of one recording. `lost`: the images that the
    driver lost in it, or None. The rate comes from the numbers and the arrival times of the images of the camera itself."""
    found = {}
    for label, own in rows.items():
        own = [row for row in own if row.source_frame_number is not None]
        seconds = (own[-1].arrival_ns - own[0].arrival_ns) / 1e9 if len(own) > 1 else 0.0
        span = own[-1].source_frame_number - own[0].source_frame_number if own else 0
        found[label] = dict(lost=lost[label], lost_by_time=lost_by_time(own) if lost[label] is None else None,
                            rate=round(span / seconds, 4) if seconds > 0 else None, seconds=seconds, not_in_a_row=span + 1 - len(own) if own else 0)
    slowest = min((one["rate"] for one in found.values() if one["rate"] is not None), default=0.0)
    for one in found.values():
        explained = ((one["rate"] or 0.0) - slowest) * one.pop("seconds")
        one["explained"] = round(explained, 1)
        one["unexplained"] = round(one["not_in_a_row"] - (one["lost"] or 0) - explained, 1)
    return found


def image_faults(video: Path, rows, size: tuple[int, int], fps: float) -> dict:
    """Read the images that are not marked as lost. Decode one for each second, and each one that is small for this camera, as a black
    one is. Compare two images in a row when they have an equal number of bytes. `at`: the first rows with a fault."""
    import cv2
    import numpy

    good = [(number, row) for number, row in enumerate(rows) if not row.missing]
    found, looked_at = dict(decoded=0, **dict.fromkeys(FAULTS, 0), at=[]), []
    if not good:
        return found
    small = statistics.median(row.byte_size for _, row in good) / 2

    def fault(name, number):
        found[name] += 1
        found["at"] += [[name, number]] if len(found["at"]) < 20 else []

    with Path(video).open("rb") as file:
        def data(row):
            file.seek(row.byte_offset)
            return file.read(row.byte_size)
        before = None, None
        for index, (number, row) in enumerate(good):
            if before[0] == number - 1 and before[1].byte_size == row.byte_size and data(before[1]) == data(row):
                fault("repeated", number)
            before = number, row
            if index % max(1, round(fps)) and row.byte_size >= small:
                continue
            found["decoded"] += 1
            looked_at.append((number, row))
            image = cv2.imdecode(numpy.frombuffer(data(row), numpy.uint8), cv2.IMREAD_COLOR)
            if image is None or image.shape[1::-1] != size:
                fault("broken", number)
            elif int(image.max()) <= 2:  # as `is_black` of the night run
                fault("black", number)
    if "error_flag_frames" in here().NOT_MEASURED:  # else the driver marks a corrupt image
        warnings = decode_warnings(video, looked_at)
        found["decode_warnings"] = len(warnings)
        found["at"] += [["decode warning", number] for number in warnings][:20 - len(found["at"])]
    return found


DECODE = """
import json, os, sys
import cv2, numpy
with open(sys.argv[1], "rb") as file:
    for number, at, size in json.load(sys.stdin):
        os.write(2, f"\\nimage {number}\\n".encode())
        file.seek(at)
        cv2.imdecode(numpy.frombuffer(file.read(size), numpy.uint8), cv2.IMREAD_COLOR)
"""


def decode_warnings(video: Path, rows: list[tuple]) -> dict:
    """{the number of a row: the warnings of libjpeg} for the images `rows`, as (number, row). OpenCV writes the warnings to the error output
    of its process only, so a child process decodes. That also works where OpenCV has its own C runtime."""
    done = subprocess.run([sys.executable, "-c", DECODE, str(video)], text=True, errors="replace", capture_output=True, check=True,
                          input=json.dumps([[number, row.byte_offset, row.byte_size] for number, row in rows]))
    found = {}
    for part in done.stderr.split("\nimage ")[1:]:
        number, _, text = part.partition("\n")
        if text.strip():
            found[int(number)] = " ".join(text.split())
    return found


class HeatLimit:
    """100 C for more than `limit_s` ends a recording. The time goes on until `COOL_S` in a row are below `COOL_C`: one lower value
    between two hot ones does not start it again."""

    def __init__(self, limit_s: float):
        self.limit_s, self.hot_since, self.cool_since = limit_s, None, None

    def over(self, now: float, celsius: float | None, near, unknown_is_hot: bool = True) -> bool:
        """`near`: the other zones near their critical trip. A temperature that cannot be read counts as hot, but not in a trial on a system
        that does not measure it: there only `near` counts."""
        if near or (unknown_is_hot if celsius is None else celsius >= FULL_HEAT_C):
            self.cool_since = None
            self.hot_since = now if self.hot_since is None else self.hot_since
            return now - self.hot_since > self.limit_s
        if celsius is not None and celsius >= COOL_C:
            self.cool_since = None
        elif self.cool_since is None:
            self.cool_since = now
        elif now - self.cool_since >= COOL_S:
            self.hot_since = None
        return False


def reasons_of(facts: dict, steps: dict, asked_s: float, ran_s: float, memory: dict | None, missing=(), problems=()) -> list[str]:
    """Why the run is not reliable: the points of the docstring. `facts`: of `check_camera`, `losses` and `stalls`, with `asked_fps`.
    `steps`: of `intervals`. `problems`: of the recording, of its images and of the checks of the night run."""
    unknown = here().NOT_MEASURED
    found = [f"{label} did not record" for label in missing]
    if ran_s < asked_s - 2:
        found.append(f"it recorded {ran_s:.0f} s of {asked_s:.0f} s")
    for label, one in facts.items():
        rate, no_time = one["rate"], steps[label]["no_time"]
        found += [f"{label}: {text}" for text, wrong in (
            (f"its states were {', '.join(one['states'])}", one["states"] != ["recording"]),
            (f"the driver lost {one['lost']} images in the recording", one["lost"] != 0 and "sequence_lost" not in unknown),
            (f"about {one.get('lost_by_time')} images are missing by its time gaps", "sequence_lost" in unknown and one.get("lost_by_time")),
            (f"the app skipped {one['unexplained']} images that its rate does not explain", one["unexplained"] > MOST_UNEXPLAINED),
            (f"its rate was {rate} fps, not {one['asked_fps']:g}", rate is None or abs(rate / one["asked_fps"] - 1) > RATE_LIMIT),
            (f"it stood still {len(one['stalls']['over'])} times, [s, ms]: {one['stalls']['over'][:5]}", one["stalls"]["over"]),
            (f"{one['corrupt']} images are corrupt", one["corrupt"]),
            (f"{no_time} images have no time", no_time > NO_TIME_PER_CORRUPT * one["corrupt"]),
            ("its controls are not back", one["restore_ok"] is not True),
            ("a USB reservation stayed", one["usb_alt_left"] != 0 and "usb_alt" not in unknown)) if wrong]
    if memory is not None and memory["more_mb"] > MEMORY_LIMIT_MB:
        found.append(f"{memory['more_mb']:g} MB more memory at the end")
    return found + [text for text in problems if text not in found and not any(own in text for own in OWN)]


def screen_facts(seen: list) -> dict:
    """`seen`: [s from the start of the recording, on] at the start and at each change. A state that is not known at one time makes the state
    of the whole recording not known: it is never "off" by a guess."""
    states = {on for _, on in seen}
    return dict(state="not known" if None in states or not states else "changed" if len(states) > 1 else "on" if True in states else "off", seen=seen)


def screen_text(entry: dict) -> str:
    """`entry`: a line `fast take`."""
    facts = entry.get("screen") or screen_facts([])
    if facts["state"] == "changed":
        return "screen " + ", ".join(f"{'on' if on else 'off'} at {seconds:g} s" for seconds, on in facts["seen"])
    return f"screen {facts['state']}"


def verdict_of(reasons: list[str]) -> bool | None:
    """The value `reliable`. None: no fault, and this system could not measure everything."""
    return False if reasons else None if here().NOT_MEASURED else True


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
            with target.open("rb+") as file:  # Windows needs the right to write for this
                os.fsync(file.fileno())
            if not filecmp.cmp(path, target, shallow=False):
                raise OSError(f"the copy of {path.name} is not equal")
            names.append(str(path.relative_to(folder)))
    if not any(name.endswith(".csv") for name in names):
        raise OSError("the recording has no CSV file to keep")
    return names


def keep_faulty(video: Path, rows, at: list, kept: Path, label: str, room: int) -> int:
    """Copy the images of the faults `at` of `image_faults`, and the image before and after each, to the folder `kept` of the results.
    At most `room` files. Gives their number."""
    beside = dict.fromkeys(number for _, middle in at for number in (middle, middle - 1, middle + 1) if 0 <= number < len(rows))
    wanted = list(beside)[:room]
    Path(kept).mkdir(parents=True, exist_ok=True)
    with Path(video).open("rb") as file:
        for number in wanted:
            file.seek(rows[number].byte_offset)
            (Path(kept) / f"{label}-row-{number}.jpg").write_bytes(file.read(rows[number].byte_size))
    return len(wanted)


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
    TABLE, kept_images = STEPS, KEPT_IMAGES
    saves = True  # this part has a recording

    def __init__(self, app, system, cameras, files, part, *, facts, kept, peer=None, temperature=None, zones=None,
                 screen=None, hot_s=FULL_HEAT_S, disk=disk_speed, **options):
        self.plan, self.trial, self.facts = PLANS[plan_of(part)], part[0] == "T", facts
        super().__init__(app, system, cameras, files, part, **{**dict(seconds=facts["seconds"], blocks=max(2, facts["parts"])), **options})
        self.fps, self.clock, self.kept, self.peer = self.plan.fps, facts["clock"], Path(kept), peer
        self.temperature, self.zones = temperature or here().package_temperature, zones or here().zones_near_a_trip
        self.hot_s, self.disk, self.screen = hot_s, disk, screen or here().screen_on
        self.screen()  # Windows then has time to tell the first state
        self.screens = []  # the state in each checked recording
        self.wanted, self.made, self.first, self.disk_mb_s = [camera.label for camera in cameras], [], None, None
        self.whole = False  # the last part ended as planned, and its checks are done
        self.ready_at = None  # F5A: when its cameras were ready, until the other app stopped
        self.parts, self.number, self.takes = facts["parts"], 0, []  # `takes`: (seconds, reliable) of each checked recording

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
                exposure_mode="CAMERA" if PLACES[camera.label].auto_exposure else "MANUAL"))
        self.files.record(part=self.part, kind="modes", cameras={
            label: f"{config.resolution.width}x{config.resolution.height}@{config.framerate:g}, exposure {config.exposure_mode}"
            for label, config in self.configs.items()})

    def _base_mode(self, modes) -> tuple | None:
        return least_mode(modes)

    def _request(self, name, labels, **more):
        for config in (self.configs[label] for label in labels):
            if config.resolution.width < 1280 or config.resolution.height < 720 or not same_rate_class(config.framerate, self.fps):
                raise Stopped(f"a mode at {config.framerate:g} fps is outside the plan of {self.part}")
        return HubRun._request(self, name, labels, **more)

    def _make(self):
        place = self._data_place()
        place.mkdir(parents=True, exist_ok=True)
        labels = {camera.camera_id: camera.label for camera in self.cameras}
        return partial(clocked_source, self.factory, place, self.start, labels, self.clock)

    def _data_place(self) -> Path:
        """Where the camera processes write while they stream."""
        return self._place()

    def _place(self) -> Path:
        return self.kept / self.folder.name

    def _others_stream(self, label) -> bool:
        return self.part[1:] == "5B" or super()._others_stream(label)  # F5B starts when the cameras of F5A stream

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
        else:
            self._check_or_note()
            if not (self._second_trial() if self.trial else self._next_part(number)):
                return
        self.number, self.whole = number, False
        self.folder = self.folder.parent / f"{part}-{number}-{time.strftime('%Y%m%dT%H%M%S')}"
        if self.saves:
            self._new_folder()
        names = self._start_beside() if self.peer is not None else self._start_together()
        self._record(names)

    def _new_folder(self) -> None:
        self.folder.mkdir()
        self.made.append(self.folder)

    @property
    def record_folder(self) -> Path:
        """Where the app records."""
        return self.folder

    def _second_trial(self) -> bool:
        """A trial that lost images runs again with no clock data, to compare the two. F5 has one trial. Each long run has the clock data:
        it holds the arrival of an image that the app replaced."""
        if self.peer is not None or self.first is None or not self.first["whole"] or not self.first["lost"]:
            return False
        self.clock = False
        return True

    def _next_part(self, number: int) -> bool:
        if number > self.parts:
            return False
        if self.folder.exists() or not self.whole:
            self.problems.append(f"part {number} did not start, because part {number - 1} did not end well")
            self.over = True
            return False
        return True

    # ----- F5: the two apps -----

    def _peer_lines(self, since: str = "") -> list[dict]:
        return [entry for entry in entries_of(self.peer) if entry["utc"] > since]

    def _start_beside(self) -> list[str]:
        """F5A starts its cameras, then F5B starts the Global Shutter, then F5A records, then F5B. So no start of a camera falls in a
        recording. F5B takes the length and the parts of F5A."""
        second, limit_s = self.part[1:] == "5B", PEER_S if self.number == 1 else PEER_CHECK_S  # part 2 comes after the checks of part 1
        if second:
            self._wait_for_line("ready", limit_s, self.since if self.number > 1 else "")
        names, mark = self._start_together(), _utc()
        self.ready_at = None if second else mark
        self.files.record(part=self.part, kind="ready", cameras=names, number=self.number)
        first = self._wait_for_line("recording" if second else "ready", limit_s, mark, names)
        if second and not self.trial:
            self.seconds, self.parts = first["seconds"], first["parts"]
        return names

    def _wait_for_line(self, kind: str, limit_s: float, since: str, names=()) -> dict:
        """The line `kind` of the other app for this part. `names`: the cameras that stream here in this time."""
        end = time.monotonic() + limit_s
        while time.monotonic() < end:
            last = next((entry for entry in reversed(self._peer_lines(since)) if entry.get("kind") in (kind, *LEFT)), None)
            if last is not None and last["kind"] == kind and last["number"] == self.number:
                return last
            if last is not None and last["kind"] != kind and since:  # with no `since`, it can be of an earlier run
                raise StepEnds(f"the other app ended before its line {kind!r}")
            self._check(names)
            if self.out & set(names):
                raise StepEnds("a camera failed before the recording")
            time.sleep(0.2)
        raise StepEnds(f"the other app wrote no line {kind!r} in {limit_s:g} s")

    def run(self) -> None:
        try:
            super().run()
        finally:  # after `Stopped` the app closes with no `_close`
            self._let_the_other_stop()

    def _let_the_other_stop(self) -> None:
        """F5A ends before its recording is done. The Global Shutter streams: it must stop before these cameras."""
        if self.ready_at is None:
            return
        since, self.ready_at, end = self.ready_at, None, time.monotonic() + PEER_CLOSE_S
        self.files.record(part=self.part, kind="leaving")
        while not any(entry["kind"] in ("cameras closed", "end", "refused") for entry in self._peer_lines(since)):
            if time.monotonic() > end:
                self.problems.append(f"the other app did not stop its camera in {PEER_CLOSE_S:g} s")
                self.files.log(self.problems[-1])
                return
            time.sleep(0.2)

    def _close(self) -> None:
        self._let_the_other_stop()
        super()._close()
        if self.take is not None:
            self.files.record(part=self.part, kind="cameras closed")

    def _peer_wrote(self, *kinds) -> bool:
        """The other app wrote one of these lines after this app began to record."""
        return any(entry["kind"] in kinds for entry in self._peer_lines(self.since))

    def _peer_ends_this(self) -> str | None:
        """Why this recording ends now: "" when the other app is done as planned."""
        if self.part[1:] == "5B":  # it stops first, so F5A must not end before it
            return "the other app ended first" if self._peer_wrote("recorded", *LEFT) else None
        if self._peer_wrote("recorded"):
            return ""
        if self._peer_wrote("end", "refused") or not self._peer_lines(self.since) and time.time() - self.recording_since > PEER_S:
            return "the other app did not record"
        return None

    def _wait_before_the_close(self) -> None:
        """F5B closes its camera when F5A has its recording too, and F5A closes its cameras after F5B."""
        end, last = time.monotonic() + PEER_CLOSE_S, "recorded" if self.part[1:] == "5B" else "cameras closed"
        while not self._peer_wrote(last, *LEFT) and time.monotonic() < end:
            time.sleep(0.2)
        if not self._peer_wrote(last):
            self.problems.append(f"the other app wrote no line {last!r} after this recording")
            self.files.log(self.problems[-1])
        self.ready_at = None

    # ----- the recording -----

    def _lost(self, names, new_counts: bool = False) -> dict:
        """{label: the images that the driver lost since the open}. A camera process sends its counts once per second. `new_counts`:
        wait for the second new message of each camera, which has the counts of a later time than now."""
        end, new, before = time.monotonic() + 4.0, Counter(), {label: self._diagnostics(label).get("frames") for label in names}
        while time.monotonic() < end:
            now = {label: self._diagnostics(label).get("frames") for label in names}
            new.update(label for label in names if now[label] != before[label])
            before = now
            if all(now[label] is not None and new[label] >= (2 if new_counts else 0) for label in names):
                break
            time.sleep(0.02)
        return {label: self._diagnostics(label).get("sequence_lost") for label in names}

    def _record(self, names) -> None:
        import psutil

        beside, self.mark = self.part[1:] == "5A", len(self.problems)
        most_s = self.seconds + 2 * PEER_S if beside else self.seconds
        self.files.log(f"{'record' if self.saves else 'no recording'}: start, "
                       f"{'until the other app ends' if beside else f'{self.seconds:g} s'}, with {', '.join(names)}")
        lost = self._lost(names)
        if self.saves:
            response = self.app.record_start(self.record_folder)
            if response.status_code != 200:
                raise StepEnds(f"the record start gave {response.status_code}: {self.files.named(response.text[:300])}")
        self._time_begins()
        self.since, self.recording_since = _utc(), time.time()
        self.files.record(part=self.part, kind="recording" if self.saves else "no recording", cameras=names, folder=self.folder.name, number=self.number, parts=self.parts,
                          seconds=self.seconds)
        began, states, warned, samples = time.monotonic(), {label: set() for label in names}, set(), []
        cpu, heat, limit, ended_by, next_sample, screen = [], [], HeatLimit(self.hot_s), None, 0.0, []
        psutil.cpu_percent(percpu=True)  # the first call gives no value
        self.watch.pace(WATCH_S)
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
                elif self.free(self.folder.parent) < KEEP_GB * GB:
                    ended_by = f"less than {KEEP_GB:g} GB are free"
                heat.append(self.temperature())
                on = self.screen()
                if not screen or screen[-1][1] != on:
                    screen.append([round(now, 1), on])
                ended_by = self._look_at_the_system(heat[-1]) or ended_by
                near = [text for text in self.zones() if "x86_pkg_temp" not in text]
                if not self.trial and (unread := here().no_heat_stop()):  # sensors that fail in a long run also end it
                    near.append(unread)
                unknown_is_hot = not self.trial or "heat" not in here().NOT_MEASURED
                if limit.over(now, heat[-1], near, unknown_is_hot):
                    processor = [f"the processor at {heat[-1]} C"] if heat[-1] is not None or unknown_is_hot else []
                    ended_by = f"it was hot for more than {self.hot_s:g} s: {', '.join([*processor, *near])}"
                done = self._peer_ends_this() if self.peer is not None else None
                ended_by = ended_by or done
                if now >= next_sample or ended_by:
                    next_sample = now + self.sample_s
                    cpu.append(psutil.cpu_percent(percpu=True))
                    samples.append((now, here().memory_mb(self._processes())))
                    self._note(self._state_line(now, names, cpu[-1], heat[-1], samples[-1][1], screen[-1][1]))
                if ended_by:
                    self.problems.append(f"the recording ended after {now:.0f} s: {ended_by}")
                if ended_by or done is not None:
                    break
                time.sleep(min(self.tick_s, max(most_s - now, 0)))
            else:
                ended_by = "the other app did not end" if beside else None
                self.problems += [f"the recording ended after {now:.0f} s: {ended_by}"] if beside else []
        finally:
            seconds = time.monotonic() - began
            if self.saves:
                self.files.log("record: stop")
                response = self.app.record_stop()
                self.files.log(f"record: the stop gave {response.status_code}")
            self.watch.pace(self.watch.PERIOD_S)
            self._time_ends()
        if self.saves and response.status_code != 200:
            raise StepEnds(f"the record stop gave {response.status_code}: {self.files.named(response.text[:300])}")
        live = {label: self.app.status(self.by_label[label].camera_id) for label in names}
        after = self._lost(names, new_counts=True)
        self.take = dict(names=names, states=states, warned=warned, samples=samples, seconds=seconds, live=live,
                         began=began, answer=response.json()[0] if self.saves else None,
                         cpu=[(statistics.mean(cores), max(cores)) for cores in cpu], heat=heat, start=self.start, asked=self.seconds, ended_by=ended_by, screen=screen,
                         lost={label: None if None in (lost[label], after[label]) else after[label] - lost[label] for label in names})
        self.files.record(part=self.part, kind="recorded")
        if self.peer is not None:
            self._wait_before_the_close()

    def _time_begins(self) -> None:
        """After the start of a recording, or where it would start."""

    def _time_ends(self) -> None:
        """After the stop of a recording, or where it would stop. Also after an error."""

    def _look_at_the_system(self, celsius) -> str | None:
        """Each pass of the loop of a recording, about once a second. A text ends the recording."""

    def _note(self, line: str) -> None:
        self.files.log(line)

    def _state_line(self, now, names, cpu, heat, memory, screen) -> str:
        """One line each 10 s, on the disk at once: after a freeze of the computer it is the last thing that is known."""
        cameras = []
        for label in names:
            status, data = self.app.status(self.by_label[label].camera_id), self._diagnostics(label)
            cameras.append(f"{label} {status['state']} {status.get('measured_fps')} fps, lost {data.get('sequence_lost')}, "
                           f"replaced {status.get('replaced_count')}, corrupt {data.get('error_flag_frames')}")
        return (f"recording: {now:.0f} s, {heat} C, CPU {statistics.mean(cpu):.0f} % (most {max(cpu):.0f}), {sum(memory.values()):.0f} MB, "
                f"{self.free(self.folder.parent) / GB:.1f} GB free, screen {SCREEN[screen]}; {'; '.join(cameras)}")

    # ----- the checks, the copy and the delete -----

    def _after(self) -> None:
        if self.take is not None:
            self._check_or_note()
        if self.trial and self.first is not None and self.first["whole"]:
            self.files.record(part=self.part, kind="trial", **{key: self.first[key] for key in ("mb_s", "cameras", "lost")},
                              clock=self.clock, disk_mb_s=self.disk_mb_s, closed=self.facts.get("closed", []))
        if not self.trial:
            minutes = f"{self.seconds / 60:.3g} min"
            verdicts = {reliable for _, reliable in self.takes} | ({False} if len(self.takes) != self.parts else set())
            self.files.record(part=self.part, kind="long run", parts=len(self.takes), of=self.parts,
                              reliable=False if False in verdicts else None if None in verdicts else True,
                              not_measured=list(here().NOT_MEASURED.values()), without=self.plan.without,
                              text=f"{self.parts} x {minutes}, not continuous" if self.parts > 1 else f"{minutes}, in one recording",
                              ran_s=[seconds for seconds, _ in self.takes], screens=self.screens)

    def _check_or_note(self) -> None:
        """An error of the checks is a problem, and no stop: each camera is closed and good. The recording then stays."""
        take, self.take = self.take, None
        if take is None:
            return
        try:
            self.take = take
            self._check_the_take()
        except KeyboardInterrupt:
            raise EndedByPerson("a person ended the step in the checks of its files") from None
        except Exception as error:  # noqa: BLE001 - see above
            self.problems.append(self.files.named(f"the checks failed, so the recording stays: {type(error).__name__}: {error}"))
            self.files.record(part=self.part, kind="stays", folder=self.folder.name, reason=self.problems[-1])
        finally:
            self.take = None

    def _check_the_take(self) -> None:
        from skellycam.tests.capture.capture_session import take_files

        take, before = self.take, len(self.problems)
        facts = super()._check_the_take()
        files = take_files(self.folder)
        rows = {label: sidecar_check.read(files[self.by_label[label].camera_id][1]).rows for label in facts}
        steps = {label: intervals(own, self.fps) for label, own in rows.items()}
        room = self.kept_images
        for label, one in losses(rows, take["lost"]).items():
            config = self.configs[label]
            images = image_faults(files[self.by_label[label].camera_id][0], rows[label],
                                  (config.resolution.width, config.resolution.height), config.framerate)
            facts[label] = dict(facts[label], **one, asked_fps=config.framerate, images=images,
                                stalls=stalls(rows[label], config.framerate))
            self.problems += [f"{label}: {images[name]} images are {name}. The first rows with a fault: {images['at'][:5]}"
                              for name in FAULTS if images[name]]
            if images.get("decode_warnings"):
                self.problems.append(f"{label}: {images['decode_warnings']} of {images['decoded']} images give a decode warning. "
                                     f"The first rows with a fault: {images['at'][:5]}")
            if images["at"] and room:
                room -= keep_faulty(files[self.by_label[label].camera_id][0], rows[label], images["at"], self._place() / "faulty",
                                    label, room)
        memory = memory_change(take["samples"])
        closed = [f"{label} stayed closed, because its controls were not back" for label in self.facts.get("closed", ())]
        reasons = closed + reasons_of(facts, steps, take["asked"], take["seconds"], memory if self.step.memory else None,
                                      [label for label in self.wanted if label not in facts], self.problems[self.mark:])
        lost = sum(((one["lost_by_time"] if one["lost"] is None else one["lost"]) or 0)
                   + (round(one["unexplained"]) if one["unexplained"] > MOST_UNEXPLAINED else 0) for one in facts.values())
        sizes = {label: files[self.by_label[label].camera_id][0].stat().st_size for label in facts}
        result = dict(mb_s=round(sum(sizes.values()) / MB / take["seconds"], 2), cameras=list(facts), lost=lost)
        whole = not take["ended_by"] and take["seconds"] >= take["asked"] - 2
        self.first, self.whole = self.first or dict(result, whole=whole), whole
        self.takes.append((round(take["seconds"], 1), verdict_of(reasons)))
        screen = screen_facts(take["screen"])
        self.screens.append(screen_text(dict(screen=screen)))
        clock = {label: clock_facts(self._place() / f"clock-{take['start']}-{label}.bin") for label in facts} if self.clock else None
        passes = {label: pass_facts(self._place() / f"passes-{take['start']}-{label}.bin", rows[label]) for label in facts}
        self.files.record(part=self.part, kind="fast take", passes=passes, folder=self.folder.name, reliable=verdict_of(reasons), reasons=reasons,
                          not_measured=list(here().NOT_MEASURED.values()), measures=here().MEASURES, without=self.plan.without, **result,
                          seconds=round(take["seconds"], 1), number=self.number, parts=self.parts, screen=screen, intervals=steps,
                          losses={label: {key: one[key] for key in (
                              "lost", "lost_by_time", "rate", "not_in_a_row", "explained", "unexplained", "stalls", "images")}
                                  for label, one in facts.items()}, clock=clock, heat_c=spread(take["heat"]),
                          cpu=spread([mean for mean, _ in take["cpu"]]), core=spread([most for _, most in take["cpu"]]),
                          image_kb={label: round(sizes[label] / 1000 / one["rows"], 1) for label, one in facts.items() if one["rows"]})
        unexpected = [text for text in self.problems[before:] if not any(known in text for known in RESULTS)]
        if unexpected:
            self.files.log(f"the recording {self.folder.name} stays, because of: {'; '.join(unexpected)}")
            self.files.record(part=self.part, kind="stays", folder=self.folder.name, reason="; ".join(unexpected))
        else:
            self._copy_and_delete()

    def _copy_and_delete(self) -> None:
        names = keep_the_timing(self.folder, self._place())
        here().sync_all(self._place())  # also the clock data, which is there only
        self.files.log(f"the copies of {len(names)} files are equal; delete the recording {self.folder.name}")
        size = delete_recording(self.folder, self.files.results.parent, self.made)
        self.files.record(part=self.part, kind="deleted", folder=self.folder.name, gb=round(size / GB, 2), kept=names)


def run_step(app, system, found: HubSet, facts: dict, files, step: str, **options) -> list[str]:
    """Run one step and close the app. Gives its problems."""
    from skellycam.tests.capture.corrupt_cause_run import CauseRun  # it imports this module

    _, buffers = paths_of_step(files.results, step)
    files.record(part=step, kind="step", text=STEPS[step].text, **facts)
    return run_part(app, system, found, files, step, make=partial(
        CauseRun if step[0] == "C" else FastRun, buffers=buffers, facts=facts, folder=files.results.parent / step, kept=files.results.parent / "kept",
        peer=peer_of(files.results, step)), **options)


# ----- the same checks later, for a long recording that stayed because its checks failed -----

# the state lines are `_state_line`
NOT_LIVE = ("the heat and the CPU are of the log lines of each 10 s, the CPU in whole %",
            "the memory is the sum of all processes in whole MB, from the same lines",
            "the screen is of the same lines, so a change shows up to 10 s late",
            "the images that the driver lost are counted from the first of these lines to the close",
            "the states, the warnings, the counts of the stop answer, the controls and the USB reservation are those of the line `take` of the run")
STATE = re.compile(r"(\S+) recording: (\d+) s, (\S+) C, CPU (\d+) % \(most (\d+)\), (\d+) MB, [^;]*; (.*)")
LIVE_PROBLEMS = ("the recording ended after", "the other app")  # these are not found again in the files


class JudgedFiles(Files):
    """Each line has the facts that are not from the live run."""

    def record(self, **data) -> None:
        super().record(**data, judged=NOT_LIVE)


class JudgedRun(FastRun):
    """The run of one long recording, from its files and its lines. It has no app, opens no node and deletes nothing."""

    def __init__(self, results: Path, name: str):
        entries, folder = entries_of(results), Path(results).parent / name
        at = next((number for number, entry in enumerate(entries) if entry.get("kind") == "recording" and entry["folder"] == name
                   and entry["part"][0] == "F"), None)
        if at is None or folder.is_symlink() or not folder.is_dir():
            raise Refused(f"{name} is no recording of a long run in {Path(results).name}")
        recording, part = entries[at], entries[at]["part"]

        def line(kind, among):
            found = next((entry for entry in among if entry.get("kind") == kind and entry["part"] == part), None)
            if found is None:
                raise Refused(f"the run of {name} has no line {kind!r}: it cannot be judged")
            return found
        after, before = entries[at + 1:], entries[at::-1]
        end, take, step, asked = line("end", after), line("take", after), line("step", before), line("request", before)
        if take["folder"] != name:
            raise Refused(f"the run of {name} has no line 'take' for it: it cannot be judged")
        cameras, configs = self._cameras_of(folder, recording["cameras"])
        files = JudgedFiles(results, paths_of_step(results, part)[0], TEST)
        files.names = {camera.camera_id: camera.label for camera in cameras}
        super().__init__(SimpleNamespace(manager=SimpleNamespace(source_factory=None)), None, cameras, files, part,
                         buffers=paths_of_step(results, part)[1], folder=folder, kept=Path(results).parent / "kept",
                         facts=dict(seconds=float(recording["seconds"]), parts=recording["parts"], clock=step["clock"],
                                    closed=step.get("closed", [])))
        self.configs, self.wanted = configs, list(line("cameras", before)["cameras"])
        self.made, self.number, self.start, self.mark, self.clean = [folder], recording["number"], asked["start"], 0, False
        self.problems = [text for text in end["problems"] if text.startswith(LIVE_PROBLEMS)]
        self.takes = [(entry["seconds"], entry["reliable"]) for entry in entries[entries.index(step):at] if entry.get("kind") == "fast take"]
        facts, states = take["cameras"], self._states(recording["utc"], take["utc"])
        ids = {camera.camera_id: camera.label for camera in cameras}
        self.closing = SimpleNamespace(diagnostics=lambda camera_id: facts[ids[camera_id]]), set()
        self.take = dict(
            names=recording["cameras"], states={label: set(one["states"]) for label, one in facts.items()},
            warned={label for label, one in facts.items() if one["warning"]},
            samples=[(state["s"], {"all": state["mb"]}) for state in states], seconds=take["seconds"], start=self.start, asked=self.seconds,
            answer=dict(corrupt_images=[dict(camera_id=camera_id, count=facts[label]["corrupt_in_the_answer"]) for camera_id, label in ids.items()]),
            live={label: dict(replaced_count=one["replaced"], measured_fps=one["fps"]) for label, one in facts.items()},
            cpu=[state["cpu"] for state in states], heat=[state["heat"] for state in states],
            screen=[[state["s"], state["screen"]] for number, state in enumerate(states) if not number or state["screen"] != states[number - 1]["screen"]],
            ended_by=next((text for text in self.problems if text.startswith(LIVE_PROBLEMS[0])), None),
            lost={label: None if None in (one["sequence_lost"], states[0]["lost"][label]) else one["sequence_lost"] - states[0]["lost"][label]
                  for label, one in facts.items()})

    @staticmethod
    def _cameras_of(folder: Path, labels: list) -> tuple[list, dict]:
        """(the cameras, their configs) from the file `take_info.json` of the recording."""
        found = json.loads((folder / "take" / "take_info.json").read_text(encoding="utf-8"))["camera_configs"]
        cameras, configs = [], {}
        for label in labels:
            place = PLACES[label]
            (key, one), = [(key, one) for key, one in found.items() if place.usb_id == f"{one['device']['vendor_id']}:{one['device']['product_id']}"
                           and place.product in (None, one["device"]["os_name"].split(":")[0].strip())]
            asked = one["requested"]
            cameras.append(SimpleNamespace(label=label, camera_id=key[:4], usb_id=place.usb_id, port=place.port, usb3=place.usb3))
            configs[label] = SimpleNamespace(camera_index=one["device"]["os_index"], framerate=float(asked["framerate"]),
                                             resolution=SimpleNamespace(width=asked["width"], height=asked["height"]))
        return cameras, configs

    def _states(self, since: str, until: str) -> list[dict]:
        """The state lines of this recording."""
        found = [match for match in map(STATE.fullmatch, self.files.log_path.read_text(encoding="utf-8").splitlines())
                 if match and since <= match[1] <= until]
        if not found:
            raise Refused("the log has no state line of this recording: it cannot be judged")
        return [dict(s=float(match[2]), heat=None if match[3] == "None" else float(match[3]), cpu=(float(match[4]), float(match[5])),
                     mb=float(match[6]), screen={"on": True, "off": False}.get((re.search(r", screen (on|off|not known);", match[0]) or [""] * 2)[1]), lost={text.split(" ")[0]: json.loads(re.search(r"lost (\d+|None)", text)[1].replace("None", "null"))
                                                 for text in match[7].split("; ")})
                for match in found]

    def _copy_and_delete(self) -> None:
        self.clean = True
        self.files.log(f"the recording {self.folder.name} stays until the call `delete`")


def judge(results: Path, name: str) -> None:
    """Write the lines `take`, `fast take` and `long run` of the recording `name`, and the line `judged`."""
    with only_run(Files(results, test=TEST)):
        run = JudgedRun(results, name)
        run.files.log(f"judge {name} from its files")
        run._after()
        run.files.record(part=run.part, kind="judged", folder=name, problems=run.problems, can_go=run.clean)


def delete(results: Path, name: str) -> None:
    """Keep the timing files of a recording that `judge` found good to go, as after a run, and delete it."""
    with only_run(Files(results, test=TEST)):
        last = next((entry for entry in reversed(entries_of(results)) if entry.get("kind") == "judged" and entry["folder"] == name), None)
        if last is None:
            raise Refused(f"{name} is not judged")
        if not last["can_go"]:
            raise Refused(f"{name} stays: a person must look at it first: {last['problems']}")
        FastRun._copy_and_delete(JudgedRun(results, name))


# ----- the summary -----

def entries_of_both(results: Path) -> list[dict]:
    """The lines of a results file, and of the file of the second app beside it."""
    return [entry for path in (Path(results), Path(results).with_name(f"{Path(results).stem}-b{Path(results).suffix}"))
            for entry in entries_of(path)]


def lost_text(own: dict) -> str:
    """`own`: of `losses`. A system can give no number of lost images."""
    return f"about {own['lost_by_time']}, by the time gaps" if own["lost"] is None and own.get("lost_by_time") is not None else str(own["lost"])


def verdict_text(entry: dict) -> str:
    """`entry`: a line `fast take` or `long run`."""
    text = "RELIABLE"
    if entry["reliable"] is None:
        text = f"NO FAULT FOUND (not measured: {', '.join(entry['not_measured'])})"
    elif not entry["reliable"]:
        text = ": ".join(["NOT RELIABLE", *filter(None, ["; ".join(entry.get("reasons", ()))])])
    return "".join([text, *(f", without {label} ({why})" for label, why in entry.get("without", {}).items())])


def arrivals(fast: dict, label: str, *names) -> str:
    return ", ".join(str((fast["intervals"][label]["arrival"] or {}).get(name)) for name in names)


def compare(results: Path, other: Path, step: str) -> str:
    """The last recording of `step` in two results files, side by side, for example of one machine under Linux and under Windows. A value that
    each system measures in its own way has its kind in the row, and two kinds are not comparable (`MEASURES`)."""
    sides, sessions = [], []
    for path in (results, other):
        entries = entries_of_both(path)
        fast = next((entry for entry in reversed(entries) if entry.get("kind") == "fast take" and entry["part"] == step), None)
        if fast is None:
            raise Refused(f"{Path(path).name} has no recording of the step {step}")
        system = next(entry for entry in reversed(entries[:entries.index(fast)]) if entry.get("kind") == "cameras" and entry["part"] == step)
        take = next(entry for entry in entries if entry.get("kind") == "take" and entry["folder"] == fast["folder"])
        sides.append((fast, take["cameras"], system["kernel"]))
        sessions.append(next((entry for entry in reversed(entries) if entry.get("kind") == "session"), {}))

    def row(camera, name, values, kind=None):
        """`kind`: a key of `MEASURES`."""
        kinds = [fast.get("measures", LINUX_MEASURES)[kind] for fast, _, _ in sides] if kind else [None]
        if len(set(kinds)) > 1:
            return camera, f"{name}: not comparable", *(f"{value} ({text})" for value, text in zip(values, kinds))
        return camera, f"{name}, by {kinds[0]}" if kind else name, *values
    rows = [row("", "the version of the system", [system for _, _, system in sides]),
            *(row("", f"the {key}", [session.get(key) for session in sessions]) for key in ("machine", "commit")),
            row("", "verdict", [verdict_text(fast) for fast, _, _ in sides]),
            *([row("", "the screen", [screen_text(fast) for fast, _, _ in sides])] if any("screen" in fast for fast, _, _ in sides) else []),
            *(row("", name, [fast[key] for fast, _, _ in sides], kind) for name, key, kind in (
                ("seconds", "seconds", None), ("MB/s", "mb_s", None), ("heat, C", "heat_c", "heat"), ("CPU, %", "cpu", None),
                ("busiest core, %", "core", None)))]
    values = {
        "rows": lambda fast, cameras, label: cameras[label]["rows"],
        "lost by the driver": lambda fast, cameras, label: lost_text(fast["losses"][label]),
        "skipped by the app, not explained": lambda fast, cameras, label: fast["losses"][label]["unexplained"],
        "corrupt": lambda fast, cameras, label: cameras[label]["corrupt"],
        "black, broken, repeated": lambda fast, cameras, label: ", ".join(str(fast["losses"][label]["images"][name]) for name in FAULTS),
        "no time": lambda fast, cameras, label: fast["intervals"][label]["no_time"],
        "rate": lambda fast, cameras, label: fast["losses"][label]["rate"],
        "longest time between two images, [s, ms]": lambda fast, cameras, label: fast["losses"][label].get("stalls", {}).get("longest"),
        "time between two arrivals, ms: middle, 99 % and most": lambda fast, cameras, label: arrivals(fast, label, "median_ms", "p99_ms", "most_ms"),
        "arrivals after more than 1.5 periods": lambda fast, cameras, label: arrivals(fast, label, "long"),
        "KB of an image": lambda fast, cameras, label: fast["image_kb"].get(label)}
    kinds = {"lost by the driver": "lost", "corrupt": "corrupt", "rate": "rate", "longest time between two images, [s, ms]": "still"}
    for label in dict.fromkeys(label for fast, _, _ in sides for label in fast["cameras"]):
        rows += [row(label, name, [value(fast, cameras, label) if label in fast["losses"] else "not in this run" for fast, cameras, _ in sides],
                     kinds.get(name)) for name, value in values.items()]
    return "\n".join([f"Step {step}. A: {results}. B: {other}.", "", "| Camera | Value | A | B |", "|" + "---|" * 4,
                      *("| " + " | ".join(map(str, row)) + " |" for row in rows)])


def table_of(fasts: list[dict], takes: dict) -> list[str]:
    out = ["| Step | Camera | Rows | Lost by the driver | Skipped by the app: all, not explained, share of that | Corrupt | "
           "Black, broken, repeated | No time | Rate | Stamp ms: middle, most | Long | KB |",
           "|" + "---|" * 12]
    for entry in fasts:
        for label, one in takes[entry["folder"]].items():
            steps = entry["intervals"][label]
            stamp, own = steps["stamp"] or {}, entry["losses"][label]
            out.append("| " + " | ".join(map(str, (
                entry["part"], label, one["rows"], lost_text(own), f"{own['not_in_a_row']}, {own['unexplained']}, "
                f"{max(own['unexplained'], 0) / max(one['rows'] + own['not_in_a_row'], 1):.4%}", one["corrupt"],
                ", ".join(str(own["images"][name]) for name in FAULTS), steps["no_time"], own["rate"],
                f"{stamp.get('median_ms')}, {stamp.get('most_ms')}", stamp.get("long"),
                entry["image_kb"].get(label)))) + " |")
    return out


def markdown(results: Path) -> str:
    """The recordings with the screen on and with the screen off have their own tables. A file with no state of the screen prints as before."""
    entries = entries_of_both(results)
    takes = {entry["folder"]: entry["cameras"] for entry in entries if entry.get("kind") == "take"}
    fasts, told = [entry for entry in entries if entry.get("kind") == "fast take"], any("screen" in entry for entry in entries)
    groups = {}
    for state, head in (("on", "on"), ("off", "off"), ("changed", "changed in the recording"), ("not known", "not known")):
        groups[head] = [entry for entry in fasts if (entry.get("screen") or screen_facts([]))["state"] == state]
    out = table_of(fasts, takes) if not told else [line for head, own in groups.items() if own for line in ("", f"## Screen {head}", "", *table_of(own, takes))]
    out.append("")
    for entry in entries:
        kind, part = entry.get("kind"), entry.get("part")
        if kind == "fast take":
            of = f" part {entry['number']} of {entry['parts']}" if entry["parts"] > 1 else ""
            screen = f", {screen_text(entry)}" if told else ""
            out.append(f"- {part}{of}{screen}: {verdict_text(entry)}. "
                       f"{entry['seconds']:.0f} s, {entry['mb_s']} MB/s; [least, mean, most] heat {entry['heat_c']} C, CPU {entry['cpu']} %, "
                       f"busiest core {entry['core']} %")
            if "judged" in entry:
                out.append(f"  - judged later from its files, so: {'; '.join(entry['judged'])}")
            if "passes" not in entry:  # the trials of 2026-12-24, in the same file as the long runs
                continue
            out.append("  - the longest time between two images, [s, ms], and the limit in ms: " + ", ".join(
                f"{label} {one['stalls']['longest']} ({one['stalls']['limit_ms']})" for label, one in entry["losses"].items()))
            for label, one in entry["passes"].items():
                if one["slow"] is None:
                    out.append(f"  - {label}: the passes of the loop were not measured")
                elif one["slow"]:
                    out.append(f"  - {label}: {one['slow']} slow passes of the loop, by the longest step {one['by_step']}. "
                               f"The longest, [s, ms, step, ms of it, ms of a control call beside it]: {one['longest'][:3]}")
        elif kind == "long run":
            screens = entry.get("screens", [])
            screen = "".join(f", one part {text}" for text in screens) if len(set(screens)) > 1 else "".join(f", {text}" for text in screens[:1])
            out.append(f"- {part}, the long run{screen}: {entry['text']}. {verdict_text(entry)}. "
                       f"{entry['parts']} of {entry['of']} recordings, of {entry['ran_s']} s")
        elif kind == "left out":
            out.append(f"- {part}, not started: {entry['cameras']}; left out: {entry.get('for_good')}")
        elif kind in ("stopped", "refused", "ended by a person"):
            out.append(f"- {part} {kind}: {entry['reason']}")
        elif kind == "judged":
            out.append(f"- {part}, {entry['folder']} judged later: it {'can go' if entry['can_go'] else 'stays'}. "
                       f"Problems: {'; '.join(entry['problems']) or 'none'}")
        elif kind == "session":
            out.append(f"- the session: {entry['system']}, {entry['machine']}, commit {entry['commit']}, profile {entry['profile']}"
                       f"{', dark, the screen may go off' if entry.get('mode') == 'dark' else ''}")
        elif kind == "restored":
            out.append(f"- the controls of a run that died are back: {', '.join(entry['cameras']) or 'none'}. Not back, so closed: "
                       f"{', '.join(entry['not_back']) or 'none'}. The record was not used: {', '.join(entry['dropped']) or 'none'}")
        elif kind == "end":
            out.append(f"- {part}: ended after {entry['seconds']:.0f} s. Problems: {'; '.join(entry['problems']) or 'none'}")
    return "\n".join(out)


def main(arguments: list[str]) -> None:
    safe_output()
    results, *call = arguments
    if call[:1] == ["compare"]:
        print(compare(Path(results), Path(call[1]), call[2]))
    else:
        if call:
            {"judge": judge, "delete": delete}[call[0]](Path(results), call[1])
        print(markdown(Path(results)))


if __name__ == "__main__":
    main(sys.argv[1:])

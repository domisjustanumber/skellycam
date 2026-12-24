"""The run T-UNX-220 (specs/unix-capture.md 6.3): is the share of corrupt images of the AR0234 on the hub lower while a
second USB 3 camera streams? `test_v4l2_second_camera.py` tells how to run it. `CorruptRun` of `hub_corrupt_run.py` starts,
watches and closes the cameras, and records the buffers as in N5 of `night_run.py`.

The plan and the analysis, written before the run:

- **The arms.** A: only the camera under test (`DCXIN Camera`, on the hub). B: the second camera (`DECXIN Camera`, straight in the
  laptop) streams before the camera under test opens and until it is closed. Each at 1280x720 and 30 fps in manual exposure.
- **A start** is an open of the camera under test, 10 s of images after it is `ready`, and its close: about 390 images, as in N5.
  It is closed for `CLOSED_S` before each start in both arms. In N5 that was about 1.3 s, so the share of A can differ from the
  24.3 of 1000 of N5.
- **The order.** 12 blocks of 4 starts. Each two blocks are one ABBA and one BAAB, in a random order with a fixed seed. In a block a
  steady drift adds the same to both arms, and in two blocks a bent one nearly so: the first starts of N5 had the highest shares.
- **The unit** is one start, because the corrupt images can come in groups. **The measure** is the corrupt images of 1000 images of
  a start, from the counts of the buffers.
- **The test.** The difference of a block is the mean of its two A less the mean of its two B. The chance is the exact two-sided
  one of the sum of these differences, over all signs of the blocks.
- **An effect** is a chance below 0.05: "lower" or "higher". Each other result is "not shown", and never "no effect". The ratio B/A has
  an interval: each ratio that the same test does not refuse at 0.05. It tells which effects the run still leaves open.
- **What does not count.** A block counts only when all 4 starts ran to the end, and the second camera streamed around each B and not
  at all in each A, by the USB setting and by the times of its images. Fewer than 8 such blocks give no answer. A result is not
  looked at before the end, and a session does not go on in a second one.
- **What it can see**, simulated with the 120 starts of N5 (`decisions/scripts/simulate_second_camera.py`, 1000 sessions each):
  with 12 blocks it finds "lower" in 100 % of the sessions when B has half of the corrupt images or fewer, in 95 % at 0.6 and in 71 %
  at 0.7. With no effect it finds "lower" in 3 % and "higher" in 6 %. With 8 blocks: 94 % at half and 76 % at 0.6. All of this is from
  one night. When the share is near 0 in A too, the run shows nothing.
- **What it cannot tell:** why. "The second camera streams" also means more current, more heat and more interrupts of the laptop.

    uv run python -m skellycam.tests.capture.second_camera_run <results>.jsonl

prints the summary as Markdown.
"""

import random
import sys
import time
from functools import partial
from pathlib import Path

from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture.camera_guard import MODELS, Refused, port_and_id
from skellycam.tests.capture.hub_corrupt_run import MAIN, CorruptRun, lines_of, name_of, paths_of_step, recorded_source
from skellycam.tests.capture.hub_run import (
    RATE, HubCamera, HubSet, Watch, _alt_paths, _hubs_of, _reserved_mbit_s, refuse_after_a_stop, refuse_when_in_use, run_part)
from skellycam.tests.capture.night_run import SECOND, entries_of

TEST, PART = "T-UNX-220", "S1"
PLACES = {MAIN: ("DCXIN Camera", "2-2.4"), SECOND: ("DECXIN Camera", "2-4")}  # the name and the USB port
BLOCKS, LEAST_BLOCKS, SEED = 12, 8, 178
LOOK_S = 10.0
CLOSED_S = 9.0  # the camera under test is closed this long before each start: in B, the second camera starts in this time
AFTER_S = 0.5  # the second camera streams this long after the close of the camera under test
MOST_S = 1230.0  # no block starts that would end later
LOST_BLOCKS = 3
ALPHA = 0.05
RATIOS = [1.05 ** power for power in range(-140, 61)]  # 0.0011 to 19


# ----- before the first open: sysfs only -----

def check_run(system, results: Path, proc: str = "/proc") -> HubSet:
    """The two cameras. `Refused` when the run cannot start. It opens no node."""
    refuse_after_a_stop(results, TEST)
    if any(entry.get("kind") == "arm" for entry in entries_of(results)):
        raise Refused("this results file already has a session: give a new one")
    cameras = {port_and_id(camera)[0]: camera for camera in detect.scan(system, probe=False).cameras if port_and_id(camera)[0]}
    seen = "; ".join(f'{MODELS.get(port_and_id(camera)[1], "camera")} "{name_of(camera)}" at {port}'
                     for port, camera in sorted(cameras.items()))
    ours = []
    for label, (name, port) in PLACES.items():
        camera = cameras.get(port)
        if camera is None or name_of(camera) != name or MODELS.get(port_and_id(camera)[1]) != "AR0234":
            raise Refused(f"{label} ({name}) is not at {port}. Found: {seen or 'no camera'}")
        speed = system.read_text(f"{camera.usb_dir}/speed")
        if speed != "5000":
            raise Refused(f"{label} at {port} runs at {speed} Mbit/s, and the run needs 5000")
        paths = _alt_paths(system, camera)
        if len(paths) != 1:
            raise Refused(f"{label} at {port} has {len(paths)} VideoStreaming interfaces")
        ours.append(HubCamera(label=label, camera_id=camera.camera_id, usb_id=port_and_id(camera)[1], port=port, usb3=True,
                              path=camera.path, meta_path=camera.meta_path, alt_path=paths[0],
                              reserved=_reserved_mbit_s(system, camera.usb_dir, paths[0], f"{label} at {port}")))
    allowed = {camera.port for camera in ours}
    found = HubSet(_hubs_of(ours[0].port)[0], ours,
                   {port: _alt_paths(system, camera) for port, camera in cameras.items() if port not in allowed})
    refuse_when_in_use(system, found, proc)
    return found


# ----- the run -----

def orders(blocks: int) -> list[str]:
    """The arms of each block. It is the same in each session."""
    draw, found = random.Random(SEED), []  # noqa: S311 - an order, no secret
    while len(found) < blocks:
        found += draw.sample(["ABBA", "BAAB"], 2)
    return found[:blocks]


class SecondRun(CorruptRun):
    """One round is one block. A camera that is dead, hangs or keeps its reservation is a stop, as in `HubRun`."""

    def __init__(self, app, system, cameras, files, part, *, blocks=BLOCKS, look_s=LOOK_S, closed_s=CLOSED_S, after_s=AFTER_S,
                 limit_s=30.0, **options):
        super().__init__(app, system, cameras, files, part, rounds=blocks, images=look_s * RATE * blocks, limit_s=limit_s, **options)
        self.orders, self.closed_s, self.after_s, self.most_s = orders(blocks), closed_s, after_s, MOST_S
        self.began, self.longest, self.lost, self.over = time.monotonic(), 0.0, 0, False

    def _steps(self):
        return self._block

    def _block(self, part, number):
        if self.over:
            return
        began = time.monotonic()
        if began - self.began + self.longest > self.most_s:
            self._end(f"{self.rounds - number + 1} of {self.rounds} blocks did not start: the time is over")
            return
        for arm in self.orders[number - 1]:
            if not self._one(number, arm):
                self.lost += 1
                if self.lost == LOST_BLOCKS:
                    self._end(f"the run ended: {LOST_BLOCKS} blocks had a camera that did not run")
                return
        self.longest = max(self.longest, time.monotonic() - began)

    def _end(self, why: str) -> None:
        self.over = True
        self.problems.append(why)
        self.files.log(why)

    def _open(self, label, selected, **more) -> bool:
        fact = self._request(f"open {label}", selected, new=[label], **more)[label]
        if self._state(label) in ("ready", "too_slow"):
            return True
        self.problems.append(f"start {self.start}: {label} did not run: {fact['code']} ({fact['reason']})")
        return False

    def _one(self, block, arm) -> bool:
        """One start of the camera under test. False: a camera did not run, and the round then closes all."""
        self.start += 1
        labels = {camera.camera_id: camera.label for camera in self.cameras}
        tag = dict(part=self.part, run=self.utc, start=self.start, fps=RATE)
        self.app.manager.source_factory = partial(recorded_source, self.factory, self.buffers, labels, tag)
        more, running = dict(run=self.utc, start=self.start, fps=RATE, arm=arm, block=block), []
        if arm == "B":
            if not self._open(SECOND, [SECOND], **more):
                return False
            running = [SECOND]
        closed_ns = self._last_off_ns()
        time.sleep(max(0.0, self.closed_s - (time.perf_counter_ns() - closed_ns) / 1e9))
        self._check(running)  # a second camera that died in this time: no other camera opens
        if any(self._state(label) not in ("ready", "too_slow") for label in running):
            self.problems.append(f"start {self.start}: {SECOND} stopped before the start of {MAIN}")
            return False
        mark, second_alt = time.perf_counter_ns(), self.watch.alt(SECOND)
        if not self._open(MAIN, [*running, MAIN], **more):
            return False
        self.streamed += [(self.start, label) for label in (*running, MAIN)]
        self._stream(RATE)
        if running:
            self._request(f"close {MAIN}", running, new=[], unselect=[MAIN], **more)
            end = time.monotonic() + self.free_s
            while self.watch.alt(MAIN) != 0 and time.monotonic() < end:  # `_close` stops the run when it stays
                time.sleep(Watch.PERIOD_S)
            time.sleep(self.after_s)
            self._check(running)
        self._close()
        off = self._last_off_ns()
        changes = [value for ms, value in self.watch.since(mark, SECOND, "alt") if mark + ms * 1e6 <= off]
        self.files.record(part=self.part, kind="arm", block=block, arm=arm, run=self.utc, start=self.start, mark_ns=mark, off_ns=off,
                          closed_s=round((mark - closed_ns) / 1e9, 2), second_alt=[second_alt, *changes])
        self.used = set()
        time.sleep(self.gap_s)
        return True

    def _last_off_ns(self) -> int:
        """When the camera under test last had no USB reservation from then on; at first, the start of the watch."""
        return max(at for at, label, kind, value in list(self.watch.events) if (label, kind, value) == (MAIN, "alt", 0))


def run(app, system, found: HubSet, files, **options) -> list[str]:
    """Run the session and close the app. Gives its problems."""
    _, buffers = paths_of_step(files.results, PART)
    return run_part(app, system, found, files, PART, make=partial(SecondRun, buffers=buffers), **options)


# ----- the analysis -----

def chance_of(differ: list[float]) -> float:
    """The exact two-sided chance of a sum of block differences this large, when each sign is as likely as the other."""
    sums = [0.0]
    for value in differ:
        sums = [total + sign for total in sums for sign in (value, -value)]
    least = abs(sum(differ)) - 1e-9
    return sum(abs(total) >= least for total in sums) / len(sums)


def verdict(blocks: list[list[tuple]]) -> dict:
    """`blocks`: for each whole block, (arm, corrupt images of 1000) of each start."""
    if len(blocks) < LEAST_BLOCKS:
        return dict(answer="too few blocks", chance=None, ratio=None, ratio_low=None, ratio_high=None, ratios=None)
    means = [[sum(share for arm, share in block if arm == name) / 2 for name in "AB"] for block in blocks]
    a, b = (sum(pair[index] for pair in means) / len(means) for index in (0, 1))
    chance = chance_of([one - two for one, two in means])
    left = [ratio for ratio in RATIOS if chance_of([ratio * one - two for one, two in means]) >= ALPHA] if a else []
    return dict(answer="not shown" if chance >= ALPHA else "lower" if b < a else "higher", chance=round(chance, 5),
                ratio=round(b / a, 3) if a else None, ratio_low=round(left[0], 3) if left else None,
                ratio_high=round(left[-1], 3) if left else None, ratios=ratios_text(left, a, b))


def ratios_text(left: list[float], a: float, b: float) -> str | None:
    """The interval in words. `RATIOS` has an end: with no corrupt image in B, the test refuses each ratio that it tries."""
    if not RATIOS or not a and not b:
        return None
    below, above = f"below {RATIOS[0]:.2g}", f"above {RATIOS[-1]:.2g}"
    if not left:
        return below if b < a else above
    low, high = below if left[0] == RATIOS[0] else f"{left[0]:.2g}", above if left[-1] == RATIOS[-1] else f"{left[-1]:.2g}"
    return f"{low} to {high}"


def _why_not(arm: dict, looks: set, counts: dict) -> str | None:
    """Why a start does not count, or None."""
    key = arm["run"], arm["start"]
    main, second = counts.get((*key, MAIN)), counts.get((*key, SECOND))
    if key not in looks:
        return "a camera did not run to the end"
    if main is None or not main["images"]:
        return "no counts of the camera under test"
    if arm["arm"] == "A":
        return None if arm["second_alt"] == [0] and second is None else "the second camera streamed in A"
    if len(arm["second_alt"]) != 1 or not arm["second_alt"][0] or second is None or not (
            second["first_arrival_ns"] < arm["mark_ns"] and arm["off_ns"] < second["last_arrival_ns"]
            and second["images"] >= 0.95 * RATE * second["seconds"]):
        return "the second camera did not stream around the start"
    return None


def summarize(results: Path) -> dict:
    entries = [entry for entry in entries_of(results) if entry.get("test") == TEST]
    looks = {(entry["run"], entry["start"]) for entry in entries if entry["kind"] == "look" and entry["all_ran"]}
    counts = {(line["run"], line["start"], line["camera"]): line for line in lines_of(paths_of_step(results, PART)[1])
              if line["kind"] == "counts" and line["final"]}
    blocks, left_out, rows, kept = {}, {}, [], []
    for entry in entries:
        if entry["kind"] in ("request", "arm") and "block" in entry:
            blocks.setdefault(entry["block"], []).extend([entry] if entry["kind"] == "arm" else [])
    for number, arms in blocks.items():
        why = [f"start {arm['start']}: {text}" for arm in arms if (text := _why_not(arm, looks, counts))]
        if len(arms) != 4:
            why.append("not each start ran")
        if why:
            left_out[number] = "; ".join(why)
        else:
            kept += arms
            rows.append([(arm["arm"], 1000 * main["corrupt"] / main["images"]) for arm in arms
                         for main in [counts[arm["run"], arm["start"], MAIN]]])
    found = {}
    for name in "AB":
        mains = [counts[arm["run"], arm["start"], MAIN] for arm in kept if arm["arm"] == name]
        images, corrupt = (sum(main[key] for main in mains) for key in ("images", "corrupt"))
        found[name] = dict(starts=len(mains), images=images, corrupt=corrupt, starts_with_none=sum(not main["corrupt"] for main in mains),
                           per_1000=round(1000 * corrupt / images, 1) if images else None)
    seconds = [counts[arm["run"], arm["start"], SECOND] for arm in kept if arm["arm"] == "B"]
    return dict(**verdict(rows), blocks=len(rows), left_out=left_out, arms=found, rows=rows,
                closed_s=[arm["closed_s"] for arm in kept],
                second={key: sum(one[key] for one in seconds) for key in ("images", "corrupt")},
                ends=[dict(kind=entry["kind"], text=entry.get("reason") or "; ".join(entry.get("problems", [])))
                      for entry in entries if entry["kind"] in ("stopped", "refused", "ended by a person", "end")])


def markdown(found: dict) -> str:
    keys = ("starts", "images", "corrupt", "per_1000", "starts_with_none")
    out = [f"Answer: {found['answer']}. Chance {found['chance']}; B/A {found['ratio']}. Ratios that stay possible: {found['ratios']}. "
           f"{found['blocks']} blocks count.", "",
           "| Arm | Starts | Images | Corrupt | for 1000 | Starts with none |", "|" + "---|" * 6]
    out += ["| " + " | ".join(str(one[key]) for key in ("arm", *keys)) + " |"
            for one in [dict(arm=arm, **facts) for arm, facts in found["arms"].items()]]
    out += ["", f"The second camera in B: {found['second']['corrupt']} corrupt of {found['second']['images']} images. The camera under "
            f"test was closed for {min(found['closed_s'], default=None)} to {max(found['closed_s'], default=None)} s before a start.", ""]
    out += ["- " + ", ".join(f"{arm} {share:.1f}" for arm, share in row) for row in found["rows"]]
    out += [f"- Block {number} does not count: {why}" for number, why in found["left_out"].items()]
    out += [f"- {end['kind']}: {end['text'] or 'no problem'}" for end in found["ends"]]
    return "\n".join(out)


if __name__ == "__main__":
    print(markdown(summarize(Path(sys.argv[1]))))

# script-purpose: local-study (the wrong rate decisions of a camera with corrupt images, ADR-86DB)
"""It made the table in the Evidence section of entry 86DB. No camera: the real camera loop (the start-up in
`MANUAL` and the check after a live change) and the real search function run on a virtual clock.

Run from the root of the repository: `uv run python decisions/scripts/simulate_corrupt_rate_windows.py`. Each image comes 0 to
4 ms early, in steps of 1 ms, and the first piece of a split image 0.9 of a period early. The rates are 30, 60, 120 and 200 fps.
A line gives the wrong decisions of the runs: a camera at its rate that does not pass, and a camera 5 % too fast or too slow
that passes. The search refuses only a slow camera, so a fast one must pass there. "not marked": the loop does not know which images are corrupt, as before the entry. "marked": the rule of
this checkout. The seeds are fixed, so each run gives the same numbers.
"""

import dataclasses
import logging
import random

import pytest

from skellycam.core.camera.capture.exposure_search import ExposureSearch
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.tests.capture.corrupt_camera import EARLY, corrupt_loop

RUNS, IMAGES = 100, 4000


def some(share):
    return lambda chance: {n for n in range(IMAGES) if chance.random() < share}


def from_one_on(chance):
    return set(range(chance.randrange(5, 90), IMAGES))


def up_to_one(chance):
    return set(range(chance.randrange(5, 90)))


PATTERNS = {"no image": some(0), "10 % of the images": some(0.1), "30 %": some(0.3), "50 %": some(0.5), "80 %": some(0.8),
            "each image from image 5 to 89 on": from_one_on, "each image up to image 5 to 89": up_to_one}


def wrong_in_the_search(mode, speed, pattern, fault, marked, seed) -> bool:
    chance = random.Random(seed)
    early = [chance.randrange(-4, 1) * 1_000_000 for _ in range(IMAGES)]
    corrupt, start = pattern(chance), 10**9
    search = ExposureSearch(float(mode), 0, (-8, -8, 1))
    search.set_done(search.take_pending(start), start)
    n = 0
    while search.result is None:
        split = EARLY if fault == "split" and n in corrupt else 0
        arrival = start + round((n + 1 - split) * 1e9 / mode / speed) + early[n]
        if search.wake_ns < arrival:
            search.no_frame(search.wake_ns)
            continue
        search.frame(n, arrival, lambda: None if n in corrupt else 100.0, marked and n in corrupt)
        n += 1
    return not search.trials or search.trials[0]["kept_rate"] != (speed >= 1)


def wrong(mode, speed, pattern, fault, check, marked, seed) -> bool:
    if check == "search":
        return wrong_in_the_search(mode, speed, pattern, fault, marked, seed)
    chance = random.Random(seed)
    early = [chance.randrange(-4, 1) * 1_000_000 for _ in range(IMAGES)]
    corrupt = pattern(chance)
    with pytest.MonkeyPatch.context() as monkeypatch:
        loop, source = corrupt_loop(monkeypatch, mode, mode * speed, lambda n: fault if n in corrupt else None,
                                    jitter=early.__getitem__)
        if not marked:
            read = source.read_frame

            def not_marked(timeout_s):
                frame = read(timeout_s)
                return frame if frame is None else dataclasses.replace(frame, corrupt=False)

            source.read_frame = not_marked
        try:
            if check == "start-up":
                loop._start_up()
                result = "ready"
            else:
                loop._start_check(loop.last_arrival)
                while loop.check is not None:
                    loop._pass()
                result = loop.status.state
        except CaptureFailure as failure:
            result = failure.code
    if speed == 1:
        return result != "ready"
    return result == "ready" or result == ("rate-low" if speed > 1 else "rate-high")


def main() -> None:
    logging.disable(logging.CRITICAL)
    for check in ("start-up", "live change", "search"):
        for name, pattern in PATTERNS.items():
            for fault in ("split", "flagged"):
                cells = []
                for speed in (1, 1.05, 0.95):
                    counts = [sum(wrong(mode, speed, pattern, fault, check, marked, seed)
                                  for mode in (30, 60, 120, 200) for seed in range(RUNS)) for marked in (False, True)]
                    cells.append(f"{speed:g}: not marked {counts[0]}, marked {counts[1]}")
                print(f"{check} | {name} | {fault} | of {4 * RUNS} | " + " | ".join(cells), flush=True)


if __name__ == "__main__":
    main()

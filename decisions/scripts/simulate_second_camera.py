# script-purpose: local-study (the chances of T-UNX-220, from the starts of N5 of T-UNX-170; it opens no camera)
"""The simulated chances of the test with the second camera (docstring of `second_camera_run.py`). Python 3.13.18.

    uv run python decisions/scripts/simulate_second_camera.py <results>.jsonl

`<results>.jsonl`: of T-UNX-170. Each session takes a row of starts of N5 as they came, from a random place, so the slow
changes and the first high starts stay in it. In the starts of arm B, each corrupt image stays with the chance `factor`.
"""
import random
import sys
from pathlib import Path

from skellycam.tests.capture import night_run, second_camera_run
from skellycam.tests.capture.hub_corrupt_run import lines_of, paths_of_step
from skellycam.tests.capture.second_camera_run import ALPHA, orders, verdict

SESSIONS = 1000


def starts_of_n5(results: Path) -> list[tuple]:
    """(corrupt images, images) of each start, in the order of the time."""
    found = {(line["run"], line["start"]): (line["corrupt"], line["images"])
             for line in lines_of(paths_of_step(results, "N5")[1]) if line["kind"] == "counts"}
    assert night_run.stick_summary(results) is not None, "no N5 in the results"
    return [found[key] for key in sorted(found)]


def session(draw, starts, blocks, factor) -> str:
    at, rows = draw.randrange(len(starts) - 4 * blocks + 1), []
    for order in orders(blocks):
        block = []
        for arm in order:
            (corrupt, images), at = starts[at], at + 1
            kept = corrupt if factor >= 1 or arm == "A" else sum(draw.random() < factor for _ in range(corrupt))
            block.append((arm, 1000 * kept / images))
        rows.append(block)
    return verdict(rows)["answer"]


if __name__ == "__main__":
    second_camera_run.RATIOS.clear()  # the interval takes long, and this does not read it
    draw, starts = random.Random(3), starts_of_n5(Path(sys.argv[1]))
    for blocks in (8, 10, 12):
        found = []
        for factor in (0.1, 0.25, 0.4, 0.5, 0.6, 0.7, 1.0):
            answers = [session(draw, starts, blocks, factor) for _ in range(SESSIONS)]
            found.append(f"x{factor:g}: lower {answers.count('lower') / SESSIONS:.0%}"
                         + (f", higher {answers.count('higher') / SESSIONS:.0%}" if factor == 1 else ""))
        print(f"{blocks} blocks, {len(starts)} starts of N5, chance below {ALPHA}:", "; ".join(found))

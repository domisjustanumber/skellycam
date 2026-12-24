# script-purpose: local-study (the chances of the step N5 of T-UNX-170, from the starts of the run of ADR-V9AG; it opens no camera)
"""The simulated chances of ADR-HW6T rule 7. Python 3.13.18, NumPy of `uv.lock`.

    uv run python decisions/scripts/simulate_stick_starts.py

Each session takes the shares of the starts of random steps of the run, in groups of 6 as they came. The count of a start is
a Poisson number. The test is the permutation test of `night_run.py`, against 0.025.
"""
import re
from pathlib import Path

import numpy as np

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence" / "V9AG-corrupt-images-on-the-usb-hub.md"
OVER_S, SESSIONS, TURNS = 6.8, 400, 500  # the time of one start with no images: measured in that run


def steps() -> list[list[float]]:
    rows = [[cell.strip() for cell in line.split("|")] for line in EVIDENCE.read_text(encoding="utf-8").splitlines()
            if re.match(r"\| \d\d-[ABF] \| main-AR0234 \| 30 \| \d+ \| \d+ \| \d+\.", line)]
    return [[float(value) / 1000 for value in row[7].split(",")] for row in rows]


def chance(draw, pool, look_s, blocks, factor) -> float:
    seen = 0
    for _ in range(SESSIONS):
        shares = np.concatenate([draw.permutation(pool[draw.integers(len(pool))]) for _ in range(blocks // 2 + 1)])
        shares = shares[:3 * blocks].reshape(blocks, 3) * [1, factor, 1]
        counts = draw.poisson(shares * 30 * look_s)
        differ = counts[:, 1] - counts[:, 0]
        turned = np.where(draw.random((TURNS, blocks)) < 0.5, 1, -1) @ differ
        seen += ((np.abs(turned) >= abs(differ.sum())).sum() + 1) / (TURNS + 1) < 0.025
    return seen / SESSIONS


if __name__ == "__main__":
    draw, every = np.random.default_rng(5), steps()
    for name, pool in (("all steps", every), ("steps below 16 of 1000", [step for step in every if np.mean(step) < 0.016])):
        for blocks in (15, 25, 40):
            found = [f"x{factor:g}: {chance(draw, pool, 10, blocks, factor):.0%}" for factor in (0, 1 / 3, 0.5, 2, 1)]
            print(f"{name}, {blocks} blocks, {blocks * 3 * (OVER_S + 10) / 60:.0f} min:", ", ".join(found))

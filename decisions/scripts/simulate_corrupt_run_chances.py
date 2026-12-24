# script-purpose: local-study (the chances of the summary of T-UNX-160, by simulation; it opens no camera)
"""The numbers of ADR-V9AG item 2. For a session with and with no second B and C: how often the summary of T-UNX-160 gives
each answer, when the corrupt images come in groups or when the starts differ. Python 3.13.18, a fixed seed.

    uv run python decisions/scripts/simulate_corrupt_run_chances.py
"""
import random

from skellycam.tests.capture.hub_corrupt_run import IMAGES, STEPS, compare, predictions
from skellycam.tests.capture.test_v4l2_hub_corrupt import corrupt_in

SESSIONS = 1500
SHORT = [step for step in STEPS if step not in ("06-B", "07-A", "08-C", "09-A")]
# the factor of B and C, and of F, against A; J has no corrupt image
TRUTHS = {"load x1.5": (1.5, 1), "load x2": (2, 1), "cable x0.5": (1, 0.5), "neither": (1, 1)}


def main():
    draw = random.Random(3)
    for name, steps in ((f"{len(STEPS)} steps", STEPS), (f"{len(SHORT)} steps", SHORT)):
        for share in (0.021, 0.05):
            for noise, (burst, differ) in {"groups": (1.8, 0.0), "starts differ": (1.0, 0.36)}.items():
                for truth, (load, cable) in TRUTHS.items():
                    counts = {}
                    for _ in range(SESSIONS):
                        def arm(letter, factor):
                            return [(corrupt_in(draw, share * factor, IMAGES, burst, differ), IMAGES)
                                    for step in steps if step[-1] == letter]
                        base = arm("A", 1)
                        found = {letter: compare(base, arm(letter, factor))
                                 for letter, factor in dict(B=load, C=load, F=cable, J=0).items()}
                        ends = predictions(found, True)
                        for key in (f"B {found['B']}", f"F {found['F']}", f"overload {ends['overload']}",
                                    f"cable {ends['cable_plug_or_signal']}"):
                            counts[key] = counts.get(key, 0) + 1
                    print(f"{name}, {share:.1%}, {noise}, {truth}:",
                          ", ".join(f"{key} {100 * count / SESSIONS:.1f} %" for key, count in sorted(counts.items())), flush=True)


if __name__ == "__main__":
    main()

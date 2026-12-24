# script-purpose: local-study (the step "log" of the camera loop and the skipped images, old against new log writing; no camera)
"""The numbers of the camera takes of ADR-M1X6. It reads the results of the step T4 of T-UNX-221
(`skellycam/tests/capture/fast_run.py`): `results.jsonl` and `kept/*/passes-*.bin` of each folder. Python 3.13.18, NumPy of `uv.lock`.

    uv run python decisions/scripts/compare_log_step_on_cameras.py <folder of one session> [<folder> ...]

Each session was one run of this command, with the standard output in a file on the disk of the video. `--basetemp` puts the log file of
the app on that disk too:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HARDWARE_RESULTS=<folder>/results.jsonl uv run pytest -s --basetemp=<folder>/tmp \\
        "skellycam/tests/capture/test_v4l2_fast.py::test_t_unx_221_the_fast_run[T4]" > <folder>/T4.out 2>&1

A `passes` file holds only the slow passes of the loop, from about 10 ms at 120 fps. So each `log` step above that is in it. A shorter
one can be missing: a longest step below that is only the longest of the slow passes.
"""
import json
import sys
from pathlib import Path

import numpy as np

STEPS = ("total", "gate", "camera", "recorder", "ring", "log", "diag", "upd", "other", "beside")
PASS = np.dtype([("n", "<u4"), ("end", "<i8"), *((step, "<i4") for step in STEPS)])


def log_steps_ms(path: Path) -> np.ndarray:
    data = path.read_bytes()
    passes = np.frombuffer(data[:len(data) // PASS.itemsize * PASS.itemsize], PASS)
    if not len(passes):
        return np.zeros(1)
    per_ms = 1e6 if np.median(passes["total"]) > 1e5 else 1e3  # ns or us: a slow pass takes 10 ms or more
    return passes["log"] / per_ms


def main(folders: list[str]) -> None:
    for folder in map(Path, folders):
        print(f"== {folder.name}")
        for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines():
            take = json.loads(line)
            if take.get("kind") == "fast take":
                skips = {camera: one["unexplained"] for camera, one in take["losses"].items()}
                print(f"{take['folder']}: {take['mb_s']} MB/s; skipped images that the rate does not explain: {skips}")
        for path in sorted(folder.glob("kept/*/passes-*.bin")):
            steps = log_steps_ms(path)
            print(f"{path.stem}: longest log step {steps.max():.2f} ms, {(steps > 5).sum()} over 5 ms")


if __name__ == "__main__":
    main(sys.argv[1:])

# script-purpose: local-study (the time of the check of the marks of one camera buffer, ADR-D1VF)
"""It made the time of the check in the Evidence section of entry D1VF. No camera: the images are made in code.

Run from the root of the repository: `uv run python decisions/scripts/measure_corrupt_image_check.py`. For each payload it
prints the time of one call in microseconds, 5 runs of 20,000 calls: `ImageJoin.add` of the source, and `check_jpeg` of the
camera loop, which runs again for each frame.
"""

import random
import statistics
import time
from functools import partial

from skellycam.core.camera.capture.corrupt import ImageJoin
from skellycam.core.ipc.frame_ring.capture_check import check_jpeg
from skellycam.tests.capture.fake_source import synthetic_jpeg

RUNS, CALLS = 5, 20_000


def sized(size: int) -> bytes:
    """A JPEG of 1280x720 with more bytes before its end mark, to `size` bytes."""
    jpeg = synthetic_jpeg(1280, 720)
    return jpeg[:-2] + bytes(random.Random(1).choices(range(1, 255), k=size - len(jpeg))) + b"\xff\xd9"


def main() -> None:
    small, middle, large = synthetic_jpeg(1280, 720), sized(124_000), sized(600_000)
    for name, payload in (("small", small), ("middle", middle), ("large", large),
                          ("middle and 4000 fill bytes", middle + bytes(4000)), ("middle, no end mark", middle[:-2])):
        join = ImageJoin()
        for what, call in (("join", partial(join.add, payload, 0, False)),
                           ("check_jpeg", partial(check_jpeg, payload, delivered_len=len(payload), driver_error=False))):
            times = []
            for _ in range(RUNS):
                start = time.perf_counter_ns()
                for _ in range(CALLS):
                    call()
                times.append((time.perf_counter_ns() - start) / CALLS / 1000)
            print(f"{name:27} {len(payload):7} bytes  {what:10}  median {statistics.median(times):6.2f}  "
                  f"min {min(times):6.2f}  max {max(times):6.2f}")


if __name__ == "__main__":
    main()

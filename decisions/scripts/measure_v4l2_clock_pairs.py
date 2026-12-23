# script-purpose: local-study (two rules for the clock pair of a frame on a real UVC camera of a Linux system, ADR-4WZX)
"""Evidence of ADR-4WZX item 5: which SCR pair of a frame the clock model of the V4L2 source gets.

Run: `uv run python -B decisions/scripts/measure_v4l2_clock_pairs.py <a part of the camera name> [seconds]`. It opens
one camera with the V4L2 source at its first mode, keeps the metadata buffer of each frame in memory, and closes the
camera. It saves no frame and no file. Then it runs the clock model two times on the same buffers:

- `first`: the pair of the first block of the frame that has an SCR;
- `group`: the pair of the last block of the first USB transfer (the rule of the source).

For each rule it prints the rate at the first fit against the rate at the last fit (ppm), the largest step of the
line between two fits (ms), and the spread of the frame interval by the converted PTS (ms).
"""

import statistics
import sys
import time

from skellycam.core.camera.capture.source import CaptureRequest
from skellycam.core.camera.capture.v4l2 import clock, detect, meta, stamps
from skellycam.core.camera.capture.v4l2.device import V4L2System
from skellycam.core.camera.capture.v4l2.source import V4L2Source


def first_pair(data):
    return next(((block.stc, block.ns) for block in meta.blocks(data) if block.stc is not None), None)


def group_pair(data):
    part = meta.frame_part(data)
    return (part.stc, part.ns) if part.stc is not None else None


def replay(buffers, pair_of):
    model, rates, steps, times = clock.CameraClock(), [], [], []
    for data in buffers:
        pair, part = pair_of(data), meta.frame_part(data)
        if pair is None or part.pts is None:
            continue
        fits, before = model.fits, model.to_ns(part.pts)
        model.add(*pair)
        if model.fits != fits:
            rates.append(model.ticks_per_second)
            if before is not None:
                steps.append(abs(model.to_ns(part.pts) - before) / 1e6)
        if model.ready:
            times.append(model.to_ns(part.pts))
    gaps = [(b - a) / 1e6 for a, b in zip(times, times[1:])]
    return dict(fits=len(rates), first_fit_ppm=round((rates[0] / rates[-1] - 1) * 1e6, 1),
                largest_step_ms=round(max(steps), 4), median_step_ms=round(statistics.median(steps), 4),
                interval_spread_ms=round(statistics.pstdev(gaps), 4), rejected=model.rejected)


def main():
    wanted, seconds = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    camera = next(c for c in detect.scan(V4L2System()).cameras if wanted.lower() in c.name.lower())
    mode = detect.device_info(0, camera).supported_modes[0]
    buffers, keep = [], stamps.Stamps.add_meta

    def spy(self, sequence, data, flagged=False):
        buffers.append(bytes(data))
        return keep(self, sequence, data, flagged)

    stamps.Stamps.add_meta = spy
    source = V4L2Source()
    opened = source.open(CaptureRequest(camera.camera_id, mode.width, mode.height, mode.framerates[0]))
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        source.read_frame(1.0)
    source.close()
    counts = sorted(len(meta.blocks(data)) for data in buffers)
    print(f"{opened.width}x{opened.height} at {opened.fps_num}/{opened.fps_den} fps, {len(buffers)} metadata buffers, "
          f"blocks for each frame: median {counts[len(counts) // 2]}, least {counts[0]}, most {counts[-1]}")
    for name, rule in (("first", first_pair), ("group", group_pair)):
        print(name, replay(buffers, rule))


if __name__ == "__main__":
    main()

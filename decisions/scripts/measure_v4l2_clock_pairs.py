# script-purpose: local-study (two rules for the clock pair of a frame on a real UVC camera of a Linux system, ADR-4WZX)
"""Evidence of ADR-4WZX item 5: which SCR pair of a frame the clock model of the V4L2 source gets.

Run: `uv run python -B decisions/scripts/measure_v4l2_clock_pairs.py <camera> [seconds] [width height fps]`.
`<camera>` is a part of the camera name, or the path of its node (`/dev/videoN`). It opens that one camera with the
V4L2 source, keeps the metadata buffer of each frame in memory, and closes the camera. With no mode given, it uses
the first mode of the camera that has 30 fps, at 30 fps: it starts no faster mode by itself. It opens no other camera: the scan holds
each other one. It saves no frame and no file. It prints the count of blocks for each frame, and the count of blocks
with a PTS (4.3.9 item 2 of specs/unix-capture.md). Then it runs the clock model two times on the same buffers:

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
    if not rates or not steps:
        return "no fit: the buffers have no pair of a PTS and an SCR"
    gaps = [(b - a) / 1e6 for a, b in zip(times, times[1:])]
    return dict(fits=len(rates), first_fit_ppm=round((rates[0] / rates[-1] - 1) * 1e6, 1),
                largest_step_ms=round(max(steps), 4), median_step_ms=round(statistics.median(steps), 4),
                interval_spread_ms=round(statistics.pstdev(gaps), 4), rejected=model.rejected)


def main():
    wanted, seconds = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    asked = [float(value) for value in sys.argv[3:6]]
    system = V4L2System()
    listed = detect.scan(system, probe=False).cameras  # sysfs only: no node is opened
    chosen = next(c for c in listed if wanted == c.path or wanted.lower() in c.name.lower())
    others = frozenset(c.camera_id for c in listed if c.camera_id != chosen.camera_id)
    camera = next(c for c in detect.scan(system, hold=others).cameras if c.camera_id == chosen.camera_id)
    if asked:
        width, height, rate = int(asked[0]), int(asked[1]), asked[2]
    else:
        mode = next(one for one in detect.device_info(0, camera).supported_modes if 30.0 in one.framerates)
        width, height, rate = mode.width, mode.height, 30.0
    buffers, keep = [], stamps.Stamps.add_meta

    def spy(self, sequence, data, flagged=False):
        buffers.append(bytes(data))
        return keep(self, sequence, data, flagged)

    stamps.Stamps.add_meta = spy
    source = V4L2Source()
    opened = source.open(CaptureRequest(camera.camera_id, width, height, rate))
    end, frames = time.perf_counter() + seconds, 0
    while time.perf_counter() < end:
        frames += source.read_frame(1.0) is not None
    source.close()
    data = source.diagnostics()
    print(f"{opened.width}x{opened.height} at {opened.fps_num}/{opened.fps_den} fps, {frames} frames in {seconds:g} s "
          f"({frames / seconds:.2f} fps), {len(buffers)} metadata buffers, "
          f"ts_kind {data['ts_kind']} ({data['ts_kind_reason']}), pts_frames {data['pts_frames']}, "
          f"pts_missing {data['pts_missing']}, usb_alt {data['usb_alt']}, usb_alt_left {data['usb_alt_left']}")
    if not buffers:
        return
    counts = sorted(len(meta.blocks(one)) for one in buffers)
    with_pts = sorted(meta.frame_part(one).pts_blocks for one in buffers)
    print(f"blocks for each frame: median {counts[len(counts) // 2]}, least {counts[0]}, most {counts[-1]}; "
          f"blocks with a PTS: median {with_pts[len(with_pts) // 2]}, least {with_pts[0]}, "
          f"frames with fewer than 2: {sum(count < 2 for count in with_pts)}")
    for name, rule in (("first", first_pair), ("group", group_pair)):
        print(name, replay(buffers, rule))


if __name__ == "__main__":
    main()

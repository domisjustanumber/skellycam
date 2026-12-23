# Evidence of 73SV: the modes above 30 fps on the Linux laptop

This file holds the measurement that
[ADR-73SV](../entries/73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md) uses.

Tool: the V4L2 source of the product code of this branch (Python 3.13.18), through the script
[`measure_v4l2_clock_pairs.py`](../scripts/measure_v4l2_clock_pairs.py). Command:
`uv run python decisions/scripts/measure_v4l2_clock_pairs.py <node> 10 <width> <height> <fps>`. Date: 2026-12-22.
System: the laptop of [the evidence of ADR-4WZX](4WZX-linux-usb-camera-measurements.md) (Ubuntu 26.04, kernel 7.0,
one Intel xHCI controller, uvcvideo with `nodrop` 1). Each run: one camera, one mode, 10 s, in its own process, with
each other camera held closed. 1 run for each mode, 23 runs. The raw output is not in git.

The scope is each mode with 720 lines or more and a width of 1280 or more, above 30 fps, of each camera that was
plugged in. The built-in webcam and the generic camera have no such mode. The Razer Kiyo Pro stayed closed.

| Camera | Modes | Frame rate that came | Blocks with a PTS for each frame (median; least) |
|---|---|---|---|
| C922 | 1280x720 at 60 fps | 53.9 fps | 50; 40 |
| OV9281 | 1280x720 and 1280x800, each at 60 and 120 fps | 60.3 and 120.4 to 120.5 fps | 133; 133 at 60 fps. 67; 66 at 120 fps |
| AR0234 colour | 1280x720, 1920x1080 and 1920x1200, each at 60, 80 and 120 fps | 60.1, 80.0 and 120.2 to 120.3 fps | 133; 133 at 60 fps. 100; 100 at 80 fps. 67; 66 at 120 fps |
| AR0234 mono | 1280x720, 1920x1080 and 1920x1200, each at 60, 90 and 120 fps | 60.1, 90.0 and 120.3 fps | 133; 133 at 60 fps. 89; 89 at 90 fps. 67; 66 at 120 fps |

In each of the 23 runs:

- the kind of time was `camera` with the reason `fit`, and each frame after the first fit had a stamp;
- no frame had fewer than 2 blocks with a PTS;
- the pair rule of `specs/unix-capture.md` 4.3.9 item 3 gave a first fit from -75.0 to 77.5 ppm, and no later fit
  moved the time by more than 0.36 ms;
- the alternate setting was 0 after the close;
- the kernel log had no line about USB or a camera.

The count of blocks follows the frame rate and not the size of the frame: about 8000 blocks each second divided by
the frame rate. The C922 has fewer blocks: about 2700 each second.

The C922 gave 53.9 fps in its 60 fps mode, with a spread of 3.8 ms between frames. The cause was not measured.

The AR0234 mono at 1920x1200 and 120 fps is the mode in which the USB controller logged two errors in an earlier
boot of that day, with another program. This run gave no such line.

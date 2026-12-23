# Evidence of 4WZX: measurements of USB cameras on one Linux laptop

This file holds the measurements that [ADR-4WZX](../entries/4WZX-choices-of-the-first-build-of-the-linux-v4l2-source.md)
and draft 4 of [`specs/unix-capture.md`](../../specs/unix-capture.md) use.

Tools: the last ten rows, but the row "Six cameras with the suite", come from the product code of this branch (Python 3.13.18) on the same laptop, on
2026-12-22. Each other row: the Linux test suite of this repository, `research/usb_cameras/suite/linux/` (`run_laptop.py`, with
`linuxlib/camworker.py` as its capture worker), Python 3.12.13, at commit `6053607e` of this branch. The runs were
made on 2026-12-21 and 2026-12-22 on one laptop: Ubuntu 26.04, kernel 7.0, one Intel xHCI controller, uvcvideo with
`nodrop` 1. The raw results (frames, logs, CSV files) are not in git. Each number below rests on the runs that its
line gives. Cameras: a built-in webcam (0bda:5521), two OV9281 (1bcf:2cd1), an AR0234 mono and an AR0234 colour
(both 1bcf:2d50), an AR0234 "Global Shutter" (32e4:5234), a C922 (046d:085c), a C930e (046d:0843), a generic camera
(4c4a:4a55) and a Razer Kiyo Pro (1532:0e05).

| Fact | Numbers | Runs |
|---|---|---|
| The PTS is steady | Jitter of the frame interval under 0.0001 ms on the webcam, the OV9281, the AR0234 and the Global Shutter; 0.001 ms on the C930e; 0.13 ms on the C922 | 15 s for each camera, 1280x720 at 30 fps; 1 or 2 runs |
| The arrival moves in steps | Driver time and arrival: jitter 1.8 to 2.6 ms; steps of about 4 ms | the same runs; 1,441,924 frames of one 2 h run |
| The first packet has the PTS of the frame before | Always on the OV9281 and the AR0234; on 255 of 442 frames of the Global Shutter; never on the webcam | the same runs |
| The declared clock rate can be wrong | Global Shutter: declared 48 MHz, measured 124.69 MHz | 2 runs |
| The first stamp after an open is wrong | 0 on the OV9281 and the Global Shutter; 43 ms and 19 s off the line in the 2 h run | each run |
| One model has no PTS | The generic camera sends no PTS | 1 run |
| One model has another scale | Kiyo Pro: SCR at 30 MHz, PTS in milliseconds | 1 run |
| A line over 2 h | No frame but the first more than 20 ms off; spread -0.3 to +0.6 ms (Global Shutter), -0.1 to +0.4 ms (OV9281) | 1 run of 2 h |
| The first frame can be damaged | 16 of 300 starts of the OV9281; no other frame of those starts | 300 starts of 3 s |
| Buffers | 4 buffers: 2 or 3 frames lost at 120 fps in each of 12 tries; 8 or 16 buffers: none | 12 tries for each count |
| A control set takes time | Up to 44 ms for a restore | the control runs |
| A value outside the range | A gain of -5 became the maximum gain on four models, with no error | 1 run for each model |
| A read-back can be old | C930e: 2 read-backs gave the old value | 1 run |
| A stopped camera keeps bandwidth | In 9 of 9 rounds, each USB 2 camera that stopped while the Global Shutter streamed at 200 fps kept its alternate setting; a start and a stop freed it after 0.6 to 3.5 s | 27 rounds |
| Identity | The two OV9281 report one serial text; only the port tells them apart; keys held over a port swap and a restart | 3 runs, 20 listings each |
| A long run | 2 h with four cameras at 120, 120, 200 and 30 fps: no sequence gap; 2 flagged frames, both while the cameras stopped | 1 run |
| The blocks of one USB transfer | Webcam, 1280x720 at 30 fps: 239 or 240 blocks for each frame, 32 for each transfer; the transfers 3.9 ms apart; the `ns` of two blocks of one transfer 2 to 5 µs apart. AR0234 mono, 1920x1200 at 30 fps: 267 blocks for each frame | `decisions/scripts/measure_v4l2_clock_pairs.py`, 3 runs of 20 s for each camera |
| The pair of the clock model | Rate of the first fit against the last fit, with the first block of each frame: 195, 198 and 130 ppm (webcam), 552, 532 and 664 ppm (AR0234). With the last block of the first transfer: -14, 29 and -56 ppm (webcam), -61, -72 and 56 ppm (AR0234). Largest step of the line at a new fit, first block: 0.25, 0.26, 0.14 ms (webcam), 0.70, 0.55, 0.90 ms (AR0234); last block of the first transfer: 0.05, 0.05, 0.14 ms (webcam), 0.07, 0.47, 0.20 ms (AR0234) | the same runs |
| The trials of the V4L2 source | Webcam, 8 s: 242 frames, no `sequence` gap, 211 frames with a camera stamp after the first fit, none missing and none outside the window; stamp interval median 33.2557 ms, 5 % to 95 % 33.2554 to 33.2558 ms; arrival 31.8 to 51.4 ms after the stamp; a set of the exposure 51 ms; the open 0.27 s, the close 0.11 s. AR0234 mono, 8 s: 241 frames, no gap, 211 with a camera stamp, none missing; stamp interval median 33.3937 ms, 5 % to 95 % 33.3936 to 33.3945 ms; measured camera clock 124.69 MHz; the first frame 1.66 s after `STREAMON`; the open 1.68 s, the close 0.05 s. Both: the restore passed, and the alternate setting was 0 after the close | 1 run for each camera of a trial script that is not kept, after the fixes of the code review; T-UNX-135 repeats the open through the app (both cameras `ready`, 30.08 and 29.96 fps) |
| Two cameras at the same time | Webcam and AR0234 mono, both 1280x720 at 30 fps, 8 s, one source object for each in one process: 243 and 249 frames, no `sequence` gap, no frame with the error flag, 211 and 218 frames with a camera stamp, none missing; stamp interval median 33.2558 and 33.3935 ms; the restore passed, and the alternate setting was 0 after each close | 1 run of a trial script that is not kept |
| Three cameras at the same time | One OV9281, the AR0234 mono and the webcam, each 1280x720 at 30 fps, 8 s, one source object for each in one process, 3 runs: no `sequence` gap; stamp interval median 33.238, 33.393 and 33.256 ms; each frame after the first fit had a camera stamp, but one frame of the webcam in 2 of the runs, which had the error flag and got no stamp; the restore passed, and the alternate setting was 0 after each close. The OV9281 alone through the app (T-UNX-135): `ready` | 3 runs of a trial script that is not kept; 1 run of the test |
| The blocks and the pair rule on four more cameras | 1280x720 at 30 fps, 20 s for each, alone. Blocks for each frame, all with a PTS (median, least): AR0234 colour 267, 267; C922 89, 84; OV9281 266, 265. No frame had fewer than 2 blocks with a PTS. Rate of the first fit against the last fit, first block against the group rule: 619 and 4 ppm (AR0234 colour), 308 and -23 ppm (C922), -102 and 15 ppm (OV9281). The generic camera (4c4a:4a55): each metadata buffer has 0 blocks; kind `driver`, reason `no-pts` | 1 run for each camera with `decisions/scripts/measure_v4l2_clock_pairs.py`; 2 runs for the generic camera |
| The generic camera is slow | It declares 30 fps and gives 25.9 fps at 1280x720 and 25.7 fps at 1920x1080, alone and with five other cameras, with alternate setting 1. Through the app (T-UNX-135) the rate check fails it: `declared 30.00 fps, measured 25.74 fps` | 4 runs |
| Each new model through the app | AR0234 colour and C922 (T-UNX-135, the first mode at 30 fps): `ready`. Kernel lines of these runs: `Failed to resubmit video URB (-1)` one time for the AR0234 colour, and `reset high-speed USB device` one time for the C922 at its open; the source made neither call | 1 run for each |
| Six cameras at the same time | OV9281, AR0234 mono, AR0234 colour, webcam, C922 and the generic camera (behind a USB 2 hub with 4 ports), each 1280x720 at 30 fps, 20 s, one source object for each in one process: no `sequence` gap, no frame with the error flag, no failed call; five cameras with the kind `camera` and each frame after the first fit with a stamp; the generic camera with the kind `driver`; the restore passed, and the alternate setting was 0 after each close; no kernel line | 1 run of a trial script that is not kept |
| Six cameras with the suite | The same six, one process for each, 1280x720 at 30 fps, 90 s (the test L-MULTI of the suite, all together): no start was refused; 29.9 to 30.1 fps, the generic camera 25.8 fps; no `sequence` gap; alternate settings 10, 8, 9, 7, 9 and 1. The Intel xHCI controller (8086:a36d) has one budget for each USB 2 root port | 1 run |

A run cannot be made again in the same form when the cameras are not at the laptop. The suite and its guide
(`research/usb_cameras/suite/linux/README.md`) make it again when they are.

The findings of the suite runs, with their run names, are in
[`FINDINGS.md`](../../research/usb_cameras/results/linux/laptop/FINDINGS.md). The raw output of the runs is not tracked.

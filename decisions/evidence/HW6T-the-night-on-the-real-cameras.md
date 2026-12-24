# Evidence of HW6T: the night on the real cameras

The run of rule 1 of [ADR-HW6T](../entries/HW6T-choices-of-the-night-session-on-the-real-cameras.md).

Tool: the hardware test T-UNX-170 of `specs/unix-capture.md` 6.3 (`skellycam/tests/capture/test_v4l2_night.py`), with the code of
the commit `57abde23` (Python 3.13.18). Command of each step: see the docstring of that file. Summary:
`uv run python -m skellycam.tests.capture.night_run <results>.jsonl`. The other numbers:
`uv run python decisions/scripts/analyse_night.py <results>.jsonl`. Date: 2026-12-24, 01:03 to 02:25. System: the laptop of
[the evidence of ADR-4WZX](4WZX-linux-usb-camera-measurements.md), kernel 7.0.0-48. Runs: 1 night, each step one time.
The raw files are not in git.

- Seven cameras at 1280x720 and 30 fps. In the hub `05e3:0626`: the AR0234 of [the run of ADR-V9AG](V9AG-corrupt-images-on-the-usb-hub.md)
  at USB 3 speed ("hub AR0234"), one OV9281, the C922 and the USB stick. Straight in the laptop: the other AR0234 at USB 3 speed
  ("straight AR0234"), the other OV9281 and the C930e. The seventh is the camera in the laptop. The Razer Kiyo Pro was not plugged in.
- No step stopped. Each camera was `ready` at each start: no false "too fast" in 134 starts of the app, 133 of them with the hub AR0234.
- After each close, the controls were back, and each USB reservation was 0.
- N1 ended with a false problem: the check of skellyspecs refused an APP1 segment of zeros that the OV9281 and the AR0234 write into
  each image. The check now accepts it, and the files of N1 pass.
- Lines of the kernel log: `reset high-speed USB device` for the C930e and the C922 at the start of N1, and
  `Failed to resubmit video URB (-1)` for the straight AR0234 one time at the first start of N6.

## The steps

"Lost buffers" is the count of the driver (`sequence`). "Skipped" are the good images that a camera sent above the rate of the slowest camera:
`replaced_count` and one warning explain all of them. The delay is the arrival less `sample_ns`: the least, the middle and the most.

### N1: 30 s, seven cameras

| Camera | Rows | Corrupt | Lost buffers | Skipped | Kind of time | Delay in ms |
|---|---|---|---|---|---|---|
| hub AR0234 | 899 | 0 | 0 | 0 | camera | 31.3, 33.4, 36.2 |
| straight AR0234 | 899 | 0 | 0 | 0 | camera | 31.3, 33.3, 35.7 |
| OV9281 on the hub | 899 | 0 | 0 | 3 | camera | 31.8, 33.9, 41.3 |
| OV9281 in the laptop | 899 | 0 | 0 | 3 | camera | 31.8, 33.9, 40.4 |
| C922 | 899 | 0 | 0 | 1 | camera | 42.6, 44.2, 46.0 |
| C930e | 899 | 2 | 0 | 4 | driver (`pts-one-block`) | 0.1, 0.2, 4.4 |
| camera in the laptop | 899 | 0 | 0 | 3 | camera | 31.5, 33.5, 38.8 |

### N2: 5 min, two AR0234

| Camera | Rows | Corrupt | Lost buffers | Skipped | Kind of time | Delay in ms |
|---|---|---|---|---|---|---|
| hub AR0234 | 8985 | 29 | 0 | 0 | camera | 6.1, 33.7, 37.9 |
| straight AR0234 | 8985 | 0 | 0 | 0 | camera | 31.3, 33.6, 37.0 |

- **The camera time**: 171 good images near a corrupt one. The error is 0.02 ms in the middle, 0.15 ms at 99 % and at most
  0.15 ms. None had no time. Before [ADR-56DX](../entries/56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md), the model was
  more than 5 ms wrong for 3183 of 5509 such images.
- The 29 black rows are the 29 corrupt images in the lines of the buffers and the count of the stop answer. The app showed the warning.
- This was the fifth start. The four starts before it had no corrupt image in about 485 images each, and the step starts again
  until a start has some. Thus the share of this recording is too high for a mean of such starts.

### N3: 30 s, the C922 with no metadata node

900 rows, 0 corrupt, 0 lost buffers, 0 skipped, the kind `driver` (`no-meta-node`) in each row. Delay in ms: 8.0, 8.3, 12.5.

### N4: 30 min, seven cameras

| Camera | Rows | Corrupt | Lost buffers | Skipped | Kind of time | Delay in ms |
|---|---|---|---|---|---|---|
| hub AR0234 | 53903 | 16 | 0 | 0 | camera | 5.4, 33.3, 47.0 |
| straight AR0234 | 53903 | 0 | 0 | 0 | camera | 31.3, 33.3, 50.2 |
| OV9281 on the hub | 53903 | 0 | 0 | 252 | camera | 31.8, 33.9, 52.2 |
| OV9281 in the laptop | 53903 | 0 | 0 | 252 | camera | 31.7, 33.8, 51.3 |
| C922 | 53903 | 0 | 0 | 97 | camera | 42.9, 45.3, 66.3 |
| C930e | 53903 | 2 | 0 | 248 | driver (`pts-one-block`) | 0.0, 0.1, 13.6 |
| camera in the laptop | 53903 | 0 | 0 | 223 | camera | 31.5, 33.6, 48.2 |

- The hub AR0234 had its first corrupt image at 438 s, and the other 15 from 1175 s to 1501 s. The app showed the warning.
- The 2 corrupt images of the C930e came one after the other, at 851 s here and at 20 s in N1. This camera is not on the hub.

### N5: 120 starts of 13 s, the hub AR0234 alone, with and without reads of the USB stick

| Reads of the stick | Starts | Images | Corrupt | for 1000 | in a start: least, middle, most | MB/s | Chance of the difference |
|---|---|---|---|---|---|---|---|
| none | 40 | 15711 | 382 | 24.3 | 7.6, 20.4, 66.2 | 0 | |
| 4 kB each 2 ms | 40 | 15695 | 414 | 26.4 | 7.7, 26.8, 58.4 | 2.05 | 0.42 |
| 64 kB each 2 ms | 40 | 15695 | 323 | 20.6 | 2.6, 17.8, 48.5 | 32.7 | 0.09 |

- Two comparisons: a chance below 0.025 is clear. None is.
- Of the 1119 corrupt images, 591 were split, 279 cut and 249 had only the flag. Each start had one or more.
- The means of "none" in each 10 blocks (8 to 9 min) were 39.9, 18.9, 20.9 and 17.6. The share does not change with the time in a start.
- In the 608 split images of N2 and N5, no later piece had a start mark, and no piece before the last had an end mark.

### N6: 5 starts, then 5 min, seven cameras with each of the 6 processors busy

| Camera | Rows | Corrupt | Lost buffers | Skipped | Kind of time | Delay in ms |
|---|---|---|---|---|---|---|
| hub AR0234 | 8986 | 0 | 0 | 0 | camera | 31.3, 33.8, 53.0 |
| straight AR0234 | 8986 | 0 | 0 | 0 | camera | 31.3, 33.6, 54.6 |
| OV9281 on the hub | 8986 | 0 | 0 | 41 | camera | 31.8, 34.4, 61.4 |
| OV9281 in the laptop | 8986 | 0 | 0 | 40 | camera | 31.8, 34.2, 48.6 |
| C922 | 8986 | 0 | 0 | 15 | camera | 43.2, 46.1, 59.9 |
| C930e | 8986 | 0 | 0 | 39 | driver (`pts-one-block`) | 0.1, 0.7, 14.1 |
| camera in the laptop | 8986 | 0 | 0 | 35 | camera | 31.5, 34.1, 50.7 |

All six starts had all seven cameras `ready`. The load ran to the end.

## The memory, the heat and the time

The memory is the sum of the app and its processes, as a mean of the first and of the last minutes. The heat is that of the processor, one
sample each minute, and in N6 one each second.

| Step | Memory in MB: first, last | Most heat | Time of the step |
|---|---|---|---|
| N1 | 697, 700 | 63 C | 44 s |
| N2 | 311, 320 | 63 C | 403 s |
| N3 | 225, 226 | 61 C | 40 s |
| N4 | 706, 722 | 70 C | 1893 s |
| N5 | not measured | not measured | 2025 s |
| N6 | 710, 713 | 100 C, for less than 20 s | 380 s |

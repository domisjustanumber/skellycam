# The results of the long fast runs

This file is evidence of [ADR-Y9XC](../entries/Y9XC-the-long-fast-runs.md). The trials and the limits are in
[Y9XC-trials-and-limits.md](Y9XC-trials-and-limits.md).

The runs of T-UNX-221 of 2026-12-24 [M]: one run of each step, Linux 7.0, Python 3.13.18. F1 ran at d3d4a2c4, and F2 to F5 at f00944a6. The
times are UTC. The summary of `fast_run.py` gives the numbers of the first table. The recordings are deleted, so only the timing files can
be read again.

| Run | Length | MB/s | Rows of each camera | Skipped images that the rates do not explain | Corrupt images | Verdict |
|---|---|---|---|---|---|---|
| F1: 720p60, 4 cameras | 30 min | 28 | 107,896 | 0 | 0 | reliable |
| F2: 720p120, 4 cameras | 21 min | 57 | 151,401 | 20 to 21 for each camera (0.014 %) | 0 | not reliable |
| F3: 1080p60, the OV9281 at 720p | 24 min | 51 | 85,956 | 0 | 0 | reliable |
| F4: 1080p120, the OV9281 at 720p, part 1 | 12.6 min | 111 | 90,465 | 0 to 0.7 | 2 for each camera | not reliable |
| F4, part 2 | 12.6 min | 114 | 90,469 | 0 to 1 | 3 for each camera, 4 for the OV9281 | not reliable |
| F5A: 720p120, 3 cameras | 21.4 min | 58 | 154,133 | 12 for each camera (0.008 %) | 0 | not reliable |
| F5B: 720p200, the Global Shutter, beside F5A | 21.3 min | 8 | 255,717 | 32 (0.013 %) | 0 | not reliable |

- In each run the driver lost no image. No decoded image (one for each second) was black or broken, and no image was repeated. The controls
  came back, no USB reservation stayed, and the kernel wrote no line about USB.
- The longest time between two images by the stamps is 19.5 ms at 60 fps, 8.9 ms at 120 and 5.5 ms at 200. The memory grew by 9 to 21 MB.
  The processor had 92 °C at most and 57 to 60 °C as the mean.
- F2, F3 and F5 are shorter than 30 min and F4 has two parts, because the disk must keep 25 GB free.
- The first check of F1 failed on a fault of the test. The verdict comes from the later check (item 14).

## The screen of the laptop

The script [`long_runs_and_the_screen.py`](../scripts/long_runs_and_the_screen.py) divides a run at the moment at which the screen changed.
An image is "late" when the time of the driver is over 3 ms behind the regular clock of its camera. A "moment" has at least three late
cameras within 30 ms. A log of the state of the screen ran from 19:00:36.

| Run | Screen | Time | Skipped images that the rates do not explain | Moments |
|---|---|---|---|---|
| F5 | off, to 19:59:03 | 14 min | Global Shutter 31 of 167,964; the others 12 each of 100,746 | 96 |
| F5 | on, after it | 7 min | Global Shutter 1 of 87,753; the others 0 of 53,387 | 0 |
| F4, part 1 | on, to 19:17:59 | 3 min | 0 | 0 |
| F4, part 1 | off, after it | 9.5 min | 0 to 0.7 | 10 |
| F4, part 2 | off | 12.6 min | 0 to 1 | 89 |
| F3 | off [NV], to the unlock at 18:58:17 | 10 min | 0 | 13 |
| F3 | on, after it | 13.5 min | 0 | 0 |

- The images came late only in the time with the screen off [M]. F5 and F4 show it in the two directions, in one recording each.
- Nobody recorded the state of the screen in F1 (21 moments) and F2 (137 moments), and in F3 before the unlock [NV].
- **Supposed [NV]:** the computer saves more power when the screen is off, and then it gives the USB data to the driver later. No measurement
  shows this mechanism.
- The late moments cost images in F2 and F5, but almost none in F4 and F3. The reason is not known [NV].
- **Supposed [NV]:** a part of the skipped images of F2 comes from the read of the controls of the OV9281, one time each second.
- Nobody made a run of 30 min at 120 or 200 fps with the screen on all the time. So it is not verified that such a run is reliable [NV].

## Corrupt images of all cameras at one time

F4 has five moments at which one image of each of the four cameras is corrupt, within 7.1 ms: 19:26:43.926, 19:26:51.955, 19:32:15.091,
19:32:17.103 and 19:33:51.299 [M]. One more corrupt image is of the OV9281 alone, at 19:33:07.294. No camera was on a hub.

- The screen was off at each of them. It was on for only 3 min of F4, so this shows no effect of the screen.
- F1, F2, F3 and F5 wrote at most 66 MB/s together and have none. Two trials of T4 with 109 and 106 MB/s have one and three such moments.
- **Supposed [NV]:** the cause is the computer and not a cable or a camera, because four cameras on four ports have it at one time. Perhaps
  the USB controller cannot put its data into the memory in time while the recorder writes to the disk.

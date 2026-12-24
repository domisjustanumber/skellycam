# Y9XC — The long fast runs

**Status:** proposed, 2026-12-24 (agent; commit to dom/hub-corrupt-run).

## Decision

1. The user asked for long runs at 60, 120 and 200 fps, at 720p and at 1080p where possible, with as many cameras as possible at one
   time (2026-12-24, Q93 of that session, not a Q number of this log). A recording is deleted after its check, and its
   measurements and timing files stay (Q94 of that session).
2. The run is T-UNX-221 ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)). The docstring of
   `skellycam/tests/capture/fast_run.py` states the runs, the order of the smaller sets and what "reliable" means, before the run.
3. The Global Shutter at 200 fps runs in a second app beside the other cameras at 120 fps. One group has one rate, and one manager
   takes no second group: an apply with a group goes to that group. The product does not change.
4. A trial of 60 s gives the cameras, the length and the use of the clock data of its long run.
5. The clock data (each PTS and each pair of the clock model) comes from the camera process of the test, with no change of the
   product. When a trial loses images with it, the long run has none.
6. The places: the OV9281 in laptop port 1, the AR0234 DCXIN in port 2, the Global Shutter in port 3 and the AR0234 DECXIN in
   port 4. The check before a step refuses each other place.
7. The verdict "reliable" has two limits from saved runs (Evidence). The rate of a camera, by its own arrival times, is within 1 % of
   the asked rate. At most 2 skipped images stay with no explanation. The group takes the rate of its slowest camera, so the app skips
   images of each faster one: a skipped image is no loss when the two rates explain it.
8. When the disk holds less than 15 minutes, a long run has two parts, each with its checks and its delete. The result says
   "2 x N min, not continuous". It is no long run of that total.
9. The runs have no preview consumer, as the 30 minutes of T-UNX-170 (N4). So they say nothing about the cost of a preview.

## Reason

- The recordings of the night ran at 30 fps. The product gives 60 fps and more, and no long run through its recorder shows it.
- The AR0234 DCXIN dropped off laptop port 1 again (2026-12-24, 3 times in 9 s, with no hub and no stream). The likely cause is the
  USB 3 link between this camera and that port. The OV9281 is a USB 2 camera and does not use the USB 3 wires, so it goes there.
- The cause is not proven [NV]. Power or contact in the port would also harm a USB 2 camera. Thus a fault of the OV9281 in these runs
  can come from the port.
- Two groups in one app would need a change of the group manager. Two apps test the same cameras, bus, processor and disk.

## Evidence

The run has not started. The mode lists of the cameras are from earlier runs, and the trial checks them.

The limits [M], from saved runs of 2026-12-21 to 2026-12-24, Python 3.13.18, script
[`rates_of_the_fast_run_cameras.py`](../scripts/rates_of_the_fast_run_cameras.py):

| Runs | Result |
|---|---|
| N4 of T-UNX-170: 7 cameras, 1800 s at 30 fps, no image lost by the driver | 0 to 252 images skipped, -1.3 to 0 not explained by the rates |
| N1, N2, N3 and N6: 1 to 7 cameras, 30 to 300 s | 0 to 41 skipped, -2.4 to 0 not explained |
| Both AR0234 in N1, N2, N4 and N6 | 0.9982 to 0.9983 of the asked 30 fps |
| Global Shutter, 162 runs of 3 to 60 s at 60 to 200 fps, 720p and larger | 0.9949 to 1.0018 of the asked rate |
| OV9281, 74 runs of 3 to 60 s at 60 and 120 fps, 720p and larger | 1.0000 to 1.0027 of the asked rate |

The largest difference is 0.51 %, and the limit is two times that. No saved run gives the rate of the two AR0234 above 30 fps [NV]: the
trials show it.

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
9. A time between two images of a camera over 3 periods, and over one period and 25 ms, makes a run not reliable. The stamps give the
   time, and the summary always gives the longest one. A camera that stands still for
   1.9 s fails no other check: a stall needs 2 s, its rate falls by under 1 %, and this rate explains the skips of the others.
10. In F5 the second app starts its camera after the first app, and only then both record. It stops first, also when
    the first app has an error: that app writes `leaving` and waits up to 60 s.
11. A black, broken or repeated image makes a run not reliable. At most 20 files of such images and of the images beside them stay
    outside the repository, and the recording goes. Each other fault that is not expected keeps the recording.
12. In each run the test times the steps of the camera loop in the camera process, also with no clock data. Each image that took too
    long gets one row. The product does not change.
13. The runs have no preview consumer, as the 30 minutes of T-UNX-170 (N4). So they say nothing about the cost of a preview.

## Reason

- The recordings of the night ran at 30 fps. The product gives 60 fps and more, and no long run through its recorder shows it.
- The AR0234 DCXIN dropped off laptop port 1 again (2026-12-24, 3 times in 9 s, with no hub and no stream). The likely cause is the
  USB 3 link between this camera and that port. The OV9281 is a USB 2 camera and does not use the USB 3 wires, so it goes there.
- The cause is not proven [NV]. Power or contact in the port would also harm a USB 2 camera. Thus a fault of the OV9281 in these runs
  can come from the port.
- Why the app skips images, from the code: the waiting place of a camera holds one image, and a newer one replaces it. The gate gives
  no camera its next image before each camera has the current one. So one slow camera makes each camera skip about the same number.
  The room is one to two periods: 8 to 17 ms at 120 fps, 5 to 10 ms at 200 fps. This is a fact about the product. The matching between
  cameras stays by count ([ADR-KR28](KR28-answers-of-the-user-of-2026-12-23-on-the-linux-camera-work.md)).
- Two timed tests with fake cameras skipped images like this, with all cameras in one process. The commits 5a51353c and 769f835e name a
  busy machine as the cause. No measurement shows that. The likely cause is the one lock of Python that these cameras share [NV]. Now
  the two tests have one process for each camera, as the run.
- Two groups in one app would need a change of the group manager. Two apps test the same cameras, bus, processor and disk.

## Evidence

The long runs have not started. The trials ran one time each, at 769f835e, on 2026-12-24 [M]. All four cameras ran in each mode. The
driver lost no image. No image was corrupt, black, broken or repeated.

| Trial | MB/s | Skipped images that the rates do not explain, of all | Verdict |
|---|---|---|---|
| T1: 720p60 | 31 | 0 | reliable |
| T2: 720p120 | 64 | 0 | reliable |
| T3: 1080p60 | 56 | 0 | reliable |
| T4: 1080p120, with the clock data | 115 | 22 to 23 of 7,200 for each camera (0.3 %) | not reliable |
| T4 again, with no clock data | 116 | 5 to 6 of 7,200 for each camera (0.08 %) | not reliable |
| T5A: 720p120, 3 cameras | 57 | 1 to 2.2 of 8,400 for each camera (0.03 %) | not reliable |
| T5B: 720p200, the Global Shutter | 10 | 4 of 12,000 (0.03 %) | not reliable |

- The clock data can cost images at 115 MB/s. One pair of trials does not prove it [NV]. The long F4 and F5 run with no clock data.
- The limit of 2 images does not change with the length, so it is strict for a long run. The summary also gives the share.
- The transfers of the USB driver take a part of the time. A transfer has [at most 32
  packets](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1807-L1813)
  (`UVC_MAX_PACKETS`), and these cameras have one packet each 125 µs (`bInterval` 1). So the app gets data each 4 ms. In the trials 92
  to 99 % of the times between two arrivals are within 0.25 ms of a multiple of 4 ms (the script below) [M]. At 200 fps, images thus arrive 4 or 8 ms
  apart, not 5.

The limits [M], from saved runs of 2026-12-21 to 2026-12-24, Python 3.13.18, script
[`rates_of_the_fast_run_cameras.py`](../scripts/rates_of_the_fast_run_cameras.py):

| Runs | Result |
|---|---|
| N4 of T-UNX-170: 7 cameras, 1800 s at 30 fps, no image lost by the driver | 0 to 252 images skipped, -1.3 to 0 not explained by the rates |
| N1, N2, N3 and N6: 1 to 7 cameras, 30 to 300 s | 0 to 41 skipped, -2.4 to 0 not explained |
| Both AR0234 in N1, N2, N4 and N6 | 0.9982 to 0.9983 of the asked 30 fps |
| Global Shutter, 162 runs of 3 to 60 s at 60 to 200 fps, 720p and larger | 0.9949 to 1.0018 of the asked rate |
| OV9281, 74 runs of 3 to 60 s at 60 and 120 fps, 720p and larger | 1.0000 to 1.0027 of the asked rate |

In N1 to N6 the longest time between two images is 48.6 ms at 30 fps, by the stamps [M]. This is 15 ms late. The lateness can be
the same at a faster rate, so the limit is at least one period and 25 ms: 50 ms at 60 fps, 33.3 ms at 120 and 30 ms at 200. The check
uses the stamps: they tell when the camera gave the image. The arrival also has the wait of the USB transfer and of the computer. In
the trials the longest time is 1.05 periods by the stamps, and 25.7 ms at 120 fps and 15.5 ms at 200 fps by the arrival [M].

The timers of item 12 cost 2.0 to 2.1 µs for each image, and 4.4 to 4.6 µs with a row (100,000 and 20,000 calls, 3 times, an
empty loop, the same script) [M].

The largest difference is 0.51 %, and the limit is two times that. In the trials both AR0234 gave 59.94 fps of 60 and 120.08 fps of
120 (0.9990 to 1.0007) [M], so the limit is also good for them.

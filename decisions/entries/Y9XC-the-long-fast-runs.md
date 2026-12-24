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
4. A trial of 60 s gives the cameras and the length of its long run.
5. The clock data (each PTS and each pair of the clock model) comes from the camera process of the test, with no change of the
   product. Each long run has it, because it holds the arrival of an image that the app replaced. A trial that lost images runs
   again without it, to compare the two.
6. The places: the OV9281 in laptop port 1, the AR0234 DCXIN in port 2, the Global Shutter in port 3 and the AR0234 DECXIN in
   port 4. The check before a step refuses each other place.
7. The verdict "reliable" has two limits from saved runs (Evidence). The rate of a camera, by its own arrival times, is within 1 % of
   the asked rate. At most 2 skipped images stay with no explanation. The group takes the rate of its slowest camera, so the app skips
   images of each faster one: a skipped image is no loss when the two rates explain it.
8. When the disk holds less than 15 minutes, a long run has two parts, each with its checks and its delete. The result says
   "2 x N min, not continuous". It is no long run of that total.
9. A time between two images of a camera over 3 periods, and over one period and 25 ms, makes a run not reliable. The stamps give the
   time, and the summary always gives the longest one. A camera that stands still for 1.9 s fails no other check: a stall needs 2 s,
   its rate falls by under 1 %, and this rate explains the skips of the others.
10. In F5 the second app starts its camera after the first app, and only then both record. It stops first, also when
    the first app has an error: that app writes `leaving` and waits up to 60 s.
11. A black, broken or repeated image makes a run not reliable. At most 20 files of such images and of the images beside them stay
    outside the repository, and the recording goes. Each other fault that is not expected keeps the recording.
12. In each run the test times the steps of the camera loop in the camera process, also with no clock data. The log line about dropped
    images is a step of its own. Each image that took too long gets one row. The product does not change.
13. The runs have no preview consumer, as the 30 minutes of T-UNX-170 (N4). So they say nothing about the cost of a preview.
14. When the checks of a long run fail after its line `take`, the call `judge` of `fast_run.py` does them again from the files and
   the lines of the run. Each line of this result names the facts that are not from the live run. The recording goes only with a
   second call, `delete`.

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
- The [supposed causes](../evidence/Y9XC-trials-and-limits.md#the-supposed-causes-of-the-skipped-images) of the skips in the trials are
  not proven [NV].
- Two timed tests with fake cameras skipped images like this, with all cameras in one process. The commits 5a51353c and 769f835e name a
  busy machine as the cause. No measurement shows that. The likely cause is the one lock of Python that these cameras share [NV]. Now
  the two tests have one process for each camera, as the run.
- Two groups in one app would need a change of the group manager. Two apps test the same cameras, bus, processor and disk.

## Evidence

[Y9XC-trials-and-limits.md](../evidence/Y9XC-trials-and-limits.md) has the results of the trials, the times of the USB transfers and the
numbers of the limits. The trials at 60 fps and at 720p120 are reliable. The driver lost no image in any trial. At 1080p120 and in F5 the
app skipped 0.01 to 0.3 % of the images.

[Y9XC-long-runs.md](../evidence/Y9XC-long-runs.md) has the results of the long runs: F1 and F3 (60 fps) are reliable. F2 and F5 skipped
up to 0.014 % of the images, in F5 almost only with the screen of the laptop off. F4 has corrupt images.

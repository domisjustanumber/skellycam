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
6. The runs have no preview consumer, as the 30 minutes of T-UNX-170 (N4). So they say nothing about the cost of a preview.

## Reason

- The recordings of the night ran at 30 fps. The product gives 60 fps and more, and no long run through its recorder shows it.
- Two groups in one app would need a change of the group manager. Two apps test the same cameras, bus, processor and disk.

## Evidence

None yet: the run has not started. The mode lists of the cameras are from earlier runs, and the trial checks them.

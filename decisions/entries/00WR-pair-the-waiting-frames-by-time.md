# 00WR — Keep the waiting frames above 62 fps and pair them by time

**Status:** proposed, 2026-12-18 (an agent; waits for the user).

## Decision

1. The waiting place of a camera holds more than one frame above 62 fps, so that no delivery replaces a frame that the gate still needs.
2. The group frame gets the waiting frame of each camera whose time is nearest, not the next frame in the count. A faster camera skips a frame when that gives the nearer time.
3. The time of a frame comes from a steady clock fitted to its frame numbers. The sample times of Windows go in steps of 16 ms, so they are not good enough alone.
4. Item 1 without item 2 is not built: it makes the time between paired frames longer.

## Reason

- Windows gives the frames of a USB camera each 16 ms. At 120 fps, most deliveries have two frames, and about five in each second have only one. When camera A gets one frame, the gate holds camera B, and the second frame of B waits. The next delivery then replaces it. This occurs only when the deliveries of the two cameras come at almost the same time.
- The gate pairs by count. The first pair of a run sets the time between the cameras by chance, and the gate keeps it. Thus pairs can be almost one frame apart, also at 60 fps.

## Consequences

- In the replay, a pair by time must wait for the next frame of the other camera: 6 ms on average at 120 fps and 13 ms at 60 fps.
- The faster camera still skips about 5 frames in 10 s, because its clock is faster.
- Item 2 changes the rule of the gate at each rate. It needs a design, the spec (4.3 and 5.2 of `windows-capture.md`), failing tests and a camera-safety review before the code.

## Evidence

`decisions/scripts/replay_gate_arrivals.py capture` and then `decisions/scripts/pair_by_time.py`, 2026-12-18, one Windows 11 computer: Global Shutter Camera MJPG 1920x1080 (USB 3) and DECXIN MJPG 1280x800 (USB 2), manual exposure. 8 runs of 10 s at 120 fps and 3 at 60 fps. The first script keeps the time of each delivered frame with no gate. The second script replays them.

| Rate, rule | Frames lost by the two cameras, all runs | Mean time between paired frames, each run | Highest 99th percentile |
|---|---|---|---|
| 120 fps, the gate of today | 0 to 26 for each camera | 2.7 to 9.0 ms | 14.4 ms |
| 120 fps, a place of 2 only | 0 to 4 | 5.4 to 12.8 ms | 22.3 ms |
| 120 fps, pairs by time | 4 to 5 and 0 | 2.0 to 2.1 ms | 4.1 ms |
| 60 fps, the gate of today | 0 to 3 | 13.5 to 15.8 ms | 26.7 ms |
| 60 fps, pairs by time | 4 to 5 and 0 to 1 | 4.2 ms | 8.3 ms |

The product showed the two kinds of run: takes of 10 s at 120 fps lost 0/5, 0/4 and 35/40 frames.

Not measured: a fixed delay between the two cameras (it needs a light that both cameras see), the rate 30 and the rate 200 fps, the changed product, other computers and other systems.

## Alternatives rejected

- **Only a longer waiting place.** It keeps the frames, but the pairs are farther apart.
- **Remove the gate now (phase 8).** It is a much larger change.

## Open work

The user decides. Then: design, spec, tests, review, code, and a run with real cameras.

# 00WR — More than one waiting frame above 62 fps

**Status:** proposed, 2026-12-18 (an agent; waits for the user).

## Decision

1. The waiting place of a camera holds `max(1, ceil(rate × 0.016 s))` frames, with the rate that the camera granted: 1 frame to 62 fps, 2 at 80 and 120 fps, 3 at 150 fps, 4 at 200 fps.
2. `take` gives the oldest frame that waits. When the place is full, a new frame replaces the oldest frame. The replaced frame counts in `replaced_count`, and its discontinuity moves to the frame after it.
3. At 30 and 60 fps nothing changes.
4. The lockstep gate does not change.

## Reason

- Windows gives the frames of a USB camera each 16 ms. At 120 fps, most deliveries have two frames, and about five in each second have only one.
- When camera A gets one frame, the gate holds camera B, and the second frame of B waits. The next delivery then replaces it. This occurs only when the deliveries of the two cameras come at almost the same time. Thus one run is good and the next run is bad.
- A place for two frames keeps that frame.

## Consequences

- A camera whose clock is faster can fill the place and stay one frame ahead. In the replay the mean time between paired frames went up by 2 to 5 ms, and the 99th percentile from 12 to 17 ms up to 15 to 30 ms.
- A faster camera still loses a frame for each frame that it is ahead: 2 to 4 of 1194 in 10 s. No place size prevents this in a long take.
- The change touches the capture. It needs the spec (4.3 and 5.2 of `windows-capture.md`), failing tests, and a camera-safety review before the code.

## Evidence

`decisions/scripts/replay_gate_arrivals.py`, 2026-12-18, one Windows 11 computer: Global Shutter Camera MJPG 1920x1080 (USB 3) and DECXIN MJPG 1280x800 (USB 2), manual exposure. `capture` keeps the time of each delivered frame with no gate. `replay` is a model of the gate with a place of 1 to 4 frames. 8 runs of 10 s at 120 fps and 3 at 60 fps.

| Rate, place | Lost frames of the two cameras, each run |
|---|---|
| 120 fps, 1 frame | 0/4, 0/5, **21/26**, 1/6, 1/4, 0/4, **22/26**, **15/20** of 1172 to 1194 |
| 120 fps, 2 frames | 0/3, 0/4, 0/4, 0/4, 0/2, 0/2, 0/4, 0/4 of 1194 |
| 60 fps, 1 frame | 0/2, 0/3, 0/3 of 597 |

The product showed the same two kinds of run: takes of 10 s at 120 fps lost 0/5, 0/4 and 35/40 frames.

Not measured: the changed product, a place of 4 frames at 200 fps, other computers and other systems.

## Alternatives rejected

- **A place of 3 or 4 frames at 120 fps.** It saves at most 4 more frames in 10 s, and the mean time between paired frames goes up to 11 to 18 ms.
- **Pair the frames by their times, with no gate.** This is the better end state. It is the removal of the gate (phase 8), a much larger change.

## Open work

The user decides. Then: spec, tests, review, code, and a run with real cameras at 120 and 200 fps.

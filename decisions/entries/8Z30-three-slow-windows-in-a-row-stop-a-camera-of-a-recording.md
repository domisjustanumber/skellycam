# 8Z30 — Three slow windows in a row stop a camera of a recording

**Status:** absorbed into [`specs/windows-capture.md#103-during-a-recording-d39`](../../specs/windows-capture.md#103-during-a-recording-d39), [`specs/windows-capture.md#233-weak-points`](../../specs/windows-capture.md#233-weak-points), 2026-12-21; was accepted, 2026-12-21 (user).

## Decision

This entry supersedes [ADR-02B9](02B9-a-camera-that-goes-slow-during-a-recording-is-stopped.md). The words of the user: "yes, make
it three slow seconds in a row".

1. During a recording, a camera stops when three windows of 1 s in a row are each more than 3 % below its mode rate
   (`SLOW_WINDOWS = 3` in `rate_check.py`). This replaces item 3 of ADR-02B9.
2. Each other rule of ADR-02B9 stays: [`specs/windows-capture.md` 10.3](../../specs/windows-capture.md#103-during-a-recording-d39).

## Reason

At 30 fps, one frame is 3.3 % of a window of 1 s. Thus one lost frame makes a window slow. In 31 minutes of healthy runs at
30 fps, 6 windows are slow. With two windows, the estimate is one false stop in about 30 hours of one camera. With three, it
is one in some thousands of hours.

## Consequences

- A camera at half its rate stops after 2.1 to 3.2 s, not after 1.1 to 2.1 s. The other cameras lose frames for 1 s more.

## Evidence

`decisions/scripts/check_slow_camera_rule.py` of ADR-02B9 reads `SLOW_WINDOWS`. With 3, on the same data, 2026-12-21: its
line "two windows of 1 s" gives 0 of 157 healthy runs stopped, 10 of 10 slow runs stopped, and the stop of a half rate after
2.1 to 3.2 s, median 2.6 s. The line "healthy at 30 fps" gives 6 slow windows in 31 minutes.

## Alternatives rejected

- **Two windows** (ADR-02B9): two lost frames at 30 fps, 1 s apart, stop a healthy camera.

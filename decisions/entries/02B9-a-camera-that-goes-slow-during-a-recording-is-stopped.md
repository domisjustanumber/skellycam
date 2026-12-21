# 02B9 — A camera that goes slow during a recording is stopped

**Status:** superseded by [8Z30](8Z30-three-slow-windows-in-a-row-stop-a-camera-of-a-recording.md), 2026-12-21; was absorbed into [`specs/windows-capture.md#103-during-a-recording-d39`](../../specs/windows-capture.md#103-during-a-recording-d39), [`specs/windows-capture.md#233-weak-points`](../../specs/windows-capture.md#233-weak-points), 2026-12-21; was accepted, 2026-12-21 (user, items 1 and 2; the other items are choices of an agent).

## Decision

The words of the user: "If it's mid-take, then I would rather have a catch that kills the camera rather than drag the whole group
down", and "yes" to "stop any camera running more than 3% slow for 2 seconds during a recording, while the others carry on".

1. During a recording, a camera that is more than 3 % below its rate for 2 s is stopped. The other cameras record on.
2. This replaces item 3 of [ADR-2GYZ](2GYZ-decisions-of-the-user-on-rates-above-30-fps.md) during a recording only.
3. "For 2 s" means two windows of 1 s in a row, each more than 3 % slow. One late frame then stops no camera.
4. A slow camera stays when no other camera keeps its rate: the last camera, or all cameras at the same time.
5. The stop uses the path of each other camera that fails in a recording: `dead` with the code `rate-low`, placeholder
   rows to the end, `camera_dead` in the manifest, and a restore of the controls. The camera does not count as wedged.
6. No stop on a source that does not count delivered frames (OpenCV, thus Linux and macOS for now).

## Reason

- The gate runs at the rate of the slowest camera. In the runs of [ADR-00WR](00WR-pair-the-waiting-frames-by-time.md), one camera
  at 30 fps in a 60 fps group made each other camera lose half its frames.
- The limit of 3 % is the limit of the opening check.
- Item 4: with no camera left at the rate, a stop helps no camera and loses the recording. A busy computer makes all cameras slow.

## Consequences

- The other cameras lose frames for up to about 2 s before the stop. The log and the sidecar show them.
- The camera streams until the end of the recording and is closed then. "Apply again" opens it. Until then, or until the user
  removes it from the selection, a new recording does not start (409), as with each failed camera.
- With one camera at its rate, each slow camera stops, one after the other.
- A camera that sets its own exposure (`CAMERA`) can stop because the light goes down.
- At 30 fps, one lost frame in each of two windows in a row stops a camera. See the evidence.

## Evidence

`decisions/scripts/check_slow_camera_rule.py`, 2026-12-21, on arrival times recorded on one Windows 11 computer: 71 sidecars of
SkellyCam, 3 of FreeMoCap, and three runs files of `replay_gate_arrivals.py`. 157 runs of a camera at its rate, 43 minutes in all, with 11
frames more than 40 ms late, and 10 runs of a camera below its rate. Each run at the rate starts from 10 places.

| Rule | Runs at the rate that it stops | Slow runs that it stops | Half the rate from the middle of a run: time to the stop |
|---|---|---|---|
| Two windows of 1 s in a row | 0 of 157 | 10 of 10 | 1.1 to 2.1 s, median 1.5 s |
| One window of 2 s that moves with each frame | 1 of 157 | 10 of 10 | 0.1 to 0.2 s |

The half rate is made from the recorded times. The sidecars are recordings of the user, and git does not hold them. Not
measured: recordings of more than some minutes, and a real camera that becomes slow during a recording.

In 31 minutes of the healthy runs at 30 fps, 6 windows are slow, no two of them in a row. With 11 such windows in an hour at
random places, one camera in about 30 stops without a cause in an hour. With three windows in a row, it is one in some
thousands, and the stop comes after 2.1 to 3.2 s (median 2.6 s). At 60 fps and above, no window of 12 minutes is slow. The
user approved 2 s before this number was known, so the question goes to the user.

## Alternatives rejected

- **One window of 2 s.** At 60 fps, a pause of 60 ms is more than 3 % of it. One late frame stops the camera.
- **Blocks of 60 frames, as before.** The time to the stop grows when the camera is slower: 4 to 6 s from 60 to 30 fps.

## Open work

[`specs/windows-capture.md`](../../specs/windows-capture.md#233-weak-points)

# 00WR — Keep the count gate, and let a late camera skip a frame so that the pairs are near in time

**Status:** proposed, 2026-12-18, changed 2026-12-21 (an agent; waits for the user).

## Decision

The design. No code is built before the user accepts it.

1. **The gate stays, and the recorder stays after it** ([ADR-6TF1](6TF1-the-recording-stays-after-the-gate-and-each-dropped-frame-is-in-the-log.md)).
   It still pairs by count, each camera still gives one frame for each group frame, and the group frame numbers stay. Only the frame that a camera gives changes.
2. **The waiting place is longer.** It holds the frames of one Windows delivery (16 ms) and one more: 2 frames at 30 and 60 fps,
   3 at 120 fps, 5 at 200 fps. When it is full, the newest frame replaces the oldest, as now. After a pause, only the newest stays.
3. **Each camera has a clock.** The source feeds it at each delivery, also in a pause. The period comes from the last 4 s of
   arrivals. The offset comes from the earliest arrival of the last 2 s. One frame time is not good enough, because Windows
   gives the frames in steps of 16 ms.
4. **The pace camera** is the camera of the gate with the longest period. Another camera takes this place only when its period
   is longer by more than 0.02 %.
5. **The skip rule.** Before a camera gives a frame, it compares the times of the last group frame that all cameras gave:
   - A camera that is more than half a period (and 0.5 ms) before the pace camera drops its oldest waiting frame.
   - The pace camera drops one when another camera is more than one period (and 0.5 ms) after it.
   - A camera skips at most one frame in one group frame. It can wait for its next frame after a skip.
6. **With no good clock, the gate of today applies.** No camera skips when a clock of a gate camera is not ready: in the first
   2 s of a camera, for 0.5 s after a stall or a lost USB frame, and with a source that has no clock (OpenCV, Linux and macOS
   for now). It is also not ready when the frames of the camera in the last 2 s are not within 3 % of the group rate. The
   waiting place then holds one frame, as today.
7. **Stall, pause, join.** The rules of today stay: the stall rule of 2 s, the pause before a take, and the join at the largest
   gate count. A stalled camera holds the group until it is `dead`; then it is out of the gate and the pace. A camera that joins
   starts with a new clock, and the group uses item 6 until it is ready.
8. **The numbers.** A skipped frame is not in the recording. The row after it has the flag `gap`, and the log line of 10.8 of
   `windows-capture.md` counts it. The camera also publishes its own count of skips, and the
   opening check does not fail for one.
9. **Where the code is.** The clock and the skip rule are one module with no camera and no process in it, for example
   `skellycam/core/camera/capture/frame_clock.py`. The camera publishes the times of its last two group frames, its period and
   "ready" in its shared status. FreeMoCap imports the package as now.

## Reason

- The gate pairs by count. The first group frame sets the time between the cameras by chance, and the gate keeps it.
- At 120 fps most deliveries have two frames, and about five in each second have one. When camera A gets one, the gate holds
  camera B, and the next delivery replaces the second frame of B. This loses frames when the deliveries of the cameras come
  at almost the same time.
- A longer place alone keeps the frames, but the pairs are much farther apart. The skip rule corrects that.
- The priorities of the user (2026-12-21): the time of capture, then no frame lost to disk, then one frame of each camera in each
  group frame. The recorder is after the gate, so a frame that the gate drops is lost to disk.
- The rate guard of item 6 is necessary. The first version had no guard. With one camera at the wrong rate it was worse than
  the gate of today.

## Consequences

- **FreeMoCap changes nothing.** The contract of [`host-api.md`](../../specs/host-api.md) section 5 stays true: equal group
  frame, equal gate count, and less than about one period apart. The live view and the recordings get the nearer pairs.
- A faster camera still leaves out some frames, because its clock is faster. Only a trigger cable stops this. Some DECXIN
  models have a trigger input.
- The clocks know when a frame arrives, not when the sensor takes it. A fixed delay of one camera model stays in the pairs.
  At 30 fps, the sample time of Windows is about 32 ms before the arrival on some models and less than 1 ms on others. A
  light that all cameras see can tell which time is right.
- The rule changes the gate at each rate, also at 30 fps. It is camera-safety work.

## Evidence

[The replay of 2026-12-18](../evidence/00WR-replay-of-the-time-gate.md): recorded arrivals of real cameras, the mean time between
the frames of a group frame:

| Cameras | The gate of today | This design |
|---|---|---|
| Two at 120 fps | 2.6 to 8.9 ms, and up to 21 frames lost in 9 s | 2.0 to 2.2 ms, and up to 4 skipped |
| Five at 120 fps | 7.0 to 9.2 ms, and 14 to 40 frames lost in 8 s | 4.0 to 5.4 ms, and 0 or 1 skipped |
| Five and six at 60 fps | 14.1 to 24.7 ms | 8.5 to 9.5 ms |
| Seven and eight at 30 fps | 40.0 to 51.5 ms | 20.7 to 24.6 ms |

A frame waits 1.6 ms or less on average. Made-up cameras tested lost frames, a stall, a pause and 200 fps. Not measured: the
changed product, two real cameras at 200 fps, and the real time between the images.

## Alternatives rejected

- **Only a longer waiting place.** See the table.
- **Hold each group frame until the nearest frame of each camera is known.** The pairs at 120 and 60 fps are as near, but a
  frame waits 6 to 13 ms on average, and the gate needs a new protocol.
- **Remove the gate now (phase 8).** It is a much larger change, and FreeMoCap must change with it.

## Open work

The user decides. Then: the spec (4.3, 5.2 and 5.3 of `windows-capture.md`, section 5 of `host-api.md`), failing tests, a
camera-safety review, the code, and runs with real cameras.

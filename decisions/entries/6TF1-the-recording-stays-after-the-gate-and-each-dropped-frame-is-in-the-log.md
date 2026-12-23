# 6TF1 — The recording stays after the gate, and each dropped frame of a recording is in the log

**Status:** absorbed into [`specs/windows-capture.md#108-the-line-of-the-dropped-frames-of-a-recording`](../../specs/windows-capture.md#108-the-line-of-the-dropped-frames-of-a-recording), [`specs/windows-capture.md#231-not-built`](../../specs/windows-capture.md#231-not-built), 2026-12-21; was accepted, 2026-12-21 (user).

## Decision

The words of the user: "ok so for now let's keep the record after the gate and just log when frames are dropped. Having
recordings of different lengths is going to break all kinds of things downstream, so it goes later, with our work to review
removing the lockstep gate entirely."

1. The recorder stays after the lockstep gate. The recordings of a take keep equal lengths.
2. The log tells when a recording drops frames.
3. To record each frame before the gate is a later step. One review decides it together with the removal of the gate (phase 8).

The form of the line is a choice of the agent: at most one line a second for each camera, level WARNING, with the row of the
timing sidecar.

## Reason

- The clocks of two cameras are never equal. In the runs of [ADR-00WR](00WR-pair-the-waiting-frames-by-time.md), the fastest
  camera made 6 to 25 frames a minute more than the slowest. All frames on disk thus means files of different lengths.
- The app already counted the dropped frames in the status and marked them in the sidecar. The log had no line for them.

## Alternatives rejected

- **One line for each dropped frame.** A camera that waits for a slower one can drop 30 or more frames a second.

# D4FK — The kind of time of a frame goes with the frame

**Status:** absorbed into [`specs/recorder.md#78-the-kind-of-time-of-sample_ns`](../../specs/recorder.md#78-the-kind-of-time-of-sample_ns), [`specs/recorder.md#65-the-timing-sidecar-csv`](../../specs/recorder.md#65-the-timing-sidecar-csv), [`specs/recorder.md#41-recorderframe-r10`](../../specs/recorder.md#41-recorderframe-r10), [`specs/recorder.md#123-conformance-check-against-skellyspecs`](../../specs/recorder.md#123-conformance-check-against-skellyspecs), [`specs/windows-capture.md#42-what-read_frame-returns-per-frame`](../../specs/windows-capture.md#42-what-read_frame-returns-per-frame), [`specs/certify.md#45-the-take-and-its-files`](../../specs/certify.md#45-the-take-and-its-files), 2026-12-23 (commit to dom/time-kind-in-flags; was accepted, 2026-12-23 (user, Q48)).

## Decision

The user asked: "how will writing the timestamp source (or anything else) only at the end of the file be impacted by a
crashed/aborted recording?" The agent offered: "In every row: the existing `flags` column gets one mark for camera time
and one for driver time. It survives a crash up to the last saved row. A timestamp of a second kind could be kept and
marked, so the blanking rule from Q30 goes away". The user: "Q48 yes". (Qn) is the number in that session, not a Q
number of this log.

1. **The kind is in the flags of each row.** In the column `flags` of the video timing sidecar, bit 5 (32) is
   `camera_time` and bit 6 (64) is `driver_time`. A row with a `sample_ns` of a known kind has exactly one of the two.
   A row with an empty `sample_ns` has neither.
2. **No line for the file.** The footer line `# sample_time` goes away. No header line replaces it.
3. **Two kinds in one file are kept.** The writer empties no time for its kind.
4. **A time of unknown kind** stays, with neither bit. The writer logs one warning for the file.

These are choices of the agent:

5. The number and the name of each bit.
6. The frame holds its kind: `CapturedFrame` and `RecorderFrame` have the field `sample_source`. The V4L2 source gives
   its `ts_kind`, the Media Foundation source gives `driver`, and the OpenCV source gives None.
7. The rules for a reader, with the kind of a file `camera`, `driver`, `none`, `mixed` or `unknown`.
8. The certify numbers of the sample times use the rows of one kind.
9. The adapter of the pinned format test gives no kind, because the pinned format has 0 in the two bits.

The text of each rule is in [`specs/recorder.md`](../../specs/recorder.md#78-the-kind-of-time-of-sample_ns) 7.8.
This entry replaces the form of rule 5 of
[ADR-73SV](73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md), the footer line.

## Reason

- A footer comes only at a normal end. After a crash, the file had no kind, and no reader could find it again.
- A row that is on the disk is complete, with its CRC. Thus the kind has the same safety as the time that it names.
- With the kind on the frame, a wrong value needs a wrong frame. The first design asked the source at the end of the
  take. The main process refuses a change of resolution during a take, but the camera loop does not. A direct call
  could thus give a file the kind of another open.

## Consequences

- SFF-756 of the pinned skellyspecs commit tells a writer to write 0 to these bits. The recorder and that commit do not
  agree until the format has the bits and the pin moves (`specs/recorder.md` 12.3 and 15.2 item 8).
- The four recordings of the footer line (2026-12-23) read as `unknown`. They are test recordings.
- Each new source must give `sample_source` when it gives a `sample_ns`. Else each take has a warning.
- On Windows, each new row with a sample time gets the flag 64. This is [NV] on Windows: the tests use a fake source.

## Alternatives rejected

- **The footer line** `# sample_time source=<value>`, with one kind for each file: a crash loses it, and a time of a
  second kind was emptied.

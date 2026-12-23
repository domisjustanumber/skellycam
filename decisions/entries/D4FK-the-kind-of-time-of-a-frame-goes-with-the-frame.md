# D4FK — The kind of time of a frame goes with the frame

**Status:** proposed, 2026-12-23 (agent; the user decides).

## Decision

Rule 5 of [ADR-73SV](73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md) asks for the kind of time
of `sample_ns` in a recording, as the line `# sample_time source=<value>` of the draft SFF-907 of skellyspecs. These are
the choices of the agent for the build ([`specs/recorder.md`](../../specs/recorder.md) 4.1 and 6.5, T-REC-60, T-UNX-139).

1. **The frame holds its kind.** `CapturedFrame` and `RecorderFrame` get the last field `sample_source`: `camera`,
   `driver` or None (the default). The V4L2 source gives its `ts_kind`, the Media Foundation source gives `driver`, and
   the OpenCV source gives None. The camera loop copies the field.
2. **The first time gives the kind of the file.** The writer takes the kind of the first row with a sample time. No
   such row gives `none`. A later frame with another kind gets an empty `sample_ns`, as SFF-907 asks, and one warning
   for the file. Its other fields stay.
3. **No false value.** When that first kind is not known, the writer writes no line and logs one warning. A reader
   then gives `unknown`.
4. **Only at a normal end.** `abandon` and the repair of an unfinished pair write no such line.
5. **Not built.** The players and the certify report do not show the value.

## Reason

- The first design asked the source for its kind at the end of the take. A design review found two weak points in it.
  The main process refuses a change of resolution during a take, but the camera loop does not. A direct call could thus
  give a file the kind of another open. And an error in that read could leave the writer thread with no end marker.
- With the kind on the frame, a wrong value needs a wrong frame. The source interface and the end of a take do not
  change.

## Consequences

- Each new source must give `sample_source` when it gives a `sample_ns`. A source that does not gives a warning at the
  end of each take, and no line.
- On Windows, each new recording gets the line with `driver`. This is [NV] on Windows: the tests use a fake source.

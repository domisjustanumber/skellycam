# D1VF — A split camera image is one image

**Status:** proposed, 2026-12-23 (agent; commit to dom/corrupt-images).

## Decision

**The user decided these on 2026-12-23.** The words of the user are in quotes.

- "Above 30 fps, a split image could still leave two black frames in a recording - this also needs to not happen, don't
  count split images as frames".
- "Leave the frame matching logic as it is on Windows for now, and we'll tackle making it more accurate later."
- "Wording should say corrupt rather than damaged as damaged implies something is physically broken."
- Q75, "yes" to: an image that lost its end and directly after it an image that lost its start can count as one, for now.
  The frame log keeps what a reader needs to find such a case.
- No image is repaired. A corrupt image is never saved as a normal frame.

**These are choices of the agent.** [`specs/unix-capture.md`](../../specs/unix-capture.md) 4.3.3 has the full rules.

1. **The rule** (`skellycam/core/camera/capture/corrupt.py`). The V4L2 source gives one number to each image, not to each
   buffer. Only the start mark and the end mark of each buffer tell where an image begins and ends: no time, no rate and no
   size. The first buffer of an image goes on at once, and the later pieces give no frame. After a start and after a resume,
   the source drops each buffer before the first start mark. A gap in `sequence` at a piece goes to the next frame.
2. **The known limit** of Q75 is in the list of weak points of the spec (10.1), also its longer form: after an image that lost
   its end, each later image with neither mark is a piece. The next look at it is after the hub run.
3. **`frame_log` gets one more column**, `marks`. It keeps a row for each buffer, also for a piece.
4. **The counts.** `corrupt_images` and `corrupt_pieces` are in the diagnostics and on the certify row `native-jpeg:valid`.
   Media Foundation only counts, and it joins no frames. The OpenCV source decodes each image, so it gives no count.
5. **What this entry does not build**: the list in 10.2 of the spec. The warnings and the texts of the screen come in later
   work.

This entry also corrects [`specs/windows-capture.md`](../../specs/windows-capture.md) 5.3: two images of one row can be
almost two frame periods apart, not about one.

## Reason

- One image in three buffers took two or three rows of a recording. Its camera was then one or two rows late against the
  other cameras, to the end of the recording, and no count told it.
- A rule with a time limit fails above 30 fps: the pieces of one image can then come later than a frame period.
- With one row for a corrupt image, the row still means "the image that this camera made at that moment". With no row, the
  camera moves one row the other way.

## Consequences

- A recording has one `missing` row for each corrupt image, and the good rows keep their distance.
- The rate checks count images, so split images do not make a camera look too fast.
- `corrupt_images` can be one too high for a cut image, because the kernel can mark the next, whole image too.

## Evidence

- The sizes and the flags of the corrupt images of two runs of one camera on a USB hub at 30 fps: 12 and 38
  images. The marks of the pieces were not saved, so the tests set them by hand [NV].
- The tests T-UNX-147 to T-UNX-152. T-UNX-148 puts faults on USB packets, and a model of the kernel makes the buffers.
- The check of one buffer takes 4.5 µs to 5.1 µs, and 17 µs with 4000 fill bytes after the end mark
  ([the script](../scripts/measure_corrupt_image_check.py), Python 3.13.18, one Linux laptop, images of 43 kB to 600 kB, 5 runs
  of 20,000 calls; the medians are 4.5 µs to 4.6 µs). At 200 fps this is 0.1 % of one core. Thus the capture check of the
  loop runs again, and the source does not pass its result on.

## Alternatives rejected

- **A time limit for the pieces**: see Reason.
- **To hold the first piece until the image is complete**: it needs a timer and
  a second waiting place.
- **To repair an image from its pieces**: the bytes at the cut are lost, and the user wants no repair.

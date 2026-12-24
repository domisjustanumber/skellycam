# 56DX — Corrupt buffers do not feed the clock model of the camera

**Status:** proposed, 2026-12-23 (agent; commit to dom/camera-clock-corrupt).

## Decision

This changes one sentence of [`specs/unix-capture.md`](../../specs/unix-capture.md) 4.3.9: "The later pieces of an image feed the
clock model". The full rules are in 4.3.9 items 2 and 3.

1. **Only a good image feeds the model.** A later piece, an image with the error flag, and an image whose marks say corrupt give no
   clock pair.
2. **A camera with its own JPEG form keeps its time.** An image with no error flag and a fault of the marks feeds the model while the
   good images of the open are not more than such images.
3. **A pair more than 40 ms later than the line is not used.** The limit for early pairs stays at 2 ms. The two count together:
   after 30 pairs in a row that are not used, the model starts again.
4. The kind of time, the counts of the stamps and the driver time do not change.

## Reason

- Behind a USB hub, a packet can come with no UVC header. uvcvideo reads image data as the header, so the PTS and the SCR are random. The
  model refused only a pair that was too early. A pair that was too late bent the line for up to 10 s, and good images got a wrong
  `sample_ns` with the flag of the camera time, or none.
- The error flag alone is not enough: 47 buffers with a wrong clock pair had no flag.
- The metadata error flag is not the test: a full metadata buffer of a good image also has it.
- The limit is 40 ms and not less, because a USB transfer at full speed can hold 32 ms of packets, and good packets were up to 6.7 ms
  late. A pair in this band moves the end of a line of 300 pairs by about 0.5 ms.
- The refusal can hold a good line, and it cannot hold a wrong one for ever. A stop of the machine makes only a few pairs late, because the
  driver has 5 transfers.

## Evidence

`uv run python -B decisions/scripts/measure_corrupt_clock_pairs.py <folder of the saved runs>`, one run, Python 3.13.18, Linux.

- 20 saved runs of six cameras (a C922, an OV9281, two AR0234, a webcam and a generic camera), 24,323 images: the latest first packet
  was 6.66 ms over the line of its 10 s. The files have no SCR, so the frame count was the clock.
- 14 parts of one run behind a USB hub, 99,204 images of four cameras, 1,130 of them corrupt, all of one AR0234. Buffers with a wrong clock
  pair (the last SCR of the first 32 blocks): 266 pieces and 9 images with the flag, 47 pieces with no flag, and 0 of 5,870 good images
  near a corrupt one. A wrong last PTS with no flag: 3 cut images and 0 good ones.

The raw files are not in git.

## Alternatives rejected

- **Refuse each image whose marks say corrupt.** A camera with its own JPEG form would get the kind `driver`.
- **Only the limit for late pairs.** The model has no line in the first second, so one wrong pair there still gives a wrong line.
- **A fit that finds wrong pairs before the first line.** It is more code for a case that the data does not show.

# 8G0Z: the results of the steps C4, C5 and C7

The numbers of [ADR-8G0Z](../entries/8G0Z-does-saving-to-disk-cause-the-corrupt-images.md). Four runs in the night of 2026-12-24 to 2026-12-25 on one laptop
(Linux 7.0.0-48, one SSD): C4, C4 again, C5 and C7. Four cameras at 120 fps, three at 1920x1080 and the OV9281 at 1280x720, about 115 MB/s to the disk. 33 parts of 11.7 to 11.8
minutes. All parts are whole. The driver lost no image, and the kernel log has no USB
line but three of the kind "Failed to resubmit video URB (-1)", which comes when a stream stops. The image files are deleted.
The timing files and the bytes of the corrupt images are outside the repository.

Tools, of the commit that adds this file:

- `uv run python -m skellycam.tests.capture.corrupt_cause_run <results>.jsonl` prints one run.
- `uv run python decisions/scripts/corrupt_images_of_the_night.py <results>.jsonl ...` puts the runs together.

## Two faults

- **A moment of all cameras**: all four cameras have a corrupt image within 10 ms, with no pause beside it. The images have nearly their full size. This is the fault
  of the question.
- **The second fault**: one or two cameras have a truncated image, and three or more cameras waited 15 ms or more for the rest of an image beside it. It came 10 times (13 images): 4 times
  with no recording, 2 times in A, 2 times in D and 2 times in N. So it needs no recording. Its cause is not known.
- Three more corrupt images were of one camera with no pause, all in A.

## All parts of the night

| Arm | Parts | Minutes | Moments of all cameras | Parts with one | Most MB that waited for the disk |
|---|---|---|---|---|---|
| A, a recording as now | 15 | 176.5 | 24 | 11 | 106 to 111 |
| B, no recording | 8 | 94.4 | 0 | 0 | 2 to 8 |
| D, no recording, and the writes of another process | 4 | 46.9 | 0 | 0 | 112 to 113 |
| W, a recording with an early write of each image | 3 | 35.1 | 0 | 0 | 5 to 6 |
| N, a recording with no `fsync` each second | 3 | 35.1 | 0 | 0 | 1151 to 1162 |

## Each run, by its printer

The printer of C4 and C5 counts each moment of two or more cameras, so also the second fault.

- **C4**: A 4 moments in 2 of 4 parts, B none. "No answer": the rule needs 5 moments in 3 parts.
- **C4 again**: A 9 moments in 3 of 4 parts, B none. "Saving to the disk has a part in the moments." The chance of this by luck is 0.071 by the parts.
- **C5**: A 9 moments in 4 of 4 parts, D 1 in 1 of 4. The printer says "a sign that the writes are enough, and no proof". But the one moment of D has two cameras and a pause
  beside it: it is the second fault, and so is one of the 9 of A. D has no moment of all four cameras. So C5 gives no sign that the writes alone are enough. D writes the same
  MB/s with the same number of `fsync` calls, and as much data waits for the disk.
- **C7**: the rule gives "the wave of data at the fsync, not each large wave". Each arm has 3 parts, 35.1 minutes:

| | A | W | N |
|---|---|---|---|
| Moments of all cameras | 3 in 2 parts | 0 | 0 |
| Clock near 1 s, by part | yes (weak), yes, yes | too few stamps in each part | too few stamps, no, no |
| Lone late stamps | 515 (346, 53, 116) | 39 (10, 18, 11) | 101 (22, 49, 30) |
| Median of an `fsync` pair, by camera and part | 14.5 to 68.8 ms | 9.8 to 10.3 ms | none each second |
| Longest `fsync` pair | 159.3 ms | 29.8 ms | |

- **The clock.** The share of the late stamps in the best window, against the share by chance, is 0.15 against 0.09 in part 1 of A, 0.66 against 0.19 in part 4 and 0.85
  against 0.13 in part 7. So the clock of part 1 is weak, and its moment is outside the window. The moment of part 1 is thus no sign for the clock. The two moments of part 7
  are in the window.
- **W has no result of the clock test.** The test needs 30 late stamps, and W had 10 to 18 in a part. That is "too few stamps", not "no clock". W has far fewer late stamps
  than A, and this is a result of its own. Part 3 of N also had too few.
- The early writes of W had no error in 1,009,468 calls. The longest one took 5.88 ms.
- **The place of the moments.** The three moments of C7 are inside an `fsync` of the main AR0234, and two of them also inside one of the OV9281. The first corrupt buffer came 6.5 to
  7.5 ms after the start. The printer says 4 ms, because it takes 3 ms off for the time between the loss and the end of the buffer. The `fsync` calls cover 14 % of the time.

## How sure this is

- That W is clean only by luck has a chance of 1.9 %, when 4 of 15 (the parts A of the night with no moment) is the true share. That share is itself measured. By the parts of
  both arms the chance is 4.3 %. With the parts of C7 alone it is 20 %. N has the same numbers.
- The clock near 1 s cannot be compared between A and W, because W had too few late stamps for the test. The rule counts such a part as one with no clock.
- 3 parts for each arm are few. It is one laptop, one disk, one kernel and one night. A clean arm shows that the fault is rare there, not that it is gone.
- **Why W helps is open.** W changes two things at one time: how much data waits (6 MB, not 108 MB), and the kind of write (the kernel starts a small write after each image, and
  the `fsync` finds little). C7 cannot tell them apart.
- **Why D has no moment is open.** The chance that this is luck is 1.8 % by the parts. The `fsync` of a process with no camera seems not enough.

## What a check of the image data finds

Windows has no error flag. This is what the checks find of the 113 buffers that the Linux driver marked. No check found a fault in the 113 good buffers beside them.

| Kind | Images | The check of the product | Only a warning of libjpeg | No check |
|---|---|---|---|---|
| Moments of all cameras | 96 | 3 | 20 | 73 |
| The second fault | 13 | 13 | 0 | 0 |
| One camera with no pause | 3 | 0 | 3 | 0 |
| After the time of the part | 1 | 0 | 0 | 1 |
| Together | 113 | 16 | 23 | 74 |

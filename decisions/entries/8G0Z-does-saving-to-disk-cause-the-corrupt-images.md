# 8G0Z — Does saving to disk cause the corrupt images of all cameras?

**Status:** proposed, 2026-12-24 (agent; commit to dom/corrupt-cause-run).

## Decision

1. The user approved a test with no person at the computer (2026-12-24): the four plugged cameras, with a recording to the disk against no
   recording. The recordings are deleted after their checks.
2. The test is the step C4 of T-UNX-221 ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)). It has 8 parts of up to 12
   minutes in turn: A with a recording, B with none. The docstring of `skellycam/tests/capture/corrupt_cause_run.py` states what is
   measured and what each result can and cannot show, before the run.
3. Both arms take the error flag of each buffer from the clock data of the test ([ADR-Y9XC](Y9XC-the-long-fast-runs.md) item 5).
   The product does not change.
4. A part writes its measurements to memory. They go to the disk after the close of the part. So arm B has nearly no writes of the test, and a
   freeze of the computer loses the data of one part.
5. The result uses the moments of this run only, and not the rate of the runs before. It gives the chance by the moments and by the
   parts. The moments come in groups, so the chance by the parts is the safe one.
6. The step keeps the bytes of each buffer with the error flag and of the good buffer before it, at most 40 pairs for each camera and
   part, outside the repository. They show how well a check of the JPEG data finds a corrupt image: Windows has no error flag. The step
   holds a reference to the bytes, and it writes them after the stream.
7. The step C5 asks the next question: is it the writes, or the work of the recorder? It has 8 parts in turn: A as in C4, and D with no
   recording and a small process that writes the same MB/s with the same pieces and `fsync` calls. The docstring of
   `skellycam/tests/capture/disk_writer.py` states its limits and what it does not copy. Its files grow as those of a recording, to about 80 GB for a part, and they go
   after the part. A part whose writer ends too early or gives less than 95 % of the MB/s does not count.
8. The step C6 asks if the recorder needs the disk for the moments. It has 8 parts in turn: A as in C4, and R with a recording into a folder in memory.
   A small process frees the memory of the image files behind the write position. The product does not change. The image files have holes, so R is judged by
   the clock data and the error flags only. A part R does not count when the rows of the recorder do not agree
   with the buffers of the driver, or when the disk gets more than 0.5 % of the MB of the part A before it.
9. The step C7 asks if the `fsync` of the recorder, once a second for each camera, is the cause. It has 9 parts with a recording, A W N in turn. A is as
   now. In W the writer also starts the write of each image at once. In N there is no `fsync` each second, only the one at the end. The test changes the writer
   in the camera processes, and the product does not change. A part whose counts of the calls do not agree with its arm does not count. The docstring of
   `skellycam/tests/capture/fsync_cause.py` states what each result means and its limits.
10. The step ends when a part does not end well, when a camera is missing, or when the kernel log has a USB line in a part.

## Reason

- At 1080p and 120 fps, three or four cameras had a corrupt image within about 10 ms, 7 times in 48.8 minutes. The long runs at 720p120 and
  at 1080p60 had none.
- Some gaps between the moments are near a multiple of 1.004 s. The loop of the test had a period of 1.023 s in these runs, and the moments
  fall at different places in it. So this loop does not set their time. The second loop of the test, `Watch`, had no times in the
  files. The step writes the times of both loops.

## Evidence

C4 ran two times, and C5 and C7 one time, in the night to 2026-12-25 on one laptop. C6 did not run.
[8G0Z-results-of-one-night.md](../evidence/8G0Z-results-of-one-night.md) has the numbers, the script and the limits.

- **The recording has a part in it.** A moment of all four cameras came in 11 of 15 parts with a recording as now (24 moments in 176.5 minutes), and in none of 8
  parts with no recording.
- **The writes of another process are not enough.** D had no moment of all cameras in 4 parts. Its one moment is the second fault.
- **The `fsync` each second has a part in it.** In C7, A had 3 moments in 2 of 3 parts, and the clock near 1 s in each part (weak in one). W and N had no moment. W had too few late
  stamps for the clock test, and N had no clock in 2 parts and too few in 1. The three moments came 6.5 to 7.5 ms after the start of an `fsync`.
- **Limits.** C7 has 3 parts of 11.7 minutes for each arm, on one laptop with one disk. That W is clean by luck has a chance of 1.9 % with the share of the parts A of the
  night, and of 4.3 % by the parts of both arms.
- **Open.** W changes the amount of data that waits and the kind of write, so why it helps is not known. The cause in the USB controller, the disk or the kernel is not known.
- **A second fault** gives truncated images of one or two cameras beside a pause of the cameras. It came 10 times, 4 of them with no recording.
- **Windows.** The check of the product finds 16 of the 113 images that the Linux driver marked, and libjpeg warns for 23 others. Of the moments of all cameras, the check of the
  product finds 3 of 96 images.

## Alternatives rejected

- A writer with a fixed set of files of at most 4 GB, which it writes again and again: the kernel then frees much less old file memory
  than in a recording. No moment in D would then not tell the recorder from this work of the kernel.
- A third arm that writes to a file system in memory: a part has about 80 GB.
- A comparison with the rate of the runs before: that rate comes from only 7 moments, and it differs between the parts (2, 3, 2 and 0).

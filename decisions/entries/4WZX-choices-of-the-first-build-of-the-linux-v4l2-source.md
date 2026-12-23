# 4WZX — Choices of the first build of the Linux V4L2 source

**Status:** absorbed into [`specs/unix-capture.md#21-linux-v4l2-uvcvideo`](../../specs/unix-capture.md#21-linux-v4l2-uvcvideo), [`specs/unix-capture.md#41-package-layout`](../../specs/unix-capture.md#41-package-layout), [`specs/unix-capture.md#431-detection`](../../specs/unix-capture.md#431-detection), [`specs/unix-capture.md#432-open`](../../specs/unix-capture.md#432-open), [`specs/unix-capture.md#433-the-capture-thread`](../../specs/unix-capture.md#433-the-capture-thread), [`specs/unix-capture.md#435-controls`](../../specs/unix-capture.md#435-controls), [`specs/unix-capture.md#437-close`](../../specs/unix-capture.md#437-close), [`specs/unix-capture.md#439-the-time-stamp-of-the-camera-5f7e-4`](../../specs/unix-capture.md#439-the-time-stamp-of-the-camera-5f7e-4), [`specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11`](../../specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11), [`specs/unix-capture.md#49-source-selection-u`](../../specs/unix-capture.md#49-source-selection-u), [`specs/unix-capture.md#102-not-built`](../../specs/unix-capture.md#102-not-built), 2026-12-22 (commit to dom/linux-v4l2-source; was accepted, 2026-12-22 (user; was proposed, 2026-12-22, agent)).

## Decision

[ADR-5F7E](5F7E-decisions-of-the-user-on-the-first-build-of-the-linux-v4l2-source.md) gives the scope. These are
the choices of the agent for it. `specs/unix-capture.md` (draft 4) states each one. "Measured" means the
measurements of the Evidence section: one laptop, one kernel.

1. **The buffer count.** `VIDIOC_REQBUFS` asks for 0.1 s of frames at the rate of the mode, from 8 to 32, for the
   video node and for the metadata node. The spec asked for 4. Measured: a control set takes up to 44 ms, and with
   4 buffers a camera at 120 fps lost 2 or 3 frames at each set.
2. **The first frame of each start is not delivered.** The source drops the first buffer after each `STREAMON`,
   and a buffer whose `sequence` is lower than the one before (the driver started the stream again). Measured: the
   first frame was damaged in 5 % of the starts of one model, and its time stamp is wrong on each model.
3. **The metadata node.** Detection finds it in sysfs: the node of the same USB interface whose `index` is the
   `index` of the capture node plus 1, with `V4L2_CAP_META_CAPTURE`. A camera with no such node, and a failure of
   its set-up, do not fail the camera: the camera then has no camera stamp.
4. **The stamp of a frame** is the PTS of the last packet of the frame that has one. The video buffer and the
   metadata buffer of one frame have the same `sequence`.
5. **The clock model.** For each frame, the source keeps one SCR pair (camera clock, laptop time): that of the
   last packet of the first USB transfer of the frame. It keeps the last 10 s, and counts the 32-bit camera clock on
   past its wrap. One time each second it fits a line: the rate by least squares, and the offset so that no pair of
   the window is earlier than the line. 4.3.9 item 3 gives when the model is ready and when it starts again.
6. **One kind of time for each open.** `camera`: `sample_ns` is the PTS on the line of item 5. `driver`: `sample_ns`
   is the buffer time of the driver, by A-9. The kind is `driver` when the camera has no metadata node, when no
   frame of the first 30 has a PTS and an SCR, when the model is not ready after 5 s, or when the PTS has another
   scale than the SCR (4.3.9 item 4). A frame before the decision has `NO_SAMPLE_NS`. The kind never changes in an
   open.
7. **A camera stamp outside the window.** In the kind `camera`, a frame whose converted stamp is later than its
   arrival, or earlier by more than the window, gets `NO_SAMPLE_NS` and is counted. The model goes on.
8. **`exposure_dynamic_framerate`.** After the first frame and the first control read, the source sets
   `V4L2_CID_EXPOSURE_AUTO_PRIORITY` to 0 when the camera lists it and its value is not 0 (rule 6 of ADR-5F7E). The
   close does not set it back. This replaces "read, never set" of A-17.
9. **No value outside the range.** A set of a control value outside the range of `VIDIOC_QUERY_EXT_CTRL` fails with
   `control-failed` and sends nothing. Measured: a gain of -5 became the maximum gain.
10. **A second read-back.** When the read-back after a set differs from the value that was set, the source reads
    one more time after 50 ms. Measured: one model gave the old value.
11. **USB bandwidth that a stopped camera keeps.** After `STREAMOFF`, and at step 6 of an open, the source reads
    `bAlternateSetting` of the VideoStreaming interface. When it is not 0, the source starts and stops the stream
    again, at most three times in 3 s at the close and in 1 s at the open. It does this only for a device with one
    VideoStreaming interface, and at the close only after a `STREAMON` that passed. A reservation that stays is
    counted and logged; it does not fail the close or the open.
12. **The setting in each process.** The main process (the detection) and each camera process read
    `SKELLYCAM_LINUX_CAPTURE`: a `spawn` child gets the environment of its parent.
13. **Three pure modules.** `v4l2/meta.py` reads a metadata buffer, `v4l2/clock.py` holds the clock model, and
    `v4l2/stamps.py` decides the kind and the stamp of each frame.
14. **Not in this build:** each item of `specs/unix-capture.md` 10.2, for example the exclusive access of 4.13.1 and
    the order of a group by USB reservation.
15. **The name `v4l2_native`.** `V4L2Source.name` is `v4l2_native`. A take of the OpenCV source on Linux already has
    `device.backend` `v4l2`, from the backend name of OpenCV.
16. **The window on Linux** is 200 ms and the time that the buffers hold. A thread that waits 250 ms loses no frame,
    so it must not end the sample time of the open.

## Reason

- Items 1, 2, 9, 10 and 11 make the source safe against behaviour that the measurements showed.
- Items 3 to 7 give the camera stamp without a change of the driver, and never mix two kinds of time in one open.
- A design review changed items 1, 2, 5, 6 and 11 and added items 15 and 16, before the first camera opened.
- Item 14: the RECORD priority belongs to the whole V4L2 device, so it can block the calls of the source to its
  own metadata node (read in the kernel source, not measured).

## Consequences

The line of item 5 can step by a part of a millisecond at each new fit. A group can still get `usb-bandwidth` at an
open: no order by USB reservation exists yet. A change of the setting gives each camera a new `camera_id`.

## Evidence

[The measurements](../evidence/4WZX-linux-usb-camera-measurements.md): the tool, the system, the cameras, and each
number with its runs. They come from one laptop and one kernel. The raw results are not in git.

## Alternatives rejected

- **The driver option `hwtimestamps=1`.** It needs root, and it is one setting for all UVC cameras of the machine.
  A non-goal of the spec forbids a driver setting change.
- **A restore of `exposure_dynamic_framerate`.** The restore record takes only the five control names of the spec.

## Open work

[open-work.md](../open-work.md)

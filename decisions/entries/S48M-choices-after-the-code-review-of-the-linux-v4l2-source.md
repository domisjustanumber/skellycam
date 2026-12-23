# S48M — Choices after the code review of the Linux V4L2 source

**Status:** absorbed into [`specs/unix-capture.md#21-linux-v4l2-uvcvideo`](../../specs/unix-capture.md#21-linux-v4l2-uvcvideo), [`specs/unix-capture.md#431-detection`](../../specs/unix-capture.md#431-detection), [`specs/unix-capture.md#432-open`](../../specs/unix-capture.md#432-open), [`specs/unix-capture.md#437-close`](../../specs/unix-capture.md#437-close), [`specs/unix-capture.md#439-the-time-stamp-of-the-camera-5f7e-4`](../../specs/unix-capture.md#439-the-time-stamp-of-the-camera-5f7e-4), [`specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11`](../../specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11), [`specs/unix-capture.md#47-restore-of-the-controls-at-the-close-u`](../../specs/unix-capture.md#47-restore-of-the-controls-at-the-close-u), 2026-12-22 (commit to dom/linux-v4l2-source; was accepted, 2026-12-22 (user; was proposed, 2026-12-22, agent)).

## Decision

A read-only review of the code of [ADR-4WZX](4WZX-choices-of-the-first-build-of-the-linux-v4l2-source.md) found
faults, four more reviews found more, and the first trials on two real cameras found one. These are the choices of the agent that fix them.
`specs/unix-capture.md` (draft 4) states each one.

1. **An open opens no node of another camera.** The camera process finds its node with a scan that reads sysfs
   only. It then opens that node and its metadata node, and reads the driver name and the modes there. The one
   exception is a device with two capture nodes and no metadata node: the open asks the second node what it is. The first
   code opened each node of the system at each open. A call on the node of another camera can wait for the lock of
   a camera that starts, and it touches a camera that the user must replug.
2. **A detection with no modes opens no node.** `detect_available_cameras(modes=False)` lists the cameras from
   sysfs. A camera of `hold` is listed in the same way, and its metadata node is not opened either. It keeps its
   row of the last result (`known`) when the node, the USB model and the USB port are the same.
3. **The identity comes from sysfs only.** The `camera_id` of a node does not depend on what a node answers. A
   node with an `index` above 0 adds its `index` to the identity input. The first code gave two capture nodes of
   one device one input, and then refused the whole detection.
4. **The camera of a hang.** The detection child names the camera of each call on a node. A hang gives a failure
   with `hung_camera_id`, as on Windows, so that the manager holds that camera.
5. **A stamp needs two blocks.** A frame gets a camera stamp only when its metadata buffer has two or more blocks
   with a PTS and no error flag. The first block of a frame can hold the PTS of the frame before, and a stamp that
   is one frame early is inside the window. A camera that gives one block for each frame gets the kind `driver`,
   with the reason `pts-one-block`. An open with no decision after 5 s gets the kind `driver`.
6. **The blocks of one USB transfer.** The clock pair of item 5 of ADR-4WZX is the last block of the first group of
   blocks. A group ends at a block that is 50 µs or more after the block before. The design review said that the
   blocks of one transfer have one laptop time. Measured: they are 2 to 5 µs apart, and the transfers 3.9 ms.
7. **The restore writes the exact exposure.** The source keeps the exposure of before the open in the units of the
   camera, with its menu item, and the restore writes them. The log2 value of the restore record turned 100 into
   78, and SHUTTER_PRIORITY into MANUAL.
8. **No bandwidth try on a camera that failed.** The close makes no try of item 11 of ADR-4WZX when the loop closes
   with no restore, when the source has an error, when the wait for the first frame did not pass, or when a call of this close
   or a set of the restore failed. An error of a try that is not a bandwidth refusal ends the tries. After a hung call the
   source sends no other call that changes the state of the camera: the worker of that call refuses each such
   call after its limit, and that refusal is a hang, also in a step that only logs a failed call. The close still
   reads the value. A call of a try that gets `EBUSY` ends the tries, and `usb_alt_left` is null.
9. **Small rules.** The metadata node must have `V4L2_CAP_META_CAPTURE`. A failure of the close does not replace
   the failure of the open in the diagnostics; a hang of the close does. A value of `exposure_dynamic_framerate` that cannot be read is not
   taken as 0.

## Reason

- Items 1, 2 and 8 keep the source away from a camera that is not its own, or that failed. The rule of the user
  for the Razer Kiyo Pro is: do not open, probe or reset a camera that stopped.
- Items 5 and 7: a wrong value that looks good is worse than no value.
- Item 6 uses what the camera showed, not what the review read in the kernel source.

## Consequences

A camera whose metadata has one block for each frame gets the buffer time of the driver, also when its PTS is
right. Which models do this is not verified. A close with no restore can leave a USB reservation; the next open of
that camera frees it.

## Evidence

[The measurements](../evidence/4WZX-linux-usb-camera-measurements.md), the rows from "The blocks of one USB transfer" on: the blocks of one USB
transfer, the two pair rules on two cameras (`decisions/scripts/measure_v4l2_clock_pairs.py`, 3 runs of 20 s for
each camera), and the trials of the source after these fixes, with one camera, and with two, three and six at the same time. Items 1 to 5 and 7 to 9 each have a fake test that
fails without the fix (T-UNX-09, 128, 129, 131, 133 and 136). No real camera with one block for each frame, and
no camera that failed, was at the laptop.

## Alternatives rejected

- **A stamp from one block when the PTS differs from the PTS before.** That catches only the first frame of a run.
- **A list of models whose one block is right.** It needs a measurement of each model first.

## Open work

[open-work.md](../open-work.md)

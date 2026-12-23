# The check of the lock on a real camera

The evidence of [ADR-YJ9T](../entries/YJ9T-the-record-priority-of-the-linux-v4l2-source.md).

System: one laptop with kernel 7.0.0 and uvcvideo. Camera: one Logitech C922 (`046d:085c`), MJPG 1280x720 at 30 fps.
Date: 2026-12-23. Each result is a fact of this camera and this system only, and [NV] on others.

## The lock

Tool: [`check_v4l2_record_priority.py`](../scripts/check_v4l2_record_priority.py), 1 run of the parts a to e and 1 run of
the part f, with the focus set in two calls.

| Part | Result |
|---|---|
| a: RECORD on a video handle, no stream | Passed. `S_FMT` of the metadata node gave `EBUSY`, and passed after the close. |
| b: the source for 20 s | Passed. `priority_record` true, `ts_kind` `camera` (`fit`), 603 frames. After the first fit, 573 of 573 frames had a PTS (30 frames came before it). |
| c: another process in that stream | Passed. `G_PRIORITY` gave 3. `S_EXT_CTRLS` and `S_PRIORITY` gave `EBUSY`. |
| d: after the close | Passed. The priority was 2 and the alternate setting 0. The same set passed. `restore_ok` was true. |
| e: no lock, 60 s in auto and 60 s in manual | Passed. No false warning. `priority_record` false, 3604 frames. After the first fit, 3573 of 3573 frames had a PTS (31 frames came before it). `restore_ok` was true. |
| f: the forced kill | Passed. `G_PRIORITY` gave 3 before the kill, and 2 again 79.9 ms after `SIGKILL`. The alternate setting was 0 at the first read. The next open got the lock, and its `restore_ok` was true. |

After each run, each control was as before.

The kernel logged one line "Non-zero status (-75) in status completion handler" for the camera during part a or b. The
check saw no effect of it.

**The second run**, with the record of the focus set in two steps (4.7 of the spec): the tool at commit 95cedac7, 1 run of
the parts a to e and 1 run of the part f. Each part passed, and each control was as before. The alternate setting was 0,
and the kernel logged no line.

- b: 603 frames. After the first fit, 573 of 573 frames had a PTS (30 frames came before it).
- e: 3603 frames. After the first fit, 3572 of 3572 frames had a PTS (31 frames came before it). No false warning came in
  60 s of auto and 60 s of manual.
- f: the priority was 2 again 80.4 ms after `SIGKILL`.

Not covered on a real camera: a kill between the two calls of a focus set.

Not run: Chromium while the app has the camera. It comes with the try of the user.

## The fault of the focus set

An earlier run of the same parts stopped in part e: the first set of a manual focus gave `EACCES`.

The source sent `V4L2_CID_FOCUS_AUTO` = 0 and `V4L2_CID_FOCUS_ABSOLUTE` in one `VIDIOC_S_EXT_CTRLS`. uvcvideo sends the
value to the camera first ([K26 of the spec](../../specs/unix-capture.md)). The camera still has auto focus on, and
refuses the value. Thus a person could not change the focus of this camera from auto to manual on Linux.

Tool: [`measure_v4l2_focus_order.py`](../scripts/measure_v4l2_focus_order.py), on raw handles with no stream, 1 run with
3 repeats. The tracked script makes the same calls in the same order as the script of that run. Only its layout and its
port argument are new, and this form did not run on a camera.

| Before | Calls | Result |
|---|---|---|
| Auto focus on | One call with the two controls | `EACCES`, `error_idx` 1, auto focus stays on: 3 of 3 |
| Auto focus on | Auto focus off, then the value | Each call passed: 3 of 3 |
| Auto focus off | One call with the two controls | Passed: 1 of 1 |

The exposure is not affected: uvcvideo sends its mode before its value, and the manual exposure of part e passed. The C922
lists no auto gain control. The source now sets the focus in two calls (A-17 of the spec). The runs of the table above
have this fix, and the manual focus of part e passed. The record between the two calls (4.7 of the spec) came after the
first run, and is in the second run. A kill between the two calls ran on the fake only.

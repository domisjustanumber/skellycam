# The check of the lock on a real camera

The evidence of [ADR-YJ9T](../entries/YJ9T-the-record-priority-of-the-linux-v4l2-source.md).

System: one laptop with kernel 7.0.0 and uvcvideo. Camera: one Logitech C922 (`046d:085c`), MJPG 1280x720 at 30 fps.
Date: 2026-12-23. Each result is a fact of this camera and this system only, and [NV] on others.

## The lock

Tool: [`check_v4l2_record_priority.py`](../scripts/check_v4l2_record_priority.py), the parts a to e, 1 run.

| Part | Result |
|---|---|
| a: RECORD on a video handle, no stream | Passed. `S_FMT` of the metadata node gave `EBUSY`, and passed after the close. |
| b: the source for 20 s | Passed. `priority_record` true, `ts_kind` `camera` (`fit`), 603 frames. After the first fit, 573 of 573 frames had a PTS. |
| c: another process in that stream | Passed. `G_PRIORITY` gave 3. `S_EXT_CTRLS` and `S_PRIORITY` gave `EBUSY`. |
| d: after the close | Passed. The priority was 2 and the alternate setting 0. The same set passed. `restore_ok` was true. |
| e: no lock, 60 s in auto and 60 s in manual | Stopped. No false warning in auto. The first set of a manual focus gave `EACCES`. |
| f: the forced kill | Not run. |

The restore of the check found each control as before.

## The fault of the focus set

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
lists no auto gain control. The source now sets the focus in two calls (A-17 of the spec). This fix ran on the fake only.

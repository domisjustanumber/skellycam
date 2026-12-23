# Evidence of 73SV: the bandwidth test of the Linux V4L2 source

This file holds the result of the hardware test of rule 7 of
[ADR-73SV](../entries/73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md).

Tool: the hardware test T-UNX-138 of `specs/unix-capture.md` 6.3
(`skellycam/tests/capture/test_v4l2_hardware.py`), with the product code of this branch (Python 3.13.18). Command:
`uv run pytest skellycam/tests/capture/test_v4l2_hardware.py::test_t_unx_138_each_camera_starts_at_the_same_time`
with `SKELLYCAM_HARDWARE=1`, `SKELLYCAM_HARDWARE_HOLD=kiyo` and `SKELLYCAM_HARDWARE_MODES`. Date: 2026-12-22.
System: the laptop of [the evidence of ADR-4WZX](4WZX-linux-usb-camera-measurements.md). 1 run for each row. Each
run: the cameras start in one group through the app, 10 s of frames, then the close. The Razer Kiyo Pro was held
closed.

| `SKELLYCAM_HARDWARE_MODES` | Cameras and modes | Result |
|---|---|---|
| `720p30` | The OV9281, the AR0234 mono, the AR0234 colour, the built-in webcam, the C922 and the generic camera (behind a USB 2 hub), each 1280x720 at 30 fps | Five cameras `ready` at 29.92 to 30.09 fps, with the alternate settings 10, 8, 9, 7 and 9. The generic camera `failed` with the code `rate-low` (25.77 fps), with the alternate setting 1 |
| `largest@120` | The OV9281 at 1280x800, the AR0234 mono and the AR0234 colour at 1920x1200, each at 120 fps | Three cameras `ready` at 120.0 to 120.7 fps, with the alternate settings 11, 10 and 10 |
| `largest@60` | The OV9281 at 1280x800, the two AR0234 at 1920x1200, the C922 at 1280x720, each at 60 fps | Each camera `ready`, but at 30 fps: the app asked each source for 30 fps |

In each run:

- the bus refused no camera: no camera had the code `usb-bandwidth`;
- the driver gave no `sequence` gap, and no call failed;
- `usb_alt_left` was 0 for each camera, and the alternate setting of each camera in sysfs was 0 after the close.

The kernel log had one line, in the run `largest@60`: `Failed to resubmit video URB (-1)` for the AR0234 colour.

Thus this set of cameras gives no refusal for USB bandwidth in the modes of rule 3 of the entry. The two AR0234
are on the USB 3 bus. Each USB 2 camera is on its own root port, and this controller has one budget for each USB 2
root port. The code `usb-bandwidth` has tests against the fake only.

The run `largest@60`: a request at 60 fps falls a group back to 30 fps when a camera fails its rate check
(`specs/camera-requests.md` 2.4). The C922 gave 53.9 fps alone in its 60 fps mode
([the fast modes](73SV-fast-modes-of-the-linux-cameras.md)). The run did not record the warning of the apply; a
second run with the C922 alone gave the same result, and its diagnostics show a request of 30 fps to the source.

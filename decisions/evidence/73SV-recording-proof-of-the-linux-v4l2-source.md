# Evidence of 73SV: the recording proof of the Linux V4L2 source

This file holds the result of the recording proof of rule 6 of
[ADR-73SV](../entries/73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md).

Tool: the hardware test T-UNX-137 of `specs/unix-capture.md` 6.3
(`skellycam/tests/capture/test_v4l2_hardware.py`), with the product code of this branch (Python 3.13.18). Command:
`uv run pytest skellycam/tests/capture/test_v4l2_hardware.py::test_t_unx_137_a_recording_of_each_camera_through_the_app`
with `SKELLYCAM_HARDWARE=1`, `SKELLYCAM_HARDWARE_HOLD=kiyo`, `SKELLYCAM_HARDWARE_RECORD_S=60` and a folder outside
the repository in `SKELLYCAM_HARDWARE_RECORD_DIR`. Date: 2026-12-22. System: the laptop of
[the evidence of ADR-4WZX](4WZX-linux-usb-camera-measurements.md). 2 runs of 60 s. The second run also counted the
replaced frames. The recordings are not in git.

Six cameras were in the group: an OV9281, the AR0234 mono, the AR0234 colour, the built-in webcam, the C922 and
the generic camera (behind a USB 2 hub). The Razer Kiyo Pro was held closed. The mode was 1280x720 at 30 fps.

**The generic camera did not start.** The rate check of the app refused it in each run: "declared 30.00 fps,
measured 25.77 fps", code `rate-low`. The test then closed the group and applied the five other cameras. Thus the
proof has no camera with the kind `driver`. The rate check refuses this model on Windows also
(`specs/windows-capture.md` 2.1 item 2).

The five other cameras, in each run:

- each camera was `recording` to the stop, and each timing sidecar has 1799 rows and no `missing` row;
- each camera has the kind `camera` with the reason `fit`, and each row has a `sample_ns`;
- the driver gave no `sequence` gap, no frame had the error flag, and no call failed;
- the restore passed, and the alternate setting was 0 after the close;
- the kernel log had no line.

| Camera | Rate that the app measured | Frames that the take skipped (run 1, run 2) | `replaced_count` (run 2) | Spread of the interval between rows: camera stamp, arrival time (run 2) |
|---|---|---|---|---|
| OV9281 | 30.09 fps | 7, 7 | 10 | 0.0045 ms, 1.96 ms |
| AR0234 mono | 29.96 fps | 0, 0 | 3 | 0.0031 ms, 1.85 ms |
| Built-in webcam | 30.08 fps | 6, 6 | 9 | 0.0026 ms, 1.85 ms |
| AR0234 colour | 29.96 fps | 0, 0 | 2 | 0.0040 ms, 1.83 ms |
| C922 | 30.00 fps | 1, 2 | 5 | 0.21 ms, 1.83 ms |

A skipped frame is a gap of `source_frame_number` in the sidecar. The spread is the standard deviation of the
interval between rows, without the intervals at a skipped frame. `replaced_count` starts at the first frame of the
camera in the gate, before the recording, so it is larger than the count of skipped frames.

The cameras do not run at one rate. The gate of the group takes the frames at the rate of the slowest camera
(`specs/windows-capture.md` 5.2). Thus a faster camera has replaced frames: the OV9281 is 0.14 fps faster than the
AR0234 cameras, which is 8 frames in 60 s. The take has one `camera_gap` warning for each camera with a skipped
frame. The warning names only the first gap.

## The kind of time in the sidecar (2026-12-23)

One run of T-UNX-137 with `SKELLYCAM_HARDWARE_RECORD_S=20`, after the build of
[ADR-D4FK](../entries/D4FK-the-kind-of-time-of-a-frame-goes-with-the-frame.md). The Razer Kiyo Pro was held. The AR0234
colour was not plugged in. The generic camera was refused by the rate check (25.73 fps of 30).

| Camera | Rows | Rows with no `sample_ns` | Skipped frames | `replaced_count` | Footer line |
|---|---|---|---|---|---|
| Built-in webcam | 601 | 0 | 2 | 4 | `# sample_time source=camera` |
| C922 | 601 | 0 | 0 | 2 | `# sample_time source=camera` |
| AR0234 mono | 601 | 0 | 0 | 2 | `# sample_time source=camera` |
| OV9281 | 601 | 0 | 1 | 5 | `# sample_time source=camera` |

Each restore passed, and each `usb_alt_left` was 0. The kernel gave one line: a reset of the USB device of the C922.
No recording shows `driver` on a real camera.

The footer line of this run is gone. Since Q48, the flags of each row hold the kind of time (ADR-D4FK). A reader gives
`unknown` for these four sidecars. T-UNX-137 did not run again with the flags.

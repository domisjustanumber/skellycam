# GS8Q — Two bandwidth tries at the close of a V4L2 camera, and the hub test

**Status:** proposed, 2026-12-23 (agent; commit to dom/close-tries-and-hub-test).

## Decision

1. **Two tries at the close.** A camera that keeps its USB reservation after `STREAMOFF` gets a try 0.5 s and 1.5 s
   after it (`CLOSE_TRIES_S` in `v4l2/source.py`). The try at 3 s goes. This changes the close part of rule 11 of
   [ADR-4WZX](4WZX-choices-of-the-first-build-of-the-linux-v4l2-source.md). The tries at the open stay. The wait of
   3.0 s in `camera_manager.py` stays, because Windows uses it
   ([`specs/unix-capture.md`](../../specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11)
   4.3.10 item 2).
2. **The hub test T-UNX-142** ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)) is for rule 8 of
   [ADR-37MS](37MS-linux-work-before-the-merge.md):
   - Each part is one test of about a minute. A person can stop between two parts.
   - Rule 8 names the OV9281 and two AR0234. The user then plugged in another hub, a USB 3 hub, whose two halves are two
     devices in sysfs. So the test takes each camera at speed 480 behind one hub, by its USB port: the hub with the most
     of them, or the hub that a setting names. Two cameras with one USB id and one serial text stay apart.
   - With two cameras, only the parts A, B and E run. With fewer than two, the test fails and does not skip.
   - An option adds the cameras of the USB 3 half to part B. They must run and must not lose a frame.
   - With four cameras or more, the part C runs six rotations of the order, not each order.
   - A refusal for USB bandwidth is a result, not a failure of the test.
   - The first camera that is `dead`, hangs, or fails for another reason ends the run.
   - The change of two cameras to 60 fps is not in the test. The user must agree to it first.
3. **Two other slow paths stay as they are**: a call of the close that is slow but does not hang, and a close during an
   open. The list of weak points ([10.1](../../specs/unix-capture.md#101-weak-points)) states them.

The start order and the stop order of a group are not decided here.

## Reason

- The main process waits 3.0 s for a camera process after the stop. It then ends the process by force and records
  `camera-close-cut`. That code blocks the camera on the automatic paths. With a try at 3 s, a healthy camera always
  passed that limit when its reservation stayed.
- The measured release after the stop of the camera with the large reservation was 0.62 to 0.65 s (9 rounds). The try at
  1.5 s covers it.

## Consequences

A reservation that is free only after 1.5 s stays until the next open of that camera, which frees it. Until then,
another camera on the same port can be refused.

## Evidence

T-UNX-140 (`skellycam/tests/capture/test_v4l2_shared_loop.py`): the V4L2 source on the fake, in a real camera process,
through the app, with a reservation that never goes. Python 3.13.18, one laptop. Command:
`uv run pytest skellycam/tests/capture/test_v4l2_shared_loop.py -k 140`.

| Tries | Runs | Close of the group | Close of the source | Result |
|---|---|---|---|---|
| 0.5, 1.5 and 3 s | 4 | 3.13 to 3.27 s | 3.01 to 3.02 s | SIGTERM and `camera-close-cut` in each run |
| 0.5 and 1.5 s | 4 | 1.63 s | 1.51 to 1.52 s | No SIGTERM, no entry in the memory, exit code 0 |

The release of 0.62 to 0.65 s is in
[`FINDINGS.md`](../../research/usb_cameras/results/linux/laptop/FINDINGS.md). No real camera ran with the two tries.

## Alternatives rejected

- **A longer wait in the main process.** It changes the close on Windows.
- **A third try before 3 s, for example at 2.2 s.** The rest of the close needs the time that is left: up to 1 s for the
  last diagnostics, and the calls of the driver.

## Open work

[10.3](../../specs/unix-capture.md#103-not-verified) of the spec.

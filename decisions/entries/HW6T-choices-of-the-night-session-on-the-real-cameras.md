# HW6T — Choices of the night session on the real cameras

**Status:** proposed, 2026-12-24 (agent; commit to dom/hub-corrupt-run).

## Decision

1. **Six steps, T-UNX-170** ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)), each one command, with no person at
   the computer. The user approved the six tests and the full load (2026-12-23). The docstring of `test_v4l2_night.py` gives the
   steps. The user also decided on that day (Q62 of that session, not a Q number of this log): a recording at 720 lines and 30 fps with the
   processor fully loaded is one of the tests before the merge. N6 is that test.
2. **"Each camera that starts"**: the run starts all cameras, and the recording has the cameras that are `ready`.
   - A camera that the USB bus refuses (`ENOSPC`) stays out of the step.
   - A camera with a wrong rate, or that is not `ready`, gets one more start in the step.
   - A camera that is `failed` with another code is out for the rest of the night. No later start or step opens it: the results
     file holds its port. A step that needs it does not start. The same is true for a camera whose modes the detection
     cannot read, in a step with all cameras.
3. **A stop ends the night, a problem does not.** The stop rule is that of T-UNX-142, with these changes:
   - The failure of item 2 is a problem when the camera gave the result of its close, its controls are back and no USB
     reservation stays. The codes of a hang, of a close by force and `previous-process-alive` are still a stop.
   - A record request that fails and a USB stick that does not answer end only the step. The cameras close with all checks.
   - An error of the checks of the files is a problem: it comes after the last close.
4. **Room on the disk**: 5 MB/s for each camera, and 25 GB stay free. No step deletes a file.
5. **The time of the camera** (N2) is compared with a straight line of the driver time over the PTS. The constant difference of
   the two is reported, and an error of more than 2 ms from it is a problem.
6. **N2 starts the camera again**, at most 5 times, until it has 3 corrupt buffers in 10 s. Some starts have nearly none.
7. **N5 has 40 blocks of 3 starts of 10 s**: alone, with reads of 4 kB, and with reads of 64 kB, each 2 ms. Each 6 blocks have
   the 6 orders. "Alone" and "the idle stick" are one arm, because nobody can unplug the stick. The simulated chances to see an
   effect of the reads (400 sessions for each number; script
   [`simulate_stick_starts.py`](../scripts/simulate_stick_starts.py)):

   | Blocks | Time | None left | One third | Half | Double | No effect, but seen |
   |---|---|---|---|---|---|---|
   | 15 | 13 min | 100 % | 84 % | 48 % | 64 % | 2 % |
   | 25 | 21 min | 100 % | 100 % | 82 % | 88 % | 2 % |
   | 40 | 34 min | 100 % | 100 % | 97 % | 99 % | 5 % |

   With only the steps that had few corrupt images, 40 blocks see a half in 65 % and a third in 96 %.
8. **The load** (N6) is one busy process for each processor. It ends with the step, when the parent ends, and when the
   processor is at 97 C, or another thermal zone is within 5 C of its critical trip, for 20 s. A temperature of the processor that
   cannot be read counts as hot.
9. **The checks of skellyspecs** (N1, N3) do not see an APPn segment that holds only zeros. The OV9281 and the AR0234 write one, and
   the app keeps the bytes of the camera. The rule of the check is for the input of its own tests.

## Reason

- The corrupt images do not come in groups in a start, but the starts differ much
  ([the evidence of ADR-V9AG](../evidence/V9AG-corrupt-images-on-the-usb-hub.md)). Thus many short starts say more than long ones,
  and the test compares starts of one block.
- The laptop of the run froze two times. Thus each line of the log is on the disk before the run goes on.

## Consequences

- N2 is the check on the real cameras that wrong clock values of a packet with no header stay out of the clock model
  ([ADR-56DX](56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md)). It fails when they do not.

## Evidence

[The night of 2026-12-24](../evidence/HW6T-the-night-on-the-real-cameras.md): all six steps ran with no stop. Seven cameras recorded for
30 min, and for 5 min with full load. The driver lost no buffer. Each camera time near a corrupt image was right within 0.15 ms. The reads of
the stick gave no clear change of the corrupt images.

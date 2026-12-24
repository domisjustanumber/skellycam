# HW6T — Choices of the night session on the real cameras

**Status:** proposed, 2026-12-24 (agent; commit to dom/hub-corrupt-run).

## Decision

1. **Six steps, T-UNX-170** ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)), each one command, with no person at
   the computer. The user approved the six tests and the full load (2026-12-23). The docstring of `test_v4l2_night.py` gives the
   steps.
2. **"Each camera that starts"**: the run starts all cameras. A camera that the USB bus refuses stays out. Each other camera
   gets one more start. Then the recording has the cameras that are `ready`, because a recording needs that.
3. **A stop ends the night, a problem does not.** The stop rule is that of T-UNX-142.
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
   processor is at 97 C for 20 s. A temperature that cannot be read counts as hot.

## Reason

- The corrupt images do not come in groups in a start, but the starts differ much
  ([the evidence of ADR-V9AG](../evidence/V9AG-corrupt-images-on-the-usb-hub.md)). Thus many short starts say more than long ones,
  and the test compares starts of one block.
- The laptop of the run froze two times. Thus each line of the log is on the disk before the run goes on.

## Consequences

- N5 can show that reads of the stick change the share. It cannot show why: the sleep of the link is still a guess.
- N2 is the first check on the real cameras that wrong clock values of a packet with no header stay out of the clock model
  ([ADR-56DX](56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md)). It fails when they do not.

## Open work

None: the results go into the lists of `specs/unix-capture.md`.

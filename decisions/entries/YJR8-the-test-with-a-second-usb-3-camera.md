# YJR8 — The test with a second USB 3 camera

**Status:** proposed, 2026-12-24 (agent; commit to dom/hub-corrupt-run).

## Decision

1. The user approved this test (Q83 of that session, not a Q number of this log, 2026-12-24): about 20 minutes of short starts at 720
   lines and 30 fps, that change between the AR0234 on the hub alone (A) and the same camera with the other AR0234 straight in the
   laptop (B). No other camera, no other mode and no system setting.
2. It is T-UNX-220 ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)). The docstring of
   `skellycam/tests/capture/second_camera_run.py` states the plan and the analysis, before the run:
   - 12 blocks of 4 starts; each two blocks are one ABBA and one BAAB, in a fixed random order;
   - one start is the unit, and the exact chance of the block differences is the test, at 0.05;
   - a block with a start that is not as planned does not count, and fewer than 8 blocks give no answer.
3. The camera under test is closed for 9 s before each start, in both arms. In B the second camera starts in this time. Thus a longer
   pause cannot look like an effect of the second camera. N5 of T-UNX-170 had about 1.3 s.

## Reason

The night gave an open lead: the share was 24.3 of 1000 alone, and 2.8 or less with another USB 3 camera
([the evidence of ADR-V9AG](../evidence/V9AG-corrupt-images-on-the-usb-hub.md#guesses)). These steps were not in turn, so
it is a guess.

## Evidence

**Measurement [M], 2026-12-24.** T-UNX-220 at the commit 5904c7b6, one session of 1194 s, on the laptop of
[ADR-V9AG](V9AG-the-run-for-the-cause-of-the-corrupt-images.md) (Python 3.13.18). All 12 blocks count. No camera failed.

| Arm | Starts | Images | Corrupt | For 1000 | Least and most of a start | Starts with none |
|---|---|---|---|---|---|---|
| A, alone | 24 | 9432 | 269 | 28.5 | 5.1 and 66.0 | 0 |
| B, the second camera streams | 24 | 9429 | 13 | 1.4 | 0 and 5.1 | 15 |

- The answer is **lower**: B/A is 0.048, and the ratios 0.013 to 0.072 stay possible. The chance is 0.00049, the smallest one that
  12 blocks can give. In each of the 12 blocks, B has fewer corrupt images than A.
- The share of A fell in the session: 38.0 in the first 6 blocks and 19.1 in the last 6. The order of the arms takes this out.
- The second camera had 8 corrupt images of 15136. Each came when the camera under test stopped: from 26 ms after to 1 ms before the
  end of its USB reservation. None came at another time.
- **The cause is not known.** More load on the USB gives fewer corrupt images, which speaks against a hub with too much load. It
  fits a power-saving state of the computer or of the link, but this test does not show one. It is one laptop, one hub
  and one day.

The simulated chances, from the 120 starts of N5 in their order (Python 3.13.18, script
[`simulate_second_camera.py`](../scripts/simulate_second_camera.py), 1000 sessions for each number, seed 3):

| Blocks | A tenth | 0.4 | Half | 0.6 | 0.7 | No effect, but seen |
|---|---|---|---|---|---|---|
| 8 | 100 % | 100 % | 94 % | 76 % | 46 % | 6 % |
| 10 | 100 % | 100 % | 98 % | 90 % | 57 % | 8 % |
| 12 | 100 % | 100 % | 100 % | 95 % | 71 % | 9 % |

The input is one night, and the windows of 48 starts overlap. Thus the numbers are not exact.

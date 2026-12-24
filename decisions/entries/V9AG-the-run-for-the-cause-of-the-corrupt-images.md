# V9AG — The run on the real USB hub for the cause of the corrupt images

**Status:** proposed, 2026-12-23 (agent; commit to dom/hub-corrupt-run).

## Decision

1. **Fourteen steps, T-UNX-160** ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)). The steps are A, B, A, C,
   A, B, A, C, A, F, A, J, A, E, and each is one command. The docstring of `test_v4l2_hub_corrupt.py` gives the plug list. The
   step A runs between the others, so that a slow change shows. All cameras stay in the hub from the first step to the ninth, and
   only the cameras of the step stream. Thus a person moves plugs before the first step and at four later places.
2. **3900 images for each step** and for each rate of E, in six starts: 130 s of streaming at 30 fps. The session takes about 44
   minutes, plus the plugs. The corrupt images are not independent. In the hub test, five starts of about 91 images had 2, 6, 4, 10
   and 4 flagged buffers: 1.8 times the variance of chance. This can come from groups of corrupt images, or from starts that
   differ. The first number of each cell is for groups, the second for starts that differ. They are simulated chances
   of the summary (1500 sessions for each number; script
   [`simulate_corrupt_run_chances.py`](../scripts/simulate_corrupt_run_chances.py)):

   | Share of A | A true factor of 1.5 in B gives "more" | No difference in B gives "same" | No difference in F (one step) gives "same" |
   |---|---|---|---|
   | 2.1 % | 89 %; 74 % | 64 %; 34 % | 26 %; 9 % |
   | 5 % | 99 %; 79 % | 98 %; 54 % | 81 %; 20 % |

   A factor of 2 in B gives "more" in 99 % or more. A true factor of 1.5 gives "same" in 1 to 3 %. In these sessions, "overload does
   not fit" came in fewer than 1 of 100 when overload was true. A session with no second B and C is 12 minutes shorter: a factor of
   1.5 then gives "more" in 58 % and 43 % at 2.1 %, and in 90 % and 50 % at 5 %. F has one step, so it is mostly "unclear", and
   more load then denies the prediction for the cable only when F gives "same".
3. **B has one OV9281 and the C922.** In the hub test T-UNX-142, the bus refused two OV9281 beside each other, and it did
   not refuse one OV9281 beside the C922.
4. **The record is in the test, not in the product.** It wraps the source in the camera process. A thread of its own writes
   and syncs the lines. The capture thread only puts the values in a queue.
5. **The open case counts as an image of its own in this run**, when the PTS shows it. The app counts it as one image
   with the image before it.
6. **A camera that fails its rate check is a result.** One more start replaces that start. The comparison uses only the starts
   in which each camera of the step ran to the end. A camera that is dead still stops the session, as in T-UNX-142.
7. **The comparison** uses the 95 % interval of the ratio of the shares. The interval is wider when the A steps differ more than
   chance, and it needs three A steps. "Same" means that a factor of 1.5 is outside the interval. "Unclear" means that the
   session cannot tell. An arm that is unclear never denies a prediction. A change in F alone does not deny overload.
8. **The summary names the missing arms, also D, G, H, I, K and L.** It does not say which part is broken.

## Reason

- The user suspects overload. Thus a false "overload does not fit" is the worst result, and "unclear" is better.
- The A steps can differ from each other. Then a second step of an arm says more than a longer one. Many short starts say more than
  one long one, because the starts can differ too.
- Three runs of 5 minutes for each arm take more than two hours.

## Consequences

- A factor below 1.5 is mostly not seen. When the shares of the starts differ, the arms F and E are mostly unclear.
- The camera streams for a shorter time than in a recording. A fault that comes only after minutes of heat shows only as a
  change between the A steps.

## Evidence

[The run of 2026-12-23](../evidence/V9AG-corrupt-images-on-the-usb-hub.md): all 14 steps ran. The A steps differed 61 times as
much as chance, so the comparison gives "unclear" for each arm. The buffers show that a packet loses its UVC header. The cause
is open. The numbers against the PTS are now right for such a packet: the run itself counted them wrong.

[The night of ADR-HW6T](../evidence/HW6T-the-night-on-the-real-cameras.md): reads of a USB stick in the hub gave no clear change. Thus the
idea of a hub link that sleeps is not supported. An open lead: the share was low each time that a second camera at USB 3 speed streamed.

## Alternatives rejected

- A second hub socket for each arm: the socket is an arm of its own (H).
- The product writes the buffers: no user needs these lines.

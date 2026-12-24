# V9AG — The run on the real USB hub for the cause of the corrupt images

**Status:** proposed, 2026-12-23 (agent; commit to dom/hub-corrupt-run).

## Decision

1. **Ten steps, T-UNX-160** ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)). The steps are A, B, A, C, A,
   F, A, J, A, E, and each is one command. The docstring of `test_v4l2_hub_corrupt.py` gives the plug list. The step A
   runs between the others, so that a slow change shows. All cameras stay in the hub from A to C, and only the cameras of
   the step stream. Thus a person moves plugs before the first step and at four later places.
2. **3900 images for each step** and for each rate of E, in two starts: 130 s at 30 fps. The least share of corrupt
   images of this camera on this hub was 2.1 %. At that share, a step has about 80 corrupt images. That shows a factor of 1.5
   in 4 of 5 runs, with an error of 5 %.
3. **B has one OV9281 and the C922.** In the hub test T-UNX-142, the bus refused two OV9281 beside each other, and it did
   not refuse one OV9281 beside the C922.
4. **The record is in the test, not in the product.** It wraps the source in the camera process. A thread of its own writes
   and syncs the lines. The capture thread only puts the values in a queue.
5. **The open case counts as an image of its own in this run**, when the PTS shows it. The app counts it as one image
   with the image before it.
6. **A camera that fails its rate check is a result.** One more start replaces that start. A camera that is dead still stops the
   session, as in T-UNX-142.
7. **The comparison.** "More" or "less" needs a factor of 1.5 and an error under 5 %. When the A steps differ by more than
   chance, the error grows with that. "Near 0" is a tenth of the share of A or less.
8. **The summary names the missing arms, also D, G, H, I, K and L.** It does not say which part is broken.

## Reason

- Three runs of 5 minutes for each arm take more than two hours. The length of item 2 gives the same answer for a factor of 1.5.
- A false "too fast" is a fault of a start, so each step has two starts.

## Consequences

- A factor below 1.5 is not seen.
- The camera streams for a shorter time than in a recording. A fault that comes only after minutes of heat shows only as a
  change between the A steps.

## Evidence

No run on the real cameras yet. [The form of the result](../evidence/V9AG-corrupt-images-on-the-usb-hub.md).

## Alternatives rejected

- A second hub socket for each arm: the socket is an arm of its own (H).
- The product writes the buffers: no user needs these lines.

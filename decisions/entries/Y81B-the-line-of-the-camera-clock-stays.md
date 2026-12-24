# Y81B — The line of the camera clock stays as it is

**Status:** evidence, 2026-12-24 (Q89 of the user; measured by the agent; commit to dom/camera-clock-line).

## Decision

**Today's line stays. The product code does not change.** Q89 asked: "should I smooth the small steps in our clock calculation, and
make it recover faster after bad values? I'd test it on recorded data first, and keep it only if it's better." The user answered
"Q8-90 yes". The supervisor of the lanes reads this as Q87 to Q90. No candidate obeyed all the rules below at 30 and at 120 fps, so none is kept.

The line is the clock model of [`specs/unix-capture.md`](../../specs/unix-capture.md) 4.3.9 item 3. Its measured steps and errors
are in 10.1 there.

## Reason

The rules were written before the first run of a candidate. A candidate is better only when it obeys all five:

1. The largest step between two images is 0.1 ms or less, or, for (b), (c) and (d), not larger than today's.
2. The 99.9th percentile of the error is at most 1 % larger than today's in each data set, and at most 10 % larger for each camera.
3. It gives no wrong stamp (more than 1 ms off) that today's code refuses, and it builds no line from pairs of corrupt images.
4. The mean cost for each image rises by 5 us or less, and the longest fit is not longer than today's.
5. The data show a gain. (a): the step comes under 0.1 ms. (b): the time with no right stamp after a jump is 0.5 s shorter. (c): the error
   of the first 10 s is 10 % smaller, or the wrong stamps after a wrong first pair fall by half. (d): a real time goes backward.

| Candidate | Largest step in us, N30 / R15 | Error in us, 99.9 %, N30 / R15 / S30 | Longest fit in ms, 30 / 240 fps | Rules that it breaks |
|---|---|---|---|---|
| Today | 682 / 95 | 522 / 132 / 1058 | 0.12 / 0.77 | |
| (a) The old line goes into the new one over 1 s | 50 / 4 | 517 / 143 / 1097 | 0.12 / 0.80 | 2 |
| (a2) As (a), only with a full window | not run / 95 | not run / 132 / 1097 | 0.12 / 0.81 | 2 |
| (b) A line from the refused pairs that agree | not run / 95 | not run / 132 / 1058 | 0.16 / 0.81 | 3; 5 at 120 fps |
| (b2) As (b), with the old rate, after 10 pairs | not run / 95 | not run / 132 / 1058 | 0.15 / 0.82 | 3 |
| (b3) As (b), and no stamp from the 30th refused pair | not run / 95 | not run / 132 / not run | 0.12 / 0.79 | 5 at 120 fps, none at 30 fps |
| (c) Theil-Sen for the first line | not run / 91 | not run / 128 / 1058 | 0.14 / 8.7 | 3, 4, 5 |
| (c2) As (c), with the pairs half a window apart | not run / 308 | not run / 288 / 1058 | 0.12 / 0.78 | 1, 2, 3 |
| (d) A time that goes backward gives no stamp | | | not run | 5 |

- **(a)** hides the steps and does not make the time more right. A step is the correction of an error: late packets of a busy
  machine tilt the line, and a later fit corrects it. The largest error stays 833 us.
- **(b)** After a made jump of the camera clock, the time with no right stamp is 1.0 s and not 2.0 s at 30 fps, and 1.0 s and not 1.26 s at
  120 fps. After a jump of 60 ms at 120 fps, it gives 120 wrong stamps, today 29. (b3) repairs this, and at 30 fps it
  breaks no rule. It is not kept, because no saved run has such a jump. In the 30 minutes and in
  121 starts with real corrupt images, the model never started again, and 0 of 5,767 good images had a time outside the window.
- **(b2)** is right again after 0.3 s at 30 fps. With the corrupt pairs in the model, its wrong stamps rise from 386 to 752.
- **(c)** gains 3 % in the first 10 s. With 8 random wrong pairs before the first line it gives 176 wrong stamps, today 0. In the product
  such a pair does not come ([ADR-56DX](56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md)).
- **(d)** 0 of 465,368 stamps go backward.
- With the rule of ADR-56DX that keeps corrupt images out, (b), (b2), (b3), (c) and (c2) give the same stamps as today on the corrupt runs: 43
  of 98,049 are wrong. (a) gives 82.

(a2) and (b3) were made after the first results.

## Evidence

One laptop ([the evidence of ADR-4WZX](../evidence/4WZX-linux-usb-camera-measurements.md)), Python 3.13.18. The tool is
`uv run python -B decisions/scripts/measure_camera_clock_line.py <what> --takes <folder> --night <folder> --hub <folder>`
([the script](../scripts/measure_camera_clock_line.py), with [the candidates](../scripts/camera_clock_candidates.py)). One run for each part; the
seeds are fixed. The cost is the least of three runs, and it changes from run to run ((b) at 30 fps: 0.12 and 0.16 ms, (c) at 240 fps: 5.6 and 8.7 ms).

- **R15**: 15 takes of 15 s with real SCR pairs. **N30**: the real lines of the product in 30 minutes. **S30**: N30 with made pairs. The data, the
  references and their limits are in [the evidence file](../evidence/Y81B-runs-and-references.md).

The raw data are not in git. A new run of the same cameras makes data of the same kind, not the same numbers: L-TS of `research/usb_cameras/suite/linux/`
for R15, and T-UNX-170 for N30. T-UNX-160 and T-UNX-170 make corrupt images again only behind a hub that gives them. All made data (S30, the
jumps, the random values) come again from the saved data.

**Not verified:** the SCR pairs of a long run, a real jump of a camera clock, a long run above 30 fps, a long run of the C922 (its interval is
not regular), and each other system.

## Not repeated

- Do not judge a smooth line by its steps only. Measure its error against a time that the model does not use.
- A window of 60 s, outside the question, lowers the error of S30 from 1058 to 642 us (99.9 %) and raises the median from 10 to 15 us. A fit at 30 fps
  takes 0.72 ms, and a wrong pair stays for 60 s. To judge it, a long run must first save its clock pairs.

# V8VS — One text when all cameras get a corrupt image, or skip images, at the same moment

**Status:** proposed, 2026-12-24 (items 1 to 4 are of the user: Q104 to Q111 and Q114, 2026-12-24. The supervisor asked the questions
and relayed the answers. The other items are choices of the agent, after six reviews).

## Decision

**The user decided these.**

1. When all cameras get a corrupt image at the same moment, the text says that the computer could not keep up, and not that a cable is
   bad. When all cameras of one USB hub have it, the hub is the cause. On two or more hubs, it is the computer (Q106).
2. The three texts are in [`specs/camera-requests.md`](../../specs/camera-requests.md) 1.8d: `corruptComputer` (Q104, Q105),
   `corruptAllOnHub` (Q107, Q109) and `skippedImages` (Q106, Q110). None says "lost frames".
3. When all cameras skip images at the same moment and no image is corrupt, the screen and the report say so, also on one hub (Q111).
   The question before a recording does not (Q110).
4. A camera whose own faults alone reach the threshold of the warning keeps the text of the cable. The others get the text of the
   computer. When the match with that camera can be chance, they keep the text of the cable too (Q114).

**These are choices of the agent.** The rules in full are in 1.5 of that spec and in [`specs/recorder.md`](../../specs/recorder.md) 8.2.

5. **The same moment** is a window of the longest frame period and 10 ms. First all cameras are compared, then the cameras of each hub.
6. **What is not chance.** Two or more cameras with no own faults that match each other are enough. With one, `c ** k` must be less than
   0.001: `c` is the share of the last 10 s in which an image would match an own image of the bad camera, and `k` is the number of
   moments, two or more. The same rule for the cameras of one hub, with the text of the hub, is also a choice of the agent.
7. **The live text and the report use one rule.**
8. **The place** is the camera loop, in its look of each second. Each camera process writes its images into shared cells with no
   lock. The capture thread and the matching between cameras do not change.
9. **The server sends the kind and the `cause`, not the words.** No file of a recording changes. The number of the hub comes from sysfs,
   on Linux only, and is in no log, file or answer. With an unknown place, the text of the cable stays.
10. **A moment of skipped images** counts only when all cameras had a late image or none had one. One late camera makes the others skip.
    The text comes at two moments, in 10 s on the screen and in one take in the report.
11. **An error in this code ends no camera.** It gives one log line, and the two warnings are off until the next open.
12. **The work of one look has a limit:** the newest 128 corrupt images and 32 skips of each camera. With more skips in 10 s, each one is the
    largest of its 331 ms. With more than 256 corrupt images together, a look compares no skips, and no hub beside other places.

## Reason

- One corrupt image of each of four cameras within 7.1 ms, five times in 25 minutes, does not come from four cables. The cause is not
  proven [NV]: the computer probably did not take the USB data in time.
- A text about a cable sends the person to the wrong part. Two bad cables match by chance, so items 4 and 6 are necessary.

## Consequences

- With two or more cameras, a text comes 1 to 3 s later than with one.
- A camera can show the text of the computer first, and the text of its cable when more own faults come.
- The stop answer is slower with very many corrupt images: about 2 s for 20 minutes of four cameras at 120 fps.
- On Windows a hub gives an unknown place. On macOS nothing changes, because OpenCV cannot tell a corrupt image.

## Evidence

[`compare_cameras_at_one_moment.py`](../scripts/compare_cameras_at_one_moment.py), one run for each line. The files are of
[ADR-Y9XC](Y9XC-the-long-fast-runs.md):

| Input | Result |
|---|---|
| F4 (four cameras at 120 fps, 25 min) | The text of the computer for 9 to 10 s in each part, never the text of the cable. In the report 2 and 3 images of each camera. |
| F4 with made-up places | One hub: the text of the hub. Two hubs: of the computer. An unknown place: of the cable. |
| Two bad cables, 10 min, 5 rates, 5 seeds | Up to 136 matches by chance. No text and no report blames the computer. |
| One bad cable, 0.2 to 3 own faults a second, beside 1 to 3 cameras with 0.03, 20 takes of 10 min each | False text of the computer: at most 0.07 % of the time beside one camera, 0 beside two or three. No report. |
| The same with a moment of all cameras each 10 s | The others have the text for 39 to 40 % of the time beside two or three. One camera alone has it for 3 to 42 %: beside a very bad cable, the match can be chance. |
| One look of four cameras at 200 fps | At most 2.8 ms. A period is 5 ms. |
| Skipped images, 16 runs | Two trials of 1 minute get the live text and the report. F5A gets the report only. F2 and F4 have one moment and no text. 11 runs have none. |

The tests are T-REQ-282 to T-REQ-288, T-REC-62 and T-REC-63.

## Alternatives rejected

- The comparison in the main process: it has no time of each image.
- A window of 30 ms: at 30 fps one fault shows in images up to 33 ms apart.
- The newest 32 skips also with more in 10 s: the cameras look at different times, so no skip was in two lists.
- The text of the cable for all cameras when one has own faults: good cameras get the text of a wrong part (Q114).

## Not repeated

- A comparison that uses only the images of one look: the text of the cable comes first.
- Type hints `Sequence` for the shared cells: beartype refuses a ctypes array.

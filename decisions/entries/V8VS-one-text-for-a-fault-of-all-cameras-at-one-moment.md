# V8VS — One text when all cameras get a corrupt image, or skip images, at the same moment

**Status:** proposed, 2026-12-24 (the rules and the code are choices of the agent, after two reviews. Items 1 to 4 are of the user:
Q104, Q105, Q106, Q107, Q109 and Q110, 2026-12-24. The supervisor asked the questions and relayed the answers).

## Decision

**The user decided these.**

1. When all cameras get a corrupt image at the same moment, the text says that the computer could not keep up. It does not say that a
   cable is bad. When all cameras of one USB hub have it, the hub is the cause. When cameras on two or more hubs have it together, the
   computer is the likely cause, not the hubs (Q106).
2. The three texts, to the character, are in [`specs/camera-requests.md`](../../specs/camera-requests.md) 1.8d: `corruptComputer` (Q104,
   Q105), `corruptAllOnHub` (Q107, Q109) and `skippedImages` (Q106, Q110). Each says "corrupt image" or nothing about images. None says
   "lost frames".
3. When all cameras skip images at the same moment and no image is corrupt, the screen and the report say so. The question before a
   recording does not (Q110).
4. The own faults of one camera win: when they alone reach the threshold of the warning, the camera keeps the text of today.

**These are choices of the agent.** The rules in full are in 1.5 "Several cameras at the same moment" and `skipped_images`, and in
[`specs/recorder.md`](../../specs/recorder.md) 8.2.

5. **The same moment** is a window of the longest frame period and 10 ms. First all cameras are compared, then the cameras of each hub.
6. **The live text and the report use one rule.** One shared image and one own image together reach the threshold and give the
   text of the shared one, because the own faults do not reach it alone.
7. **The place of the comparison** is the camera loop, in its look of each second. Each camera process writes its images into shared cells
   with no lock. The capture thread and the matching between cameras do not change.
8. **The server sends the kind and the cause, not the words.** The field `cause` of the warning is `computer` or `hub`. The UI has the
   words. The stop answer has `all_cameras` and `hub_cameras` for each camera, and `skipped_images`. No file of a recording changes.
9. **The number of the hub** comes from sysfs on Linux only. It is in no log, no file and no answer. With an unknown place, the text of
   today stays.
10. **A moment of skipped images** counts only when all cameras had a late image or none had one. One late camera makes the others skip,
    because the gate waits for it. The text comes at two moments, in 10 s on the screen and in one take in the report.

## Reason

- One corrupt image of each of four cameras within 7.1 ms, five times in 25 minutes, does not come from four cables. No kernel line
  came with it. The cause is not proven [NV]: the computer probably did not take the USB data in time.
- A text about a cable sends the person to the wrong part.
- Two cameras with bad cables match by chance. Item 4 prevents that the text then blames the computer.

## Consequences

- With two or more cameras, a text comes about 1 s later than with one, and at most 3 s later.
- A camera can show the text of the computer first and the text of its cable later, when more own faults come. The report then has only the
  text of the cable.
- A take with very many corrupt images makes the stop answer slower: 1.1 s for 20 minutes of four cameras at 120 fps with 30 % corrupt.
- On Windows a hub gives an unknown place, so only cameras that are straight in the computer get the text of the computer. OpenCV
  cannot tell a corrupt image, so on macOS nothing changes.

## Evidence

[`compare_cameras_at_one_moment.py`](../scripts/compare_cameras_at_one_moment.py), one run for each line, on the files of the long runs of
[ADR-Y9XC](Y9XC-the-long-fast-runs.md):

| Input | Result |
|---|---|
| F4 (1080p at 120 fps, four cameras, 2 parts of 12.6 min) | The text of the computer for 9 to 10 s in each part, for each camera, and never the text of the cable. In the report 2 and 3 shared images of each camera. |
| F4 with made-up places | All on one hub: the text of the hub. Two hubs: the text of the computer. One unknown place: the text of today. |
| Two bad cables, 10 min, 5 rates, 5 seeds each | Up to 136 matches by chance. No text and no report blames the computer. |
| Skipped images, 16 runs with a clock file of two or more cameras | Two trials of 1 minute at 1080p120 get the live text and the report. F5A gets the report only (2 moments in 21 min). F2 and the second part of F4 have one moment and get nothing. The 11 other runs have no moment. |

The tests are T-REQ-282 to T-REQ-288, T-REC-62 and T-REC-63.

## Alternatives rejected

- The comparison in the main process: it has no time of each image, and a warning would need a second writer.
- A window of 30 ms: at 30 fps one fault shows in images up to one period (33 ms) apart.
- A count of skips with no look at late images: one late camera makes each other camera skip at the same moment.
- The words in the answer of the server: then each text is in two places.

## Not repeated

- A comparison that uses only the images of one look: a camera that did not look yet seems clean, and the text of the cable comes first.
- Type hints `Sequence` for the shared cells: beartype refuses a ctypes array.

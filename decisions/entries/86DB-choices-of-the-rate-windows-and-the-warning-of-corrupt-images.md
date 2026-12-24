# 86DB — Choices of the rate windows and the warning of corrupt images

**Status:** proposed, 2026-12-23 (agent; commit to dom/corrupt-warnings).

## Decision

**The user decided these on 2026-12-23.** The words of the user are in quotes.

- "Above 30 fps, a split image could still leave two black frames in a recording - this also needs to not happen, don't
  count split images as frames".
- "Wording should say corrupt rather than damaged as damaged implies something is physically broken."
- Q68, "yes" to: warn from the second corrupt image within 10 s, the two at least 0.5 s apart.
- Q71, "yes" to: a record start is never refused; the answer has the warning.
- Q69, "yes" to: a camera with split images opens, and it is refused as too fast only when that is true.

**These are choices of the agent.** The specs have the full rules: [`specs/windows-capture.md`](../../specs/windows-capture.md)
10.1 and 10.2, and [`specs/camera-requests.md`](../../specs/camera-requests.md) 1.3.

1. **The ends of a rate window.** The window ends at the same frame as before. When that frame is corrupt, the rate uses the last
   good frame, when that frame is at least half of the window after its start. Else it uses the end frame, as before. In the
   start-up window, a corrupt first frame gives its place to the next good frame up to frame 45, the half of the warm-up.
2. **A window with no good first frame.** The corrupt first frame holds the start and the deadline until a good frame comes. Thus
   the check also ends for a camera with no good image, as before.
3. **An end frame after the deadline.** When the end frame itself comes after the deadline, the camera is too slow, also when that
   frame is corrupt. The last good frame does not save it.
4. **The warning stays until 10 s have no corrupt image.** It needs two images to come and only one to stay. Else it goes off
   when the first image leaves the 10 s, and comes back with the next one.
5. **A failure clears the warning.** The row then shows the failure only.
6. **The answer of a record start** has the item of each camera that has the warning. The item is not copied into the items of
   the recording, because the live state then shows it two times.
7. **The stop answer** has the field `corrupt_images`, with one count for each camera. The count is null for a source that
   cannot tell. The camera process publishes the fact `sees_corrupt` for this.
8. **The field is optional in the contract** until the zod schema of the UI has it. The server always sends it.
9. **The text of `jpeg-damaged`** says "corrupt" in `skellycam/REASON_CODES.md` and in `certify-templates.toml`: a test keeps the two
   equal. The code keeps its name, because old reports have it.

## Reason

- The first piece of a split image comes up to one period early. At an end of a window of 59 intervals, that is up to
  1.7 % of the time, and the limit is 3 %.
- Uneven arrivals do more harm in a short window. A first version of this rule had no lower limit. A camera at exactly 30 fps got
  31.91 fps and `rate-high`, because image 7 came 4 ms early and each later image was corrupt.
- Half is near the balance at 200 fps, the worst case. The first piece is up to 4.5 ms early there, about as much as the 4 ms of
  an uneven arrival. So the end frame does less harm than a good frame before the half.
- A rule that waits for a good frame at the end runs into the deadline: a camera at 29.5 fps is then too slow.

## Consequences

- A camera with no corrupt image gets the same rate to the bit.
- The loop looks about each second. Thus it can miss a pair of images that are 9 to 10 s apart.
- With long runs of corrupt images, the window can be half as long, or it can end at a corrupt frame. A camera 5 % too fast or
  too slow can then pass a check, see the table. The search can keep a value that is too slow. The opening check comes after it.
- With about half of the images corrupt and no error flag, the warning can go on and off, with one log line for each "on".

## Evidence

- The tests T-CAP-350 to T-CAP-352, T-REC-61 and T-REQ-270.
- `decisions/scripts/simulate_corrupt_rate_windows.py`, 2026-12-23, with no camera. The seeds are fixed, so there is no spread. Each cell
  has 4800 runs at 30, 60, 120 and 200 fps, with images up to 4 ms early. The corrupt images are 10 to 80 % at random, or
  each image from one image on, or each image up to one image. The first version is commit dccef50a.

| Wrong results | Before this entry | First version | This entry |
|---|---|---|---|
| Start-up: at its rate, refused | 0 | 81 | 0 |
| Start-up: 5 % too fast, passes | 8 | 63 | 4 |
| Start-up: 5 % too slow, passes | 0 | 62 | 0 |
| Check of 10.2: at its rate, refused | 0 | 68 | 0 |
| Check of 10.2: 5 % too fast, passes | 89 | 62 | 4 |
| Check of 10.2: 5 % too slow, passes | 45 | 4 | 11 |
| Search: at its rate, value not kept | 56 | 86 | 56 |
| Search: 5 % too slow, value kept | 815 | 115 | 173 |

In the 56 runs of the search, no good image came to measure the brightness, so no window started. With no corrupt image (800 runs
in each row), the three columns are equal.

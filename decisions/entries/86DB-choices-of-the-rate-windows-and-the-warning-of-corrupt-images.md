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
   good frame of the window. A corrupt first frame gives its place to the next good frame of the window.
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
- A rule that waits for a good frame at the end runs into the deadline: a camera at 29.5 fps is then too slow.

## Consequences

- A camera with no corrupt image gets the same rate to the bit.
- The loop looks about each second. Thus it can miss a pair of images that are 9 to 10 s apart.
- The window is shorter when the images at its end are corrupt. With almost no good image, the rate is not exact.

## Evidence

- The tests T-CAP-350 to T-CAP-352, T-REC-61 and T-REQ-270.

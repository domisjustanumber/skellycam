# 86DB — Choices of the rate windows and the warning of corrupt images

**Status:** proposed, 2026-12-23 (agent; commit to dom/corrupt-warnings).

## Decision

**The user decided these on 2026-12-23.** The words of the user are in quotes.

- "Above 30 fps, a split image could still leave two black frames in a recording - this also needs to not happen, don't
  count split images as frames".
- "Wording should say corrupt rather than damaged as damaged implies something is physically broken."
- Q68, "yes" to: warn from the second corrupt image within 10 s, the two at least 0.5 s apart.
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

## Reason

- The first piece of a split image comes up to one period early. At an end of a window of 59 intervals, that is up to
  1.7 % of the time, and the limit is 3 %.
- A rule that waits for a good frame at the end runs into the deadline: a camera at 29.5 fps is then too slow.

## Consequences

- A camera with no corrupt image gets the same rate to the bit.
- The loop looks about each second. Thus it can miss a pair of images that are 9 to 10 s apart.
- The window is shorter when the images at its end are corrupt. With almost no good image, the rate is not exact.

## Evidence

- The tests T-CAP-350, T-CAP-351 and T-REQ-270.

# 793T — Choices of the live view work

**Status:** proposed, 2026-12-18 (filled by an agent; waits for the user).

## Decision

1. **60 fps stays an exception.** A camera in `AUTO` that is slow after the search of its open at 60 fps stays `too_slow`. The group then falls back to 30 fps, and the open at 30 fps decides. At each other rate the camera fails.
2. **No `auto_control` warning for `CAMERA`.** A record start gives no such warning for the exposure and the gain of a camera in `CAMERA`. The user chose that state. The capture info of the take holds the auto flags.
3. **The slow flag needs 1 s of frames.** Before that, two late frames would show as a slow camera.
4. **The detection sends no request to a USB hub.** Such a request has no time limit, and the detection holds the lock that each open of a camera needs. Only the USB pop-up reads the ports. It is refused with HTTP 409 during a take.
5. **"Copy to N others" applies at once.** The button "Update Settings" goes, because no control needs it now. Focus and gain are not copied, as before.
6. **A camera with no auto mode of its own.** At an open, `CAMERA` becomes `MANUAL`. At a live change, the camera keeps its mode. The box does not offer the mode.
7. **The opening check ends at a live change of exposure or gain.** The check after that change is a check of a live change, so a slow camera then stays open.
8. **`too_slow` and `rate-high`.** A camera that is too fast after the search of its open stays `too_slow`. It does not slow the other cameras.
9. **An upright camera.** The long side of a size must be 1280 or more, and the short side 720 or more. Thus 720x1280 passes.

## Reason

Each item is a point that the decisions of [ADR-Y1K9](Y1K9-decisions-of-the-user-on-the-live-view.md) leave open. Items 1, 4 and 7 come from the camera-safety review. A failed camera must leave the gate and must not come back to it, and a detection must not block an open. Item 9 comes from the reference recordings, which are 720x1280: that is also 720p.

## Consequences

- Two weak points of item 1 stay ([`specs/camera-requests.md`](../../specs/camera-requests.md#18c-the-live-view-of-2026-12-18)).
- With item 5, a click changes each other camera, and a changed size opens it again.

## Open work

None.

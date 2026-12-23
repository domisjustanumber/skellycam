# 793T — Choices of the live view work

**Status:** proposed, 2026-12-18 (filled by an agent; waits for the user).

## Decision

1. Withdrawn on 2026-12-18: [ADR-2GYZ](2GYZ-decisions-of-the-user-on-rates-above-30-fps.md) decides it.
2. **No `auto_control` warning for `CAMERA`.** A record start gives no such warning for the exposure and the gain of a camera in `CAMERA`. The user chose that state. The capture info of the take holds the auto flags.
3. **The slow flag needs 1 s of frames.** Before that, two late frames would show as a slow camera.
4. **The detection sends no request to a USB hub.** Such a request has no time limit, and the detection holds the lock that each open of a camera needs. Only the USB pop-up reads the ports. It is refused with HTTP 409 during a take.
5. **"Copy to N others" applies at once.** The button "Update Settings" goes, because no control needs it now. Focus and gain are not copied, as before.
6. Withdrawn on 2026-12-18: [ADR-2GYZ](2GYZ-decisions-of-the-user-on-rates-above-30-fps.md) decides it.
7. Withdrawn on 2026-12-18: [ADR-2GYZ](2GYZ-decisions-of-the-user-on-rates-above-30-fps.md) decides it.
8. Withdrawn on 2026-12-18: [ADR-2GYZ](2GYZ-decisions-of-the-user-on-rates-above-30-fps.md) decides it.
9. **An upright camera.** The long side of a size must be 1280 or more, and the short side 720 or more. Thus 720x1280 passes.

## Reason

Each item is a point that the decisions of [ADR-Y1K9](Y1K9-decisions-of-the-user-on-the-live-view.md) leave open. Item 4 comes from the camera-safety review: a detection must not block an open. Item 9 comes from the reference recordings, which are 720x1280: that is also 720p.

## Consequences

- With item 5, a click changes each other camera, and a changed size opens it again.

## Open work

None.

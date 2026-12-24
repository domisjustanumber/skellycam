# W50F — The warning of an automatic control only when a person can act

**Status:** absorbed into [`specs/windows-capture.md#113-auto-mode-at-record-start-d37`](../../specs/windows-capture.md#113-auto-mode-at-record-start-d37), [`specs/camera-requests.md#17-linux-and-macos-the-opencv-source`](../../specs/camera-requests.md#17-linux-and-macos-the-opencv-source), 2026-12-23 (commit to dom/auto-mode-text; was accepted, 2026-12-23 (user, Q80 and Q81, relayed by the supervisor)).

## Decision

1. A record start gives `auto_control` only for a control that a person can set in the camera settings of SkellyCam.
   A source that does not set the control gives no warning. That is OpenCV for focus and gain, and OpenCV on Linux and
   macOS also for the exposure.
2. The text tells what to do, and it is the same for exposure, gain and focus (Q81): "Camera 1: focus is on automatic and
   can change during the recording. Set it again in the camera settings."
3. `kind`, `camera_ids` and `control` do not change. The capture info of a take still records each auto flag.
4. The chosen states still give no warning: focus with no value in the config
   ([ADR-GXE9](GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md) rule 8), and exposure and
   gain in the mode `CAMERA` ([ADR-793T](793T-choices-of-the-live-view-work.md) item 2).

## Reason

On Linux and macOS each recording of an OpenCV camera gave a warning about the exposure that nobody could act on. The
old text did not tell what to do.

With item 4, focus gives the warning only when the config holds a focus value and the camera still reads auto on. The list
"Focus" then already shows "Manual", as "Exposure and gain" does for a camera in `MANUAL`. Thus the first text of Q80, "Set it
to manual in the camera settings.", did not fit. The
supervisor asked the user: "should the automatic mode warning end with 'Set it again in the camera settings.'?" The user
answered "Q81 yes".

## Consequences

The specs state the rules: [`windows-capture.md`](../../specs/windows-capture.md#113-auto-mode-at-record-start-d37) 11.3
and [`camera-requests.md`](../../specs/camera-requests.md#17-linux-and-macos-the-opencv-source) 1.7.

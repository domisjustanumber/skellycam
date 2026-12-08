# 8KWZ — Choices of the step 3c focus and gain spec

**Status:** proposed, 2026-12-08 (agent; spec lane of step 3c).

## Decision

These are the choices of the spec of step 3c items 1 (focus) and 2 (gain) of
[ADR-4RBJ](4RBJ-decisions-of-the-user-on-step-3c-focus-gain-and-the-opencv-stage.md). The spec of the two items is in
`specs/windows-capture.md` 11.5 and 16.8 (T-CAP-269 to T-CAP-288), `specs/camera-requests.md` 1.3d, 1.5, 1.8 and
1.11 (T-REQ-161 to T-REQ-177), with notes in `specs/unix-capture.md` and `specs/certify.md`. The spec marks each item as [8KWZ n]. An item marked "question" waits for an
answer of the user. The code waits for the answers and for the design review of the camera-safety lane.

1. The source gives the range of each control through the optional call `control_ranges()`. The loop uses
   `getattr`, as for `exposure_range()`. The status gives `min`, `max`, `step` and `default` for each control.
2. The focus set is at 9.1 step 5, after the first frame and after the exposure call, in one bounded call of its
   own. The lens settles during the 90 warm-up frames.
3. With auto focus already off and `focus: None`, the open makes no focus call.
4. A focus set that fails with no hang does not stop the open. The warning `control_change_failed` (control
   `focus`) goes into `camera_warnings`, and a record start gives `auto_control` (D37).
5. Question. When the auto focus was off before the open, the close restores the state found (manual, the value of
   before), not auto on. The words of the user say "re-enabled on close".
6. A kill or a crash needs no new marker: the restore record of `specs/unix-capture.md` 4.7.1 holds the state found,
   and the next close restores it.
7. A reopen for a size or rate change restores auto focus, then the new open sets the stored `focus` again.
8. `CameraConfig` gets `focus: int | None` and `gain: int | None`, with no `focus_auto` and no `gain_auto`. A stored
   config with these old fields still loads.
9. A request with `focus: None` or `gain: None`, or a camera in `AUTO` for gain, takes the current value in
   `same_config`. Thus the stored read-back never makes a change.
10. The main process refuses a focus or gain value with HTTP 422 when the control is absent, the value is outside the
    range, or the value is off the step grid. For a camera that is not open, the open clamps the value.
11. Question. A live focus change puts the camera in `checking` and runs the check of 10.2, as D31 and D32 say for
    exposure, gain and focus.
12. Question. During a recording, a focus or gain change is refused with HTTP 409 (D36).
13. Question. The UI keeps the manual focus and gain of each camera in its stored settings and sends them at the next
    open (T-REQ-177).
14. Question. One mode governs exposure and gain: `exposure_mode`. In `AUTO` the search holds the gain; in `MANUAL`
    the user sets it. There is no separate gain mode.
15. Question. At each open the product also turns the camera's own auto gain off, and the close turns it on again.
16. The control name `power_line` of the code wins over `power_line_frequency` of 22.6 item 11. White balance and the
    power line frequency stay read only.
17. Question. The OpenCV source does not change in step 3c: it reads focus and gain and sets neither. This defers V5
    for focus and gain. Linux and macOS get the calls in phase 7, [NV] until certify gives the result.
18. A camera with no gain control keeps the search of 1.3 bit for bit (T-REQ-161, a mutation target).
19. The search first sets the gain floor `gain_min`. Phase 1 is the exposure search of 1.3 with no change. The limit
    of 20 s starts at the gain floor set. The limits of 1.3b grow: the client waits 30 s, `SEARCH_WAIT_LIMIT_S` is
    40 s, the fall back adds 50 s, and the certify check `<label>:auto-exposure:searched:<base>` waits 30 s for a
    camera with a gain control.
20. Question. Phase 2 walks 8 evenly spaced gain values up to `gain_cap`, half of the gain range above `gain_min`
    (`GAIN_CAP_SHARE` 0.5), with the 10th frame after each set, to `GAIN_TARGET` 127.5, within `GAIN_LIMIT_S` 5 s.
    T-CAP-288 confirms the starting values on real cameras.
21. The search result gets `gain`, `gain_trials` and `gain_reason`. A gain failure gives the warning
    `gain_search_failed` and keeps the exposure result with `gain_min`.
22. The UI gets a focus row and a gain row in the settings box (`CameraConfigControl.tsx`, `controlRow` in
    `control-row.ts`), with the range of the status and the texts of 1.8 in English only. "Copy to all" does not copy
    focus or gain. An app auto focus and a "focus once" button are not designed (ADR-4RBJ rule 3).

## Reason

- Items 2 to 4: a camera does not need its focus to give frames. A failed open would add a stream start at each try,
  and a camera can wedge (the Kiyo Pro wedge rule). D37 already tells a take that a control is in auto.
- Items 5 and 15: the product returns a camera as it found it, as for the camera's own auto exposure (4.7). An auto
  gain would change the gain values of the search, and the image of a take must not change by itself.
- Items 18 to 20: phase 1 at the lowest gain gives the longest exposure that keeps the rate. Gain then adds light only
  when the image is still dark, and the cap limits the noise. The research of the user says that 60 fps needs an exposure
  of 1/60 s or shorter, so gain is the one way to add light at 60 fps.
- Item 17: the OpenCV source cannot read an auto flag, so it cannot restore. ADR-4RBJ rule 1 moves the OpenCV work to
  a later stage.

## Alternatives rejected

- No restore at a reopen: the lens would stay at a value that the camera did not have before the product.
- A failed focus set fails the open: each retry adds a stream start on a camera that can wedge.
- A separate `gain_mode`: two modes for one image make more states in the UI and the search, for no use that the
  user asked for.
- A maximum gain that the user sets: no request for it.

## Open work

[open-work.md](../open-work.md)

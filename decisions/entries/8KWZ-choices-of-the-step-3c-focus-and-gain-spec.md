# 8KWZ — Choices of the step 3c focus and gain spec

**Status:** proposed, 2026-12-08 (agent; spec lane of step 3c; revised after the design review).

## Decision

The choices of the spec of step 3c items 1 (focus) and 2 (gain) of
[ADR-4RBJ](4RBJ-decisions-of-the-user-on-step-3c-focus-gain-and-the-opencv-stage.md). The spec is
`specs/windows-capture.md` 11.5 and 16.8 (T-CAP-269 to T-CAP-299) and `specs/camera-requests.md` 1.3d, 1.5, 1.8 and
1.11 (T-REQ-161 to T-REQ-181), with notes in `specs/unix-capture.md` 4.7 and `specs/certify.md`. The spec marks
item n as [8KWZ n]. "Q" marks an item that waits for the owner. The code waits for the answers and the design
review.

1. The optional source call `control_ranges()`; the status gives `min`, `max`, `step`, `default`.
2. The focus write is at 9.1 step 5, after the exposure call, one bounded call.
3. Auto focus already off with `focus: None`: no call.
4. Q. A failed focus write does not stop the open: `control_change_failed`, then `auto_control` (D37).
5. Q. Auto focus off before the open: the close restores the state found, not auto on.
6. A kill needs no new marker: the restore record holds the state found.
7. Q. A reopen restores, then writes again (two more writes at each reopen).
8. `focus: int | None`, `gain: int | None`; no `focus_auto`, no `gain_auto`; old fields load.
9. `focus: None` or `gain: None` is the same config in `same_config`.
10. Q. No HTTP 422 for focus or gain: the camera clamps with `control_value_clamped`; a value for an absent
    control is ignored. The UI clamps before it sends. The other option is the whole-request 422.
11. A live focus change goes to `checking`: D31 and D32 already decide it.
12. Focus and gain changes are refused during a recording: D36 already decides it.
13. Q. The UI stores focus and gain for each camera and sends them at the next open.
14. Q. `exposure_mode` governs exposure and gain; no gain mode.
15. Q. The camera's own auto gain goes off at each open and on at the close.
16. The name `power_line` wins; white balance and power line stay read only.
17. Q. Linux and macOS get the writes in phase 7 ([NV] until certify); the OpenCV source gets none.
18. A camera with no gain control keeps the search of 1.3 bit for bit.
19. The search sets the gain floor first; the limits grow by 5 s (client 30 s, server 40 s, fall back 50 s,
    certify 30 s).
20. Q. The gain walk: 8 values up to half of the range (`GAIN_CAP_SHARE` 0.5), target 127.5, limit 5 s.
21. New result fields `gain`, `gain_trials`, `gain_reason`, and the warning `gain_search_failed`.
22. The focus and gain rows of the UI (1.8); "Copy to all" leaves them out; no app auto focus.
23. The restore record holds a resolved ask (never null); "set last" changes only from a read-back; the next open
    matches the ask or "set last" (record version 2); one read resolves a None ask before `changed()`. It also
    changes the exposure restore. Note: an older build does not use a version 2 record file.
24. `takes_focus_gain`: a source can refuse the focus and gain writes; the OpenCV source does.
25. The loop keeps its focus and gain for a request with None (`_apply_change`, `_reopen`).
26. The config stores the read-back gain; a failed phase 1 or last set restores `gain_before`. Note: in `MANUAL`
    with `gain: None`, each reopen writes the gain that the first open read.
27. The take-start compare expects the auto flag of the open's read-back.
28. The restore order: focus, gain, then exposure.
29. Q. At the open, another focus or gain value in the read-back is stored, not a failure (as exposure); a live
    change needs the equal value (U14).
30. The ready limit of 15 s and `PARENT_WAIT_LIMIT_S` stay; a slow write gives `not-ready`.
31. The default focus of `FakeScript` becomes auto off, so that the existing tests do not change.
32. A last set that reads back the exposure but another gain gives `gain_search_failed`.
33. Q. The one list of paths that leave auto focus and auto gain off after SkellyCam exits (11.5.3 item 9).
34. Q. The Kiyo Pro: no focus or gain write until T-CAP-287 passes on it (or the writes at warm-up frame 45).
35. Q. The gain walk runs only when the longest kept exposure is below 64 (or each time `b_e` < 127.5).
36. Q. T-CAP-77 is a gate: the read-back equals the value read, and the sharpness after is at least 0.8 of before.

## Reason

- Items 2 to 4, 7: a camera needs no focus to give frames. A failed open adds a stream start at each try, and a
  camera can wedge (the Kiyo Pro wedge rule).
- Items 5, 15, 23, 28: the product returns a camera as it found it, also after a hang, a kill or a failed restore.
  An auto gain would change the gain of the search.
- Items 10, 25, 31: a stored value of a host must not block a group, a missing field must not drop a value, and a
  fake default must not change tests that are not about focus.
- Items 18 to 20, 35: gain adds light when exposure cannot. The research of the user says that 60 fps needs an
  exposure of 1/60 s or shorter. `choose()` takes one value darker than the nearest, so option (a) of item 35
  raises the gain on almost each camera.
- Item 24: the OpenCV source reads focus but its `set_controls` refuses each name but exposure.

## Alternatives rejected

- No restore at a reopen: the lens stays at a value the camera did not have.
- A failed focus write fails the open: each retry adds a stream start.
- A separate `gain_mode`: more states, no request for it.
- A maximum gain that the user sets: no request for it.
- An open only to restore after a wedge: 4.7 forbids it.

## Open work

[open-work.md](../open-work.md)

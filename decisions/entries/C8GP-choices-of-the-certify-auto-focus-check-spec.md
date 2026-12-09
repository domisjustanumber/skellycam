# C8GP — Choices of the spec of the certify auto focus check

**Status:** proposed, 2026-12-09 (agent; design lane of [ADR-4E3A](4E3A-decisions-of-the-user-of-2026-12-09-q1404-to-q1461.md) rules 4 and 5).

## Decision

The user decided the purpose and the result rule of the check
([ADR-GXE9](GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md) rule 7, Q1419;
ADR-4E3A rules 4 and 5, Q1421 to Q1423). This entry holds the choices that the user did not decide.
[`specs/certify.md`](../../specs/certify.md) 5.4.1 marks item n as [C8GP n].

1. Two checks use one write: `<label>:auto-off:af` (auto focus goes off at the value read) and
   `<label>:control:autofocus` (the sharpness compare). The name `control:autofocus` comes back from Q624d
   (3.6.12 (d)). `auto-off:af` takes its result from this write, not from `af_off_ok` of the open.
2. Neither check is in a group of 3.4 or in a gate of 11.3.
3. A product failure code in the step follows B1: the model item is `fail`, and `<model>:gate:no-hang` fails.
4. Level `full`, one unit of each model, phase F after each other check. The step adds no open: it runs on the
   cameras that the last product session has open, after the take and its checks, before `live-at-close`. One
   camera at a time, each Kiyo Pro last.
5. The status read decides the write. No write for a camera that is wedged, that left the run, that has no focus
   control, whose source does not set focus, that has manual or fixed focus only, or that reads auto focus off.
   New reasons: `no-auto-focus`, `auto-off-as-found`, `focus-not-settable`, `too-little-detail`,
   `focus-step-stopped`.
6. A failed check of another kind on the camera does not stop the step.
7. The steps: measure A; the write `focus: v` through the product (a move of the focus slider), `v` from the last
   status read; settle 30 frames; measure B; the restore at once with `focus: "auto"` (the button "Auto"); settle
   60 frames; measure C. Each measure is the one of T-CAP-77 over 30 frames.
8. `focus_read_true` is true when `sharpness_off` is at least 0.8 times `sharpness_auto`, not calibrated. It is only
   on a `pass` row.
9. No setup and no question to the person. Step 1 judges the scene before the write: `too-dark`, `too-bright` (the
   limits of 4.6), `too-little-detail` below `sharpness_floor` 100 (not calibrated). Then no write.
10. The numbers: `focus_value` on `auto-off:af` (fail: `readback_auto`, `readback_value`); `focus_read_true`,
    `sharpness_auto`, `sharpness_off`, `sharpness_auto_again`, `luma_mean` on `control:autofocus`. The two limits
    are in `details.limits` of `full`.
11. The waits: 10 s for each apply, 5 s for each set of frames, 45 s for the step of one camera. An apply wait with
    no answer gives `fail` `timed-out` and no further call; the close of the product restores.
12. The stop rule: after a product failure code, a `timed-out` or a failed restore on one camera, no write to a
    later camera (`focus-step-stopped`).
13. The state after each end is the table of 5.4.1. A cancel uses the rule of 8.3 that exists: the camera of the
    step is not opened again, and it gets `camera-not-restored` with its notice.
14. The record of checked models (2.5) does not read either check.

## Reason

- Item 1: the write can fail (then the slider of the UI cannot work), or the image can blur. These are two tests,
  so 3.3 needs two rows. GXE9 says that the certify lane must change `auto-off:af`.
- Items 2, 3: a blur does not fail the run (Q1422). A hang at the call of the focus slider is a fault of the
  product path, and B1 already gives such a fault to the model.
- Item 4: each open is a stream start, and stream starts wedge the Kiyo Pro (certify.md 8.1). A live focus change
  needs no open and starts no rate check.
- Items 5, 9: no write when the result cannot be judged. Fewer writes are safer.
- Item 7: the path of the UI is the code path of the product (C 5.6 item 3). The restore at once keeps auto focus
  off for a short time. Measure C records the [NV] fact "the camera focuses again" of windows-capture.md 11.5.7.
- Item 8: T-CAP-77 uses this limit for the same note.
- Item 10: each number stands on one row only (3.5). The flag beside its inputs breaks C 5.8 rule 6, but the user
  asked for the flag and both numbers (Q1422).
- Item 12: the rule of the owner for the hardware tests
  ([ADR-JHK0](JHK0-decisions-of-the-user-of-2026-12-08-q1243-q1252-and-q1261.md) rule 8).
- Item 13: a camera with a step running can be in a hang that is not declared yet. The restore record of the
  product gives auto focus back at the next open and close in SkellyCam.

## Consequences

- A camera with no auto focus gets two `not-run` rows. C 5.8 rule 1 asks for no row for a check that the device
  can never have, but the plan cannot know the focus before the open, and its `total` must be exact (ADR-ZP56).
  The audit lane of Q1460 (ADR-4E3A rule 8) decides this for all checks.
- At the build, T-CERT-121 no longer names `control:autofocus` as dropped. The fake source needs an image that
  changes with the focus state, and a flat, a dark and a bright image.

## Alternatives rejected

- A separate open of each camera after the close of the session: it adds a stream start on each camera.
- The product source in a probe child, as T-CAP-77: it does not run the path of the slider and of "Auto".
- A third row for the restore: the close and phase G already report `camera-not-restored`.

## Open work

[open-work.md](../open-work.md)

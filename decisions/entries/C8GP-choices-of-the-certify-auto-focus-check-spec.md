# C8GP — Choices of the spec of the certify auto focus check

**Status:** proposed, 2026-12-09 (agent; design lane of [ADR-4E3A](4E3A-decisions-of-the-user-of-2026-12-09-q1404-to-q1461.md) rules 4 and 5; fix rounds 1 to 3 after the design reviews).

## Decision

The user decided the purpose, the result rule ([ADR-GXE9](GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md)
rule 7; ADR-4E3A rules 4, 5), the place, the restore at once, the stop rule, the notice, the stop of the run and
the gate ([ADR-YTK3](YTK3-decisions-of-the-user-on-the-certify-auto-focus-check-q1468-to-q1471.md)). This entry
holds the other choices. [`specs/certify.md`](../../specs/certify.md) 5.4.1 marks item n as [C8GP n].

1. Two checks use one write: `<label>:auto-off:af` and `<label>:control:autofocus`.
   `auto-off:af` takes its result from this write.
2. Neither check is in a group of 3.4 or in a gate of 11.3.
3. The step runs after the take and clock rows. `live-at-close` keeps its window; a camera that leaves during the
   step of another camera gets its row on its own `live-at-close`, and the stop rule does not count it.
4. On a backend whose source takes no focus write (Linux and macOS today) the plan has no row (C 5.8 rule 1).
5. A write needs: state `ready` or `too_slow`, focus present and settable, `auto_supported` true and no fixed
   range, focus `auto: true` now and in the first "before" values of the run. Else `not-run` with a reason;
   `focus-before-unknown` when that "before" value is `null`.
6. A failed check of another kind does not stop the step.
7. Steps: measure A; a status read 2.2 s later gives `v` (`no-focus-value` when null); the write `focus: v` (the
   product puts it on the grid); settle 30 frames; measure B; `focus: "auto"` after each answered write, also with
   a stale `auto: true`; settle 60 frames; measure C. The measure of T-CAP-77 over 30 frames.
8. Certify waits for each apply at most 35 s (the product gives up at 30 s) and does not cancel it. No limit cuts
   step 5. Five frame waits, 2.2 s and two applies: 97.2 s; the session limit adds 120 s for each camera.
9. `focus_read_true`: B at least 0.8 of A; `null` when C is null or below 0.8 of A.
10. No setup; `too-dark`, `too-bright`, `too-little-detail` (below 100) before the write.
11. The numbers and the two limits in `details.limits`.
12. The safety text; no restore record in a certify run (code fact).
13. The notice `camera-focus-off` and its text. No notice only with a fact about focus after the last write: the
    status of step 5 with `auto: true`, or a close dict with `focus_auto` true (not `restore_ok`).
14. The stop rule cites ADR-JHK0 rule 8 as an analogy only.
15. The table of the state after each end. 16. About 11 s for each camera with a write. 17. The `risks` sentence.
18. The record of checked models does not read either check.
19. The window of rule 2 of ADR-YTK3: the write comes after the answer `True` to `begin` of `auto-off:af`; the
    fact `("focus", (label, "written" | "on"))`. While a label has `"written"` and no `"on"`, the caller holds a
    stop as after `closing` and answers `begin` `False`; such a label counts as running for phase G.
20. A failed check of the step does not block (11.3). An `open-failed` or a `timed-out` does not fail no-hang.
21. A time-out of `full` in the window waits as a cancel does. A Ctrl-C with no handler cannot wait.
22. `FOCUS_RESTORE_LIMIT_S` is 21 s from the cause (a write in its apply or steps 3 and 4, then step 5).
23. After a refused `begin` and step 5 the session goes to the close (N3); the end is clean. `"on"` after the
    close needs `t_close_ms`, `restore_ok` not null and `focus_auto` true.
24. After `open-failed` or `timed-out` in step 2 or 5: `camera-not-restored` unless the close dict gives
    `restore_ok` and `focus_auto` true.

## Reason

- Item 1: a failed write and a blur are two tests (3.3).
- Item 3: B1 must not blame a focus check that wrote nothing.
- Item 5: with `auto_supported` not true the product makes no call for `"auto"` (`camera_loop.py`, the live change
  of "auto"), so step 5 could not restore.
- Item 7: auto focus moves the lens (ADR-01TC). A status after a write error can be older than the write.
- Item 8: the control thread makes a read (up to 5 s) and a set (up to 5 s) one after the other, so a short wait
  gives a false `timed-out`. A cancel of the apply leaves an untested state.
- Item 9: a C far from A shows a hunting lens or a moved scene.
- Item 12: `_session_child` of `run.py` gives no `restore_store`.
- Item 19: `begin` is already an answered question with the label, so a stop before its answer means no write.
  A refused `begin` leaves nothing in `pending`, so the window must count as running. Three rounds showed that an
  answered event with polls is too complex.
- Item 20: they are not in `HANG_REASONS` (`catalog.py`).
- Items 21, 22: camera safety. A kill in the window can leave auto focus off. The user named only a cancel and
  "about 10 s" (Q1469); both items are questions for the user.
- Item 23: the close restores each control; a kill restores none. Media Foundation refreshes `focus_auto` only
  after a finished set, so a dict after a hang is stale.
- Item 24: the camera is in `left`, so `late_codes` skips it, and `restore_ok` can be missing.

## Points for the audit of Q1460 (ADR-4E3A rule 8)

- A camera with no auto focus gets two `not-run` rows. C 5.8 rule 1 asks for no row, but the plan cannot know the
  focus before the open, and `total` must be exact (ADR-ZP56).
- `control:autofocus` passes when it measured (Q1422); C 5.1 has `record-only` for that.
- C 5.6 item 5: "the check puts back each thing that it changed". A kill of the tree, a hang or a failed restore
  can leave auto focus off; the notice tells the person.
- `focus_read_true` beside its inputs breaks C 5.8 rule 6 (the user asked for it).

## Alternatives rejected

- A separate open for the step: a stream start on each camera.
- The product source in a probe child: not the path of the slider and of "Auto".
- A third row for the restore: phase G and the notice report it.

## Open work

[open-work.md](../open-work.md)

# C8GP — Choices of the spec of the certify auto focus check

**Status:** proposed, 2026-12-09 (agent; design lane of [ADR-4E3A](4E3A-decisions-of-the-user-of-2026-12-09-q1404-to-q1461.md) rules 4 and 5; fix round 1 after the design review).

## Decision

The user decided the purpose, the result rule ([ADR-GXE9](GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md)
rule 7; ADR-4E3A rules 4, 5), the place, the restore at once, the stop rule, the notice, the stop of the run and
the gate ([ADR-YTK3](YTK3-decisions-of-the-user-on-the-certify-auto-focus-check-q1468-to-q1471.md)). This entry
holds the other choices. [`specs/certify.md`](../../specs/certify.md) 5.4.1 marks item n as [C8GP n].

1. Two checks use one write: `<label>:auto-off:af` and `<label>:control:autofocus` (the name of Q624d comes back).
   `auto-off:af` takes its result from this write, not from `af_off_ok`.
2. Neither check is in a group of 3.4 or in a gate of 11.3.
3. The step runs after the take and clock rows. `live-at-close` keeps its window; a camera that leaves during the
   step of another camera gets its row on its own `live-at-close`, and the stop rule does not count it.
4. On a backend whose source takes no focus write (Linux and macOS today) the plan has no row (C 5.8 rule 1).
5. A write needs: state `ready` or `too_slow`, focus present and settable, `auto_supported` true and no fixed
   range, focus `auto: true` now and in the first "before" values of the run. Else `not-run` with a reason.
6. A failed check of another kind does not stop the step.
7. Steps: measure A; a status read 2.2 s later gives `v` (`no-focus-value` when null); the write `focus: v` (the
   product puts it on the grid); settle 30 frames; measure B; `focus: "auto"` after each answered write, also with
   a stale `auto: true`; settle 60 frames; measure C. The measure of T-CAP-77 over 30 frames.
8. Certify waits for each apply at most 35 s (the product gives up at 30 s) and does not cancel it. No limit cuts
   step 5. At most 100 s for one camera.
9. `focus_read_true`: B at least 0.8 of A; `null` when C is null or below 0.8 of A.
10. No setup; `too-dark`, `too-bright`, `too-little-detail` (below 100) before the write.
11. The numbers and the two limits in `details.limits`.
12. The safety text; no restore record in a certify run (code fact).
13. The notice `camera-focus-off` and its text.
14. The stop rule cites ADR-JHK0 rule 8 as an analogy only. The later phases make no focus write, so they do not
    skip a camera with focus off.
15. The table of the state after each end.
16. About 11 s for each camera with a write.
17. The `risks` sentence and the consent text.
18. The record of checked models does not read either check.
19. The defer of a stop in steps 2 to 5 (rule 2 of ADR-YTK3): at most 11 s from the stop; steps 3 and 4 are
    skipped; step 6 does not run.

## Reason

- Item 1: a failed write and a blur are two tests (3.3). GXE9 says that the certify lane must change
  `auto-off:af`.
- Item 3: B1 must not put a fault of another camera on a focus check that wrote nothing.
- Item 5: with `auto_supported` not true the product makes no call for `"auto"` (`camera_loop.py`, the live change
  of "auto"), so step 5 could not restore. The "before" read keeps the rule of Q1423 for a camera that a person
  changed during the run.
- Item 7: auto focus moves the lens (ADR-01TC). A status after a write error can be older than the write.
- Item 8: the control thread makes a read (up to 5 s) and a set (up to 5 s) one after the other, so a short wait
  gives a false `timed-out`. A cancel of the apply would leave the group in a state that no test covers.
- Item 9: a measure C far from A shows a hunting lens or a moved scene; the flag would then be a guess.
- Item 12: `_session_child` of `run.py` gives no `restore_store`.
- Item 19: two bounded calls of 5 s and 1 s, near the "about 10 s" of the user.

## Points for the audit of Q1460 (ADR-4E3A rule 8)

- A camera with no auto focus gets two `not-run` rows. C 5.8 rule 1 asks for no row, but the plan cannot know the
  focus before the open, and `total` must be exact (ADR-ZP56).
- `control:autofocus` "passes when it measured" (Q1422) and cannot fail on a blur. C 5.1 has `record-only` for a
  check that only records facts.
- C 5.6 item 5: "the check puts back each thing that it changed". A kill of the tree, a hang or a failed restore
  can leave auto focus off; the notice tells the person.
- `focus_read_true` beside its inputs breaks C 5.8 rule 6 (the user asked for it).

## Alternatives rejected

- A separate open for the step: a stream start on each camera.
- The product source in a probe child: not the path of the slider and of "Auto".
- A third row for the restore: phase G and the notice report it.

## Open work

[open-work.md](../open-work.md)

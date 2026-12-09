# YTK3 — Decisions of the user on the certify auto focus check, Q1468 to Q1471

**Status:** absorbed into [`specs/certify.md#541-the-auto-focus-step-u-q1419-q1421-to-q1423-q1468-to-q1471-p`](../../specs/certify.md#541-the-auto-focus-step-u-q1419-q1421-to-q1423-q1468-to-q1471-p), [`specs/certify.md#93-cancel-and-time-limits-a`](../../specs/certify.md#93-cancel-and-time-limits-a), [`specs/certify.md#113-how-the-product-uses-it-u`](../../specs/certify.md#113-how-the-product-uses-it-u), [`specs/windows-capture.md#1153-focus-at-the-close`](../../specs/windows-capture.md#1153-focus-at-the-close), 2026-12-09 (commit to dom/certify-focus; was accepted, 2026-12-09 (user, "Otherwise yes to Q1464-Q1474")).

## Decision

The supervisor asked Q1464 to Q1474 on 2026-12-09. Each question was worded so that "yes" accepts its
recommendation. The answer of the user, word for word: "Otherwise yes to Q1464-Q1474". This entry records Q1468 to
Q1471, the questions on the certify auto focus check of
[ADR-4E3A](4E3A-decisions-of-the-user-of-2026-12-09-q1404-to-q1461.md) rules 4 and 5.

The rules:

1. **Q1468.** When a broken run leaves auto focus off, a clear notice is enough for now: "auto focus is still off;
   press Auto in the Focus row, or replug". A restore record on disk for a certify run is later work, with the
   record of Q608.
2. **Q1469.** A cancel or Ctrl-C in the window while auto focus is off first switches auto focus on again (at most
   about 10 s), and only then stops. The close of a camera group already works this way. This is in tension with
   C 2.4 of the skellycertify contract, "stop at once".
3. **Q1470.** A blur never blocks a model. A hang at the focus write fails the no-hang gate of the model. The rule
   "a failed gain or focus does not block" stays true for a failed check.
4. **Q1471.** The check runs in the open session at the end of the `full` run, with no extra camera open. It
   restores auto focus at once after the measurement. After a fault or a failed restore on one camera, no later
   camera gets a focus write.

## Reason

These are the answers of the user.

## Consequences

- The choices of the design lane stay in [ADR-C8GP](C8GP-choices-of-the-certify-auto-focus-check-spec.md)
  (proposed), for example the limit of 11 s for rule 2 and the `not-run` rows for a camera with no auto focus.

## Open work

[open-work.md](../open-work.md)

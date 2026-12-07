# 5Q8B — Decision of the user: the full run before a push covers Q841, Q1217

**Status:** accepted, 2026-12-07 (user, Q1217 of 2026-12-07; commit to dom/native-jpeg).

## Decision

Q1217, the question that the user saw, word for word:

> **Tests that no CI job runs**: An earlier rule of yours (Q841) says each merge runs the tests that no CI job
> runs. The new speed rules say there is one full run before a push, not one after each merge. Does the one full
> run before the push now satisfy Q841?

The recommendation with it, word for word: "Yes. The full run includes those tests, and every merge is covered by
it before anything is pushed."

The answer of the user, his word, 2026-12-07: "yes". "Yes" accepts the recommendation.

The rule: the one full run before a push
([ADR-S1RR](S1RR-decisions-of-the-user-on-the-speed-rules-q1213-to-q1216.md), rule 1) includes the tests that no CI
job runs on a push. It satisfies the last sentence of item 5 (Q841) of
[ADR-GZS7](GZS7-decisions-of-the-user-on-the-capture-timings-build-and-the-merge-order.md). A merge does not run
those tests by itself. The other rules of ADR-GZS7 do not change.

## Reason

The user decided. The housekeeping lane of 2026-12-07 found that the two rules did not agree.

## Open work

[open-work.md](../open-work.md)

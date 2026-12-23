# 2XFK — Decisions of the user on Q1686 to Q1693

**Status:** accepted, 2026-12-23 (user, "yes" to each question, relayed by the supervisor). Items 4 to 6 have no absorb document: they hold only for
the batch of fixes on `dom/fix-batch`, and they end with its merge. Each other item is in a spec or is done.

## Decision

The supervisor worded each question so that "yes" accepts its recommendation. This entry gives the recommendations as the
supervisor gave them to the lane, not the questions word for word.

1. **Q1686.** SkellyCam repairs a stuck camera from its saved settings. It saves the original settings to disk during a
   check and restores them at the next use of that camera. This accepts
   [ADR-3SRH](3SRH-a-restore-record-on-disk-for-a-certify-run.md), and it changes the answer to Q1468
   ([ADR-YTK3](YTK3-decisions-of-the-user-on-the-certify-auto-focus-check-q1468-to-q1471.md) rule 1: a notice was
   enough for now).
2. **Q1687.** A close of the app during a check gives no report of that check. It was built this way. This accepts the
   first consequence of [ADR-T66A](T66A-choices-of-the-quick-close-of-the-app-during-a-check.md).
3. **Q1693.** A start check with a row `cameras-busy` does not count as done, and the app asks again at its next start.
   This is an exception to `freemocap ADR-KW7P`. It accepts the last sentence of item 8 of ADR-T66A.
4. **Q1689.** All coming fixes go on the branch `dom/fix-batch`, with one commit for each fix.
5. **Q1690.** A large change is more than about 100 lines of app code, or any change to how SkellyCam opens or closes cameras
   or saves recordings. A large change runs its own tests. A small fix runs no test until the full pass at the end.
6. **Q1691.** One code review of the whole batch comes at the end. A large change gets its own review.
7. **Q1688 and Q1692.** Done: the merge of the quick close into `dom/native-jpeg-next` (90a623e26), and the
   clean-up of the duplicate files of the main folder.

The other items of ADR-T66A stay proposed.

## Reason

The reason of item 1 is in ADR-3SRH. The reason of item 3: no camera was checked in such a start check.

## Consequences

- Item 5 is an exception to the table "When to run" of [`AGENTS.md`](../../AGENTS.md#when-to-run) for the batch.

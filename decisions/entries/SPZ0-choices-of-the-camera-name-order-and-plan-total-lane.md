# SPZ0 — Choices of the camera-name order and plan total lane

**Status:** proposed, 2026-12-09 (agent; waits for the user).

## Decision

The lane builds Q1428 and Q1429
([ADR-ZP56](ZP56-decisions-of-the-user-on-the-camera-name-order-and-the-exact-plan-total-q1428-to-q1430.md)) in
[`specs/certify.md`](../../specs/certify.md) 3.6.1, 3.6.2, 3.7, 9.1, 9.4 and 10.8. The contract is
`report-format.md` at commit `48b553a` of skellycertify. An agent made these choices. Each one waits for the user.

1. **The pin.** The pin moves from `2874c9c` to `48b553a`. Between them the contract changes only the schema ids to
   1.11.0 and the row of skellytracker in section 9.
2. **A quick run with no camera to check is not changed.** Its plan keeps `total` 0, and the run still writes
   `detect` and, on Windows, `system:quick-sync` and `system:camera-links` (question 2 of
   [ADR-X8XE](X8XE-choices-of-the-certify-review-fixes-and-format-1-6-0.md); Q879, "also with no camera"). C 2.6
   asks for the exact count, and C 2.7 says that such a run "checks nothing". The two earlier owner answers and
   the contract disagree here, and a change removes rows from a report. So this waits for the owner (9.1).
3. **Only `session:exit` changes.** The plan no longer counts it. A run with a camera, or a full run, has a
   `total` equal to its count of rows.
4. **`done`.** The progress no longer counts the end of the session child as one check. It does not count a
   `session:exit` row. Thus `done` equals `total` at the end, also after a hang at the exit.
5. **The word `Mac`.** The list of personal-device words gets `Mac`, an example word of rule 16. It gives
   `Mac built-in camera`. A text with `Mac` as a whole word (`Anna's Mac`) is never copied.
6. **A text that cannot be read or that the filter empties.** Rule 16 gives no name for it. skellycam keeps
   `Camera vvvv:pppp`, the form of source 5.
7. **The stricter rules of 9.4.** They stay, because each one gives less text and none contradicts rule 16: the
   possessive head, the serial, the refusals of steps 2, 8, 9 and 10, and the longer word list.
8. **The OpenCV block.** It still tests the name of its detection for a personal-device word (10.8, Q1076), now
   after the list. The native path still never reads the display name of the OS. Rule 16 names only the product
   text as the source of a personal-device word, so the native path needs no display name.
9. **The tests.** T-CERT-94, T-CERT-216, T-CERT-01, T-CERT-91, T-CERT-103 and the refused-run `done` test
   change with the rules. The new T-CERT-264 compares the plan with a clean run at both levels with 0, 1 and 4 fake
   cameras. Its quick case with 0 cameras asserts the difference of item 2.

## Reason

Item 2: a first build that dropped those rows broke 11 tests of Q879 and of a refused run. That is a change of
earlier owner answers and of what a person sees in a report, so the lane asks first. Item 3 is the exact rule
of Q1429 for each run with a camera. Items 5 to 8: each keeps or adds privacy, and none adds text to a report.

## Alternatives rejected

- `total` 1 or 3 for a quick run with no camera to check: the app would then ask the person to run a quick check
  that checks no camera.
- Test the display name in the native path for a personal-device word: rule 16 does not ask for it, and 9.4 does
  not read the display name there.

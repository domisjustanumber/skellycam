# 7KYE — Decisions of the user on a cancel and an interrupt in the H.264 rows, and on their time (Q1670 to Q1675)

**Status:** accepted, 2026-12-22 (user, Q1670 to Q1675, in three rounds of questions of the supervisor; the user
answered "yes to all" to rounds 1 and 2 and "yes to all, go ahead" to round 3; each question was written so that
"yes" accepts its recommended answer).

## Decision

The questions and the recommended answers, word for word.

1. **Q1670, a cancel during the H.264 rows.** "Cancel during the H.264 rows: the H.264 rows are the last rows of a
   full run and can take up to 180 s. By then every camera check has ended, the cameras are restored, and the gate
   verdicts and the summary are computed. Under your Q1702 rule, a cancel there still writes no record, so each model
   stays unchecked and the pop-up comes again. Should a cancel that comes only during the H.264 rows be an exception
   to Q1702: the H.264 rows that did not finish are `cancelled`, and the record of checked models is written as for a
   run that was not cancelled? An abandon (the app or the caller closes) would keep the Q1702 rule." Answer: "Yes.
   Q1702 protects against counting a camera check that the person cut short; here no camera check was cut short.
   Without the exception, the new rows make the pop-up more likely to return."
2. **Q1671, the time of the H.264 rows.** "Time of the H.264 rows: full certify grows by 103 to 110 s on this machine
   and by at most 180 s on any machine. Quick does not change. Do you accept that as built? The alternative is to cut
   about 20 s (three search windows in place of four, and a decode ladder up to 8 streams, not 16), which loses the
   software-decode and Quick Sync numbers above 8 streams." Answer: "Yes, accept it. The rows run after the cameras,
   cannot spoil a camera result, and the 16-stream numbers are the ones that show the limits you asked about."
3. **Q1672, an interrupt after the camera restore.** "Interrupt after the camera restore: when an API caller's
   progress function raises an interrupt during the H.264 rows, the run today marks every camera of the run as never
   to be opened again, although the cameras were already re-checked and restored. The command line is not affected;
   it cancels and does not raise. Should the run not mark the cameras when the interrupt comes after the restore
   step?" Answer: "Yes. The mark exists for cameras left in an unknown state, and here their state is known. It is a
   small change with one test, and it is camera-safety code, so it gets a design review before the build."
4. **Q1673, the red `T-PRV-74` test.** "The red `T-PRV-74` test: its fix is already on `dom/live-view-fixes`. Should
   it stay there and reach `dom/native-jpeg` with that branch, with no lane of its own?" Answer: "Yes, if
   `dom/live-view-fixes` merges soon. If that branch is days away, a small lane that only regenerates the fixture on
   `dom/native-jpeg` is better, because a red "Tests" workflow stops each later push. I do not know how close that
   branch is to its merge; you do."
5. **Q1674, the Quick Sync JPEG rows on Linux.** "The Quick Sync JPEG rows on Linux: the existing rows
   `system:quick-sync` and `system:quick-sync-rate:...` open `mjpeg_qsv` on every system, before the cameras. On Linux
   that goes through libva with no check of the VA driver, the same path the codec lane now guards. Should a small
   lane make these rows use the same VA driver rule, with `not-run` `va-driver-not-known` when it does not hold?"
   Answer: "Yes, as its own lane on top of `dom/native-jpeg-next`. The risk is the same and these rows run before the
   cameras, which is the worse place." This is not built yet: another lane builds it.
6. **Q1675, the report after a cancel in the H.264 rows.** "What the report says after a cancel in the H.264 rows:
   with Q1670, the record is written. Should the report still say the truth about the cancel: the unfinished H.264
   rows are `not-run` `cancelled`, and `cancelled` stays in the reasons of the report, so the screen can show that
   the person stopped the run early, while the camera verdicts and the summary stand?" Answer: "Yes. Only the record
   rule changes. A report that hid the cancel would look like a complete run with missing codec rows."
7. **An assumption that the user confirmed** with "yes to all, go ahead": "An interrupt under Q1672 still gives no
   report and no record, because the run ends by a raise. Only the camera marking changes."

Item 1 changes item 1 of
[ADR-F915](F915-decisions-of-the-user-on-a-cancelled-check-the-skellyspecs-pin-and-t-cert-86.md) (Q1702) only for a
cancel that comes during the H.264 rows. Items 1 and 2 replace the record rule of item 9 and make the time of item 12
of [ADR-G01A](G01A-choices-of-the-h264-codec-checks.md) a decision of the user. The design of items 1, 3 and 6 is in
[ADR-HP1T](HP1T-choices-of-the-design-of-a-cancel-and-an-interrupt-in-the-h264-rows.md).

## Reason

The reasons of the user are the answers above.

## Consequences

- `specs/certify.md` 2.4, 2.5, 3.6.2, 9.3.1 and the tests T-CERT-563 and T-CERT-566 to T-CERT-574 change.

## Open work

See [open-work.md](../open-work.md).

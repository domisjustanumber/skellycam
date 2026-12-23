# AF6J — Decisions of the user on Q1680 to Q1685, and the start limit of the phase G child

**Status:** absorbed into
[`specs/certify.md#24-package-options-a`](../../specs/certify.md#24-package-options-a),
[`specs/certify.md#25-checked-camera-models-and-the-local-record-u-a`](../../specs/certify.md#25-checked-camera-models-and-the-local-record-u-a),
[`specs/certify.md#362-the-check-catalogue-for-each-level`](../../specs/certify.md#362-the-check-catalogue-for-each-level),
[`specs/certify.md#83-phase-g-re-check-u-a`](../../specs/certify.md#83-phase-g-re-check-u-a),
[`specs/certify.md#93-cancel-and-time-limits-a`](../../specs/certify.md#93-cancel-and-time-limits-a),
[`specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4`](../../specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4),
[`specs/certify.md#17-test-list-of-the-certify-code`](../../specs/certify.md#17-test-list-of-the-certify-code),
[`specs/certify.md#226-build-2-the-pop-up-the-gate-and-not-now-u-q1579-q1580-q1628-q1629-q1637-to-q1642-p`](../../specs/certify.md#226-build-2-the-pop-up-the-gate-and-not-now-u-q1579-q1580-q1628-q1629-q1637-to-q1642-p),
[`specs/certify.md#231-not-built`](../../specs/certify.md#231-not-built),
2026-12-23 (commit to dom/recheck-ready-after-load; was accepted, 2026-12-23 (user: "Yes to all six" to Q1680 to
Q1685, asked again on that day; "Build the fix" to the proposal of item 7)).

## Decision

The questions and the recommended answers, word for word. The user accepted each recommended answer.

1. **Q1680, "Cancelling while the cameras are being restored."** "This cancel used to get lost, and the models were
   still recorded as checked. Now nothing is recorded and the report says `cancelled`, so the unchecked-cameras pop-up
   comes back. Keep that?" Answer: "Yes. It is your Q1702 rule, applied to a gap the code had missed."
2. **Q1681, "The backend dies during the H.264 rows."** "Certify then marks every camera of the selected models as
   "never open again", even though they were already restored. Leave it?" Answer: "Yes. The mark is only held in the
   memory of the backend that died, so a restarted one doesn't see it."
3. **Q1682, "The app's own camera hold."** "If the check crashes or is interrupted at any point, the app blocks every
   camera it was checking until you replug it or restart the app. This happens even after the cameras were safely
   restored. Leave it?" Answer: "Yes. It should be rare, and a wrong block costs one replug or restart."
4. **Q1683, "Can a cancelled run count towards sign-off?"** "A cancel during the H.264 rows still records the cameras
   as checked. Sign-off isn't built yet, and the spec already says it must refuse such a run unless you decide
   otherwise. Leave the decision until then?" Answer: "Yes. Nothing reads it today."
5. **Q1684, "The one-off `T-CERT-251` failure."** "You were told no logs were kept, but GitHub still has them. The test
   cancels a check and expects certify to re-open the camera to restore its settings. In the failed run, certify
   finished normally and never did that re-open. Should I investigate now instead of waiting for a second failure?"
   Answer: "Yes, as a small task. It may be harmless: certify skips the re-open if no setting was changed yet, or if
   the cameras already closed cleanly. The log doesn't show which, and the other possibility is a camera left with the
   wrong settings. I'd include `T-CERT-370`, which failed once on Windows on the H.264 branch and looks like a test
   timing problem."
6. **Q1685, "Quick Sync speed rows on Linux."** "Certify now skips these rows when it can't tell which video driver
   would load, because the wrong one could open a camera. Two choices were made for you: The guard applies only if the
   installed PyAV includes the Quick Sync JPEG encoder, so macOS doesn't change. The driver check runs just before
   these rows, separately from the H.264 one. Accept both?" Answer: "Yes. Neither has been confirmed on a real Linux or
   macOS machine yet." This accepts
   [ADR-5S2D](5S2D-choices-of-the-va-driver-rule-for-the-quick-sync-rate-rows.md).
7. **The fix that the work of item 5 gave.** The proposal: ""Ready" signal: send it only when loading is done, just
   before the camera is opened. Time limit: give startup its own limit of 15 seconds, then the full 5 seconds for the
   camera. A normal cancel takes the same time as now; on a very slow PC it could take up to 15 seconds longer per
   camera. Tests: add one for a slow helper start, and make T-CERT-370 wait until the detection has started. No check
   gets looser." Answer: "Build the fix".

Item 1 accepts item 3 of
[ADR-HP1T](HP1T-choices-of-the-design-of-a-cancel-and-an-interrupt-in-the-h264-rows.md). The other items of that entry
stay proposed. The design of item 7 is in `specs/certify.md` 9.3.1 rule 7, and the choices of the agent are in
[ADR-NN2K](NN2K-choices-of-the-start-limit-of-the-phase-g-child.md).

## Reason

The reasons of items 1 to 6 are the answers above. Item 7: the phase G child sent `ready` before it loaded its modules,
and the limit of 5 s started at the start of the child. On a slow machine the limit ended in the loading. The caller
then gave `replug` ("wedged, please replug") for a camera that the child had never opened.

## Evidence

- `T-CERT-251` with fake cameras, `ctrl_c_child.py` case `phase-g`, on the development machine at 64330522f: 1 of 12
  runs failed with 8 runs at a time on two cores, and 0 of 14 runs failed with 4 runs at a time on four cores. The
  script that started the runs is not in the repository; T-CERT-579 repeats the fault each time. The CI run that
  failed kept no report, so the same cause there is likely, not verified [NV].
- `T-CERT-370`: with a stall of 0.5 s before the stand-in detection names its child, 12 of 12 cases failed with the
  message of the CI run. The stop came after a fixed 0.2 s. The product was correct.

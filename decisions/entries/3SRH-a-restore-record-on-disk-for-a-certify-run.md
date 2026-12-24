# 3SRH — A restore record on disk for a certify run

**Status:** absorbed into
[`specs/certify.md#95-cleanup-a`](../../specs/certify.md#95-cleanup-a),
[`specs/certify.md#541-the-auto-focus-step-u-q1419-q1421-to-q1423-q1468-to-q1471-p`](../../specs/certify.md#541-the-auto-focus-step-u-q1419-q1421-to-q1423-q1468-to-q1471-p),
[`specs/unix-capture.md#471-the-restore-record-on-disk-u-q608`](../../specs/unix-capture.md#471-the-restore-record-on-disk-u-q608),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user, Q1686 of
[ADR-2XFK](2XFK-decisions-of-the-user-on-q1686-to-q1693.md))). The choices of the agent are in
[ADR-WZB7](WZB7-choices-of-the-restore-record-of-a-certify-run.md).

## Decision

**A certify run keeps the restore record of its session cameras on disk**, as the server of the app does
(`specs/unix-capture.md` 4.7.1). `run.py` gives the folder `checks_path.parent / FOLDER_NAME` to the session
child, which gives it to `CameraGroupManager` as `restore_store`. It never uses `default_folder()`: a run with fakes has
its own `checks_path`, so it never writes into the real data. The next open of the camera in SkellyCam or FreeMoCap
then restores the controls.

This changes the answer of the user to Q1468
([ADR-YTK3](YTK3-decisions-of-the-user-on-the-certify-auto-focus-check-q1468-to-q1471.md)): a notice was enough for now.

## Reason

By [ADR-DH4A](DH4A-a-close-of-the-app-kills-the-check-at-once.md) a close of the app gives no notice, because nobody waits
for the run. A camera process that hangs, or that an installer update kills in its restore, then leaves a changed
control, and nothing repaired it.

## Consequences

- The probe child of the OpenCV block does not write the record: its cameras keep the loss.
- An entry that the app left before the check now decides the "before" values of the check, and the check restores it.

## Evidence

T-CERT-598 with the change of the product removed: no entry is on disk after the kill of the camera process, and a
check of a camera that the app left at manual exposure -7 leaves it at -7. With the change, the camera is back at auto exposure
in both cases. Fakes only; no real camera ran it [NV].

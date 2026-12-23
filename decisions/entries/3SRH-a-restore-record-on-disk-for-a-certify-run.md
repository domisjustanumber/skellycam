# 3SRH — A restore record on disk for a certify run

**Status:** proposed, 2026-12-23 (agent; it waits for the answer of the user to Q1686). Nothing is built.

## Decision

**A certify run keeps the restore record of its session cameras on disk**, as the server of the app does
(`specs/unix-capture.md` 4.7.1). `_ChildSession` gives the folder `checks_path.parent / FOLDER_NAME` to the session
child, which gives it to `CameraGroupManager` as `restore_store`. It never uses `default_folder()`: a run with fakes has
its own `checks_path`, so it never writes into the real data. The next open of the camera in SkellyCam or FreeMoCap then
restores the controls.

This changes the answer of the user to Q1468
([ADR-YTK3](YTK3-decisions-of-the-user-on-the-certify-auto-focus-check-q1468-to-q1471.md)): a notice was enough for now.

## Reason

By [ADR-DH4A](DH4A-a-close-of-the-app-kills-the-check-at-once.md) a close of the app gives no notice, because nobody waits
for the run. A camera process that hangs, or that an installer update kills in its restore, then leaves a changed
control, and nothing repairs it.

## Consequences

- Phase G restores a camera outside the record. The entry on disk stays, and the next open drops it, because the values of
  the camera do not match it (4.7).
- Its test, not written: T-CERT-598. A test kills a camera process of a run with fakes after a control change, before its
  close. An open of the same camera by the manager of the app then restores the control, and the file of the record goes.
- The probe child of the OpenCV block does not write the record: its cameras keep the loss.

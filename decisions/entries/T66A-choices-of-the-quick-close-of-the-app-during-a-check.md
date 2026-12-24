# T66A — Choices of the quick close of the app during a check

**Status:** absorbed into
[`specs/certify.md#932-the-close-of-the-app-during-a-check-u-adr-dh4a`](../../specs/certify.md#932-the-close-of-the-app-during-a-check-u-adr-dh4a),
[`specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4`](../../specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4),
[`specs/certify.md#95-cleanup-a`](../../specs/certify.md#95-cleanup-a),
[`specs/certify.md#225-build-1-the-live-view-the-lock-and-the-records-p`](../../specs/certify.md#225-build-1-the-live-view-the-lock-and-the-records-p),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user, Q1694, Q1695 and Q1699 of
[ADR-WK9X](WK9X-decisions-of-the-user-on-q1694-to-q1699.md))). It is the design of [ADR-DH4A](DH4A-a-close-of-the-app-kills-the-check-at-once.md). The
parts marked [2XFK] were accepted before ([ADR-2XFK](2XFK-decisions-of-the-user-on-q1686-to-q1693.md)).

## Decision

The rules are in `specs/certify.md` 9.3.2. These are the choices of the agent:

1. **The readings of the words of the user.** They name only a close of the app. A restart needs the cameras free in a few
   seconds too. A death of the backend follows the same rule as a close. A cancel by the person in the running app
   does not change: it waits for the restore.
2. **In the part of skellycam only the main process of the check is killed, never the tree.** In each other part the
   tree is killed. The wait for the killed process is at most 1 s (`KILL_JOIN_SECONDS`), also when it does not die. A
   main process that crashed before the close keeps its crash record.
3. **The session child sets the kill flag and ends at once.** It closes no camera. Each camera process restores its
   camera in its own close, and it reads the stop just before its open. No flag of the close has a lock.
4. **A death of the backend:** the main process ends at once in the part of skellycam. In each other part the grace of
   5 s stays, because no camera waits for it.
5. **`bounded.end_with_caller(after_s)`** ends a child after the death of its caller: after 5 s for each child of
   `bounded.in_child`, 20 s for the phase G child, 14 s for the OpenCV probe child and for a camera
   process of the OpenCV source, which restores nothing. The last one lets a take that saves end first.
6. **The send of the OpenCV probe child ignores an `OSError`**, so that a broken pipe does not skip the restore.
7. **`refresh()` runs in a daemon thread**, so that no exit waits for the device list after a crash.
8. **The server deletes old work folders 60 s after its start**, and each 60 s while one is left, at most one hour. It
   takes `certify.lock` only to delete, and a run waits up to 2 s for it. A folder that changed in the last 60 s stays.
   A start check with `cameras-busy` makes no record [2XFK].
9. **`camera_close_seconds` stays as a property and is always `None`.** `POST /shutdown` of freemocap reads it. With
   `None` Electron shows no box and kills after its 10 s, as for each other close.
10. **`CAMERA_CANCEL_GRACE_SECONDS` stays.** `CheckJob.end()` uses it after a result, and a test of freemocap imports it.

## Reason

- Item 2: a kill of the tree with no wait would hit a camera process in its restore.
- Item 3: `CameraManager.close()` joins 3 s for each camera and then terminates. A session child that closes its group thus
  kills a camera process with an open of 9 s, with no restore. A process that ends hard in a read of a flag with a lock
  keeps the lock, and then the write of the flag blocks.
- Item 5: a kill of the main process does not end its children. A child that hangs in a driver never sees its
  broken pipe. The phase G and OpenCV probe children get their kill only from the caller today.
- Item 8: a camera process can still end its take in the folder, and on Linux and macOS an open file does not stop a
  delete.

## Consequences

- A close of the app during a check leaves no report of that run [2XFK].
- A camera whose process hangs at the close, or that an installer update stops in its restore, keeps a changed
  control until its next use ([ADR-3SRH](3SRH-a-restore-record-on-disk-for-a-certify-run.md)).
- In freemocap these need a change: the list `waits` in `test_a_stop_waits_for_skellycams_part_with_its_own_grace`
  (`freemocap/tests/test_full_benchmark.py`) fails, and the texts on the stop grace and on the close during the camera
  part in `current-work-plans/02-pipeline/certification.md`, the open-work item on the kill after the constant,
  `freemocap ADR-CK2N` item 2 and `freemocap ADR-D5NG` item 1 go stale. The box in `python-server.ts` and the
  field in `shutdown.py` become dead code. Its refresh loop needs item 7, its server needs item 8, and its global
  kill flag (`freemocap/__main__.py`) needs `lock=False` (item 3).

## Evidence

[`measure_app_close_during_check.py`](../scripts/measure_app_close_during_check.py) `5`, Windows 11, Python 3.13.18,
psutil 7.2.2, two fake cameras in real processes, 5 runs of each case. Seconds from the close request,
median / worst. "Design": the built code. "Cancel": the wait before this change.

| State | Design: wait of the app | Design: cameras released | Design: last process gone | Cancel: wait of the app |
|---|---|---|---|---|
| The camera processes load their code | 0.02 / 0.03 | no camera opened | 0.82 / 0.82 | 5.70 / 5.73 |
| Open of 2 s, 1 s before its end | 0.02 / 0.02 | 1.02 / 1.13 | 1.10 / 1.20 | not measured |
| Open of 9 s, 8 s before its end | 0.02 / 0.03 | 8.00 / 8.03 | 8.07 / 8.10 | 10.62 / 10.64 |
| Take | 0.02 / 0.02 | 0.03 / 0.07 | 1.11 / 1.15 | 2.58 / 2.62 |
| Auto focus step | 0.02 / 0.03 | 0.02 / 0.04 | 1.11 / 1.14 | 8.99 / 9.14 |
| Phase G (an open takes 2 s) | 0.01 / 0.06 | 1.99 / 2.00 | 2.07 / 2.08 | 2.16 / 2.20 |

In each run of the design each open camera got its restore, no process was left, and the work folder was left. In phase G only the camera of the running child is open. A mutation in which the session
child closes its group fails T-CERT-589: the camera gets no restore. Not measured: a real camera ([NV]; its restore and close take up to 1.3 s, 9.3), a camera that hangs, Linux and
macOS.

## Alternatives rejected

- **Kill the whole tree at once.** Each changed control stays changed.
- **A short cancel first, for example 2 s.** The restore does not need it: each camera process makes its own close.
- **The session child closes its group and deletes the work folder.** It ends a camera process that is still in its open,
  and nothing of it is needed for the restore.
- **`camera_close_seconds` = 1.** The box of FreeMoCap would then say "up to 1 minutes".

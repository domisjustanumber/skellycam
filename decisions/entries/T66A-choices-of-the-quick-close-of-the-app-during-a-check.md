# T66A — Choices of the quick close of the app during a check

**Status:** proposed, 2026-12-23 (agent, lane "recheck ready after load": the design of
[ADR-DH4A](DH4A-a-close-of-the-app-kills-the-check-at-once.md)).

## Decision

The rules are in `specs/certify.md` 9.3.2. These are the choices of the agent:

1. **In the part of skellycam only the main process of the check is killed, never the tree.** The session child then
   closes the cameras itself, and each close restores the controls. In each other part the tree is killed.
2. **The wait for the killed main process is at most 1 s** (`KILL_JOIN_SECONDS`).
3. **A death of the backend:** the main process ends at once in the part of skellycam. In each other part the grace of
   5 s stays, because no camera waits for it.
4. **`bounded.end_with_caller(after_s)`** ends a child after the death of its caller: at once for each child of
   `bounded.in_child`, after 20 s for the phase G child and after 14 s for the OpenCV probe child.
5. **`camera_close_seconds` stays as a property and is always `None`.** `POST /shutdown` of freemocap reads it. With
   `None` the answer has no such field, so Electron shows no box and kills after its 10 s as for each other close.
6. **`CAMERA_CANCEL_GRACE_SECONDS` stays.** `CheckJob.end()` uses it after a result, and a test of freemocap imports it.
7. **`_watch_caller` deletes the work folder** after the close of the group. A close of the app is an ordinary action,
   and the folder holds camera images. Before, only a crash of the caller left it.

## Reason

- Item 1: `CheckJob.end()` and `_end_orphan()` kill the tree after their wait today. With no wait, that kill would hit
  a camera process in its restore.
- Item 4: `Process.kill()` of the main process does not end its children. A detection child that hangs in a driver
  raises `BrokenPipeError` at its next message before it reaches its own `os._exit(1)`. The phase G and OpenCV probe
  children get their kill only from the caller today.

## Consequences

- A close of the app during a check leaves no report of that run, also not of its ended checks.
- A camera whose process hangs in a driver call at the close can keep a changed control, and nothing tells the person.
- In freemocap these need a change: the list `waits` in `test_a_stop_waits_for_skellycams_part_with_its_own_grace`
  (`freemocap/tests/test_full_benchmark.py`) fails, and the texts on the stop grace and on the close during the camera
  part in `current-work-plans/02-pipeline/certification.md`, the open-work item on the kill after the constant,
  `freemocap ADR-CK2N` item 2 and `freemocap ADR-D5NG` item 1 become false. The box in `python-server.ts` and the
  field in `shutdown.py` become dead code. `test_control_routes.py` gives its own value and still passes.

## Evidence

[`measure_app_close_during_check.py`](../scripts/measure_app_close_during_check.py) `5`, Windows 11, Python 3.13.18,
psutil 7.2.2, two fake cameras in real processes, 5 runs of each case, no real camera. Seconds from the close request,
median / worst. "Kill" kills only the main process, on the code of today. "Cancel" is the close of today.

| State | Kill: wait of the app | Kill: last camera process gone | Cancel: wait of the app |
|---|---|---|---|
| Opens (an open takes 2 s) | 0.02 / 0.02 | 3.05 / 3.07 | 5.68 / 5.71 |
| Take | 0.02 / 0.02 | 0.13 / 0.18 | 2.56 / 2.56 |
| Auto focus step | 0.02 / 0.02 | 0.12 / 0.17 | 8.87 / 8.91 |
| Phase G (an open takes 2 s) | 0.01 / 0.02 | 2.07 / 2.11 | 2.15 / 2.17 |

In each run of "kill" the open cameras got their restore and no process was left. In phase G only the camera of the
running child is open. Not measured: a real camera ([NV]; its restore and close take up to 1.3 s, 9.3), a camera that
hangs (15 s, then its own limits), Linux and macOS.

## Alternatives rejected

- **Kill the whole tree at once.** The cameras are free some milliseconds later, but each changed control stays
  changed.
- **A short cancel first, for example 2 s.** The restore does not need it: the session child makes the same close at
  the death of its caller.
- **`camera_close_seconds` = 1.** The box of FreeMoCap would then say "up to 1 minutes" for a close of some
  milliseconds.

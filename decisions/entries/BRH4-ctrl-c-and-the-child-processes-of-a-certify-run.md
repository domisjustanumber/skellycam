# BRH4 — Ctrl-C and the child processes of a certify run

**Status:** proposed, 2026-12-08 (agent of the spec lane `dom/certify-ctrlc`; the owner decided only Q1351).

## Decision

The words of the owner, 2026-12-08: "Q1351-1354 agree". Q1351 (from ADR-9H8G on `dom/certify-cli`): the Ctrl-C fix
is its own camera-safety lane, with a design review and mutation runs. It comes first: the command
`skellycam certify` merges only after this fix is merged. Both lanes can be built at the same time.

[`specs/certify.md` 9.3.1](../../specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4) states the
rules. Its tests are T-CERT-248 to T-CERT-257. The choices of the agent:

1. **Children that ignore.** The session child, the phase G child and the OpenCV probe child ignore `SIGINT` and, on
   Windows, `SIGBREAK`. The ignore is the first statement of the target, before each import of a capture library and
   each source call.
2. **The bounded children.** The detection child and the Quick Sync children of `bounded.in_child` ignore the same
   signals, through one wrapper in `bounded.py` (owner question 1).
3. **No change** for the camera processes (they ignore already) and for `git`, `wevtutil` and `ioreg` (no camera,
   own limits).
4. **The window** from the start of a child to its first statement stays open (owner question 2). A child that ends
   there has touched no camera, and its result is the fail-safe result of a child with no answer.
5. **Phase G start again.** The phase G child sends `ready` before its open. A child that ends with no `ready` is
   started again within the same limit of that camera. Thus phase G runs to its end or to its limit after a cancel.
6. **The caller.** `certify()` and `certify_plan()` never change the signal handling of the calling process. A caller
   that wants Ctrl-C as a cancel sets its own handler.
7. **No handler.** A Ctrl-C raises `KeyboardInterrupt` in the caller only; the grace stop and the heartbeat restore
   each camera; no report (as today).
8. **The server** keeps its rules. Only choice 2 changes it.
9. **Tests and mutations.** Ten tests; the console tests reuse the method of `test_second_ctrl_c.py`
   (`CREATE_NEW_CONSOLE` and `GenerateConsoleCtrlEvent`, `CTRL_BREAK_EVENT` to a process group, `os.killpg` with
   `SIGINT`). The review runs the mutations M1 to M10 of rule 12.

## Reason

A console Ctrl-C reaches each process of the console, but only the camera processes ignore it. So a cancel can show
as `crashed`, and a Ctrl-C in phase G can give a false `camera-wedged` and leave controls changed. When each child that
can hold a camera ignores the signal, the caller alone decides the stop, through the `cancel` of the contract. The
caller of a library must keep its own signal handling, and `signal.signal` works only in the main thread.

## Evidence

Code facts: `_child_entry` of `managed_worker.py` ignores `SIGINT` and `SIGBREAK`; `_session_child`,
`_recheck_child` and `_opencv_child` of `run.py`, and `in_child` of `bounded.py` do not. `_session_child` and
`_recheck_child` catch `BaseException`. recorder.md 9.1 item 3 records that the ignore stops a Ctrl-Break on Windows.

## Alternatives rejected

- Map a crash during a cancel to `cancelled` in the caller: it can hide a real wedge, and phase G could then open a
  wedged camera again.
- Close the window from the caller (an ignored `SIGINT` while a child starts, or a new process group): it changes the
  signal handling of the caller, or the start code of `multiprocessing`.

## Questions that only the owner can decide

1. **The bounded children.** Choice 2 also changes the detection child and the Quick Sync check child of the server.
   Recommendation: yes, apply it in this lane; a Ctrl-C then never ends a mode read in the middle.
2. **The window.** Recommendation: yes, accept it; a child that ends there has touched no camera, and phase G starts
   again (choice 5).

## Open work

The certify item of [open-work.md](../open-work.md).

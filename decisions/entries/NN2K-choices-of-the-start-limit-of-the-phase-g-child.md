# NN2K — Choices of the start limit of the phase G child

**Status:** absorbed into
[`specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4`](../../specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4),
[`specs/certify.md#83-phase-g-re-check-u-a`](../../specs/certify.md#83-phase-g-re-check-u-a),
[`specs/certify.md#17-test-list-of-the-certify-code`](../../specs/certify.md#17-test-list-of-the-certify-code),
[`skellycam/tests/certify/test_certify_focus_stops.py`](../../skellycam/tests/certify/test_certify_focus_stops.py),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user, Q1699 of
[ADR-WK9X](WK9X-decisions-of-the-user-on-q1694-to-q1699.md))). It is the design of item 7 of
[ADR-AF6J](AF6J-decisions-of-the-user-on-q1680-to-q1685-and-the-phase-g-start.md).

## Decision

The rules are in `specs/certify.md` 9.3.1 rules 7 and 9.2. The user decided the `ready` just before the camera opens,
the start limit of 15 s, and the full 5 s for the camera after it. These are the choices of the agent:

1. **One start limit for all the children of a camera together.** A child that ends with no `ready` does not start the
   15 s again. After a crash or a time-out the limit of 20 s also starts at `ready`.
2. **An error before `ready` gives `not-restored`.** The child touched no camera, so `replug` is false. The answer ends
   the loop, so the caller starts no second child.
3. **The pipe is read until it is empty after the kill at a limit.** A child can send a message between the last read
   and the kill. Only a `ready` there gives `replug`, because that child can have touched the camera. An answer there
   is the result.
4. **A `KeyboardInterrupt` before `ready`** waits the rest of the start limit and the whole limit of the camera. With
   only the rest of the start limit, the kill could come in the open of a child that got ready late. For the same
   reason the caller sets the new limit before it notes the `ready`.
5. **A failed send of `ready` does not stop the child.** After a second Ctrl-C the caller has closed the pipe. Before
   this change the child had sent `ready` early, and it restored the camera. The later `ready` must not lose that.
6. **The bounds in `test_certify_focus_stops.py` do not change.** They have no start limit in them, so they stay
   tighter than the new bounds of 9.3.
7. **`T-CERT-370`: the stop comes from the stand-in detection when it reads**, not from a timer. For the end of the
   budget, the clock of `run.py` jumps past the budget at that moment. The test also reads the reason of the row
   `detect` now.
8. **The exact place of `ready`** is before `media_foundation_process` (`MFStartup`) and before the source factory. The
   import of `comtypes` starts COM before `ready`. COM alone touches no camera.
9. **The sentinel is read before the pipe.** In the other order, a child that sends `ready` and ends between the two
   reads looks like a child with no `ready`, and the caller starts a second child for a camera that was touched.

## Reason

- Item 1: with a new start limit for each child, a held Ctrl-C would keep phase G running with no end.

## Alternatives rejected

- **A longer single limit, for example 20 s from the start of the child.** A wedged camera would then take 20 s, not
  5 s, and a slow start would still take time from the camera.
- **Start the limit of the camera at `ready`, with no start limit.** A child that hangs in its loading would then have
  no end.

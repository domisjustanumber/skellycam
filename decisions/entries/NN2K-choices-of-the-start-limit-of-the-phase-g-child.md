# NN2K — Choices of the start limit of the phase G child

**Status:** proposed, 2026-12-23 (agent, lane "recheck ready after load": the design of item 7 of
[ADR-AF6J](AF6J-decisions-of-the-user-on-q1680-to-q1685-and-the-phase-g-start.md)).

## Decision

The rules are in `specs/certify.md` 9.3.1 rules 7, 9.2 and 10. The user decided the later `ready` and the start limit of
15 s. These are the choices of the agent:

1. **One start limit for all the children of a camera.** A child that ends with no `ready` does not start the 15 s
   again. The limit of the camera is 5 s or 20 s from `ready`, as before.
2. **An error before `ready` gives `not-restored`.** The child touched no camera, so `replug` is false. The answer ends
   the loop, so the caller starts no second child.
3. **One more read of the pipe after the kill at the start limit.** A `ready` that came between the last read and the
   kill gives `replug`, because that child can have touched the camera.
4. **A `KeyboardInterrupt` before `ready`** waits the rest of the start limit and the whole limit of the camera. With
   only the rest of the start limit, the kill could come in the open of a child that got ready late.
5. **A failed send of `ready` does not stop the child.** After a second Ctrl-C the caller has closed the pipe. Before
   this change the child had sent `ready` early, and it restored the camera. The later `ready` must not lose that.
6. **The wait of the app is `53 + 29.5 * 8` = 289 s**, not 169 s. The bound of 9.3 grows by 15 s for each camera, and
   a kill before the bound loses the restore of a camera. FreeMoCap imports the value.
7. **The bounds in `test_certify_focus_stops.py` do not change.** They have no start limit in them, so they stay
   tighter than the new bounds of 9.3.
8. **`T-CERT-370`: the stop comes from the stand-in detection when it reads**, not from a timer. For the end of the
   budget, the clock of `run.py` jumps past the budget at that moment. The test also reads the reason of the row
   `detect` now.

## Reason

- Item 1: with a new start limit for each child, a held Ctrl-C would keep phase G running with no end.
- Item 6: the longest wait applies only when each start needs 15 s. A start takes about 2 s on the development machine.

## Consequences

- At an exit of the app during a check, the longest wait before the kill is 289 s for 8 cameras. It was 169 s.
- The text of FreeMoCap that gives 169 s (its ADR-CK2N and its certification plan) is then old.

## Alternatives rejected

- **A longer single limit, for example 20 s from the start of the child.** A wedged camera would then take 20 s, not
  5 s, and a slow start would still take time from the camera.
- **Start the limit of the camera at `ready`, with no start limit.** A child that hangs in its loading would then have
  no end.

# HP1T — Choices of the design of a cancel and an interrupt in the H.264 rows

**Status:** proposed, 2026-12-22 (agent, lane "codec rows cancel and interrupt", stage 1: the design of
[ADR-7KYE](7KYE-decisions-of-the-user-on-a-cancel-and-an-interrupt-in-the-h264-rows-q1670-to-q1675.md) items 1, 3
and 6).

## Decision

The rules are in `specs/certify.md` 2.4 (`wedged_out`), 2.5 ("A cancel and an abandon write no row"), 3.6.2 ("The
end of the camera part") and 9.3.1 rule 9. These are the choices of the agent:

1. **One point: the end of the camera part.** In `_run` of `run.py`, after phase G, the stall and close marks, the
   `usb-controller` and `codec` items, the focus notices and the cleanup rows and notices of the OpenCV block, and
   before the H.264 rows. Each fact that 2.4 reads for a run with no raise is then in the state of the run.
2. **One more read of the stop there.** When the run has no stop yet, it reads the stop of the caller. It stores that
   stop and the flag `restored` in `_RunState`.
3. **A cancel of the camera part.** A cancel that the run sees at or before that point keeps Q1702: no record, no
   H.264 row runs, and each H.264 row is `not-run` `cancelled`. This includes a cancel during phase G, which does
   not read the cancel, and a cancel after the last read of the session. It also applies to quick and to a full run
   with no H.264 row. This is no new choice on visible behaviour: it brings the code into line with item 1 of
   [ADR-F915](F915-decisions-of-the-user-on-a-cancelled-check-the-skellyspecs-pin-and-t-cert-86.md) (Q1702). Before, the run did not keep such a cancel as its stop.
4. **A cancel of the H.264 rows.** The run sees it first in the H.264 rows: `_h264` returns `cancelled`, or the run
   reads `cancelled` after a caught raise of the rows. Then the record is written as for a run with no cancel.
5. **An abandon** at any time writes no record. With a cancel and an abandon, the abandon wins (C 2.4).
6. **After a raise**, `wedged_out` gets only the cameras of a run with no raise when the run is `restored`, the
   stop stored there is none, `cancelled` or `over-budget`, and no abandon is set at the time of the add. Else it
   gets each camera of the run, as before. One function gives the set: `run()` calls
   `_held_ids(state, raised and not exempt)` at each of its two adds (`exempt`: `restored` and no abandon, read at
   each add), and `_held_ids` reads the stored
   stop in `state.stop`, so the stop part is its own rule and has no second copy.
7. **No contract request.** Report-format 2.4 forbids a store only after an abandon; 2.5 allows the own store; the
   report keeps `not-run` `cancelled` and the reason `cancelled`.
8. **The tests.** T-CERT-563 changes in place: the record is now written. T-CERT-566 to T-CERT-574 are new.
9. **A guard (choice of the supervisor).** The run writes no record when a check row that is not an H.264 row, or a
   cleanup row, has the reason `cancelled`. `_Stops` reads the flag of the caller each time; a flag that was set and
   then cleared can give no stop although a check ended `cancelled`.

## Reason

- Items 1 and 2: a cancel that came during a camera check but that the run reads only later must not pass as a
  cancel of the H.264 rows. Before the H.264 rows, the run read the cancel only to skip them, so the run had no
  stop: the rows got `prior-check-failed`, the report had no `cancelled`, and the record was written.
- Item 1: the cleanup rows of the OpenCV block join the state after phase G (`run.py`, `state.cleanup +=
  block_cleanup`). A flag set at the return of phase G would lose a `camera-wedged` row of the block at a raise.
- Item 6: the stored stop keeps the mark of each camera after a crash, a time-out or `bad-output` of the session,
  also when a raise comes before the end of `_run`. An abandon keeps its rules.

## Consequences

- In the SkellyCam app a raise of the check child also holds each camera of the selected models (`stopped_badly`
  of `start_check.py`, `_cameras_checked` of `certify_values.py`). Item 6 does not change that path.

## Alternatives rejected

- The exception for each cancel after phase G with no new read: a cancel during phase G would write the record.
- A mark rule from the stored stop only: a raise before the store would lose the mark of a crashed session.

## Open work

See [open-work.md](../open-work.md).

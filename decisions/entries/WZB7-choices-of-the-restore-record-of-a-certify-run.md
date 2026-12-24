# WZB7 — Choices of the restore record of a certify run

**Status:** absorbed into
[`specs/certify.md#83-phase-g-re-check-u-a`](../../specs/certify.md#83-phase-g-re-check-u-a),
[`specs/unix-capture.md#471-the-restore-record-on-disk-u-q608`](../../specs/unix-capture.md#471-the-restore-record-on-disk-u-q608),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user, Q1696 and Q1697 of
[ADR-WK9X](WK9X-decisions-of-the-user-on-q1694-to-q1699.md))). The decision of the user is
[ADR-3SRH](3SRH-a-restore-record-on-disk-for-a-certify-run.md).

## Decision

The rules are in `specs/certify.md` 8.3 and `specs/unix-capture.md` 4.7.1.

1. **Phase G removes the file of a camera that it found good or restored.** Its child does this while it has the camera
   open. After a failed restore, or when a control is readable only before the run or only now, the file stays.
2. **Phase G never sets a control with no known "before" value.** A manual control with no value was absent at the first
   read. A control that was in auto goes back to auto, also with no value.
3. **A valid file wins over the record in the memory of the server.** With no valid file, the record in memory stays in use.
4. **The notices stay as they are.** The camera keeps the changed control until its next use.

## Reason

- Item 1: phase G restores outside the record. An entry that stays holds the value of the check. When the person then
  sets exactly that value in another program, the next open would take it for a leftover of the check, and the close would
  replace it.
- Item 2: a manual ask with no value takes the current value, so it turns auto focus off.
- Item 3: a person checks the camera that hung in the app. When it also ends with no restore in the check, the file is
  newer than the memory of the app, and the older record would not match the camera.

## Consequences

- Item 3: a write of the file that failed leaves an older file, which then wins over the newer record in memory.

## Evidence

T-CERT-605 and T-UNX-154 fail with the code before each item. In T-UNX-154 the camera stayed at manual -10, not at
auto exposure. Fakes only [NV].

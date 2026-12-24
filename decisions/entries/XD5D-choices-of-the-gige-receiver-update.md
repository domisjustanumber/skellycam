# XD5D — Choices of the update of the GigE receiver to the newer bridge spec

**Status:** proposed, 2026-12-23 (agent). The user said on 2026-12-23 that the receiver goes ahead on
`dom/native-jpeg-next` and does not wait for the decision on one shared Rust app.

## Decision

1. `ts_source` of a frame has three bits (6 to 8), not two. The value 4 is "CSI frame start". This changes item 5 of
   [ADR-6DBD](6DBD-decisions-of-the-user-for-gige-capture.md). A source value that the spec does not know gives 0.
2. The estimated error of the clock sync is half of the median round trip plus the median residual of the fit.
3. The broker reads the PTP state of a device after each latch burst and keeps the host time of each loss of the lock.
   It never writes `PtpEnable`. The record is in the diagnostics only.
4. A source with the status `Absent` is not in the camera list.
5. The GigE source has the name `gige`, searches the exposure, and counts the delivered frames as a push source does.
6. The `start_failure` text leaves out each GigE camera: its causes and its advice are about USB.
7. The viva-genicam fork sends the packet that opens the firewall
   ([ADR-4MG4](4MG4-decision-of-the-user-on-the-release-of-the-gige-library.md)). The broker reads `GevSCSP` at the open
   and gives it to the camera process.

## Reason

- The bridge spec changed after ADR-6DBD: skellyvision ADR-4CFV added the CSI time stamp source, ADR-ZQB8 and ADR-H7JV
  added PTP and the record of the sync, ADR-8S6F keeps the channel of a missing camera, and ADR-RZB5 added the firewall
  packet.
- With two bits, a CSI time stamp read as "auto exposure on". Layout version 3 is not merged, so the third bit needs no
  new version now.
- `CaptureSource` needs each member of item 5 ([ADR-8ZPD](8ZPD-choices-of-the-camera-loop-review-lane.md)). A source
  that lacks one fails at its open.
- The firewall packet must leave from the socket that receives the stream. Only the fork holds that socket. The camera
  process has no control channel, so it cannot read `GevSCSP` itself.

## Open work

[`specs/gige-capture.md`](../../specs/gige-capture.md) 12.1 and 12.2.

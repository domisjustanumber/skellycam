# 4MG4 — Decision of the user on the release of the GigE library

**Status:** absorbed into [2. Library](../../specs/gige-capture.md#2-library), [3.6 Packet that opens the firewall](../../specs/gige-capture.md#36-packet-that-opens-the-firewall), 2026-12-23 (was accepted, 2026-12-23 (user)).

## Decision

The question was: "Should I add the firewall packet to your `viva-genicam` fork, push it there, and publish a new release
with Windows and Linux files only, leaving macOS for later?" The user answered: "Yes, without macOS".

1. The viva-genicam fork sends the packet that opens the firewall.
2. The release of the fork has wheels for Windows and Linux. The wheels for macOS come later. For the library, this
   changes item 12 of [ADR-6DBD](6DBD-decisions-of-the-user-for-gige-capture.md) (macOS from the first PR).

## Reason

- Windows Firewall drops the streams of the bridge until the receiver sends a packet (skellyvision ADR-RZB5).
- The macOS jobs of the fork got no runner, and the first release got no files because of that.

## Open work

[`specs/gige-capture.md`](../../specs/gige-capture.md) 12.1.

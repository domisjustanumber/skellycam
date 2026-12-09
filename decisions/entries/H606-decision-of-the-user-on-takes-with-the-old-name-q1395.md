# H606 — Decision of the user on takes with the old name, Q1395

**Status:** accepted, 2026-12-09 (user).

## Decision

The user wrote: "do not convert name change only takes, just open them without complaining."

1. A take that differs from the format of today only by the old in-file name `skellyfileformat`
   opens and plays as it is. No message tells the user about the name.
2. No code converts or rewrites such a take.

This supersedes [ADR-CY2V](CY2V-decisions-of-the-user-on-the-format-sync-to-skellyspecs.md). Q1124 of
CY2V (the old takes are converted, not read as they are) is reversed. The other rules of CY2V stay.
These headings state them:

- Q1123, the pin skellyspecs `cf6dcc23b87952e7bdb1ed3be785b93f7b8dd8bd` and the spec links:
  [`specs/recorder.md#0-how-to-read-this-spec`](../../specs/recorder.md#0-how-to-read-this-spec),
  [`specs/recorder.md#123-conformance-check-against-skellyspecs`](../../specs/recorder.md#123-conformance-check-against-skellyspecs)
  and [`specs/player.md#0-how-to-read-this-spec`](../../specs/player.md#0-how-to-read-this-spec).
- Q1123, the in-file name `skellyspecs` in the writer and in the reader:
  [`specs/recorder.md#65-the-timing-sidecar-csv`](../../specs/recorder.md#65-the-timing-sidecar-csv),
  [`specs/recorder.md#66-the-manifest`](../../specs/recorder.md#66-the-manifest),
  [`specs/recorder.md#67-the-capture-info-json`](../../specs/recorder.md#67-the-capture-info-json),
  [`specs/player.md#64-device-pairs-takes-and-counts`](../../specs/player.md#64-device-pairs-takes-and-counts)
  and [`specs/player.md#10-host-integration-in-skellycam-ui-l1-l4-l5-agent-31`](../../specs/player.md#10-host-integration-in-skellycam-ui-l1-l4-l5-agent-31).
- Q1123, the format-sync lane comes before the FreeMoCap work: done.

The choices of the lane that built this rule are in
[ADR-XCX0](XCX0-choices-of-the-format-sync-to-skellyspecs.md).

## Reason

The answer of the user. It agrees with his rules: keep reading all old recording formats as they
are, and play old recordings as they are, with no conversion.

## Consequences

- This goes against SFF-864 and item 2 of skellyspecs ADR-6PNN of the format repository: a reader
  does not accept the old name, and such a take is `legacy` by SFF-875. A change in that repository
  is owed. It needs the word of the user.

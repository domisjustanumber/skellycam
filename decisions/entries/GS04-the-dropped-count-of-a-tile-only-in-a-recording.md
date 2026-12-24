# GS04 — The dropped count of a tile only in a recording

**Status:** absorbed into [`specs/preview.md#64-the-one-measurement-of-a-camera-rate-2026-12-18`](../../specs/preview.md#64-the-one-measurement-of-a-camera-rate-2026-12-18), 2026-12-24 (commit to dom/screen-on-while-recording; was accepted, 2026-12-24 (user, Q113: "q113 ok")).

## Decision

1. **The tile of a camera shows "n dropped" only while a recording runs** (Q113). The live state of the server tells this, so a
   recording that the API started shows the count too.
2. The rate and its orange colour do not change. The server and `dropped_count` do not change.
3. SkellyCam decides this in its own host code. `@skellycam/cameras` shows what its host gives, as before.

## Reason

- In the preview, the count covers the last 3 s. The user saw "1 dropped" come and go. In a recording, it counts from the first frame.

## Consequences

- The preview gives no early hint of dropped frames. The user accepted this.

## Alternatives rejected

- The rule in `@skellycam/cameras`: it changes the tile of FreeMoCap too.

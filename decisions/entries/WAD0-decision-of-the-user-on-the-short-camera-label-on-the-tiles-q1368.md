# WAD0 — Decision of the user on the short camera label on the tiles, Q1368

**Status:** accepted, 2026-12-08 (user, Q1368).

## Decision

The user decided, in his words: "Camera labels in the bottom-left of preview windows must also be abbreviated to Cam 1
instead of Camera 1 as they do in the camera list. This is a change for skellycam too".

The user then agreed to this scope:

1. The label on the tiles is `Cam <n> · <name>`. This holds for the tiles of the live preview and for the tiles of the player.
2. The error texts, the warnings and the recording panel keep `Camera <n> · <name>`.
3. `CameraState.label` of the player keeps `Camera <os_index> · <os_name>`, because a host reads it.

Choices of the agent, the owner can change them:

- The warnings keep `Camera <n> · <name>`.
- The legend and the statistics view of the frame rate viewer keep the long form (`fullLabel`).
- The hover tooltips and the aria-labels of the tiles and of the list keep the long form.
- `data-camera-label` of the player host view keeps the long form.

## Reason

The user decided. The camera list already shows `Cam <n>` (Q1157, ADR-YK71).

## Consequences

`camera-labels.ts` gets `shortCameraLabel` for the live tile. The player has its own copy of the text, because it must
not import the store.

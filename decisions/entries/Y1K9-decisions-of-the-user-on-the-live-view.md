# Y1K9 — Decisions of the user on the live view

**Status:** absorbed into [`specs/camera-requests.md#18c-the-live-view-of-2026-12-18`](../../specs/camera-requests.md#18c-the-live-view-of-2026-12-18), [`specs/camera-requests.md#35-what-the-label-shows`](../../specs/camera-requests.md#35-what-the-label-shows), [`specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections`](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections), [`specs/preview.md#64-the-one-measurement-of-a-camera-rate-2026-12-18`](../../specs/preview.md#64-the-one-measurement-of-a-camera-rate-2026-12-18), [`specs/preview-4b.md#58-the-frame-rate-viewer-a7-p4-q3`](../../specs/preview-4b.md#58-the-frame-rate-viewer-a7-p4-q3), [`specs/preview-4b.md#511-the-live-tile-since-2026-12-18`](../../specs/preview-4b.md#511-the-live-tile-since-2026-12-18), [`specs/shared-packages.md#53-skellycamcameras-u-4-u-9-p-7`](../../specs/shared-packages.md#53-skellycamcameras-u-4-u-9-p-7), [`specs/windows-capture.md#222-rules-of-step-3b`](../../specs/windows-capture.md#222-rules-of-step-3b), 2026-12-18 (commit to dom/live-view-fixes; was accepted, 2026-12-18 (user)).

## Decision

1. **One list of messages.** The camera row and the tile show the same short text for a failure. The row has no technical text. The tooltip has the technical reason and more advice.
2. **The smallest size is 1280x720.** The floor of 640x360 (Q887, Q898) and the note on limited tracking go.
3. **Three modes for exposure and gain together:** `Auto`, `Manual` and `Camera decides`. With `Camera decides`, the auto exposure and the auto gain of the camera run. Focus has `Manual` and `Camera decides`.
4. **The controls of the settings box.** Exposure, gain and focus have the same slider. The value is at the left of the slider. In `Manual`, the value is also a field for a typed value. In the other modes the rows stay and only the slider goes.
5. **A slow camera fails at its open.** A camera in `AUTO` that is still too slow after the search of its open fails, as a camera in `MANUAL` does. Thus it does not slow the other cameras. A camera that becomes slow later stays open.
6. **The tile has no text at its top left.** The messages are in the middle of the tile and centred. Close and Retry are under the message, side by side and centred.
7. **The texts at the bottom of a tile.** The camera is at the left. The rate is at the right, with the dropped frames above it. The face is JetBrains Mono.
8. **Orange.** The rate is orange only for a camera that is more than 3 % below the rate that it must keep. The dropped count is orange. The row of a slow camera tells the rate too.
9. **One measurement.** One function on the server measures the rate of a camera. One class in the browser measures the rate of the display. FreeMoCap must be able to import both.
10. **The USB controller.** The row shows the number of the USB controller of the camera. A click opens a pop-up with all USB connections. The pop-up is live. It highlights the cameras and dims each other device and the free ports of a port that has no bandwidth left. Windows only.
11. **The USB versions** have ".0": `USB 1.0`, `USB 2.0`, `USB 3.0`.
12. **The Camera Performance panel** stays a part of the SkellyCam app. It scrolls inside its box.

## Reason

The live views of SkellyCam and FreeMoCap were different. The user wants one live view that each app imports. A slow camera that stays open slows each camera of the group. The messages were long, and they did not tell the user what to do. The USB limit is a limit of one port of the PC, so the user must see which cameras share a port.

## Consequences

- A stored size below 1280x720 loads as 1280x720.
- These rules replace parts of [ADR-8Y9N](8Y9N-one-message-per-camera-row.md) (items 2, 3 and 6 of its texts), [ADR-GXE9](GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md) (the button "Auto"), [ADR-G46F](G46F-choices-of-the-tile-style-lane.md), [ADR-D2P6](D2P6-choices-of-the-tile-controls-lane.md) and [ADR-QT64](QT64-choices-of-the-stop-answer-lane.md) (the texts of the tile). They also replace the size floor of Q887 and Q898.
- FreeMoCap changes only after a word of the user.

## Open work

None.

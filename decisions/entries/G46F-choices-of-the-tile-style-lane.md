# G46F — Choices of the tile style lane

**Status:** proposed, 2026-12-08 (agent of the lane `dom/ui-tile-style`; the requests are the words of the user, the
way to build them waits for his decision).

## Decision

The user looked at the tile controls of
[ADR-D2P6](D2P6-choices-of-the-tile-controls-lane.md) in the running app on 2026-12-08. He asked for these changes,
in two passes [U]:

1. [U] "Make the X for closing the window bigger so it matches the size of the status text at the top of the
   window."
2. [U] "Take your text styling from freemocap for consistency. We want a nice clean CSS based on upstream."
3. [U] "The X close button must be thinner and re-use the same style as the Camera settings button."
4. [U] "Otherwise your UI elements use a blocky monospace font that does not match the sleeker, thinner font
   freemocap currently uses in it's ui"
5. [U] "Error box is better, but update the wording and line spacing: Failed rate check: declared 30.00 fps,
   measured 25.86 fps. Adding more light may help."
6. [U] "Ok, one more pass on the failed message: Failed rate check / Declared: 30.00 fps / Measured: 25.86 fps /
   Adding more light may help, else this camera may not support 30 fps." (four lines, a blank line before the
   last one; it replaces the wording of request 5).

Request 3 replaces request 1. Request 4 replaces the mono face of the first pass. The lane built them as
`preview-4b.md` 5.6 and `player.md` 8.4 state. These choices of the lane wait:

1. **The X is the `IconButton` of the settings button** of the tile, with the icon `close-icon`: the classes
   `button icon-button pos-rel br-1 icon-size-28`, a 20 px icon (`icon-size-20`), the grey icon, the hover shade and
   the tooltip of the settings button. The X of the first pass (a 25 px mask on white) goes. The X is in a corner
   box of its own (`camera-tile-corner p-1`), 4 CSS px from the top and the left edges, because the hover header
   hides the settings button. Its accessible name stays `Close <camera list label>`. Its tooltip is that name, or
   "Stop the recording first" during a recording. When it is disabled, `IconButton` gives it its disabled look
   (opacity 0.5, the `not-allowed` cursor), as for the other icon buttons.
2. **The state text starts at 36 CSS px** (`STATE_LEFT`): 4 + 28 + 4, right of the X.
3. **The texts of the tile use the UI face of `freemocap-ui`.** `styles/font.css` has
   `--font-sans: 'Inter Variable', sans-serif`, as the `font.css` of `freemocap-ui` has it. The search box and the
   error box use it, at the UI text of both apps: 12 px, weight 500 (`reset.css`, `text md`). The canvas of the tile
   draws with `500 12px "Inter Variable", sans-serif`. The tile asks `document.fonts.load` for this font in its
   constructor and draws again when the load ends.
4. **The canvas digits are tabular.** The digits of Inter have different widths (from 4.98 px to 7.88 px at 12 px),
   so the frame box changes its width at each frame. The tile sets `font-variant-numeric: tabular-nums` on its
   canvas. Chromium then draws the canvas text with tabular digits; T-PRV-64 checks this in Electron. The canvas API
   has no property for it.
5. **No JetBrains Mono.** After choice 3, nothing in `skellycam-ui` uses `--font-mono` or JetBrains Mono. So the
   package `@fontsource-variable/jetbrains-mono`, its licence file and `--font-mono` of the first pass go.
6. **The error box.** The text is white (`#fff`): 5.1:1 on `--color-danger`, where `--color-text-primary` gives
   4.0:1. The box has a line height of 18 CSS px, one blank line (18 CSS px) above the buttons, and the width of its
   text up to 90 % of the tile. Retry and Close are `button sm br-1 secondary`, as the secondary buttons of
   `freemocap-ui`, with a `text md` label and the house padding of `button sm`.
7. **The white and the black of the overlay stay literal values.** `#fff` and `rgba(0, 0, 0, 0.75)` are the values
   that the canvas draws, and the canvas cannot read a CSS variable. No variable of `color.css` has these values.
8. **The rest of the app keeps its styles.** No exported type, prop or signature of `src/player/` changes.
9. **Requests 5 and 6 are not built.** The failure object holds only `camera_id`, `stage`, `reason` and `code`, and
   the store keeps the text "<stage>: <reason>". The two rates are only in the text of the reason. The tile and the
   row keep "Failed: <stage>: <reason>" until the user chooses a way.

## Reason

- The settings button is the house icon button of the tile, so the X has its look.
- The UI face and the classes are those of `freemocap-ui`, so the same text looks the same in both apps.
- Tabular digits keep the boxes at the right edge still.
- Requests 5 and 6 need the two rates as data. To read them from the text of the reason is the fragile parse that
  the lane must not build without a decision.

## Alternatives rejected

- The X in the hover header beside the settings button: the X must show with no hover.
- A digit-by-digit layout of the canvas text: more code for the same result.
- To keep JetBrains Mono for later use: an unused dependency.
- The rates from the status (`measured_fps`) and the mode rate: the apply answer has no status, and the declared
  rate of the check is the reference rate, which can differ from the mode rate.

# G46F — Choices of the tile style lane

**Status:** proposed, 2026-12-08 (agent of the lane `dom/ui-tile-style`; the two requests are the words of the
user, the way to build them waits for his decision).

## Decision

The user looked at the tile controls of
[ADR-D2P6](D2P6-choices-of-the-tile-controls-lane.md) in the running app on 2026-12-08 and asked for two changes
[U]:

1. [U] "Make the X for closing the window bigger so it matches the size of the status text at the top of the
   window."
2. [U] "Take your text styling from freemocap for consistency. We want a nice clean CSS based on upstream."

The lane built them as `preview-4b.md` 5.6 and `player.md` 8.4 state. These choices of the lane wait:

1. **The X is 12 CSS px, in white.** The button stays 20 x 20 CSS px: one overlay line, as high as the box of the
   state text. Thus the state text keeps its place at 28 CSS px (`STATE_LEFT` does not change). The X in the button
   grows from about 6 px to 12 px, the font size of the state text. Its colour changes from the grey of the icon
   (`#9B9B9B`) to `#fff`, the white of the state text. The X is a CSS `mask` of the existing `--close-icon` on
   `currentColor`, at 25 px, because the X fills 7.6 of the 16 px of `close_icon.svg`. No new icon file.
2. **The font variables and the face of `freemocap-ui`.** `styles/font.css` gets the `:root` variables
   `--font-sans: 'Inter Variable', sans-serif` and `--font-mono: 'JetBrains Mono Variable', monospace`, as the
   `font.css` of `freemocap-ui` has them. The app bundles JetBrains Mono as `freemocap-ui` does: the dev dependency
   `@fontsource-variable/jetbrains-mono` at exactly `5.3.0`, with its `wght.css` and `wght-italic.css`. Its licence
   is the SIL Open Font License 1.1. The `LICENSE` file of the package goes unchanged to
   `skellycam-ui/public/licenses/JetBrainsMono-OFL.txt`, beside the licence of Inter
   ([ADR-VV21](VV21-choices-of-the-ring-warning-and-bundled-font-lane.md) item 5).
3. **The text on the image is the mono face.** The search box is `text md` in `--font-mono`, white on
   `rgba(0, 0, 0, 0.75)`. This is the look of the camera overlay of `CameraView.tsx` of `freemocap-ui` and of the
   overlay text of the tile. The X and the search box share one rule for this white and black.
4. **The canvas text of the tile uses the same face.** `tile.ts` draws with
   `500 12px "JetBrains Mono Variable", monospace`. The weight 500 is the weight of the body text of both apps
   (`reset.css`) and of `text md`. The tile asks `document.fonts.load` for this font in its constructor and draws
   again when the load ends. The folder `src/player/` imports no style file, and no exported type, prop or signature
   changes, because FreeMoCap copies the folder. A host app that does not bundle the face gets `monospace`.
5. **The error box uses the shared classes.** The reason text is `text bg text-white`. Retry and Close are
   `button sm br-1 secondary`, as the secondary buttons of `freemocap-ui`, with a `text md` label. The CSS keeps
   only the layout of the box and `padding-inline: 12px` on the buttons. The hard-coded `13px`, `600`, `#fff`,
   `rgba(0, 0, 0, 0.45)` and `rgba(255, 255, 255, 0.6)` of the box go. A disabled button and a disabled X share one
   opacity, 0.4 (the buttons had 0.5).
6. **The white and the black of the overlay stay literal values.** `#fff` and `rgba(0, 0, 0, 0.75)` are the values
   that the canvas draws, and the canvas cannot read a CSS variable. No variable of `color.css` has these values:
   `--color-text-primary` is `#e4e4e4`, and `--overlay-60` is `rgba(6, 6, 6, 0.6)`.
7. **The rest of the app keeps its styles.** The lane changed only the text of the tile controls and of the tile
   canvas.

## Reason

- The X is now the same height and white as the state text. A larger button would push the state text to the
  right and cover more image rows.
- The variables, the face and the classes are those of `freemocap-ui`, so the same text looks the same in both apps.
- One shared face for the DOM boxes and the canvas makes the tile one style.

## Alternatives rejected

- A 28 px button: it is higher than the overlay line, and the state text must move.
- The X as a text character: its size and shape change with the font of each system.
- `--color-text-primary` for the X and the search box: it is not the white of the canvas text.
- A new white or black variable in `color.css`: the canvas cannot use it, and it changes the shared token set.

## Open work

None.

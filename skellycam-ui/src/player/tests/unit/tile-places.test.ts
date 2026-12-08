// T-PRV-58: the places of the overlay parts of the tile (specs/player.md 8.4, specs/preview-4b.md 5.4): the rate text at
// the bottom right (the request of the owner of 2026-12-08), above the time part when it shows; the state box clear of
// the close button of a preview tile. The fake canvas records the draw calls; no canvas is read back.
import assert from 'node:assert/strict';
import test from 'node:test';
import {fakeCanvas, product} from './helpers.ts';

const W = 640, H = 320, LINE = 20, PAD = 4;   // FONT_PX 12 + 2 PAD; devicePixelRatio 1 in node
const CHAR = 7;   // fakeCanvas: measureText gives 7 px for each character

/** The [x, y] of the fillText call of `text`. */
function at(calls: [string, unknown[]][], text: string): [number, number] {
    const call = calls.filter(c => c[0] === 'fillText' && c[1][0] === text).at(-1);
    assert.ok(call, `the tile draws "${text}"`);
    return [call[1][1] as number, call[1][2] as number];
}

test('T-PRV-58 the rate text is at the bottom right; the camera part stays on the bottom line; the state box is clear of the X', async () => {
    const {Tile} = await product<typeof import('../../index.ts')>('index.ts');
    const {canvas, calls} = fakeCanvas(W, H);
    const tile = new Tile(canvas);
    const label = {frame: 12, frameDigits: 6, camera: 'Camera 1 · USB Camera', timeNs: null, nominalFps: 0};
    await tile.update({jpeg: null, rotationCwDeg: 0, label, rateText: '30.0 fps', cameraState: 'ready', mark: null});
    const rate = '30.0 fps';
    assert.deepEqual(at(calls, rate), [W - (rate.length * CHAR + 2 * PAD) + PAD, H - LINE / 2], 'the rate text ends at the right edge, on the bottom line');
    assert.deepEqual(at(calls, label.camera), [PAD, H - LINE / 2], 'the camera part is on the bottom line, also with a rate text');
    assert.deepEqual(at(calls, 'ready'), [36 + PAD, LINE / 2], 'the state box starts 36 CSS px from the left edge, right of the 28 px X at 4 px');
    tile.close();
});

test('T-PRV-58 with a time part, the rate text is one line above it, at the right', async () => {
    const {Tile} = await product<typeof import('../../index.ts')>('index.ts');
    const {canvas, calls} = fakeCanvas(W, H);
    const tile = new Tile(canvas, {timeFormat: 'seconds'});
    const label = {frame: 12, frameDigits: 6, camera: 'Camera 1 · USB Camera', timeNs: 1_234_000_000, nominalFps: 30};
    await tile.update({jpeg: null, rotationCwDeg: 0, label, rateText: '29.9 fps', cameraState: null, mark: null});
    const time = '1.234s';
    assert.deepEqual(at(calls, time), [W - (time.length * CHAR + 2 * PAD) + PAD, H - LINE / 2], 'the time part keeps the bottom right');
    assert.deepEqual(at(calls, '29.9 fps'), [W - (8 * CHAR + 2 * PAD) + PAD, H - LINE - LINE / 2], 'the rate text is above the time part');
    tile.close();
});

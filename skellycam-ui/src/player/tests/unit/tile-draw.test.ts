// T-PLAY-101 to T-PLAY-104: the draw callback of a host (specs/player.md 8.3, 7.3; ADR-7HA2 rule 1, ADR-ASB7). The
// canvas double records the calls of the tile; the callback adds a `host` call to the same list.
import assert from 'node:assert/strict';
import test from 'node:test';
import type {DecodedImage, TileDrawInfo, TileLabel, TileUpdate} from '../../index.ts';
import {fakeCanvas, openFixture, player, product, seek} from './helpers.ts';

const image = (w = 256, h = 128) => {
    const img = {displayWidth: w, displayHeight: h, closed: false, close: () => void (img.closed = true)};
    return img;
};
const none = {rotationCwDeg: 0 as const, label: null, rateText: null, cameraState: null, mark: null};
const label = (frame: number): TileLabel => ({frame, frameDigits: 3, camera: 'cam', timeNs: frame * 1000, nominalFps: 30});

/** A tile on the canvas double whose callback records each info and pushes a `host` call. */
async function drawTile(options: {decode?: (jpeg: Uint8Array) => Promise<DecodedImage>} = {}) {
    const {Tile} = await player();
    const {canvas, calls} = fakeCanvas(640, 320);
    const seen: TileDrawInfo[] = [];
    const draw = (_: CanvasRenderingContext2D, info: TileDrawInfo) => {
        seen.push(info);
        calls.push(['host', [info]]);
    };
    const tile = new Tile(canvas, {draw}, options.decode ? {decode: options.decode} : {});
    return {tile, calls, seen, draw, canvas};
}

test('T-PLAY-101 the callback after drawImage, in upright image pixels, clipped, under the text boxes', async () => {
    const {tile, calls, seen} = await drawTile();
    assert.equal(seen.length, 0, 'no image: no call');
    await tile.update({...none, jpeg: null, cameraState: 'checking'});
    assert.equal(seen.length, 0, 'no image after an update with no image: no call');

    calls.length = 0;
    await tile.update({...none, jpeg: new Uint8Array([1]), image: image(), rotationCwDeg: 90, label: label(7), drawData: 'd1'});
    const names = calls.map(c => c[0]);
    const at = (name: string, from = 0) => names.indexOf(name, from);
    const host = at('host');
    assert.ok(at('drawImage') >= 0 && at('drawImage') < host, 'drawImage before the callback');
    const save = names.lastIndexOf('save', host);
    assert.ok(save > at('drawImage'), 'save after drawImage');
    // rotation 90: the upright image is 128 x 256; contain in 640 x 320: scale 1.25, 160 x 320 at x 240
    assert.deepEqual(calls.slice(save + 1, host).filter(c => c[0] !== 'beginPath'), [
        ['setTransform', [1.25, 0, 0, 1.25, 240, 0]], ['rect', [0, 0, 128, 256]], ['clip', []],
    ]);
    assert.equal(names[host + 1], 'restore', 'restore after the callback');
    const firstText = at('fillText');
    assert.ok(firstText > host, 'the text boxes after the callback');
    assert.equal(names.lastIndexOf('fillRect', firstText) > host, true, 'the box of the text after the callback');
    assert.deepEqual(seen.at(-1), {width: 128, height: 256, data: 'd1', label: null, row: null});

    const before = seen.length;
    await tile.update({...none, jpeg: null, rotationCwDeg: 90, mark: {kind: 'flagged'}});
    assert.equal(seen.length, before + 1, 'an update with no new image calls the callback again');
    assert.equal(seen.at(-1)!.data, 'd1');
    tile.close();

    // a tile with no callback: none of the calls of the callback
    const {Tile} = await player();
    const plain = fakeCanvas(640, 320);
    const t2 = new Tile(plain.canvas);
    await t2.update({...none, jpeg: new Uint8Array([1]), image: image(), rotationCwDeg: 90, label: label(7), drawData: 'd1'});
    const used = new Set(plain.calls.map(c => c[0]));
    for (const name of ['save', 'rect', 'clip', 'restore', 'beginPath']) assert.equal(used.has(name), false, `no ${name} with no callback`);
    t2.close();
});

test('T-PLAY-102 drawData and row belong to their image: superseded, failed decode, no new image, blank, the label', async () => {
    const waiting: {jpeg: Uint8Array; resolve: (i: DecodedImage) => void; reject: (e: Error) => void}[] = [];
    const decode = (jpeg: Uint8Array) => new Promise<DecodedImage>((resolve, reject) => void waiting.push({jpeg, resolve, reject}));
    const {tile, seen} = await drawTile({decode});
    const a = tile.update({...none, jpeg: new Uint8Array([1]), drawData: 'a', row: 1});
    const b = tile.update({...none, jpeg: new Uint8Array([2]), drawData: 'b', row: 2});
    const imageA = image();
    waiting.shift()!.resolve(imageA);
    assert.equal(await a, 'superseded');
    await new Promise(r => setTimeout(r, 0));
    waiting.shift()!.resolve(image());
    assert.equal(await b, 'drawn');
    assert.equal(imageA.closed, true, 'the image of the superseded update is closed');
    assert.deepEqual(seen.map(s => s.data), ['b'], 'the data of the superseded update never reaches the callback');

    const c = tile.update({...none, jpeg: new Uint8Array([3]), drawData: 'c', row: 3});
    await new Promise(r => setTimeout(r, 0));
    waiting.shift()!.reject(new Error('not a JPEG'));
    assert.equal(await c, 'drawn');
    assert.deepEqual({data: seen.at(-1)!.data, row: seen.at(-1)!.row}, {data: 'b', row: 2}, 'a failed decode keeps the old image with its data and row');

    await tile.update({...none, jpeg: null, drawData: 'ignored', row: 9, label: label(9)});
    assert.deepEqual({data: seen.at(-1)!.data, row: seen.at(-1)!.row, label: seen.at(-1)!.label}, {data: 'b', row: 2, label: label(9)},
        'an update with no new image keeps the data and the row; the label is the newest');

    const count = seen.length;
    await tile.update({...none, jpeg: null, blank: true, drawData: 'x'});
    assert.equal(seen.length, count, 'blank: no image, no call');

    await tile.update({...none, jpeg: new Uint8Array([4]), image: image(), drawData: 'p', row: 5, label: label(5)});
    assert.deepEqual(seen.at(-1), {width: 256, height: 128, data: 'p', label: label(5), row: 5});
    await tile.update({...none, jpeg: new Uint8Array([5]), image: image(), drawData: 'q', label: label(6)});
    assert.deepEqual(seen.at(-1), {width: 256, height: 128, data: 'q', label: null, row: null}, 'an image with no row (the preview): no label, no row');
    tile.close();
});

test('T-PLAY-103 setOptions draws again; a callback that throws; the ui_draw sample holds the callback', async () => {
    const {Tile} = await player();
    const {canvas, calls} = fakeCanvas(640, 320);
    const tile = new Tile(canvas);
    await tile.update({...none, jpeg: new Uint8Array([1]), image: image(), drawData: 'd'});
    const seen: unknown[] = [];
    tile.setOptions({draw: (_, info) => void seen.push(info.data)});
    assert.deepEqual(seen, ['d'], 'setOptions({draw}) draws at once');
    tile.setOptions({draw: undefined});
    tile.setOptions({showLabel: false});
    assert.deepEqual(seen, ['d'], 'no call after the callback is removed');

    const errors: unknown[][] = [];
    const original = console.error;
    console.error = (...args: unknown[]) => void errors.push(args);
    try {
        let throws = 0;
        tile.setOptions({draw: () => {
            throws++;
            throw new Error('test overlay fault');
        }});
        calls.length = 0;
        const result = await tile.update({...none, jpeg: new Uint8Array([2]), image: image(), cameraState: 'checking'});
        assert.equal(result, 'drawn');
        assert.equal(throws, 2, 'the callback is called again in the next draw');
        assert.equal(errors.length, 1, 'one report for each callback');
        assert.ok(calls.some(c => c[0] === 'fillText' && c[1][0] === 'Checking'), 'the text boxes still draw');
        assert.equal(calls.filter(c => c[0] === 'save').length, calls.filter(c => c[0] === 'restore').length, 'each save has its restore');
    } finally {
        console.error = original;
    }
    tile.close();

    // the clock moves 0.25 ms at each read; the callback moves it 3 ms more
    const {TileTimings} = await product<typeof import('../../tile/timings.ts')>('tile/timings.ts');
    let ms = 1000;
    const timings = new TileTimings(() => (ms += 0.25) - 0.25);
    timings.on = true;
    const timed = new Tile(fakeCanvas(640, 320).canvas, {draw: () => void (ms += 3)}, {timing: timings.handle('cam1', null)});
    await timed.update({...none, jpeg: new Uint8Array([1]), image: image()});
    const [summary] = timings.takeSummaries();
    assert.equal(summary.steps.ui_draw.p50_ms, 3.25, 'ui_draw holds the 3 ms of the callback');
    timed.close();
});

test('T-PLAY-104 the player gives the camera-file row of the image that the tile shows', async t => {
    const o = await openFixture(t, 'missing');
    for (let k = 0; k < o.player.state.frameCount; k++) await seek(o, k);
    await seek(o, 0);
    o.player.play();
    for (let i = 0; i < 400 && o.player.state.playing; i++) {
        o.loop.refresh(16);
        await new Promise(r => setTimeout(r, 0));
    }
    await o.settle();
    for (const [c, tile] of o.tiles.entries()) {
        let shown: number | null = null;
        let withImage = 0;
        for (const u of tile.updates as TileUpdate[]) {
            if (u.jpeg) {
                withImage++;
                shown = o.built.identify(u.jpeg)!.row;
                assert.equal(u.row, shown, `camera ${c}: the row of the JPEG`);
            } else if (u.blank) {
                shown = null;
                assert.equal(u.row, null, `camera ${c}: blank`);
            } else {
                assert.equal(u.row, shown, `camera ${c}: the row of the kept image`);
            }
        }
        assert.ok(withImage > 0, `camera ${c} got images`);
    }
});

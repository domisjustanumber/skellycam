// T-PKG-6, T-PKG-8, T-PKG-9, T-PKG-12 and the screen part of T-PKG-11 of specs/shared-packages.md 9 (and T-PRV-80, T-REQ-214, T-REQ-222, T-REQ-243 to T-REQ-245, T-REQ-269): the screens of @skellycam/cameras in
// a host of the FreeMoCap form, the harness page `fake-host` (packages/cameras/tests/harness/fake-host/page.tsx).
import {expect, test} from '@playwright/test';
import type {ElectronApplication, Page} from '@playwright/test';
import {mkdtempSync, rmSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {launch, runLogged} from '@skellycam/player/tests/browser/harness.ts';
import type {StartOptions} from '../harness/fake-host/page.tsx';
import type {UsbNode} from '../../server-contract.ts';

async function withPage(options: StartOptions, run: (page: Page) => Promise<void>, before?: (page: Page) => Promise<void>): Promise<void> {
    const root = mkdtempSync(path.join(os.tmpdir(), 'skellycam-fake-host-'));
    let app: ElectronApplication | null = null;
    try {
        const launched = await launch(path.join(root, 'recordings'), 'fake-host');
        app = launched.app;
        await launched.page.setViewportSize({width: 1280, height: 900});
        await before?.(launched.page);
        await launched.page.evaluate(o => window['fake-host'].start(o), options);
        await runLogged('fake-host', launched.page, run);
    } finally {
        await app?.close();
        rmSync(root, {recursive: true, force: true});
    }
}

const idle = (page: Page) => expect.poll(() => page.evaluate(() => window['fake-host'].loading())).toBe(0);
const detects = (page: Page) => page.evaluate(() => window['fake-host'].calls.filter(call => call.route === 'detect'));
const cameras = (page: Page) => page.evaluate(() => window['fake-host'].cameras());

test('T-PKG-6 the screens run with a host of the FreeMoCap form: an SDK server, its own actions, storage key and i18n, and an app_state with no change counts', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2}, async page => {
        await expect(page.getByText('No cameras detected'), 'the texts of the namespace cameras').toBeVisible();

        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        expect(await detects(page)).toEqual([{route: 'detect', query: '?user_act=true', body: {filterVirtual: true, userAct: true}}]);
        expect((await cameras(page)).map(c => c.id)).toEqual(['cam0', 'cam1']);

        await page.getByRole('button', {name: 'Connect Cameras'}).click();
        await idle(page);
        const applies = await page.evaluate(() => window['fake-host'].calls.filter(call => call.route === 'apply'));
        expect(applies).toHaveLength(1);
        const sent = (applies[0].body as {camera_configs: Record<string, {use_this_camera: boolean}>}).camera_configs;
        expect(Object.fromEntries(Object.entries(sent).map(([id, config]) => [id, config.use_this_camera]))).toEqual({cam0: true, cam1: true});

        // absent device_changes and detected_changes: null, no automatic detect, no error (7 "Absent fields")
        await page.evaluate(() => window['fake-host'].liveState(['cam0', 'cam1']));
        expect((await cameras(page)).map(c => c.connectionStatus), 'the matcher of the app_state of the host').toEqual(['connected', 'connected']);
        expect(await page.evaluate(() => window['fake-host'].counts())).toEqual({deviceChanges: null, detectedChanges: null, seen: null});
        await page.waitForTimeout(500);
        expect(await detects(page)).toHaveLength(1);
        expect(await page.evaluate(() => window['fake-host'].error())).toBeNull();

        // with the counts, the same listeners detect: the absent fields above are what stopped it
        await page.evaluate(() => window['fake-host'].liveState(['cam0', 'cam1'], {device_changes: 1, detected_changes: 0}));
        await expect.poll(async () => (await detects(page)).map(call => call.query)).toEqual(['?user_act=true', '?new_only=true']);
        await idle(page);
        expect((await page.evaluate(() => window['fake-host'].counts())).seen).toBe(1);
        await page.evaluate(() => window['fake-host'].recordingStopped());
        expect((await page.evaluate(() => window['fake-host'].counts())).seen, 'the matcher of the end of a recording').toBeNull();

        await page.evaluate(() => window['fake-host'].lose());
        expect((await cameras(page)).map(c => c.connectionStatus), 'the matcher of the loss of the server').toEqual(['available', 'available']);
        expect(await page.evaluate(() => window['fake-host'].counts())).toEqual({deviceChanges: null, detectedChanges: null, seen: null});

        // setTile gets the canvas of each tile (7 "Preview and guard")
        const tiles = await page.evaluate(() => window['fake-host'].setTiles);
        for (const id of ['cam0', 'cam1']) expect(tiles).toContainEqual({cameraId: id, tile: true, canvas: true});
    });
});

for (const [key, other] of [['skellycam-camera-settings', 'freemocap-camera-settings'], ['freemocap-camera-settings', 'skellycam-camera-settings']]) {
    test(`T-PKG-8 the stored settings load under the storage key of the host: ${key}`, async () => {
        const otherValue = JSON.stringify({cam0: {selected: true, desiredConfig: {exposure_mode: 'MANUAL', exposure: -9, rotation: 2}}});
        await withPage({settingsKey: key, cameras: 2}, async page => {
            await page.evaluate(() => window['fake-host'].detect());
            await idle(page);
            const cam0 = (await cameras(page)).find(c => c.id === 'cam0')!;
            expect([cam0.selected, cam0.desired.exposure_mode, cam0.desired.exposure, cam0.desired.rotation]).toEqual([false, 'MANUAL', -5, 1]);
            const stored = await page.evaluate(k => JSON.parse(localStorage.getItem(k)!), key);
            expect([stored.cam0.selected, stored.cam0.desiredConfig.exposure, stored.cam0.desiredConfig.rotation], 'the same stored form').toEqual([false, -5, 1]);
            expect(await page.evaluate(k => localStorage.getItem(k), other), 'the key of the other host is not read or written').toBe(otherValue);
        }, page => page.evaluate(([k, o, v]) => {
            localStorage.setItem(k, JSON.stringify({cam0: {selected: false, desiredConfig: {exposure_mode: 'MANUAL', exposure: -5, rotation: 1}}}));
            localStorage.setItem(o, v);
        }, [key, other, otherValue]));
    });
}

test('T-PKG-9 the bottomLeft slot of the host is a layer over the image at the bottom left, and not on a camera with no row; the beforeSettings slot is first on the settings line of the row, and its click opens no settings', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2, gridIds: ['cam0', 'cam1', 'ghost'], slot: true, beforeSettings: true}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        for (const id of ['cam0', 'cam1']) {
            const slot = page.getByTestId(`slot-${id}`);
            await expect(slot).toBeVisible();
            const s = (await slot.boundingBox())!;
            const tile = (await page.locator(`[data-tile="${id}"]`).boundingBox())!;
            const image = (await page.locator(`canvas[data-camera-id="${id}"]`).boundingBox())!;
            expect(Math.abs(s.x - tile.x), `${id}: at the left edge`).toBeLessThan(1);
            expect(Math.abs(s.y + s.height - (tile.y + tile.height)), `${id}: at the bottom edge`).toBeLessThan(1);
            expect(s.x >= image.x && s.y >= image.y && s.x + s.width <= image.x + image.width && s.y + s.height <= image.y + image.height,
                `${id}: over the image`).toBe(true);
            const top = await page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.closest('[data-testid]')?.getAttribute('data-testid'),
                [s.x + s.width / 2, s.y + s.height / 2]);
            expect(top, `${id}: the slot is over the canvas`).toBe(`slot-${id}`);
        }
        await expect(page.locator('canvas[data-camera-id="ghost"]')).toBeAttached();
        await expect(page.getByTestId('slot-ghost')).toHaveCount(0);
        expect(await page.evaluate(() => window['fake-host'].slotCalls)).not.toContain('ghost');

        for (const [i, id] of ['cam0', 'cam1'].entries()) {
            // first on the settings line, before the settings, as upstream (Dom, 2026-12-17; ADR-8Y9N)
            const row = page.locator('.camera-item-row').nth(i);
            const line = row.locator('.camera-settings-line');
            await expect(line.locator(':scope > .camera-row-slot > *'), `${id}: the slot of the host`).toHaveAttribute('data-testid', `row-end-${id}`);
            await expect(line.locator(':scope > :first-child'), `${id}: the first item of the line`).toHaveClass(/camera-row-slot/);
            const slotBox = (await line.locator('.camera-row-slot').boundingBox())!;
            const settings = (await line.locator('.camera-settings-row').boundingBox())!;
            const name = (await row.locator('.camera-row-label').boundingBox())!;
            expect(slotBox.x + slotBox.width, `${id}: left of the settings`).toBeLessThanOrEqual(settings.x + 1);
            expect(slotBox.y, `${id}: under the name line`).toBeGreaterThanOrEqual(name.y + name.height - 1);
            await row.getByTestId(`row-end-${id}`).click();
            await expect(row.locator('.selected-camera-settings'), `${id}: a click in the slot opens no settings`).toHaveCount(0);
        }
        expect(await page.evaluate(() => window['fake-host'].rowEndClicks), 'the slot got each click').toEqual(['cam0', 'cam1']);
    });
    // a host with no bottomLeft and no beforeSettings (SkellyCam): no layer, and the first line of a row ends with its camera button
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await expect(page.locator('[data-tile="cam0"]')).toBeVisible();
        await expect(page.locator('.camera-tile-bottom-left')).toHaveCount(0);
        await expect(page.locator('.camera-item-row').first().locator('.camera-row-group > :last-child')).toHaveClass(/camera-settings-button/);
        await expect(page.locator('[data-testid^="row-end-"]')).toHaveCount(0);
        await expect(page.locator('.camera-row-slot'), 'no slot box with no beforeSettings').toHaveCount(0);
    });
});

for (const key of ['freemocap:cameras.filterVirtualCameras', 'skellycam-filter-virtual-cameras']) {
    test(`T-PKG-11 the virtual-camera filter on the screen, stored off under ${key}: the virtual camera is listed with no tick and no settings; a turn-on removes its row with no request; a turn-off detects once with no user_act`, async () => {
        await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1, virtual: true, filterKey: key}, async page => {
            expect(await page.evaluate(() => window['fake-host'].filterOn()), 'the stored form of FreeMoCap').toBe(false);
            await page.evaluate(() => window['fake-host'].detect());
            await idle(page);
            expect(await detects(page)).toEqual([{route: 'detect', query: '?user_act=true&filter_virtual=false', body: {filterVirtual: false, userAct: true}}]);
            const rows = page.locator('.camera-item-row');
            await expect(rows).toHaveCount(2);
            const obs = rows.filter({hasText: 'OBS Virtual Camera'});
            await expect(obs.getByRole('checkbox')).toBeDisabled();
            await expect(obs.getByRole('checkbox')).not.toBeChecked();
            await obs.locator('.camera-settings-button').click();
            await expect(obs.locator('.camera-settings-button'), 'no settings').not.toHaveClass(/selected-camera-settings/);

            await page.evaluate(() => window['fake-host'].toggleFilter());
            await expect(rows).toHaveCount(1);
            await expect(rows.filter({hasText: 'OBS Virtual Camera'})).toHaveCount(0);
            expect(await detects(page), 'no request').toHaveLength(1);
            expect(await page.evaluate(k => localStorage.getItem(k), key), 'a JSON boolean').toBe('true');

            await page.evaluate(() => window['fake-host'].toggleFilter());
            await expect(rows).toHaveCount(2);
            await idle(page);
            expect((await detects(page)).slice(1)).toEqual([{route: 'detect', query: '?filter_virtual=false', body: {filterVirtual: false}}]);
            expect(await page.evaluate(k => localStorage.getItem(k), key)).toBe('false');
        }, page => page.evaluate(k => localStorage.setItem(k, 'false'), key));
    });
}

type Box = {x: number; y: number; width: number; height: number};
const box = async (page: Page, selector: string): Promise<Box> => (await page.locator(selector).boundingBox())!;
const near = (a: Box, b: Box, what: string) => {
    for (const k of ['x', 'y', 'width', 'height'] as const) expect(Math.abs(a[k] - b[k]), `${what}: ${k}`).toBeLessThan(1);
};

test('T-PKG-12 zoom and pan of the image: the wheel zooms at the cursor, a drag pans while zoomed and does not move the tile, a double click resets, a drag at zoom 1 moves the tile; the controls keep their place and size', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2, slot: true}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        // cam0 searches and cam1 failed: the busy box and the error box show; the pause icon shows on each tile
        await page.evaluate(() => window['fake-host'].liveState(['cam0', 'cam1'], null, {cam0: 'adjusting', cam1: 'failed'}));
        await page.evaluate(() => window['fake-host'].pause());
        const controls = (id: string) => [`[data-tile="${id}"] .camera-tile-close`, `[data-tile="${id}"] .camera-settings-toggle`,
            `[data-tile="${id}"] [data-testid="camera-tile-paused"]`, `[data-testid="slot-${id}"]`,
            id === 'cam0' ? '[data-tile="cam0"] .camera-tile-busy' : '[data-tile="cam1"] .camera-tile-message'];
        const canvas = (id: string) => `canvas[data-camera-id="${id}"]`;
        for (const id of ['cam0', 'cam1']) for (const c of controls(id)) await expect(page.locator(c), c).toBeVisible();
        const tile0 = await box(page, '[data-tile="cam0"]');
        const tile1 = await box(page, '[data-tile="cam1"]');
        const before: Record<string, Box> = {};
        for (const id of ['cam0', 'cam1']) for (const c of [canvas(id), ...controls(id)]) before[c] = await box(page, c);

        for (const id of ['cam0', 'cam1']) {
            const c0 = before[canvas(id)];
            const at = {x: c0.x + 0.75 * c0.width, y: c0.y + 0.35 * c0.height};
            expect(await page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.tagName, [at.x, at.y]), `${id}: the cursor is on the image`).toBe('CANVAS');
            await page.mouse.move(at.x, at.y);
            await page.mouse.wheel(0, -400);
            await expect.poll(async () => (await box(page, canvas(id))).width / c0.width, `${id}: zoomed`).toBeGreaterThan(1.5);
            const c1 = await box(page, canvas(id));
            expect(Math.abs((at.x - c1.x) / c1.width - 0.75), `${id}: the point under the cursor stays (x)`).toBeLessThan(0.01);
            expect(Math.abs((at.y - c1.y) / c1.height - 0.35), `${id}: the point under the cursor stays (y)`).toBeLessThan(0.01);
            for (const c of controls(id)) near(await box(page, c), before[c], `${id}: ${c} while zoomed`);
        }

        // a drag while zoomed pans the image and does not move the tile
        const c0 = await box(page, canvas('cam0'));
        const from = {x: before[canvas('cam0')].x + 0.75 * before[canvas('cam0')].width, y: before[canvas('cam0')].y + 0.35 * before[canvas('cam0')].height};
        const dx = (tile1.x - tile0.x) || 100;
        const dy = (tile1.y - tile0.y) || 0;
        await page.mouse.move(from.x, from.y);
        await page.mouse.down();
        await page.mouse.move(from.x + dx / 2, from.y + dy / 2, {steps: 5});
        await page.mouse.move(from.x + dx, from.y + dy, {steps: 5});
        await page.mouse.up();
        const panned = await box(page, canvas('cam0'));
        expect(Math.abs(panned.x - c0.x - dx), 'the image moved with the drag (x)').toBeLessThan(2);
        expect(Math.abs(panned.y - c0.y - dy), 'the image moved with the drag (y)').toBeLessThan(2);
        near(await box(page, '[data-tile="cam0"]'), tile0, 'cam0: the tile did not move');
        near(await box(page, '[data-tile="cam1"]'), tile1, 'cam1: the tile did not move');
        for (const c of controls('cam0')) near(await box(page, c), before[c], `cam0: ${c} after the pan`);

        // a double click resets
        for (const id of ['cam0', 'cam1']) {
            const c = before[canvas(id)];
            await page.mouse.dblclick(c.x + 0.75 * c.width, c.y + 0.35 * c.height);
            await expect.poll(async () => (await box(page, canvas(id))).width, `${id}: reset`).toBeCloseTo(c.width, 0);
            near(await box(page, canvas(id)), c, `${id}: the image after the reset`);
        }

        // a drag at zoom 1 moves the tile: onto the other tile, the two swap
        await page.mouse.move(from.x, from.y);
        await page.mouse.down();
        await page.mouse.move(from.x + dx / 2, from.y + dy / 2, {steps: 5});
        await page.mouse.move(from.x + dx, from.y + dy, {steps: 5});
        await page.mouse.up();
        await expect.poll(async () => Math.round((await box(page, '[data-tile="cam0"]')).x), 'cam0: in the place of cam1').toBe(Math.round(tile1.x));
        // the grid puts cam0 at the drop at once; the swap moves cam1 one render later, with the transition of the grid
        await expect.poll(async () => Math.round((await box(page, '[data-tile="cam1"]')).x), 'cam1: in the place of cam0').toBe(Math.round(tile0.x));
        near(await box(page, '[data-tile="cam0"]'), tile1, 'cam0 after the drag');
        near(await box(page, '[data-tile="cam1"]'), tile0, 'cam1 after the drag');
    });
});

test('T-PKG-12 a tile with showLabel: false draws no label (the label of a FreeMoCap tile is in bottomLeft)', async () => {
    for (const labelOff of [false, true]) {
        await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1, labelOff}, async page => {
            await page.evaluate(() => window['fake-host'].detect());
            await idle(page);
            await expect.poll(() => page.evaluate(() => window['fake-host'].setTiles.some(s => s.cameraId === 'cam0' && s.tile))).toBe(true);
            const overlay = await page.evaluate(() => window['fake-host'].label('cam0'));
            expect([overlay.camera, overlay.frame], `labelOff ${labelOff}`).toEqual(labelOff ? [null, null] : ['cam0', 'F007']);
        });
    }
});

test('the stream icon of the primary Connect Cameras button is a mask in the on-primary colour, with no image painted behind it (ADR-B56B)', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        const icon = page.locator('.primary > .stream-icon');
        await expect(icon).toHaveCount(1);
        const style = await icon.evaluate(el => {
            const s = getComputedStyle(el);
            const probe = document.createElement('span');
            probe.style.color = 'var(--color-on-primary)';
            document.body.append(probe);
            const onPrimary = getComputedStyle(probe).color;
            probe.remove();
            return {image: s.backgroundImage, mask: s.maskImage || s.webkitMaskImage, colour: s.backgroundColor, onPrimary};
        });
        expect(style.image, 'no image under the mask: the colour fills only the shape').toBe('none');
        expect(style.mask, 'the icon is a mask (the build inlines the SVG)').toMatch(/^url\(/);
        expect(style.colour).toBe(style.onPrimary);
    });
});

test('the first detect of the overlay waits while the host blocks a detect, and goes one time when the block ends; a host with no detectBlocked field detects at once', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1, overlay: true, blocked: true}, async page => {
        await page.waitForTimeout(500);
        expect(await detects(page), 'no detect while blocked').toEqual([]);
        await page.evaluate(() => window['fake-host'].block(false));
        await expect.poll(async () => (await detects(page)).map(call => call.query)).toEqual(['']);
        await idle(page);
        await page.evaluate(() => window['fake-host'].block(true));
        await page.evaluate(() => window['fake-host'].block(false));
        await page.waitForTimeout(500);
        expect(await detects(page), 'one time: the list is no longer empty').toHaveLength(1);
    });
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1, overlay: true}, async page => {
        await expect.poll(async () => (await detects(page)).map(call => call.query), 'no field: as before').toEqual(['']);
    });
});

test('the Detect button is disabled while the host blocks a detect, and its tooltip says why; with the block cleared, and on a host with no detectBlocked field, it is enabled', async () => {
    const REASON = 'Detect is not available while a camera check runs';
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1, blocked: true}, async page => {
        const blocked = page.getByRole('button', {name: REASON});
        await expect(blocked).toBeDisabled();
        await page.locator('.tooltip-wrapper', {has: blocked}).hover();
        await expect(page.locator('.tooltip-wrapper', {has: blocked}).getByText(REASON), 'the tooltip').toBeVisible();
        await page.evaluate(() => window['fake-host'].block(false));
        await expect(page.getByRole('button', {name: 'Detect new cameras'})).toBeEnabled();
        await expect(page.getByRole('button', {name: REASON})).toHaveCount(0);
    });
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1}, async page => {
        await expect(page.getByRole('button', {name: 'Detect new cameras'}), 'no field').toBeEnabled();
    });
});

/** The colour that a token gives on the page. */
const colourOf = (page: Page, token: string) => page.evaluate(name => {
    const probe = document.createElement('span');
    probe.style.color = `var(${name})`;
    document.body.append(probe);
    const colour = getComputedStyle(probe).color;
    probe.remove();
    return colour;
}, token);

test('T-PRV-80 the start box: "Opening…" in the middle of the tile of a camera that starts, after Connect and in starting, "Waiting…" in waiting; it goes when the camera streams or fails', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        const box = (id: string) => page.locator(`[data-tile="${id}"]`).getByRole('status');
        await expect(box('cam0'), 'before Connect: no camera starts').toHaveCount(0);
        await page.getByRole('button', {name: 'Connect Cameras'}).click();
        await idle(page);
        for (const id of ['cam0', 'cam1']) await expect(box(id), `${id}: the apply answer, before the first live state`).toHaveText('Opening…');

        await page.evaluate(() => window['fake-host'].liveState(['cam0', 'cam1'], null, {cam0: 'starting', cam1: 'waiting'}));
        await expect(box('cam0')).toHaveText('Opening…');
        await expect(box('cam1')).toHaveText('Waiting…');
        const b = (await box('cam0').boundingBox())!;
        const tile = (await page.locator('[data-tile="cam0"]').boundingBox())!;
        expect(Math.abs(b.x + b.width / 2 - (tile.x + tile.width / 2)), 'in the middle, across').toBeLessThan(2);
        expect(Math.abs(b.y + b.height / 2 - (tile.y + tile.height / 2)), 'in the middle, down').toBeLessThan(2);
        expect(await box('cam0').evaluate(el => getComputedStyle(el).backgroundColor), 'the solid panel of the app').toBe(await colourOf(page, '--color-bg-secondary'));

        await page.evaluate(() => window['fake-host'].liveState(['cam0', 'cam1'], null, {cam0: 'ready', cam1: 'dead'}));
        for (const id of ['cam0', 'cam1']) await expect(box(id), `${id}: ready, dead`).toHaveCount(0);
        await expect(page.locator('[data-tile="cam1"]').getByRole('alert'), 'a failed camera keeps its error box').toBeVisible();
    });
});

test('T-REQ-222 an unplugged camera keeps its tile with the reason; when it comes back, one retry opens it and the tile streams again', async () => {
    test.setTimeout(60_000);
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 3}, async page => {
        const ids = ['cam0', 'cam1', 'cam2'];
        const applies = () => page.evaluate(() => window['fake-host'].calls.filter(call => call.route === 'apply')
            .map(call => call.body as {camera_configs: Record<string, {use_this_camera: boolean}>; retry_camera_ids?: string[]}));
        const tile = page.locator('[data-tile="cam1"]');
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await page.getByRole('button', {name: 'Connect Cameras'}).click();
        await idle(page);
        await page.evaluate(i => window['fake-host'].liveState(i, {device_changes: 0, detected_changes: 0}), ids);
        const before = (await applies()).length;

        await page.evaluate(() => window['fake-host'].unplug('cam1'));
        await page.evaluate(i => window['fake-host'].liveState(i, {device_changes: 1, detected_changes: 0}, {cam1: 'dead'}), ids);
        await expect.poll(async () => (await detects(page)).length).toBe(2);
        await idle(page);
        await page.waitForTimeout(500);
        await expect(tile.getByRole('alert'), 'the tile stays with its error').toContainText('Camera unplugged.');
        await expect(tile.getByRole('button', {name: /Retry/})).toBeVisible();
        expect((await cameras(page)).find(c => c.id === 'cam1')?.selected, 'its row stays ticked').toBe(true);
        expect((await applies()).length, 'no close').toBe(before);

        await page.evaluate(() => window['fake-host'].plug('cam1'));
        await page.evaluate(i => window['fake-host'].liveState(i, {device_changes: 2, detected_changes: 1}, {cam1: 'dead'}), ids);
        await expect.poll(async () => (await detects(page)).length).toBe(3);
        await expect.poll(async () => (await applies()).length, {timeout: 3000}).toBe(before + 1);
        const reopen = (await applies())[before];
        expect(reopen.retry_camera_ids, 'Update Cameras of camera 1').toEqual(['cam1']);
        expect(Object.entries(reopen.camera_configs).map(([id, c]) => [id, c.use_this_camera]), 'no close, no other open').toEqual([['cam1', true]]);
        await page.evaluate(i => window['fake-host'].liveState(i, {device_changes: 2, detected_changes: 2}, {cam1: 'starting'}), ids);
        await expect(tile.getByRole('status')).toHaveText('Opening…');
        await page.evaluate(i => window['fake-host'].liveState(i, {device_changes: 2, detected_changes: 2}), ids);
        await expect(tile.getByRole('alert')).toHaveCount(0);
        await expect(tile.getByRole('status')).toHaveCount(0);
        await page.waitForTimeout(1500);
        expect((await applies()).length, 'one change of the camera set: one request').toBe(before + 1);
    });
});

test('T-REQ-214 the USB link chip is next to the camera name, in the shared chip style; the line under the name holds only the settings', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        const row = page.locator('.camera-item-row').first();
        const chip = row.getByText('USB 3.0', {exact: true});
        await expect(chip).toHaveAttribute('title', 'Connected at USB 3.0 speed (5 Gbit/s or more)');
        await expect(chip).toHaveClass(/\binfo-chip\b/);
        const name = (await row.locator('.camera-row-name').boundingBox())!;
        const gear = (await row.locator('.camera-row-gear').boundingBox())!;
        const c = (await chip.boundingBox())!;
        expect(Math.abs(c.y + c.height / 2 - (name.y + name.height / 2)), 'on the line of the name').toBeLessThan(3);
        expect(c.x, 'right of the name').toBeGreaterThanOrEqual(name.x + name.width - 1);
        expect(c.x + c.width, 'left of the settings button').toBeLessThanOrEqual(gear.x + 1);
        // the whole chip, its bottom border too, is inside the one-line box of the name, which clips it
        const group = (await row.locator('.camera-row-name-group').boundingBox())!;
        expect([c.y >= group.y - 0.5, c.y + c.height <= group.y + group.height + 0.5, c.x >= group.x - 0.5, c.x + c.width <= group.x + group.width + 0.5],
            `the chip ${JSON.stringify(c)} is inside its group ${JSON.stringify(group)} (top, bottom, left, right)`).toEqual([true, true, true, true]);
        const style = await chip.evaluate(el => { const s = getComputedStyle(el); return [s.borderTopWidth, s.borderTopStyle, s.borderTopLeftRadius, s.whiteSpace]; });
        expect(style, 'the chip of the old FreeMoCap camera row').toEqual(['1px', 'solid', '4px', 'nowrap']);
        const values = row.locator('.camera-config-chip');
        expect(await values.count(), 'the settings').toBeGreaterThan(0);
        await expect(values.filter({hasText: 'USB 3'}), 'no link chip among the settings').toHaveCount(0);

        // a narrow list: the chip gives way, and the whole name stays (T-REQ-129)
        await page.locator('#list').evaluate(el => { el.style.width = '200px'; });
        const name2 = row.locator('.camera-row-name');
        expect(await name2.evaluate(el => el.scrollWidth <= el.clientWidth), 'the name is not cut').toBe(true);
        const hidden = await chip.evaluate(el => { const r = el.getBoundingClientRect();
            return document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) !== el; });
        expect(hidden, 'the chip is on the hidden second line').toBe(true);
    });
});

test('T-REQ-243 the row of a slow camera shows its rate in orange while it is slow; a camera with only dropped frames has no message', async () => {
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 3, rates: true}, async page => {
        await page.evaluate(() => {
            window['fake-host'].rate('cam0', {fps: 25.68, slow: true, dropped: 0});
            window['fake-host'].rate('cam1', {fps: 30, slow: false, dropped: 12});
        });   // cam2: no value yet
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await page.evaluate(() => window['fake-host'].liveState(['cam0', 'cam1', 'cam2']));
        const message = (i: number) => page.locator('.camera-item-row').nth(i).locator('.camera-message');
        await expect(message(0)).toHaveText('Only 25.7 of 30 fps. Try adding light.');
        await expect(message(0)).toHaveAttribute('title', 'If more light does not help, this camera may not support 30 fps.');
        await expect(message(0)).toHaveCSS('color', await colourOf(page, '--color-warning'));
        for (const i of [1, 2]) await expect(message(i)).toHaveText('');
        // the row reads the rate each 3 s
        await page.evaluate(() => window['fake-host'].rate('cam0', {fps: 29.97, slow: false, dropped: 0}));
        await expect(message(0), 'the camera is fast again').toHaveText('');
    });
});

const INTEL = {number: 1, name: 'Intel xHCI'}, ASMEDIA = {number: 2, name: 'ASMedia xHCI'};
const USB = {cam0: {...INTEL, port: 2}, cam1: {...INTEL, port: 2}, cam2: {...INTEL, port: 3}, cam3: {...ASMEDIA, port: 2}};

test('T-REQ-244 the chip "Controller N": its tooltip names only the cameras on the same port of the same controller; it is disabled during a recording; a host with no USB route has no button', async () => {
    const chips = (page: Page) => page.locator('.camera-item-row .camera-settings-line').getByText(/^Controller \d$/);
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 4, usb: USB, usbTree: true}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await expect(chips(page)).toHaveText(['Controller 1', 'Controller 1', 'Controller 1', 'Controller 2']);
        const tooltips = (end: string) => [
            `USB controller 1: Intel xHCI. Shares its PC port with Cam 1 · Camera 1. ${end}`,
            `USB controller 1: Intel xHCI. Shares its PC port with Cam 0 · Camera 0. ${end}`,
            `USB controller 1: Intel xHCI. No other camera shares its PC port. ${end}`,
            `USB controller 2: ASMedia xHCI. No other camera shares its PC port. ${end}`];
        for (const [i, title] of tooltips('Click to see all USB connections.').entries()) await expect(chips(page).nth(i)).toHaveAttribute('title', title);
        await page.evaluate(() => window['fake-host'].record(true));
        for (const [i, title] of tooltips('Stop the recording first').entries()) {
            await expect(chips(page).nth(i)).toBeDisabled();
            await expect(chips(page).nth(i)).toHaveAttribute('title', title);
        }
        await page.evaluate(() => window['fake-host'].record(false));
        await chips(page).first().click();
        await expect(page.getByRole('dialog', {name: 'USB connections'})).toBeVisible();
        await expect(page.locator('.selected-camera-settings'), 'the click opens no settings').toHaveCount(0);
    });
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 1, usb: USB}, async page => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await expect(chips(page)).toHaveCount(1);
        await expect(page.getByRole('button', {name: 'Controller 1'})).toHaveCount(0);
    });
});

const usbNode = (kind: string, fields: Partial<UsbNode> = {}): UsbNode =>
    ({kind, name: null, number: null, link: null, camera: false, camera_id: null, problem: false, count: null, bandwidth: null, children: [], ...fields});
const usbCamera = (id: string, link = 'USB 3') => usbNode('device', {name: `the device ${id}`, link, camera: true, camera_id: id});

test('T-REQ-245 the USB pop-up: the tree of the server; a hub on a PC port with a camera out of bandwidth is marked and its free ports are gray; it reads again at a plug; a failed request shows its text', async () => {
    const tree = [
        usbNode('controller', {name: 'Intel xHCI', number: 1, children: [
            usbNode('hub', {name: 'Full hub', link: 'USB 3', children: [usbCamera('cam0'), usbCamera('cam1'), usbNode('free', {count: 2}),
                usbNode('hub', {name: 'Inner hub', link: 'USB 2', children: [usbNode('free', {count: 1})]})]}),
            usbNode('hub', {name: 'Other hub', link: 'USB 3', children: [usbNode('free', {count: 4})]}),
            usbCamera('cam2', 'USB 2'), usbNode('free', {count: 3})]}),
        usbNode('controller', {name: 'ASMedia xHCI', number: 2, children: [
            usbNode('device', {name: 'Keyboard', link: 'USB 1'}), usbNode('device', {name: 'Unknown device', problem: true})]}),
    ];
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 3, usb: USB, usbTree: true}, async page => {
        const live = (changes: number, detected: number) => page.evaluate(([device_changes, detected_changes]) => window['fake-host'].liveState(['cam0', 'cam1', 'cam2'],
            {device_changes, detected_changes}, {cam1: 'failed', cam2: 'failed'}, {
                cam1: {stage: 'open', code: 'usb-bandwidth', reason: 'no bandwidth'}, cam2: {stage: 'open', code: 'camera-in-use', reason: 'in use'},
            } as never), [changes, detected]);
        await page.evaluate(nodes => window['fake-host'].usbNodes(nodes), tree);
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await live(0, 0);
        await page.getByRole('button', {name: 'Controller 1'}).first().click();
        const dialog = page.getByRole('dialog', {name: 'USB connections'});
        const nodes = dialog.locator('.usb-tree-node');
        // each box with its texts, in the order of the tree
        await expect(nodes).toHaveText([
            'Controller 1Intel xHCI',
            'Full hubUSB 3.0Out of bandwidth', 'Cam 0 · Camera 0USB 3.0', 'Cam 1 · Camera 1USB 3.0USB port out of bandwidth. Try another PC port.', '2 free ports',
            'Inner hubUSB 2.0', '1 free port',
            'Other hubUSB 3.0', '4 free ports',
            'Cam 2 · Camera 2USB 2.0In use by another program. Close that program, then retry.', '3 free ports',
            'Controller 2ASMedia xHCI', 'KeyboardUSB 1.0', 'Unknown deviceWindows cannot read this device. Plug it in again.',
        ]);
        const depth = (text: string) => nodes.filter({hasText: text}).evaluate(e => {
            let n = 0;
            for (let p = e.parentElement!.closest('.usb-tree-children'); p; p = p.parentElement!.closest('.usb-tree-children')) n++;
            return n;
        });
        expect([await depth('Controller 1'), await depth('Full hub'), await depth('Inner hub'), await depth('1 free port')], 'the place in the tree').toEqual([0, 1, 2, 3]);
        const marked = (name: string) => nodes.evaluateAll((all, c) => all.filter(e => e.classList.contains(c)).map(e => e.querySelector('.usb-tree-name')!.textContent), name);
        expect(await marked('usb-tree-camera')).toEqual(['Cam 0 · Camera 0', 'Cam 1 · Camera 1', 'Cam 2 · Camera 2']);
        expect(await marked('usb-tree-failed'), 'the inner hub is not on a PC port').toEqual(['Full hub', 'Cam 1 · Camera 1', 'Cam 2 · Camera 2', 'Unknown device']);
        expect(await marked('usb-tree-no-room'), 'all that is in the full hub').toEqual(['Cam 0 · Camera 0', 'Cam 1 · Camera 1', '2 free ports', 'Inner hub', '1 free port']);
        for (const text of ['2 free ports', '1 free port']) await expect(nodes.filter({hasText: text}), `${text}: gray`).toHaveCSS('color', await colourOf(page, '--color-text-muted'));
        for (const text of ['4 free ports', '3 free ports']) await expect(nodes.filter({hasText: text}), `${text}: green`).toHaveCSS('color', await colourOf(page, '--color-success'));

        // a plug: the tree is read again
        await page.evaluate(all => window['fake-host'].usbNodes(all), [usbNode('controller', {name: 'Intel xHCI', number: 1, children: [usbNode('free', {count: 9})]})]);
        await page.waitForTimeout(300);
        await expect(nodes, 'no read with no change').toHaveCount(14);
        await live(1, 0);
        await expect(nodes).toHaveText(['Controller 1Intel xHCI', '9 free ports']);
        await idle(page);

        await page.evaluate(() => window['fake-host'].usbNodes(null));
        await live(2, 1);
        await expect(dialog.getByRole('alert')).toHaveText('Could not read the USB connections.');
        await idle(page);
        await page.evaluate(nodes => window['fake-host'].usbNodes(nodes), tree);
        await live(3, 2);
        await expect(nodes, 'the next read is good').toHaveCount(14);
        await expect(dialog.getByRole('alert')).toHaveCount(0);
    });
});

test('T-REQ-269 the USB pop-up: the bandwidth that each camera and each hub on a PC port reserves, and what the port has; it reads again when a camera starts; a tree with no figure keeps its texts and reads only at a plug; no read during a recording, and one read at its end; a camera that reserves nothing has no such text', async () => {
    const figures = (reserved_bps: number, largest_bps: number, limit_bps: number | null = null) => ({reserved_bps, largest_bps, limit_bps});
    const MBIT = 1_000_000;
    const tree = (second: number) => [usbNode('controller', {name: 'Intel xHCI', number: 1, children: [
        usbNode('hub', {name: 'Full hub', link: 'USB 2', bandwidth: figures(184.32 * MBIT + second, 391.68 * MBIT, 330 * MBIT), children: [
            {...usbCamera('cam0', 'USB 2'), bandwidth: figures(184.32 * MBIT, 195.84 * MBIT)},
            {...usbCamera('cam1', 'USB 2'), bandwidth: figures(second, 195.84 * MBIT)}, usbNode('free', {count: 2})]}),
        usbNode('hub', {name: 'Empty hub', link: 'USB 3', bandwidth: figures(0, 0, 3600 * MBIT)}),
        {...usbCamera('cam2'), bandwidth: figures(655.36 * MBIT, 3145.728 * MBIT, 3600 * MBIT)},
        usbNode('device', {name: 'Keyboard', link: 'USB 1'})]})];
    const noFigure = [usbNode('controller', {name: 'Intel xHCI', number: 1, children: [usbCamera('cam0'), usbCamera('cam1'), usbCamera('cam2')]})];
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 3, usb: USB, usbTree: true}, async page => {
        const live = (second: string) => page.evaluate(state => window['fake-host'].liveState(['cam0', 'cam1', 'cam2'], {device_changes: 0, detected_changes: 0}, {cam1: state}), second);
        const reads = () => page.evaluate(() => window['fake-host'].calls.filter(call => call.route === 'usb').length);
        const give = (nodes: UsbNode[]) => page.evaluate(all => window['fake-host'].usbNodes(all), nodes);
        await give(tree(0));
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
        await live('starting');
        await page.getByRole('button', {name: 'Controller 1'}).first().click();
        const dialog = page.getByRole('dialog', {name: 'USB connections'});
        const nodes = dialog.locator('.usb-tree-node');
        const help = dialog.getByText('A camera reserves bandwidth while it runs, often more than it uses. When a PC port has too little left, the next camera cannot start.');
        const texts = (hub: string, second: string) => [
            'Controller 1Intel xHCI',
            `Full hubUSB 2.0Cameras here reserve ${hub} of about 330 Mbit/sTogether they can reserve up to 392 Mbit/s, so they may not all run at once`,
            'Cam 0 · Camera 0USB 2.0Reserves 184 Mbit/s now, 196 at most', `Cam 1 · Camera 1USB 2.0${second}`, '2 free ports',
            'Empty hubUSB 3.0This PC port has about 3600 Mbit/s',
            'Cam 2 · Camera 2USB 3.0Reserves 655 Mbit/s now, 3146 at mostThis PC port has about 3600 Mbit/s',
            'KeyboardUSB 1.0'];
        await expect(nodes).toHaveText(texts('184', 'Reserves up to 196 Mbit/s when it runs'));
        await expect(help).toBeVisible();
        expect(await reads()).toBe(1);

        // the second camera starts: the pop-up reads again with no plug
        await give(tree(81.92 * MBIT));
        await live('ready');
        await expect(nodes).toHaveText(texts('266', 'Reserves 82 Mbit/s now, 196 at most'));
        expect(await reads()).toBe(2);

        // during a recording the server refuses the read
        await page.evaluate(() => window['fake-host'].record(true));
        await live('recording');
        await page.waitForTimeout(300);
        expect(await reads(), 'no read during a recording').toBe(2);
        // its end reads again, also with no change of a state. A camera with no isochronous endpoint reserves nothing
        await give([usbNode('controller', {name: 'Intel xHCI', number: 1, children: [
            usbNode('hub', {name: 'Hub', link: 'USB 2', bandwidth: figures(0, 0, 330 * MBIT), children: [{...usbCamera('cam0', 'USB 2'), bandwidth: figures(0, 0)}]}),
            {...usbCamera('cam2'), bandwidth: figures(0, 0, 3600 * MBIT)}]})]);
        await page.evaluate(() => window['fake-host'].record(false));
        await expect(nodes).toHaveText(['Controller 1Intel xHCI', 'HubUSB 2.0This PC port has about 330 Mbit/s', 'Cam 0 · Camera 0USB 2.0',
            'Cam 2 · Camera 2USB 3.0This PC port has about 3600 Mbit/s']);
        expect(await reads()).toBe(3);

        // no figure, as on Windows: each read sends a request to each hub, so a change of a state reads nothing
        await give(noFigure);
        await live('starting');
        await expect(nodes).toHaveText(['Controller 1Intel xHCI', 'Cam 0 · Camera 0USB 3.0', 'Cam 1 · Camera 1USB 3.0', 'Cam 2 · Camera 2USB 3.0']);
        await expect(help).toHaveCount(0);
        await live('ready');
        await page.waitForTimeout(300);
        expect(await reads(), 'no read with no figure').toBe(4);
    });
});

test('T-UNX-238 the note about two identical cameras: shown once, after a recording, gone after it is closed, and not shown again after a restart', async () => {
    const note = (page: Page) => page.getByRole('alert').filter({hasText: 'Two identical cameras are connected, so SkellyCam now tells them apart by USB port. Calibrate again, and keep each camera in its port.'});
    const options = {settingsKey: 'freemocap-camera-settings', cameras: 2};
    const detect = async (page: Page) => {
        await page.evaluate(() => window['fake-host'].detect());
        await idle(page);
    };
    await withPage(options, async page => {
        await detect(page);
        await expect(page.getByText('Camera 0').first()).toBeVisible();
        await expect(note(page), 'no camera has another ID').toHaveCount(0);

        await page.evaluate(() => { window['fake-host'].rename('cam0', 'port0'); window['fake-host'].record(true); });
        await detect(page);
        expect((await cameras(page)).map(c => c.id)).toEqual(['port0', 'cam1']);
        await expect(note(page), 'not during a recording').toHaveCount(0);
        await page.evaluate(() => window['fake-host'].record(false));
        await expect(note(page)).toBeVisible();

        await note(page).getByRole('button', {name: 'Dismiss'}).click();
        await expect(note(page)).toHaveCount(0);
        await detect(page);
        await expect(note(page), 'the server still gives the ID before').toHaveCount(0);

        await page.reload();
        await page.evaluate(o => window['fake-host'].start(o), options);
        await page.evaluate(() => window['fake-host'].rename('cam0', 'port0'));
        await detect(page);
        expect((await cameras(page)).map(c => c.id)).toEqual(['port0', 'cam1']);
        await expect(note(page), 'after a restart of the app').toHaveCount(0);
    });
});

test('T-REQ-281 a camera in use by a program: the screen asks one time for each failure, and the row, the tile and the USB pop-up name the program as plain text; with no name, no route or an error the text of before stays', async () => {
    const NAMED = 'In use by <b>obs</b> $t(x). Close that program, then retry.', UNNAMED = 'In use by another program. Close that program, then retry.';
    const busy = {stage: 'open', code: 'camera-in-use', reason: 'in use by another program'};
    const show = (page: Page, states: Record<string, string>, failures: Record<string, object>) => page.evaluate(([s, f]) =>
        window['fake-host'].liveState(['cam0', 'cam1'], null, s as never, f as never), [states, failures] as const);
    const row = (page: Page, i: number) => page.locator('.camera-item-row').nth(i);
    const asked = (page: Page) => page.evaluate(() => window['fake-host'].calls.filter(call => call.route === 'holders').length);
    const start = async (page: Page) => { await page.evaluate(() => window['fake-host'].detect()); await idle(page); };
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2, usb: USB, usbTree: true, holders: true}, async page => {
        await page.evaluate(nodes => window['fake-host'].usbNodes(nodes), [usbNode('controller', {name: 'Intel xHCI', number: 1, children: [usbCamera('cam1')]})]);
        await page.evaluate(() => window['fake-host'].programs({cam1: '<b>obs</b> $t(x)'}));
        await start(page);
        await show(page, {cam0: 'failed'}, {cam0: {stage: 'open', code: 'no-access', reason: 'no access'}});
        await expect(row(page, 0)).toContainText('No permission to use this camera.');
        expect(await asked(page), 'another failure asks nothing').toBe(0);

        await show(page, {cam1: 'failed'}, {cam1: busy});
        await expect(row(page, 1)).toContainText(NAMED);
        await expect(page.locator('#grid').getByText(NAMED)).toBeVisible();
        for (let i = 0; i < 3; i++) await show(page, {cam1: 'failed'}, {cam1: {...busy}});  // each server state has new objects
        await page.getByRole('button', {name: 'Controller 1'}).first().click();
        await expect(page.getByRole('dialog', {name: 'USB connections'})).toContainText(NAMED);
        await page.keyboard.press('Escape');
        expect(await asked(page)).toBe(1);
        expect(JSON.stringify(await page.evaluate(() => window['fake-host'].store())), 'the name is not in the store').not.toContain('obs</b>');

        // a retry that fails again: the old name goes, and the screen asks again
        await page.evaluate(() => window['fake-host'].programs({}));
        await show(page, {cam1: 'starting'}, {});
        await expect(row(page, 1)).not.toContainText('In use by');
        await show(page, {cam1: 'failed'}, {cam1: busy});
        await expect(row(page, 1)).toContainText(UNNAMED);
        await expect.poll(() => asked(page)).toBe(2);
        await expect(row(page, 1)).toContainText(UNNAMED);

        // a retry with no other state between: the answer of the server has the same failure again (it samples its state each second)
        await page.evaluate(() => window['fake-host'].programs({cam1: 'obs'}));
        await show(page, {cam1: 'starting'}, {});
        await show(page, {cam1: 'failed'}, {cam1: busy});
        await expect(row(page, 1)).toContainText('In use by obs.');
        await page.evaluate(() => window['fake-host'].programs({cam1: 'zoom'}));
        await page.evaluate(f => window['fake-host'].retry(['cam1'], f as never), {cam1: busy});
        await expect(row(page, 1)).toContainText('In use by zoom.');
        expect(await asked(page)).toBe(4);
        await page.evaluate(() => window['fake-host'].programs({cam1: 'cheese'}));
        await page.evaluate(() => window['fake-host'].rerender());  // the host makes a new `server`
        await page.evaluate(f => window['fake-host'].retry(['cam0'], f as never), {});  // an apply that did not send the camera
        await idle(page);
        await expect(row(page, 1)).toContainText('In use by zoom.');
        expect(await asked(page)).toBe(4);

        // a process of an earlier SkellyCam still has the camera
        await page.evaluate(() => window['fake-host'].programs({cam1: null}));
        await page.evaluate(f => window['fake-host'].retry(['cam1'], f as never), {cam1: busy});
        await expect(row(page, 1)).toContainText('Still closing from before. Wait a moment, then retry.');
        expect(await asked(page)).toBe(5);

        await page.evaluate(() => window['fake-host'].programs(null));  // the request fails
        await show(page, {cam1: 'starting'}, {});
        await show(page, {cam1: 'failed'}, {cam1: busy});
        await expect.poll(() => asked(page)).toBe(6);
        await expect(row(page, 1)).toContainText(UNNAMED);
    });
    await withPage({settingsKey: 'freemocap-camera-settings', cameras: 2}, async page => {
        await start(page);
        await show(page, {cam1: 'failed'}, {cam1: busy});
        await expect(row(page, 1), 'a host with no such call').toContainText(UNNAMED);
    });
});

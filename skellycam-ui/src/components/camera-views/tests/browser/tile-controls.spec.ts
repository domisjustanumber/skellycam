// Component tests T-PRV-59, T-PRV-60 and T-PRV-61 of the step 4b preview (specs/preview-4b.md 5.6): the request of the
// owner of 2026-12-08. The search box "Auto setting exposure..." over the full image; the red error box of a failed
// camera with Retry and Close; the X at the top left of each tile. T-PRV-62 and T-PRV-64: the later requests of
// 2026-12-08: the X built as the settings button, the UI face of freemocap-ui and the spacing of the error box.
// Fake rings; the server scripts the states.
import {expect} from '@playwright/test';
import type {Locator, Page} from '@playwright/test';
import {describe, requirePreviewTiles, test, waitDrawn, watch} from './preview-kit.ts';
import type {PreviewKit} from './preview-kit.ts';

const A = {id: 'fa', number: 1, index: 3, name: 'Alpha cam'};
const B = {id: 'fb', number: 2, index: 8, name: 'Beta cam'};
const label = (c: typeof A) => `Camera ${c.index} · ${c.name}`;

const cell = (page: Page, id: string) => page.locator(`[data-tile="${id}"]`);

async function openTwo(preview: PreviewKit) {
    const cams = [A, B];
    const server = await preview.server({cameras: cams.map(c => ({id: c.id, number: c.number, index: 90 + c.number, name: c.name})), fps: 30});
    const win = await preview.open(server, cams.map(({id, index, name}) => ({id, index, name})));
    await requirePreviewTiles(win.page);
    await waitDrawn(win.page, cams.map(c => c.id));
    return {server, win, page: win.page};
}

/** The box of a locator, relative to the box of its tile cell. */
async function boxIn(item: Locator, tile: Locator) {
    const [b, t] = [await item.boundingBox(), await tile.boundingBox()];
    expect(b && t, 'both boxes').toBeTruthy();
    return {x: b!.x - t!.x, y: b!.y - t!.y, width: b!.width, height: b!.height, tileWidth: t!.width, tileHeight: t!.height};
}

test('T-PRV-59 the search box: "Auto setting exposure..." over the full image, only while that camera is adjusting', async ({preview}) => {
    const {server, win, page} = await openTwo(preview);
    // the screenshots are for the review only (UIPREV_SHOTS); the rate text at the bottom right is T-PRV-58
    await page.screenshot({path: process.env.UIPREV_SHOTS ? `${process.env.UIPREV_SHOTS}/item4_fps_bottom_right.png` : test.info().outputPath('live.png')});
    await server.command({cmd: 'set_state', camera: A.id, state: 'adjusting'});
    const box = cell(page, A.id).locator('.camera-tile-search');
    await expect(box).toHaveText('Auto setting exposure...');
    await page.screenshot({path: process.env.UIPREV_SHOTS ? `${process.env.UIPREV_SHOTS}/item1_search_box.png` : test.info().outputPath('search.png')});
    await expect(box).toHaveAttribute('role', 'status');
    await expect(cell(page, B.id).locator('.camera-tile-search'), 'only the searching camera').toHaveCount(0);
    const b = await boxIn(box, cell(page, A.id));
    expect(b.width * b.height, 'a text box, not a layer over the tile').toBeLessThan(b.tileWidth * b.tileHeight / 4);
    // nothing covers the image: the canvas is the top element at the barcode row and at the corners of the box
    const covered = await page.evaluate(id => {
        const c = document.querySelector<HTMLCanvasElement>(`canvas[data-camera-id="${id}"]`)!.getBoundingClientRect();
        const points = [[c.left + c.width * 0.3, c.top + c.height * 0.2], [c.left + c.width * 0.7, c.top + c.height * 0.8], [c.left + c.width / 2, c.top + c.height * 0.25]];
        return points.filter(([x, y]) => document.elementFromPoint(x, y)?.tagName !== 'CANVAS').length;
    }, A.id);
    expect(covered, 'no layer dims the image').toBe(0);
    const caps = await watch(win, [A.id], 1000);
    expect(caps.some(k => describe(k.tiles[A.id]).startsWith(`camera ${A.number} frame`)), 'the image of A shows during the search').toBe(true);
    await server.command({cmd: 'set_state', camera: A.id, state: 'checking'});
    await expect(box, 'the box goes when the search ends').toHaveCount(0);
});

test('T-PRV-60 a failed camera: a red error box in the middle with its reason, Retry and Close', async ({preview}) => {
    const {server, page} = await openTwo(preview);
    await page.evaluate(() => window.preview.captureApplies());
    await server.command({cmd: 'set_state', camera: B.id, state: 'failed', failure: {stage: 'open', reason: 'the camera did not answer'}});
    const box = cell(page, B.id).locator('.camera-tile-error');
    await expect(box).toHaveAttribute('role', 'alert');
    await expect(box).toContainText('Failed: open: the camera did not answer');
    await expect(cell(page, A.id).locator('.camera-tile-error'), 'only the failed camera').toHaveCount(0);
    const b = await boxIn(box, cell(page, B.id));
    expect(Math.abs(b.x + b.width / 2 - b.tileWidth / 2), 'in the middle across').toBeLessThanOrEqual(b.tileWidth * 0.05);
    expect(Math.abs(b.y + b.height / 2 - b.tileHeight / 2), 'in the middle down').toBeLessThanOrEqual(b.tileHeight * 0.05);
    const [r, g, bl] = (await box.evaluate(e => getComputedStyle(e).backgroundColor)).match(/\d+/g)!.map(Number);
    expect(r - Math.max(g, bl), `a red box (${r}, ${g}, ${bl})`).toBeGreaterThan(60);
    await page.screenshot({path: process.env.UIPREV_SHOTS ? `${process.env.UIPREV_SHOTS}/item2_failed_box.png` : test.info().outputPath('failed.png')});

    const retry = box.getByRole('button', {name: `Retry ${label(B)}`});
    await retry.click();
    await expect.poll(() => page.evaluate(() => window.preview.applies.length), {message: 'Retry sends one apply request'}).toBe(1);
    const [apply] = await page.evaluate(() => window.preview.applies);
    expect(Object.keys(apply.camera_configs), 'the "Update Cameras" request for that one camera').toEqual([B.id]);
    expect(apply.camera_configs[B.id].use_this_camera).toBe(true);
    expect(apply.retry_camera_ids).toEqual([B.id]);
    // the retried camera waits for the live state (no box), and the next live state fails it again
    await server.command({cmd: 'set_state', camera: B.id, state: 'failed', failure: {stage: 'open', reason: 'no answer again'}});
    await expect(box).toContainText('Failed: open: no answer again');

    await box.getByRole('button', {name: `Close ${label(B)}`}).click();
    await expect.poll(() => page.evaluate(id => window.preview.selection().find(c => c.id === id), B.id), {message: 'Close unticks B'})
        .toEqual({id: B.id, selected: false, pending: true});
    expect((await page.evaluate(id => window.preview.selection().find(c => c.id === id), A.id))?.selected, 'A stays ticked').toBe(true);
});

test('T-PRV-61 each tile has an X at the top left in each state; it unticks its camera, also from the keyboard', async ({preview}) => {
    const {server, page} = await openTwo(preview);
    const xOf = (c: typeof A) => cell(page, c.id).locator('button.camera-tile-close');
    for (const state of ['ready', 'checking', 'too_slow', 'adjusting', 'starting', 'failed']) {
        await server.command({cmd: 'set_state', camera: A.id, state});
        if (state === 'starting') await server.command({cmd: 'stop_writer', camera: A.id});
        const x = xOf(A);
        await expect(x, `the X of A in ${state}`).toBeVisible();
        await expect(x).toHaveAccessibleName(`Close ${label(A)}`);
        const b = await boxIn(x, cell(page, A.id));
        expect(b.x <= 8 && b.y <= 8, `the X is at the top left in ${state} (${b.x}, ${b.y})`).toBe(true);
        // visible with no hover: the X is the top element at its centre, at full opacity
        const top = await x.evaluate(e => {
            const r = e.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            let o = 1;
            for (let n: Element | null = e; n; n = n.parentElement) o *= Number(getComputedStyle(n).opacity);
            return {hit: !!hit && e.contains(hit), opacity: o};
        });
        expect(top, `the X shows without a hover in ${state}`).toEqual({hit: true, opacity: 1});
    }
    await page.screenshot({path: process.env.UIPREV_SHOTS ? `${process.env.UIPREV_SHOTS}/item3_close_x.png` : test.info().outputPath('x.png')});
    // the keyboard: focus and Enter
    await xOf(B).focus();
    await page.keyboard.press('Enter');
    await expect.poll(() => page.evaluate(id => window.preview.selection().find(c => c.id === id), B.id), {message: 'Enter on the X unticks B'})
        .toEqual({id: B.id, selected: false, pending: true});
    // a click on the X of A (failed): it unticks A as well
    await xOf(A).click();
    await expect.poll(() => page.evaluate(id => window.preview.selection().find(c => c.id === id)?.selected, A.id)).toBe(false);
});

test('T-PRV-62 the X is built as the settings button of the tile: the same component, size, icon size and look', async ({preview}) => {
    const {page} = await openTwo(preview);
    const tile = cell(page, A.id);
    const [x, settings] = [tile.locator('button.camera-tile-close'), tile.locator('button.camera-settings-toggle')];
    const look = (b: Locator) => b.evaluate(e => {
        const [s, icon] = [getComputedStyle(e), e.querySelector('.icon')!];
        const i = getComputedStyle(icon);
        const [r, ir] = [e.getBoundingClientRect(), icon.getBoundingClientRect()];
        return {classes: [...e.classList].filter(c => !['camera-tile-close', 'camera-settings-toggle'].includes(c)).sort(),
            size: [r.width, r.height], radius: s.borderRadius, background: s.backgroundColor, padding: s.padding,
            icon: [ir.width, ir.height], iconClasses: [...icon.classList].filter(c => !c.endsWith('-icon')).sort(),
            iconFit: i.backgroundSize, filter: i.filter, mask: i.maskImage};
    });
    const xLook = await look(x);
    expect(xLook, 'the X has the classes and the look of the settings button').toEqual(await look(settings));
    expect([xLook.size, xLook.icon, xLook.mask], 'a 28 px button with a 20 px icon, no mask').toEqual([[28, 28], [20, 20], 'none']);
    await expect(x.locator('.icon'), 'the close icon').toHaveClass(/\bclose-icon\b/);
    const hoverBackground = async (b: Locator) => (await b.hover(), b.evaluate(e => getComputedStyle(e).backgroundColor));
    expect(await hoverBackground(x), 'the hover shade of the settings button').toBe(await hoverBackground(settings));
    await page.mouse.move(0, 0);
    await page.screenshot({path: process.env.UIPREV_SHOTS ? `${process.env.UIPREV_SHOTS}/item5_x_as_settings.png` : test.info().outputPath('x-look.png')});
});

test('T-PRV-64 the tile texts take the UI face of freemocap-ui; the error box has white text, 18 px lines, its buttons a blank line below', async ({preview}) => {
    const {server, page} = await openTwo(preview);
    const sans = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--font-sans').trim());
    expect(sans, 'the font variable of freemocap-ui').toBe(`'Inter Variable', sans-serif`);
    const style = (l: Locator) => l.evaluate(e => {
        const s = getComputedStyle(e);
        return {family: s.fontFamily, size: s.fontSize, weight: s.fontWeight, color: s.color, lineHeight: s.lineHeight};
    });
    const ui = {family: '"Inter Variable", sans-serif', size: '12px', weight: '500', color: 'rgb(255, 255, 255)'};
    await server.command({cmd: 'set_state', camera: A.id, state: 'adjusting'});
    const search = cell(page, A.id).locator('.camera-tile-search');
    await expect(search).toBeVisible();
    expect(await style(search), 'the search box: the UI text of freemocap-ui, white').toMatchObject(ui);
    expect(await search.evaluate(e => getComputedStyle(e).backgroundColor)).toBe('rgba(0, 0, 0, 0.75)');
    await expect.poll(() => page.evaluate(() => [...document.fonts].some(f => f.family === 'Inter Variable' && f.status === 'loaded')),
        {message: 'the bundled face is loaded'}).toBe(true);
    const canvas = await page.evaluate(id => {
        const c = document.querySelector<HTMLCanvasElement>(`canvas[data-camera-id="${id}"]`)!;
        const ctx = c.getContext('2d')!;
        return {font: ctx.font, dpr: devicePixelRatio, digits: [...'0123456789'].map(d => ctx.measureText(d).width)};
    }, A.id);
    expect(canvas.font, 'the canvas text: the same face and weight').toBe(`500 ${12 * canvas.dpr}px "Inter Variable", sans-serif`);
    expect(new Set(canvas.digits).size, `tabular digits: one width (${canvas.digits.join(', ')})`).toBe(1);

    await server.command({cmd: 'set_state', camera: B.id, state: 'failed', failure: {stage: 'open', reason: 'the camera did not answer'}});
    const box = cell(page, B.id).locator('.camera-tile-error');
    const reason = box.locator(':scope > p');
    await expect(reason).toHaveText('Failed: open: the camera did not answer');
    expect(await style(reason), 'white UI text, 18 px lines').toEqual({...ui, lineHeight: '18px'});
    const [text, buttons] = [await reason.boundingBox(), await box.locator('.camera-tile-error-buttons').boundingBox()];
    expect(buttons!.y - (text!.y + text!.height), 'the buttons below, a blank line apart').toBeGreaterThanOrEqual(18);
    for (const button of await box.getByRole('button').all()) {
        await expect(button, 'a secondary button sm').toHaveClass(/\bbutton\b.*\bsm\b.*\bsecondary\b/);
        expect(await style(button.locator('p')), 'its text: text md').toMatchObject({size: '12px', weight: '500'});
    }
    await page.screenshot({path: process.env.UIPREV_SHOTS ? `${process.env.UIPREV_SHOTS}/item6_text_styles.png` : test.info().outputPath('text-styles.png')});
});

// ui-browser tests of the focus and gain controls of step 3c (specs/camera-requests.md 1.8): T-REQ-174 (the focus
// mode and its slider, a camera with no focus, a recording), T-REQ-175 (the gain row in MANUAL and in AUTO), T-REQ-176 (the
// warning messages of focus and gain), and the store and request parts of T-REQ-172, T-REQ-177 and T-REQ-181 through the
// real reducer and thunk. The harness page `camera-list` with fake cameras in the store and a fake live
// state; the apply route answers only when the test releases it.
import {expect, test} from '@playwright/test';
import type {ElectronApplication, Locator, Page} from '@playwright/test';
import {mkdtempSync, rmSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {launch, runLogged} from '@skellycam/player/tests/browser/harness.ts';

async function withPage(run: (page: Page) => Promise<void>): Promise<void> {
    const root = mkdtempSync(path.join(os.tmpdir(), 'skellycam-camera-list-'));
    let app: ElectronApplication | null = null;
    try {
        const launched = await launch(path.join(root, 'recordings'), 'camera-list');
        app = launched.app;
        await launched.page.setViewportSize({width: 1280, height: 900});
        await runLogged('camera-list', launched.page, run);
    } finally {
        await app?.close();
        rmSync(root, {recursive: true, force: true});
    }
}

const row = (page: Page, i: number): Locator => page.locator('.camera-item-row').nth(i);
const modal = (page: Page): Locator => page.locator('.camera-settings-modal');
const openBox = (page: Page, i: number) => row(page, i).locator('button.camera-settings-toggle').dispatchEvent('click');
const sent = (page: Page) => page.evaluate(() => window['camera-list'].sentApplies() as unknown as {camera_configs: Record<string, {focus?: number | 'auto' | null}>}[]);

/** The button of a choice of the box, for example the focus mode; its first text is the choice that is set. */
const choice = (page: Page, label: string): Locator => modal(page).getByRole('button', {name: label, exact: true});
/** The value of a control at the left of its slider, or alone when the user does not set it. */
const valueOf = (page: Page, label: string): Locator => modal(page)
    .locator('.text-input-container', {has: page.locator('.settings-row-label.camera-control-line', {hasText: new RegExp(`^${label}$`)})})
    .locator('.camera-control-value');

const idle = (page: Page) => expect.poll(() => page.evaluate(() => window['camera-list'].loading())).toBe(0);

const FOCUS = {present: true, auto: false, value: 30, min: 0, max: 250, step: 5, default: 0};
const GAIN = {present: true, auto: false, value: 0, min: 0, max: 255, step: 1, default: 0};

test('T-REQ-174 the focus: "Camera decides" shows the value only, "Manual" gives the slider with the range of the camera; no focus control; disabled during a recording', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: false}));
        await page.evaluate(() => window['camera-list'].holdApplies());
        // ADR-GXE9: the camera keeps its own auto focus first; it reads auto off after the apply
        const autoOn = {cam0: {controls: {focus: {...FOCUS, auto: true, auto_supported: true}, gain: GAIN}}, cam1: {controls: {focus: {present: false}, gain: GAIN}}};
        await page.evaluate(s => window['camera-list'].liveStatus(s), autoOn);

        await openBox(page, 0);
        const focus = modal(page).getByRole('slider', {name: 'Focus'});
        const mode = choice(page, 'Focus');
        await expect(mode.locator('p').first()).toHaveText('Camera decides');
        await expect(focus, 'the camera sets it: no slider').toHaveCount(0);
        await expect(valueOf(page, 'Focus')).toHaveText('30');

        // "Manual" goes on from the value that the camera holds
        await mode.click();
        await expect(page.getByRole('option')).toHaveText(['Manual', 'Camera decides']);
        await page.getByRole('option', {name: 'Manual', exact: true}).click();
        await expect.poll(async () => (await sent(page)).length).toBe(1);
        expect((await sent(page))[0].camera_configs.cam0.focus, 'the focus that the camera holds').toBe(30);
        await page.evaluate(() => window['camera-list'].releaseApply(0));
        await idle(page);
        const manual = {cam0: {controls: {focus: {...FOCUS, auto_supported: true}, gain: GAIN}}, cam1: autoOn.cam1};
        await page.evaluate(s => window['camera-list'].liveStatus(s), manual);
        await expect(focus).toHaveAttribute('min', '0');
        await expect(focus).toHaveAttribute('max', '250');
        await expect(focus).toHaveAttribute('step', '5');
        await expect(focus).toHaveValue('30');
        await expect(focus).toBeEnabled();
        // 1.8a [U Q1434]: the key is held for 18 steps; one request goes at its release
        await focus.focus();
        for (let i = 0; i < 18; i++) await page.keyboard.down('ArrowRight');
        await expect(focus).toHaveValue('120');
        expect((await sent(page)).length, 'no request while the key is held').toBe(1);
        await page.keyboard.up('ArrowRight');
        await expect.poll(async () => (await sent(page)).length).toBe(2);
        expect((await sent(page))[1].camera_configs.cam0.focus, 'the apply holds the new focus').toBe(120);
        expect(Object.keys((await sent(page))[1].camera_configs), 'only this camera').toEqual(['cam0']);
        await page.evaluate(() => window['camera-list'].releaseApply(1));
        await idle(page);

        await page.evaluate(s => window['camera-list'].liveStatus(s), manual);
        await mode.click();
        await page.getByRole('option', {name: 'Camera decides', exact: true}).click();
        await expect.poll(async () => (await sent(page)).length).toBe(3);
        expect((await sent(page))[2].camera_configs.cam0.focus, 'the apply holds "auto"').toBe('auto');
        await expect(focus).toHaveCount(0);
        await page.evaluate(() => window['camera-list'].releaseApply(2));
        await idle(page);

        const statuses = {cam0: {controls: {focus: {...FOCUS, auto_supported: false}, gain: GAIN}}, cam1: autoOn.cam1};
        await page.evaluate(() => window['camera-list'].desire('cam0', {focus: 30}));
        await page.evaluate(s => window['camera-list'].liveStatus(s), statuses);
        await expect(focus).toHaveCount(1);
        await mode.click();
        await expect(page.getByRole('option'), 'no auto focus on this camera: the choice is not offered').toHaveText(['Manual']);
        await mode.click();

        await openBox(page, 1);
        await expect(modal(page)).toHaveCount(1);
        await expect(modal(page).getByText('No focus control on this camera', {exact: true})).toHaveCount(1);
        await expect(modal(page).getByRole('slider', {name: 'Focus'})).toHaveCount(0);

        await openBox(page, 0);
        await page.evaluate(s => window['camera-list'].liveStatus(s, {recording: true}), statuses);
        const during = modal(page).getByRole('slider', {name: 'Focus'});
        await expect(during).toBeDisabled();
        const described = await during.getAttribute('aria-describedby');
        const reason = await page.evaluate(id => document.getElementById(id ?? '')?.textContent ?? '', described);
        expect(reason, 'the slider names its reason').toBe('Stop the recording to change camera settings');
        await modal(page).locator('.camera-control', {has: page.getByRole('slider', {name: 'Focus'})}).locator('p').first().hover();
        await expect(page.locator('.tooltip-container:popover-open'), 'the reason shows as the tooltip').toHaveText('Stop the recording to change camera settings');
    });
});

test('T-REQ-175 the gain row: a slider with the range of the camera in MANUAL; the gain that the camera holds as text in AUTO', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 1, can60: false}));
        await page.evaluate(() => window['camera-list'].desire('cam0', {exposure_mode: 'MANUAL', exposure: -7}));
        await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {controls: {focus: FOCUS, gain: GAIN}}});
        await openBox(page, 0);
        const gain = modal(page).getByRole('slider', {name: 'Gain'});
        await expect(gain).toHaveAttribute('min', '0');
        await expect(gain).toHaveAttribute('max', '255');
        await expect(gain).toHaveAttribute('step', '1');
        await expect(gain).toBeEnabled();

        await page.evaluate(() => window['camera-list'].desire('cam0', {exposure_mode: 'AUTO', exposure: -8, exposure_found_at_fps: 30, gain: 32}));
        await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {controls: {focus: FOCUS, gain: {...GAIN, value: 32}, exposure: {present: true, value: -8}}}});
        await expect(valueOf(page, 'Gain')).toHaveText('32');
        await expect(valueOf(page, 'Exposure')).toHaveText('-8');
        await expect(modal(page).getByRole('slider', {name: 'Exposure'})).toHaveCount(0);
        await expect(modal(page).getByRole('slider', {name: 'Gain'})).toHaveCount(0);
        await expect(modal(page).getByText('Search again', {exact: true})).toHaveCount(1);
    });
});

test('T-REQ-176 the row shows "Could not set the focus.", then "Could not set the gain.", in the warning colour, with the text as the tooltip', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: false}));
        const focusText = 'Camera cam0: the focus could not be fixed: the camera refused it. Auto focus can still be on.';
        await page.evaluate(t => window['camera-list'].liveStatus({cam0: {warnings: [{kind: 'control_change_failed', control: 'focus', camera_ids: ['cam0'], text: t}]}}), focusText);
        const message = row(page, 0).getByText('Could not set the focus.', {exact: true});
        await expect(message).toHaveCount(1);
        await expect(message).toHaveClass(/text-warning/);
        await expect(message).toHaveAttribute('title', 'Camera 0 · Logitech BRIO: the focus could not be fixed: the camera refused it. Auto focus can still be on.');
        await expect(row(page, 1).getByText('Could not set the focus.', {exact: true}), 'only the camera of the warning').toHaveCount(0);

        const gainText = 'Camera cam0: the gain search failed: it took more than 5 s. The gain is 0.';
        await page.evaluate(t => window['camera-list'].liveStatus({cam0: {warnings: [{kind: 'gain_search_failed', control: 'gain', camera_ids: ['cam0'], text: t}]}}), gainText);
        await expect(row(page, 0).getByText('Could not set the focus.', {exact: true}), 'the focus item cleared').toHaveCount(0);
        const gainChip = row(page, 0).getByText('Could not set the gain.', {exact: true});
        await expect(gainChip).toHaveCount(1);
        await expect(gainChip).toHaveClass(/text-warning/);
        await expect(gainChip).toHaveAttribute('title', 'Camera 0 · Logitech BRIO: the gain search failed: it took more than 5 s. The gain is 0.');
    });
});

const camera = (page: Page, id: string) => page.evaluate(i => window['camera-list'].camera(i), id);

/** T-REQ-177: an apply, then a reload that loads the stored settings, then Connect. `older`: the answer has no focus
 * and no gain key (a server before step 3c). */
async function rememberedOverReload(page: Page, older: boolean): Promise<void> {
    await page.evaluate(() => window['camera-list'].start({cameras: 1, can60: false}));
    await page.evaluate(o => window['camera-list'].holdApplies({dropControls: o}), older);
    await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {controls: {focus: FOCUS, gain: GAIN}}});
    await page.evaluate(() => window['camera-list'].desire('cam0', {exposure_mode: 'MANUAL', focus: 120, gain: 8}));
    await page.evaluate(() => window['camera-list'].applySettings());
    await expect.poll(async () => (await sent(page)).length).toBe(1);
    await page.evaluate(() => window['camera-list'].releaseApply(0));
    await idle(page);
    const after = await camera(page, 'cam0');
    expect(after?.actual.focus, 'the answer of the fake server').toBe(older ? undefined : 120);
    expect([after?.desired.focus, after?.desired.gain], 'the desired config after the answer').toEqual([120, 8]);

    await page.reload();
    await page.evaluate(() => window['camera-list'].start({cameras: 0, can60: false}));
    await page.evaluate(() => window['camera-list'].holdApplies());
    await page.evaluate(() => window['camera-list'].detect());
    await expect.poll(() => page.evaluate(() => window['camera-list'].detects.length)).toBe(1);
    await page.evaluate(() => window['camera-list'].releaseDetect(0, {add: [{id: 'cam0', index: 0, name: 'Logitech BRIO'}]}));
    await idle(page);
    const loaded = await camera(page, 'cam0');
    expect([loaded?.desired.focus, loaded?.desired.gain], 'the desired config that the reload loaded').toEqual([120, 8]);
    await page.getByText('Connect Cameras', {exact: true}).click();
    await expect.poll(async () => (await sent(page)).length).toBe(1);
    const body = (await sent(page))[0].camera_configs.cam0 as {focus?: number | null; gain?: number | null};
    expect([body.focus, body.gain], 'the connect request sends them').toEqual([120, 8]);
}

test('T-REQ-177 (A) the server of step 3c: the remembered focus and gain survive an apply and a reload, and Connect sends them', async () => {
    test.setTimeout(60_000);
    await withPage(page => rememberedOverReload(page, false));
});

test('T-REQ-177 (B) an older server answers with no focus and no gain: the UI keeps the remembered values', async () => {
    test.setTimeout(60_000);
    await withPage(page => rememberedOverReload(page, true));
});

test('T-REQ-172 "Copy to all" copies the settings but leaves the focus and the gain of each other camera', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 3, can60: false}));
        await page.evaluate(() => window['camera-list'].desire('cam0', {rotation: 1, focus: 120, gain: 8}));
        await page.evaluate(() => window['camera-list'].desire('cam1', {focus: 40, gain: 2}));
        await openBox(page, 0);
        await modal(page).getByText('Copy to 2 others', {exact: true}).click();
        const [one, two] = [await camera(page, 'cam1'), await camera(page, 'cam2')];
        expect([one?.desired.rotation, two?.desired.rotation], 'the copy ran').toEqual([1, 1]);
        expect([one?.desired.focus, one?.desired.gain], 'camera 1 keeps its own').toEqual([40, 2]);
        expect([two?.desired.focus, two?.desired.gain], 'camera 2 keeps its own').toEqual([null, null]);
    });
});

test('T-REQ-181 the apply that the thunk sends holds the focus clamped to the range of the status and no gain of an absent control', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: false}));
        await page.evaluate(() => window['camera-list'].holdApplies());
        await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {controls: {focus: FOCUS, gain: {present: false}}}});
        await page.evaluate(() => window['camera-list'].desire('cam0', {exposure_mode: 'MANUAL', focus: 300, gain: 8}));
        expect((await camera(page, 'cam0'))?.desired.focus, 'the desired config holds 300').toBe(300);
        await page.evaluate(() => window['camera-list'].applySettings());
        await expect.poll(async () => (await sent(page)).length).toBe(1);
        const body = (await sent(page))[0].camera_configs.cam0 as {focus?: number | null; gain?: number | null};
        expect([body.focus, body.gain]).toEqual([250, null]);
    });
});

test('a stored focus or gain outside the range is clamped in the desired config when the live status gives the range; no mismatch stays', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 1, can60: false}));
        await page.evaluate(() => window['camera-list'].holdApplies());
        await page.evaluate(() => window['camera-list'].desire('cam0', {exposure_mode: 'MANUAL', focus: 300, gain: 999}));
        await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {controls: {focus: FOCUS, gain: GAIN}}});
        const fitted = await camera(page, 'cam0');
        expect([fitted?.desired.focus, fitted?.desired.gain]).toEqual([250, 255]);
        await page.evaluate(() => window['camera-list'].applySettings());
        await expect.poll(async () => (await sent(page)).length).toBe(1);
        await page.evaluate(() => window['camera-list'].releaseApply(0));
        await idle(page);
        expect((await camera(page, 'cam0'))?.mismatch, 'the desired and the actual config agree').toBe(false);
    });
});

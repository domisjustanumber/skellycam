// ui-browser tests of the focus and gain controls of step 3c (specs/camera-requests.md 1.8): T-REQ-174 (the focus
// slider, a camera with no focus, a recording), T-REQ-175 (the gain row in MANUAL and in AUTO) and T-REQ-176 (the chips
// of the warnings of focus and gain). The harness page `camera-list` with fake cameras in the store and a fake live
// state; the apply route answers only when the test releases it.
import {expect, test} from '@playwright/test';
import type {ElectronApplication, Locator, Page} from '@playwright/test';
import {mkdtempSync, rmSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {launch} from '../../../../player/tests/browser/harness.ts';

async function withPage(run: (page: Page) => Promise<void>): Promise<void> {
    const root = mkdtempSync(path.join(os.tmpdir(), 'skellycam-camera-list-'));
    let app: ElectronApplication | null = null;
    try {
        const launched = await launch(path.join(root, 'recordings'), 'camera-list');
        app = launched.app;
        await launched.page.setViewportSize({width: 1280, height: 900});
        await run(launched.page);
    } finally {
        await app?.close();
        rmSync(root, {recursive: true, force: true});
    }
}

const row = (page: Page, i: number): Locator => page.locator('.camera-item-row').nth(i);
const modal = (page: Page): Locator => page.locator('.camera-settings-modal');
const openBox = (page: Page, i: number) => row(page, i).locator('button.camera-settings-toggle').dispatchEvent('click');
const sent = (page: Page) => page.evaluate(() => window['camera-list'].sentApplies() as unknown as {camera_configs: Record<string, {focus?: number | null}>}[]);

const FOCUS = {present: true, auto: false, value: 30, min: 0, max: 250, step: 5, default: 0};
const GAIN = {present: true, auto: false, value: 0, min: 0, max: 255, step: 1, default: 0};

test('T-REQ-174 the focus slider takes the range of the camera and goes in the apply; no focus control; disabled during a recording', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: false}));
        await page.evaluate(() => window['camera-list'].holdApplies());
        const statuses = {cam0: {controls: {focus: FOCUS, gain: GAIN}}, cam1: {controls: {focus: {present: false}, gain: GAIN}}};
        await page.evaluate(s => window['camera-list'].liveStatus(s), statuses);

        await openBox(page, 0);
        const focus = modal(page).getByRole('slider', {name: 'Focus'});
        await expect(focus).toHaveAttribute('min', '0');
        await expect(focus).toHaveAttribute('max', '250');
        await expect(focus).toHaveAttribute('step', '5');
        await expect(focus).toHaveValue('30');
        await expect(focus).toBeEnabled();
        await focus.focus();
        for (let i = 0; i < 18; i++) await focus.press('ArrowRight');
        await expect(focus).toHaveValue('120');
        await page.getByText('Update Settings', {exact: true}).click();
        await expect.poll(async () => (await sent(page)).length).toBe(1);
        expect((await sent(page))[0].camera_configs.cam0.focus, 'the apply holds the new focus').toBe(120);
        await page.evaluate(() => window['camera-list'].releaseApply(0));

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
        expect(reason, 'the slider names its reason').toBe('Stop the recording first');
        await modal(page).locator('.camera-control', {has: page.getByRole('slider', {name: 'Focus'})}).locator('p').first().hover();
        await expect(page.locator('.tooltip-layer'), 'the reason shows as the tooltip').toHaveText('Stop the recording first');
    });
});

test('T-REQ-175 the gain row: a slider with the range of the camera in MANUAL; the held gain as text in AUTO', async () => {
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
        await expect(modal(page).getByText('Auto: gain 32', {exact: true})).toHaveCount(1);
        await expect(modal(page).getByRole('slider', {name: 'Gain'})).toHaveCount(0);
        await expect(modal(page).getByText('Search again', {exact: true})).toHaveCount(1);
    });
});

test('T-REQ-176 the row shows "Focus not set", then "Gain search failed", in the warning colour, with the text as the tooltip', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: false}));
        const focusText = 'Camera cam0: the focus could not be fixed: the camera refused it. Auto focus can still be on.';
        await page.evaluate(t => window['camera-list'].liveStatus({cam0: {warnings: [{kind: 'control_change_failed', control: 'focus', camera_ids: ['cam0'], text: t}]}}), focusText);
        const chip = row(page, 0).getByText('Focus not set', {exact: true});
        await expect(chip).toHaveCount(1);
        await expect(chip).toHaveClass(/text-warning/);
        await expect(chip).toHaveAttribute('title', 'Camera 0 · Logitech BRIO: the focus could not be fixed: the camera refused it. Auto focus can still be on.');
        await expect(row(page, 1).getByText('Focus not set', {exact: true}), 'only the camera of the warning').toHaveCount(0);

        const gainText = 'Camera cam0: the gain search failed: it took more than 5 s. The gain is 0.';
        await page.evaluate(t => window['camera-list'].liveStatus({cam0: {warnings: [{kind: 'gain_search_failed', control: 'gain', camera_ids: ['cam0'], text: t}]}}), gainText);
        await expect(row(page, 0).getByText('Focus not set', {exact: true}), 'the focus item cleared').toHaveCount(0);
        const gainChip = row(page, 0).getByText('Gain search failed', {exact: true});
        await expect(gainChip).toHaveCount(1);
        await expect(gainChip).toHaveClass(/text-warning/);
        await expect(gainChip).toHaveAttribute('title', 'Camera 0 · Logitech BRIO: the gain search failed: it took more than 5 s. The gain is 0.');
    });
});

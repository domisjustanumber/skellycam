// ui-browser tests T-REQ-273 to T-REQ-276, T-REQ-279 and T-REQ-285 (specs/camera-requests.md 1.8d): the corrupt images of a camera in its row, in
// the question before a recording, beside the record button and in the dialog after a recording. The harness page
// `camera-list` with the real sidebar of the app (both record buttons) and a fake server.
import {expect, test} from '@playwright/test';
import type {ElectronApplication, Page} from '@playwright/test';
import {mkdtempSync, readFileSync, rmSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {launch, runLogged} from '@skellycam/player/tests/browser/harness.ts';

const ADVICE = "The USB connection is corrupting this camera's images. Plug it straight into the computer, or try another cable, port or hub.";
const corrupt = (id: string) => ({kind: 'corrupt_images', camera_ids: [id], text: ADVICE});
const HUB_ADVICE = "This camera's images are getting corrupted, and it's connected through a USB hub. Plug it straight into the computer.";
const behindHub = (id: string) => ({kind: 'corrupt_images', camera_ids: [id], text: HUB_ADVICE, behind_hub: true});
const {corruptComputer: COMPUTER, corruptAllOnHub: ALL_ON_HUB, skippedImages: SKIPPED} = JSON.parse(
    readFileSync(new URL('../../../../../packages/cameras/locales/en-english.json', import.meta.url), 'utf8')) as Record<string, string>;
const caused = (id: string, cause: string) => ({kind: 'corrupt_images', camera_ids: [id], text: 'for the log', cause});
const together = (id: string) => caused(id, 'computer'), onHub = (id: string) => caused(id, 'hub');
const skipped = (id: string) => ({kind: 'skipped_images', camera_ids: [id], text: 'for the log'});
const HUB_LOST = "It's connected through a USB hub. Plug it straight into the computer.";
const AUTO_GAIN = 'gain is on automatic and can change during the recording. Set it again in the camera settings.';
const CAM0 = 'Camera 0 · Logitech BRIO', CAM1 = 'Camera 1 · Razer Kiyo Pro';

async function withPage(run: (page: Page) => Promise<void>): Promise<void> {
    const root = mkdtempSync(path.join(os.tmpdir(), 'skellycam-corrupt-images-'));
    let app: ElectronApplication | null = null;
    try {
        const launched = await launch(path.join(root, 'recordings'), 'camera-list');
        app = launched.app;
        await launched.page.setViewportSize({width: 1280, height: 900});
        await launched.page.evaluate(() => window['camera-list'].start({cameras: 4, can60: true}));
        await runLogged('camera-list', launched.page, run);
    } finally {
        await app?.close();
        rmSync(root, {recursive: true, force: true});
    }
}

const sidebar = (page: Page) => page.locator('#record-sidebar');
const panelButton = (page: Page) => sidebar(page).locator('.record-group button.accent, .record-group button.record-button-active').first();
const collapsedButton = (page: Page) => sidebar(page).locator('button.collapsed-start-recording-btn');
const question = (page: Page) => page.getByRole('dialog', {name: 'Record with corrupt images?'});
const starts = (page: Page) => page.evaluate(() => window['camera-list'].starts.length);
const stops = (page: Page) => page.evaluate(() => window['camera-list'].stops);
const state = (page: Page, ids: string[] = [], group: Record<string, unknown> | null = {}) => page.evaluate(
    ({statuses, group}) => window['camera-list'].sidebarState(statuses, group),
    {statuses: Object.fromEntries(ids.map(id => [id, {warnings: [corrupt(id)]}])), group});

async function openSidebar(page: Page, ids: string[] = []): Promise<void> {
    await page.evaluate(() => window['camera-list'].recordSidebar());
    await state(page, ids);
    await expect(panelButton(page)).toBeEnabled();
}

test('T-REQ-273 the camera row shows the short text of corrupt images before the exposure and focus messages, and a failure before it', async () => {
    await withPage(async page => {
        const row = page.locator('.camera-item-row').nth(1).locator('.camera-message');
        const others = [{kind: 'no_manual_exposure', camera_ids: ['cam1'], text: 'x'}, {kind: 'control_change_failed', control: 'focus', camera_ids: ['cam1'], text: 'y'}];
        const show = (status: Record<string, unknown>) => page.evaluate(s => window['camera-list'].liveStatus({cam1: s}), status);

        await show({warnings: [...others, corrupt('cam1')]});
        await expect(row).toHaveText('USB connection is corrupting the images. Try another cable, port or hub.');
        await expect(row).toHaveClass(/text-warning/);
        await expect(row).toHaveAttribute('title', ADVICE);
        await expect(page.locator('.camera-item-row').nth(0).locator('.camera-message'), 'the other camera').toHaveText('');

        await show({warnings: others});
        await expect(row).toHaveText('No manual exposure on this camera.');

        await show({state: 'failed', failure: {stage: 'streaming', code: 'stalled', reason: 'no frame'}, warnings: [corrupt('cam1')]});
        await expect(row).toHaveText('Camera stopped sending images. Unplug it and plug it in again.');
    });
});

test('T-REQ-274 each record button asks before a recording with corrupt images, and only "Record anyway" starts it', async () => {
    test.setTimeout(120_000);
    await withPage(async page => {
        await openSidebar(page);
        for (const [name, button] of [['panel', panelButton(page)], ['collapsed', collapsedButton(page)]] as const) {
            if (name === 'collapsed') await sidebar(page).getByRole('button', {name: 'Collapse sidebar'}).click();
            const before = await starts(page), stopped = await stops(page);
            await state(page);
            await button.click();
            await expect.poll(() => starts(page), `${name}: no warning, a start at once`).toBe(before + 1);
            await expect(question(page)).toHaveCount(0);
            await state(page, ['cam1'], {recording_in_progress: true, take_state: 'recording'});
            await button.click();
            await expect.poll(() => stops(page), `${name}: a stop with no question`).toBe(stopped + 1);
            await expect(question(page)).toHaveCount(0);

            await state(page, ['cam1', 'cam0']);
            const ways: [string, () => Promise<void>][] = [
                ['Cancel', () => question(page).getByRole('button', {name: 'Cancel'}).click()],
                ['Escape', () => page.keyboard.press('Escape')],
                ['the backdrop', () => page.mouse.click(5, 895)],
                ['the close button', () => question(page).getByRole('button', {name: 'Close Record with corrupt images?'}).click()],
                ['Enter on the safe default', () => page.keyboard.press('Enter')],
            ];
            for (const [way, close] of ways) {
                await button.focus();
                await page.keyboard.press('Enter');
                await expect(question(page), `${name}, ${way}`).toBeVisible();
                await expect(question(page).locator('.modal-body')).toHaveText(`The USB connection corrupted images from ${CAM0}, ${CAM1} in the last 10 seconds. `
                    + 'SkellyCam does not save corrupt images. The recording has a black frame in place of each one.');
                await expect(question(page).getByRole('button', {name: 'Cancel'}), 'the safe default').toBeFocused();
                expect(await question(page).locator('.modal-footer button').allInnerTexts(), 'the action at the right').toEqual(['Cancel', 'Record anyway']);
                await close();
                await expect(question(page), `${name}, ${way}`).toHaveCount(0);
                await expect(button, 'the focus goes back').toBeFocused();
            }
            await page.waitForTimeout(200);
            expect(await starts(page), `${name}: nothing started`).toBe(before + 1);

            await state(page, ['cam1']);
            await button.click();
            await expect(question(page)).toContainText(`corrupted images from ${CAM1} in the last`);
            await state(page);  // the warning ends: the dialog stays, and its answer works
            await page.waitForTimeout(200);
            await expect(question(page)).toContainText(`corrupted images from ${CAM1} in the last`);
            await question(page).getByRole('button', {name: 'Record anyway'}).click();
            await expect.poll(() => starts(page), `${name}: Record anyway`).toBe(before + 2);
            await expect(question(page)).toHaveCount(0);
            await state(page, [], {recording_in_progress: true, take_state: 'recording'});
            await button.click();
            await state(page);
        }
    });
});

test('T-REQ-274 the question comes before the countdown, and the countdown has no second question', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await openSidebar(page, ['cam1']);
        await sidebar(page).getByRole('button', {name: 'Recording Options'}).click();
        const options = page.getByRole('dialog', {name: 'Recording Path & Settings'});
        await options.getByText('Delay Start').click();
        await options.getByRole('button', {name: 'Close Recording Path & Settings'}).click();
        await expect(options).toHaveCount(0);

        await panelButton(page).click();
        await expect(question(page)).toBeVisible();
        await page.waitForTimeout(1200);
        await expect(sidebar(page).getByText(/Starting in/), 'no countdown under the question').toHaveCount(0);
        await question(page).getByRole('button', {name: 'Cancel'}).click();
        await expect(sidebar(page).getByText(/Starting in/), 'Cancel starts no countdown').toHaveCount(0);

        await panelButton(page).click();
        await question(page).getByRole('button', {name: 'Record anyway'}).click();
        await expect(sidebar(page).getByText(/Starting in/)).toBeVisible();
        expect(await starts(page)).toBe(0);
        await state(page, ['cam0', 'cam1']);  // one more camera during the countdown
        await expect.poll(() => starts(page), {timeout: 10_000}).toBe(1);
        await expect(question(page)).toHaveCount(0);
    });
});

test('T-REQ-274 a double-click on each record button opens the question and starts nothing', async () => {
    await withPage(async page => {
        await openSidebar(page, ['cam1']);
        for (const [name, button] of [['panel', panelButton(page)], ['collapsed', collapsedButton(page)]] as const) {
            if (name === 'collapsed') await sidebar(page).getByRole('button', {name: 'Collapse sidebar'}).click();
            await button.dblclick();
            await page.waitForTimeout(300);
            await expect(question(page), name).toBeVisible();
            await page.mouse.click(5, 895);
            await expect(question(page), `${name}: one click beside the dialog`).toHaveCount(0);
        }
        expect(await starts(page)).toBe(0);
    });
});

test('T-REQ-274 the question closes when no camera is left and when a recording started elsewhere, and it starts nothing', async () => {
    await withPage(async page => {
        await openSidebar(page, ['cam1']);
        for (const [name, group] of [['no camera', null], ['a recording', {recording_in_progress: true, take_state: 'recording'}]] as const) {
            await panelButton(page).click();
            await expect(question(page), name).toBeVisible();
            await state(page, ['cam1'], group);
            await expect(question(page), name).toHaveCount(0);
            await state(page, ['cam1']);
            await expect(panelButton(page)).toBeEnabled();
            await expect(question(page), `${name}: it does not come back`).toHaveCount(0);
        }
        expect(await starts(page)).toBe(0);
    });
});

test('T-REQ-274 the collapsed record button is disabled during the countdown, and the countdown ends with the panel', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await openSidebar(page);
        await sidebar(page).getByRole('button', {name: 'Recording Options'}).click();
        const options = page.getByRole('dialog', {name: 'Recording Path & Settings'});
        await options.getByText('Delay Start').click();
        await options.getByRole('button', {name: 'Close Recording Path & Settings'}).click();

        await panelButton(page).click();
        await sidebar(page).getByRole('button', {name: 'Collapse sidebar'}).click();
        await expect(collapsedButton(page)).toBeDisabled();
        await page.evaluate(() => { location.hash = '#/playback'; });  // the recording panel goes, and its countdown with it
        await expect(collapsedButton(page)).toBeEnabled();
        await page.evaluate(() => { location.hash = '#/cameras'; });
        await page.waitForTimeout(3500);
        expect(await starts(page), 'no start after the panel went').toBe(0);

        await sidebar(page).getByRole('button', {name: 'Expand sidebar'}).click();
        await sidebar(page).getByRole('button', {name: 'Recording Options'}).click();
        await options.getByText('Delay Start').click();
        await options.getByRole('button', {name: 'Close Recording Path & Settings'}).click();
        await panelButton(page).click();
        await sidebar(page).getByRole('button', {name: 'Collapse sidebar'}).click();
        await expect(collapsedButton(page)).toBeDisabled();
        await expect.poll(() => starts(page), {timeout: 10_000}).toBe(1);
        await state(page, [], {recording_in_progress: true, take_state: 'recording'});
        await expect(collapsedButton(page), 'a stop is always possible').toBeEnabled();
    });
});

test('T-REQ-275 the warnings of the start answer show beside each record button until the recording ends', async () => {
    test.setTimeout(60_000);
    await withPage(async page => {
        await openSidebar(page);
        await page.evaluate(warnings => { window['camera-list'].startAnswer = {started: true, warnings}; },
            [corrupt('cam1'), {kind: 'auto_control', camera_ids: ['cam0'], control: 'gain', text: `Camera cam0: ${AUTO_GAIN}`}]);
        const lines = [`${CAM1}: ${ADVICE}`, `${CAM0}: ${AUTO_GAIN}`];
        const callout = sidebar(page).locator('.record-group .callout-warning p');
        await panelButton(page).click();
        await expect(callout).toHaveText(lines);
        await state(page);  // a live state from before the start
        await state(page, [], {recording_in_progress: true, take_state: 'recording'});
        await expect(callout).toHaveText(lines);

        await sidebar(page).getByRole('button', {name: 'Collapse sidebar'}).click();
        const icon = sidebar(page).getByRole('button', {name: lines.join(' ')});
        await expect(icon).toBeVisible();
        await icon.hover();
        const tooltip = icon.locator('.tooltip-container');
        await expect(tooltip).toBeVisible();
        expect(await tooltip.locator('p').innerText(), 'one line for each warning').toBe(lines.join('\n'));
        expect((await tooltip.boundingBox())!.width, 'the wide tooltip wraps').toBeLessThan(300);
        await icon.click();
        await expect(callout, 'a click opens the sidebar').toHaveText(lines);

        await panelButton(page).click();
        await expect(callout, 'the stop').toHaveCount(0);
        await state(page);
        await page.evaluate(() => { window['camera-list'].startAnswer = {started: true, warnings: []}; });
        await panelButton(page).click();
        await expect.poll(() => starts(page)).toBe(2);
        await state(page, [], {recording_in_progress: true, take_state: 'recording'});
        await expect(callout, 'no warning of the recording before').toHaveCount(0);
    });
});

test('T-REQ-276 the dialog after a recording has one line for each camera that lost images', async () => {
    test.setTimeout(60_000);
    const blank = {median: null, mean: null, std: null, min: null, max: null};
    const summary = {
        recording_name: 'take', recording_path: 'recordings/take', number_of_cameras: 4, number_of_frames: 90, total_duration_sec: 3, mean_framerate: 30,
        mean_inter_camera_sync_ms: 1, framerate_stats: blank, frame_duration_stats: blank, inter_camera_grab_range_ms_stats: blank,
    };
    const counts = [{camera_id: 'cam0', count: 1}, {camera_id: 'cam1', count: 3}, {camera_id: 'cam2', count: 0}, {camera_id: 'cam3', count: null}];
    await withPage(async page => {
        await openSidebar(page);
        const dialog = page.getByRole('dialog', {name: 'Recording Complete!'});
        const lines = dialog.locator('.callout-warning p');
        const record = async (answer: unknown) => {
            await page.evaluate(a => { window['camera-list'].stopAnswer = a; }, answer);
            await panelButton(page).click();
            await state(page, [], {recording_in_progress: true, take_state: 'recording'});
            await panelButton(page).click();
            await expect(dialog).toBeVisible();
        };
        await record([{...summary, corrupt_images: counts}]);
        await expect(lines).toHaveText([`${CAM0}: 1 image was corrupt and is lost.`, `${CAM1}: 3 images were corrupt and are lost.`]);
        await dialog.getByRole('button', {name: 'Close', exact: true}).click();

        await record([summary]);  // an older server: no field
        await expect(lines).toHaveCount(0);
        await dialog.getByRole('button', {name: 'Close', exact: true}).click();

        await state(page, [], {recording_in_progress: true, take_state: 'recording'});
        await state(page, [], {take_state: 'ended_with_error', ended_take_summary: {take_error: 'disk full', camera_id: null,
            summary: {...summary, recording_path: 'recordings/other', corrupt_images: [{camera_id: 'cam1', count: 2}]}}});
        await expect(lines, 'a recording that an error ended').toHaveText([`${CAM1}: 2 images were corrupt and are lost.`]);
    });
});

test('T-REQ-279 each camera gets the advice of its own place: the row, the question, the start answer and the end of a recording', async () => {
    test.setTimeout(60_000);
    const blank = {median: null, mean: null, std: null, min: null, max: null};
    await withPage(async page => {
        const message = (n: number) => page.locator('.camera-item-row').nth(n).locator('.camera-message');
        await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {warnings: [corrupt('cam0')]}, cam1: {warnings: [behindHub('cam1')]}});
        await expect(message(0)).toHaveText('USB connection is corrupting the images. Try another cable, port or hub.');
        await expect(message(0)).toHaveAttribute('title', ADVICE);
        await expect(message(1), 'whole, with no cut').toHaveText(HUB_ADVICE);
        await expect(message(1)).toHaveClass(/text-warning/);
        await expect(message(1)).toHaveAttribute('title', HUB_ADVICE);
        // only this warning is whole: a long failure of the same camera is cut, also when the warning is still there
        const failure = {stage: 'open', code: 'open-unknown', reason: 'the driver gave an answer that nobody knows, '.repeat(4)};
        await page.evaluate(s => window['camera-list'].liveStatus(s), {cam1: {state: 'failed', failure, warnings: [behindHub('cam1')]}});
        await expect(message(1)).toHaveText(/^Camera failed: the driver gave .*…$/);
        expect((await message(1).innerText()).length).toBeLessThanOrEqual(90);

        await openSidebar(page);
        const places = (items: ReturnType<typeof corrupt>[]) => page.evaluate(
            statuses => window['camera-list'].sidebarState(statuses, {}), Object.fromEntries(items.map(item => [item.camera_ids[0], {warnings: [item]}])));
        const facts = (names: string) => `The USB connection corrupted images from ${names} in the last 10 seconds. `
            + 'SkellyCam does not save corrupt images. The recording has a black frame in place of each one.';
        const body = question(page).locator('.modal-body p');
        for (const [items, texts] of [
            [[corrupt('cam0')], [facts(CAM0)]],
            [[corrupt('cam0'), behindHub('cam1')], [facts(`${CAM0}, ${CAM1}`), `${CAM1} is connected through a USB hub. Plug it straight into the computer.`]],
            [[behindHub('cam0'), behindHub('cam1')], [facts(`${CAM0}, ${CAM1}`), `${CAM0}, ${CAM1} are connected through a USB hub. Plug them straight into the computer.`]],
        ] as const) {
            await places([...items]);
            await panelButton(page).click();
            await expect(body).toHaveText([...texts]);
            await question(page).getByRole('button', {name: 'Cancel'}).click();
        }

        await places([]);
        await page.evaluate(answers => Object.assign(window['camera-list'], answers), {
            startAnswer: {started: true, warnings: [corrupt('cam0'), behindHub('cam1')]},
            stopAnswer: [{
                recording_name: 'take', recording_path: 'recordings/take', number_of_cameras: 4, number_of_frames: 90, total_duration_sec: 3,
                mean_framerate: 30, mean_inter_camera_sync_ms: 1, framerate_stats: blank, frame_duration_stats: blank, inter_camera_grab_range_ms_stats: blank,
                corrupt_images: [{camera_id: 'cam0', count: 1, behind_hub: false}, {camera_id: 'cam1', count: 3, behind_hub: true},
                    {camera_id: 'cam2', count: 0, behind_hub: true}],
            }],
        });
        await panelButton(page).click();
        await expect(sidebar(page).locator('.record-group .callout-warning p')).toHaveText([`${CAM0}: ${ADVICE}`, `${CAM1}: ${HUB_ADVICE}`]);
        await state(page, [], {recording_in_progress: true, take_state: 'recording'});
        await panelButton(page).click();
        await expect(page.getByRole('dialog', {name: 'Recording Complete!'}).locator('.callout-warning p')).toHaveText(
            [`${CAM0}: 1 image was corrupt and is lost.`, `${CAM1}: 3 images were corrupt and are lost. ${HUB_LOST}`]);
    });
});

test('T-REQ-285 a text of several cameras: whole in each row, and one time in the question, beside the record button and after a recording', async () => {
    test.setTimeout(60_000);
    const blank = {median: null, mean: null, std: null, min: null, max: null};
    await withPage(async page => {
        for (const [item, text] of [[together, COMPUTER], [onHub, ALL_ON_HUB], [skipped, SKIPPED]] as const) {
            await page.evaluate(s => window['camera-list'].liveStatus(s), {cam0: {warnings: [item('cam0')]}, cam1: {warnings: [item('cam1')]}});
            for (const n of [0, 1]) {
                const message = page.locator('.camera-item-row').nth(n).locator('.camera-message');
                await expect(message, 'whole, with no cut, and not the text for the log').toHaveText(text);
                await expect(message).toHaveClass(/text-warning/);
                await expect(message).toHaveAttribute('title', text);
            }
        }

        await openSidebar(page);
        const places = (items: {camera_ids: string[]}[]) => page.evaluate(
            statuses => window['camera-list'].sidebarState(statuses, {}), Object.fromEntries(items.map(item => [item.camera_ids[0], {warnings: [item]}])));
        const body = question(page).locator('.modal-body');
        await places([together('cam0'), together('cam1')]);
        await panelButton(page).click();
        await expect(body, 'one time, and no other sentence').toHaveText(COMPUTER);
        await question(page).getByRole('button', {name: 'Cancel'}).click();
        await places([onHub('cam0'), onHub('cam1')]);
        await panelButton(page).click();
        await expect(body, 'the hub, one time, and no other sentence').toHaveText(ALL_ON_HUB);
        await question(page).getByRole('button', {name: 'Cancel'}).click();
        const before = await starts(page);
        await places([skipped('cam0'), skipped('cam1')]);
        await panelButton(page).click();
        await expect.poll(() => starts(page), 'skipped images alone ask no question').toBe(before + 1);
        await expect(question(page)).toHaveCount(0);
        await state(page, [], {recording_in_progress: true, take_state: 'recording'});  // else the button waits for this start
        await state(page);
        // a second camera group can have another text
        await places([together('cam0'), corrupt('cam1')]);
        await panelButton(page).click();
        await expect(body).toContainText(COMPUTER);
        await expect(body).toContainText(`The USB connection corrupted images from ${CAM1} in the last`);
        await question(page).getByRole('button', {name: 'Cancel'}).click();

        const dialog = page.getByRole('dialog', {name: 'Recording Complete!'});
        const lines = dialog.locator('.callout-warning p');
        const record = async (counts: unknown, skips?: boolean) => {
            await places([]);
            await page.evaluate(answers => Object.assign(window['camera-list'], answers), {
                startAnswer: {started: true, warnings: [together('cam0'), together('cam1')]},
                stopAnswer: [{
                    recording_name: 'take', recording_path: 'recordings/take', number_of_cameras: 2, number_of_frames: 90, total_duration_sec: 3,
                    mean_framerate: 30, mean_inter_camera_sync_ms: 1, framerate_stats: blank, frame_duration_stats: blank,
                    inter_camera_grab_range_ms_stats: blank, corrupt_images: counts, skipped_images: skips,
                }],
            });
            await panelButton(page).click();
            await expect(sidebar(page).locator('.record-group .callout-warning p'), 'one line with no camera name').toHaveText([COMPUTER]);
            await state(page, [], {recording_in_progress: true, take_state: 'recording'});
            await panelButton(page).click();
            await expect(dialog).toBeVisible();
        };
        // the hub sentence stays only for a camera that also has an image of its own
        await record([{camera_id: 'cam0', count: 3, behind_hub: true, all_cameras: 3, hub_cameras: 0}, {camera_id: 'cam1', count: 4, behind_hub: true, all_cameras: 1, hub_cameras: 2}]);
        await expect(lines).toHaveText([`${CAM0}: 3 images were corrupt and are lost.`, `${CAM1}: 4 images were corrupt and are lost. ${HUB_LOST}`, COMPUTER, ALL_ON_HUB]);
        await dialog.getByRole('button', {name: 'Close', exact: true}).click();
        await record([{camera_id: 'cam0', count: 0, behind_hub: false}, {camera_id: 'cam1', count: 0, behind_hub: false}], true);
        await expect(lines, 'only skipped images').toHaveText([SKIPPED]);
        await dialog.getByRole('button', {name: 'Close', exact: true}).click();
        await record([{camera_id: 'cam0', count: 1, behind_hub: false, all_cameras: 0}, {camera_id: 'cam1', count: 1, behind_hub: false}]);
        await expect(lines, 'no shared image').toHaveText([`${CAM0}: 1 image was corrupt and is lost.`, `${CAM1}: 1 image was corrupt and is lost.`]);
    });
});

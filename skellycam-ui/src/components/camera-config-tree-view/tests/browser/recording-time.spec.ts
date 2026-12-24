// ui-browser test T-APP-13 (specs/recorder.md 9.6): the time on the record button. The harness page `camera-list` holds the
// real store and the real sidebar with a fake server. The clock of the page is the clock of the test, so no test waits.
import {expect, test} from '@playwright/test';
import type {ElectronApplication, Page} from '@playwright/test';
import {mkdtempSync, rmSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {launch, runLogged} from '@skellycam/player/tests/browser/harness.ts';

async function withSidebar(run: (page: Page) => Promise<void>): Promise<void> {
    const root = mkdtempSync(path.join(os.tmpdir(), 'skellycam-camera-list-'));
    let app: ElectronApplication | null = null;
    try {
        const launched = await launch(path.join(root, 'recordings'), 'camera-list');
        app = launched.app;
        const {page} = launched;
        await page.setViewportSize({width: 1280, height: 900});
        await runLogged('camera-list', page, async () => {
            await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: true}));
            await page.clock.install();
            await page.evaluate(() => window['camera-list'].recordSidebar());
            await server(page, false);
            await expect(button(page)).toBeEnabled();
            await run(page);
        });
    } finally {
        await app?.close();
        rmSync(root, {recursive: true, force: true});
    }
}

const button = (page: Page) => page.locator('#record-sidebar .record-group button.accent, #record-sidebar .record-group button.record-button-active').first();
const time = (page: Page) => page.locator('#record-sidebar .record-button-duration');
const server = (page: Page, recording: boolean) => page.evaluate(
    running => window['camera-list'].sidebarState({}, {recording_in_progress: running, take_state: running ? 'recording' : 'none'}), recording);
// the clock of the page also runs by itself between two steps, so a time has some seconds of room
const NEW = /^00:0\d$/, AFTER_65_S = /^01:(0[5-9]|1\d)$/;

test('T-APP-13 the time counts for a recording that only the server reports, and the next one starts at 0', async () => {
    await withSidebar(async page => {
        await server(page, true);
        await expect(time(page)).toHaveText(NEW);
        await page.clock.fastForward(65_000);
        await expect(time(page)).toHaveText(AFTER_65_S);
        await server(page, false);
        await expect(time(page)).toHaveCount(0);
        await server(page, true);
        await expect(time(page)).toHaveText(NEW);
    });
});

test('T-APP-13 the time of the record button, an end without the button, and then a recording that only the server reports', async () => {
    await withSidebar(async page => {
        await button(page).click();
        await expect(time(page)).toHaveText(NEW);
        await server(page, true);
        await page.clock.fastForward(65_000);
        await expect(time(page)).toHaveText(AFTER_65_S);
        await server(page, false);   // the API stopped it
        await expect(time(page)).toHaveCount(0);
        await server(page, true);
        await expect(time(page)).toHaveText(NEW);
        await page.clock.fastForward(65_000);
        await expect(time(page)).toHaveText(AFTER_65_S);
    });
});

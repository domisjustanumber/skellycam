// ui-browser test T-APP-09 (specs/recorder.md 9.5): the store of the app tells the main process when the screen must
// stay on. The harness page `camera-list` holds the real store. The bridge to the main process is a fake that keeps
// each call, so no test reaches a real screen or a real session bus.
import {expect, test} from '@playwright/test';
import type {ElectronApplication, Page} from '@playwright/test';
import {mkdtempSync, rmSync} from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {launch, runLogged} from '@skellycam/player/tests/browser/harness.ts';

type Fakes = {keepOnCalls: unknown[]};

async function withPage(run: (page: Page) => Promise<void>): Promise<void> {
    const root = mkdtempSync(path.join(os.tmpdir(), 'skellycam-camera-list-'));
    let app: ElectronApplication | null = null;
    try {
        const launched = await launch(path.join(root, 'recordings'), 'camera-list');
        app = launched.app;
        await runLogged('camera-list', launched.page, run);
    } finally {
        await app?.close();
        rmSync(root, {recursive: true, force: true});
    }
}

const fakeBridge = (page: Page) => page.evaluate(() => {
    const w = window as never as Fakes;
    const on = () => () => {};
    w.keepOnCalls = [];
    Object.assign(window, {electronAPI: {
        invoke: (path: string, input: unknown) => {
            if (path === 'screen.keepOn') w.keepOnCalls.push(input);
            return new Promise(() => {});
        },
        onUpdateAvailable: on, onDownloadProgress: on, onUpdateDownloaded: on, onUpdateError: on, onRequestCloseConfirmation: on,
    }});
});
const calls = (page: Page) => page.evaluate(() => (window as never as Fakes).keepOnCalls);
const live = (page: Page, recording: boolean) => page.evaluate(running => window['camera-list'].group(['cam0', 'cam1'], {recording: running}), recording);

test('T-APP-09 the store keeps the screen on during each recording that the server reports, also after a reconnect', async () => {
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: true}));
        await fakeBridge(page);
        await live(page, false);
        await live(page, true);   // no start request of this page: the API or another client started it
        await expect.poll(() => calls(page)).toEqual([true]);
        await page.evaluate(() => window['camera-list'].disconnect());
        await expect.poll(() => calls(page), 'the connection is lost').toEqual([true, false]);
        await live(page, true);
        await expect.poll(() => calls(page), 'the recording still runs at the reconnect').toEqual([true, false, true]);
        await live(page, false);
        await expect.poll(() => calls(page)).toEqual([true, false, true, false]);
        await page.evaluate(() => window['camera-list'].recordingAnswer(true));
        await expect.poll(() => calls(page), 'the record button of this page').toEqual([true, false, true, false, true]);
        await page.evaluate(() => window['camera-list'].recordingAnswer(false));
        await expect.poll(() => calls(page)).toEqual([true, false, true, false, true, false]);
    });
});

test('T-APP-09 a recording that starts or ends between two states of the server: the store and the screen follow the server', async () => {
    await withPage(async page => {
        await page.evaluate(() => window['camera-list'].start({cameras: 2, can60: true}));
        await page.evaluate(() => window['camera-list'].recordSidebar());
        await page.evaluate(() => window['camera-list'].sidebarState());
        await fakeBridge(page);
        const second = () => page.evaluate(() => window['camera-list'].sidebarTimings());
        await page.evaluate(() => window['camera-list'].recordingAnswer(true));   // and the API stops it at once: no new state
        await second();
        await second();
        expect(await calls(page), 'the answer can be newer than two messages').toEqual([true]);
        await second();
        await expect.poll(() => calls(page), 'the recording is over').toEqual([true, false]);
        await page.evaluate(() => window['camera-list'].sidebarState({}, {recording_in_progress: true, take_state: 'recording'}));
        await page.evaluate(() => window['camera-list'].recordingAnswer(false));   // and the API starts the next one at once
        await expect.poll(() => calls(page)).toEqual([true, false, true, false]);
        for (let i = 0; i < 3; i++) await second();
        await expect.poll(() => calls(page), 'the next recording runs').toEqual([true, false, true, false, true]);
    });
});

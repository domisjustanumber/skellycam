// Run: node --experimental-strip-types --test electron/main/services/tests/unit/keep-screen-on-calls.test.ts
// T-APP-10 (specs/recorder.md 9.5): the calls of api.ts and window-manager.ts, with a fake `electron`. The real modules
// load in Node: no window opens, and no test reaches a real screen or a session bus.
import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import { registerHooks } from 'node:module';
import path from 'node:path';
import test from 'node:test';

const calls: string[] = [];
const windows: FakeWindow[] = [];

class FakeWindow extends EventEmitter {
    id = 1;
    webContents = Object.assign(new EventEmitter(), { setWindowOpenHandler() {}, send() {} });
    reloads = 0;
    constructor() {
        super();
        windows.push(this);
    }
    isDestroyed() { return false; }
    loadFile() {}
    reload() { this.reloads++; }
}

// the start gives the number of calls since the last taken(), so 1
const powerSaveBlocker = { start: (type: string) => calls.push(`start ${type}`), stop: (id: number) => { calls.push(`stop ${id}`); } };
Object.assign(globalThis, { fakeElectron: { app: { isPackaged: false }, BrowserWindow: FakeWindow, powerSaveBlocker } });
const moduleOf = (source: string) => ({ url: `data:text/javascript,${encodeURIComponent(source)}`, shortCircuit: true });
const FAKES: Record<string, string> = {
    electron: `export const { app, BrowserWindow, powerSaveBlocker } = globalThis.fakeElectron;
        export const dialog = {}, ipcMain = {}, Menu = {}, MenuItemConstructorOptions = {}, shell = {};`,
    'electron-updater': 'export default { autoUpdater: {} };',
    '../index': 'export const APP_ENVIRONMENT = { IS_DEV: false };',   // the real index.ts starts the app
};
registerHooks({
    resolve(specifier, context, next) {
        if (specifier in FAKES) return moduleOf(FAKES[specifier]);
        // the app files import each other with no extension, as the bundler of the app allows
        return next(specifier.startsWith('.') && !path.extname(specifier) ? `${specifier}.ts` : specifier, context);
    },
});
const { api } = await import('../../../api.ts');
const { WindowManager } = await import('../../window-manager.ts');

const keepOn = api.createCaller({}).screen.keepOn;   // what ipc.ts calls for the path `screen.keepOn` of the page
const taken = () => calls.splice(0);

test('T-APP-10: the message of the page starts and stops the block', async () => {
    await keepOn(true);
    assert.deepEqual(taken(), ['start prevent-display-sleep']);
    await keepOn(false);
    assert.deepEqual(taken(), ['stop 1']);
});

test('T-APP-10: a crash of the page and the close of the window end the block', async () => {
    WindowManager.createMainWindow();
    const [window] = windows;
    await keepOn(true);
    taken();
    window.webContents.emit('render-process-gone', {}, { reason: 'crashed' });
    assert.deepEqual(taken(), ['stop 1']);
    assert.equal(window.reloads, 1);
    await keepOn(true);
    taken();
    window.emit('closed');
    assert.deepEqual(taken(), ['stop 1']);
});

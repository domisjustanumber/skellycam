// Run: node --experimental-strip-types --test packages/cameras/tests/unit/stored-settings.test.ts
// The stored camera settings under storageKeys.settings: a bad entry is skipped and the good ones load; a detect with a
// bad entry does not fail. A store that does not parse gives no settings.
import assert from 'node:assert/strict';
import test from 'node:test';
import { configureStore, createListenerMiddleware } from '@reduxjs/toolkit';
import type { CamerasDispatch, CamerasHost, CamerasRoot } from '../../host-types.ts';
import { startCameraListeners } from '../../store/camera-listeners.ts';
import type { CameraConfig } from '../../store/cameras-types.ts';
import { cameraDesiredConfigUpdated, cameraSelectionToggled, createCamerasReducer, identicalCamerasNoteClosed } from '../../store/cameras-slice.ts';
import { detectCameras } from '../../store/cameras-thunks.ts';
import { selectCameras, selectError } from '../../store/cameras-selectors.ts';
import { USER_DETECT } from '../../store/camera-updates.ts';
import { loadPersistedCameraSettings } from '../../store/camera-settings-storage.ts';

const KEY = 'host-camera-settings';
const storage = new Map<string, string>();
Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
        getItem: (key: string) => storage.get(key) ?? null,
        setItem: (key: string, value: string) => { storage.set(key, value); },
        removeItem: (key: string) => { storage.delete(key); },
    },
});

const good = { selected: false, desiredConfig: { exposure_mode: 'MANUAL', exposure: -9 }, focusRule: 2 };

type DetectedRow = { camera_id: string; previous_camera_id?: string; previous_camera_reason?: string | null; vendor_id?: number; product_id?: number; virtual?: boolean };

/** The app from its start, with the listener that stores the list. `open`: the cameras of a group that runs. */
function app(open: string[] = []) {
    let rows: DetectedRow[] = [];
    const answer = (json: unknown) => ({ ok: true, status: 200, statusText: 'OK', json: async () => json });
    const group = { configs: Object.fromEntries(open.map(id => [id, {}])), recording_in_progress: false,
                    cameras: Object.fromEntries(open.map(id => [id, { status: { state: 'ready' } }])) };
    const host: CamerasHost = {
        server: {
            detect: async () => answer({ cameras: rows.map((row, index) => ({ index, name: row.camera_id, virtual: false, usb_link: 'USB 3', supported_modes: [], ...row })) }),
            apply: async () => answer({}), searchExposure: async () => answer({}), closeAll: async () => answer({}),
        },
        live: () => ({ cameraGroups: open.length ? [group as never] : [], isRecording: false, serverPid: 1 }),
        usePreview: () => { throw new Error('no screen'); },
        useGuard: () => ({ requestGuardedAction: (_label, action) => action() }),
        storageKeys: { settings: KEY, filterVirtual: 'filter' },
    };
    const listener = createListenerMiddleware();
    const store = configureStore({
        reducer: { cameras: createCamerasReducer({ isServerState: (_a): _a is never => false, isServerGone: () => false, isRecordingStopped: () => false }, host.storageKeys) },
        middleware: getDefault => getDefault({ thunk: { extraArgument: { cameras: host } } }).prepend(listener.middleware),
    });
    startCameraListeners(listener.startListening.withTypes<CamerasRoot, CamerasDispatch>());
    return {
        store,
        async detect(now: DetectedRow[]) {
            rows = now;
            const result = await (store.dispatch as CamerasDispatch)(detectCameras(USER_DETECT));
            await new Promise(resolve => setTimeout(resolve));  // the listener
            return result;
        },
        row: (id: string) => selectCameras(store.getState()).find(camera => camera.id === id)!,
        async set(cameraId: string, config: Partial<CameraConfig>) {
            store.dispatch(cameraDesiredConfigUpdated({ cameraId, config }));
            await new Promise(resolve => setTimeout(resolve));
        },
    };
}

async function detect(ids: string[], later: DetectedRow[] = []) {
    const { store, detect: run } = app();
    let result = await run(ids.length ? ids.map(id => ({ camera_id: id })) : later);
    if (ids.length && later.length) result = await run(later);
    return { result, state: store.getState(), store };
}

const stored = () => loadPersistedCameraSettings(KEY);
const cams = (...ids: string[]): DetectedRow[] => ids.map(id => ({ camera_id: id }));

test('a stored entry with no desiredConfig is skipped: the good entry loads, and the store is not wiped', () => {
    storage.clear();
    storage.set(KEY, JSON.stringify({ cam0: good, cam1: { selected: true }, cam2: null, cam3: { selected: true, desiredConfig: 'x' } }));
    assert.deepEqual(loadPersistedCameraSettings(KEY), { cam0: good });
    assert.ok(storage.has(KEY), 'the store stays');
});

test('a detect with a bad stored entry does not fail; the good entry gives its settings', async () => {
    storage.clear();
    storage.set(KEY, JSON.stringify({ cam0: good, cam1: { selected: true } }));
    const { result, state } = await detect(['cam0', 'cam1']);
    assert.equal(result.type, detectCameras.fulfilled.type, String(selectError(state)));
    const cam0 = selectCameras(state).find(camera => camera.id === 'cam0')!;
    assert.deepEqual([cam0.selected, cam0.desiredConfig.exposure_mode, cam0.desiredConfig.exposure], [false, 'MANUAL', -9]);
    assert.ok(selectCameras(state).some(camera => camera.id === 'cam1'), 'the camera of the bad entry is listed with the defaults');
    assert.equal(stored().cam0.desiredConfig.exposure, -9, 'the good entry stays stored');
});

test('T-UNX-238: the settings of a camera follow it to its new ID, from the list and from the store', async () => {
    const now = [{ camera_id: 'new', previous_camera_id: 'old' }, { camera_id: 'twin' }];
    for (const [before, later] of [[['old'], now], [[], now]] as const) {
        storage.clear();
        storage.set(KEY, JSON.stringify({ old: good }));
        const { state } = await detect([...before], [...later]);
        const [moved, twin] = ['new', 'twin'].map(id => selectCameras(state).find(camera => camera.id === id)!);
        assert.deepEqual([moved.selected, moved.desiredConfig.exposure, moved.desiredConfig.camera_id, moved.actualConfig.camera_id], [false, -9, 'new', 'new']);
        assert.notEqual(twin.desiredConfig.exposure, -9, 'the equal camera has the defaults');
        assert.equal(selectCameras(state).length, 2);
    }
});

test('T-UNX-238: the note about two identical cameras is due one time: not after it is closed, at the next detect or after a restart', async () => {
    const now = [{ camera_id: 'new', previous_camera_id: 'old', previous_camera_reason: 'equal-camera' }, { camera_id: 'twin' }];
    storage.clear();
    const first = await detect(['old'], now);
    assert.equal(first.state.cameras.identicalCamerasNote, true);
    first.store.dispatch(identicalCamerasNoteClosed());
    assert.equal(first.store.getState().cameras.identicalCamerasNote, false);
    await (first.store.dispatch as CamerasDispatch)(detectCameras(USER_DETECT));
    assert.equal(first.store.getState().cameras.identicalCamerasNote, false, 'the server still gives the ID before');
    // the listener of the app stores the settings of each listed camera (camera-listeners.ts)
    storage.set(KEY, JSON.stringify({ new: good, twin: good }));
    assert.equal((await detect([], now)).state.cameras.identicalCamerasNote, false, 'a restart of the app');
});

test('T-UNX-238: no note for another change of an ID, and none for cameras that are new', async () => {
    for (const later of [[{ camera_id: 'new', previous_camera_id: 'old', previous_camera_reason: null }], [{ camera_id: 'new' }, { camera_id: 'twin' }]]) {
        storage.clear();
        storage.set(KEY, JSON.stringify({ old: good }));
        assert.equal((await detect([], later)).state.cameras.identicalCamerasNote, false);
    }
});

test('T-UNX-238: the settings that the new ID already has win over those of the ID before', async () => {
    storage.clear();
    storage.set(KEY, JSON.stringify({ old: good, new: { ...good, desiredConfig: { exposure_mode: 'MANUAL', exposure: -5 } } }));
    const { state } = await detect([], [{ camera_id: 'new', previous_camera_id: 'old' }]);
    assert.equal(selectCameras(state)[0].desiredConfig.exposure, -5);
});

test('T-REQ-290 a camera that is absent keeps its settings: over a detection, a change of another camera and a restart', async () => {
    storage.clear();
    const first = app();
    await first.detect(cams('cam0', 'cam1'));
    await first.set('cam1', { exposure_mode: 'MANUAL', exposure: -7 });
    first.store.dispatch(cameraSelectionToggled('cam1'));
    await first.detect(cams('cam0'));
    await first.set('cam0', { exposure_mode: 'MANUAL', exposure: -3 });
    assert.deepEqual([stored().cam0.desiredConfig.exposure, stored().cam1.desiredConfig.exposure], [-3, -7]);
    await first.detect([]);
    await first.detect(cams('cam0', 'cam1'));
    for (const now of [first, app()]) {
        await now.detect(cams('cam0', 'cam1'));
        assert.deepEqual([now.row('cam0').desiredConfig.exposure, now.row('cam1').desiredConfig.exposure], [-3, -7]);
        assert.deepEqual([now.row('cam0').selected, now.row('cam1').selected], [true, false], 'the tick too');
    }
});

test('T-REQ-290 while cameras are open, a camera that comes back is unticked with its settings (Q1061)', async () => {
    storage.clear();
    storage.set(KEY, JSON.stringify({ cam0: good, cam1: { ...good, selected: true } }));
    const now = app(['cam0']);
    await now.detect(cams('cam0'));
    await now.detect(cams('cam0', 'cam1'));
    assert.deepEqual([now.row('cam1').selected, now.row('cam1').desiredConfig.exposure], [false, -9]);
});

test('T-REQ-291 at most 50 cameras are stored: the one that was seen longest ago goes, and never one that is listed', async t => {
    storage.clear();
    t.mock.timers.enable({ apis: ['Date'], now: 1_000 });
    const now = app();
    // IDs of digits only: an object lists them in the order of the numbers, not of the writes
    const id = (n: number) => String(9_000 - n);
    for (let n = 0; n < 50; n++) { await now.detect(cams(id(n))); t.mock.timers.tick(1_000); }
    assert.equal(Object.keys(stored()).length, 50);
    await now.detect(cams(id(0)));  // seen again: now the second one is the oldest
    t.mock.timers.tick(1_000);
    await now.detect(cams('new0'));
    assert.deepEqual([id(0) in stored(), id(1) in stored(), id(2) in stored(), 'new0' in stored(), Object.keys(stored()).length], [true, false, true, true, 50]);
    const many = Array.from({ length: 60 }, (_, n) => `many${n}`);
    await now.detect(cams(...many));
    assert.deepEqual(Object.keys(stored()).sort(), many.sort(), 'more listed cameras than the limit: each stays');
});

test('T-REQ-291 a store of an older version, with no time, loads and loses nothing; it goes before a camera with a time', async () => {
    storage.clear();
    const old = Object.fromEntries(Array.from({ length: 49 }, (_, n) => [`old${n}`, good]));
    storage.set(KEY, JSON.stringify(old));
    const now = app();
    await now.detect(cams('old7', 'new0'));
    assert.equal(now.row('old7').desiredConfig.exposure, -9);
    assert.deepEqual(Object.keys(stored()).sort(), [...Object.keys(old), 'new0'].sort());
    await now.detect(cams('new1'));
    assert.deepEqual([Object.keys(stored()).length, 'old7' in stored(), 'new0' in stored(), 'new1' in stored()], [50, true, true, true]);
});

test('T-REQ-292 the entry of the ID before goes when the settings move; another listed camera with that ID keeps its own', async () => {
    storage.clear();
    storage.set(KEY, JSON.stringify({ old: good }));
    const moved = app();
    await moved.detect([{ camera_id: 'new', previous_camera_id: 'old', previous_camera_reason: 'equal-camera' }, { camera_id: 'twin' }]);
    assert.equal(moved.store.getState().cameras.identicalCamerasNote, true);
    assert.deepEqual([Object.keys(stored()).sort(), stored().new.desiredConfig.exposure], [['new', 'twin'], -9]);
    await moved.detect(cams('old'));
    assert.notEqual(moved.row('old').desiredConfig.exposure, -9, 'a camera that gets the ID later has the defaults');

    storage.clear();
    storage.set(KEY, JSON.stringify({ old: good }));
    const both = app();
    await both.detect([{ camera_id: 'new', previous_camera_id: 'old' }, { camera_id: 'old' }]);
    assert.deepEqual([both.row('old').desiredConfig.exposure, stored().old.desiredConfig.exposure], [-9, -9]);
});

test('T-REQ-293 a camera of another USB model with the same ID gets the defaults; a camera with no USB IDs loads its entry', async () => {
    storage.clear();
    const first = app();
    await first.detect([{ camera_id: 'video0', vendor_id: 0x046d, product_id: 0x085c }]);
    await first.set('video0', { exposure_mode: 'MANUAL', exposure: -7 });
    await first.detect([]);
    await first.detect([{ camera_id: 'video0', vendor_id: 0x046d, product_id: 0x085c }]);
    assert.equal(first.row('video0').desiredConfig.exposure, -7);
    await first.detect([]);
    await first.detect(cams('video0'));
    assert.equal(first.row('video0').desiredConfig.exposure, -7, 'no USB IDs');
    await first.detect([]);
    storage.set(KEY, JSON.stringify({ video0: { ...good, usbModel: '1133:2140' } }));
    const later = app();
    await later.detect([{ camera_id: 'video0', vendor_id: 0x1bcf, product_id: 0x2d50 }]);
    assert.notEqual(later.row('video0').desiredConfig.exposure, -9);
    assert.equal(stored().video0.usbModel, '7119:11600', 'from now on its own entry');
});

test('T-REQ-293 a virtual camera is not stored', async () => {
    storage.clear();
    storage.set('filter', 'false');
    const now = app();
    await now.detect([{ camera_id: 'cam0' }, { camera_id: 'obs', virtual: true }]);
    assert.ok(now.row('obs'));
    assert.deepEqual(Object.keys(stored()), ['cam0']);
});

test('a store that does not parse gives no settings, as before: the loader clears it and throws, and the detect goes on', async () => {
    storage.clear();
    storage.set(KEY, '{not json');
    assert.throws(() => loadPersistedCameraSettings(KEY));
    assert.ok(!storage.has(KEY));
    storage.set(KEY, '{not json');
    const { result } = await detect(['cam0']);
    assert.equal(result.type, detectCameras.fulfilled.type);
});

test('T-REQ-240: a stored size below 1280x720 loads as 1280x720; a size at or above it and the other settings stay', async () => {
    storage.clear();
    const sized = (width: number, height: number) => ({ ...good, desiredConfig: { ...good.desiredConfig, resolution: { width, height } } });
    storage.set(KEY, JSON.stringify({ cam0: sized(640, 480), cam1: sized(1920, 1080), cam2: sized(1280, 719) }));
    const { state } = await detect(['cam0', 'cam1', 'cam2']);
    const shown = selectCameras(state).map(({ id, desiredConfig: c }) => [id, c.resolution.width, c.resolution.height, c.exposure]);
    assert.deepEqual(shown, [['cam0', 1280, 720, -9], ['cam1', 1920, 1080, -9], ['cam2', 1280, 720, -9]]);
});

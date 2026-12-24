// Run: node --experimental-strip-types --test packages/cameras/tests/unit/stored-settings.test.ts
// The stored camera settings under storageKeys.settings: a bad entry is skipped and the good ones load; a detect with a
// bad entry does not fail. A store that does not parse gives no settings.
import assert from 'node:assert/strict';
import test from 'node:test';
import { configureStore } from '@reduxjs/toolkit';
import type { CamerasDispatch, CamerasHost } from '../../host-types.ts';
import { createCamerasReducer, identicalCamerasNoteClosed } from '../../store/cameras-slice.ts';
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

type DetectedRow = { camera_id: string; previous_camera_id?: string; previous_camera_reason?: string | null };

async function detect(ids: string[], later: DetectedRow[] = []) {
    let rows: DetectedRow[] = ids.length ? ids.map(id => ({ camera_id: id })) : later;
    const answer = (json: unknown) => ({ ok: true, status: 200, statusText: 'OK', json: async () => json });
    const host: CamerasHost = {
        server: {
            detect: async () => answer({ cameras: rows.map((row, index) => ({ index, name: row.camera_id, virtual: false, usb_link: 'USB 3', supported_modes: [], ...row })) }),
            apply: async () => answer({}), searchExposure: async () => answer({}), closeAll: async () => answer({}),
        },
        live: () => ({ cameraGroups: [], isRecording: false, serverPid: 1 }),
        usePreview: () => { throw new Error('no screen'); },
        useGuard: () => ({ requestGuardedAction: (_label, action) => action() }),
        storageKeys: { settings: KEY, filterVirtual: 'filter' },
    };
    const store = configureStore({
        reducer: { cameras: createCamerasReducer({ isServerState: (_a): _a is never => false, isServerGone: () => false, isRecordingStopped: () => false }, host.storageKeys) },
        middleware: getDefault => getDefault({ thunk: { extraArgument: { cameras: host } } }),
    });
    let result = await (store.dispatch as CamerasDispatch)(detectCameras(USER_DETECT));
    if (ids.length && later.length) {
        rows = later;
        result = await (store.dispatch as CamerasDispatch)(detectCameras(USER_DETECT));
    }
    return { result, state: store.getState(), store };
}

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
    assert.deepEqual(JSON.parse(storage.get(KEY)!).cam0, good, 'the good entry stays stored');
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

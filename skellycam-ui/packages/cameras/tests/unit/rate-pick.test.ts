// Run: node --experimental-strip-types --test packages/cameras/tests/unit/rate-pick.test.ts
// T-REQ-264 (specs/camera-requests.md 2.5, 2.8), the store part: the real reducer and thunks on a fake host.
import assert from 'node:assert/strict';
import test from 'node:test';
import { configureStore, createAction, createListenerMiddleware, createSlice } from '@reduxjs/toolkit';
import type { CamerasAppState, CamerasDispatch, CamerasHost, CamerasRoot } from '../../host-types.ts';
import type { CameraConfig } from '../../store/cameras-types.ts';
import { cameraDesiredConfigUpdated, cameraSelectionToggled, configCopiedToAll, createCamerasReducer } from '../../store/cameras-slice.ts';
import { applyCameraSettings, detectCameras, pickFrameRate, resetCameraSettings } from '../../store/cameras-thunks.ts';
import { startCameraListeners } from '../../store/camera-listeners.ts';
import { loadPersistedCameraSettings } from '../../store/camera-settings-storage.ts';
import { shortSizeText } from '../../store/frame-rates.ts';
import { USER_DETECT } from '../../store/camera-updates.ts';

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

type Modes = [number, number, number[]][];
const DEVICES: Record<string, Modes> = {
    fast: [[1920, 1080, [30, 60, 120]], [1280, 720, [30, 60, 120, 200]]],
    c922: [[1920, 1080, [30]], [1280, 720, [30, 60]]],
    slow: [[1920, 1080, [30]], [1280, 720, [30]]],
};
type Groups = Record<string, { configs: Record<string, CameraConfig>; cameras: Record<string, object> }>;
const liveState = createAction<{ state: CamerasAppState }>('host/liveState');
type Body = { camera_configs: Record<string, CameraConfig>; retry_camera_ids: string[] };

/** A store on a fake server that gives each request the state `ready`, and refuses one while `refuse` is set. */
function makeStore(devices = DEVICES) {
    const answer = (json: unknown, status = 200) => ({ ok: status === 200, status, statusText: 'x', json: async () => json });
    const requests: Body[] = [];
    const server = { refuse: false };
    const live = createSlice({ name: 'live', initialState: { groups: [] as Groups[string][] }, reducers: {},
        extraReducers: builder => builder.addCase(liveState, (state, action) => { state.groups = Object.values(action.payload.state.camera_groups) as never; }) });
    const show = () => Object.values((store.getState() as { live: { groups: Groups[string][] } }).live.groups);
    const host: CamerasHost = {
        server: {
            detect: async () => answer({ cameras: Object.entries(devices).map(([id, modes], index) => ({ camera_id: id, index, name: id, virtual: false, usb_link: 'USB 3',
                supported_modes: modes.map(([width, height, framerates]) => ({ width, height, framerates })) })) }),
            apply: async request => {
                const body = request as unknown as Body;
                requests.push(structuredClone(body));
                if (server.refuse) return answer({ detail: 'no' }, 409);
                const configs = { ...show()[0]?.configs };
                for (const [id, config] of Object.entries(body.camera_configs)) {
                    if (config.use_this_camera) configs[id] = config;
                    else delete configs[id];
                }
                open(configs);
                return answer({ camera_configs: configs, camera_failures: {}, warnings: [] });
            },
            searchExposure: async () => answer({}), closeAll: async () => answer({}),
        },
        live: () => ({ cameraGroups: show() as never, isRecording: false, serverPid: 1 }),
        usePreview: () => { throw new Error('no screen'); },
        useGuard: () => ({ requestGuardedAction: (_label, action) => action() }),
        storageKeys: { settings: KEY, filterVirtual: 'filter' },
    };
    const listeners = createListenerMiddleware();
    const store = configureStore({
        reducer: { live: live.reducer, cameras: createCamerasReducer({ isServerState: liveState.match, isServerGone: () => false, isRecordingStopped: () => false }, host.storageKeys) },
        middleware: getDefault => getDefault({ thunk: { extraArgument: { cameras: host } }, serializableCheck: false }).prepend(listeners.middleware),
    });
    startCameraListeners(listeners.startListening.withTypes<CamerasRoot, CamerasDispatch>());
    const dispatch = store.dispatch as unknown as CamerasDispatch;
    const cameras = () => (store.getState() as unknown as CamerasRoot).cameras.cameras;
    const open = (configs: Record<string, CameraConfig>, statuses: Record<string, object> = {}) => dispatch(liveState({ state: { camera_groups: {
        g: { configs, cameras: Object.fromEntries(Object.keys(configs).map(id => [id, { status: { state: 'ready', warnings: [], ...statuses[id] } }])) } } } as never }));
    const openAll = () => open(Object.fromEntries(cameras().filter(cam => cam.selected).map(cam => [cam.id, cam.desiredConfig])));
    const text = () => cameras().map(cam => `${cam.selected ? 'on' : 'off'} ${shortSizeText(cam.desiredConfig.resolution)}${cam.autoResolution === false ? ' picked' : ''}`);
    return { dispatch, cameras, requests, server, open, openAll, text };
}

const detected = async (devices = DEVICES) => {
    const made = makeStore(devices);
    await made.dispatch(detectCameras(USER_DETECT));
    return made;
};

test('T-REQ-264: a pick while the cameras run sends one request; the next picks give the ticks and the sizes back', async () => {
    storage.clear();
    const { dispatch, cameras, requests, openAll, text } = await detected();
    assert.deepEqual(text(), ['on 1080p', 'on 1080p', 'on 1080p'], 'the default size is Auto');
    openAll();
    await dispatch(pickFrameRate(60));
    assert.equal(requests.length, 1);
    assert.deepEqual(Object.entries(requests[0].camera_configs).map(([id, c]) => [id, c.use_this_camera, c.framerate, shortSizeText(c.resolution)]),
        [['fast', true, 60, '1080p'], ['c922', true, 60, '720p'], ['slow', false, 30, '1080p']]);
    assert.deepEqual(text(), ['on 1080p', 'on 720p', 'off 1080p']);
    assert.equal(loadPersistedCameraSettings(KEY).slow.selected, true, 'the tick that the rate took comes back after a restart');
    await dispatch(pickFrameRate(120));
    assert.deepEqual(text(), ['on 1080p', 'off 720p', 'off 1080p']);
    await dispatch(pickFrameRate(30));
    assert.deepEqual(text(), ['on 1080p', 'on 1080p', 'on 1080p']);
    assert.deepEqual(Object.entries(requests[2].camera_configs).map(([id, c]) => [id, c.use_this_camera, c.framerate]), [['fast', true, 30], ['c922', true, 30], ['slow', true, 30]]);
    dispatch(cameraSelectionToggled('c922'));  // the untick of the user stays
    await dispatch(pickFrameRate(60));
    await dispatch(pickFrameRate(30));
    assert.deepEqual(cameras().map(cam => cam.selected), [true, false, true]);
});

test('T-REQ-264: a refused pick gives back the rate, the ticks and the sizes', async () => {
    storage.clear();
    const { dispatch, cameras, server, openAll, text } = await detected();
    openAll();
    server.refuse = true;
    await dispatch(pickFrameRate(120));
    assert.deepEqual(text(), ['on 1080p', 'on 1080p', 'on 1080p']);
    assert.deepEqual(cameras().map(cam => cam.desiredConfig.framerate), [30, 30, 30]);
});

test('T-REQ-264: with no camera group a pick sends nothing; a detection keeps the rate, the ticks and the picked size', async () => {
    storage.clear();
    const { dispatch, requests, text } = await detected();
    dispatch(cameraDesiredConfigUpdated({ cameraId: 'c922', config: { resolution: { width: 1920, height: 1080 } }, autoResolution: false }));
    await dispatch(pickFrameRate(60));
    assert.equal(requests.length, 0);
    assert.deepEqual(text(), ['on 1080p', 'off 1080p picked', 'off 1080p']);
    await dispatch(detectCameras(USER_DETECT));
    assert.deepEqual(text(), ['on 1080p', 'off 1080p picked', 'off 1080p']);
    const next = await detected();  // a restart of the app
    assert.deepEqual(next.text(), ['on 1080p', 'off 1080p picked', 'off 1080p'], 'the stored rate, size and ticks');
    await next.dispatch(pickFrameRate(30));
    assert.deepEqual(next.text(), ['on 1080p', 'on 1080p picked', 'on 1080p']);
});

test('T-REQ-264: a stored 1280x720 and a size below the floor load as Auto; another size is a pick of the user', async () => {
    storage.clear();
    const stored = (width: number, height: number) => ({ selected: true, focusRule: 2, desiredConfig: { resolution: { width, height }, framerate: 30 } });
    storage.set(KEY, JSON.stringify({ fast: stored(1280, 720), c922: stored(1920, 1080), slow: stored(640, 360) }));
    assert.deepEqual((await detected()).text(), ['on 1080p', 'on 1080p picked', 'on 1080p']);
});

test('T-REQ-264: "Copy to N others" copies a size only to a camera that has the rate at it; Auto gives each camera its own', async () => {
    storage.clear();
    const { dispatch, cameras, text } = await detected();
    await dispatch(pickFrameRate(60));
    const size = (cameraId: string, width: number, height: number, autoResolution: boolean) =>
        dispatch(cameraDesiredConfigUpdated({ cameraId, config: { resolution: { width, height }, rotation: 1 }, autoResolution }));
    size('fast', 1920, 1080, false);
    dispatch(configCopiedToAll('fast'));
    assert.deepEqual(text(), ['on 1080p picked', 'on 720p', 'off 1080p'], 'the C922 has no 60 fps at 1080p: it keeps its size');
    assert.deepEqual(cameras().map(cam => cam.desiredConfig.rotation), [1, 1, 1], 'the other settings copy');
    size('c922', 1280, 720, false);
    dispatch(configCopiedToAll('c922'));
    assert.deepEqual(text().slice(0, 2), ['on 720p picked', 'on 720p picked']);
    size('c922', 1280, 720, true);
    dispatch(configCopiedToAll('c922'));
    assert.deepEqual(text().slice(0, 2), ['on 1080p', 'on 720p']);
});

test('T-REQ-264: a refused size goes back with its choice; a reset gives Auto', async () => {
    storage.clear();
    const { dispatch, server, openAll, text } = await detected();
    openAll();
    server.refuse = true;
    dispatch(cameraDesiredConfigUpdated({ cameraId: 'fast', config: { resolution: { width: 1280, height: 720 } }, autoResolution: false }));
    await dispatch(applyCameraSettings(['fast']));
    assert.equal(text()[0], 'on 1080p');
    server.refuse = false;
    dispatch(cameraDesiredConfigUpdated({ cameraId: 'fast', config: { resolution: { width: 1280, height: 720 } }, autoResolution: false }));
    await dispatch(applyCameraSettings(['fast']));
    assert.equal(text()[0], 'on 720p picked');
    await dispatch(resetCameraSettings(['fast']));
    assert.equal(text()[0], 'on 1080p');
});

test('T-REQ-264: the list keeps one rate when the server answers with the true rate 59.94; a long exposure moves with the rate', async () => {
    storage.clear();
    const { dispatch, cameras, requests, open, openAll } = await detected({ a: [[1280, 720, [30, 59.94]]], b: [[1280, 720, [30, 60]]] });
    dispatch(cameraDesiredConfigUpdated({ cameraId: 'b', config: { exposure_mode: 'MANUAL', exposure: -5 } }));
    openAll();
    await dispatch(pickFrameRate(60));
    assert.deepEqual(cameras().map(cam => cam.desiredConfig.framerate), [60, 60]);
    assert.equal(cameras()[1].desiredConfig.exposure, -6);
    const configs = Object.fromEntries(cameras().map(cam => [cam.id, cam.desiredConfig]));
    open({ a: { ...configs.a, framerate: 59.94 }, b: configs.b });
    await dispatch(applyCameraSettings());
    assert.equal(requests.length, 1, 'the true rate is no difference');
});

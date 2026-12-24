// cameras-slice.ts
import { createSlice, type ActionReducerMapBuilder, type PayloadAction } from '@reduxjs/toolkit';
import {
    type Camera,
    type CamerasState,
    type CameraConfig, extractConfigSettings,
} from './cameras-types.ts';
import {
    detectCameras,
    camerasConnectOrUpdate,
    closeCameras,
    searchExposure,
    desiredConfigsSet,
    frameRateChosen,
} from './cameras-thunks.ts';
import { copyHeldValues, serverStatusOf } from './exposure-row.ts';
import { clampControls, keepControls } from './control-row.ts';
import type { CamerasHost, CamerasMatchers } from '../host-types.ts';
import { loadFilterVirtual } from './camera-settings-storage.ts';
import { cameraStatesFromAppState, NOT_IN_GROUP, statusesAfterApply } from './camera-state.ts';
import { BUSY_STATES, chosenRate, nextRateChecking, rateCheckingAtResponse, replacesDesired } from './rate-choice.ts';
import { autoSize, camerasAtRate, longestExposure, modeAtRate, sameRate, sameSize } from './frame-rates.ts';
import { keptAfterDetect } from './camera-reopen.ts';
import { keepTicks, loadingEnded, loadingStarted, pendingAfterDetect, pendingAfterReject, ringNotClosedIds } from './camera-updates.ts';

const anyBusy = (state: CamerasState) => state.cameras.some(camera => BUSY_STATES.includes(camera.state ?? ''));

const autoSizeOf = (camera: Camera) => autoSize(camera.deviceInfo.supportedModes ?? [], camera.desiredConfig.framerate);

/** Copy the held value of each camera whose search is done into its desired config (camera-requests.md 1.3a, 1.8). */
function adoptHeldValues(state: CamerasState, groups: Parameters<typeof copyHeldValues>[1]): void {
    const desired = Object.fromEntries(state.cameras.map(camera => [camera.id, camera.desiredConfig]));
    const copied = copyHeldValues(desired, groups);
    if (copied === desired) return;
    state.cameras.forEach(camera => { camera.desiredConfig = copied[camera.id]; });
}

/** Clamp the desired focus and gain of each camera to the ranges of its live status (camera-requests.md 1.8). */
function fitDesiredToRanges(state: CamerasState, groups: Parameters<typeof serverStatusOf>[0]): void {
    state.cameras.forEach(camera => {
        const fitted = clampControls(camera.desiredConfig, serverStatusOf(groups, camera.id)?.controls);
        if (fitted === camera.desiredConfig) return;
        camera.desiredConfig = fitted;
    });
}

const countApplyEnd = (state: CamerasState, ids: string[]) => ids.forEach(id => { state.applyEnds[id] = (state.applyEnds[id] ?? 0) + 1; });

const initialState: CamerasState = {
    cameras: [],
    isPaused: false,
    error: null,
    rateChecking: false,
    selectionPending: [],
    selectionSending: [],
    selectionWaitsForState: false,
    selectionAnswered: {},
    noSpareNote: null,
    ringNote: null,
    identicalCamerasNote: false,
    loadingIds: [],
    applyingIds: [],
    applyEnds: {},
    applyRestore: null,
    closeCount: 0,
    applyCloseCount: 0,
    deviceChanges: null,
    detectedChanges: null,
    deviceChangesSeen: null,
    openCameraSettingsId: null,
    openCameraSettingsFrom: null,
    filterVirtualCameras: true,
    filterDetectDue: false,
};

/** The desired config of each named camera; the stored settings follow (camera-requests.md 1.8a, camera-listeners.ts). */
function setDesiredConfigs(state: CamerasState, configs: Record<string, CameraConfig>): void {
    state.cameras.forEach(camera => {
        const config = configs[camera.id];
        if (!config) return;
        camera.desiredConfig = config;
    });
}

/** The applied configs go back after a refused settings request. A size that goes back is "Auto" when it is the Auto size.
 * shortcut: a picked size that equals the Auto size goes back as "Auto"; keep the choice in `applyRestore` if that matters. */
function restoreConfigs(state: CamerasState, configs: Record<string, CameraConfig>): void {
    const sizes = Object.fromEntries(state.cameras.map(camera => [camera.id, camera.desiredConfig.resolution]));
    setDesiredConfigs(state, configs);
    state.cameras.forEach(camera => {
        const { resolution } = camera.desiredConfig, auto = autoSizeOf(camera);
        if (auto && !sameSize(resolution, sizes[camera.id])) camera.autoResolution = sameSize(resolution, auto);
    });
}

/** An apply request or a detection starts or ends: nothing goes while one runs (camera-requests.md 1.8). */
function setLoading(state: CamerasState, ids: string[]): void {
    state.loadingIds = ids;
}

/** The UI no longer has a camera group (a close of all cameras, a lost server): no row is live, and no selection
 * change waits or runs. */
function resetLive(state: CamerasState): void {
    state.selectionPending = [];
    state.selectionSending = [];
    state.selectionWaitsForState = false;
    state.selectionAnswered = {};
    state.noSpareNote = null;
    state.cameras.forEach(camera => {
        Object.assign(camera, NOT_IN_GROUP);
    });
    state.isPaused = false;
}

const reducers = {
        // Q495: pause freezes the display only; the cameras and a recording go on. Un-pause shows the current frame.
        displayPauseToggled(state: CamerasState) {
            state.isPaused = !state.isPaused;
        },
        // The camera list shows `error`; a new selection, Detect or Close makes it stale
        cameraErrorCleared(state: CamerasState) {
            state.error = null;
        },
        identicalCamerasNoteClosed(state: CamerasState) {
            state.identicalCamerasNote = false;
        },
        // On: the virtual rows go at once, with no request (they have no tick and no settings). Off: one detect lists them.
        filterVirtualCamerasToggled(state: CamerasState) {
            state.filterVirtualCameras = !state.filterVirtualCameras;
            if (state.filterVirtualCameras) state.cameras = state.cameras.filter(camera => !camera.deviceInfo.virtual);
            state.filterDetectDue = !state.filterVirtualCameras;
        },
        // ========== Selection ==========
        cameraSelectionToggled: (state: CamerasState, action: PayloadAction<string>) => {
            const camera = state.cameras.find(cam => cam.id === action.payload);
            if (camera && !camera.deviceInfo.virtual) {  // virtual cameras are not supported yet
                camera.selected = !camera.selected;
                camera.desiredConfig.use_this_camera = camera.selected;
                camera.rateTookTick = undefined;  // a tick of the user replaces it (camera-requests.md 2.5)
                // 1.8: while cameras are open, the request listener sends the tick at once (selectionRequest) [ADR-6YX0]
                if (state.cameras.some(cam => cam.inGroup) && !state.selectionPending.includes(camera.id)) {
                    state.selectionPending.push(camera.id);
                }
                state.noSpareNote = null;
            }
        },
        // The pending ticks give no request (a tick and an untick of one camera): nothing waits
        selectionSettled(state: CamerasState) {
            state.selectionPending = [];
        },

        // ========== Configuration ==========
        // User updates desired config
        cameraDesiredConfigUpdated: (
            state: CamerasState,
            action: PayloadAction<{
                cameraId: string;
                config: Partial<CameraConfig>;
                autoResolution?: boolean;  // a pick of the resolution: "Auto" or a size
            }>
        ) => {
            const camera = state.cameras.find(
                cam => cam.id === action.payload.cameraId
            );
            if (camera) {
                camera.desiredConfig = { ...camera.desiredConfig, ...action.payload.config };
                camera.autoResolution = action.payload.autoResolution ?? camera.autoResolution;
            }
        },


        configCopiedToAll: (state: CamerasState, action: PayloadAction<string>) => {
            const sourceCamera = state.cameras.find(cam => cam.id === action.payload);
            if (!sourceCamera) return;

            // Extract copyable settings (exclude identity fields)
            const { resolution = sourceCamera.desiredConfig.resolution, ...settings } = extractConfigSettings(sourceCamera.desiredConfig);

            state.cameras.forEach(camera => {
                if (camera.id === action.payload) return;
                camera.desiredConfig = { ...camera.desiredConfig, ...settings };
                // "Auto" gives each camera its own size; a camera with no mode at the picked size keeps its size (2.5)
                const copied = { ...camera, autoResolution: sourceCamera.autoResolution, desiredConfig: { ...camera.desiredConfig, resolution } };
                const mode = modeAtRate(copied, copied.desiredConfig.framerate);
                if (mode && 'block' in mode) return;
                camera.autoResolution = copied.autoResolution;
                camera.desiredConfig.resolution = mode?.size ?? resolution;
            });
        },

        openCameraSettings: (state: CamerasState, action: PayloadAction<{ id: string; from: 'row' | 'tile' }>) => {
            state.openCameraSettingsId = action.payload.id;
            state.openCameraSettingsFrom = action.payload.from;
        },
        closeCameraSettings: (state: CamerasState) => {
            state.openCameraSettingsId = null;
            state.openCameraSettingsFrom = null;
        },
};

// The action creators; createCamerasReducer makes a slice with the same name and reducers, so the types are equal.
const cameraActions = createSlice({ name: 'cameras', initialState, reducers });

function addCases(builder: ActionReducerMapBuilder<CamerasState>, host: CamerasMatchers): void {
        builder
            // ========== Detect Cameras ==========
            .addCase(detectCameras.pending, (state, action) => {
                setLoading(state, loadingStarted(state.loadingIds, action.meta.requestId));
                state.error = null;
                state.deviceChangesSeen = state.deviceChanges;  // each detection covers the changes so far (1.8)
                state.filterDetectDue = false;  // each detection sends the setting of the filter
            })
            .addCase(detectCameras.fulfilled, (state, action) => {
                setLoading(state, loadingEnded(state.loadingIds, action.meta.requestId));
                // a detection sent with the filter off that ends after a turn-on lists no virtual camera
                const detected = state.filterVirtualCameras ? action.payload.filter(cam => !cam.deviceInfo.virtual) : action.payload;
                // 1.8 [U Q1708]: a ticked camera of the group that the detection no longer lists keeps its row (the reopen
                // after an unplug)
                const kept = keptAfterDetect(state.cameras, new Set(detected.map(cam => cam.id)));
                // 1.8: while cameras are open, a new number or name, and a camera that is gone, go at once [B4CD 18]
                const groupIds = [...state.cameras, ...detected].filter(cam => cam.inGroup).map(cam => cam.id);
                const sendNow = pendingAfterDetect([...detected, ...kept], [...new Set(groupIds)]);
                state.selectionPending = [...new Set([...state.selectionPending, ...sendNow])];
                state.noSpareNote = null;
                if (action.payload.some(cam => cam.nowKnownByPort)) state.identicalCamerasNote = true;
                // one rate also for a new camera (2.8); a tick made while the detection ran stays (1.8)
                const next = [...keepTicks(detected, state.cameras), ...kept];
                state.cameras = camerasAtRate(next, chosenRate(state.cameras.length > 0 ? state.cameras : next), false);
            })
            .addCase(detectCameras.rejected, (state, action) => {
                const running = state.loadingIds.includes(action.meta.requestId);  // else it ended after a lost server (T-REQ-204)
                setLoading(state, loadingEnded(state.loadingIds, action.meta.requestId));
                if (running) state.error = action.error.message || 'Failed to detect cameras';
            })

            // ========== Connect Cameras ==========
            .addCase(camerasConnectOrUpdate.pending, (state, action) => {
                setLoading(state, loadingStarted(state.loadingIds, action.meta.requestId));
                // 1.8a: the cameras of this request show "Applying…" (with no configs: each selected camera)
                state.applyingIds = action.meta.arg?.configs ? Object.keys(action.meta.arg.configs)
                    : state.cameras.filter(camera => camera.selected).map(camera => camera.id);
                state.applyCloseCount = state.closeCount;
                const restore = action.meta.arg?.restore;
                state.applyRestore = restore ? { requestId: action.meta.requestId, configs: restore } : null;
                state.error = null;
                const kind = action.meta.arg?.kind;
                if (kind === 'select' || kind === 'rate') state.selectionSending = Object.keys(action.meta.arg?.configs ?? {});
                if (kind === 'select') state.selectionPending = [];  // the request holds each pending tick (selectionRequest)
            })
            .addCase(camerasConnectOrUpdate.fulfilled, (state, action) => {
                const running = state.loadingIds.includes(action.meta.requestId);  // else it ended after a lost server (T-REQ-204)
                setLoading(state, loadingEnded(state.loadingIds, action.meta.requestId));
                if (running) state.applyingIds = [];
                if (state.applyRestore?.requestId === action.meta.requestId) state.applyRestore = null;
                const { camera_configs: configs, camera_failures: failures, sentIds } = action.payload;
                countApplyEnd(state, sentIds);
                const kind = action.meta.arg?.kind ?? 'settings';
                const opens = kind === 'select' || kind === 'rate';  // a pick of a rate also opens and closes cameras
                if (opens && running) state.selectionSending = [];
                // An answer to a request that went before the last close of all cameras changes nothing (1.8)
                if (state.closeCount !== action.payload.closesAtSend) return;
                // The answer is newer than the live state: it decides the membership until a live state agrees (1.8)
                sentIds.forEach(id => { state.selectionAnswered[id] = id in configs; });
                // Q1055: no spare place, each camera reopened; the server keeps the failed ones failed (Q1078)
                if (opens) state.noSpareNote = action.payload.reopenedAll ? action.payload.failedIds ?? [] : null;
                // 1.8: an answer adds its cameras; none clears them (only a lost server) [U Q1174] [ADR-W5TP]
                const ring = ringNotClosedIds(action.payload.warnings);
                if (ring) state.ringNote = [...new Set([...(state.ringNote ?? []), ...ring])];
                const autoSent = sentIds.some(id => (configs[id] as CameraConfig | undefined)?.exposure_mode === 'AUTO');
                state.rateChecking = rateCheckingAtResponse(state.rateChecking, autoSent, anyBusy(state));
                const after = statusesAfterApply(state.cameras, configs, failures, sentIds);
                state.cameras.forEach(camera => {
                    const { status, sent } = after[camera.id];
                    Object.assign(camera, status);
                    const config = configs[camera.id] as CameraConfig | undefined;
                    if (!config) return;
                    camera.actualConfig = config;
                    // a camera not in the request, and each camera of a pick, keeps its unsaved edits (camera-requests.md 2.8)
                    if (replacesDesired(kind, sent, Boolean(failures?.[camera.id]))) {
                        // the server gives the true rate of the camera, for example 59.94: the list keeps the one rate of the group
                        const { framerate } = camera.desiredConfig;
                        camera.desiredConfig = { ...keepControls(config, camera.desiredConfig), ...(sameRate(config.framerate, framerate) ? { framerate } : {}) };
                    } else if (kind === 'rate' && sent && camera.desiredConfig.exposure_mode === 'MANUAL') {
                        // the server moved a value that does not fit the rate (exposure_clamped), so the list moves too (2.4)
                        camera.desiredConfig.exposure = Math.min(camera.desiredConfig.exposure, longestExposure(config.framerate));
                    }
                });
            })
            .addCase(camerasConnectOrUpdate.rejected, (state, action) => {
                const running = state.loadingIds.includes(action.meta.requestId);  // else it ended after a lost server (T-REQ-204)
                setLoading(state, loadingEnded(state.loadingIds, action.meta.requestId));
                countApplyEnd(state, state.applyingIds);
                if (running) state.applyingIds = [];
                // 1.8a: a refused settings request puts the applied configs back; not after a lost server did it
                if (state.applyRestore?.requestId === action.meta.requestId) {
                    restoreConfigs(state, state.applyRestore.configs);
                    state.applyRestore = null;
                }
                if (running) state.error = action.error.message || 'Failed to connect to cameras';
                state.rateChecking = false;
                if (action.meta.arg?.kind === 'rate' && running) state.selectionSending = [];
                if (action.meta.arg?.kind !== 'select') return;
                if (state.closeCount === state.applyCloseCount) {  // a 409 goes again at the next live state; else not again
                    state.selectionPending = pendingAfterReject(state.selectionPending, state.selectionSending, action.error.code, action.error.models);
                    state.selectionWaitsForState = action.error.code === '409';
                }
                if (running) state.selectionSending = [];  // also when the request failed after a close: no "Opening…" stays
            })


            // A pick of the one rate selector (camera-requests.md 2.8)
            .addCase(frameRateChosen, (state, action) => {
                state.cameras = camerasAtRate(state.cameras, action.payload.rate, true);
                state.rateChecking = action.payload.check;
            })

            // A reset (camera-requests.md 1.8a): the default size is "Auto"
            .addCase(desiredConfigsSet, (state, action) => {
                setDesiredConfigs(state, action.payload);
                state.cameras.filter(camera => camera.id in action.payload).forEach(camera => {
                    camera.autoResolution = true;
                    camera.desiredConfig.resolution = autoSizeOf(camera) ?? camera.desiredConfig.resolution;
                });
            })

            // ========== Close Cameras ==========
            .addCase(closeCameras.pending, (state) => {
                state.closeCount += 1;
            })
            .addCase(closeCameras.rejected, (state, action) => {
                state.error = action.error.message || 'Failed to close cameras';  // 1.8 [U Q1174]
            })
            .addCase(closeCameras.fulfilled, (state) => {
                resetLive(state);
            })

            .addCase(searchExposure.rejected, (state, action) => {
                state.error = action.error.message || 'The exposure search failed';
            })

            // ========== Exposure search on request (camera-requests.md 1.5) ==========
            // The server set each searched camera to Auto; its response carries the held values [A6].
            .addCase(searchExposure.fulfilled, (state, action) => {
                const { camera_configs: configs, results } = action.payload;
                state.cameras.forEach(camera => {
                    if (results[camera.id]?.state === 'done') camera.desiredConfig = { ...camera.desiredConfig, exposure_mode: 'AUTO' };
                });
                const cameras = Object.fromEntries(Object.entries(results).map(([id, result]) => [id, { status: { exposure_search: result } }]));
                adoptHeldValues(state, { camera_groups: { response: { configs, cameras } } });
            })

            // ========== The actions of the host (specs/shared-packages.md 7): matchers come after the cases ==========
            .addMatcher(host.isRecordingStopped, (state) => {
                state.deviceChangesSeen = null;  // also a recording that no live state showed [13D4 20]
            })

            // ========== Server state snapshot (authoritative) ==========
            // Reconcile the observed connection state from the pushed snapshot.
            .addMatcher(host.isServerState, (state, action) => {
                const live = cameraStatesFromAppState(Object.values(action.payload.state.camera_groups));
                state.cameras.forEach(camera => Object.assign(camera, live[camera.id] ?? NOT_IN_GROUP));
                state.selectionWaitsForState = false;  // a request that got 409 goes now (1.8)
                // 1.8 automatic rescan: the two counts of the server [ADR-13D4]
                state.deviceChanges = action.payload.state.device_changes ?? null;
                state.detectedChanges = action.payload.state.detected_changes ?? null;
                // Q1062: a rescan that a recording refused (409) runs after it; the recording blocks it meanwhile [13D4 20]
                if (Object.values(action.payload.state.camera_groups).some(group => group.recording_in_progress)) state.deviceChangesSeen = null;
                const liveIds = new Set(Object.values(action.payload.state.camera_groups).flatMap(group => Object.keys(group.configs)));
                for (const [id, inGroup] of Object.entries(state.selectionAnswered)) {
                    if (liveIds.has(id) === inGroup) delete state.selectionAnswered[id];  // the live state agrees
                }
                adoptHeldValues(state, action.payload.state);  // a search at an open: no response carries it [B14]
                fitDesiredToRanges(state, Object.values(action.payload.state.camera_groups));
                state.rateChecking = nextRateChecking(state.rateChecking, anyBusy(state), state.loadingIds.length > 0);
            })

            // On websocket disconnect, reset to "not connected" so nothing goes stale.
            .addMatcher(host.isServerGone, (state) => {
                // 1.8a: the lock ends with the connection; the request that runs did not change what the UI knows
                if (state.applyRestore) restoreConfigs(state, state.applyRestore.configs);
                state.applyRestore = null;
                state.applyingIds = [];
                setLoading(state, []);
                resetLive(state);
                state.ringNote = null;  // not at a Close All: the memory is still held (1.8) [ADR-VV21]
                state.deviceChanges = null;
                state.detectedChanges = null;
                state.deviceChangesSeen = null;
            });
}

/** The reducer of the module, for the key `cameras` of the store of the host. `host` gives the three actions of the host
 * that it takes in the same dispatch: the app_state message, the loss of the server and the end of a recording.
 * `storageKeys`: those of the host. The stored filter loads when the store is made, so the first render shows it. */
export function createCamerasReducer(host: CamerasMatchers, storageKeys: Pick<CamerasHost['storageKeys'], 'filterVirtual'>) {
    const initial = (): CamerasState => ({ ...initialState, filterVirtualCameras: loadFilterVirtual(storageKeys.filterVirtual) });
    return createSlice({ name: 'cameras', initialState: initial, reducers, extraReducers: builder => addCases(builder, host) }).reducer;
}

export const {
    displayPauseToggled,
    cameraErrorCleared,
    identicalCamerasNoteClosed,
    filterVirtualCamerasToggled,
    cameraSelectionToggled,
    selectionSettled,
    cameraDesiredConfigUpdated,
    configCopiedToAll,
    openCameraSettings,
    closeCameraSettings,
} = cameraActions.actions;

import { useCallback } from 'react';
import { useStore } from 'react-redux';
import type { CamerasHost } from '@skellycam/cameras';
import { backendFetch } from '@/services/electron-ipc/backend-fetch';
import { serverUrls } from '@/services/server/server-helpers/server-urls';
import { useServer } from '@/services/server/ServerContextProvider';
import { useRecordingGuard } from '@/components/RecordingGuardProvider';
import { tileRateOf } from './slices/connection/tile-rate';
import type { RootState } from './types';

const post = (body: unknown) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

/** What SkellyCam gives the camera module (specs/shared-packages.md 7). Import it only through the store: the two
 * providers import the store, so a first import of this file would run store.ts before this object exists. */
export const camerasHost: CamerasHost = {
    server: {
        detect: (query, request) => backendFetch(serverUrls.endpoints.detectCameras + query, post(request)),
        apply: (body, signal) => backendFetch(serverUrls.endpoints.camerasConnectOrUpdate, { ...post(body), signal }),
        searchExposure: cameraIds => backendFetch(serverUrls.endpoints.exposureAuto, post(cameraIds ? { camera_ids: cameraIds } : null)),
        closeAll: () => backendFetch(serverUrls.endpoints.closeAll, { method: 'DELETE' }),
        usbTree: () => backendFetch(serverUrls.endpoints.usbTree),
        cameraHolders: () => backendFetch(serverUrls.endpoints.cameraHolders),
    },
    live: (root: RootState) => ({
        cameraGroups: root.connection.cameraGroups, isRecording: root.recording.isRecording, serverPid: root.connection.serverPid,
    }),
    usePreview: () => {
        const { setTile, getTileTimings, getFramerateStore, connectedCameraIds, gridCameraIds, isConnected } = useServer();
        // one function for the life of the provider: the timers of the tiles and the rows start again for a new one
        const store = useStore<RootState>();
        const tileRate = useCallback((cameraId: string) => tileRateOf(getFramerateStore().tileRate(cameraId),
            store.getState().connection.cameraGroups, cameraId), [getFramerateStore, store]);
        return { setTile, tileTimings: getTileTimings, tileRate, connectedCameraIds, gridCameraIds, isConnected };
    },
    useGuard: () => useRecordingGuard(),
    storageKeys: { settings: 'skellycam-camera-settings', filterVirtual: 'skellycam-filter-virtual-cameras' },
};

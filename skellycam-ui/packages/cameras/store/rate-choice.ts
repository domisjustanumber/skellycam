import type { CameraStateName } from '../server-contract.ts';
import { modeAtRate } from './frame-rates.ts';

/**
 * A saved config with the "auto" rate (-1 or 0) loads as 30: the UI never sends -1 or 0, and the server refuses a
 * group whose cameras request different rates (camera-requests.md 2.2, 2.8).
 */
export function normalizeFramerate<T extends { framerate?: number }>(config: T): T {
    return config.framerate !== undefined && config.framerate <= 0 ? { ...config, framerate: 30 } : config;
}

/** The states of a camera that opens, searches or checks (camera-requests.md 2.4). */
export const BUSY_STATES: readonly string[] = ['starting', 'waiting', 'adjusting', 'checking'] satisfies CameraStateName[];

/** The choice of the selector: the desired rate of the first selected camera, else of the first camera. */
export function chosenRate(cameras: { selected: boolean; desiredConfig: { framerate: number } }[]): number {
    return (cameras.find(camera => camera.selected) ?? cameras[0])?.desiredConfig.framerate ?? 30;
}

type Size = { width: number; height: number };
type Config = { framerate: number; use_this_camera: boolean; resolution: Size };
interface PickCamera<C> {
    id: string;
    selected: boolean;
    autoResolution?: boolean;
    connectionStatus: string;
    failure?: { code?: string | null };
    desiredConfig: C;
    deviceInfo: { supportedModes?: { width: number; height: number; framerates: number[] }[] };
}
/** The failures that another rate can end. */
const RATE_FAILURES = ['rate-low', 'rate-high', 'no-mode'];

/**
 * The one apply request of a pick (camera-requests.md 2.8), from the list before and after `camerasAtRate`. Each camera of
 * the server's group goes with its applied config, so no pending edit goes: at the new rate with its "Auto" size, or closed
 * when it cannot use the rate. A camera that got its tick back goes with its desired config. `retry`: the cameras that failed
 * for the rate before.
 */
export function rateRequest<C extends Config>(before: PickCamera<C>[], after: PickCamera<C>[], groupConfigs: Record<string, C>,
                                              rate: number): { configs: Record<string, C>; retry: string[] } {
    const configs = Object.fromEntries(Object.entries(groupConfigs).map(([id, applied]): [string, C] => {
        const camera = after.find(cam => cam.id === id);
        const mode = camera ? modeAtRate(camera, rate) : null;
        if (mode && 'block' in mode) return [id, { ...applied, use_this_camera: false }];
        return [id, { ...applied, framerate: rate, use_this_camera: true,
                      resolution: mode && camera?.autoResolution !== false ? mode.size : applied.resolution }];
    }));
    for (const camera of after) {
        if (camera.selected && !(camera.id in configs) && !before.find(cam => cam.id === camera.id)?.selected) configs[camera.id] = camera.desiredConfig;
    }
    const retry = after.filter(cam => configs[cam.id]?.use_this_camera && cam.connectionStatus === 'error'
        && RATE_FAILURES.includes(cam.failure?.code ?? '')).map(cam => cam.id);
    return { configs, retry };
}

/** "Checking 60 fps…" at a live state (camera-requests.md 2.8): from a sent pick until no camera is busy and no apply
 * request of the UI runs. */
export const nextRateChecking = (checking: boolean, busy: boolean, applying: boolean): boolean => checking && (busy || applying);

/** "Checking 60 fps…" at the response of a pick: a camera in AUTO searches after it, so the next live state decides. */
export function rateCheckingAtResponse(checking: boolean, autoSent: boolean, busy: boolean): boolean {
    return autoSent ? checking : nextRateChecking(checking, busy, false);
}

/** The rate of the server's group, else `fallback`: the choice after a failed pick (2.8). */
export function groupRate(groupConfigs: Record<string, { framerate: number }>, fallback: number): number {
    return Object.values(groupConfigs)[0]?.framerate ?? fallback;
}

/**
 * Whether a response replaces the desired config of a camera: only a sent camera, not for a pick (2.8), and not for a
 * camera that the response reports as failed (the server left it alone or it failed again: the edit stays, ADR-Z7F3).
 */
export function replacesDesired(kind: string, sent: boolean, failed = false): boolean {
    return sent && kind !== 'rate' && !failed;
}

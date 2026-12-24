import { type CameraConfig, extractConfigSettings } from './cameras-types.ts';
import { dropOldControlFields } from './control-row.ts';
import { normalizeExposureMode } from './exposure-row.ts';
import { normalizeFramerate } from './rate-choice.ts';
import { sizeAtFloor } from './resolution-floor.ts';

// What we persist per camera: the user-tunable settings + selection state
export interface PersistedCameraSettings {
    selected: boolean;
    desiredConfig: Partial<CameraConfig>;
    autoResolution?: boolean;  // false: the user chose the size; a store of an older build does not have it
    lastSeen?: number;  // ms: the last time that the camera was listed (Q116); a store of an older build does not have it
    usbModel?: string;  // usbModelOf: the entry is not for a camera of another model
    focusRule?: number;  // 2: the focus is a value that the user set (ADR-GXE9); an older build stored the camera read
}

const FOCUS_RULE = 2;
const STORED_CAMERAS_LIMIT = 50;  // Q116

export type PersistedCameraSettingsMap = Record<string, PersistedCameraSettings>;

const isObject = (value: unknown): value is Record<string, unknown> =>
    typeof value === 'object' && value !== null && !Array.isArray(value);

/** `key`: the localStorage key of the host (`storageKeys.settings`, specs/shared-packages.md 7). */
export function loadPersistedCameraSettings(key: string): PersistedCameraSettingsMap {
    const raw = localStorage.getItem(key);
    if (raw === null) {
        return {};
    }
    try {
        const parsed: unknown = JSON.parse(raw);
        if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
            throw new Error(`Expected object in localStorage key "${key}", got ${typeof parsed}`);
        }
        // an entry with no desiredConfig object (an older or a hand-made store) is skipped, so the good ones still load
        return Object.fromEntries(Object.entries(parsed).filter(([, entry]) => isObject(entry) && isObject(entry.desiredConfig)));
    } catch (e) {
        // Corrupted data — nuke it and start fresh
        localStorage.removeItem(key);
        throw new Error(`Failed to parse persisted camera settings, cleared storage: ${e}`);
    }
}

/** Store the entries of the cameras that are `listed` now. The entry of an absent camera stays (Q116); of these, the ones that were
 * seen longest ago go when there are more than 50 in all. `moved`: old IDs whose settings went to a new ID; their entries go.
 * The time decides, not the order of the keys: an object lists an ID of digits only first. */
export function storeListedCameras(key: string, listed: PersistedCameraSettingsMap, moved: string[] = []): void {
    let stored: PersistedCameraSettingsMap = {};
    try {
        stored = loadPersistedCameraSettings(key);
    } catch {
        // a store that does not parse was cleared
    }
    const lastSeen = Date.now();
    const absent = Object.entries(stored).filter(([id]) => !(id in listed) && !moved.includes(id))
        .sort(([, a], [, b]) => (b.lastSeen ?? 0) - (a.lastSeen ?? 0))
        .slice(0, Math.max(0, STORED_CAMERAS_LIMIT - Object.keys(listed).length));
    const now = Object.entries(listed).map(([id, entry]) => [id, { ...entry, lastSeen }]);
    localStorage.setItem(key, JSON.stringify(Object.fromEntries([...absent, ...now])));
}

/** The USB vendor and product IDs as one text; undefined when the system does not give both. */
export const usbModelOf = (vendorId?: string | number | null, productId?: string | number | null): string | undefined =>
    vendorId == null || productId == null ? undefined : `${vendorId}:${productId}`;

/** The stored entry of a camera. Not one of another USB model: with OpenCV on Linux, the ID comes from the number of the video
 * node, so another camera can get the ID of an absent one. */
export function storedEntry(stored: PersistedCameraSettingsMap, cameraId: string, usbModel?: string): PersistedCameraSettings | undefined {
    const entry = stored[cameraId] as PersistedCameraSettings | undefined;
    return entry?.usbModel && usbModel && entry.usbModel !== usbModel ? undefined : entry;
}

/** The virtual-camera filter under `key` (`storageKeys.filterVirtual`): a JSON boolean, the stored form of FreeMoCap, so
 * a saved choice carries over (specs/shared-packages.md 7). An absent or bad value, or no storage, is true. */
export function loadFilterVirtual(key: string): boolean {
    try {
        const value: unknown = JSON.parse(localStorage.getItem(key) ?? 'true');
        return typeof value === 'boolean' ? value : true;
    } catch {
        return true;
    }
}

export function saveFilterVirtual(key: string, on: boolean): void {
    localStorage.setItem(key, JSON.stringify(on));
}

/** The desired config of a detected camera from its stored settings: the defaults, then the stored fields, normalized.
 * An entry with no `focusRule: 2` loads with `focus: null`, one time (camera-requests.md 1.8 [T34V 6]). */
export function storedDesiredConfig(defaultConfig: CameraConfig, saved: Partial<CameraConfig>, focusRule?: number): CameraConfig {
    const config = { ...defaultConfig, ...normalizeFramerate(normalizeExposureMode(dropOldControlFields(saved))) };
    // a size that an older build stored, below the floor: the server would refuse the whole request
    if (!sizeAtFloor(config.resolution.width, config.resolution.height)) config.resolution = { ...defaultConfig.resolution };
    return focusRule === FOCUS_RULE ? config : { ...config, focus: null };
}

/** Whether the size of a stored camera is "Auto": a store of an older build has no such field, and 1280x720 was its default. A
 * size below the floor loads as "Auto" too (camera-requests.md 2.5). */
export function storedAutoResolution(saved: PersistedCameraSettings): boolean {
    const size = saved.desiredConfig.resolution;
    return !size || !sizeAtFloor(size.width, size.height) || (saved.autoResolution ?? (size.width === 1280 && size.height === 720));
}

/** The settings entry of a camera. `selected`: also true for a tick that the rate took, so that it comes back after a restart. */
export function buildPersistedEntry(
    desiredConfig: CameraConfig,
    selected: boolean,
    autoResolution = true,
): PersistedCameraSettings {
    return {
        selected,
        autoResolution,
        // the focus and the gain of each camera go to its next open (camera-requests.md 1.8) [AP5N 7]
        // a desired 'auto' is stored as null: the camera keeps its own auto focus (ADR-GXE9)
        desiredConfig: { ...extractConfigSettings(desiredConfig), focus: typeof desiredConfig.focus === 'number' ? desiredConfig.focus : null,
                         gain: desiredConfig.gain ?? null },
        focusRule: FOCUS_RULE,
    };
}

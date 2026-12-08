import { type CameraConfig, extractConfigSettings } from './cameras-types.ts';
import { dropOldControlFields } from './control-row.ts';
import { normalizeExposureMode } from './exposure-row.ts';
import { normalizeFramerate } from './rate-choice.ts';

const STORAGE_KEY = 'skellycam-camera-settings';

// What we persist per camera: the user-tunable settings + selection state
export interface PersistedCameraSettings {
    selected: boolean;
    desiredConfig: Partial<CameraConfig>;
}

export type PersistedCameraSettingsMap = Record<string, PersistedCameraSettings>;

export function loadPersistedCameraSettings(): PersistedCameraSettingsMap {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw === null) {
        return {};
    }
    try {
        const parsed: unknown = JSON.parse(raw);
        if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
            throw new Error(`Expected object in localStorage key "${STORAGE_KEY}", got ${typeof parsed}`);
        }
        return parsed as PersistedCameraSettingsMap;
    } catch (e) {
        // Corrupted data — nuke it and start fresh
        localStorage.removeItem(STORAGE_KEY);
        throw new Error(`Failed to parse persisted camera settings, cleared storage: ${e}`);
    }
}

export function savePersistedCameraSettings(settings: PersistedCameraSettingsMap): void {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(settings));
}

export function clearPersistedCameraSettings(): void {
    localStorage.removeItem(STORAGE_KEY);
}

/** The desired config of a detected camera from its stored settings: the defaults, then the stored fields, normalized. */
export function storedDesiredConfig(defaultConfig: CameraConfig, saved: Partial<CameraConfig>): CameraConfig {
    return { ...defaultConfig, ...normalizeFramerate(normalizeExposureMode(dropOldControlFields(saved))) };
}

// Build a settings entry from a desired config + selection state
export function buildPersistedEntry(
    desiredConfig: CameraConfig,
    selected: boolean,
): PersistedCameraSettings {
    return {
        selected,
        // the focus and the gain of each camera go to its next open (camera-requests.md 1.8) [AP5N 7]
        desiredConfig: { ...extractConfigSettings(desiredConfig), focus: desiredConfig.focus ?? null, gain: desiredConfig.gain ?? null },
    };
}

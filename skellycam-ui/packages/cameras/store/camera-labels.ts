import type { CameraFailure } from '../server-contract.ts';
import { slowKey } from './frame-rates.ts';

interface LabelledCamera { id: string; index: number; name: string }

/** The camera label of rows, tiles and error texts: "Camera <n> · <name>" (Q13 of ADR-VYS7). */
export function cameraLabel(camera: LabelledCamera): string {
    return `Camera ${camera.index} · ${camera.name}`;
}

/** The label of the camera `id`; an id that no row of the list has stays the id (camera-requests.md 1.8d). */
export function cameraLabelOf(id: string, cameras: LabelledCamera[]): string {
    const camera = cameras.find(cam => cam.id === id);
    return camera ? cameraLabel(camera) : id;
}

/**
 * The label on a tile: "Cam <n> · <name>" (Q1368 of ADR-WAD0). The player builds the same text in its own
 * `packages/player/clock/clock.ts` (`tileLabelText`), because it imports nothing from the store: change both together.
 */
export function shortCameraLabel(camera: LabelledCamera): string {
    return `Cam ${camera.index} · ${camera.name}`;
}

/**
 * Replace each known camera id that "camera", "cameras" or "Camera" leads, or that is in a list such a word starts
 * ("cameras a, b and c", "recording cameras: a, b"), by its label; drop the word, but keep "cameras:" (1.8).
 * An id with no such word stays: ids are short hex texts that also occur in numbers, GUIDs and codes.
 */
export function labelText(text: string, cameras: LabelledCamera[]): string {
    if (cameras.length === 0) return text;
    const id = `(?:${cameras.map(cam => cam.id.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})(?!\\w)`;
    const named = new RegExp(`\\b([Cc]ameras?)(:?) (${id}(?:(?:, and |, | and )${id})*)`, 'g');
    const oneId = new RegExp(`(?<!\\w)${id}`, 'g');
    return text.replace(named, (_match, word: string, colon: string, list: string) => {
        const labels = list.replace(oneId, found => cameraLabel(cameras.find(cam => cam.id === found)!));
        return colon ? `${word}: ${labels}` : labels;
    });
}

/** The text of a failure by its code (unix-capture.md 4.6.3). */
const FAILURE_KEYS: Record<string, string> = {
    'camera-in-use': 'cameraInUse',
    'no-access': 'cameraNoAccess',
    'open-failed': 'cameraNotStarted',
    stalled: 'cameraStalled',
    'device-removed': 'cameraUnplugged',
    'not-found': 'cameraNotFound',
    'usb-bandwidth': 'usbBandwidth',
    'no-mode': 'noSuchMode',
    'not-ready': 'cameraNotReady',
    'first-frame-timeout': 'cameraNoImage',
    hung: 'cameraHung',
    'process-ended': 'cameraEnded',
    'previous-process-alive': 'cameraNotClosed',
    'not-killed': 'cameraNotClosed',
    'disk-stall': 'diskTooSlow',
    'control-failed': 'controlRefused',
};

/**
 * The one text of a failed camera, for its row and its tile, as an i18n key with its values, and the technical reason
 * for the tooltip. No failure object: the server state. `program`: the program that uses the camera, or null for a
 * process of an earlier SkellyCam that still closes (`useCameraPrograms`).
 */
export function failureMessage(
    failure: Omit<CameraFailure, 'camera_id'> | undefined,
    state: string | undefined,
    cameras: LabelledCamera[],
    program?: string | null,
): { key: string; values: Record<string, string>; technical?: { stage: string; reason: string } } {
    if (!failure) return { key: state === 'dead' ? 'cameraEnded' : 'tileFailed', values: {} };
    const { code, declared_fps: declared, measured_fps: measured } = failure;
    const reason = labelText(failure.reason, cameras).replace(/([^.!?])$/, '$1.');
    const technical = { stage: failure.stage, reason };
    if ((code === 'rate-low' || code === 'rate-high') && declared != null && measured != null) {
        return { key: code === 'rate-low' ? slowKey(declared) : 'cameraDeliversMoreFrames', technical,
                 values: { measured: measured.toFixed(1), fps: String(Number(declared.toFixed(2))) } };
    }
    // `below-floor` has two causes; only with a usable size does a lower resolution help
    if (code === 'below-floor') return { key: failure.reason.includes('1280x720') ? 'noUsableMode' : 'noModeAtRate', values: {}, technical };
    // each other `stream-error` can be a fault of the program and not of the USB connection (camera-requests.md 1.8c)
    if (code === 'camera-in-use' && program === null) return { key: 'cameraStillClosing', values: {}, technical };
    if (code === 'camera-in-use' && program) return { key: 'cameraInUseBy', values: { program }, technical };
    const key = code === 'stream-error' && failure.reason.startsWith('stream error') ? 'cameraStreamError' : FAILURE_KEYS[code ?? ''];
    return key ? { key, values: {}, technical } : { key: 'cameraFailedReason', values: { reason }, technical };
}

/** The messages with more advice in the tooltip: the key with `Help` at its end. */
export const HELP_KEYS = new Set(['cameraIsSlow', 'cameraIsSlowHighRate', 'usbBandwidth', 'cameraHung', 'cameraNoAccess']);

/** The most characters of the message under a camera in the list; the tooltip holds the whole text. */
export const ROW_MESSAGE_LIMIT = 90;

export function rowMessage(text: string): string {
    return text.length <= ROW_MESSAGE_LIMIT ? text : `${text.slice(0, ROW_MESSAGE_LIMIT - 1).trimEnd()}…`;
}

/** The USB link chip of a camera row as i18n keys (camera-requests.md 3.5); null for a detection with no usb_link. */
export function linkChip(deviceInfo: { virtual?: boolean; usbLink?: string }): { text: string; tooltip: string } | null {
    if (deviceInfo.virtual) return { text: 'usbLinkVirtual', tooltip: 'usbLinkVirtualTooltip' };
    if (deviceInfo.usbLink === undefined) return null;
    const speed = { 'USB 1': 'usbLink1', 'USB 2': 'usbLink2', 'USB 3': 'usbLink3' }[deviceInfo.usbLink] ?? 'usbLinkUnknown';
    return { text: speed, tooltip: `${speed}Tooltip` };
}

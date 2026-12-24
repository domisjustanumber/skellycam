import { cameraLabelOf } from './camera-labels.ts';

/** The warning of a camera whose USB connection corrupts its images (camera-requests.md 1.5, 1.8d). */
export const CORRUPT_IMAGES = 'corrupt_images';

interface ImageWarning { kind?: string; cause?: string; behind_hub?: boolean }

interface GroupWithWarnings {
    cameras?: Record<string, { status?: { warnings?: (ImageWarning & { kind: string })[] } | null }>;
}

const KEY_OF_CAUSE = new Map([['computer', 'corruptComputer'], ['hub', 'corruptAllOnHub']]);

/** The text of a warning that several cameras have at the same moment (1.8d), a key of this package. Undefined for each other
 * warning, also for a cause that this UI does not know: then the text of one camera alone shows. */
export function causeKey(warning: ImageWarning): string | undefined {
    if (warning.kind === 'skipped_images') return 'skippedImages';
    return warning.kind === CORRUPT_IMAGES ? KEY_OF_CAUSE.get(warning.cause ?? '') : undefined;
}

const warningsOf = (groups: GroupWithWarnings[]) => groups.flatMap(group => Object.values(group.cameras ?? {}))
    .flatMap(camera => camera.status?.warnings ?? []);

/** The texts of several cameras for the question before a recording, each one time. Skipped images ask nothing (1.8d). */
export function corruptCauseKeys(groups: GroupWithWarnings[]): string[] {
    return [...new Set(warningsOf(groups).filter(item => item.kind === CORRUPT_IMAGES).map(causeKey).filter(key => key !== undefined))];
}

/** The label of each camera that has the warning now for itself alone (no `causeKey`), in the order of the camera list; the ids with no row are last.
 * `behindHub`: only the cameras behind a USB hub. */
export function corruptCameraLabels(groups: GroupWithWarnings[], cameras: { id: string; index: number; name: string }[], behindHub = false): string[] {
    const ids = groups.flatMap(group => Object.entries(group.cameras ?? {}))
        .filter(([, camera]) => camera.status?.warnings?.some(item => item.kind === CORRUPT_IMAGES && !causeKey(item) && (!behindHub || item.behind_hub))).map(([id]) => id);
    const listed = cameras.filter(camera => ids.includes(camera.id)).map(camera => camera.id);
    return [...listed, ...ids.filter(id => !listed.includes(id))].map(id => cameraLabelOf(id, cameras));
}

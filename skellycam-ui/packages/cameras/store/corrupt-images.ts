import { cameraLabelOf } from './camera-labels.ts';

/** The warning of a camera whose USB connection corrupts its images (camera-requests.md 1.5, 1.8d). */
export const CORRUPT_IMAGES = 'corrupt_images';

interface GroupWithWarnings {
    cameras?: Record<string, { status?: { warnings?: { kind: string; behind_hub?: boolean }[] } | null }>;
}

/** The label of each camera that has the warning now, in the order of the camera list; the ids with no row are last.
 * `behindHub`: only the cameras behind a USB hub. */
export function corruptCameraLabels(groups: GroupWithWarnings[], cameras: { id: string; index: number; name: string }[], behindHub = false): string[] {
    const ids = groups.flatMap(group => Object.entries(group.cameras ?? {}))
        .filter(([, camera]) => camera.status?.warnings?.some(item => item.kind === CORRUPT_IMAGES && (!behindHub || item.behind_hub))).map(([id]) => id);
    const listed = cameras.filter(camera => ids.includes(camera.id)).map(camera => camera.id);
    return [...listed, ...ids.filter(id => !listed.includes(id))].map(id => cameraLabelOf(id, cameras));
}

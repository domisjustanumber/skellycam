// Only relative and type imports: the node unit test loads this file directly.
import type { TileRate } from '@skellycam/cameras';

/** The rate for the text of a tile. The dropped count shows only while the server records with the group of the camera (specs/preview.md
 * 6.4): in the preview it covers only the last 3 s, so it comes and goes. The rate and its warning always show. */
export function tileRateOf(rate: TileRate | null, groups: { configs: Record<string, unknown>; recording_in_progress: boolean }[], cameraId: string): TileRate | null {
    if (!rate?.dropped || groups.some(group => group.recording_in_progress && cameraId in group.configs)) return rate;
    return { ...rate, dropped: 0 };
}

import { useEffect, useState } from 'react';
import { useCamerasHost } from '../host.tsx';

const READ_INTERVAL_MS = 3000;  // the window of the rate: the number in the row does not change more often than it must

/** The rate of a camera while it is too slow, as "25.7"; null for each other camera. */
export function useSlowRate(cameraId: string): string | null {
    const { tileRate } = useCamerasHost().usePreview();
    const [slow, setSlow] = useState<string | null>(null);

    useEffect(() => {
        if (!tileRate) return;
        const read = () => {
            const rate = tileRate(cameraId);
            setSlow(rate?.slow && rate.fps !== null ? rate.fps.toFixed(1) : null);
        };
        read();
        const interval = setInterval(read, READ_INTERVAL_MS);
        return () => clearInterval(interval);
    }, [cameraId, tileRate]);

    return slow;
}

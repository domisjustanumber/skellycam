import React, { useEffect, useRef } from 'react';
import clsx from 'clsx';
import { useTranslation } from 'react-i18next';
import { shortCameraLabel } from '../store/camera-labels.ts';
import type { TileRate } from '../host-types.ts';

const UPDATE_INTERVAL_MS = 250;

/**
 * The texts at the bottom of a live tile. Left: the lines of the host above the camera. Right: the dropped frames above
 * the rate; a host can give 0 to hide them (SkellyCam: outside a recording). It writes the text with no React render. Only
 * a slow camera has an orange rate: it makes the app drop frames of the other cameras, which then have an orange dropped
 * count and a normal rate.
 */
export const CameraTileText: React.FC<{
    camera: { id: string; index: number; name: string };
    getRate: (cameraId: string) => TileRate | null;
}> = ({ camera, getRate }) => {
    const { t } = useTranslation('cameras');
    const linesRef = useRef<HTMLDivElement>(null);
    const droppedRef = useRef<HTMLDivElement>(null);
    const rateRef = useRef<HTMLDivElement>(null);
    const label = shortCameraLabel(camera);

    useEffect(() => {
        const update = () => {
            const rate = getRate(camera.id);
            if (linesRef.current) linesRef.current.textContent = rate?.lines?.join('\n') ?? '';
            if (droppedRef.current) droppedRef.current.textContent = rate?.dropped ? t('framesDropped', { count: rate.dropped }) : '';
            if (rateRef.current) {
                rateRef.current.textContent = `${rate?.fps == null ? '--' : rate.fps.toFixed(1)} fps`;
                rateRef.current.className = clsx(rate?.slow && 'camera-tile-text-warning');
            }
        };
        update();
        const interval = setInterval(update, UPDATE_INTERVAL_MS);
        return () => clearInterval(interval);
    }, [camera.id, getRate, t]);

    return (
        <div className="camera-tile-text font-mono">
            <div className="camera-tile-text-box">
                <div ref={linesRef} />
                <div className="camera-tile-text-name" title={label}>{label}</div>
            </div>
            <div className="camera-tile-text-box camera-tile-text-rate">
                <div ref={droppedRef} className="camera-tile-text-warning" />
                <div ref={rateRef} />
            </div>
        </div>
    );
};

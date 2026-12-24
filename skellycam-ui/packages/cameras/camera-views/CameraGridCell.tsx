import React, { useState, useRef } from 'react';
import ReactDOM from 'react-dom';
import clsx from 'clsx';
import { useTranslation } from 'react-i18next';
import { useCameraPrograms, useCamerasDispatch as useAppDispatch, useCamerasHost, useCamerasSelector as useAppSelector } from '../host.tsx';
import { selectCameraById, selectCameras } from '../store/cameras-selectors.ts';
import { cameraSelectionToggled, openCameraSettings, closeCameraSettings } from '../store/cameras-slice.ts';
import { retryCameras } from '../store/cameras-thunks.ts';
import { tileControls } from '../store/camera-state.ts';
import { HELP_KEYS, cameraLabel, failureMessage } from '../store/camera-labels.ts';
import { CameraView } from './CameraView.tsx';
import { CameraTileText } from './CameraTileText.tsx';
import { CameraGridSettingsModal } from './CameraGridSettingsModal.tsx';
import {IconButton, ButtonSm, Callout} from '@skellycam/style';

interface CameraGridCellProps {
    cameraId: string;
}

const stop = (e: React.MouseEvent) => e.stopPropagation();  // a click on a control does not start a drag of the cell

export const CameraGridCell: React.FC<CameraGridCellProps> = ({ cameraId }) => {
    const dispatch = useAppDispatch();
    const { t } = useTranslation('cameras');
    const camera = useAppSelector(state => selectCameraById(state, cameraId));
    const cameras = useAppSelector(selectCameras);
    const programs = useCameraPrograms();
    const host = useCamerasHost();
    const { tileRate } = host.usePreview();
    const isRecording = useAppSelector(state => host.live(state).isRecording);
    // one camera settings box at a time, from a row or a tile (camera-requests.md 1.8, preview-4b.md 5.6)
    const settingsOpen = useAppSelector(state => state.cameras.openCameraSettingsId === cameraId && state.cameras.openCameraSettingsFrom === 'tile');
    const [modalPos, setModalPos] = useState<{ top: number; left: number }>({ top: 80, left: 40 });
    const [retrying, setRetrying] = useState(false);
    const settingsBtnRef = useRef<HTMLButtonElement>(null);

    // shortcut: a camera with no row has no untick, so its tile has no X; it leaves at the next detection
    if (!camera) return <CameraView cameraId={cameraId} />;

    const { searching, starting, failed, canClose, canRetry } = tileControls(camera, isRecording);
    const label = cameraLabel(camera);
    const closeName = t('closeCameraLabel', { label });
    const busyText = isRecording ? t('stopRecordingFirst') : undefined;
    const failure = failureMessage(camera.failure, camera.state, cameras, programs[camera.id]);  // the words of the row

    const handleOpenSettings = () => {
        if (settingsOpen) {
            dispatch(closeCameraSettings());
            return;
        }
        if (settingsBtnRef.current) {
            const rect = settingsBtnRef.current.getBoundingClientRect();
            setModalPos({
                top: rect.bottom + 8,
                left: rect.left - 320 - 8,
            });
        }
        dispatch(openCameraSettings({ id: cameraId, from: 'tile' }));
    };

    // Close is an untick of the camera list: the panel sends it at once (camera-requests.md 1.8)
    const handleClose = () => {
        if (canClose) dispatch(cameraSelectionToggled(cameraId));
    };

    // Retry is the "Update Cameras" request for this one camera
    const handleRetry = async () => {
        if (!canRetry || retrying) return;
        setRetrying(true);
        try {
            await dispatch(retryCameras([cameraId])).unwrap();
        } catch {
            // the store keeps the error; the error line of the camera list shows it
        } finally {
            setRetrying(false);
        }
    };

    return (
        <div data-tile={cameraId} className="pos-rel w-full h-full">
            <CameraView cameraId={cameraId} />
            {host.bottomLeft && <div className="camera-tile-bottom-left">{host.bottomLeft(cameraId)}</div>}
            {tileRate && <CameraTileText camera={camera} getRate={tileRate} />}

            {/* Work in progress: a small box over the image, which keeps its full brightness */}
            {(searching || starting) && (
                <div className="camera-tile-message camera-tile-busy" role="status">
                    <span className="icon loader-icon icon-size-20" aria-hidden="true" />
                    <p>{t(searching ? 'settingExposure' : camera.state === 'waiting' ? 'cameraWaiting' : 'cameraOpening')}</p>
                </div>
            )}

            {/* A failed or dead camera: its reason, with Close and Retry */}
            {failed && (
                <div className="camera-tile-message" onMouseDown={stop}
                     title={[failure.technical && t('cameraFailedRow', failure.technical),
                             HELP_KEYS.has(failure.key) && t(`${failure.key}Help`, failure.values)].filter(Boolean).join(' ') || undefined}>
                    <Callout tone="error" action={<>
                        <ButtonSm buttonType="secondary" text={t('closeCamera')} textColor="" textClass="md"
                                  ariaLabel={closeName}
                                  title={busyText} disabled={!canClose} onClick={handleClose} />
                        <ButtonSm buttonType="secondary" text={t('retryCamera')} textColor="" textClass="md"
                                  ariaLabel={t('retryCameraLabel', { label })}
                                  title={busyText} disabled={!canRetry || retrying} onClick={handleRetry} />
                    </>}>
                        <p>{t(failure.key, failure.values)}</p>
                    </Callout>
                </div>
            )}

            {/* Overlay header — fades in on hover or keyboard focus; a camera is selected only in the camera list
                (preview-4b.md 5.6). The X at the top left closes the camera, in each state; it shows with the settings
                button (2026-12-08). */}
            <div className="camera-cell-overlay p-1">
                <IconButton
                    icon="close-icon"
                    className="icon-size-28 camera-tile-close"
                    ariaLabel={closeName}
                    disabled={!canClose}
                    onClick={handleClose}
                    onMouseDown={stop}

                    tooltip={true}
                    tooltipText={busyText ?? closeName}
                    tooltipPosition="pos-right"
                />
                <div className="flex-1" />

                <IconButton
                    ref={settingsBtnRef}
                    icon="settings-icon"
                    onClick={handleOpenSettings}
                    className={clsx('icon-size-28 camera-settings-toggle', settingsOpen && 'activated')}
                    ariaExpanded={settingsOpen}

                    tooltip={true}
                    tooltipText="Camera settings"
                    tooltipPosition="pos-left"

                    onMouseDown={(e: React.MouseEvent) => e.stopPropagation()}
                />
            </div>

            {/* Portal — renders outside the transformed grid cell */}
            {settingsOpen && ReactDOM.createPortal(
                <CameraGridSettingsModal
                    camera={camera}
                    initialPos={modalPos}
                    onClose={() => dispatch(closeCameraSettings())}
                />,
                document.body
            )}
        </div>
    );
};

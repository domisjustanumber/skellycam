import React, { useEffect, useRef, useState } from 'react';
import { useCamerasDispatch as useAppDispatch, useCamerasHost, useCamerasSelector as useAppSelector } from '../host.tsx';
import { cameraDesiredConfigUpdated, configCopiedToAll } from '../store/cameras-slice.ts';
import { applyCameraSettings, resetCameraSettings, searchExposure } from '../store/cameras-thunks.ts';
import { settingsLock } from '../store/camera-updates.ts';
import { searchBlocked, serverStatusOf } from '../store/exposure-row.ts';
import { useTranslation } from 'react-i18next';
import { selectCameras, selectIsLoading } from '../store/cameras-selectors.ts';
import {ButtonSm, IconButton, NameDropdownSelector, SegmentedControl} from '@skellycam/style';
import { type Camera, type CameraConfig, type ExposureMode, type RotationValue, ROTATION_OPTIONS, ROTATION_DEGREE_LABELS } from '../store/cameras-types.ts';
import { CameraConfigControl } from '../camera-config-panel/CameraConfigControl.tsx';
import { autoSize, fpsText, sameRate, sizeText } from '../store/frame-rates.ts';
import { controlRow, exposureSlider, focusMode, manualExposure, manualFocus } from '../store/control-row.ts';

interface CameraGridSettingsModalProps {
    camera: Camera;
    initialPos: { top: number; left: number };
    onClose: () => void;
}

const PRESET_SIZES = [{ width: 1280, height: 720 }, { width: 1920, height: 1080 }];

const Row:React.FC<{ label: string; indent?: boolean; children: React.ReactNode }> = ({
    label,
    indent,
    children,
}) => (
    <div
        className={`text-input-container gap-1 p-1 br-1 flex justify-content-space-between ${indent ? 'items-start' : 'items-center'}`}
        // style={{ paddingLeft: indent ? '1.5rem' : undefined }}
    >
        <p
            className={`settings-row-label text md text-gray text-nowrap flex items-center gap-1 ${indent ? 'camera-control-line' : ''}`}
        >
            {indent && <span className="icon icon-size-20 subcat-icon"></span>}
            {label}
        </p>
        <div className="flex-1 flex justify-content-flex-end flex-end">
            {children}
        </div>
    </div>
);

/** The rows that the lock of camera-requests.md 1.8a disables: a disabled fieldset disables each control in it. */
const Lockable: React.FC<{ locked: boolean; children: React.ReactNode }> = ({ locked, children }) => (
    <fieldset disabled={locked} className="settings-lockable flex flex-col gap-1">
        {children}
    </fieldset>
);

export const CameraGridSettingsModal: React.FC<CameraGridSettingsModalProps> = ({ camera, initialPos, onClose }) => {
    const dispatch = useAppDispatch();
    const allCameras = useAppSelector(selectCameras);
    const host = useCamerasHost();
    const groups = useAppSelector(state => host.live(state).cameraGroups);
    const isRecording = useAppSelector(state => host.live(state).isRecording);
    const { connectedCameraIds } = host.usePreview();
    const { t } = useTranslation('cameras');
    const isLoading = useAppSelector(selectIsLoading);
    const applyingIds = useAppSelector(state => state.cameras.applyingIds);
    const [askResetAll, setAskResetAll] = useState(false);
    const otherCamerasCount = allCameras.length - 1;
    const [pos, setPos] = useState(initialPos);
    const dragRef = useRef<{ startX: number; startY: number; startTop: number; startLeft: number } | null>(null);
    const modalRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        const handleKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
        window.addEventListener('keydown', handleKey);
        return () => window.removeEventListener('keydown', handleKey);
    }, [onClose]);

    useEffect(() => {
        const handleClickOutside = (e: MouseEvent) => {
            if (!modalRef.current || modalRef.current.contains(e.target as Node)) return;
            // a typed value goes at the blur, and a field that goes away with the box gives none
            if (modalRef.current.contains(document.activeElement)) (document.activeElement as HTMLElement).blur();
            onClose();
        };
        document.addEventListener('mousedown', handleClickOutside);
        return () => document.removeEventListener('mousedown', handleClickOutside);
    }, [onClose]);

    // camera-requests.md 1.8a [U Q1433]: each change goes to this camera at once (or waits when it cannot go now)
    const handleConfigChange = (patch: Partial<CameraConfig>, autoResolution?: boolean) => {
        dispatch(cameraDesiredConfigUpdated({ cameraId: camera.id, config: { ...camera.desiredConfig, ...patch }, autoResolution }));
        void dispatch(applyCameraSettings([camera.id]));
    };

    const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
        if ((e.target as HTMLElement).closest('button, input, select')) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        dragRef.current = { startX: e.clientX, startY: e.clientY, startTop: pos.top, startLeft: pos.left };
        e.currentTarget.style.cursor = 'grabbing';
    };

    const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
        if (!dragRef.current || !e.currentTarget.hasPointerCapture(e.pointerId)) return;
        const dx = e.clientX - dragRef.current.startX;
        const dy = e.clientY - dragRef.current.startY;
        setPos({ top: dragRef.current.startTop + dy, left: dragRef.current.startLeft + dx });
    };

    const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
        if (dragRef.current) {
            e.currentTarget.releasePointerCapture(e.pointerId);
            e.currentTarget.style.cursor = 'grab';
            dragRef.current = null;
        }
    };

    const config = camera.desiredConfig;
    const isManual = config.exposure_mode === 'MANUAL';
    const modes = camera.deviceInfo.supportedModes ?? [];
    const auto = autoSize(modes, config.framerate);
    // a source that gives no mode list (OpenCV) takes one of these sizes; with no list there is no "Auto"
    const sizeOptions = modes.length === 0 ? PRESET_SIZES.map(size => ({ value: sizeText(size), label: sizeText(size), disabled: false }))
        : [{ value: 'auto', label: auto ? t('autoSize', { size: sizeText(auto) }) : t('auto'), disabled: !auto },
        ...modes.map(mode => ({ value: sizeText(mode), label: sizeText(mode), detail: t('upToFps', { fps: fpsText(Math.max(...mode.framerates)) }),
                                disabled: !mode.framerates.some(rate => sameRate(rate, config.framerate)) }))];
    const hasHeldValue = config.exposure_found_at_fps != null;
    const server = serverStatusOf(groups, camera.id);
    const noManualExposure = (server?.warnings ?? []).some(item => item.kind === 'no_manual_exposure');
    // the sliders (camera-requests.md 1.8): the range of the live status; exposure and gain have one mode
    const controls = server?.controls;
    const applied = groups.find(group => camera.id in group.configs)?.configs[camera.id];
    const controlRowOf = (name: 'focus' | 'gain') => controlRow(name, controls?.[name] ?? undefined, config,
                                                               camera.connectionStatus === 'connected', isRecording);
    const gainRow = controlRowOf('gain');
    const focusRow = controlRowOf('focus');
    const focusBy = focusMode(controls?.focus, config, applied);
    // a mode that the camera does not have is not offered; the mode that is set always shows
    const cameraDecides = { value: 'CAMERA', label: t('cameraDecides') };
    // known only while the camera is open; a source that gives no control range (OpenCV) has no mode list either
    const cameraCanDecide = controls?.exposure ? controls.exposure.auto_supported === true : modes.length > 0;
    const exposureModes = [{ value: 'AUTO', label: t('auto') }, { value: 'MANUAL', label: t('manualMode') },
                           ...(cameraCanDecide || config.exposure_mode === 'CAMERA' ? [cameraDecides] : [])];
    const focusModes = [{ value: 'MANUAL', label: t('manualMode') },
                        ...(controls?.focus?.auto_supported || focusBy === 'CAMERA' ? [cameraDecides] : [])];
    // the link is off with no stream, in a take, and while a camera starts, waits or searches (1.5: else 409)
    const canSearch = connectedCameraIds.includes(camera.id) && !isRecording && !searchBlocked(groups);
    // 1.8a, 1.8b: the lock of this camera; "Reset all" needs no recording and no request in work
    const lock = settingsLock(camera, isRecording, isLoading, applyingIds);
    const groupLocked = isRecording || isLoading;
    const handleExposureMode = (mode: string) => {
        if (mode === config.exposure_mode) return;
        // a change to Auto starts the exposure and gain search on the open camera (1.2 (c))
        handleConfigChange(mode === 'MANUAL' ? manualExposure(controls, config.exposure, config.framerate) : { exposure_mode: mode as ExposureMode });
    };
    const handleFocusMode = (mode: string) => {
        if (mode !== focusBy) handleConfigChange(mode === 'CAMERA' ? { focus: 'auto' } : manualFocus(controls?.focus));
    };

    return (
   
    <div
          className="camera-settings-container fit-content reveal slide-down camera-settings-modal modal draggable border-1 border-black elevated-sharp flex flex-col p-1 bg-dark br-2 reveal fadeIn gap-1 pos-fixed cursor-grab"
          ref={modalRef}
          style={{"--settings-box-top": `${pos.top}px`, "--settings-box-left": `${pos.left}px`} as React.CSSProperties}  // the place where it opened, then where the user drags it
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onClick={(e) => e.stopPropagation()}
        >
        <div className='fit-content flex flex-col right-0 p-2 gap-1 bg-middark br-1 z-1'>
          {/* Header */}
          <div
            className="subaction-header-container justify-content-space-between gap-1 br-1 flex justify-between items-center h-25 p-1"
            // style={{ borderBottom: "1px solid var(--color-text-muted)" }}
          >
            <p className="text-nowrap text-left bg-md text-darkgray">Camera settings</p>
            <div className='flex flex-row gap-1'>
              <ButtonSm
                  text={
                otherCamerasCount > 0
                  ? `Copy to ${otherCamerasCount} other${otherCamerasCount > 1 ? "s" : ""}`
                  : "No other cameras"
              }
              iconClass="copyover-icon"
              buttonType={otherCamerasCount === 0 ? "disabled" : ""}
              disabled={lock !== null}
              onClick={() => {
                if (otherCamerasCount === 0) return;
                dispatch(configCopiedToAll(camera.id));
                void dispatch(applyCameraSettings(allCameras.filter(c => c.id !== camera.id).map(c => c.id)));
              }}
            />
       
            </div>
          </div>
          {/* why the controls are locked (camera-requests.md 1.8a); a live region that stays mounted */}
          <p role="status" className="settings-lock-line text sm text-gray text-wrap">{lock ? t(lock) : ''}</p>

          <Lockable locked={lock !== null}>

          {/* Rotate */}
          <Row label="Rotate">
            <SegmentedControl
              options={ROTATION_OPTIONS.map((o: RotationValue) => ({
                label: ROTATION_DEGREE_LABELS[o],
                value: String(o),
              }))}
              value={String(config.rotation ?? -1)}
              onChange={(v) =>
                handleConfigChange({ rotation: Number(v) as RotationValue })
              }
              size="sm"
              className="segmented-control-sm bg-darkgray"
            />
          </Row>

          {/* Resolution: Auto, then each size of the camera with its top rate; a size without the rate of the group is greyed */}
          <Row label="Resolution">
            <NameDropdownSelector
              fitWidest
              ariaLabel="Resolution"
              options={sizeOptions}
              initialValue={camera.autoResolution === false || modes.length === 0 ? sizeText(config.resolution) : 'auto'}
              note={sizeOptions.some((option) => option.disabled) ? t('sizesNeedLowerFps') : undefined}
              onChange={(value) => {
                const size = value === 'auto' ? auto : [...modes, ...PRESET_SIZES].find((m) => sizeText(m) === value);
                if (size) handleConfigChange({ resolution: { width: size.width, height: size.height } }, value === 'auto');
              }}
            />
          </Row>

          {/* One mode for exposure and gain; a camera with no manual exposure has no mode choice (1.9) */}
          <Row label={t('exposureAndGain')}>
            {noManualExposure ? (
              <p className="text sm text-gray">{t('noManualExposure')}</p>
            ) : (
              <div className="camera-control-width">
                <NameDropdownSelector fitWidest ariaLabel={t('exposureAndGain')} options={exposureModes}
                                      initialValue={config.exposure_mode} onChange={handleExposureMode} />
              </div>
            )}
          </Row>
          </Lockable>

          {/* Auto and Camera decides: the same rows with no slider. Auto: a new search for this camera only (camera-requests.md 1.8) */}
          {!isManual && !noManualExposure && (
            <Row label={t('exposureLabel')} indent>
              <CameraConfigControl label={t('exposureLabel')} row={{ kind: 'value', value: controls?.exposure?.value ?? (hasHeldValue ? config.exposure : null) }}>
                {config.exposure_mode === 'AUTO' && (
                  <ButtonSm
                    text={hasHeldValue ? t('searchExposureAgain') : t('searchExposure')}
                    buttonType={canSearch ? "" : "disabled"}
                    onClick={() => { if (canSearch) dispatch(searchExposure([camera.id])); }}
                  />
                )}
              </CameraConfigControl>
            </Row>
          )}
          {!isManual && controls?.gain?.value != null && (
            <Row label={t('gain')} indent>
              <CameraConfigControl label={t('gain')} row={{ kind: 'value', value: controls.gain.value }} />
            </Row>
          )}

          <Lockable locked={lock !== null}>
          {/* The sliders send at the release (1.8a) */}
          {isManual && !noManualExposure && (
            <Row label={t('exposureLabel')} indent>
              <CameraConfigControl label={t('exposureLabel')} row={exposureSlider(controls?.exposure, config.exposure ?? -7, config.framerate)}
                                   onCommit={(v) => handleConfigChange({ exposure: v })} />
            </Row>
          )}
          {gainRow.kind !== 'hidden' && (
            <Row label={t('gain')} indent>
              <CameraConfigControl label={t('gain')} row={gainRow} onCommit={(v) => handleConfigChange({ gain: v })} />
            </Row>
          )}

          {focusRow.kind !== 'hidden' && (
            <Row label={t('focus')}>
              {focusRow.kind === 'slider'
                ? <div className="camera-control-width">
                    <NameDropdownSelector fitWidest ariaLabel={t('focus')} options={focusModes} initialValue={focusBy} onChange={handleFocusMode} />
                  </div>
                : <CameraConfigControl label={t('focus')} row={focusRow} />}
            </Row>
          )}
          {focusRow.kind === 'slider' && (
            <Row label={t('focus')} indent>
              <CameraConfigControl label={t('focus')} row={focusBy === 'MANUAL' ? focusRow : { kind: 'value', value: controls?.focus?.value }} onCommit={(v) => handleConfigChange({ focus: v })} />
            </Row>
          )}
          </Lockable>

          {/* Footer: Reset of this camera and of all cameras (camera-requests.md 1.8a) [U Q1433, Q1436] */}
          <div className="camera-settings-footer flex flex-row gap-1 pt-1">
            <IconButton
              icon="clear-icon"
              disabled={groupLocked}
              onClick={() => setAskResetAll(true)}
              title={t('resetAllCameraSettings')}
              ariaLabel={t('resetAllCameraSettings')}
            />
            <ButtonSm
              text={t('resetCamera')}
              title={t('resetCameraTooltip')}
              disabled={lock !== null}
              onClick={() => void dispatch(resetCameraSettings([camera.id]))}
            />
          </div>
          {askResetAll && (
            <div className="reset-all-question flex flex-row flex-wrap items-center gap-1 p-1">
              <p className="text sm text-gray flex-1 text-wrap">{t('resetAllQuestion')}</p>
              <ButtonSm text={t('cancel')} onClick={() => setAskResetAll(false)} />
              <ButtonSm text={t('resetCamera')} disabled={groupLocked} className="btn-danger"
                        onClick={() => { setAskResetAll(false); void dispatch(resetCameraSettings()); }} />
            </div>
          )}
          </div>
        </div>
    
    );
};

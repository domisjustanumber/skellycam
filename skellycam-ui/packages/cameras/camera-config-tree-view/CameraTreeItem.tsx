import React, { useId, useRef, useState } from "react";
import ReactDOM from "react-dom";
import clsx from "clsx";
import { useTranslation } from "react-i18next";
import { CameraGridSettingsModal } from "../camera-views/CameraGridSettingsModal.tsx";
import {ButtonSm, Checkbox as DesignerCheckbox, Tooltip, IconButton} from '@skellycam/style';
import { getConfigSummary, type Camera } from "../store/cameras-types.ts";
import { useCameraPrograms, useCamerasDispatch as useAppDispatch, useCamerasHost, useCamerasSelector as useAppSelector } from "../host.tsx";
import { cameraSelectionToggled, openCameraSettings, closeCameraSettings } from "../store/cameras-slice.ts";
import { selectCameras } from "../store/cameras-selectors.ts";
import { HELP_KEYS, cameraLabel, failureMessage, labelText, linkChip, rowMessage, shortCameraLabel } from "../store/camera-labels.ts";
import { exposureRowText, serverModeRate, serverStatusOf } from "../store/exposure-row.ts";
import { deviceRowNote, selectionRowKey } from "../store/camera-updates.ts";
import { controlChips } from "../store/control-row.ts";
import { causeKey, CORRUPT_IMAGES } from "../store/corrupt-images.ts";
import { fpsText, modeAtRate, shortSizeText, slowKey } from "../store/frame-rates.ts";
import { useSlowRate } from "../store/useSlowRate.tsx";
import { UsbTreeModal } from "./UsbTreeModal.tsx";

/** The exposure messages that tell of a problem, so they show in the warning colour; the others tell a state. */
const PROBLEM_KEYS = new Set(['noWorkingExposure', 'cameraIsSlow', 'cameraIsSlowHighRate', 'cameraDeliversMoreFrames', 'addLight']);

interface CameraTreeItemProps {
    camera: Camera;
}

export const CameraTreeItem: React.FC<CameraTreeItemProps> = ({ camera }) => {
    const dispatch = useAppDispatch();
    const { t } = useTranslation('cameras');
    const host = useCamerasHost();
    const { connectedCameraIds } = host.usePreview();
    const [modalPos, setModalPos] = useState<{ top: number; left: number }>({ top: 80, left: 40 });
    const settingsBtnRef = useRef<HTMLButtonElement>(null);
    const rowId = useId();

    const openCameraSettingsId = useAppSelector(state => state.cameras.openCameraSettingsId);
    const openCameraSettingsFrom = useAppSelector(state => state.cameras.openCameraSettingsFrom);
    // this row's box: a box that a tile opened belongs to the tile (one box at a time, camera-requests.md 1.8)
    const settingsOpen = openCameraSettingsId === camera.id && openCameraSettingsFrom === 'row';
    const cameras = useAppSelector(selectCameras);
    const programs = useCameraPrograms();
    const isRecording = useAppSelector(state => host.live(state).isRecording);
    const groups = useAppSelector(state => host.live(state).cameraGroups);
    // "Opening…" and "Closing…" while a tick waits or its request runs (camera-requests.md 1.8) [ADR-6YX0]
    const inTransit = useAppSelector(state => state.cameras.selectionPending.includes(camera.id)
        || state.cameras.selectionSending.includes(camera.id));

    const isStreaming = connectedCameraIds.includes(camera.id);
    const isVirtual = Boolean(camera.deviceInfo.virtual);
    const hung = Boolean(camera.deviceInfo.hung);  // no tick opens it (camera-requests.md 1.8)
    const note = deviceRowNote(camera.deviceInfo);
    const chip = linkChip(camera.deviceInfo);
    const controller = camera.deviceInfo.usbController;
    const neighbours = cameras.filter(other => other.id !== camera.id && controller  // one port of the PC is one share of bandwidth
        && other.deviceInfo.usbController?.number === controller.number && other.deviceInfo.usbController.port === controller.port);
    const controllerText = controller && [t('usbControllerTooltip', controller), neighbours.length > 0
        ? t('usbPortShared', { cameras: neighbours.map(shortCameraLabel).join(', ') }) : t('usbPortAlone')].join(' ');
    const [usbTreeOpen, setUsbTreeOpen] = useState(false);
    const failed = camera.connectionStatus === 'error';
    const showRetryHint = failed && camera.selected && !isRecording;  // Update Cameras is disabled during a recording
    const failure = failureMessage(camera.failure, camera.state, cameras, programs[camera.id]);  // the words of the tile (preview-4b.md 5.6)

    const handleToggleSelection = (e: React.ChangeEvent<HTMLInputElement>): void => {
        e.stopPropagation();
        dispatch(cameraSelectionToggled(camera.id));
    };

    const handleOpenSettings = (e: React.MouseEvent): void => {
        e.stopPropagation();
        if (isVirtual) return;  // a virtual camera cannot be used, so its settings do not open (G9 of ADR-JK79)
        if (settingsOpen) {
            // Close if already open
            dispatch(closeCameraSettings());
        } else {
            // Close any other open modal and open this one
            dispatch(openCameraSettings({ id: camera.id, from: 'row' }));
            if (settingsBtnRef.current) {
                const rect = settingsBtnRef.current.getBoundingClientRect();
                setModalPos({ top: rect.bottom + 8, left: rect.right + 8 });
            }
        }
    };

    const handleModalClose = () => {
        dispatch(closeCameraSettings());
    };

    const server = serverStatusOf(groups, camera.id);
    const warnings = server?.warnings ?? [];
    const modeRate = serverModeRate(groups, camera.id, camera.desiredConfig.framerate);  // the rate-high text compares with it
    const exposureRow = exposureRowText(camera.desiredConfig, modeRate, camera.state, warnings,
                                        server?.measured_fps, server?.exposure_search);
    const selectionKey = selectionRowKey(camera, groups.some(group => Object.keys(group.configs).length > 0), inTransit);
    // what the camera does at the rate of the group: its size, its true rate when that differs from the group's, or why it cannot be used
    const mode = modeAtRate(camera, camera.desiredConfig.framerate);
    const blocked = mode && 'block' in mode ? mode.block : null;
    const size = mode && 'size' in mode ? mode.size : camera.desiredConfig.resolution;
    const auto = camera.autoResolution !== false;
    const maxFps = Math.max(...(camera.deviceInfo.supportedModes ?? []).filter(m => auto || m.width === size.width && m.height === size.height).flatMap(m => m.framerates));
    const configSummary = blocked ? [...(auto ? [] : [shortSizeText(size)]), t('upToFps', { fps: fpsText(maxFps) })]
        : [shortSizeText(size), ...(mode && 'fps' in mode && fpsText(mode.fps) !== fpsText(camera.desiredConfig.framerate) ? [t('fpsOf', { fps: fpsText(mode.fps) })] : []),
           ...getConfigSummary(camera.desiredConfig).slice(1), ...(exposureRow.chip ? [exposureRow.chip] : [])];
    // The message "Add light" shows the text of its warning as the tooltip (1.8)
    const warningOf: Record<string, string> = { addLight: 'add_light' };
    const exposureKey: string | undefined = exposureRow.keys[0];
    const clamped = warnings.find(item => item.kind === 'exposure_clamped');
    const clampedExposure = { asked: clamped?.asked, value: clamped?.value };
    const slowRate = useSlowRate(camera.id);
    const control = controlChips(warnings)[0];  // a focus or gain warning, with its text as the tooltip (1.8, step 3c)
    const corrupt = warnings.find(item => item.kind === CORRUPT_IMAGES);  // before the exposure message (1.8d)
    const togetherKey = causeKey(corrupt ?? warnings.find(item => item.kind === 'skipped_images') ?? {});  // a text of several cameras
    // The one message of the row, by priority (ADR-8Y9N): a problem is orange, a state is gray. Each text shares this line,
    // so a tick, an open and a warning change no row height.
    const message: { text: string; problem: boolean; title?: string; whole?: boolean } | null =
        blocked ? { text: t(blocked === 'rate' ? 'noRateMode' : 'noRateAtSize', { fps: fpsText(camera.desiredConfig.framerate), size: shortSizeText(size) }), problem: false }
        : togetherKey ? { text: t(togetherKey), problem: true, title: t(togetherKey), whole: true }
        : corrupt?.behind_hub ? { text: t('corruptImagesHub'), problem: true, title: labelText(corrupt.text ?? '', cameras), whole: true }
        : corrupt ? { text: t('corruptImages'), problem: true, title: labelText(corrupt.text ?? '', cameras) }
        : exposureKey ? { text: t(exposureKey, { fps: +modeRate.toFixed(2), measured: server?.measured_fps?.toFixed(1) ?? '?', ...clampedExposure }), problem: PROBLEM_KEYS.has(exposureKey), title: tooltipOfKey(exposureKey) }
        : slowRate ? { text: t(slowKey(modeRate), { fps: +modeRate.toFixed(2), measured: slowRate }), problem: true, title: tooltipOfKey(slowKey(modeRate)) }
        : control ? { text: t(control.key, control.values), problem: true, title: labelText(control.text, cameras) }
        : selectionKey ? { text: t(selectionKey), problem: false }
        : note ? { text: t(note), problem: false, title: hung ? t('cameraHungHelp') : undefined }
        : null;
    const fullText = failed ? t(failure.key, failure.values) : message?.text ?? '';
    const shownText = message?.whole && !failed ? fullText : rowMessage(fullText);  // a cut would take the advice away (1.8d)
    // the tooltip of a failure: its technical reason and what the user can do
    const tooltip = failed ? [failure.technical && t('cameraFailedRow', failure.technical), HELP_KEYS.has(failure.key) && t(`${failure.key}Help`, failure.values),
                              failure.key === 'usbBandwidth' && controllerText,
                              showRetryHint && t('clickUpdateCamerasToRetry')].filter(Boolean).join(' ') || undefined
        : message?.title ?? (shownText !== fullText ? fullText : undefined);
    function tooltipOfKey(key: string): string | undefined {
        if (HELP_KEYS.has(key)) return t(`${key}Help`, { fps: +modeRate.toFixed(2) });
        const item = warnings.find(warning => warning.kind === warningOf[key]);
        return item?.text ? labelText(item.text, cameras) : undefined;
    }

    return (
        <div className="camera-item-row flex flex-col gap-1 p-1">
            {/* Row 1 — selection, name, settings */}
            <div className="camera-row-group flex flex-row gap-0">
                {/* Left group — checkbox (a disabled checkbox greys itself); no tick during a recording (1.8, Q1054) */}
                <div className={clsx("camera-row-check flex flex-row checkbox-group", isRecording && "tooltip-wrapper pos-rel")}>
                    <DesignerCheckbox
                        label=""
                        checked={camera.selected}
                        onChange={handleToggleSelection}
                        disabled={isVirtual || isRecording || hung || blocked !== null}
                        inputClassName={isStreaming ? "streaming" : ""}
                        inputProps={{
                            "aria-label": t('useThisCamera', { label: cameraLabel(camera) }),
                            title: hung ? t('cameraHungHelp') : undefined,  // camera-requests.md 1.8 [U Q1160]
                            "aria-describedby": [isRecording && `${rowId}-recording`, failed && `${rowId}-failure`].filter(Boolean).join(' ') || undefined,
                        }}
                    />
                    {isRecording && (
                        <Tooltip id={`${rowId}-recording`} position="pos-right" text={t('stopRecordingFirst')} />
                    )}
                </div>

                {/* Right group — camera info and settings; greyed for a virtual camera */}
                <div
                    className={clsx("camera-settings-button br-1 flex flex-col gap-1 flex-1 min-w-0 p-1", !isVirtual && "cursor-pointer", isVirtual && "camera-virtual", blocked && "camera-blocked", settingsOpen && "selected-camera-settings")}
                    onClick={handleOpenSettings}
                    onMouseDown={e => e.stopPropagation()}
                    title={isVirtual ? undefined : t('cameraSettings')}
                >
                    {/* Camera info row: the label "Cam <n> · <name>" (Q1157) */}
                    <div className="flex flex-row items-center gap-1">
                        {/* One line: "Cam <n>" always shows (at least 40 px, so the names line up); the name takes the room
                            left, with an ellipsis, and below 40 px it wraps to the hidden second line (1.8) [ADR-YK71, ADR-60YZ] */}
                        <div className="camera-row-label text md">
                            <p className="camera-row-index text sm text-gray text-nowrap">Cam {camera.index}</p>
                            {/* the link chip is a fact, not a setting, so it stays by the name; it gives way to the whole
                                name, and goes with the name (camera-requests.md 3.5) [ADR-4XKF] */}
                            <div className="camera-row-name-group">
                                {/* a hover shows the full label */}
                                <p className="camera-row-name text md text-white text-nowrap" title={cameraLabel(camera)}>
                                    · {camera.name}
                                </p>
                                {chip && (
                                    <span className="camera-row-chip info-chip text sm text-gray" title={t(chip.tooltip)}>{t(chip.text)}</span>
                                )}
                            </div>
                        </div>
                        {!isVirtual && (
                            // the two sliders also while open: an X looks like "delete the camera" (1.8, ADR-H6MG)
                            <IconButton
                                ref={settingsBtnRef}
                                icon="settings-icon"
                                className={clsx("camera-settings-toggle camera-row-gear", settingsOpen && "activated")}
                                ariaExpanded={settingsOpen}
                                onClick={e => {
                                    e.stopPropagation();
                                    handleOpenSettings(e);
                                }}
                                onMouseDown={e => e.stopPropagation()}
                                title={t('cameraSettings')}
                            />
                        )}
                    </div>

                    {/* The settings line: the host's slot first (FreeMoCap's real-time switch, as upstream), then the
                        settings, which wrap under the name, so none covers the settings button (1.8, Q1089) */}
                    <div className="camera-settings-line flex flex-row items-center gap-1">
                        {host.beforeSettings && (
                            // a click in the slot is the host's, so it does not open the settings (shared-packages.md 5.3)
                            <div className="camera-row-slot" onClick={e => e.stopPropagation()} onMouseDown={e => e.stopPropagation()}>
                                {host.beforeSettings(camera.id)}
                            </div>
                        )}
                        {configSummary.length > 0 && (
                            <div className="camera-settings-row flex flex-wrap">
                                {configSummary.map(item => (
                                    <span key={item} className="camera-config-chip text sm text-gray">{item}</span>
                                ))}
                                {controller && (host.server.usbTree
                                    // the click does not open the settings of the row
                                    ? <span className="flex" onClick={e => e.stopPropagation()}>
                                          <ButtonSm className="camera-controller-chip text" disabled={isRecording} onClick={() => setUsbTreeOpen(true)}
                                                    title={`${controllerText} ${t(isRecording ? 'stopRecordingFirst' : 'usbTreeOpen')}`}>
                                              {t('usbController', controller)}
                                          </ButtonSm>
                                      </span>
                                    : <span className="camera-config-chip text sm text-gray" title={controllerText}>{t('usbController', controller)}</span>)}
                            </div>
                        )}
                    </div>

                    {/* One message line per camera, in a live region that stays mounted and keeps its line (ADR-8Y9N): a
                        failure (the retry hint is in its tooltip), else corrupt images (1.8d), the exposure message of 1.8 (a slow camera is not a failure: it
                        keeps streaming, G3), a focus or gain warning, the selection text or the device note. */}
                    <p role="status" title={tooltip}
                       className={clsx("camera-message text sm text-wrap", failed || message?.problem ? "text-warning" : "text-gray")}>
                        {failed ? <span id={`${rowId}-failure`} role="alert">{shownText}</span> : shownText}
                    </p>
                </div>
            </div>

            {usbTreeOpen && <UsbTreeModal onClose={() => setUsbTreeOpen(false)} />}

            {settingsOpen && !isVirtual && ReactDOM.createPortal(
                <CameraGridSettingsModal
                    camera={camera}
                    initialPos={modalPos}
                    onClose={handleModalClose}
                />,
                document.body
            )}
        </div>
    );
};

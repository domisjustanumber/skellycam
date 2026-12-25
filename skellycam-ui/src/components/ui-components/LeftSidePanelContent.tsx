import * as React from 'react';
import {useState} from "react";
import {useTranslation} from "react-i18next";
import {useLocation} from "react-router-dom";
import {useAppDispatch, useAppSelector} from "@/store";
import {startRecording, stopRecording} from "@/store";
import {useServer} from "@/services/server/ServerContextProvider";
import {RecordingInfoPanel} from "@/components/recording-info-panel/RecordingInfoPanel";
import {getTimestampString} from "@/components/recording-info-panel/getTimestampString";
import {ServerConnectionStatus} from "@/components/ServerConnectionStatus";
import {
    anyAdjusting, CameraConfigSidebarPanel, filterVirtualCamerasToggled, selectCameras, selectFilterVirtualCameras, useCorruptImagesQuestion,
} from "@skellycam/cameras";
import {startWarningTexts} from "@/store/slices/recording/ended-take";
import {PlaybackSidebarPanel} from "@/components/playback-sidebar/PlaybackSidebarPanel";
import {ButtonSm, IconButton, ToggleComponent} from '@skellycam/style';

interface LeftSidePanelContentProps {
    isCollapsed: boolean;
    onToggleCollapse: () => void;
    onOpenWelcome?: () => void;
}

export const CollapsedToolbar: React.FC<{
    onToggleCollapse: () => void;
    isRecording: boolean;
    noCameras: boolean;
    countdown: number | null;
    onRecordClick: () => void;
    onOpenWelcome?: () => void;
}> = ({onToggleCollapse, isRecording, noCameras, countdown, onRecordClick, onOpenWelcome}) => {
    const {t} = useTranslation();
    // as the record button of RecordingInfoPanel: no start while a camera searches its exposure (camera-requests.md 1.8)
    const adjusting = useAppSelector((state) => anyAdjusting(state.connection.cameraGroups));
    const recording = useAppSelector((state) => state.recording);
    const {t: ofCameras} = useTranslation('cameras');
    const startWarnings = startWarningTexts(recording, useAppSelector(selectCameras), ofCameras);

    return (
        <div className="collapsed-sidebar items-center flex flex-col items-center w-full h-full pt-1 gap-1"       >
            <IconButton
                icon="expand-icon"
                onClick={onToggleCollapse}
                tooltip={true}
                tooltipText={t('expandSidebar')}
                tooltipPosition="pos-right"
            />

            {onOpenWelcome && (
                <IconButton
                    icon="home-icon"
                    onClick={onOpenWelcome}
                    tooltip={true}
                    tooltipText={t('home')}
                    tooltipPosition="pos-right"
                />
            )}

            <ServerConnectionStatus compact />
            
            <ButtonSm
                className={`collapsed-start-recording-btn record-button-sm ${isRecording ? 'record-button-active' : 'record-button-idle'}`}
                onClick={onRecordClick}
                disabled={(noCameras || adjusting || countdown !== null) && !isRecording}
                tooltip={true}
                tooltipText={isRecording ? t('stopRecording') : adjusting ? t('settingExposure', { ns: 'cameras' })
                    : countdown !== null ? t('startingIn', { countdown }) : t('startRecording')}
                tooltipPosition="pos-right"
                iconClass={isRecording ? 'close-icon' : 'record-icon'}
                text=""
            />
            {startWarnings.length > 0 && (  // the open sidebar has room for the texts (camera-requests.md 1.8d)
                <IconButton
                    icon="warning-icon"
                    onClick={onToggleCollapse}
                    tooltip={true}
                    tooltipText={startWarnings.join('\n')}
                    tooltipWide
                    tooltipPosition="pos-right"
                />
            )}
        </div>
    );
};

export const LeftSidePanelContent: React.FC<LeftSidePanelContentProps> = ({isCollapsed, onToggleCollapse, onOpenWelcome}) => {
    const dispatch = useAppDispatch();
    const {t} = useTranslation();
    const location = useLocation();
    const isPlayback = location.pathname.startsWith('/playback');

    const recordingInfo = useAppSelector((state) => state.recording);
    const isRecording = recordingInfo.isRecording;
    const filterVirtualCameras = useAppSelector(selectFilterVirtualCameras);
    const {connectedCameraIds} = useServer();
    const noCameras = connectedCameraIds.length === 0;
    const [micDeviceIndex] = useState<number>(-1);
    const {ask, question} = useCorruptImagesQuestion();
    const [countdown, setCountdown] = useState<number | null>(null);

    const handleCollapsedRecordClick = async (): Promise<void> => {
        if (isRecording) {
            await dispatch(stopRecording()).unwrap();
        } else {
            ask(() => dispatch(startRecording({
                recordingName: getTimestampString(),
                recordingDirectory: recordingInfo.recordingDirectory,
                micDeviceIndex,
            })).unwrap());
        }
    };

    return (
        <>
            {question}
            {isCollapsed && (
                <CollapsedToolbar
                    onToggleCollapse={onToggleCollapse}
                    isRecording={isRecording}
                    noCameras={noCameras}
                    countdown={countdown}
                    onRecordClick={handleCollapsedRecordClick}
                    onOpenWelcome={onOpenWelcome}
                />
            )}

            {/* Always mounted — display:none preserves component state when collapsed */}
            <div
                className={`inner flex gap-1 flex-col bg-darkgray br-2 w-full h-full${isCollapsed ? ' hidden' : ''}`}
            >
                {/* Header row */}
                <div
                    className="flex items-center gap-1 px-1 py-1"
                    // style={{
                    //     borderBottom: '1px solid var(--color-surface-active)',
                    //     minHeight: 40,
                    // }}
                >

                    {onOpenWelcome && (
                        <IconButton
                            icon="home-icon"
                            onClick={onOpenWelcome}
                            tooltip={true}
                            tooltipText={t('home')}
                            tooltipPosition="pos-right"
                        />
                    )}
                    <div
                    data-warning="service-unavailable"
                    className="flex-1 overflow-hidden min-w-0">
                        <ServerConnectionStatus />
                    </div>
                    <IconButton
                        icon="collapse-icon"
                        onClick={onToggleCollapse}
                        tooltip={true}
                        tooltipText={t('collapseSidebar')}
                        tooltipPosition="pos-left"
                        className="icon-size-25"
                    />
                </div>

                {/* Main content */}
                <div className="side-action-main-container h-full flex flex-col gap-1 flex-1 overflow-hidden">
                    {isPlayback ? (
                        <PlaybackSidebarPanel/>
                    ) : (
                        <>
                            <div className="flex-1 min-h-0 overflow-hidden">
                                <CameraConfigSidebarPanel/>
                            </div>
                            <ToggleComponent
                                text={t('showVirtualCameras')}
                                isToggled={!filterVirtualCameras}
                                onToggle={() => dispatch(filterVirtualCamerasToggled())}
                            />
                            <RecordingInfoPanel countdown={countdown} setCountdown={setCountdown}/>
                        </>
                    )}
                </div>
            </div>
        </>
    );
};

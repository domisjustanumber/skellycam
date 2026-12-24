import React, { useEffect, useState } from 'react';
import { useSelector, useStore } from 'react-redux';
import { useTranslation } from 'react-i18next';
import { ButtonSm, Modal } from '@skellycam/style';
import type { CamerasRoot } from './host-types.ts';
import { useCamerasHost } from './host.tsx';
import { selectCameras } from './store/cameras-selectors.ts';
import { corruptCameraLabels, corruptCauseKeys } from './store/corrupt-images.ts';

/**
 * The question before a recording with corrupt images (camera-requests.md 1.8d), for each record button of a host.
 *
 * A host calls it in the component of its record button, below `CamerasHostProvider`:
 *
 *     const { ask, question } = useCorruptImagesQuestion();
 *     const onRecord = () => ask(() => startCountdownOrRecording());
 *     return <><button onClick={onRecord}/>{question}</>;
 *
 * `ask` calls `start` at once when no camera of the live state has the warning, else only after "Record anyway". The
 * question closes by itself when no camera is left or a recording starts elsewhere. So the host asks before its
 * countdown, and it does not ask again at the end of the countdown or for a stop.
 */
export function useCorruptImagesQuestion(): { ask: (start: () => unknown) => void; question: React.ReactNode } {
    const { t } = useTranslation('cameras');
    const host = useCamerasHost();
    const store = useStore<CamerasRoot>();
    // the cameras at the press: the dialog stays as it is when the warning ends
    const [asked, setAsked] = useState<{ causes: string[]; cameras: string; behindHub: string[]; start: () => unknown; opener: Element | null } | null>(null);

    const ask = (start: () => unknown): void => {
        const state = store.getState();
        const groups = host.live(state).cameraGroups, cameras = selectCameras(state);
        const causes = corruptCauseKeys(groups), labels = corruptCameraLabels(groups, cameras);
        if (causes.length + labels.length === 0) start();
        else setAsked({ causes, cameras: labels.join(', '), behindHub: corruptCameraLabels(groups, cameras, true), start, opener: document.activeElement });
    };
    const close = (): void => {
        if (asked?.opener instanceof HTMLElement) asked.opener.focus();
        setAsked(null);
    };
    // no camera is left, or a recording started elsewhere: there is nothing more to ask
    const canRecord = useSelector((state: CamerasRoot) => {
        const live = host.live(state);
        return !live.isRecording && live.cameraGroups.some(group => Object.keys(group.cameras).length > 0);
    });
    useEffect(() => { if (!canRecord) close(); }, [canRecord]);

    const question = asked && (
        <Modal
            open
            onClose={close}
            title={t('corruptQuestionTitle')}
            size="sm"
            footer={<>
                <ButtonSm text={t('cancel')} buttonType="secondary" textColor="text-white" onClick={close} autoFocus/>
                <ButtonSm text={t('recordAnyway')} className="primary accent" onClick={() => { close(); asked.start(); }}/>
            </>}
        >
            {asked.causes.map(key => <p key={key} className="text sm text-gray">{t(key)}</p>)}
            {asked.cameras && <p className="text sm text-gray">{t('corruptQuestion', { cameras: asked.cameras })}</p>}
            {asked.behindHub.length > 0 && (
                <p className="text sm text-gray">{t('corruptQuestionHub', { cameras: asked.behindHub.join(', '), count: asked.behindHub.length })}</p>
            )}
        </Modal>
    );
    return { ask, question };
}

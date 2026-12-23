import React, { useEffect, useState } from 'react';
import clsx from 'clsx';
import { useTranslation } from 'react-i18next';
import { Modal } from '@skellycam/style';
import type { UsbNode } from '../server-contract.ts';
import { useCamerasHost, useCamerasSelector as useAppSelector } from '../host.tsx';
import { selectCameras } from '../store/cameras-selectors.ts';
import { failureMessage, shortCameraLabel } from '../store/camera-labels.ts';

/** "USB 2/3" of the server is "USB 2.0/3.0" on the screen: the version, not a port number. */
const linkText = (link: string) => link.replace(/\d/g, '$&.0');

const holds = (node: UsbNode, ids: string[]): boolean =>
    ids.includes(node.camera_id ?? '') || node.children.some(child => holds(child, ids));

/** `onPc`: the box is on a port of the PC, so all that is in it shares the bandwidth of that port. `noRoom`: that port is
 * out of bandwidth, so a free port in it does not help. */
const UsbBranch: React.FC<{ node: UsbNode; onPc?: boolean; noRoom?: boolean }> = ({ node, onPc, noRoom }) => {
    const { t } = useTranslation('cameras');
    const cameras = useAppSelector(selectCameras);
    const camera = cameras.find(cam => cam.id === node.camera_id);
    const failure = camera?.connectionStatus === 'error'
        ? failureMessage(camera.failure, camera.state, cameras) : null;
    const full = onPc && node.kind === 'hub' && holds(node, cameras.filter(cam =>
        cam.connectionStatus === 'error' && cam.failure?.code === 'usb-bandwidth').map(cam => cam.id));
    const name = camera ? shortCameraLabel(camera)
        : node.kind === 'controller' ? t('usbController', { number: node.number })
        : node.kind === 'free' ? t('usbTreeFree', { count: node.count }) : node.name;

    return (
        <li className="usb-tree-branch">
            <div className={clsx('usb-tree-node text sm', `usb-tree-${node.kind}`, (camera || node.camera) && 'usb-tree-camera', (failure || full || node.problem) && 'usb-tree-failed', noRoom && 'usb-tree-no-room')}
                 title={node.name ?? undefined}>
                <div className="usb-tree-line">
                    <span className="usb-tree-name">{name}</span>
                    {node.link && <span className="info-chip">{linkText(node.link)}</span>}
                </div>
                {node.kind === 'controller' && <div className="usb-tree-detail text-gray">{node.name}</div>}
                {full && <div className="usb-tree-detail text-warning">{t('usbTreeFull')}</div>}
                {node.problem && <div className="usb-tree-detail text-warning">{t('usbTreeProblem')}</div>}
                {failure && <div className="usb-tree-detail text-warning">{t(failure.key, failure.values)}</div>}
            </div>
            {node.children.length > 0 && (
                <ul className="usb-tree-children">
                    {node.children.map((child, i) => <UsbBranch key={i} node={child} onPc={node.kind === 'controller'} noRoom={noRoom || full} />)}
                </ul>
            )}
        </li>
    );
};

/** Each USB controller at the left, then its hubs and devices to the right: the cameras stand out, all else is dimmed. */
export const UsbTreeModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
    const { t } = useTranslation('cameras');
    const { server } = useCamerasHost();
    const [tree, setTree] = useState<UsbNode[]>([]);
    const [failed, setFailed] = useState(false);
    // the count of the camera plugs, and the list that the rescan after each plug gives: either one reads the tree again
    const deviceChanges = useAppSelector(state => state.cameras.deviceChanges);
    const ids = useAppSelector(state => selectCameras(state).map(cam => cam.id).join());

    useEffect(() => {
        let gone = false;
        const read = async () => {
            const response = await server.usbTree?.();
            if (!response?.ok) throw new Error(`HTTP ${response?.status}`);
            const { nodes } = await response.json() as { nodes: UsbNode[] };
            if (!gone) { setTree(nodes); setFailed(false); }
        };
        read().catch(error => {
            console.error('USB tree:', error);
            if (!gone) setFailed(true);
        });
        return () => { gone = true; };
    }, [server, deviceChanges, ids]);

    return (
        <Modal open onClose={onClose} title={t('usbTreeTitle')} size="xl">
            <p className="text sm text-gray">{t('usbTreeHint')}</p>
            {failed && <p className="text sm text-warning" role="alert">{t('usbTreeFailed')}</p>}
            <ul className="usb-tree">
                {tree.map((node, i) => <UsbBranch key={i} node={node} />)}
            </ul>
        </Modal>
    );
};

import React, { createContext, useContext, useEffect, useState } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import type { CamerasDispatch, CamerasHost, CamerasRoot } from './host-types.ts';
import type { CameraHoldersResponse } from './server-contract.ts';

type Programs = CameraHoldersResponse['programs'];

const CamerasHostContext = createContext<CamerasHost | null>(null);
const CameraProgramsContext = createContext<Programs>({});

/** The host of the camera components (specs/shared-packages.md 7). */
export const CamerasHostProvider: React.FC<{ host: CamerasHost; children: React.ReactNode }> = ({ host, children }) => (
    <CamerasHostContext.Provider value={host}><CameraPrograms>{children}</CameraPrograms></CamerasHostContext.Provider>
);

export function useCamerasHost(): CamerasHost {
    const host = useContext(CamerasHostContext);
    if (!host) throw new Error('useCamerasHost must be used within CamerasHostProvider');
    return host;
}

/** Camera ID -> the program that uses the camera, for `failureMessage`. No entry: not known. */
export const useCameraPrograms = () => useContext(CameraProgramsContext);

export const useCamerasDispatch = useDispatch.withTypes<CamerasDispatch>();
export const useCamerasSelector = useSelector.withTypes<CamerasRoot>();

/** Asks for the programs one time when a camera becomes `camera-in-use`. The names are private: only this state holds them, never
 * the store or the console (unix-capture.md 4.13.1 item 4). */
const CameraPrograms: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const { server } = useCamerasHost();
    const inUse = useCamerasSelector(state => state.cameras.cameras.filter(camera => camera.failure?.code === 'camera-in-use')
        .map(camera => camera.id).join('\n'));
    const [programs, setPrograms] = useState<Programs>({});

    useEffect(() => {
        const ids = inUse.split('\n');
        setPrograms(old => Object.fromEntries(Object.entries(old).filter(([id]) => ids.includes(id))));  // a retry drops its name
        if (!inUse || !server.cameraHolders) return;
        let current = true;
        const load = async () => {
            const response = await server.cameraHolders?.();
            const answer = response?.ok ? await response.json() as CameraHoldersResponse : null;
            if (current && answer) setPrograms(answer.programs);
        };
        load().catch(() => undefined);  // the text with no name stays
        return () => { current = false; };
    }, [server, inUse]);

    return <CameraProgramsContext.Provider value={programs}>{children}</CameraProgramsContext.Provider>;
};

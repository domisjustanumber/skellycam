import React, { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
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

/** Camera ID -> the program that uses the camera, for `failureMessage`. null: a process of an earlier SkellyCam that still closes. No entry: not known. */
export const useCameraPrograms = () => useContext(CameraProgramsContext);

export const useCamerasDispatch = useDispatch.withTypes<CamerasDispatch>();
export const useCamerasSelector = useSelector.withTypes<CamerasRoot>();

/** Asks for the programs one time for each failure: when a camera becomes `camera-in-use`, and after each apply request that sent
 * it, because the retry can fail with no other state between. The names are private: only this state holds them, never the store or
 * the console (unix-capture.md 4.13.1 item 4). */
const CameraPrograms: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const { server } = useCamerasHost();
    const latest = useRef(server);  // a host can make a new `server` at each render: that is no new question
    useEffect(() => { latest.current = server; }, [server]);
    // one line for each failure: the end of the last apply request, then the camera ID
    const failures = useCamerasSelector(({ cameras }) => cameras.cameras.filter(camera => camera.failure?.code === 'camera-in-use')
        .map(camera => `${cameras.applyEnds[camera.id] ?? 0} ${camera.id}`).join('\n'));
    const [names, setNames] = useState<Programs>({});  // the line of a failure -> the program

    useEffect(() => {
        const lines = failures.split('\n');
        setNames(old => Object.fromEntries(Object.entries(old).filter(([line]) => lines.includes(line))));  // a failure that ended
        if (!failures) return;
        let current = true;
        const load = async () => {
            const response = await latest.current.cameraHolders?.();
            if (!response?.ok) return;
            const { programs } = await response.json() as CameraHoldersResponse;
            if (current) setNames(Object.fromEntries(lines.map(line => [line, programs[cameraOf(line)]]).filter(([, name]) => name !== undefined)));
        };
        load().catch(() => undefined);  // the text with no name stays
        return () => { current = false; };
    }, [failures]);

    // only the lines of now: a name of the failure before is not shown
    const programs = useMemo<Programs>(() => Object.fromEntries(failures.split('\n').filter(line => line in names)
        .map(line => [cameraOf(line), names[line]])), [failures, names]);
    return <CameraProgramsContext.Provider value={programs}>{children}</CameraProgramsContext.Provider>;
};

const cameraOf = (line: string) => line.slice(line.indexOf(' ') + 1);

// The screen stays on during a recording: specs/recorder.md 9.5. The host passes its `powerSaveBlocker`, so this file
// imports no electron, and no test touches a real screen.
export interface ScreenBlocker {
    start(type: 'prevent-display-sleep'): number;
    stop(id: number): unknown;
}

/** One block at most. An error of the system goes to the log only: a recording never depends on the screen. */
export function createKeepScreenOn(blocker: ScreenBlocker): (on: boolean) => void {
    let held: number | null = null;
    const end = () => {
        if (held === null) return;
        blocker.stop(held);
        held = null;
    };
    return on => {
        try {
            if (on) held ??= blocker.start('prevent-display-sleep');
            else end();
        } catch (error) {
            console.error(`The screen could not be ${on ? 'kept on' : 'released'}:`, error);
            // one more try, because no later message is sure to come; after that, the next "off" tries again
            if (!on) try { end(); } catch { /* the error is in the log */ }
        }
    };
}

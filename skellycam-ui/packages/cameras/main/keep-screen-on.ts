// The screen stays on during a recording: specs/recorder.md 9.5. The host passes its `powerSaveBlocker`, so this file
// imports no electron, and no test touches a real screen.
export interface ScreenBlocker {
    start(type: 'prevent-display-sleep'): number;
    stop(id: number): unknown;
}

/** One block at most. An error of the system goes to the log only: a recording never depends on the screen. */
export function createKeepScreenOn(blocker: ScreenBlocker): (on: boolean) => void {
    let held: number | null = null;
    return on => {
        if (on === (held !== null)) return;
        try {
            if (held === null) {
                held = blocker.start('prevent-display-sleep');
            } else {
                blocker.stop(held);
                held = null;   // after the stop: a stop that throws is tried again at the next "off"
            }
        } catch (error) {
            console.error(`The screen could not be ${on ? 'kept on' : 'released'}:`, error);
        }
    };
}

// The screen stays on during a recording: specs/recorder.md 9.5. No app import: the node unit test loads this file directly.

interface RecordingStore {
    getState: () => { recording: { isRecording: boolean } };
    subscribe: (listener: () => void) => unknown;
}

/** Send `isRecording` once now (a page that reloads ends an old block) and then at each change. The store learns of each
 * recording from the server, also of one that this window did not start. */
export function sendRecordingToScreen(store: RecordingStore, send: (on: boolean) => void): void {
    let sent: boolean | null = null;
    const update = () => {
        const { isRecording } = store.getState().recording;
        if (isRecording === sent) return;
        sent = isRecording;
        send(isRecording);
    };
    update();
    store.subscribe(update);
}

// The recording of the store against the server: specs/recorder.md 9.5 item 5. No app import: the node unit test loads this file directly.

/** The number of `capture_timings` messages in a row: more than one, because an answer can come before the messages that
 * the server sent earlier. */
const CHECKS = 3;

/** The server sends its state only when it changed since the second before. A recording that starts and stops between two
 * looks never shows in a state, so the answer of the start would stay in the store. The server sends `capture_timings` each
 * second after the state. So the last state is still true at each of them. Call the check at each one: it gives true when
 * the store and that state differ at `CHECKS` calls in a row. */
export function createRecordingCheck(): (isRecording: boolean, serverRecords: boolean) => boolean {
    let different = 0;
    return (isRecording, serverRecords) => {
        different = isRecording === serverRecords ? 0 : different + 1;
        return different >= CHECKS;
    };
}

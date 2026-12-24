// The start time of the recording that runs: specs/recorder.md 9.6. No app import: the node unit test loads this file directly.

/** `startedAt` follows `isRecording`, whoever starts or ends the recording: set when a recording has none, null when none runs.
 * The server sends no start time, so it is the moment when this page learns of the recording. */
export function withStartTime<R extends { isRecording: boolean; startedAt: string | null }>(recording: R, now: () => number = Date.now): R {
    if (recording.isRecording === (recording.startedAt !== null)) return recording;
    return { ...recording, startedAt: recording.isRecording ? new Date(now()).toISOString() : null };
}

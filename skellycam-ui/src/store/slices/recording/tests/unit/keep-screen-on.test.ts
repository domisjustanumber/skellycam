// Run: node --experimental-strip-types --test src/store/slices/recording/tests/unit/keep-screen-on.test.ts
// T-APP-08 (specs/recorder.md 9.5): what the page sends to the main process, from the live states of the server.
import assert from 'node:assert/strict';
import test from 'node:test';
import { recordingAfterAppState } from '../../ended-take.ts';
import { sendRecordingToScreen } from '../../keep-screen-on.ts';

type Groups = Parameters<typeof recordingAfterAppState>[1];
const recordingGroup: Groups = { g: { recording_in_progress: true, take_state: 'recording' } };
const idleGroup: Groups = { g: { recording_in_progress: false, take_state: 'none' } };

/** A page with the rule of the recording slice for a live state. */
function page() {
    const sent: boolean[] = [];
    const listeners: (() => void)[] = [];
    let recording = { isRecording: false, takeStates: {}, endedTake: null } as Parameters<typeof recordingAfterAppState>[0] & { isRecording: boolean };
    const set = (change: Partial<typeof recording>) => {
        recording = { ...recording, ...change };
        listeners.forEach(listener => listener());
    };
    sendRecordingToScreen({ getState: () => ({ recording }), subscribe: listener => listeners.push(listener) }, on => sent.push(on));
    return { sent, set, live: (groups: Groups) => set(recordingAfterAppState(recording, groups, () => null)) };
}

test('T-APP-08: the load of a page sends "off", so a reload ends the block of the page before it', () => {
    assert.deepEqual(page().sent, [false]);
});

test('T-APP-08: a recording that another client started, from the live state alone: one "on", then one "off"', () => {
    const { sent, live } = page();
    live(idleGroup);
    live(recordingGroup);
    live(recordingGroup);
    assert.deepEqual(sent, [false, true]);
    live(idleGroup);
    live(idleGroup);
    assert.deepEqual(sent, [false, true, false]);
});

test('T-APP-08: the answers of the start and the stop button, each with the live state after it', () => {
    const { sent, set, live } = page();
    set({ isRecording: true });
    live(recordingGroup);
    set({ isRecording: false });
    live(idleGroup);
    assert.deepEqual(sent, [false, true, false]);
});

test('T-APP-08: a recording that an error ends sends "off"', () => {
    const { sent, live } = page();
    live(recordingGroup);
    live({ g: { recording_in_progress: false, take_state: 'ended_with_error',
        ended_take_summary: { take_error: 'disk stall', camera_id: null, summary: null } } });
    assert.deepEqual(sent, [false, true, false]);
});

test('T-APP-08: a lost connection sends "off", and the first live state after the reconnect sends "on" again', () => {
    const { sent, set, live } = page();
    live(recordingGroup);
    set({ isRecording: false });   // serverDisconnected of the recording slice
    live(recordingGroup);
    assert.deepEqual(sent, [false, true, false, true]);
});

test('T-APP-08: a start that fails after the server made the take sends "off" again; one that is refused sends nothing', () => {
    const { sent, live } = page();
    live(idleGroup);   // refused: no answer changes the store, and the state stays
    assert.deepEqual(sent, [false]);
    live(recordingGroup);
    live(idleGroup);
    assert.deepEqual(sent, [false, true, false]);
});

test('T-APP-08: the block holds during the save, until the answer of the stop', () => {
    const { sent, set, live } = page();
    live(recordingGroup);
    live(recordingGroup);   // the stop request runs: the server saves, and its state still shows the recording
    assert.deepEqual(sent, [false, true]);
    set({ isRecording: false });
    live(idleGroup);
    assert.deepEqual(sent, [false, true, false]);
});

test('T-APP-08: a second recording right after the first has the block, also when no state shows the time between them', () => {
    const { sent, set, live } = page();
    set({ isRecording: true });
    live(recordingGroup);
    set({ isRecording: false });
    set({ isRecording: true });
    live(recordingGroup);
    assert.deepEqual(sent, [false, true, false, true]);
});

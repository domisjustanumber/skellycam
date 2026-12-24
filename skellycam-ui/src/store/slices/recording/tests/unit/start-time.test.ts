// Run: node --experimental-strip-types --test src/store/slices/recording/tests/unit/start-time.test.ts
// T-APP-12 (specs/recorder.md 9.6): the start time of a recording in the store, with a clock of the test.
import assert from 'node:assert/strict';
import test from 'node:test';
import { recordingAfterAppState } from '../../ended-take.ts';
import { withStartTime } from '../../start-time.ts';

type Groups = Parameters<typeof recordingAfterAppState>[1];
const recordingGroup: Groups = { g: { recording_in_progress: true, take_state: 'recording' } };
const idleGroup: Groups = { g: { recording_in_progress: false, take_state: 'none' } };

/** The recording of the store, with the rule after each change, as in the reducer. `startedAt` gives ms of the clock. */
function store() {
    const clock = { ms: 1000 };
    let recording = { isRecording: false, startedAt: null as string | null, takeStates: {}, endedTake: null } as
        Parameters<typeof recordingAfterAppState>[0] & { isRecording: boolean; startedAt: string | null };
    const set = (change: Partial<typeof recording>) => { recording = withStartTime({ ...recording, ...change }, () => clock.ms); };
    return { clock, set, live: (groups: Groups) => set(recordingAfterAppState(recording, groups, () => null)),
        startedAt: () => recording.startedAt === null ? null : Date.parse(recording.startedAt) };
}

test('T-APP-12: a recording that only the server reports starts at its first live state, and a later state does not move it', () => {
    const { clock, live, startedAt } = store();
    live(idleGroup);
    assert.equal(startedAt(), null);
    clock.ms = 5000;
    live(recordingGroup);
    clock.ms = 9000;
    live(recordingGroup);
    assert.equal(startedAt(), 5000);
});

test('T-APP-12: an end without the button clears the time, and the next recording has its own', () => {
    const { clock, set, live, startedAt } = store();
    set({ isRecording: true });   // the answer of the start button
    live(recordingGroup);
    clock.ms = 60_000;
    live(idleGroup);
    assert.equal(startedAt(), null);
    clock.ms = 90_000;
    live(recordingGroup);
    assert.equal(startedAt(), 90_000);
    live({ g: { recording_in_progress: false, take_state: 'ended_with_error',
        ended_take_summary: { take_error: 'disk stall', camera_id: null, summary: null } } });
    assert.equal(startedAt(), null, 'an end with an error');
});

test('T-APP-12: the button counts from the answer of the start, or from a live state that comes before the answer', () => {
    const { clock, set, live, startedAt } = store();
    set({ isRecording: true });
    clock.ms = 2000;
    live(recordingGroup);
    assert.equal(startedAt(), 1000);
    set({ isRecording: false });
    assert.equal(startedAt(), null);
    clock.ms = 7000;
    live(recordingGroup);
    clock.ms = 7500;
    set({ isRecording: true });
    assert.equal(startedAt(), 7000);
});

test('T-APP-12: a state with nothing to change stays the same object, so no reader draws again', () => {
    const idle = { isRecording: false, startedAt: null };
    const running = { isRecording: true, startedAt: '2026-01-01T00:00:00.000Z' };
    assert.equal(withStartTime(idle), idle);
    assert.equal(withStartTime(running), running);
});

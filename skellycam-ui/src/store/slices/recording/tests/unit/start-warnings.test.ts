// Run: node --experimental-strip-types --test src/store/slices/recording/tests/unit/start-warnings.test.ts
// T-REQ-272 and T-REQ-284 (specs/camera-requests.md 1.8d item 4): the warnings of the start answer.
import assert from 'node:assert/strict';
import test from 'node:test';
import { recordingAfterAppState, startWarningTexts, withCameraLabel } from '../../ended-take.ts';
import { startWarningsOf } from '../../recording-types.ts';

const cameras = [{ id: 'a1b2', index: 2, name: 'Logitech C922' }];
const corrupt = { kind: 'corrupt_images', camera_ids: ['a1b2'], text: "The USB connection is corrupting this camera's images." };
const auto = { kind: 'auto_control', camera_ids: ['a1b2'], control: 'gain', 
    text: 'Camera a1b2: gain is on automatic and can change during the recording. Set it again in the camera settings.' };

test('T-REQ-272: the items of the answer; an answer that the UI cannot read gives none, because the recording runs', () => {
    assert.deepEqual(startWarningsOf({ started: true, warnings: [corrupt, auto] }).map(item => item.text), [corrupt.text, auto.text]);
    for (const answer of [{ started: true }, { started: true, warnings: 'x' }, { warnings: [{ kind: 'x' }] }, null]) {
        assert.deepEqual(startWarningsOf(answer), []);
    }
});

test('T-REQ-272: the camera label leads a text that does not name its camera', () => {
    assert.equal(withCameraLabel(corrupt.text, 'a1b2', cameras), `Camera 2 · Logitech C922: ${corrupt.text}`);
    assert.equal(withCameraLabel(auto.text, 'a1b2', cameras), 
        'Camera 2 · Logitech C922: gain is on automatic and can change during the recording. Set it again in the camera settings.');
});

test('T-REQ-272: the warnings stay at a live state from before the start, and go at the end of the recording', () => {
    const after = (last: string, now: string) => recordingAfterAppState(
        { takeStates: { g: { take_state: last } }, endedTake: null },
        { g: { recording_in_progress: now === 'recording', take_state: now, ended_take_summary: null } }, () => null);
    assert.equal('startWarnings' in after('none', 'none'), false);
    assert.equal('startWarnings' in after('none', 'recording'), false);
    assert.equal('startWarnings' in after('recording', 'recording'), false);
    assert.deepEqual(after('recording', 'none').startWarnings, []);
    const ended = { g: { recording_in_progress: false, take_state: 'ended_with_error', ended_take_summary: { take_error: 'x', camera_id: null, summary: null } } };
    assert.deepEqual(recordingAfterAppState({ takeStates: { g: { take_state: 'recording' } }, endedTake: null }, ended, () => null).startWarnings, []);
});

test('T-REQ-284: a text of several cameras comes one time, from its key, and with no camera label', () => {
    const together = (id: string, cause?: string) => ({ kind: cause ? 'corrupt_images' : 'skipped_images', camera_ids: [id], text: 'for the log', ...(cause && { cause }) });
    const startWarnings = startWarningsOf({ started: true, warnings: [
        together('a1b2', 'computer'), auto, together('c3d4', 'computer'), together('c3d4', 'hub'), together('a1b2'), together('c3d4')] });
    assert.deepEqual(startWarningTexts({ isRecording: true, startWarnings }, cameras, key => `[${key}]`),
        ['[corruptComputer]', 'Camera 2 · Logitech C922: gain is on automatic and can change during the recording. Set it again in the camera settings.',
         '[corruptAllOnHub]', '[skippedImages]']);
});

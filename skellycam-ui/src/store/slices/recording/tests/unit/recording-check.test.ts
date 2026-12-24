// Run: node --experimental-strip-types --test src/store/slices/recording/tests/unit/recording-check.test.ts
import assert from 'node:assert/strict';
import test from 'node:test';
import { createRecordingCheck } from '../../recording-check.ts';

test('T-APP-11: a recording that no state of the server ever showed is over at the third message', () => {
    const check = createRecordingCheck();
    assert.deepEqual([check(true, false), check(true, false), check(true, false)], [false, false, true]);
    assert.equal(check(false, false), false, 'the store has the state of the server now');
});

test('T-APP-11: a recording that starts in the second of a stop counts as well', () => {
    const check = createRecordingCheck();
    assert.deepEqual([check(false, true), check(false, true), check(false, true)], [false, false, true]);
});

test('T-APP-11: the count starts again after a correction', () => {
    const check = createRecordingCheck();
    const differ = () => check(true, false);
    assert.deepEqual([differ(), differ(), differ(), differ(), differ(), differ()], [false, false, true, false, false, true]);
});

test('T-APP-11: the count starts again when the difference turns to the other direction', () => {
    const check = createRecordingCheck();
    assert.deepEqual([check(true, false), check(true, false), check(false, true), check(false, true), check(false, true)],
        [false, false, false, false, true]);
});

test('T-APP-11: an answer that comes before the state of the server changes nothing', () => {
    const check = createRecordingCheck();
    assert.deepEqual([check(true, false), check(true, false), check(true, true), check(true, false), check(true, false)], Array(5).fill(false));
});

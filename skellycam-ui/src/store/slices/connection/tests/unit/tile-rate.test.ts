// Run: node --experimental-strip-types --test src/store/slices/connection/tests/unit/tile-rate.test.ts
// T-PRV-90 (specs/preview.md 6.4): the dropped count of a tile shows only while the server records with its camera.
import assert from 'node:assert/strict';
import test from 'node:test';
import { tileRateOf } from '../../tile-rate.ts';

const group = (recording: boolean, ...ids: string[]) => ({ configs: Object.fromEntries(ids.map(id => [id, {}])), recording_in_progress: recording });
const rate = (dropped: number) => ({ fps: 25.7, slow: true, dropped });

test('T-PRV-90: no dropped count in the preview, the count in a recording, and none after it; the rate and its warning stay', () => {
    assert.deepEqual(tileRateOf(rate(1), [group(false, 'a', 'b')], 'a'), rate(0), 'the preview');
    assert.deepEqual(tileRateOf(rate(5), [group(true, 'a', 'b')], 'a'), rate(5), 'a recording, also one that the API started');
    assert.deepEqual(tileRateOf(rate(5), [group(false, 'a', 'b')], 'a'), rate(0), 'after the stop');
    assert.deepEqual(tileRateOf(rate(5), [], 'a'), rate(0), 'no server state');
});

test('T-PRV-90: a recording of another group shows no count, and a camera with no value has none', () => {
    assert.deepEqual(tileRateOf(rate(5), [group(false, 'a'), group(true, 'b')], 'a'), rate(0));
    assert.equal(tileRateOf(null, [group(true, 'a')], 'a'), null);
});

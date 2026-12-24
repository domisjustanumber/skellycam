// Run: node --experimental-strip-types --test packages/cameras/tests/unit/keep-screen-on.test.ts
// T-APP-07 (specs/recorder.md 9.5): the block of the main process, with a fake blocker. No test reaches a real screen.
import assert from 'node:assert/strict';
import test from 'node:test';
import {createKeepScreenOn} from '../../main/keep-screen-on.ts';

function fakeBlocker() {
    const calls: string[] = [];
    const fail = {start: false, stop: 0};   // stop: the number of stops that throw
    let next = 0;   // the first number of Electron is 0
    return {
        calls, fail,
        start(type: string): number {
            if (fail.start) throw new Error('start refused');
            calls.push(`start ${type} ${next}`);
            return next++;
        },
        stop(id: number): boolean {
            if (fail.stop > 0) {
                fail.stop--;
                throw new Error('stop refused');
            }
            calls.push(`stop ${id}`);
            return true;
        },
    };
}

test('T-APP-07: at most one block, and each "off" ends the block that is held', () => {
    const blocker = fakeBlocker();
    const keepScreenOn = createKeepScreenOn(blocker);
    keepScreenOn(false);
    assert.deepEqual(blocker.calls, [], 'an "off" with no block does nothing');
    keepScreenOn(true);
    keepScreenOn(true);
    assert.deepEqual(blocker.calls, ['start prevent-display-sleep 0']);
    keepScreenOn(false);
    keepScreenOn(false);   // the page said "off", then the window closed
    assert.deepEqual(blocker.calls, ['start prevent-display-sleep 0', 'stop 0']);
    keepScreenOn(true);
    keepScreenOn(false);
    assert.deepEqual(blocker.calls.slice(2), ['start prevent-display-sleep 1', 'stop 1'], 'the next recording');
});

test('T-APP-07: an error of the blocker goes to the log only, and the next call tries again', t => {
    const log = t.mock.method(console, 'error', () => {});
    const blocker = fakeBlocker();
    const keepScreenOn = createKeepScreenOn(blocker);
    blocker.fail.start = true;
    assert.doesNotThrow(() => keepScreenOn(true));
    blocker.fail.start = false;
    keepScreenOn(true);
    blocker.fail.stop = 1;
    assert.doesNotThrow(() => keepScreenOn(false));
    assert.deepEqual(blocker.calls, ['start prevent-display-sleep 0', 'stop 0'], 'a stop that fails once is tried again at once');
    keepScreenOn(true);
    blocker.fail.stop = 2;
    assert.doesNotThrow(() => keepScreenOn(false));
    keepScreenOn(false);
    assert.deepEqual(blocker.calls.slice(2), ['start prevent-display-sleep 1', 'stop 1'], 'after two failures, the next "off" ends the block');
    assert.equal(log.mock.callCount(), 3);
});

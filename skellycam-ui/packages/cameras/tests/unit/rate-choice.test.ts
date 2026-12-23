// Run: node --experimental-strip-types --test packages/cameras/tests/unit/rate-choice.test.ts
import assert from 'node:assert/strict';
import test from 'node:test';
import { camerasAtRate } from '../../store/frame-rates.ts';
import {
    chosenRate, groupRate, nextRateChecking, normalizeFramerate, rateCheckingAtResponse, rateRequest, replacesDesired,
} from '../../store/rate-choice.ts';

test('a stored "auto" rate (-1 or 0) loads as 30, so saved and new cameras request one rate (camera-requests.md 2.2, 2.8)', () => {
    const stored = (framerate: number) => ({ framerate, exposure: -7 });
    assert.deepEqual(normalizeFramerate(stored(-1)), stored(30));
    assert.deepEqual(normalizeFramerate(stored(0)), stored(30));
    assert.deepEqual(normalizeFramerate(stored(30)), stored(30));
    assert.deepEqual(normalizeFramerate(stored(60)), stored(60));
    const partial: { exposure: number; framerate?: number } = { exposure: -7 };
    assert.deepEqual(normalizeFramerate(partial), { exposure: -7 }, 'no stored rate: the default applies');
});

const camera = (id: string, framerate: number, selected = true, more: object = {}) =>
    ({ id, selected, connectionStatus: 'connected', desiredConfig: { framerate, resolution: { width: 1280, height: 720 }, use_this_camera: selected }, deviceInfo: {}, ...more });

test('T-REQ-264: chosenRate is the rate of the first selected camera, else of the first camera (camera-requests.md 2.8)', () => {
    assert.equal(chosenRate([camera('a', 30, false), camera('b', 120)]), 120);
    assert.equal(chosenRate([camera('a', 59.94)]), 59.94, 'the true rate');
    assert.equal(chosenRate([camera('a', 60, false), camera('b', 30, false)]), 60, 'no selected camera: the first camera');
    assert.equal(chosenRate([]), 30);
});

const modes = (framerates: number[]) => ({ deviceInfo: { supportedModes: [{ width: 1920, height: 1080, framerates: [30] }, { width: 1280, height: 720, framerates }] } });
const config = (framerate = 30, use = true, height = 1080, exposure = -8) =>
    ({ use_this_camera: use, framerate, exposure, resolution: { width: height === 1080 ? 1920 : 1280, height } });

test('T-REQ-89: rateRequest sends each camera of the group with its applied config, the new rate and its Auto size (camera-requests.md 2.8)', () => {
    const group = { fast: config(), slow: config(), picked: config(), gone: config() };
    const before = [camera('fast', 30, true, { ...modes([30, 60]), desiredConfig: config(30, true, 1080, -5) }), camera('slow', 30, true, modes([30])),
                    camera('picked', 30, true, { ...modes([30, 60]), autoResolution: false, desiredConfig: config() }), camera('closed', 30, true, modes([30, 60]))];
    const after = camerasAtRate(before, 60, true);
    assert.deepEqual(rateRequest(before, after, group, 60), {
        configs: {
            fast: config(60, true, 720),        // no pending edit (-5) of the list
            slow: config(30, false),            // it has no 60 fps mode: closed
            picked: config(30, false),          // none at the size that the user picked: closed
            gone: config(60),                   // the detection no longer lists it: the one-rate rule needs its rate
        },                                      // no `closed`: it is ticked, but not in the group
        retry: [],
    });
    assert.deepEqual(group.fast, config(), 'the applied configs do not change');
});

test('T-REQ-264: rateRequest opens a camera that gets its tick back, and retries only a camera that failed for its rate', () => {
    const failed = (id: string, code: string) => camera(id, 60, true, { ...modes([30]), connectionStatus: 'error', failure: { code } });
    const before = [camera('back', 60, false, { ...modes([30]), rateTookTick: true }), camera('off', 60, false, modes([30])),
                    failed('slow', 'rate-low'), failed('none', 'no-mode'), failed('busy', 'camera-in-use')];
    const after = camerasAtRate(before, 30, true);
    const request = rateRequest(before, after, { slow: config(60), none: config(60), busy: config(60) }, 30);
    assert.deepEqual(Object.keys(request.configs).sort(), ['back', 'busy', 'none', 'slow']);
    assert.deepEqual(request.configs.back, after[0].desiredConfig);
    assert.equal(after[0].desiredConfig.use_this_camera, true);
    assert.deepEqual(request.retry, ['slow', 'none']);
});

test('T-REQ-264: "Checking 60 fps…" ends when no camera is busy and no apply runs; a failed pick goes to the rate of the group', () => {
    assert.equal(nextRateChecking(true, true, false), true, 'a camera is busy');
    assert.equal(nextRateChecking(true, false, true), true, 'the apply of the pick runs');
    assert.equal(nextRateChecking(true, false, false), false, 'no camera is busy, and no apply runs');
    assert.equal(nextRateChecking(false, true, false), false, 'a search on request');
    assert.equal(rateCheckingAtResponse(true, true, false), true, 'AUTO: the last live state is from before the reopen');
    assert.equal(rateCheckingAtResponse(true, false, false), false, 'MANUAL: the apply waited for the rate check');
    assert.equal(rateCheckingAtResponse(true, false, true), true, 'MANUAL: the last live state still shows a busy camera');
    assert.equal(groupRate({ a: { framerate: 119.88 } }, 60), 119.88);
    assert.equal(groupRate({}, 60), 60);
});

test('T-REQ-98: the response of a pick does not replace the desired configs (camera-requests.md 2.8)', () => {
    assert.equal(replacesDesired('rate', true), false, 'a pick keeps the unapplied edits');
    assert.equal(replacesDesired('settings', true), true);
    assert.equal(replacesDesired('update-cameras', false), false, 'a camera that the request did not send');
    assert.equal(replacesDesired('settings', true, true), false, 'a failed camera keeps the edit of the user (ADR-Z7F3)');
});

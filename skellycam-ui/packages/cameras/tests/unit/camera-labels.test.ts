// Run: node --experimental-strip-types --test packages/cameras/tests/unit/camera-labels.test.ts
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import test from 'node:test';
import { HELP_KEYS, cameraLabel, failureMessage, labelText, linkChip, rowMessage, shortCameraLabel } from '../../store/camera-labels.ts';

const en: Record<string, string> = JSON.parse(readFileSync(new URL('../../locales/en-english.json', import.meta.url), 'utf8'));

const cameras = [
    { id: 'c3c6', index: 1, name: 'USB Camera' },
    { id: '0a1b', index: 5, name: 'Kiyo Pro' },
    { id: 'a1b2', index: 2, name: 'Logitech C922' },
];

test('T-REQ-28: the label is "Camera <n> · <name>" (camera-requests.md 1.8)', () => {
    assert.equal(cameraLabel(cameras[2]), 'Camera 2 · Logitech C922');
    assert.equal(labelText('Camera a1b2: add light. ...', cameras), 'Camera 2 · Logitech C922: add light. ...');
});

test('T-REQ-28 [U Q1368]: the tile label is "Cam <n> · <name>"; the label and the error texts keep "Camera <n>"', () => {
    assert.equal(shortCameraLabel(cameras[2]), 'Cam 2 · Logitech C922');
    assert.equal(cameraLabel(cameras[2]), 'Camera 2 · Logitech C922');
    const text = labelText('camera a1b2 is failed', cameras);
    assert.equal(text, 'Camera 2 · Logitech C922 is failed');
    assert.ok(!/Cam \d/.test(text), 'an error text never shows "Cam <n>"');
    const failure = failureMessage({ stage: 'open', reason: 'camera a1b2 did not answer' }, 'failed', cameras);
    assert.ok(failure.values.reason.startsWith('Camera 2 · '), 'the failure text keeps "Camera <n>"');
});

test('T-REQ-28: each known id becomes the label, and the word camera before it goes', () => {
    assert.equal(
        labelText('Failed to start recording: A recording needs each selected camera ready: camera c3c6 is failed; camera 0a1b is starting', cameras),
        'Failed to start recording: A recording needs each selected camera ready: Camera 1 · USB Camera is failed; Camera 5 · Kiyo Pro is starting',
    );
    assert.equal(labelText('camera 0a1b: no mode at the floor', cameras), 'Camera 5 · Kiyo Pro: no mode at the floor');
    // the plural of the one-rate 422
    assert.equal(labelText('cameras c3c6 and 0a1b at 30 fps', cameras), 'Camera 1 · USB Camera and Camera 5 · Kiyo Pro at 30 fps');
    // the 409 list
    assert.equal(labelText('recording cameras: c3c6, 0a1b', cameras), 'recording cameras: Camera 1 · USB Camera, Camera 5 · Kiyo Pro');
});

test('T-REQ-28: an unknown id and other text stay as they are', () => {
    assert.equal(labelText('camera ffff is failed', cameras), 'camera ffff is failed');
    assert.equal(labelText('open: device busy', cameras), 'open: device busy');
    assert.equal(labelText('each selected camera ready', cameras), 'each selected camera ready');
    assert.equal(labelText('camera c3c6x is failed', cameras), 'camera c3c6x is failed', 'only a whole id');
    assert.equal(labelText('camera c3c6 is failed', []), 'camera c3c6 is failed');
});

test('an id that no camera word leads stays: a bare state, a JSON number, a GUID part, an exit code', () => {
    const cams = [{ id: 'dead', index: 1, name: 'A' }, { id: '1280', index: 2, name: 'B' }, { id: 'f976', index: 3, name: 'C' }, { id: '0001', index: 4, name: 'D' }];
    for (const text of [
        'dead',
        'set mode: no MJPG mode at 1280x720 near 60 fps; the camera has [{"width": 1280, "height": 720, "framerates": [30.0]}]',
        'open: MFCreateDeviceSource failed for /usb#vid_046d&pid_085e&mi_00#7&2a1b3c4d&0&0000#{e5323777-f976-4f5b-9b55-b94699c46e44}/global',
        'streaming: camera process ended (exit code 0001)',
    ]) assert.equal(labelText(text, cams), text);
    // the server texts that name cameras
    assert.equal(labelText('Camera dead runs at 29.97 fps, camera 1280 at 30 fps. The group runs at 29.97 fps.', cams),
        'Camera 1 · A runs at 29.97 fps, Camera 2 · B at 30 fps. The group runs at 29.97 fps.');
    assert.equal(labelText("all cameras of a group must request one frame rate, or each 'auto': camera dead -1, camera 1280 30", cams),
        "all cameras of a group must request one frame rate, or each 'auto': Camera 1 · A -1, Camera 2 · B 30");
    assert.equal(labelText('cameras dead, 1280 and f976 are not streaming', cams), 'Camera 1 · A, Camera 2 · B and Camera 3 · C are not streaming');
});

test('T-REQ-28: no file imports withCameraLabels', () => {
    const hits = ['../../../../src/', '../../'].flatMap(root => {
        const src = new URL(root, import.meta.url);
        return (readdirSync(src, { recursive: true }) as string[])
            .map(path => path.replaceAll('\\', '/'))
            .filter(path => /\.tsx?$/.test(path) && !path.endsWith('camera-labels.test.ts'))
            .filter(path => readFileSync(new URL(path, src), 'utf8').includes('withCameraLabels'));
    });
    assert.deepEqual(hits, []);
});

test('T-REQ-59: linkChip gives the chip and the tooltip of 3.5', () => {
    const shown = (info: { virtual?: boolean; usbLink?: string }) => {
        const chip = linkChip(info);
        return chip && [en[chip.text], en[chip.tooltip]];
    };
    assert.deepEqual(shown({ usbLink: 'USB 3' }), ['USB 3.0', 'Connected at USB 3.0 speed (5 Gbit/s or more)']);
    assert.deepEqual(shown({ usbLink: 'USB 2' }), ['USB 2.0', 'Connected at USB 2.0 speed (480 Mbit/s)']);
    assert.deepEqual(shown({ usbLink: 'USB 1' }), ['USB 1.0', 'Connected at USB 1.0 speed (12 Mbit/s or less)']);
    assert.deepEqual(shown({ usbLink: 'unknown' }), ['USB ?', 'SkellyCam could not read the USB link of this camera']);
    assert.deepEqual(shown({ usbLink: 'unknown', virtual: true }), ['virtual', 'A virtual camera: it has no USB link']);
    assert.deepEqual(shown({ virtual: true }), ['virtual', 'A virtual camera: it has no USB link']);
});

test('linkChip shows no chip for a detection with no usb_link (a server older than the field)', () => {
    assert.equal(linkChip({}), null);
});

/** The English text of `key`, with its {{values}} (i18next with escapeValue false). */
const say = (key: string, values: Record<string, string>) => en[key].replace(/\{\{(\w+)\}\}/g, (_, k: string) => values[k]);

/** The text of a failure on the screen, and the technical line of its tooltip. */
const shownFailure = (failure: Parameters<typeof failureMessage>[0], state = 'failed') => {
    const { key, values, technical } = failureMessage(failure, state, cameras);
    return [say(key, values), technical && say('cameraFailedRow', technical)];
};

test('T-PRV-65: a rate-low failure tells the two rates; its help names the rate that the camera may not support', () => {
    const slow = { stage: 'rate check', code: 'rate-low', reason: 'camera c3c6 is slow', declared_fps: 30, measured_fps: 25.86 };
    assert.deepEqual(failureMessage(slow, 'failed', cameras), {
        key: 'cameraIsSlow', values: { measured: '25.9', fps: '30' }, technical: { stage: 'rate check', reason: 'Camera 1 · USB Camera is slow.' },
    });
    for (const [declared, fps] of [[30, '30'], [60, '60'], [29.97, '29.97'], [59.94, '59.94'], [29.970029, '29.97']] as const) {
        assert.equal(failureMessage({ ...slow, declared_fps: declared }, 'failed', cameras).values.fps, fps, `the rate text of ${declared}`);
    }
    assert.deepEqual(shownFailure(slow), ['Only 25.9 of 30 fps. Try adding light.', 'Failed rate check: Camera 1 · USB Camera is slow.']);
    assert.ok(HELP_KEYS.has('cameraIsSlow'));
    assert.equal(say('cameraIsSlowHighRate', { measured: '29.7', fps: '60' }), 'Only 29.7 of 60 fps. Add light or pick a lower fps.');
    assert.equal(say('cameraIsSlowHelp', { fps: '30' }), 'If more light does not help, this camera may not support 30 fps.');
});

test('T-PRV-65: a failure with no text of its own, and a rate failure without the two rates, give the reason with a full stop', () => {
    assert.deepEqual(shownFailure({ stage: 'open', reason: 'camera 0a1b did not answer' }),
        ['Camera failed: Camera 5 · Kiyo Pro did not answer.', 'Failed open: Camera 5 · Kiyo Pro did not answer.'], 'the camera label; a full stop');
    for (const code of ['rate-low', 'rate-high']) {
        assert.deepEqual(shownFailure({ stage: 'rate check', code, reason: 'too slow.' }),
            ['Camera failed: too slow.', 'Failed rate check: too slow.'], 'no rates: the reason; no second full stop');
    }
});

test('T-REQ-236: failureMessage gives each failure code its one text, to the character, and its reason for the tooltip', () => {
    const texts: Record<string, string> = {
        'camera-in-use': 'In use by another program. Close that program, then retry.',
        'no-access': 'No permission to use this camera.',
        stalled: 'Camera stopped sending images. Unplug it and plug it in again.',
        'open-failed': 'Camera could not start. Unplug it and plug it in again.',
        'device-removed': 'Camera unplugged.',
        'not-found': 'Camera not found.',
        'usb-bandwidth': 'USB port out of bandwidth. Try another PC port.',
        'no-mode': 'Not supported. Try another resolution.',
        'not-ready': 'Camera took too long to start.',
        'first-frame-timeout': 'Camera opened but sent no image.',
        hung: 'Camera stopped responding.',
        'process-ended': 'Camera stopped unexpectedly.',
        'previous-process-alive': 'Did not close properly. Restart the app.',
        'not-killed': 'Did not close properly. Restart the app.',
        'disk-stall': 'Disk is too slow to record this camera.',
        'control-failed': 'Camera refused its settings.',
    };
    for (const [code, text] of Object.entries(texts)) {
        assert.deepEqual(shownFailure({ stage: 'streaming', code, reason: 'camera 0a1b: 0x80070005' }),
            [text, 'Failed streaming: Camera 5 · Kiyo Pro: 0x80070005.'], code);
    }
    assert.deepEqual(shownFailure({ stage: 'rate check', code: 'rate-high', reason: 'too fast', declared_fps: 30, measured_fps: 40.04 }),
        ['Camera is too fast: 40.0 fps instead of 30.', 'Failed rate check: too fast.']);
    // stream-error: the V4L2 source names a fault of the stream; each other reason can be a fault of the program
    for (const reason of ['stream error (EIO)', 'stream error (POLLERR)']) {
        assert.deepEqual(shownFailure({ stage: 'streaming', code: 'stream-error', reason }),
            ['USB connection to this camera failed. Try another cable, port or hub.', `Failed streaming: ${reason}.`]);
    }
    assert.equal(shownFailure({ stage: 'streaming', code: 'stream-error', reason: 'KeyError: 7' })[0], 'Camera failed: KeyError: 7.');
    // below-floor has two causes: no usable size, or a usable size with no usable rate
    assert.equal(shownFailure({ stage: 'set mode', code: 'below-floor', reason: 'no mode of 1280x720 or more' })[0], 'Resolution too low. Needs 720p and up.');
    assert.equal(shownFailure({ stage: 'set mode', code: 'below-floor', reason: 'no mode at 30 fps' })[0], 'No 30 fps mode. Try a lower resolution.');
    // no failure object: the server state, and no technical line
    assert.deepEqual(shownFailure(undefined, 'dead'), ['Camera stopped unexpectedly.', undefined]);
    assert.deepEqual(shownFailure(undefined, 'failed'), ['Failed', undefined]);
    // the texts with more advice in the tooltip
    assert.deepEqual([...HELP_KEYS].sort(), ['cameraHung', 'cameraIsSlow', 'cameraIsSlowHighRate', 'cameraNoAccess', 'usbBandwidth']);
    assert.equal(en.usbBandwidthHelp, 'The cameras that share this port need more data than it can carry. A lower resolution may also help. If another port does not help, try one on another controller.');
    assert.equal(en.cameraNoAccessHelp, 'Add your user to the group "video". Then log out and log in again.');
    assert.equal(en.cameraHungHelp, 'Unplug it and plug it in again, or restart the app.');
});

test('T-REQ-237: a message under a camera has 90 characters or less; a longer text ends with "…"', () => {
    assert.equal(rowMessage('a'.repeat(90)), 'a'.repeat(90));
    assert.equal(rowMessage('a'.repeat(91)), `${'a'.repeat(89)}…`);
    assert.equal(rowMessage(`${'a'.repeat(88)} ${'b'.repeat(9)}`), `${'a'.repeat(88)}…`, 'no space before the "…"');
});

test('T-REQ-280: the name of the program that uses the camera is in the text of camera-in-use only, as plain text, and fits the row', () => {
    const failure = { stage: 'open', code: 'camera-in-use', reason: 'in use by another program' };
    const text = (program: string | null | undefined, code = failure.code) => {
        const { key, values, technical } = failureMessage({ ...failure, code }, 'failed', cameras, program);
        assert.deepEqual(technical, { stage: 'open', reason: 'in use by another program.' }, 'no name in the technical line');
        return say(key, values);
    };
    assert.equal(text('obs'), 'In use by obs. Close that program, then retry.');
    assert.equal(text(undefined), 'In use by another program. Close that program, then retry.');
    assert.equal(text(''), 'In use by another program. Close that program, then retry.');
    assert.equal(text(null), 'Still closing from before. Wait a moment, then retry.', 'a process of an earlier SkellyCam');
    assert.equal(text(null, 'no-access'), 'No permission to use this camera.');
    assert.equal(text('obs', 'no-access'), 'No permission to use this camera.');
    const longest = text('p'.repeat(40));  // NAME_LIMIT of holders.py
    assert.equal(rowMessage(longest), longest);
});

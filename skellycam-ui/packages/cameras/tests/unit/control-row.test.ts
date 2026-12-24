// Run: node --experimental-strip-types --test packages/cameras/tests/unit/control-row.test.ts
// The focus and gain rows of step 3c (specs/camera-requests.md 1.8): T-REQ-170 to T-REQ-173, T-REQ-177, T-REQ-181,
// T-REQ-188 and T-REQ-238.
// The reducer and the thunk parts of T-REQ-172, T-REQ-177 and T-REQ-181 are in camera-list-controls.spec.ts.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { clampControls, controlChips, controlRow, dropOldControlFields, exposureSlider, focusMode, keepControls, manualExposure, manualFocus, withControlRanges } from '../../store/control-row.ts';
import { areConfigsEqual, createDefaultCameraConfig, extractConfigSettings } from '../../store/cameras-types.ts';
import { copyHeldValues } from '../../store/exposure-row.ts';
import { buildPersistedEntry, storedDesiredConfig } from '../../store/camera-settings-storage.ts';
import { applyRequestBody } from '../../store/camera-number.ts';

const source = (path: string) => readFileSync(new URL(`../../../../${path}`, import.meta.url), 'utf8');
const en: Record<string, string> = JSON.parse(source('packages/cameras/locales/en-english.json'));

const range = { present: true, auto: false, value: 30, min: 0, max: 250, step: 5, default: 0 };
const manual = { exposure_mode: 'MANUAL', focus: null, gain: null };

test('T-REQ-170: controlRow gives a text for a control that cannot be set, each with the value of the status', () => {
    assert.deepEqual(controlRow('focus', { present: false }, manual, true, false), { kind: 'text', key: 'noFocusControl' });
    assert.deepEqual(controlRow('gain', { present: false }, manual, true, false), { kind: 'text', key: 'noGainControl' });
    assert.deepEqual(controlRow('focus', { ...range, min: 40, max: 40, value: 40 }, manual, true, false), { kind: 'text', key: 'fixedFocus' });
    assert.deepEqual(controlRow('focus', { ...range, min: null, max: null, step: null }, manual, true, false),
        { kind: 'text', key: 'noControlRange', value: 30 });
    assert.deepEqual(controlRow('focus', { ...range, settable: false }, manual, true, false),
        { kind: 'text', key: 'controlNotSettable', value: 30 });
    assert.deepEqual(controlRow('gain', { ...range, settable: false }, manual, true, false),
        { kind: 'text', key: 'controlNotSettable', value: 30 });
});

test('T-REQ-170: controlRow gives a slider with the range of the camera, its value, and its disabled reason', () => {
    const slider = { kind: 'slider', min: 0, max: 250, step: 5, value: 30 };
    assert.deepEqual(controlRow('focus', range, manual, true, false), { ...slider, disabledReason: null });
    assert.deepEqual(controlRow('focus', range, manual, false, false), { ...slider, disabledReason: 'controlNeedsOpenCamera' });
    assert.deepEqual(controlRow('focus', range, manual, true, true), { ...slider, disabledReason: 'stopRecordingToChangeSettings' });
    assert.deepEqual(controlRow('gain', range, manual, true, false), { ...slider, disabledReason: null });
    assert.deepEqual(controlRow('focus', range, { ...manual, focus: 120 }, true, false), { ...slider, value: 120, disabledReason: null },
        'the desired value, else the value of the status');
    assert.deepEqual(controlRow('focus', range, { ...manual, exposure_mode: 'AUTO' }, true, false), { ...slider, disabledReason: null },
        'the exposure mode does not govern focus');
});

test('T-REQ-170: focusMode: the camera sets the focus while its own auto focus runs or a request asks for it (ADR-GXE9)', () => {
    const slider = { kind: 'slider', min: 0, max: 250, step: 5, value: 30, disabledReason: null };
    const autoOn = { ...range, auto: true, auto_supported: true };
    assert.equal(focusMode(autoOn, manual), 'CAMERA', 'the camera keeps its own auto focus');
    assert.equal(focusMode({ ...range, value: 60, auto_supported: true }, manual), 'MANUAL', 'auto off');
    assert.equal(focusMode(range, { ...manual, focus: 'auto' }), 'CAMERA', 'a desired "auto"');
    assert.equal(focusMode(autoOn, { ...manual, focus: 60 }), 'MANUAL', 'a desired value');
    assert.equal(focusMode(undefined, manual), 'MANUAL', 'no live status');
    // round 3: CAMERA only when the applied focus is null too: a server that keeps 60 writes it at the next open
    assert.equal(focusMode(autoOn, manual, { focus: 60 }), 'MANUAL', 'the applied focus is 60');
    assert.equal(focusMode(autoOn, manual, { focus: null }), 'CAMERA', 'the applied focus is null');
    // the row itself is the slider in each case: the settings box shows the value alone in CAMERA
    assert.deepEqual(controlRow('focus', autoOn, manual, true, false), slider);
    assert.deepEqual(controlRow('focus', autoOn, { ...manual, focus: 'auto' }, true, false), slider, 'the value of the status');
    assert.deepEqual(controlRow('gain', autoOn, manual, true, false), slider);
});

test('T-REQ-170: gain has a row only in MANUAL: hidden in AUTO and CAMERA, also with no gain control', () => {
    for (const exposure_mode of ['AUTO', 'CAMERA']) {
        assert.deepEqual(controlRow('gain', range, { exposure_mode, focus: null, gain: 32 }, true, false), { kind: 'hidden' }, exposure_mode);
        assert.deepEqual(controlRow('gain', { present: false }, { exposure_mode, focus: null, gain: null }, true, false), { kind: 'hidden' });
    }
});

test('T-REQ-238: the exposure slider has the range of the camera up to -5; "Manual" goes on from the value that the camera holds', () => {
    const exposure = { present: true, auto: false, value: -8, min: -11, max: -2, step: 1, default: -6 };
    const slider = { kind: 'slider', min: -11, max: -5, step: 1, disabledReason: null };
    assert.deepEqual(exposureSlider(exposure, -8, 30), { ...slider, value: -8 });
    assert.deepEqual(exposureSlider(exposure, -3, 30), { ...slider, value: -5 }, 'over the longest exposure of the rate');
    assert.deepEqual(exposureSlider(exposure, -5, 120), { ...slider, max: -7, value: -7 }, 'at 120 fps (camera-requests.md 2.4)');
    assert.deepEqual(exposureSlider(exposure, -13, 30), { ...slider, value: -11 });
    assert.deepEqual(exposureSlider(undefined, -7, 30), { ...slider, min: -13, value: -7 }, 'a camera that gives no range');
    assert.deepEqual(manualExposure({ exposure: { ...exposure, value: -9 }, gain: { ...range, value: 31 } }, -7, 30),
        { exposure_mode: 'MANUAL', exposure: -9, gain: 30 }, 'the values of the status, on the grid');
    assert.deepEqual(manualExposure(null, -7, 30), { exposure_mode: 'MANUAL', exposure: -7, gain: null }, 'no live status');
    for (const gain of [{ ...range, present: false }, { ...range, settable: false }, { ...range, value: null }]) {
        assert.equal(manualExposure({ gain }, -7, 30).gain, null);
    }
    assert.deepEqual(manualFocus({ ...range, value: 62 }), { focus: 60 });
    assert.deepEqual(manualFocus(undefined), { focus: null });
});

test('controlRow: a control that no live status gives is hidden', () => {
    assert.deepEqual(controlRow('focus', undefined, manual, false, false), { kind: 'hidden' });
    assert.deepEqual(controlRow('gain', undefined, manual, false, false), { kind: 'hidden' });
});

test('T-REQ-170: the English texts of the rows, to the character (camera-requests.md 1.8)', () => {
    assert.equal(en.focus, 'Focus');
    assert.equal(en.gain, 'Gain');
    assert.equal(en.exposureLabel, 'Exposure');
    assert.equal(en.exposureAndGain, 'Exposure and gain');
    assert.equal(en.manualMode, 'Manual');
    assert.equal(en.cameraDecides, 'Camera decides');
    assert.equal(en.noFocusControl, 'No focus control on this camera');
    assert.equal(en.noGainControl, 'No gain control on this camera');
    assert.equal(en.fixedFocus, 'Fixed focus');
    assert.equal(en.noControlRange, 'This camera gives no range for this control');
    assert.equal(en.controlNotSettable, 'This capture backend does not set this control');
    assert.equal(en.controlNeedsOpenCamera, 'Open the camera to set this control');
    assert.equal(en.stopRecordingFirst, 'Stop the recording first');
});

test('T-REQ-171: areConfigsEqual takes a desired focus or gain of null as each actual value; only MANUAL compares the gain', () => {
    const actual = { ...createDefaultCameraConfig('a', 0, 'A'), exposure_mode: 'MANUAL' as const, focus: 30, gain: 30 };
    assert.equal(areConfigsEqual(actual, { ...actual, focus: null }), true);
    assert.equal(areConfigsEqual(actual, { ...actual, gain: null }), true);
    assert.equal(areConfigsEqual(actual, { ...actual, focus: 40 }), false);
    assert.equal(areConfigsEqual(actual, { ...actual, gain: 40 }), false);
    const auto = { ...actual, exposure_mode: 'AUTO' as const, gain: 32 };
    assert.equal(areConfigsEqual(auto, { ...auto, gain: 10 }), true);
    // CAMERA: the camera moves the exposure and the gain
    const camera = { ...actual, exposure_mode: 'CAMERA' as const };
    assert.equal(areConfigsEqual(camera, { ...camera, exposure: -11, gain: 10 }), true);
    assert.equal(areConfigsEqual(actual, { ...actual, exposure: -11 }), false);
    assert.equal(areConfigsEqual(actual, camera), false, 'another mode');
    const { focus: _f, gain: _g, ...older } = actual;  // the answer of an older server has no focus and no gain
    assert.equal(areConfigsEqual(older, { ...actual, focus: 120, gain: 8 }), true, 'an actual value that is not known');
    // ADR-GXE9: a desired focus 'auto' never equals an actual value
    assert.equal(areConfigsEqual({ ...actual, focus: null }, { ...actual, focus: 'auto' }), false);
    assert.equal(areConfigsEqual(actual, { ...actual, focus: 'auto' }), false);
});

test('T-REQ-172: copyHeldValues copies the held gain; configCopiedToAll leaves out focus and gain', () => {
    const desired = { a: { exposure_mode: 'AUTO', exposure: -7, exposure_found_at_fps: null, gain: null } };
    const group = {
        configs: { a: { exposure_mode: 'AUTO', exposure: -8, exposure_found_at_fps: 30, gain: 32 } },
        cameras: { a: { status: { exposure_search: { state: 'done' } } } },
    };
    assert.deepEqual(copyHeldValues(desired, { camera_groups: { g: group } }).a,
        { exposure_mode: 'AUTO', exposure: -8, exposure_found_at_fps: 30, gain: 32 });
    const from = { ...createDefaultCameraConfig('a', 0, 'A'), focus: 120, gain: 8 };
    const copied = extractConfigSettings(from);
    assert.equal('focus' in copied, false, 'the copy has no focus');
    assert.equal('gain' in copied, false, 'the copy has no gain');
});

test('T-REQ-173: stored settings with focus_auto and gain_auto, or with no focus or gain, load', () => {
    const base = createDefaultCameraConfig('a', 0, 'A');
    // the load path of a detection (detectCameras): storedDesiredConfig of the defaults and the stored entry
    const old = JSON.parse('{"exposure": -8, "focus_auto": true, "gain_auto": false}');
    const loaded = storedDesiredConfig(base, old);
    assert.equal('focus_auto' in loaded, false);
    assert.equal('gain_auto' in loaded, false);
    assert.equal(loaded.exposure, -8);
    const missing = storedDesiredConfig(base, JSON.parse('{"exposure": -8, "exposure_mode": "RECOMMEND"}'));
    assert.equal(missing.focus, null);
    assert.equal(missing.gain, null);
    assert.equal(missing.exposure_mode, 'AUTO', 'the other normalizations still run');
    assert.equal(dropOldControlFields({ focus: 4 }).focus, 4);
    assert.match(source('packages/cameras/store/cameras-thunks.ts'), /storedDesiredConfig\(defaultConfig, saved\.desiredConfig, saved\.focusRule\)/,
        'a detection loads the stored settings with storedDesiredConfig and the marker of the entry');
    // T34V 6: an older build stored the focus that the camera read; the entry with no marker drops it one time
    const older = JSON.parse('{"selected": true, "desiredConfig": {"exposure": -8, "focus": 120}}');
    assert.equal(storedDesiredConfig(base, older.desiredConfig, older.focusRule).focus, null);
    const marked = JSON.parse('{"selected": true, "desiredConfig": {"exposure": -8, "focus": 120}, "focusRule": 2}');
    assert.equal(storedDesiredConfig(base, marked.desiredConfig, marked.focusRule).focus, 120);
    const persisted = JSON.parse(JSON.stringify(buildPersistedEntry({ ...base, focus: 'auto' }, true)));
    assert.equal(persisted.desiredConfig.focus, null, 'a desired "auto" is stored as null');
    assert.equal(persisted.focusRule, 2);
});

test('T-REQ-177: the stored settings keep the focus and the gain of a camera, and the connect request sends them', () => {
    const config = { ...createDefaultCameraConfig('a', 0, 'A'), exposure_mode: 'MANUAL' as const, focus: 120, gain: 8 };
    const stored = JSON.parse(JSON.stringify({ a: buildPersistedEntry(config, true) }));
    const loaded = storedDesiredConfig(createDefaultCameraConfig('a', 0, 'A'), stored.a.desiredConfig, stored.a.focusRule);
    assert.equal(loaded.focus, 120);
    assert.equal(loaded.gain, 8);
    const body = applyRequestBody(withControlRanges({ a: loaded }, []), [{ id: 'a', index: 0, name: 'A' }]);
    assert.equal(body.camera_configs.a.focus, 120);
    assert.equal(body.camera_configs.a.gain, 8);
});

test('T-REQ-181: before it sends, the UI clamps a value to the range of the status and drops a value of an absent control', () => {
    const configs = { a: { exposure_mode: 'MANUAL', focus: 300, gain: 8 }, b: { exposure_mode: 'MANUAL', focus: 300, gain: 8 } };
    const status = { controls: { focus: range, gain: { present: false } } };
    const groups = [{ configs: { a: {} }, cameras: { a: { status } } }];
    const sent = withControlRanges(configs, groups);
    assert.equal(sent.a.focus, 250);
    assert.equal(sent.a.gain, null);
    assert.deepEqual(sent.b, configs.b, 'a camera with no live status goes as it is (the server clamps)');
    assert.equal(configs.a.focus, 300, 'the desired config does not change');
    // the nearest value of the grid in the range; a control that cannot be set gives null
    const grid = withControlRanges({ a: { focus: 122, gain: -4 } },
        [{ configs: { a: {} }, cameras: { a: { status: { controls: { focus: range, gain: { ...range, settable: false } } } } } }]);
    assert.equal(grid.a.focus, 120);
    assert.equal(grid.a.gain, null);
    const offGrid = withControlRanges({ a: { focus: 254 } },
        [{ configs: { a: {} }, cameras: { a: { status: { controls: { focus: { ...range, max: 254 } } } } } }]);
    assert.equal(offGrid.a.focus, 250, 'a max off the grid: the nearest value of the grid inside the range');
    // the reopen of all cameras (a group with no spare place) has no browser test: its wiring stays a text check
    assert.match(source('packages/cameras/store/cameras-thunks.ts'),
        /reopenConfigs\(withControlRanges\(selectSelectedCameraConfigs\(getState\(\)\), live\(\)\.cameraGroups\)/);
});

test('item 2 of the review: clampControls fits a desired value to the range; an apply answer keeps the remembered values', () => {
    const config = { exposure_mode: 'MANUAL', focus: 300, gain: 8 };
    assert.deepEqual(clampControls(config, { focus: range, gain: { present: false } }), { exposure_mode: 'MANUAL', focus: 250, gain: 8 },
        'a value outside the range is clamped; an absent control keeps its remembered value');
    const inside = { ...config, focus: 120 };
    assert.equal(clampControls(inside, { focus: range }), inside, 'no change: the same object');
    assert.equal(clampControls(config, undefined), config);
    assert.equal(clampControls(config, { focus: { ...range, min: null, max: null } }), config, 'no range: no clamp');
    const desired = { exposure_mode: 'MANUAL', focus: 120, gain: 8 };
    assert.deepEqual(keepControls({ exposure_mode: 'MANUAL', exposure: -6 }, desired), { exposure_mode: 'MANUAL', exposure: -6, focus: 120, gain: 8 },
        'an answer with no focus and no gain key (an older server)');
    assert.deepEqual(keepControls({ exposure_mode: 'MANUAL', focus: 125, gain: null }, desired), { exposure_mode: 'MANUAL', focus: 125, gain: null },
        'an answer with the keys (the server of step 3c) gives its values');
});

test('T-REQ-176: the warning messages of focus and gain, each with its text', () => {
    const items = [
        { kind: 'control_change_failed', control: 'focus', text: 'Camera a: the focus could not be fixed: x. Auto focus can still be on.' },
        { kind: 'control_change_failed', control: 'gain', text: 'Camera a: the gain could not be set: x.' },
        { kind: 'gain_search_failed', control: 'gain', text: 'Camera a: the gain search failed: it took more than 5 s. The gain is 0.' },
        { kind: 'control_value_clamped', control: 'focus', text: 'Camera a: focus 300 is outside the range 0 to 250. SkellyCam set 250.', asked: 300, value: 250 },
        { kind: 'control_value_clamped', control: 'gain', text: 'Camera a: gain 999 is outside the range 0 to 255. SkellyCam set 255.', asked: 999, value: 255 },
        { kind: 'control_changed_by_other', control: 'exposure', text: 'Camera a: another program changed the exposure.' },
        { kind: 'control_changed_by_other', control: 'gain', text: 'Camera a: another program changed the gain.' },
        { kind: 'control_changed_by_other', control: 'focus', text: 'Camera a: another program changed the focus.' },
        { kind: 'add_light', control: 'exposure', text: 'Camera a: add light.' },
    ];
    const none = { asked: undefined, value: undefined };
    assert.deepEqual(controlChips(items), [
        { key: 'focusNotSet', text: items[0].text, values: none },
        { key: 'gainNotSet', text: items[1].text, values: none },
        { key: 'gainNotSet', text: items[2].text, values: none },
        { key: 'focusClamped', text: items[3].text, values: { asked: 300, value: 250 } },
        { key: 'gainClamped', text: items[4].text, values: { asked: 999, value: 255 } },
        { key: 'exposureChangedByOther', text: items[5].text, values: none },
        { key: 'gainChangedByOther', text: items[6].text, values: none },
        { key: 'focusChangedByOther', text: items[7].text, values: none },
    ]);
    assert.deepEqual(controlChips([]), []);
    // the row shows the first message: a change by another program must not hide a problem that comes later
    const mixed = [items[5], items[6], items[1], items[7], items[3]];
    assert.deepEqual(controlChips(mixed).map(({ key }) => key),
        ['gainNotSet', 'focusClamped', 'exposureChangedByOther', 'gainChangedByOther', 'focusChangedByOther']);
    assert.equal(en.focusNotSet, 'Could not set the focus.');
    assert.equal(en.gainNotSet, 'Could not set the gain.');
    assert.equal(en.exposureChangedByOther, 'Another program changed the exposure. Close it, then set the exposure again.');
    assert.equal(en.gainChangedByOther, 'Another program changed the gain. Close it, then set the gain again.');
    assert.equal(en.focusChangedByOther, 'Another program changed the focus. Close it, then set the focus again.');
    assert.equal(en.focusClamped, 'Focus {{asked}} not supported. Focus set to {{value}}.');
    assert.equal(en.gainClamped, 'Gain {{asked}} not supported. Gain set to {{value}}.');
});

test('T-REQ-188: a desired focus "auto" goes through each function of control-row.ts as it is (ADR-GXE9)', () => {
    const auto = { exposure_mode: 'MANUAL', focus: 'auto' as const, gain: 8 };
    assert.equal(clampControls(auto, { focus: range }).focus, 'auto', 'the fit at a live state');
    const groupOf = (focus: object) => [{ configs: { a: {} }, cameras: { a: { status: { controls: { focus } } } } }];
    assert.equal(withControlRanges({ a: auto }, groupOf(range)).a.focus, 'auto');
    assert.equal(withControlRanges({ a: auto }, groupOf({ present: false })).a.focus, 'auto', 'the server ignores it with a log line');
    assert.equal(withControlRanges({ a: auto }, groupOf({ ...range, settable: false })).a.focus, 'auto');
    assert.equal(keepControls({ exposure_mode: 'MANUAL', focus: null, gain: 8 }, auto).focus, null, 'the answer after "auto"');
    assert.equal(keepControls<{ exposure_mode: string; gain: number; focus?: number | 'auto' | null }>({ exposure_mode: 'MANUAL', gain: 8 }, auto).focus, 'auto', 'an answer with no focus key');
    assert.deepEqual(controlRow('focus', { ...range, value: 60, auto_supported: true }, auto, true, false),
        { kind: 'slider', min: 0, max: 250, step: 5, value: 60, disabledReason: null });
    assert.equal(focusMode({ ...range, value: 60, auto_supported: true }, auto), 'CAMERA');
    // the sequence: set "auto", fit the desired config to a new live state, build the apply request
    const desired = { ...createDefaultCameraConfig('a', 0, 'A'), exposure_mode: 'MANUAL' as const, focus: 60 };
    const clicked = { ...desired, focus: 'auto' as const };
    const fitted = clampControls(clicked, { focus: { ...range, value: 60, auto_supported: true } });
    const body = applyRequestBody(withControlRanges({ a: fitted }, groupOf(range)), [{ id: 'a', index: 0, name: 'A' }]);
    assert.equal(body.camera_configs.a.focus, 'auto');
    assert.equal(JSON.parse(JSON.stringify(body)).camera_configs.a.focus, 'auto', 'never NaN, never a number');
});

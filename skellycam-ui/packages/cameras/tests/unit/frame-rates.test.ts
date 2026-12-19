// Run: node --experimental-strip-types --test packages/cameras/tests/unit/frame-rates.test.ts
import assert from 'node:assert/strict';
import test from 'node:test';
import { autoSize, camerasAtRate, fpsText, longestExposure, modeAtRate, rateOptions, sameRate, shortSizeText, slowKey } from '../../store/frame-rates.ts';

type Modes = [number, number, number[]][];
const camera = (id: string, modes: Modes, more: object = {}) => ({
    id, selected: true, autoResolution: true as boolean | undefined, rateTookTick: undefined as boolean | undefined, inGroup: false,
    desiredConfig: { framerate: 30, resolution: { width: 1280, height: 720 }, use_this_camera: true },
    deviceInfo: { supportedModes: modes.map(([width, height, framerates]) => ({ width, height, framerates })) as { width: number; height: number; framerates: number[] }[] | undefined, virtual: false },
    ...more,
});
// the modes of six real cameras, of 30 fps and more at 1280x720 and more
const SHUTTER: Modes = [[1920, 1200, [30, 60, 80, 120]], [1920, 1080, [30, 60, 80, 120]], [1280, 960, [30, 60, 80, 120]], [1280, 720, [30, 60, 80, 120, 150, 200]]];
const DECXIN: Modes = [[1280, 800, [30, 60, 120]], [1280, 720, [30, 60, 120]]];
const KIYO_PRO: Modes = [[1920, 1080, [30, 60]], [1280, 720, [30, 60]]];
const C922: Modes = [[1920, 1080, [30]], [1280, 720, [30, 60]]];
const C930E: Modes = [[1920, 1080, [30]], [1280, 720, [30]]];
const real = () => [camera('shutter', SHUTTER), camera('decxin', DECXIN), camera('kiyo', KIYO_PRO), camera('c922', C922), camera('c930e', C930E), camera('usb', C930E)];

test('T-REQ-263: the options are each rate class of the cameras, with the cameras that can use it (camera-requests.md 2.5)', () => {
    assert.deepEqual(rateOptions(real(), 30).map(({ rate, label, count, total }) => [rate, label, count, total]),
        [[30, '30', 6, 6], [60, '60', 4, 6], [80, '80', 1, 6], [120, '120', 2, 6], [150, '150', 1, 6], [200, '200', 1, 6]]);
    const picked = camera('c922', C922, { autoResolution: false, desiredConfig: { framerate: 30, resolution: { width: 1920, height: 1080 }, use_this_camera: true } });
    assert.equal(rateOptions([picked], 30).find(option => option.rate === 60)?.count, 0, 'not at the size that the user picked');
    const ntsc = rateOptions([camera('a', [[1280, 720, [29.97, 59.94]]]), camera('b', [[1280, 720, [30, 60]]])], 30);
    assert.deepEqual(ntsc.map(({ rate, label, count }) => [rate, label, count]), [[30, '29.97 / 30', 2], [60, '59.94 / 60', 2]]);
    assert.deepEqual(rateOptions([camera('a', C930E)], 200).map(({ rate, count }) => [rate, count]), [[30, 1], [200, 0]], 'the chosen rate stays an option');
    const noList = camera('mac', []);
    assert.deepEqual(rateOptions([noList], 30).map(({ rate, count }) => [rate, count]), [[30, 1]], 'a source with no mode list');
    const virtual = camera('obs', []);
    virtual.deviceInfo.virtual = true;
    assert.deepEqual(rateOptions([...real(), virtual], 30)[0].total, 6, 'a virtual camera does not count');
    assert.deepEqual(rateOptions([], 30).map(({ rate, count, total }) => [rate, count, total]), [[30, 0, 0]]);
});

test('T-REQ-263: the size of Auto, and why a camera cannot use a rate', () => {
    const sizes = (rate: number) => real().map(cam => autoSize(cam.deviceInfo.supportedModes!, rate)).map(size => size && shortSizeText(size));
    assert.deepEqual(sizes(30), ['1080p', '1280×800', '1080p', '1080p', '1080p', '1080p']);
    assert.deepEqual(sizes(60), ['1080p', '1280×800', '1080p', '720p', null, null]);
    assert.deepEqual(sizes(200), ['720p', null, null, null, null, null]);
    const portrait = [{ width: 1080, height: 1920, framerates: [30] }, { width: 2160, height: 3840, framerates: [30, 60] }];
    assert.deepEqual([autoSize(portrait, 30), autoSize(portrait, 60)], [{ width: 1080, height: 1920 }, { width: 2160, height: 3840 }]);
    assert.deepEqual(modeAtRate(camera('a', C930E), 60), { block: 'rate' });
    assert.deepEqual(modeAtRate(camera('a', C922, { autoResolution: false, desiredConfig: { resolution: { width: 1920, height: 1080 } } }), 60), { block: 'size' });
    assert.deepEqual(modeAtRate(camera('a', [[1280, 720, [59.94]]]), 60), { size: { width: 1280, height: 720 }, fps: 59.94 });
    assert.equal(modeAtRate(camera('a', []), 60), null);
});

test('T-REQ-263: the texts, the rate class and the longest exposure (the same values as test_exposure_search.py)', () => {
    assert.deepEqual([30, 59.94, 60, 119.88, 29.97002997].map(fpsText), ['30', '59.94', '60', '119.88', '29.97']);
    assert.deepEqual([[29.97, 30], [59.94, 60], [119.88, 120], [50, 59.94], [100, 119.88]].map(([a, b]) => sameRate(a, b)), [true, true, true, false, false]);
    assert.deepEqual([29.97, 30, 50, 59.94, 60, 80, 100, 119.88, 120, 150, 200, -1, 0].map(longestExposure), [-5, -5, -6, -6, -6, -7, -7, -7, -7, -8, -8, -5, -5]);
    assert.deepEqual([29.97, 30, 59.94, 120].map(slowKey), ['cameraIsSlow', 'cameraIsSlow', 'cameraIsSlowHighRate', 'cameraIsSlowHighRate']);
});

test('T-REQ-264: a pick of a rate sets the rate, the Auto sizes and the ticks, and a later pick gives a tick back', () => {
    const show = (cameras: ReturnType<typeof real>) => cameras.map(cam => `${cam.id}:${cam.selected ? 'on' : 'off'}:${shortSizeText(cam.desiredConfig.resolution)}`);
    const before = real();
    before[2].selected = false;  // the user's own untick
    const at120 = camerasAtRate(before, 120, true);
    assert.deepEqual(show(at120), ['shutter:on:1080p', 'decxin:on:1280×800', 'kiyo:off:720p', 'c922:off:720p', 'c930e:off:720p', 'usb:off:720p']);
    assert.ok(at120.every(cam => cam.desiredConfig.framerate === 120 && cam.desiredConfig.use_this_camera === cam.selected));
    const at60 = camerasAtRate(at120, 60, true);
    assert.deepEqual(show(at60), ['shutter:on:1080p', 'decxin:on:1280×800', 'kiyo:off:1080p', 'c922:on:720p', 'c930e:off:720p', 'usb:off:720p']);
    const at30 = camerasAtRate(at60, 30, true);
    assert.deepEqual(show(at30), ['shutter:on:1080p', 'decxin:on:1280×800', 'kiyo:off:1080p', 'c922:on:1080p', 'c930e:on:1080p', 'usb:on:1080p']);
    const picked = camera('c922', C922, { autoResolution: false, desiredConfig: { framerate: 30, resolution: { width: 1920, height: 1080 }, use_this_camera: true } });
    assert.deepEqual(show(camerasAtRate([picked], 60, true)), ['c922:off:1080p'], 'a size that the user picked stays');
    const open = camera('c930e', C930E, { inGroup: true });
    assert.equal(camerasAtRate([open], 60, false)[0].selected, true, 'a detection closes no open camera');
});

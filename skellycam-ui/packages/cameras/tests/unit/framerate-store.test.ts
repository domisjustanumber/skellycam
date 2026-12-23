// Run: node --experimental-strip-types --test packages/cameras/tests/unit/framerate-store.test.ts
// T-PRV-41, T-PRV-53, T-PRV-84 and T-PRV-85: the frame rate store keeps each camera and each count apart; the Displayed
// series comes from the drawn frames [Q3] (specs/preview-4b.md 5.8, 7.4). The store API of the tests is in ADR-70WD.
import assert from 'node:assert/strict';
import test from 'node:test';
import {DisplayRate, FramerateStore} from '../../store/framerate-store.ts';

function rate(fps: number) {
    const ms = 1000 / fps;
    return {
        mean_frame_duration_ms: ms, mean_frames_per_second: fps, frame_duration_max: ms, frame_duration_min: ms,
        frame_duration_mean: ms, frame_duration_stddev: 0, frame_duration_median: ms, frame_duration_coefficient_of_variation: 0,
        calculation_window_size: 8, framerate_source: 'Captured',
    };
}

function update(cameras: Record<string, [number | null, number, number, number]>) {
    const out: Record<string, unknown> = {};
    for (const [id, [fps, notShown, ringSkipped, oversize]] of Object.entries(cameras)) {
        out[id] = {delivered_framerate: fps === null ? null : rate(fps), dropped_count: 0, rate_warning: false, not_shown_count: notShown, ring_skipped_count: ringSkipped, oversize_count: oversize};
    }
    return {message_type: 'framerate_update', camera_group_id: 'g1', cameras: out};
}

function appStateWithReplaced(replaced: Record<string, number>) {
    const cameras: Record<string, unknown> = {};
    for (const [id, n] of Object.entries(replaced)) cameras[id] = {alive: true, status: {state: 'ready', replaced_count: n}};
    return {message_type: 'app_state', server_pid: 1, state: {camera_groups: {g1: {id: 'g1', alive: true, recording_in_progress: false, configs: {}, cameras}}}};
}

test('T-PRV-41 the frame rate store keeps each camera and each count apart', () => {
    const store = new FramerateStore(() => 1080);   // the clock at the last drawn frame below
    for (const name of ['recordFramerateUpdate', 'recordAppState', 'recordDrawn', 'getCamera', 'cameraIds', 'clear'] as const) {
        assert.equal(typeof (store as unknown as Record<string, unknown>)[name], 'function', `FramerateStore.${name}`);
    }
    store.recordFramerateUpdate(update({a1b2: [29.0, 3, 5, 2], c3d4: [15.0, 11, 0, 7]}) as never);
    store.recordFramerateUpdate(update({a1b2: [30.0, 4, 5, 2], c3d4: [14.0, 12, 1, 7]}) as never);
    store.recordAppState(appStateWithReplaced({a1b2: 13, c3d4: 17}) as never);

    const a = store.getCamera('a1b2')!;
    const c = store.getCamera('c3d4')!;
    assert.deepEqual(store.cameraIds().sort(), ['a1b2', 'c3d4']);
    assert.equal(a.captured.current?.mean_frames_per_second, 30.0);
    assert.equal(c.captured.current?.mean_frames_per_second, 14.0);
    assert.deepEqual([a.notShown, a.ringSkipped, a.oversize, a.replaced], [4, 5, 2, 13]);
    assert.deepEqual([c.notShown, c.ringSkipped, c.oversize, c.replaced], [12, 1, 7, 17]);
    // the exact values: no value is a sum of two counts (Not shown 4 and Ring skipped 5 are never shown as 9) [A7]
    assert.equal(a.displayed.current, null, 'no Displayed value before a drawn frame');

    const capturedBefore = JSON.stringify(store.getCamera('a1b2')!.captured);
    for (let i = 0; i < 5; i++) store.recordDrawn('a1b2', 1000 + i * 20);
    assert.equal(JSON.stringify(store.getCamera('a1b2')!.captured), capturedBefore, 'recordDrawn does not change Captured');
    const displayed = store.getCamera('a1b2')!.displayed.current;
    assert.ok(displayed && Math.abs(displayed.mean_frames_per_second - 50) < 0.1, `Displayed ${displayed?.mean_frames_per_second}, not 50 fps`);
    assert.equal(store.getCamera('c3d4')!.displayed.current, null, 'the drawn frames of a1b2 are not the frames of c3d4');

    store.clear();
    assert.deepEqual(store.cameraIds(), []);
    assert.equal(store.getCamera('a1b2'), null);
});

test('T-PRV-53 the Displayed series comes from the drawn frames [Q3]', () => {
    const clock = {ms: 1000};
    const store = new FramerateStore(() => clock.ms);   // the clock of the store [Q864]
    let frame = 0;
    // T-PRV-36 and T-PRV-37: a flagged message and an overlay update give no draw
    const draw = (stepMs: number) => store.recordDrawn('a1b2', clock.ms += stepMs, frame++);

    for (let i = 0; i < 31; i++) draw(i === 0 ? 0 : 100 / 3);
    const first = store.getCamera('a1b2')!;
    assert.ok(Math.abs(first.displayed.current!.mean_frames_per_second - 30.0) <= 0.1, `Displayed ${first.displayed.current?.mean_frames_per_second}`);
    assert.equal(first.displayed.aggregate?.calculation_window_size, 30, '30 times between 31 drawn frames');

    clock.ms += 2000; // a gap of 2 s with no tick
    for (let i = 0; i < 31; i++) draw(i === 0 ? 0 : 50 / 3);
    assert.equal(store.getCamera('a1b2')!.displayed.aggregate?.calculation_window_size, 60, 'the gap of 2 s adds no value');
    for (let i = 0; i < 180; i++) draw(50 / 3);   // the Displayed rate is over the last 3 s
    const last = store.getCamera('a1b2')!;
    assert.ok(Math.abs(last.displayed.current!.mean_frames_per_second - 60.0) <= 0.1, `Displayed ${last.displayed.current?.mean_frames_per_second}`);
    assert.equal(last.displayed.aggregate?.calculation_window_size, 240);
    assert.ok(last.displayed.aggregate!.frame_duration_max < 1000, 'no time longer than 1 s');

    assert.equal(store.getCamera('a1b2')!.captured.current, null, 'Captured stays empty');
    assert.equal(store.getCamera('a1b2')!.captured.aggregate, null);

    // a camera that draws nothing for 1 s shows 0 [Q864], not sooner
    clock.ms += 900;
    assert.ok(store.getCamera('a1b2')!.displayed.current!.mean_frames_per_second > 0, 'Displayed is above 0 within the 1 s');
    clock.ms += 101;
    assert.equal(store.getCamera('a1b2')!.displayed.current?.mean_frames_per_second, 0, 'Displayed is 0 after 1 s with no drawn frame');
    assert.equal(store.getCamera('a1b2')!.displayed.aggregate?.calculation_window_size, 240, 'the pause adds no value');
});

test('T-PRV-84 DisplayRate: 30 fps over the last 3 s; a camera frame that was not drawn is a skip; no draw for 1 s reads 0', () => {
    const display = new DisplayRate();
    const near = (fps: number | undefined, want: number) => assert.ok(fps !== undefined && Math.abs(fps - want) < 0.01, `${fps}, not ${want}`);
    assert.equal(display.read(0), null, 'no draw yet');
    display.record(0, 0);
    assert.equal(display.read(0)!.fps, 0, 'one draw gives no rate');
    const step = 100 / 3;
    let now = 0;
    for (let i = 1; i <= 150; i++) display.record(now = i * step, i);   // 5 s at 30 fps
    near(display.read(now)?.fps, 30);
    assert.equal(display.read(now)!.skipped, 0);
    assert.ok(Math.abs(display.read(now)!.durationsMs.length - 90) <= 1, 'the window is 3 s');

    display.record(now + 5, 150);   // the same image again: no draw more
    near(display.read(now)?.fps, 30);
    for (let i = 152; i <= 170; i += 2) display.record(now = i * step, i);   // each second camera frame
    assert.equal(display.read(now)!.skipped, 10);
    for (let i = 172; i <= 272; i += 2) display.record(now = i * step, i);
    near(display.read(now)?.fps, 15);

    assert.ok(display.read(now + 1000)!.fps > 0, 'a draw 1 s ago still counts');
    assert.deepEqual(display.read(now + 1001), {fps: 0, skipped: 0, durationsMs: new Float64Array(0)});
    assert.equal(display.read(now + 10_000)!.fps, 0, 'an empty window');

    display.record(now += 20_000, 0);   // the camera opened again: its numbers start from 0
    display.record(now += step, 1);
    near(display.read(now)?.fps, 30);
    assert.equal(display.read(now)!.skipped, 0);
    display.record(now += step, null);   // a host with no frame number
    near(display.read(now)?.fps, 30);
    assert.equal(display.read(now)!.skipped, 0);

    const paused = new DisplayRate();   // a pause of 2 s: the frames of the pause are not skipped frames
    for (const frame of [0, 1, 62, 63]) paused.record(frame * step, frame);
    near(paused.read(63 * step)?.fps, 30);
    assert.equal(paused.read(63 * step)!.skipped, 0);
});

test('T-PRV-85 FramerateStore: the values of the tile text and the skipped frames of each camera, apart', () => {
    const store = new FramerateStore(() => 200);
    assert.equal(store.tileRate('a1b2'), null, 'a camera with no message');
    const message = update({a1b2: [25.74, 0, 0, 0], c3d4: [30, 0, 0, 0], e5f6: [null, 0, 0, 0]});
    Object.assign(message.cameras.a1b2 as object, {rate_warning: true});
    Object.assign(message.cameras.c3d4 as object, {dropped_count: 7});
    store.recordFramerateUpdate(message as never);
    assert.deepEqual(store.tileRate('a1b2'), {fps: 25.74, slow: true, dropped: 0});
    assert.deepEqual(store.tileRate('c3d4'), {fps: 30, slow: false, dropped: 7}, 'the camera that another camera slowed: a normal rate');
    assert.deepEqual(store.tileRate('e5f6'), {fps: null, slow: false, dropped: 0});
    for (const [at, frame] of [[100, 1], [150, 4], [200, 5]]) store.recordDrawn('a1b2', at, frame);
    for (const [at, frame] of [[100, 1], [200, 2]]) store.recordDrawn('c3d4', at, frame);
    assert.deepEqual(['a1b2', 'c3d4', 'e5f6'].map(id => store.getCamera(id)!.skipped), [2, 0, 0]);
});

"""A camera that goes slow during a recording (specs/windows-capture.md 10.3): T-CAP-346 to T-CAP-349 (ADR-02B9).

The fakes run in THREAD workers with the virtual clock of `capture_session`.
"""

import logging

import pytest

from skellycam.core.camera.capture.rate_check import SLOW_WINDOWS, RecordingRate
from skellycam.tests.capture.capture_session import (
    Spies, capture_app, capture_logs, ready_app_steps, take_rows, take_warnings)
from skellycam.tests.capture.fake_source import FakeScript


def slow_warnings(logs, camera_id):
    return [m for m in logs.messages(logging.WARNING) if m.startswith(f"Camera {camera_id} is slow during the recording")]


def test_t_cap_346_a_slow_camera_stops_and_the_others_record_on(monkeypatch, tmp_path):
    """T-CAP-346, 10.3: three fakes record; one goes to 15 fps. It is `dead` with `rate-low` 2 s to 3.6 s later, and
    its close restores its controls. The others record on with no gap; the files have equal rows; a retry opens it."""
    with capture_app(monkeypatch, [FakeScript(), FakeScript(), FakeScript()], track=True) as app:
        spies = Spies(monkeypatch, app)
        ready_app_steps(app)
        *live, slow = app.factory.camera_ids
        assert app.record_start(tmp_path).status_code == 200
        app.wait(lambda: len(spies.of("record", slow)) >= 60, "60 recorded frames")
        source = app.factory.sources[slow]
        source.slow_period(rate=15.0, seconds=60.0)
        t_slow = app.clock.now_ns()
        app.wait(lambda: app.tracker.first(slow, "dead") is not None, "the slow camera is dead")
        t_dead = app.tracker.first(slow, "dead")
        assert 2.0 <= (t_dead - t_slow) / 1e9 <= 3.6
        failure = app.status(slow)["failure"]
        assert (failure["code"], failure["stage"], failure["declared_fps"]) == ("rate-low", "streaming", 30.0), failure
        assert abs(failure["measured_fps"] - 15.0) < 0.5, failure
        for camera_id in live:
            app.wait(lambda: any(e["arrival_ns"] > t_dead + 3 * 10**9 for e in spies.of("record", camera_id)),
                     f"camera {camera_id} records 3 s after the slow camera")
        assert app.record_stop().status_code == 200
        app.wait(lambda: source.diagnostics()["restore_ok"], "the restore of the close")  # the close waits for the take
        for camera_id in live:
            times = [e["arrival_ns"] for e in spies.of("record", camera_id) if e["arrival_ns"] > t_dead + 10**8]
            assert max(b - a for a, b in zip(times, times[1:])) <= 10**8, camera_id
            assert app.state(camera_id) == "ready"
        assert len({len(take_rows(tmp_path, camera_id)) for camera_id in app.factory.camera_ids}) == 1
        dead = take_warnings(tmp_path, "camera_dead")
        assert len(dead) == 1 and dead[0]["camera_key"].startswith(slow) and "Camera is slow" in dead[0]["detail"], dead
        assert app.apply([app.config(cid) for cid in app.factory.camera_ids], retry=[slow]).status_code == 200
        app.wait_state(slow, "ready")


def test_t_cap_347_one_pause_of_a_camera_stops_nothing(monkeypatch, tmp_path):
    """T-CAP-347, 10.3: one of two fakes gives no frame for 0.9 s, two times. Each pause is in one window."""
    with capture_logs() as logs, capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        ready_app_steps(app)
        camera_id = app.factory.camera_ids[1]
        assert app.record_start(tmp_path).status_code == 200
        app.wait_clock(1.5)
        for _ in range(2):
            app.factory.sources[camera_id].slow_period(rate=1 / 0.9, seconds=0.5)
            app.wait_clock(3.0)
        assert app.record_stop().status_code == 200
        assert [app.state(cid) for cid in app.factory.camera_ids] == ["ready", "ready"]
        assert not slow_warnings(logs, camera_id)
    rows = take_rows(tmp_path, camera_id)
    assert sum(b.arrival_ns - a.arrival_ns > 8 * 10**8 for a, b in zip(rows, rows[1:])) == 2, "the pauses did not come"


def test_t_cap_348_all_slow_cameras_stay_until_one_keeps_its_rate(monkeypatch, tmp_path):
    """T-CAP-348, 10.3: two fakes go to 20 fps together. Both stay, with one warning each. One goes back to 30 fps: the
    other is `dead`."""
    with capture_logs() as logs, capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        ready_app_steps(app)
        back, slow = app.factory.camera_ids
        assert app.record_start(tmp_path).status_code == 200
        app.wait_clock(1.0)
        app.factory.sources[back].slow_period(rate=20.0, seconds=8.0)
        app.factory.sources[slow].slow_period(rate=20.0, seconds=60.0)
        app.wait_clock(5.0)
        assert [app.state(cid) for cid in (back, slow)] == ["recording", "recording"]
        assert [len(slow_warnings(logs, cid)) for cid in (back, slow)] == [1, 1], logs.messages(logging.WARNING)
        app.wait_state(slow, "dead")
        assert app.factory.sources[back].slow_finished_ns is not None, "the camera stopped while both were slow"
        assert app.status(slow)["failure"]["code"] == "rate-low"
        assert app.record_stop().status_code == 200
        assert app.state(back) == "ready"


GRID = 16_000_000  # Windows gives the frames in steps of 16 ms


def arrivals(rate, seconds, drop=(), offset=0):
    """(sfn, arrival) of a camera at `rate`, on the grid. `drop`: (first, last, step): in that part of the frames, the
    camera makes one frame in `step`; the numbers go on without a hole."""
    made, sfn = [], 0
    for k in range(round(rate * seconds)):
        if drop and drop[0] <= k < drop[1] and (k - drop[0]) % drop[2]:
            continue
        made.append((sfn, -(-(offset + round(k * 1e9 / rate)) // GRID) * GRID))
        sfn += 1
    return made


def stopped_at(mode_rate, frames):
    rate = RecordingRate(float(mode_rate))
    for sfn, arrival in frames:
        rate.feed(sfn, arrival)
        if rate.slow_windows >= SLOW_WINDOWS:
            return arrival
    return None


@pytest.mark.parametrize("fps", [30, 60, 120, 200])
def test_t_cap_349_the_windows_of_a_recording(fps):
    """T-CAP-349, 10.3: the half rate from each place of a window stops after 2 s to 3.2 s; one pause of 0.9 s at each
    place, or a rate of 29.97 in a mode of 30, never does; a window at the rate sets the count to 0."""
    for place in range(0, fps, max(fps // 30, 1)):
        offset = place * 7919 % GRID
        assert stopped_at(fps, arrivals(fps * 1000 / 1001, 8, offset=offset)) is None
        first = fps + place
        pause = (first, first + round(0.9 * fps), 10**9)
        assert stopped_at(fps, arrivals(fps, 6, pause, offset)) is None, place
        end = stopped_at(fps, arrivals(fps, 8, (first, 8 * fps, 2), offset))
        assert end is not None and 2.0 <= (end - offset) / 1e9 - first / fps <= 3.2, (place, end)
    rate = RecordingRate(float(fps))
    for sfn, arrival in arrivals(fps, 6, (fps, round(3.5 * fps), 2)):
        rate.feed(sfn, arrival)
    assert rate.slow_windows == 0

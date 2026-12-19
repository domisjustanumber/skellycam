"""The live view of 2026-12-18 (specs/camera-requests.md 1.1, 1.3b, 1.6): the check after the search of an open, the mode
`CAMERA`, and the counts for the rate text of a preview: T-REQ-250 to T-REQ-254.
"""

import collections
import queue
import threading
from types import SimpleNamespace

import pytest

from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript
from skellycam.tests.capture.test_camera_requests import DARK, GAIN_20, GAIN_RANGE, bare_loop, control_sets


@pytest.fixture(autouse=True)
def no_camera_auto_exposure():
    """It replaces the spy of conftest.py: the mode `CAMERA` sets the exposure with `auto=True`."""


@pytest.mark.parametrize(("rate", "measured", "code"), [
    (30.0, 25.76, "rate-low"), (50.0, 40.0, "rate-low"), (60.0, 51.5, "rate-low"), (120.0, 59.8, "rate-low"),
    (30.0, 31.5, "rate-high"), (60.0, 65.0, "rate-high")])
def test_t_req_250_the_check_after_the_search_of_an_open(monkeypatch, rate, measured, code):
    """T-REQ-250, 1.8c item 2 and 2.4 [ADR-2GYZ]: the opening check fails a camera that is too slow or too fast, at each
    rate. The same result of a later check gives `too_slow`."""
    from skellycam.core.camera.capture.source import CaptureFailure
    from skellycam.core.camera.config.camera_config import CameraConfig

    loop = bare_loop(CameraConfig(camera_id="a1b2"), state="checking")
    loop.started, loop.reference_rate, loop.opening_check, reports = True, rate, True, []
    monkeypatch.setattr(loop, "_fail", lambda failure: reports.append((failure, loop.started)))
    with pytest.raises(CaptureFailure) as failure:
        loop._end_check(measured, False)
    assert (failure.value.stage, failure.value.code) == ("rate check", code)
    assert reports == [(failure.value, False)], "the state `failed` comes before the close, with the stage of the open"
    loop.status.set_state("checking")
    loop._end_check(measured, False)
    assert loop.status.state == "too_slow", "only the opening check can fail the camera"


def test_t_req_251_the_answer_of_a_live_change(monkeypatch):
    """T-REQ-251, 1.8c item 2: a live change goes out while the opening check runs. That check stops: it must not fail the
    camera for the old setting, because the answer sets `checking`, and a camera that closes would stand in the gate and
    stop each other camera. A camera that failed, or that the main process closes, never goes back to `checking`."""
    from skellycam.core.camera.capture.camera_loop import _ControlThread
    from skellycam.core.camera.capture.source import ControlSetting
    from skellycam.core.camera.config.camera_config import CameraConfig

    config = CameraConfig(camera_id="a1b2", exposure_mode="MANUAL", exposure=-7)
    loop = bare_loop(config, state="checking")
    loop.opening_check, loop.started = True, True
    loop._start_check(0)
    loop.source = SimpleNamespace(takes_focus_gain=False, searches=True, control_ranges=dict, set_controls=lambda changes: {})
    loop.control = SimpleNamespace(requests=queue.Queue(), answered=0)
    loop.ipc = SimpleNamespace(pubsub=SimpleNamespace(topics=collections.defaultdict(
        lambda: SimpleNamespace(publish=lambda message: None))))
    monkeypatch.setattr(loop, "_publish_controls", lambda readback: None)
    loop._apply_change(config.model_copy(update=dict(exposure=-8)))
    assert loop.check is None and loop.opening_check and loop.status.state == "checking"
    changes = loop.control.requests.get_nowait()[1]
    assert changes == {"exposure": ControlSetting(auto=False, value=-8)}
    thread = _ControlThread.__new__(_ControlThread)
    thread.loop, thread.stop = loop, threading.Event()
    loop._failure_lock = threading.Lock()
    for failed, closes, state in ((True, False, "failed"), (False, True, "dead"), (False, False, "checking")):
        loop.failed, loop.status.should_close.value = failed, closes
        loop.status.set_state("ready" if state == "checking" else state)
        thread._live_change(config, changes)
        assert loop.status.state == state


EXPOSURE_AUTO = ("exposure", -13, 0, 1, -6, True)


def test_t_req_252_the_camera_decides(monkeypatch, tmp_path):
    """T-REQ-252, 1.1 and 1.6: `CAMERA` at the open turns the auto exposure and the auto gain of the camera on, with no
    search; a record start then gives no `auto_control` warning. A change to `MANUAL` sets the exposure, then holds the
    gain that the camera reads; a change back turns both on again. A camera with no auto exposure goes to `AUTO` and
    searches (T-REQ-262), at the open and at a live change."""
    script = FakeScript(controls=GAIN_20, control_ranges=(EXPOSURE_AUTO, GAIN_RANGE), brightness=DARK)
    with capture_app(monkeypatch, [script, FakeScript(controls=GAIN_20, brightness=DARK)]) as app:
        camera_id, plain = app.factory.camera_ids
        ready_app_steps(app, [app.config(camera_id, exposure_mode="CAMERA"), app.config(plain, exposure_mode="CAMERA")])
        assert [{name: auto for name, (auto, _) in sets.items()} for sets in control_sets(app, camera_id)] == [
            {"exposure": True}, {"gain": True}]
        assert app.status(camera_id)["exposure_search"] is None
        assert (app.group.configs[camera_id].exposure_mode, app.group.configs[plain].exposure_mode) == ("CAMERA", "AUTO")
        assert app.status(plain)["exposure_search"]["count"] == 1
        assert app.apply([app.config(plain, exposure_mode="MANUAL", exposure=-7)]).status_code == 200
        app.wait_state(plain, "ready")
        assert app.apply([app.config(plain, exposure_mode="CAMERA")]).status_code == 200
        app.wait_state(plain, "ready")
        assert (app.status(plain)["exposure_search"]["count"], app.group.configs[plain].exposure_mode) == (2, "AUTO")
        assert not any(auto for sets in control_sets(app, plain) for auto, _ in sets.values())
        started = app.record_start(tmp_path)
        assert started.status_code == 200, started.text
        assert "auto_control" not in [item["kind"] for item in started.json()["warnings"]]
        assert app.record_stop().status_code == 200
        app.wait_state(camera_id, "ready")
        count = len(app.factory.logs[camera_id].settings)
        assert app.apply([app.config(camera_id, exposure_mode="MANUAL", exposure=-7)]).status_code == 200
        app.wait_state(camera_id, "ready")
        assert control_sets(app, camera_id, count) == [{"exposure": (False, -7)}, {"gain": (False, 20)}]
        count = len(app.factory.logs[camera_id].settings)
        assert app.apply([app.config(camera_id, exposure_mode="CAMERA")]).status_code == 200
        app.wait_state(camera_id, "ready")
        assert [list(sets) for sets in control_sets(app, camera_id, count)] == [["exposure"], ["gain"]]
        assert app.factory.sources[camera_id]._controls["exposure"][1] and app.factory.sources[camera_id]._controls["gain"][1]


@pytest.mark.parametrize("mode", ["MANUAL", "CAMERA"])
def test_t_req_253_the_gain_does_not_follow_a_mode_that_failed(monkeypatch, mode):
    """T-REQ-253, 1.6: the exposure set of a change between `MANUAL` and `CAMERA` fails. The mode stays, so the gain must
    stay too: an auto gain in `MANUAL` would let the brightness of a take drift."""
    script = FakeScript(controls=GAIN_20, control_ranges=(EXPOSURE_AUTO, GAIN_RANGE), live_set_faults=("error",))
    with capture_app(monkeypatch, [script]) as app:
        camera_id = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(camera_id, exposure_mode=mode)])
        count = len(app.factory.logs[camera_id].settings)
        other = "CAMERA" if mode == "MANUAL" else "MANUAL"
        assert app.apply([app.config(camera_id, exposure_mode=other)]).status_code == 200
        assert [list(sets) for sets in control_sets(app, camera_id, count)] == [["exposure"]]
        assert app.group.configs[camera_id].exposure_mode == mode


def test_t_req_253_a_camera_that_leaves_its_own_auto_exposure_at_another_value(monkeypatch):
    """T-REQ-253, 1.6: a change from `CAMERA` to `MANUAL` whose exposure reads back at another value, with auto off, is
    done: the config holds that value, and the gain follows. Else the config would say `CAMERA` for a camera at a fixed
    exposure, and a new request for `CAMERA` would change nothing."""
    script = FakeScript(controls=GAIN_20, control_ranges=(EXPOSURE_AUTO, GAIN_RANGE), live_set_faults=("readback:-5",))
    with capture_app(monkeypatch, [script]) as app:
        camera_id = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(camera_id, exposure_mode="CAMERA")])
        count = len(app.factory.logs[camera_id].settings)
        assert app.apply([app.config(camera_id, exposure_mode="MANUAL", exposure=-8)]).status_code == 200
        app.wait_state(camera_id, "ready")
        assert [list(sets) for sets in control_sets(app, camera_id, count)] == [["exposure"], ["gain"]]
        assert (app.group.configs[camera_id].exposure_mode, app.group.configs[camera_id].exposure) == ("MANUAL", -5)


def test_t_req_253_a_camera_that_keeps_its_own_auto_exposure(monkeypatch):
    """T-REQ-253, 1.6: the auto exposure of the camera stays on after the set of a manual value. The change failed, so
    the mode stays `CAMERA`, and the gain stays auto."""
    script = FakeScript(controls=GAIN_20, control_ranges=(EXPOSURE_AUTO, GAIN_RANGE), sticky_auto=("exposure",))
    with capture_app(monkeypatch, [script]) as app:
        camera_id = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(camera_id, exposure_mode="CAMERA")])
        count = len(app.factory.logs[camera_id].settings)
        assert app.apply([app.config(camera_id, exposure_mode="MANUAL", exposure=-8)]).status_code == 200
        assert [list(sets) for sets in control_sets(app, camera_id, count)] == [["exposure"]]
        assert app.group.configs[camera_id].exposure_mode == "CAMERA"


def test_t_req_254_the_counts_for_the_rate_text_of_a_preview(monkeypatch):
    """T-REQ-254, specs/preview.md 6.3: `capture_counts` gives the rate that the camera must keep only while the camera
    is ready, or ready and slow; `dropped_count` is its first value; a camera that is not in the group has no count."""
    with capture_app(monkeypatch, [FakeScript(hold_opens=(1,))]) as app:
        camera_id = app.factory.camera_ids[0]
        app.detect()
        apply = threading.Thread(target=lambda: app.apply([app.config(camera_id)]), daemon=True)
        apply.start()
        app.wait(lambda: app.manager.camera_groups and app.state(camera_id) == "starting" and camera_id in app.factory.sources,
                 "the camera opens")
        assert app.group.capture_counts(camera_id)[1:] == (None, None)
        app.factory.sources[camera_id].release()
        apply.join(30)
        app.wait_state(camera_id, "ready")
        dropped, in_take, rate = app.group.capture_counts(camera_id)
        assert (in_take, rate) == (None, 30.0) and app.group.dropped_count(camera_id) >= dropped
        assert app.group.capture_counts("none") == (0, None, None) and app.group.dropped_count("none") == 0

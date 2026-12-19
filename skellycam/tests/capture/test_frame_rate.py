"""Part 2 of specs/camera-requests.md (the frame rate): the tests T-REQ of 2.4 to 2.7 with the fake sources (2.10).

Each test runs THREAD workers with the virtual clock of `capture_session`. The fixture `no_camera_auto_exposure`
of `conftest.py` is the spy of T-REQ-15 here too.
"""

import asyncio
import queue
import threading
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.camera_loop import CameraLoop
from skellycam.core.camera.config.image_rotation_types import RotationTypes
from skellycam.core.camera_group.camera_group import CameraGroup
from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript
from skellycam.tests.capture.test_camera_requests import (
    MODEL,
    auto,
    bare_loop,
    group_state,
    press,
    run_of_states,
    wait_run_end,
)

MODES = ((1280, 720, 30, 1, "MJPG"), (1280, 720, 60, 1, "MJPG"))
SLOW = 29.66  # the Kiyo Pro in its 60 fps mode (2.4); not slow at 30 fps, where the limit is 29.1
REQUEST_RUNS = "Another change of the cameras runs now. Send the request again when the cameras are ready."


def opens(app, camera_id):
    return app.factory.logs[camera_id].opens.value


def rate(app, camera_id):
    mode = app.status(camera_id)["mode"]
    return mode["fps_num"] / mode["fps_den"]


def released(app, camera_ids):
    """End the hold of `hold_first_change` of the current open of each camera: each open has a new fake source."""
    for camera_id in camera_ids:
        app.factory.sources[camera_id].release()
    return True


def wait_ready_at(app, camera_ids, fps):
    for camera_id in camera_ids:
        app.wait(lambda: released(app, camera_ids) and app.state(camera_id) == "ready" and rate(app, camera_id) == fps,
                 f"camera {camera_id} ready at {fps} fps")


def test_t_req_30_each_camera_keeps_60(monkeypatch):
    """T-REQ-30, 2.3, 2.4: three fakes `ready` at 30 in `MANUAL -7` deliver 60 in their 60 mode; apply 60. Each camera
    reopens one time; the group rate is 60; each is `ready`."""
    with capture_app(monkeypatch, [FakeScript(modes=MODES) for _ in range(3)]) as app:
        ready_app_steps(app)
        ids = app.factory.camera_ids
        response = app.apply_all(framerate=60.0)
        assert not response.json()["camera_failures"], response.text
        wait_ready_at(app, ids, 60)
        assert [opens(app, camera_id) for camera_id in ids] == [2, 2, 2]


def test_t_req_31_a_slow_camera_in_manual_fails_and_the_others_run_at_60(monkeypatch):
    """T-REQ-31, 2.4 [ADR-2GYZ]: one of three fakes delivers 29.66 fps in its 60 mode; apply 60. That camera is `failed`,
    `rate-low`, with the two rates; the two others are `ready` at 60 after one reopen. No camera opens at 30."""
    scripts = [FakeScript(modes=MODES), FakeScript(modes=MODES), FakeScript(modes=MODES, rate=SLOW)]
    with capture_app(monkeypatch, scripts) as app:
        ready_app_steps(app)
        ids, slow = app.factory.camera_ids, app.factory.camera_ids[2]
        body = app.apply_all(framerate=60.0).json()
        failure = body["camera_failures"].pop(slow)
        assert body["camera_failures"] == {} and all(c["framerate"] == 60.0 for c in body["camera_configs"].values()), body
        assert (failure["stage"], failure["code"], failure["declared_fps"]) == ("rate check", "rate-low", 60.0), failure
        assert failure["measured_fps"] == pytest.approx(SLOW, abs=0.1)
        wait_ready_at(app, ids[:2], 60)
        app.wait_clock(3.0)
        assert app.state(slow) == "failed" and [opens(app, camera_id) for camera_id in ids] == [2, 2, 2]


@pytest.mark.parametrize("case", ["no value keeps 60", "the check after the search"])
def test_t_req_32_a_slow_camera_in_auto_fails_and_the_others_run_at_60(monkeypatch, case):
    """T-REQ-32, 2.4 [ADR-2GYZ]: three fakes `ready` at 30 in `AUTO`; apply 60. One delivers 29.66 fps at each value, or
    keeps 60 at -7 in its search and delivers 29.66 in its opening check. It is `failed`, `rate-low`, and never
    `too_slow`; the others are `ready` at 60; no camera opens at 30."""
    others = tuple((value, SLOW) for value in range(-12, -5) if value != -7)
    slow_script = (dict(rate=SLOW) if case == "no value keeps 60" else
                   dict(rate_by_exposure=others, rate_after_change=(60.0,) * 7 + (SLOW,)))
    scripts = [FakeScript(modes=MODES, brightness=MODEL) for _ in range(2)] + [
        FakeScript(modes=MODES, brightness=MODEL, **slow_script)]
    with capture_app(monkeypatch, scripts, track=True) as app:
        ids, slow = app.factory.camera_ids, app.factory.camera_ids[2]
        app.detect()
        assert app.apply([auto(app, camera_id) for camera_id in ids]).status_code == 200
        wait_ready_at(app, ids, 30)
        response = app.apply([auto(app, camera_id, framerate=60.0) for camera_id in ids])
        assert response.status_code == 200, response.text
        app.wait_state(slow, "failed")
        wait_ready_at(app, ids[:2], 60)
        assert app.status(slow)["failure"]["code"] == "rate-low" and "too_slow" not in run_of_states(app, slow)
        assert [opens(app, camera_id) for camera_id in ids] == [2, 2, 2]


def test_t_req_86_a_camera_with_no_mode_at_the_rate_fails(monkeypatch):
    """T-REQ-86, 2.4 [ADR-2GYZ]: the detection lists 60 fps, but the source has 30 fps only; connect at 60. The apply
    answers 200; the camera is `failed`, `no-mode`, and never opens at 30."""
    script = FakeScript(modes=((1280, 720, 30, 1, "MJPG"),), detected_modes=MODES)
    with capture_app(monkeypatch, [script]) as app:
        camera_id = app.factory.camera_ids[0]
        app.detect()
        response = app.apply([app.config(camera_id, framerate=60.0)])
        assert response.status_code == 200, response.text
        failure = response.json()["camera_failures"][camera_id]
        assert (failure["stage"], failure["code"]) == ("set mode", "no-mode"), failure
        app.wait_state(camera_id, "failed")
        app.wait(lambda: app.worker(camera_id).worker.exitcode is not None, "the camera ended")
        assert opens(app, camera_id) == 1


def in_the_opening_check(monkeypatch, camera_id, change):
    """Call `change(loop)` on the loop thread of the camera, just after its opening check starts for the first time. The
    result lists each start of a check of that camera."""
    real, starts = CameraLoop._start_check, []

    def start(loop, after_ns):
        real(loop, after_ns)
        if loop.camera_id == camera_id:
            starts.append(loop.config.exposure)
            if len(starts) == 1:
                change(loop)

    monkeypatch.setattr(CameraLoop, "_start_check", start)
    return starts


def live(**changes):
    return lambda loop: loop._apply_change(loop.config.model_copy(update=changes))


def search_again(loop):
    loop.status.search_requested.value = True


SLOW_30 = 25.76
SEARCH_SETS = 9  # the 8 values at 30 fps and the set of the result
SLOW_AFTER_SEARCH = (30.0,) * 8 + (SLOW_30,) * 30  # good in the search, slow in the opening check


@pytest.mark.parametrize(("script", "change", "state", "checks"), [
    (dict(rate_by_exposure=((-9, SLOW_30),)), live(exposure_mode="MANUAL", exposure=-10), "ready", 2),
    (dict(rate_by_exposure=((-9, SLOW_30),)), live(exposure_mode="MANUAL", exposure=-9), "failed", 2),
    (dict(rate_after_change=SLOW_AFTER_SEARCH, live_set_faults=(None,) * SEARCH_SETS + ("error",)),
     live(exposure_mode="MANUAL", exposure=-10), "failed", 2),
    (dict(rate_after_change=SLOW_AFTER_SEARCH, raise_on_set=((-10, 2),)),
     live(exposure_mode="MANUAL", exposure=-10), "failed", 2),
    (dict(rate=SLOW_30), search_again, "failed", 2),
    (dict(rate=SLOW_30), live(rotation=RotationTypes.CLOCKWISE_90), "failed", 1),
    (dict(rate=SLOW_30), live(focus=60), "failed", 1),
    (dict(rate=31.5), live(rotation=RotationTypes.CLOCKWISE_90), "failed", 1),
], ids=["a value that keeps the rate", "a slow value", "a refused change", "a change that raises", "Search again",
        "rotation", "focus", "too fast"])
def test_t_req_258_a_change_in_the_opening_check(monkeypatch, script, change, state, checks):
    """T-REQ-258, 2.4 item 4 [ADR-2GYZ]: a change of the exposure in the opening check stops that check, and a new opening
    check starts after the change, also when the camera refused it. The camera is then `ready` or `failed`, and never
    `too_slow`. Rotation and focus do not stop the check. The camera beside it keeps its full rate."""
    script = {"brightness": MODEL, "control_ranges": (("focus", 0, 250, 5, 0, True),), **script}
    with capture_app(monkeypatch, [FakeScript(**script), FakeScript(brightness=MODEL)], track=True) as app:
        camera_id, good = app.factory.camera_ids
        starts = in_the_opening_check(monkeypatch, camera_id, change)
        app.detect()
        assert app.apply([auto(app, camera_id), auto(app, good)]).status_code == 200
        app.wait_state(camera_id, "ready", "failed", "too_slow")
        assert app.state(camera_id) == state, app.status(camera_id)
        assert "too_slow" not in run_of_states(app, camera_id) and len(starts) == checks, starts
        if state == "failed":
            assert app.status(camera_id)["failure"]["stage"] == "rate check"
        app.wait_state(good, "ready")
        wait_run_end(app, good, "ready")


def test_t_req_259_no_opening_check_runs_while_a_change_has_no_answer():
    """T-REQ-259, 2.4 item 4 [ADR-2GYZ]: two changes of the exposure go out in the opening check, and the second one goes
    out before the first answer. No check runs until the last answer; then one opening check starts. A refused change
    has no signal: its answer alone starts the check."""
    from skellycam.core.camera.config.camera_config import CameraConfig

    loop = bare_loop(CameraConfig(camera_id="a1b2", exposure_mode="AUTO", exposure=-7), state="checking")
    loop.source = SimpleNamespace(takes_focus_gain=False, searches=True, control_ranges=dict)
    loop.control = SimpleNamespace(requests=queue.Queue(), answered=0)
    for refused in (False, True):
        loop.opening_check = True
        loop._start_check(0)
        for value in (-8, -9):
            loop._apply_change(loop.config.model_copy(update=dict(exposure_mode="MANUAL", exposure=value)))
            loop._check_updates()
            assert loop.check is None and loop.opening_check and loop.status.state == "checking"
        first, second = (loop.control.requests.get_nowait()[0] for _ in range(2))
        loop.signals.put(("check", 1, first))
        loop.control.answered += 1
        loop._check_updates()
        assert loop.check is None, "a later change has no answer"
        if not refused:
            loop.signals.put(("check", 2, second))
        loop.control.answered += 1
        loop._check_updates()
        assert loop.check is not None and loop.opening_check
        assert loop.check["after"] > 10, "the check counts only frames after the last answer"
        assert loop.config.exposure == (-8 if refused else -9)
        loop.check, loop.config = None, loop.config.model_copy(update=dict(exposure_mode="AUTO", exposure=-7))


def opening_loop(**config):
    """A `CameraLoop` in its opening check, with a control thread that does not answer."""
    from skellycam.core.camera.config.camera_config import CameraConfig

    loop = bare_loop(CameraConfig(camera_id="a1b2", **config), state="checking")
    loop.source = SimpleNamespace(takes_focus_gain=False, searches=True, control_ranges=dict)
    loop.control = SimpleNamespace(requests=queue.Queue(), answered=0)
    loop.opening_check, loop.started = True, True
    loop._start_check(0)
    return loop


def request(loop, **changes):
    loop.update_sub.put(SimpleNamespace(requested_configs={"a1b2": loop.config.model_copy(update=changes)}))


@pytest.mark.parametrize("waits", ["a request", "Search again"])
def test_t_req_259_a_request_that_waits_comes_before_the_verdict(waits):
    """T-REQ-259, 2.4 item 4 [ADR-2GYZ]: the opening check decides in the pass in which a request of the user comes. The
    camera does not fail: the request runs first, and a new opening check follows."""
    loop = opening_loop(exposure_mode="MANUAL", exposure=-7)
    if waits == "a request":
        request(loop, exposure=-8)
    else:
        loop.status.search_requested.value = True
    loop.check = dict(after=0, first=0, start=(15, 0), deadline=10**12)
    loop._feed_check(74, 4 * 10**9)  # 59 frames in 4 s: too slow
    assert loop.opening_check and loop.status.state == "checking" and not loop.failed
    loop._check_updates()
    assert loop.search is not None if waits == "Search again" else loop.control.requests.qsize() == 1


def test_t_req_259_a_request_is_compared_with_the_answer_before_it():
    """T-REQ-259: the answer of -8 waits for the loop when the next request gives -7 back. The loop reads the answer
    first, so it sends the set of -7. Prevents: a camera that stays at -8 while the config says -7."""
    loop = opening_loop(exposure_mode="MANUAL", exposure=-7)
    request(loop, exposure=-8)
    loop._check_updates()
    answer = loop.control.requests.get_nowait()[0]
    back = loop.config
    loop.signals.put(("check", 1, answer))
    loop.control.answered += 1
    loop.update_sub.put(SimpleNamespace(requested_configs={"a1b2": back}))
    loop._check_updates()
    assert loop.control.requests.get_nowait()[1]["exposure"].value == -7
    assert loop.check is None and loop.opening_check


def test_t_req_260_a_failed_search_keeps_no_longer_exposure_than_the_rate_takes():
    """T-REQ-260, 2.4 [ADR-2GYZ]: the camera's own auto exposure held -5 at 60 fps; then the user picks "Auto" and the search
    fails. The value that goes back is -6."""
    loop = opening_loop(exposure_mode="CAMERA", exposure=-5)
    loop.reference_rate = 60.0
    loop._start_search()
    assert loop.search_before["exposure"] == -6


@pytest.mark.parametrize("closing", ["failed", "closed by the main process"])
def test_a_closing_camera_never_goes_back_into_the_gate(closing):
    """1.8c item 2: the loop thread sets no state of the gate on a camera that failed or that the main process closes."""
    loop = opening_loop()
    loop.status.set_state("dead")
    if closing == "failed":
        loop.failed = True
    else:
        loop.status.should_close.value = True
    loop._start_check(0)
    loop._end_check(30.0, True)
    loop._start_search()
    assert loop.status.state == "dead"


def test_t_req_260_the_exposure_limit_of_the_rate(monkeypatch):
    """T-REQ-260, 2.4 and 1.1 [ADR-2GYZ]: at 60 fps the search ends at -6, and a camera in `AUTO` that held -5 opens at
    -6. `MANUAL -5` at 60 becomes -6 with `exposure_clamped`, and -6 stays at 30 fps."""
    with capture_app(monkeypatch, [FakeScript(modes=MODES, brightness=MODEL)]) as app:
        camera_id = app.factory.camera_ids[0]
        app.detect()
        assert app.apply([auto(app, camera_id, framerate=60.0, exposure=-5)]).status_code == 200
        app.wait_state(camera_id, "ready")
        sets = [detail["exposure"].value for name, _, detail in app.factory.logs[camera_id].events
                if name == "set_controls" and "exposure" in detail]
        assert sets[0] == -6 and max(sets) == -6, sets
        assert [trial["value"] for trial in app.status(camera_id)["exposure_search"]["trials"]] == list(range(-12, -5))
        response = app.apply([app.config(camera_id, framerate=60.0, exposure=-5)])
        items = [item for item in response.json()["warnings"] if item["kind"] == "exposure_clamped"]
        assert [(item["asked"], item["value"]) for item in items] == [(-5, -6)], response.text
        app.wait_state(camera_id, "ready")
        assert group_state(app)["configs"][camera_id]["exposure"] == -6


def test_t_req_261_a_group_of_59_94_and_60(monkeypatch):
    """T-REQ-261, 2.6 [ADR-2GYZ]: one camera has 59.94 and one has 60; apply 60 for both. Each runs its true rate, with the
    warning `mixed_rate`. The same request again, and a change of the exposure, open no camera again."""
    scripts = [FakeScript(modes=((1280, 720, 60000, 1001, "MJPG"),)), FakeScript(modes=MODES)]
    with capture_app(monkeypatch, scripts) as app:
        ids = app.factory.camera_ids
        app.detect()
        response = app.apply_all(framerate=60.0)
        assert response.status_code == 200 and not response.json()["camera_failures"], response.text
        assert "mixed_rate" in [item["kind"] for item in response.json()["warnings"]]
        wait_ready_at(app, ids[:1], 60000 / 1001)
        wait_ready_at(app, ids[1:], 60)
        for changes in (dict(), dict(exposure=-8)):
            assert app.apply_all(framerate=60.0, **changes).status_code == 200
            app.wait_state(ids[0], "ready")
            app.wait_state(ids[1], "ready")
        assert [opens(app, camera_id) for camera_id in ids] == [1, 1]


def test_t_req_33_a_failure_at_the_open_leaves_the_others_at_60(monkeypatch):
    """T-REQ-33, 2.4: one of three fakes is in use at the reopen. That camera is `failed`, stage `open`;
    the two others run at 60."""
    scripts = [FakeScript(modes=MODES), FakeScript(modes=MODES), FakeScript(modes=MODES, fail_opens=(2,))]
    with capture_app(monkeypatch, scripts) as app:
        ready_app_steps(app)
        ids, failing = app.factory.camera_ids, app.factory.camera_ids[2]
        response = app.apply_all(framerate=60.0)
        assert response.json()["camera_failures"][failing]["stage"] == "open", response.text
        wait_ready_at(app, ids[:2], 60)
        assert app.state(failing) == "failed"


def test_t_req_36_no_rate_change_during_a_take(monkeypatch, tmp_path):
    """T-REQ-36, 2.7 [F4, D36]: a recording runs at 30; apply 60. 409; nothing reopens."""
    with capture_app(monkeypatch, [FakeScript(modes=MODES) for _ in range(2)]) as app:
        ready_app_steps(app)
        ids = app.factory.camera_ids
        assert app.record_start(tmp_path).status_code == 200
        refused = app.apply([app.config(camera_id, framerate=60.0) for camera_id in ids])
        assert refused.status_code == 409, refused.text
        assert [opens(app, camera_id) for camera_id in ids] == [1, 1]
        assert app.record_stop().status_code == 200


def test_t_req_37_no_rate_change_while_a_camera_adjusts(monkeypatch):
    """T-REQ-37, 2.7 [agent 45]: a camera is `adjusting`; apply 60. 409; the detail names the camera and
    `adjusting`."""
    with capture_app(monkeypatch, [FakeScript(modes=MODES, brightness=MODEL, hold_first_change=True)]) as app:
        camera_id = app.factory.camera_ids[0]
        app.detect()
        assert app.apply([auto(app, camera_id)]).status_code == 200
        assert app.state(camera_id) == "adjusting"
        refused = app.apply([auto(app, camera_id, framerate=60.0)])
        assert refused.status_code == 409 and f"camera {camera_id} is adjusting" in refused.text, refused.text
        app.factory.sources[camera_id].release()
        app.wait_state(camera_id, "ready")
        assert opens(app, camera_id) == 1


def test_t_req_41_auto_searches_at_60_before_its_check(monkeypatch):
    """T-REQ-41, 2.3 [G1, H1]: a fake in `AUTO` held at -7 found at 30 delivers 60 at -7 and 30 at each other value;
    apply 60. The apply answers with the camera `adjusting` at 60; the search gives -7, found at 60; the check passes;
    the camera is `ready` at 60."""
    others = tuple((value, 30.0) for value in range(-12, -4) if value != -7)
    script = FakeScript(modes=MODES, brightness=MODEL, rate_by_exposure=others + ((-7, 60.0),), hold_first_change=True)
    with capture_app(monkeypatch, [script]) as app:
        camera_id = app.factory.camera_ids[0]
        app.detect()
        assert app.apply([auto(app, camera_id, exposure=-7, exposure_found_at_fps=30.0)]).status_code == 200
        wait_ready_at(app, [camera_id], 30)
        response = app.apply([auto(app, camera_id, framerate=60.0)])
        assert response.status_code == 200 and app.state(camera_id) == "adjusting", response.text
        assert response.json()["camera_configs"][camera_id]["framerate"] == 60.0
        wait_ready_at(app, [camera_id], 60)
        held = group_state(app)["configs"][camera_id]
        assert (held["exposure"], held["exposure_found_at_fps"]) == (-7, 60.0)


def test_t_req_96_two_requests_with_no_group_make_one_group(monkeypatch):
    """T-REQ-96, 2.4a item 7 [Z7F3]: two apply requests come while no camera group exists, and the detection of the
    first one is slow. The second gets 409 with the reason of 2.4a (the flag `creating` of the manager); the first
    makes the one group. A third request after the refusal still gets 409: the refusal does not clear the flag of the
    request that runs (windows-capture.md 7.6 item 19)."""
    from skellycam.core.camera_group import camera_group_manager as manager_module

    started, go_on, calls = threading.Event(), threading.Event(), []
    detect = manager_module.detect_available_cameras

    def slow_first(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            started.set()
            go_on.wait(30)
        return detect(*args, **kwargs)

    with capture_app(monkeypatch, [FakeScript(modes=MODES)]) as app:
        monkeypatch.setattr(manager_module, "detect_available_cameras", slow_first)
        camera_id = app.factory.camera_ids[0]
        first = {}
        thread = threading.Thread(target=lambda: first.setdefault("response", app.apply([app.config(camera_id)])))
        thread.start()
        try:
            app.wait(started.is_set, "the first request detects")
            second = app.apply([app.config(camera_id)])
            third = app.apply([app.config(camera_id)])
        finally:
            go_on.set()
            thread.join(60)
        assert second.status_code == 409 and REQUEST_RUNS in second.text, second.text
        assert third.status_code == 409 and REQUEST_RUNS in third.text, third.text
        assert first["response"].status_code == 200, first["response"].text
        assert len(app.manager.camera_groups) == 1
        app.wait_state(camera_id, "ready")


def test_a_close_all_during_the_detection_of_a_creating_request_ends_it(monkeypatch):
    """2.4a item 7 [Z7F3] (review finding 7): a close of all groups while a request that makes the group still
    detects. The close ends that change: the request gets 409, and no group is made after the close."""
    from skellycam.core.camera_group import camera_group_manager as manager_module

    started, go_on = threading.Event(), threading.Event()
    detect = manager_module.detect_available_cameras

    def slow(*args, **kwargs):
        started.set()
        go_on.wait(30)
        return detect(*args, **kwargs)

    with capture_app(monkeypatch, [FakeScript(modes=MODES)]) as app:
        monkeypatch.setattr(manager_module, "detect_available_cameras", slow)
        camera_id = app.factory.camera_ids[0]
        out = {}
        thread = threading.Thread(target=lambda: out.setdefault("response", app.apply([app.config(camera_id)])))
        thread.start()
        try:
            app.wait(started.is_set, "the request detects")
            assert app.client.delete("/skellycam/camera/group/close/all").status_code == 200
        finally:
            go_on.set()
            thread.join(60)
        assert out["response"].status_code == 409, out["response"].text
        assert app.manager.camera_groups == {} and not app.manager.creating


def test_t_req_96_no_second_change_while_a_request_runs(monkeypatch):
    """T-REQ-96, 2.4a item 7: the apply of a request at 60 waits after it returned During the wait, a
    request at 30 with -9, the button and "Search again" get 409 with the reason of 2.4a. Then the first request
    ends: both cameras run at 60 with -7."""
    held_now, user_done = threading.Event(), threading.Event()
    apply = CameraGroup.apply

    async def held(group, requested, retry=()):
        result = await apply(group, requested, retry)
        if any(abs(config.framerate - 60) <= 0.5 for config in requested.values()):
            held_now.set()
            while not user_done.is_set():
                await asyncio.sleep(0.01)
        return result

    monkeypatch.setattr(CameraGroup, "apply", held)
    with capture_app(monkeypatch, [FakeScript(modes=MODES), FakeScript(modes=MODES)]) as app:
        ready_app_steps(app)
        a, b = app.factory.camera_ids
        first = {}
        thread = threading.Thread(target=lambda: first.setdefault("response", app.apply_all(framerate=60.0)))
        thread.start()
        try:
            app.wait(held_now.is_set, "the apply at 60 returned")
            refused = [app.apply([app.config(camera_id, exposure=-9) for camera_id in (a, b)]), press(app), press(app, [a])]
        finally:
            user_done.set()
            thread.join(60)
        assert [response.status_code for response in refused] == [409, 409, 409], [r.text for r in refused]
        assert all(REQUEST_RUNS in response.text for response in refused), [r.text for r in refused]
        assert first["response"].json()["camera_failures"] == {}
        wait_ready_at(app, [a, b], 60)
        configs = group_state(app)["configs"]
        assert [configs[camera_id]["exposure"] for camera_id in (a, b)] == [-7, -7]


def test_t_req_97_no_request_for_a_failed_camera_while_the_others_start(monkeypatch):
    """T-REQ-97, 2.4a item 7: the reopen of A at 60 waits in its open, so B fails at 60 while A is `starting`. A request
    for B alone at 30 with -9 gets 409. After the release of A, the first request ends: A is `ready` at 60, and B
    stays `failed`."""
    scripts = [FakeScript(modes=MODES, hold_opens=(2,)), FakeScript(modes=MODES, rate=SLOW)]
    with capture_app(monkeypatch, scripts) as app:
        ready_app_steps(app)
        a, b = app.factory.camera_ids
        first = {}
        thread = threading.Thread(target=lambda: first.setdefault("response", app.apply_all(framerate=60.0)))
        thread.start()
        try:
            app.wait(lambda: app.state(b) == "failed" and app.state(a) == "starting", "B failed at 60 while A starts")
            refused = app.apply([app.config(b, framerate=30.0, exposure=-9)])
        finally:
            app.factory.sources[a].release()
            thread.join(60)
        assert refused.status_code == 409 and REQUEST_RUNS in refused.text, refused.text
        assert first["response"].status_code == 200, first["response"].text
        wait_ready_at(app, [a], 60)
        assert app.state(b) == "failed" and opens(app, b) == 2

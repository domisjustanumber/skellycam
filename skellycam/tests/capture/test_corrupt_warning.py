"""T-CAP-351 and T-CAP-352: the warning `corrupt_images` of a camera (specs/camera-requests.md 1.5): when it comes, how long
it stays, and the answer of a record start. The loop runs on a virtual clock, with the source of `corrupt_camera.py`."""

import pytest

from skellycam.core.camera.capture.corrupt import CorruptImages, CorruptText
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.corrupt_camera import corrupt_loop
from skellycam.tests.capture.fake_source import FakeScript
from skellycam.tests.capture_timings.loop_harness import end_take, start_take

MS = 1_000_000
TEXT = ("The USB connection is corrupting this camera's images. Plug it straight into the computer, or try another cable, "
        "port or hub.")
OTHER = dict(kind="add_light", camera_ids=["a1b2"], control="exposure", text="Add light")


def item(camera_id="a1b2"):
    return dict(kind="corrupt_images", camera_ids=[camera_id], text=TEXT)


# ----- the condition -----

def images(corrupt, until_ms, good_every_ms=33):
    """The images of a camera up to `until_ms`. `corrupt`: {the arrival in ms: the error flag}."""
    of_camera = CorruptImages()
    arrivals = [(at, False, False) for at in range(0, until_ms, good_every_ms)] if good_every_ms else []
    for at, bad, flagged in sorted(arrivals + [(at, True, flagged) for at, flagged in corrupt.items()]):
        of_camera.add_image(at * MS, bad, flagged)
    return of_camera


@pytest.mark.parametrize("corrupt, now_ms, warns", [
    ({5000: True}, 5100, False),  # one image: also a camera with a good cable has it when another camera stops
    ({5000: True, 5008: True}, 5100, False),  # one event
    ({5000: True, 5499: True}, 5600, False),
    ({5000: True, 5500: True}, 5600, True),
    ({5000: False, 5500: False}, 5600, True),  # no flag of the driver, and most images are good
    ({5000: True, 14_900: True}, 14_950, True),
    ({5000: True, 15_100: True}, 15_150, False),
])
def test_t_cap_351_two_corrupt_images_within_10_s_give_the_warning(corrupt, now_ms, warns):
    assert images(corrupt, now_ms).warns(now_ms * MS, warned=False) is warns


@pytest.mark.parametrize("after_ms, warns", [(9900, True), (10_001, False)])
def test_t_cap_351_the_warning_stays_until_10_s_have_no_corrupt_image(after_ms, warns):
    """The first of the two images leaves the 10 s before the second one. The warning does not go off and on with it."""
    of_camera = images({1000: True, 6000: True}, 6000 + after_ms)
    assert of_camera.warns((6000 + after_ms) * MS, warned=True) is warns


@pytest.mark.parametrize("flagged, warns", [(False, False), (True, True)])
@pytest.mark.parametrize("warned", [False, True])
def test_t_cap_351_a_camera_whose_images_all_fail_the_marks(flagged, warns, warned):
    """With no flag of the driver, the camera has its own form of JPEG, and no USB text comes. With the flag, it comes."""
    of_camera = images({at: flagged for at in range(0, 5000, 33)}, 5000, good_every_ms=None)
    assert of_camera.warns(5000 * MS, warned) is warns


@pytest.mark.parametrize("good_every_ms, warns", [(100, False), (50, False), (49, True)])
def test_t_cap_351_images_with_no_flag_need_more_than_half_good_images(good_every_ms, warns):
    of_camera = images({at: False for at in range(10, 5000, 50)}, 5000, good_every_ms)
    assert of_camera.warns(5000 * MS, warned=False) is warns


# ----- the loop -----

def shown(loop):
    return loop.status.serialize()["warnings"]


def run_until(loop, source, image):
    while source.frames <= image:
        loop._pass()


def test_t_cap_351_the_warning_comes_and_goes(monkeypatch, caplog):
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "split" if n in (30, 60) else None)
    loop.status.set_warning_items([OTHER], "camera_warnings")
    changes, was = [], []
    while source.frames < 600:
        loop._pass()
        now = [entry for entry in shown(loop) if entry != OTHER]
        assert OTHER in shown(loop)
        if now != was:
            changes.append((source.clock.now(), now))
            was = now
    assert [found for _, found in changes] == [[item()], []]
    on, off = (at - source.arrivals[60] for at, _ in changes)
    assert 0 <= on <= 1.1e9 and 10e9 < off <= 11.1e9, (on, off)
    assert [record.getMessage() for record in caplog.records if TEXT in record.getMessage()] == [f"Camera a1b2: {TEXT}"]


def warned_loop(monkeypatch, state="ready"):
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "flagged" if n in (30, 60) else None, state=state)
    loop.status.set_warning_items([OTHER], "camera_warnings")
    run_until(loop, source, 100)
    assert shown(loop) == [OTHER, item()]
    return loop, source


def test_t_cap_351_the_warning_comes_during_a_recording(monkeypatch, tmp_path):
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "flagged" if n in (60, 90) else None)
    run_until(loop, source, 30)
    start_take(loop, tmp_path)
    run_until(loop, source, 130)
    during, writer = shown(loop), loop.take.writer
    end_take(loop)  # before the checks: a writer that runs on holds the end of the test run
    assert during == [item()] and writer is not None


def test_t_cap_351_the_warning_goes_away_in_a_pause(monkeypatch):
    loop, source = warned_loop(monkeypatch)
    loop.status.should_pause.value = True
    for _ in range(11):
        source.clock.advance(10**9)
        loop._pass()
    assert loop.status.is_paused.value and shown(loop) == [OTHER]


def test_t_cap_351_a_new_open_clears_the_warning(monkeypatch):
    loop, source = warned_loop(monkeypatch)
    source.fault = lambda n: None
    loop._start_up()
    assert shown(loop) == [OTHER] and loop.corrupt_shown is CorruptText.NONE
    run_until(loop, source, 200)
    assert shown(loop) == [OTHER]


def test_t_cap_351_apply_again_clears_a_kept_warning_also_when_the_open_fails(monkeypatch):
    """A new camera process gets the items of the process before it (`KEPT_ARRAYS`)."""
    loop, source = corrupt_loop(monkeypatch, 30, 30)
    loop.status.set_warning_items([item(), OTHER], "camera_warnings")

    def refused(request):
        raise CaptureFailure("open", "in use by another program", code="in-use")

    source.open = refused
    with pytest.raises(CaptureFailure):
        loop._start_up()
    assert shown(loop) == [OTHER]


def test_t_cap_351_a_failure_clears_the_warning(monkeypatch):
    loop, _ = warned_loop(monkeypatch)
    loop._fail(CaptureFailure("streaming", "device removed", code="device-removed"))
    assert loop.status.state == "dead" and shown(loop) == [OTHER]


def test_t_cap_351_a_failure_of_the_control_thread_while_the_warning_comes(monkeypatch):
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "flagged" if n in (30, 60) else None)
    replace = loop._replace_warnings

    def fail_first(kinds, items, controls=None):
        if items and not loop.failed:
            loop._fail(CaptureFailure("streaming", "a control call hung", code="control-failed"))
        replace(kinds, items, controls)

    monkeypatch.setattr(loop, "_replace_warnings", fail_first)
    run_until(loop, source, 100)
    assert loop.failed and shown(loop) == []


def test_t_cap_351_a_source_that_cannot_tell_gives_no_warning(monkeypatch):
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "flagged")
    source.corrupt_images = None
    run_until(loop, source, 100)
    assert shown(loop) == []


# ----- the answer of a record start -----

def test_t_cap_352_a_record_start_is_not_refused_and_names_the_warning(monkeypatch, tmp_path, caplog):
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        ready_app_steps(app)
        first, second = app.factory.camera_ids
        statuses = app.group.cameras.orchestrator.camera_statuses
        statuses[second].set_warning_items([dict(OTHER, camera_ids=[second]), item(second)], "camera_warnings")
        started = app.record_start(tmp_path)
        assert started.status_code == 200, started.text
        assert started.json() == {"started": True, "warnings": [item(second)]}
        assert app.status(second)["warnings"].count(item(second)) == 1, "one item in the live state, not two"
        assert app.record_stop().status_code == 200
        assert item(second) in app.status(second)["warnings"], "a stop does not clear it"
    assert any(f"Camera {second} sends corrupt images" in record.getMessage() for record in caplog.records)

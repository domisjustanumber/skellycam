"""T-REC-61: the corrupt images of each camera in the stop answer (specs/recorder.md 8.2)."""

from types import SimpleNamespace

from skellycam.core.take_recorder.sidecar import GAP, MISSING, Row
from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript
from skellycam.tests.take_recorder.rec_api import rec_module
from skellycam.tests.take_recorder.test_connection import end_by_a_stall, live_state


def rows(*kinds):
    """The rows of one camera: "good", "gap" (after a dropped frame), "corrupt" (it keeps its number and times) or "dead"."""
    out = []
    for k, kind in enumerate(kinds):
        dead = kind == "dead"
        flags = {"good": 0, "gap": GAP, "corrupt": MISSING, "dead": MISSING}[kind]
        out.append(Row(k, None if dead else 100 + k, None if dead else k * 33_333_333, None, flags, 0, 0))
    return out


def camera(camera_id, sees_corrupt=True, behind_hub=False):
    return SimpleNamespace(camera_id=camera_id, sees_corrupt=sees_corrupt, behind_hub=behind_hub)


def test_t_rec_61_the_count_is_the_missing_rows_with_a_source_frame_number():
    count = rec_module("stop_stats").corrupt_images
    cameras = [camera("a", behind_hub=True), camera("b"), camera("c"), camera("d", sees_corrupt=False), camera("e")]
    of_cameras = [rows("good", "corrupt", "gap", "corrupt"), rows("good", "corrupt", "dead", "dead"),
                  rows("good", "good", "good", "gap"), rows("good", "good", "good", "good"), None]
    assert count(cameras, of_cameras) == [
        {"camera_id": "a", "count": 2, "behind_hub": True}, {"camera_id": "b", "count": 1, "behind_hub": False},
        {"camera_id": "c", "count": 0, "behind_hub": False}, {"camera_id": "d", "count": None, "behind_hub": False},
        {"camera_id": "e", "count": None, "behind_hub": False}]


def test_t_rec_61_a_source_that_cannot_tell_gives_null_over_http(monkeypatch, tmp_path):
    """The fake source has `corrupt_images` None, as the OpenCV source. The order is the order of the take."""
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        ready_app_steps(app)
        assert app.record_start(tmp_path).status_code == 200
        summary = app.record_stop().json()[0]
    assert summary["corrupt_images"] == [{"camera_id": camera_id, "count": None, "behind_hub": False} for camera_id in app.factory.camera_ids]


def test_t_rec_61_the_kept_summary_of_an_error_end_has_the_field(monkeypatch, tmp_path):
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        app.directory = tmp_path
        end_by_a_stall(monkeypatch, app)
        expected = [{"camera_id": camera_id, "count": None, "behind_hub": False} for camera_id in app.factory.camera_ids]
        assert live_state(app)["ended_take_summary"]["summary"]["corrupt_images"] == expected
        assert app.record_stop().json()[0]["corrupt_images"] == expected

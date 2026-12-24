"""T-REC-61 and T-REC-62: the corrupt images of each camera in the stop answer (specs/recorder.md 8.2)."""

from types import SimpleNamespace

from skellycam.core.camera.capture import camera_loop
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


def camera(camera_id, sees_corrupt=True, behind_hub=False, hub=0, rate=(30, 1)):
    return SimpleNamespace(camera_id=camera_id, sees_corrupt=sees_corrupt, behind_hub=behind_hub, hub=hub,
                           nominal_rate=rate)


def test_t_rec_61_the_count_is_the_missing_rows_with_a_source_frame_number():
    count = rec_module("stop_stats").corrupt_images
    cameras = [camera("a", behind_hub=True), camera("b"), camera("c"), camera("d", sees_corrupt=False), camera("e")]
    of_cameras = [rows("good", "corrupt", "gap", "corrupt"), rows("good", "corrupt", "dead", "dead"),
                  rows("good", "good", "good", "gap"), rows("good", "good", "good", "good"), None]
    assert count(cameras, of_cameras) == [
        {"camera_id": "a", "count": 2, "behind_hub": True, "all_cameras": 0, "hub_cameras": 0},
        {"camera_id": "b", "count": 1, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0},
        {"camera_id": "c", "count": 0, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0},
        {"camera_id": "d", "count": None, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0},
        {"camera_id": "e", "count": None, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0}]


def take(corrupt, count=1800, last=None):
    """The rows of one camera at 30 fps, with the corrupt rows `corrupt`. From row `last` on, the camera is dead."""
    return rows(*("dead" if last is not None and k >= last else "corrupt" if k in corrupt else "good" for k in range(count)))


def all_cameras(*of_cameras, cameras=None, key="all_cameras"):
    cameras = cameras or [camera(name) for name in "abcd"[:len(of_cameras)]]
    return [found[key] for found in rec_module("stop_stats").corrupt_images(cameras, list(of_cameras))]


def test_t_rec_62_the_images_that_all_cameras_have_at_the_same_moment():
    """One moment is enough for the report. The count of each camera stays."""
    count = rec_module("stop_stats").corrupt_images
    assert count([camera("a"), camera("b", behind_hub=True, hub=1)], [take({300, 900}), take({300})]) == [
        {"camera_id": "a", "count": 2, "behind_hub": False, "all_cameras": 1, "hub_cameras": 0},
        {"camera_id": "b", "count": 1, "behind_hub": True, "all_cameras": 1, "hub_cameras": 0}]
    assert all_cameras(take({300}), take({301})) == [1, 1], "33 ms apart, and the window is 43 ms"
    assert all_cameras(take({300}), take({302})) == [0, 0]
    assert all_cameras(take({300}), take({300}), take({})) == [0, 0, 0]
    assert all_cameras(take({300})) == [0]


def test_t_rec_62_the_window_uses_the_longest_period_of_the_take():
    at = {300}
    fast = [camera("a", rate=(120, 1)), camera("b", rate=(120, 1))]
    mixed = [camera("a", rate=(120, 1)), camera("b", rate=(30000, 1001))]
    assert all_cameras(take(at), take({301}), cameras=fast) == [0, 0], "33 ms apart, and the window is 18 ms"
    assert all_cameras(take(at), take({301}), cameras=mixed) == [1, 1]


def test_t_rec_62_no_shared_image_when_a_camera_reaches_the_threshold_alone_at_any_time():
    assert all_cameras(take({300, 1200, 1230}), take({300})) == [0, 0], "one moment beside a bad cable can be chance"
    assert all_cameras(take({300, 330, 1200, 1230}), take({300, 330})) == [0, 2], "two moments (Q114)"
    assert all_cameras(take({300, 1200, 1230}), take({300}), take({300})) == [0, 1, 1], "two cameras that match each other"
    assert all_cameras(take({300, 330}), take({300})) == [1, 1], "one of its own does not reach it"
    assert all_cameras(take({300, 1200, 1210}), take({300})) == [1, 1], "the two of its own are 0.3 s apart: one event"


def test_t_rec_62_a_camera_that_died_counts_for_10_s():
    assert all_cameras(take({500}), take({500}), take({}, last=300)) == [0, 0, 0]
    assert all_cameras(take({700}), take({700}), take({}, last=300)) == [1, 1, 0]


def test_t_rec_62_the_first_row_of_a_camera_that_starts_some_ms_later():
    """Two of four cameras have a corrupt first image. The first image of the two others comes 5 ms later."""
    later = [row._replace(arrival_ns=row.arrival_ns + 5_000_000) for row in take({})]
    assert all_cameras(take({0}), take({0}), later, later) == [0, 0, 0, 0]
    assert all_cameras(take({0}), take({0})) == [1, 1]


def test_t_rec_62_an_error_in_the_rule_keeps_the_counts(monkeypatch, caplog):
    def fails(looks):
        raise ValueError("a fault of the rule")

    monkeypatch.setattr(rec_module("stop_stats"), "shared_in_take", fails)
    found = rec_module("stop_stats").corrupt_images([camera("a"), camera("b")], [take({300, 900}), take({300})])
    assert [(each["count"], each["all_cameras"], each["hub_cameras"]) for each in found] == [(2, 0, 0), (1, 0, 0)]
    assert "at the same moment could not be found" in caplog.text


def test_t_rec_62_a_camera_that_proves_nothing_turns_the_rule_off():
    """A source that cannot tell, a CSV that cannot be read, a place that is not known, and a camera with half or more
    corrupt rows, which can have its own JPEG form."""
    good = [camera("a"), camera("b")]
    assert all_cameras(take({300}), take({300}), cameras=good) == [1, 1]
    assert all_cameras(take({300}), take({}), cameras=[camera("a"), camera("b", sees_corrupt=False)]) == [0, 0]
    assert all_cameras(take({300}), None, cameras=good) == [0, 0]
    assert all_cameras(take({300}), take({300}), cameras=[camera("a"), camera("b", hub=None)]) == [0, 0]
    assert all_cameras(take({300}), take(range(0, 1800, 2)), cameras=good) == [0, 0]
    assert all_cameras(take({5}, 10), take(range(10), 10), cameras=good) == [0, 0], "0.3 s, too short for faults of its own"


def test_t_rec_62_the_cameras_of_one_hub():
    on = [camera(name, behind_hub=True, hub=hub) for name, hub in zip("abcd", (1, 1, 2, 2))]
    bad, good = take({300, 900}), take({})
    assert all_cameras(bad, bad, good, good, cameras=on) == [0] * 4
    assert all_cameras(bad, bad, good, good, cameras=on, key="hub_cameras") == [2, 2, 0, 0]
    assert all_cameras(*[bad] * 4, cameras=on) == [2] * 4 and all_cameras(*[bad] * 4, cameras=on, key="hub_cameras") == [0] * 4
    assert all_cameras(bad, bad, cameras=on[:2]) == [0, 0] and all_cameras(bad, bad, cameras=on[:2], key="hub_cameras") == [2, 2]


def test_t_rec_63_the_field_skipped_images_needs_two_moments_and_no_fault_of_the_computer():
    """Each camera counts the same moments, and the largest number counts: a camera that left the take has fewer."""
    skipped = rec_module("stop_stats").skipped_images
    none, computer, hub = ([{"all_cameras": a, "hub_cameras": h}] * 2 for a, h in ((0, 0), (2, 0), (0, 2)))
    assert [skipped(none, counts) for counts in ([0, 0], [1, 1], [2, 2], [1, 2], [])] == [False, False, True, True, False]
    assert not skipped(computer, [2, 2]), "the text of the computer says the same and more"
    assert skipped(hub, [2, 2])


def test_t_rec_63_the_moments_of_the_loops_reach_the_stop_answer(monkeypatch, tmp_path):
    class TwoMoments:
        count = 2

        def __init__(self, start_ns):
            pass

        def add(self, found):
            pass

    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        monkeypatch.setattr(camera_loop, "TakeMoments", TwoMoments)
        ready_app_steps(app)
        assert app.record_start(tmp_path).status_code == 200
        statuses = list(app.group.cameras.orchestrator.camera_statuses.values())
        app.wait(lambda: all(status.take_skipped_moments.value == 2 for status in statuses), "each loop counts its moments")
        assert app.record_stop().json()[0]["skipped_images"] is True


def test_t_rec_61_a_source_that_cannot_tell_gives_null_over_http(monkeypatch, tmp_path):
    """The fake source has `corrupt_images` None, as the OpenCV source. The order is the order of the take."""
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        ready_app_steps(app)
        assert app.record_start(tmp_path).status_code == 200
        summary = app.record_stop().json()[0]
    assert summary["corrupt_images"] == [{"camera_id": camera_id, "count": None, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0}
                                         for camera_id in app.factory.camera_ids]


def test_t_rec_61_the_kept_summary_of_an_error_end_has_the_field(monkeypatch, tmp_path):
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        app.directory = tmp_path
        end_by_a_stall(monkeypatch, app)
        expected = [{"camera_id": camera_id, "count": None, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0} for camera_id in app.factory.camera_ids]
        assert live_state(app)["ended_take_summary"]["summary"]["corrupt_images"] == expected
        assert app.record_stop().json()[0]["corrupt_images"] == expected

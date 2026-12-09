"""The parts of the hardware tests of step 3c that need no camera (specs/windows-capture.md 16.8): the sharpness
number, the pass rules, the summary, the in-process source session and the stop rule of ADR-JHK0 rule 8. They use
synthetic images and `FakeSource`, so that a reviewer can check the code of T-CAP-77, T-CAP-78, T-CAP-287 and
T-CAP-288 with no hardware. No image is written to a file."""

import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from skellycam.tests.capture import capture_hardware as hw
from skellycam.tests.capture.fake_source import FakeScript, FakeSource, fake_link

HD = ((1280, 720, 30, 1, "MJPG"),)


@pytest.fixture
def run_state(monkeypatch, tmp_path):
    """A clean stop list, dead set and results file for each test."""
    monkeypatch.setattr(hw, "STOPPED", [])
    monkeypatch.setattr(hw, "DEAD", set())
    monkeypatch.setattr(hw, "RESULTS", tmp_path / "results.jsonl")
    return hw


def results(state):
    return [json.loads(line) for line in state.RESULTS.read_text(encoding="utf-8").splitlines()]


def jpeg(image):
    return cv2.imencode(".jpg", image)[1].tobytes()


def checkerboard(square=64):
    y, x = np.mgrid[0:720, 0:1280]
    return (((y // square + x // square) % 2) * 255).astype(np.uint8)


def test_gray_numbers_give_the_laplacian_variance_and_the_mean_of_the_eighth_frame():
    sharp = hw.gray_numbers(jpeg(checkerboard()))
    blurred = hw.gray_numbers(jpeg(cv2.GaussianBlur(checkerboard(), (0, 0), 24)))
    flat = hw.gray_numbers(jpeg(np.full((720, 1280, 3), 100, np.uint8)))
    assert sharp[0] > 10 * blurred[0] > 0
    assert abs(sharp[1] - 127.5) < 2 and abs(flat[1] - 100) < 1 and flat[0] < 1
    assert hw.gray_numbers(b"not a jpeg") is None


def test_frame_numbers_take_the_means_of_the_frames_that_decode():
    frames = iter([b"bad", jpeg(np.full((720, 1280), 50, np.uint8)), jpeg(np.full((720, 1280), 150, np.uint8))])
    source = SimpleNamespace(read_frame=lambda timeout_s: SimpleNamespace(payload=next(frames)))
    numbers = hw.frame_numbers(source, count=2)
    assert numbers["frames"] == 2 and abs(numbers["mean"] - 100) < 1 and numbers["sharpness"] < 1
    with pytest.raises(AssertionError, match="no frame"):
        hw.frame_numbers(SimpleNamespace(read_frame=lambda timeout_s: None), count=1)
    with pytest.raises(AssertionError, match="decoded"):
        hw.frame_numbers(SimpleNamespace(read_frame=lambda timeout_s: SimpleNamespace(payload=b"bad")), count=1)


def test_the_written_value_is_the_first_ask_that_names_the_control():
    records = [dict(names=["exposure"], ask={"exposure": [False, -7]}),
               dict(names=["focus"], ask={"focus": [False, 42]}), dict(names=["focus"], ask={})]
    assert hw.written_value(records, "focus") == 42 and hw.written_value(records, "gain") is None


def test_the_focus_gate_of_t_cap_77():
    before = dict(sharpness=100.0)
    assert hw.focus_gate(42, [False, 42], before, dict(sharpness=80.0)) == []
    assert len(hw.focus_gate(42, [False, 42], before, dict(sharpness=79.9))) == 1
    assert len(hw.focus_gate(42, [True, 42], before, dict(sharpness=100.0))) == 1
    assert len(hw.focus_gate(42, [False, 40], before, dict(sharpness=50.0))) == 2


def test_differs_compares_the_value_only_with_auto_off():
    def control(auto, value, present=True):
        return dict(present=present, auto=auto, value=value)
    before = dict(exposure=control(True, -6), focus=control(True, 30), gain=control(False, 0))
    assert hw.differs(before, dict(exposure=control(True, -7), focus=control(True, 99), gain=control(False, 0))) == []
    assert hw.differs(before, dict(exposure=control(False, -6), focus=control(True, 30), gain=control(False, 4))) == [
        "exposure", "gain"]
    assert hw.differs(before, dict(exposure=control(True, -6), gain=control(False, 0))) == ["focus"]


def test_held_state_and_restore_before_give_the_form_of_recheck():
    from skellycam.core.camera.capture.source import ControlValue

    state = {"exposure": ControlValue(True, True, -6), "white_balance": ControlValue(True, True, 4000)}
    assert hw.held_state(state) == {"exposure": dict(present=True, auto=True, value=-6)}
    diagnostics = dict(exposure_before=-6, exposure_before_auto=True, focus_before=30, focus_before_auto=False,
                       gain_before=None, gain_before_auto=False, white_balance_before=4000)
    assert hw.restore_before(diagnostics) == {"exposure": dict(present=True, auto=True, value=-6),
                                              "focus": dict(present=True, auto=False, value=30)}


def test_the_search_rule_of_t_cap_288():
    good = dict(state="done", reason=None, gain=100)
    assert hw.search_problems(good, 12.0, (0, 255, 1), "ready", 40.0) == []
    assert hw.search_problems(good, 12.0, None, "too_slow", 40.0) == []
    assert hw.search_problems(dict(state="failed", reason="no-value-kept-rate"), 12.0, None, "ready", 40.0) == []
    assert hw.search_problems(dict(state="failed", reason="stalled"), 12.0, None, "too_slow", 40.0) == []
    assert len(hw.search_problems(dict(state="failed", reason="odd"), 12.0, None, "ready", 40.0)) == 1
    assert len(hw.search_problems(dict(good, gain=128), 12.0, (0, 255, 1), "ready", 40.0)) == 1  # the cap is 127
    assert len(hw.search_problems(good, 40.1, (0, 255, 1), "ready", 40.0)) == 1
    assert len(hw.search_problems(good, None, (0, 255, 1), "failed", 40.0)) == 2
    assert hw.search_problems(None, 1.0, None, "ready", 40.0) == ["no search result"]


def test_the_change_rule_of_t_cap_78():
    focus = dict(control="focus", value=0, readback=dict(auto=False, value=0), state="ready", states=["ready"],
                 rate_before=30.0, rate_after=29.2)
    assert hw.change_problems(focus) == []
    assert len(hw.change_problems(dict(focus, rate_after=29.0))) == 1  # more than 3 % lower
    assert len(hw.change_problems(dict(focus, states=["ready", "checking"]))) == 1
    assert len(hw.change_problems(dict(focus, readback=dict(auto=True, value=0)))) == 1
    gain = dict(control="gain", value=4, readback=dict(auto=False, value=4), state="ready", states=["checking"],
                rate_before=None, rate_after=None)
    assert hw.change_problems(gain) == []
    assert len(hw.change_problems(dict(gain, state="too_slow", readback=dict(auto=False, value=5)))) == 2


def test_rate_of_ring_frames():
    assert hw.rate_of([(k, k * 33_333_333) for k in range(31)]) == pytest.approx(30.0, rel=1e-6)
    assert hw.rate_of([(0, 5)]) is None


def test_the_summary_is_json_in_the_given_folder(tmp_path, capsys):
    path = hw.write_summary(tmp_path, "T-CAP-77", dict(camera="C922", before=dict(sharpness=1.5)))
    assert path.parent == tmp_path and json.loads(path.read_text(encoding="utf-8")) == dict(
        test="T-CAP-77", camera="C922", before=dict(sharpness=1.5))
    assert str(path) in capsys.readouterr().out


def test_a_wedge_stops_all_and_gets_no_call(run_state):
    def no_call():
        raise AssertionError("a wedged camera gets no call")
    for diagnostics, error in (({"fail_code": "stalled", "restore_ok": None}, None),
                               ({"restore_ok": False}, SimpleNamespace(hung=True))):
        assert hw.check_restore("T-CAP-78", "C922", "cam", diagnostics, error, make_source=no_call) == "wedged"
    assert len(run_state.STOPPED) == 2


def test_a_good_restore_does_not_stop(run_state):
    assert hw.check_restore("T-CAP-78", "C922", "cam", {"restore_ok": True}) == "ok"
    assert hw.check_restore("T-CAP-78", "C922", "cam", {"restore_ok": None}) == "no restore"
    assert run_state.STOPPED == []


def test_a_failed_restore_gets_one_restore_with_the_product_call_then_stops_all(run_state):
    """ADR-JHK0 rule 8: the camera still answers (it reads focus auto off, 80, after the failed restore). One more
    restore with `recheck` of certify sets focus auto on again and reads it back; both results are recorded."""
    sources = []

    def make_source():
        sources.append(FakeSource(FakeScript(modes=HD, controls=(("focus", True, False, 80),)), camera_id="cam"))
        return sources[-1]
    diagnostics = dict(restore_ok=False, restore_failed=1, focus_before=80, focus_before_auto=True)
    assert hw.check_restore("T-CAP-287", "C930e", "cam", diagnostics, make_source=make_source) == "restored"
    from skellycam.core.camera.capture.source import ControlSetting
    assert len(sources) == 1 and [s for s in sources[0].log.settings if s] == [
        {"focus": ControlSetting(auto=True, value=80)}]
    assert len(run_state.STOPPED) == 1
    record = results(run_state)[-1]
    assert record["stop_all"] == "failed restore" and record["first"]["restore_ok"] is False
    assert record["second"] == "restored"


def test_the_kiyo_pro_gets_no_second_restore(run_state):
    def no_call():
        raise AssertionError("the Kiyo Pro gets no second call")
    assert hw.check_restore("T-CAP-77", "Kiyo Pro", "cam", {"restore_ok": False}, make_source=no_call).startswith(
        "not made")
    assert run_state.DEAD == {"Kiyo Pro"} and len(run_state.STOPPED) == 1


def test_the_kiyo_pro_rule_stops_all_on_a_wedge_of_any_camera(run_state):
    statuses = {"cam": {"state": "ready", "failure": None}}
    app = SimpleNamespace(devices={"C922": {"camera_id": "cam"}}, status=lambda camera_id: statuses[camera_id])
    with hw.kiyo_pro_rule(app, "C922", "T-CAP-78"):
        pass
    with pytest.raises(AssertionError):
        with hw.kiyo_pro_rule(app, "C922", "T-CAP-78"):
            raise AssertionError("not a wedge")
    assert run_state.STOPPED == []
    statuses["cam"] = {"state": "dead", "failure": {"code": "stalled"}}
    with pytest.raises(AssertionError):
        with hw.kiyo_pro_rule(app, "C922", "T-CAP-78"):
            raise AssertionError("the wait ended")
    with hw.kiyo_pro_rule(app, "C922", "T-CAP-78"):
        pass
    assert len(run_state.STOPPED) == 2 and run_state.DEAD == set()


def test_the_conftest_skips_each_hardware_test_after_a_stop(run_state):
    from skellycam.tests.capture import conftest

    hardware, other = SimpleNamespace(keywords={"camera_hardware": True}), SimpleNamespace(keywords={})
    conftest.pytest_runtest_setup(hardware)
    run_state.stop_all("T-CAP-77", "C930e", "wedged")
    conftest.pytest_runtest_setup(other)
    with pytest.raises(pytest.skip.Exception, match="ADR-JHK0 rule 8"):
        conftest.pytest_runtest_setup(hardware)


def device(camera_id="cam"):
    return dict(camera_id=camera_id, path=fake_link(0), vendor_id=0xFEED, product_id=0)


def test_the_source_session_keeps_a_restore_file_until_the_restore(monkeypatch, tmp_path, run_state):
    """T-CAP-77 steps on a fake: the focus write puts a record in the restore folder (a crash keeps it); the close
    restores auto focus, the record goes, and the session gives the restore result."""
    from skellycam.core.camera.capture import source as shared
    from skellycam.core.camera.capture.source import ControlSetting

    folder = tmp_path / "camera_restore"
    script = FakeScript(modes=HD, controls=(("focus", True, True, 30),))
    made = []
    with hw.source_in_process(monkeypatch, "C922", "T-CAP-77", device(), folder,
                              make_source=lambda: made.append(FakeSource(script, camera_id="cam")) or made[-1]) as session:
        assert shared.RESTORE_RECORDS["cam"].restore_record() == {}
        assert session.source.set_controls({})["focus"].auto is True
        numbers = hw.frame_numbers(session.source, count=3)
        got = session.source.set_controls({"focus": ControlSetting(auto=False, value=None)})["focus"]
        assert (got.auto, got.value, hw.written_value(session.records, "focus")) == (False, 30, 30)
        assert len(list(folder.glob("*.json"))) == 1
    assert abs(numbers["mean"] - 128) < 2
    assert session.restore == "ok" and session.diagnostics["restore_ok"] is True
    assert list(folder.glob("*.json")) == [] and run_state.STOPPED == []
    assert [s for s in made[0].log.settings if s][-1] == {"focus": ControlSetting(auto=True, value=30)}


def test_a_kiyo_pro_fault_in_the_source_session_marks_it_dead(monkeypatch, tmp_path, run_state):
    script = FakeScript(modes=HD, controls=(("focus", True, True, 30),))
    with pytest.raises(RuntimeError, match="a fault"):
        with hw.source_in_process(monkeypatch, "Kiyo Pro", "T-CAP-77", device(), tmp_path,
                                  make_source=lambda: FakeSource(script, camera_id="cam")):
            raise RuntimeError("a fault")
    assert run_state.DEAD == {"Kiyo Pro"}
    record = results(run_state)[-1]
    assert "a fault" in record["kiyo_pro_fault"] and "restore_ok" in record["diagnostics"]  # the source diagnostics

# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""L-CTRL-LIVE (no camera)."""
import pytest

import run_suite


RATE = "exposure: the camera keeps its rate (each exposure that fits in a frame)"


@pytest.fixture(scope="module")
def live():
    pytest.importorskip("PIL")
    pytest.importorskip("numpy")
    return run_suite.load_module("L-CTRL-LIVE")


def test_exposure_steps_are_those_of_skellycam(live):
    wide = {"min": 1, "max": 10000, "step": 1}
    assert [live.native(v, wide) for v in live.STEPS] == [2, 5, 10, 20, 39, 78, 156, 313]     # unix-capture.md A-18
    assert live.native(-12, {"min": 10, "max": 625, "step": 1}) == 10
    assert live.spread({"min": 1, "max": 8, "step": 1}, 5) == [1, 3, 5, 6, 8]


def test_settle_counts_the_frames_until_the_image_changed(live):
    assert live.settle_frames(20, [20, 21, 60, 98] + [100] * 30) == 3
    assert live.settle_frames(100, [101] * 12) is None
    flicker = [50, 59, 55, 52, 61, 75, 52, 66, 52, 54, 70, 57]
    assert live.settle_frames(132, [132, 132] + flicker * 4) == 2          # a DECXIN 2cd1 at 0.5 ms under room lamps
    assert live.settle_frames(76, flicker * 4) is None                     # the change is in the flicker
    assert live.settle_frames(20, [20 + 2 * i for i in range(45)]) > 10    # a slow change is not taken for flicker


def test_a_slow_step_and_a_lost_frame_are_seen(live):
    row = {"part": "exposure", "ok": True, "settle_frames": 3}
    run = {"error": None, "frames": 900, "missing": 1, "damaged": 0, "luma_found": 90, "steps": [
        {**row, "fps": 30.0, "luma": 20}, {**row, "fps": 28.0, "luma": 60}, {"part": "restore", "ok": True, "luma": 91}]}
    met = {c["criterion"]: c["met"] for c in live.judge(run, 30.0)}
    assert met[RATE] is False and met["no frame lost or damaged"] is False
    assert met["exposure: the image gets brighter with each step"] is True and met["restore: the image is as found (20 %)"] is True


def test_a_dark_image_does_not_judge_the_focus(live):
    steps = [{"part": "focus", "ok": True, "luma": 14, "sharpness": s} for s in (0.10, 0.11, 0.10)]
    assert live.focus_works({"steps": steps}) is None


def test_the_focus_is_judged_again_in_better_light(live, monkeypatch):
    walk = {live.EXP: {}, live.FOCUS: {"min": 0, "max": 1023, "step": 1}}
    run = {"steps": [{"part": "exposure", "value": 39, "luma": 142}, {"part": "exposure", "value": 313, "luma": 244},
                     *({"part": "focus", "luma": 244, "sharpness": 0.0018} for _ in range(3)), {"part": "restore", "luma": 144}]}
    sent = []
    monkeypatch.setattr(live, "capture_cmd", lambda ctx, cam, mode, steps, label: sent.extend(steps))
    monkeypatch.setattr(live, "read_capture", lambda *a: {"error": None, "steps": [
        {"part": "focus", "luma": 142, "sharpness": 0.0134} for _ in range(3)]})
    live.focus_again(type("Ctx", (), {"camcmd": lambda self, cmd, timeout_s: {}})(), {"is_kiyo": False}, {}, walk, run)
    assert (live.EXP, 39) in sent[0]["sets"] and live.focus_works(run) is False and run["steps"][-1]["part"] == "restore"


def test_the_steps_fit_the_frame_rate(live):
    walk = {live.AE: {"min": 0, "max": 3, "value": 3}, live.EXP: {"min": 1, "max": 10000, "step": 1, "value": 78}}
    used = lambda fps: {s["value"] for s in live.script(walk, fps) if s["part"] in ("mid", "burst")}  # noqa: E731
    assert used(30.0) == {78, 20, 156} and used(120.0) == {78, 10} and used(200.0) == {39, 5}


def test_the_slow_down_goes_off_first_and_comes_back_last(live):
    walk = {live.AE: {"min": 0, "max": 3, "value": 3}, live.EXP: {"min": 3, "max": 2047, "step": 1, "value": 250},
            live.GAIN: {"min": 0, "max": 255, "step": 1, "value": 255, "default": 0}, live.DYN: {"min": 0, "max": 1, "value": 1}}
    steps = live.script(walk, 30.0)
    assert steps[0]["sets"] == [(live.DYN, 0)] and steps[-1]["sets"][-1] == (live.DYN, 1)
    assert steps[1]["sets"][:2] == [(live.AE, 1), (live.GAIN, 0)]       # not 255, the camera's own value in auto (C930e)
    assert {s["value"] for s in steps if s["part"] == "mid"} == {78, 0}


def test_the_rate_starts_after_the_change(live):
    slow, ms = [i * 33 for i in range(6)], 1_000_000
    t = [x * ms for x in slow + [165 + 16 * i for i in range(1, 60)]]
    assert live.rate(t) == 62.5 and live.rate(t[:15]) is None


def test_one_value_with_two_brightnesses_is_seen(live):
    step = {"ok": True, "fps": 30.0}
    run = {"error": None, "frames": 9, "missing": 0, "damaged": 0, "luma_found": 90, "steps": [
        {**step, "part": "exposure", "value": 78, "luma": 185}, {**step, "part": "mid", "value": 78, "luma": 146}]}
    got = next(c for c in live.judge(run, 30.0) if c["criterion"].startswith("the same values"))
    assert got["met"] is False and sorted(got["detail"]) == [146, 185]


@pytest.mark.parametrize("sharp, model, name, met", [
    ([400, 405, 398], "32e4:5234", "does nothing", True),      # lists focus, has none: the check finds it
    ([400, 405, 398], "046d:085c", "moves the lens", False),   # an unknown camera with such a focus does not pass
    ([90, 400, 60], "046d:085c", "moves the lens", True),
    ([90, 400, 60], "32e4:5234", "does nothing", False)])
def test_a_focus_that_is_listed_but_does_nothing(live, sharp, model, name, met):
    run = {"error": None, "frames": 9, "missing": 0, "damaged": 0, "luma_found": 90, "steps": [
        {"part": "focus", "ok": True, "luma": 90, "sharpness": s} for s in sharp]}
    got = [c for c in live.judge(run, 30.0, model) if c["criterion"].startswith("focus")]
    assert len(got) == 1 and name in got[0]["criterion"] and got[0]["met"] is met


@pytest.mark.linux_only
def test_a_simulated_camera(live, fake_root, tmp_path, monkeypatch):
    import simcam
    from test_runner import make_ctx
    monkeypatch.setattr(live.time, "sleep", lambda s: None)
    monkeypatch.setattr(live, "BURST", 2)
    full = live.script
    monkeypatch.setattr(live, "STEPS", (-9, -6))
    monkeypatch.setattr(live, "script", lambda walk, fps: [s for s in full(walk, fps) if s["part"] in ("exposure", "restore")])
    ctx = make_ctx(tmp_path, "notfound")
    ctx.cameras = [c for c in ctx.cameras if c["key"].startswith("046d:085c")]
    simcam.apply(ctx, simcam.SimCam())
    res = live.run(ctx)
    cam = next(iter(res["measurements"]["cameras"].values()))
    met = {c["criterion"]: c["met"] for c in next(iter(res["verdicts"]["CTRL-LIVE"]["evidence"]["per_camera"].values()))["criteria"]}
    assert met["exposure: the image gets brighter with each step"] is True and met[RATE] is True
    assert met["a value alone in auto is refused, not ignored"] is True and met["restore: a new process reads the values as found"] is True
    assert met["an exposure set before the stream is in the image (10 %)"] is True
    assert cam["alone"]["steps"][-1]["part"] == "restore" and not res["errors"]


@pytest.mark.parametrize("answer", [
    {"json": {"error": {"stage": "stall", "errno_name": "stall", "message": "set 0x009a0902=39: EPIPE"}}},
    {"json": None, "timed_out": True},
])
def test_the_first_failure_leaves_a_kiyo_pro_alone(live, answer):
    class Ctx:
        def __init__(self):
            self.dead, self.sent = {}, []

        def camcmd(self, argv, timeout_s):
            self.sent.append(argv)
            return answer

        def log(self, text):
            pass

    kiyo, other = {"is_kiyo": True, "key": "k", "name": "Kiyo"}, {"is_kiyo": False, "key": "o", "name": "Other"}
    ctx = Ctx()
    live.ask(ctx, other, ["controls"], 1)
    assert not ctx.dead and ctx.sent[-1] == ["controls"]
    live.ask(ctx, kiyo, ["controls"], 1)
    assert "k" in ctx.dead and ctx.sent[-1] == ["controls", "--stop-on-stall"]


def test_a_refused_bandwidth_is_not_a_stopped_kiyo_pro(live):
    ctx = type("Ctx", (), {"dead": {}, "log": lambda self, text: None})()
    live.leave_alone(ctx, {"is_kiyo": True, "key": "k", "name": "Kiyo"}, {"json": {"error": {"errno_name": "ENOSPC"}}})
    live.leave_alone(ctx, {"is_kiyo": True, "key": "k", "name": "Kiyo"}, {"json": {"sets": []}})
    assert not ctx.dead

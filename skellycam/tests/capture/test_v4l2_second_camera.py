r"""T-UNX-220 and T-UNX-179 to 181 (specs/unix-capture.md 6.3): is the share of corrupt images of the AR0234 on the hub lower while a
second USB 3 camera streams?

T-UNX-220 is the run on the real cameras, and `second_camera_run.py` states its plan and its analysis. The other tests run the
same code on the V4L2 fake, and need no camera and no checkout of skellyspecs.

T-UNX-220 has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HARDWARE_RESULTS=<folder>/results.jsonl systemd-inhibit --what=idle:sleep \
        uv run pytest -s skellycam/tests/capture/test_v4l2_second_camera.py::test_t_unx_220_the_second_camera

Use a new results file for each session, on a disk and outside each git repository. After a stop no session starts with the same
file. SIGTERM to the pytest process closes the cameras and sets the controls back, as Ctrl-C. Give it 60 s before a SIGKILL.
"""

import json
import os
import random
import signal
import sys
import time

import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.tests.capture import capture_hardware, hub_run, second_camera_run
from skellycam.tests.capture.camera_guard import KIYO_PRO_SETTING, guard, refuse_the_kiyo_pro
from skellycam.tests.capture.capture_hardware import HardwareApp
from skellycam.tests.capture.hub_corrupt_run import MAIN, lines_of, paths_of_step, refuse_held
from skellycam.tests.capture.hub_run import EndedByPerson, Files, Refused, Stopped
from skellycam.tests.capture.second_camera_run import BLOCKS, PART, SECOND, TEST, orders, summarize, verdict
from skellycam.tests.capture.test_v4l2_hub import (
    AR0234, C922, DCXIN, KIYO, OV9281, kinds, own_children)  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub_corrupt import CorruptHub, StepFactory, read, some
from skellycam.tests.capture.test_v4l2_shared_loop import v4l2_app
from skellycam.tests.capture.fake_v4l2 import USB_ROOT

# two camera processes add lines to one file, and the run reads sysfs: on Windows such lines and the paths are different
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the run runs on Linux only: sysfs, lines of two cameras in one file")


@pytest.mark.camera_hardware
def test_t_unx_220_the_second_camera(monkeypatch, request):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        refuse_held(os.environ)
        hub_run.one_part(request.session.items)
        results = hub_run.files_of_the_run(os.environ).results
        files = Files(results, paths_of_step(results, PART)[0], TEST)
        lock = hub_run.only_run(files)
    except Refused as reason:
        pytest.fail(f"the run does not start, and it opened no camera: {reason}")
    with lock:
        system = V4L2System()
        try:
            found = second_camera_run.check_run(system, results)
        except Refused as reason:
            files.record(part=PART, kind="refused", reason=str(reason))
            pytest.fail(f"the run does not start, and it opened no camera: {reason}")
        monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
        try:
            app = HardwareApp(monkeypatch)
            guard(monkeypatch, app, system, found.allowed)
            problems = second_camera_run.run(app, system, found, files)
        except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
            capture_hardware.STOPPED.append(f"{TEST}: {type(error).__name__}: {error}")
            raise
        finally:
            print(f"\n{second_camera_run.markdown(summarize(results))}\n\nThe log: {files.log_path}")
        assert not problems, problems


# ----- T-UNX-179: when the run does not start -----

PORTS = {"2-2.4": DCXIN, "2-4": AR0234, "3-1.2": C922, "3-3": OV9281, "4-3": KIYO}


def hub_of(ports=None, slow=()):
    hub = CorruptHub(ports or PORTS, calls=False)
    for port in ports or PORTS:
        if port.startswith("2-") and port not in slow:
            hub.files[f"{USB_ROOT}/{port}/speed"] = "5000"
    return hub


def checked(tmp_path, hub):
    try:
        return second_camera_run.check_run(hub, tmp_path / "r.jsonl", proc=str(tmp_path / "no_proc"))
    finally:
        assert not hub.calls, "the check opened a node"


def test_t_unx_179_the_two_cameras(tmp_path):
    found = checked(tmp_path, hub_of())
    assert {camera.label: (camera.port, camera.usb3) for camera in found.cameras} == {MAIN: ("2-2.4", True), SECOND: ("2-4", True)}
    assert found.allowed == {"2-2.4": "1bcf:2d50", "2-4": "1bcf:2d50"} and set(found.neighbours) == {"3-1.2", "3-3", "4-3"}


@pytest.mark.parametrize("change, slow, text", [
    ({"2-2.4": None}, (), "main-AR0234 (DCXIN Camera) is not at 2-2.4"), ({"2-4": None}, (), "second-AR0234 (DECXIN Camera) is not at 2-4"),
    ({"2-2.4": AR0234, "2-4": DCXIN}, (), "main-AR0234 (DCXIN Camera) is not at 2-2.4"),
    ({"2-4": None, "2-2.3": AR0234}, (), "second-AR0234 (DECXIN Camera) is not at 2-4"), ({"2-4": OV9281}, (), "is not at 2-4"),
    ({}, ("2-2.4",), "main-AR0234 at 2-2.4 runs at 480 Mbit/s"), ({}, ("2-4",), "second-AR0234 at 2-4 runs at 480 Mbit/s")])
def test_t_unx_179_another_place_or_speed_is_refused(tmp_path, change, slow, text):
    ports = {port: model for port, model in {**PORTS, **change}.items() if model is not None}
    with pytest.raises(Refused) as reason:
        checked(tmp_path, hub_of(ports, slow))
    assert text in str(reason.value), reason.value


def test_t_unx_179_a_camera_in_use_a_stop_and_an_old_session_are_refused(tmp_path):
    for port in ("2-4", "3-3"):  # also a camera that stays closed
        hub = hub_of()
        camera = next(camera for camera in hub.cameras if camera.port == port)
        hub.files[hub.alt_path(camera)] = "8"
        with pytest.raises(Refused, match="has the alternate setting 8"):
            checked(tmp_path, hub)
    results = tmp_path / "r.jsonl"
    results.write_text(json.dumps(dict(test=TEST, kind="stopped", part=PART, reason="x")) + "\n")
    with pytest.raises(Refused, match="part S1 stopped"):
        checked(tmp_path, hub_of())
    results.write_text(json.dumps(dict(test=TEST, kind="arm")) + "\n")
    with pytest.raises(Refused, match="already has a session"):
        checked(tmp_path, hub_of())


# ----- T-UNX-180: the order and the analysis -----

def test_t_unx_180_the_order():
    found = orders(BLOCKS)
    assert found == orders(BLOCKS) and all({*pair} == {"ABBA", "BAAB"} for pair in zip(found[::2], found[1::2]))
    assert "".join(found) not in ("ABBABAAB" * (BLOCKS // 2), "BAABABBA" * (BLOCKS // 2)), "the blocks are not mixed"


def shares(a, b, blocks=BLOCKS, noise=0.0, drift=0.0, seed=1):
    """The blocks of a session: the share of a start is `a` or `b`, plus `drift` for each start before it, plus noise."""
    draw, at, found = random.Random(seed), 0, []
    for order in orders(blocks):
        block = []
        for arm in order:
            block.append((arm, max(0.0, (a if arm == "A" else b) + drift * at + draw.gauss(0, noise))))
            at += 1
        found.append(block)
    return found


def test_t_unx_180_the_answers():
    assert verdict(shares(24, 3, noise=8))["answer"] == "lower" and verdict(shares(5, 24, noise=8))["answer"] == "higher"
    same = verdict(shares(24, 24, noise=8))
    assert same["answer"] == "not shown" and same["ratio_low"] < 1 < same["ratio_high"], same
    assert verdict(shares(24, 0, blocks=7))["answer"] == "too few blocks" and verdict([])["answer"] == "too few blocks"
    exact = verdict([[("A", 20.0 + number), ("B", 10.0), ("B", 10.0), ("A", 20.0)] for number in range(8)])
    assert exact["chance"] == pytest.approx(2 / 2 ** 8, abs=1e-5) and exact["ratio"] == pytest.approx(10 / 21.75, abs=1e-3), exact
    none = verdict(shares(0, 0))
    assert (none["answer"], none["chance"], none["ratio"]) == ("not shown", 1.0, None), none


def test_t_unx_180_the_interval_with_no_corrupt_image_in_an_arm(tmp_path):
    none = verdict(shares(24, 0))
    assert (none["answer"], none["ratio"], none["ratios"]) == ("lower", 0.0, "below 0.0011"), none
    small = verdict(shares(28.5, 1.4, noise=1))  # the ratio of the run on the cameras: the range must hold it
    assert small["ratio_low"] < small["ratio"] < small["ratio_high"] < 0.1 and "below" not in small["ratios"], small
    assert verdict(shares(0, 24))["ratios"] == "above 19" and verdict(shares(0, 0))["ratios"] is None
    usual = verdict(shares(24, 12, noise=4))
    assert usual["ratios"] == f"{usual['ratio_low']:.2g} to {usual['ratio_high']:.2g}" and 0.3 < usual["ratio_low"] < usual["ratio_high"] < 0.8, usual
    some_none = [[("A", 24.0 * (number < 3)), ("B", 0.0), ("B", 0.0), ("A", 24.0 * (number < 3))] for number in range(8)]
    assert verdict(some_none)["ratios"] == "below 0.0011 to above 19", verdict(some_none)  # only 3 blocks have a corrupt image: all stays open
    found = session(tmp_path, lambda kind, at, entry: entry.update(corrupt=0) if kind == MAIN and "".join(orders(BLOCKS))[at - 1] == "B" else None)
    assert "Ratios that stay possible: below 0.0011." in second_camera_run.markdown(found) and found["arms"]["B"]["corrupt"] == 0


def test_t_unx_180_a_drift_is_no_effect(monkeypatch):
    for drift in (-0.8, 0.8):
        assert verdict(shares(45, 45, drift=drift))["chance"] == 1.0
    monkeypatch.setattr(second_camera_run, "RATIOS", [])  # the interval takes long, and this does not read it
    found = [verdict(shares(45, 45, noise=10, drift=-0.6, seed=seed))["answer"] for seed in range(400)]
    assert found.count("not shown") >= 0.93 * len(found), found.count("not shown")


def session(tmp_path, change=None, blocks=BLOCKS):
    """The files of a session with 24 corrupt images of 1000 in A and 2 in B. `change(kind, start, entry)` breaks an entry."""
    results, start = tmp_path / "r.jsonl", 0
    files = Files(results, test=TEST)
    buffers = Files(paths_of_step(results, PART)[1], test="T-UNX-160")
    for block, order in enumerate(orders(blocks), 1):
        for arm in order:
            start += 1
            mark, off = start * 10 ** 10, start * 10 ** 10 + 9 * 10 ** 9
            entries = [("look", files, dict(all_ran=True)),
                       ("arm", files, dict(block=block, arm=arm, closed_s=9.0, mark_ns=mark, off_ns=off, second_alt=[8 if arm == "B" else 0]))]
            for label in (MAIN, SECOND)[:1 + (arm == "B")]:
                main = label == MAIN
                entries.append((label, buffers, dict(
                    camera=label, final=True, images=1000 if main else 1400, corrupt=(24 if arm == "A" else 2) if main else 0,
                    seconds=33.3 if main else 46.6, first_arrival_ns=mark + (10 ** 9 if main else -10 ** 9),
                    last_arrival_ns=off - 10 ** 8 if main else off + 10 ** 8)))
            for kind, target, entry in entries:
                if change is not None:
                    change(kind, start, entry)
                target.record(kind="counts" if kind in (MAIN, SECOND) else kind, part=PART, run="x", start=start, **entry)
    return summarize(results)


def test_t_unx_180_the_summary(tmp_path):
    found = session(tmp_path)
    assert (found["answer"], found["blocks"], found["left_out"]) == ("lower", BLOCKS, {}), found
    assert found["arms"]["A"] == dict(starts=24, images=24000, corrupt=576, per_1000=24.0, starts_with_none=0), found
    assert found["arms"]["B"]["corrupt"] == 48 and found["second"] == dict(images=33600, corrupt=0)
    text = second_camera_run.markdown(found)
    assert "Answer: lower" in text and "| A | 24 | 24000 | 576 | 24.0 | 0 |" in text, text
    assert "too few blocks" in second_camera_run.markdown(summarize(tmp_path / "none.jsonl"))


@pytest.mark.parametrize("wrong, key, value, why", [
    ("look", "all_ran", False, "did not run to the end"), ("arm", "second_alt", [8, 0], "the second camera"),
    ("arm", "second_alt", [0], "the second camera"), (SECOND, "first_arrival_ns", 3 * 10 ** 10 + 1, "the second camera"),
    (SECOND, "last_arrival_ns", 3 * 10 ** 10 + 9 * 10 ** 9 - 1, "the second camera"), (SECOND, "images", 900, "the second camera"),
    (MAIN, "final", False, "no counts"), (SECOND, "final", False, "the second camera")])
def test_t_unx_180_a_start_that_is_not_as_planned_takes_its_block_out(tmp_path, wrong, key, value, why):
    start = "".join(orders(BLOCKS)).index("B") + 1
    offset = (start - 3) * 10 ** 10 if key.endswith("_ns") else 0

    def change(kind, at, entry):
        if (kind, at) == (wrong, start):
            entry[key] = value + offset if offset else value
    found = session(tmp_path, change)
    assert found["blocks"] == BLOCKS - 1 and list(found["left_out"]) == [1] and why in found["left_out"][1], found["left_out"]


def test_t_unx_180_a_second_camera_that_streams_in_arm_a_takes_the_block_out(tmp_path):
    start = "".join(orders(BLOCKS)).index("A") + 1
    found = session(tmp_path, lambda kind, at, entry: entry.update(second_alt=[0, 8]) if (kind, at) == ("arm", start) else None)
    assert "the second camera" in found["left_out"][1], found["left_out"]


# ----- T-UNX-181: the run through the app -----

def dry(monkeypatch, tmp_path, factory=None, on_run=None, workers="thread", **options):
    """(the problems, the lines of the results, the factory) of a short run on the fake."""
    if workers == "thread":
        monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)
    factory, results = factory or factory_of(), tmp_path / "r.jsonl"
    files = Files(results, paths_of_step(results, PART)[0], TEST)
    factory.hub.calls.clear()
    found = checked(tmp_path, factory.hub)
    ours = {camera.camera_id for camera in found.cameras}
    factory.infos = [info.model_copy(update=dict(modes_read=info.camera_id in ours)) for info in factory.infos]
    with v4l2_app(monkeypatch, factory, workers=workers) as app:
        def close_dict_arrives(loop):  # a camera process flushes its last diagnostics before it ends
            end = time.monotonic() + 2.0
            while app.group.diagnostics(loop.camera_id).get("t_close_ms") is None and time.monotonic() < end:
                time.sleep(0.005)
        if workers == "thread":
            monkeypatch.setattr("skellycam.core.camera.capture.camera_loop.CameraLoop._flush_diagnostics", close_dict_arrives)

        def started(run):
            factory.log = files.log_path
            if on_run is not None:
                on_run(run)
        problems = second_camera_run.run(app, factory.hub, found, files, on_run=started, kernel=lambda since: [], **{
            **dict(blocks=1, look_s=1.0, closed_s=2.0, after_s=0.2, gap_s=0.0, limit_s=20.0, free_s=0.5), **options})
    assert not any(node.streaming for node in factory.hub.nodes.values()) and factory.hub.handles == {}, "a node is open"
    assert {port for port, _ in factory.rates} <= {"2-2.4", "2-4"} and {rate for _, rate in factory.rates} <= {30.0}
    return problems, read(results), factory


def factory_of(**options):
    factory = StepFactory(PORTS, {"2-2.4": some}, **options)
    for port in ("2-2.4", "2-4"):
        factory.hub.files[f"{USB_ROOT}/{port}/speed"] = "5000"
    return factory


@pytest.mark.capture_timing
def test_t_unx_181_a_block_of_the_run(monkeypatch, tmp_path):
    problems, lines, factory = dry(monkeypatch, tmp_path)
    order, = orders(1)
    assert problems == [] and [line["arm"] for line in kinds(lines, "arm")] == list(order)
    assert [port for port, _ in factory.rates] == [port for arm in order for port in (["2-4"] if arm == "B" else []) + ["2-2.4"]]
    found = summarize(tmp_path / "r.jsonl")
    assert found["left_out"] == {} and found["blocks"] == 1, found
    assert found["arms"]["A"]["corrupt"] >= 4 and found["arms"]["B"]["corrupt"] >= 4 and found["second"]["corrupt"] == 0, found
    for line in kinds(lines, "arm"):
        assert 2.0 <= line["closed_s"] < 2.3, line  # the camera under test is closed for the same time before each start
        assert line["second_alt"] == ([10] if line["arm"] == "B" else [0]), line
    counts = {(line["start"], line["camera"]): line for line in lines_of(paths_of_step(tmp_path / "r.jsonl", PART)[1])
              if line["kind"] == "counts" and line["final"]}
    for line in kinds(lines, "arm"):
        assert ((line["start"], SECOND) in counts) is (line["arm"] == "B")
        if line["arm"] == "B":
            second = counts[line["start"], SECOND]
            assert second["first_arrival_ns"] < line["mark_ns"] < line["off_ns"] < second["last_arrival_ns"], (line, second)
    assert all(facts["restore_ok"] for line in kinds(lines, "close") for facts in line["cameras"].values()
               if facts["usb_alt_before"]), lines
    text = (tmp_path / "r.jsonl.S1.log").read_text()
    assert text.count("unselect main-AR0234") == 2, text


@pytest.mark.capture_timing
def test_t_unx_181_with_real_camera_processes(monkeypatch, tmp_path, own_children):  # noqa: F811
    """Each camera process ends with its last counts, also the camera under test that closes while the other one streams. Each
    process has its own fake, so the USB settings are not seen here."""
    problems, lines, _ = dry(monkeypatch, tmp_path, workers="process", closed_s=0.0)
    counts = {(line["start"], line["camera"]) for line in lines_of(paths_of_step(tmp_path / "r.jsonl", PART)[1])
              if line["kind"] == "counts" and line["final"]}
    arms = kinds(lines, "arm")
    assert problems == [] and len(arms) == 4, problems
    assert counts == {(line["start"], label) for line in arms for label in (MAIN, SECOND) if label == MAIN or line["arm"] == "B"}
    closes = [facts for line in kinds(lines, "request") for facts in line["unselected"].values()]
    assert len(closes) == 2 and all(facts["restore_ok"] and facts["t_close_ms"] is not None for facts in closes), closes


@pytest.mark.capture_timing
def test_t_unx_181_no_block_starts_that_would_pass_the_limit(monkeypatch, tmp_path):
    def slow(run):
        run.most_s = 1.0  # the first block takes longer
    problems, lines, _ = dry(monkeypatch, tmp_path, on_run=slow, blocks=3, look_s=0.3, closed_s=0.0)
    assert len(kinds(lines, "arm")) == 4 and lines[-1]["kind"] == "end", kinds(lines, "arm")
    assert problems == ["2 of 3 blocks did not start: the time is over"], problems


@pytest.mark.capture_timing
def test_t_unx_181_a_false_too_fast_takes_only_its_block_out(monkeypatch, tmp_path):
    problems, lines, _ = dry(monkeypatch, tmp_path, factory_of(fast=1), blocks=2, look_s=0.3, closed_s=0.0)
    assert [line["block"] for line in kinds(lines, "arm")] == [2] * 4 and not kinds(lines, "stopped"), lines
    found = summarize(tmp_path / "r.jsonl")
    assert found["blocks"] == 1 and "not each start ran" in found["left_out"][1], found["left_out"]
    assert any("rate-high" in text for text in problems), problems


@pytest.mark.capture_timing
def test_t_unx_181_a_camera_that_never_starts_ends_the_run(monkeypatch, tmp_path):
    problems, lines, factory = dry(monkeypatch, tmp_path, factory_of(fast=99), blocks=9, look_s=0.3, closed_s=0.0)
    assert kinds(lines, "arm") == [] and [port for port, _ in factory.rates].count("2-2.4") == 3, factory.rates
    assert "the run ended: 3 blocks had a camera that did not run" in problems, problems


@pytest.mark.capture_timing
@pytest.mark.parametrize("port, label", [("2-4", SECOND), ("2-2.4", MAIN)])
def test_t_unx_181_a_camera_that_stops_ends_the_session(monkeypatch, tmp_path, port, label):
    factory = factory_of()

    def pause(run):
        stream = run._stream

        def paused(fps):
            if SECOND in run.used:
                camera_id = run.by_label[label].camera_id
                factory.feeders[camera_id].paused.set()
            stream(fps)
        run._stream = paused
    with pytest.raises(Stopped, match=f"{label} is dead: stalled"):
        dry(monkeypatch, tmp_path, factory, on_run=pause, look_s=8.0, closed_s=0.0)
    opens = [at for at, _ in factory.rates]
    assert opens.count("2-4") == 1 and not any(node.streaming for node in factory.hub.nodes.values()), opens
    with pytest.raises(Refused, match="part S1 stopped"):
        checked(tmp_path, hub_of())


@pytest.mark.capture_timing
def test_t_unx_181_a_second_camera_that_dies_in_the_pause_keeps_the_other_one_closed(monkeypatch, tmp_path):
    factory = factory_of()

    def die(run):
        opened = run._open

        def then_it_dies(label, selected, **more):
            good = opened(label, selected, **more)
            if label == SECOND:
                factory.feeders[run.by_label[SECOND].camera_id].paused.set()
            return good
        run._open = then_it_dies
    with pytest.raises(Stopped, match=f"{SECOND} is dead: stalled"):
        dry(monkeypatch, tmp_path, factory, on_run=die, closed_s=6.0, look_s=0.3)
    before = "".join(orders(1)).index("B")  # the starts of the arm A before it
    opens = [port for port, _ in factory.rates]
    assert opens == ["2-2.4"] * before + ["2-4"], opens


@pytest.mark.capture_timing
def test_t_unx_181_ctrl_c_with_two_cameras(monkeypatch, tmp_path):
    def press(run):
        stream = run._stream

        def pressed(fps):
            if SECOND in run.used:
                os.kill(os.getpid(), signal.SIGINT)
            stream(fps)
        run._stream = pressed
    with pytest.raises(EndedByPerson):
        dry(monkeypatch, tmp_path, on_run=press, closed_s=0.0)
    lines = read(tmp_path / "r.jsonl")
    close = kinds(lines, "close")[-1]
    assert {label: facts["restore_ok"] for label, facts in close["cameras"].items()} == {MAIN: True, SECOND: True}, close
    assert lines[-1]["kind"] == "end" and set(lines[-1]["usb_alt"].values()) == {"0"}

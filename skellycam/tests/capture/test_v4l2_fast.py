r"""T-UNX-221 to 224 (specs/unix-capture.md 6.3): long recordings at 60, 120 and 200 fps with up to four cameras.

T-UNX-221 is the run on the real cameras, and `fast_run.py` states its plan and what "reliable" means. The other tests run the same
code on the V4L2 fake, and need no camera and no checkout of skellyspecs.

T-UNX-221 has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user. One command runs one
step, and each T step comes before its F step:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HARDWARE_RESULTS=<folder>/results.jsonl systemd-inhibit --what=idle:sleep \
        uv run pytest -s "skellycam/tests/capture/test_v4l2_fast.py::test_t_unx_221_the_fast_run[T1]"

- C4 needs the trial T4. `corrupt_cause_run.py` states its plan, and `test_v4l2_corrupt_cause.py` has its tests.
- T5A and T5B (and F5A and F5B) run at the same time, in two terminals. The results file of the B step is `<name>-b.jsonl`.
- SIGTERM to the pytest process ends the recording, closes the cameras and sets the controls back, as Ctrl-C. Give it 60 s before a
  SIGKILL. Such a recording stays, and a person deletes it.
"""

import errno
import importlib
import json
import multiprocessing
import os
import signal
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.tests.capture import capture_hardware, corrupt_cause_run, fast_run, hub_run, night_run, run_linux
from skellycam.tests.capture.camera_guard import KIYO_PRO_SETTING, guard, refuse_the_kiyo_pro
from skellycam.tests.capture.capture_hardware import HardwareApp
from skellycam.tests.capture.fake_source import synthetic_jpeg, with_comment
from skellycam.tests.capture.fake_v4l2 import MJPG, USB_ROOT
from skellycam.tests.capture.fast_run import (
    GLOBAL, OV, STEPS, TEST, HeatLimit, check_step, delete_recording, image_faults, intervals, keep_the_timing, length_of, losses,
    read_clock, reasons_of)
from skellycam.tests.capture.hub_corrupt_run import MAIN, paths_of_step, refuse_held
from skellycam.tests.capture.hub_run import EndedByPerson, Files, Refused, Stopped
from skellycam.tests.capture.night_run import SECOND
from skellycam.tests.capture.test_v4l2_hub import (
    AR0234, C922, DCXIN, GLOBAL_SHUTTER, KIYO, OV9281, HubFactory, kinds, own_children)  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub_corrupt import CorruptFeeder, CorruptHub, StepFactory, made_up, read, some
from skellycam.tests.capture.test_v4l2_shared_loop import v4l2_app

# the run reads sysfs, and two processes add lines to files: on Windows such lines and the paths are different
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the run runs on Linux only: sysfs, lines of two processes in one file")


@pytest.mark.camera_hardware
@pytest.mark.parametrize("step", STEPS)
def test_t_unx_221_the_fast_run(monkeypatch, request, step):
    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        refuse_held(os.environ)
        hub_run.one_part(request.session.items)
        results = hub_run.files_of_the_run(os.environ).results
        files = Files(results, paths_of_step(results, step)[0], TEST)
        lock = hub_run.only_run(files)
    except Refused as reason:
        pytest.fail(f"the step does not start, and it opened no camera: {reason}")
    with lock:
        try:
            problems = one_step(monkeypatch, files, step)
        except Refused as reason:
            files.record(part=step, kind="refused", reason=str(reason))
            pytest.fail(f"the step does not start, and it opened no camera: {reason}")
        except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
            capture_hardware.STOPPED.append(f"{TEST} {step}: {type(error).__name__}: {error}")
            raise
        finally:
            print(f"\n{fast_run.markdown(files.results)}\n\nThe log: {files.log_path}")
            if step[0] == "C":
                print(corrupt_cause_run.markdown(files.results))
        assert not problems, problems


def guarded_app(monkeypatch, system, found):
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    app = HardwareApp(monkeypatch)
    guard(monkeypatch, app, system, found.allowed)
    return app


def one_step(monkeypatch, files, step):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    system = V4L2System()
    found, facts = check_step(system, files.results, step)
    return fast_run.run_step(guarded_app(monkeypatch, system, found), system, found, facts, files, step)


# ----- T-UNX-222: what a step opens, and when it does not start -----

PORTS = {"2-3": GLOBAL_SHUTTER, "2-2": DCXIN, "2-4": AR0234, "1-1": OV9281, "1-5": C922}


class FastHub(CorruptHub):
    """The four cameras of the run, each straight in the computer. `room`: how many cameras at USB 3 speed can stream at one time.
    `slow`: the OV9281 has only 30 fps."""

    def __init__(self, ports=None, room=9, slow=False):
        super().__init__(ports or PORTS, calls=False)
        self.room = room
        for camera in self.cameras:
            fast = camera.port.startswith("2-")
            self.files[f"{USB_ROOT}/{camera.port}/speed"] = "5000" if fast else "480"
            rates = [(1, rate) for rate in ((30, 60, 120, 200) if camera.product == "5234" else (30, 60, 120))]
            if slow and camera.product == "2cd1":
                rates = rates[:1]
            large = (1920, 1200 if camera.card == "DECXIN Camera" else 1080, rates[:3])  # one has only 1920x1200
            camera.formats = [(MJPG, [(1280, 720, rates), *([large] if fast else [])])]

    def _streamon(self, node, handle, kind):
        with self.budget_lock:
            usb3 = [camera for camera in self.cameras if camera.port.startswith("2-") and camera is not node.camera]
            running = sum(int(self.files[self.alt_path(camera)]) != 0 for camera in usb3)
            if not node.meta and node.camera.port.startswith("2-") and running >= self.room:
                raise OSError(errno.ENOSPC, "No space left on device")
        super()._streamon(node, handle, kind)


class FastFeeder(CorruptFeeder):
    """Each image is different. `IMAGES`: port -> what makes the image of a number."""
    IMAGES = {}

    def __init__(self, system, camera, **options):
        self.image = self.IMAGES.get(camera.port, with_comment)
        super().__init__(system, camera, **options)


class FastFactory(StepFactory):
    FEEDER = FastFeeder

    def __init__(self, ports=None, faults=None, speeds=None, **hub):
        self.speeds = speeds or {}
        self.ports, self.faults, self.fast, self.rates, self.options = ports or PORTS, faults or {}, 0, [], hub
        HubFactory.__init__(self, FastHub(self.ports, **hub))

    def __setstate__(self, state):  # in a camera process
        self.__dict__.update(state)
        self.hub = FastHub(self.ports, **self.options)


@pytest.fixture(autouse=True)
def cool(monkeypatch, own_children):  # noqa: F811
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)


def checked(tmp_path, step, hub=None, free=112e9, name="r.jsonl"):
    hub = hub or FastHub()
    try:
        return check_step(hub, tmp_path / name, step, proc=str(tmp_path / "no_proc"), free=lambda folder: free)
    finally:
        assert not hub.calls, "the check of a step opened a node"


def write(path, *entries):
    files = Files(path, test=TEST)
    for entry in entries:
        files.record(**entry)


def trial(step="T1", **changes):
    return dict(kind="trial", part=step, **{**dict(mb_s=20.0, cameras=[GLOBAL, MAIN, SECOND, OV], lost=0, clock=True, disk_mb_s=917.6), **changes})


def test_t_unx_222_the_cameras_of_each_step(tmp_path):
    found, facts = checked(tmp_path, "T1")
    assert found.allowed == {"2-3": "32e4:5234", "2-2": "1bcf:2d50", "2-4": "1bcf:2d50", "1-1": "1bcf:2cd1"}
    assert set(found.neighbours) == {"1-5"} and facts["seconds"] == 60 and facts["left_out"] == []
    write(tmp_path / "r.jsonl", trial(), trial("T2", cameras=[GLOBAL, MAIN], clock=False))
    assert checked(tmp_path, "F1")[1]["seconds"] == 1800
    found, facts = checked(tmp_path, "F2")
    assert [camera.label for camera in found.cameras] == [GLOBAL, MAIN] and facts["clock"], "each long run has the clock data"
    assert set(found.neighbours) == {"2-4", "1-1", "1-5"} and facts["left_out"] == [SECOND, OV]


@pytest.mark.parametrize("change, text", [
    ({"2-3": None}, "Global-Shutter is not at 2-3. Found there: no camera"), ({"2-2": AR0234, "2-4": DCXIN}, "main-AR0234 is not at 2-2"),
    ({"2-3": KIYO}, "Global-Shutter is not at 2-3. Found there: Razer Kiyo Pro"), ({"1-1": C922, "1-5": OV9281}, "OV9281 is not at 1-1"),
    ({"1-1": None, "1-3": OV9281}, "OV9281 is not at 1-1. Found there: no camera")])
def test_t_unx_222_another_place_is_refused(tmp_path, change, text):
    ports = {port: model for port, model in {**PORTS, **change}.items() if model is not None}
    with pytest.raises(Refused) as reason:
        checked(tmp_path, "T1", FastHub(ports))
    assert text in str(reason.value), reason.value


def test_t_unx_222_when_a_step_does_not_start(monkeypatch, tmp_path):
    results = tmp_path / "r.jsonl"

    def refused(step, text, hub=None, **options):
        with pytest.raises(Refused, match=text):
            checked(tmp_path, step, hub, **options)
    refused("F9", "is no step")
    refused("F1", "needs a good trial T1")
    refused("T1", "a trial can write 15 GB", free=39e9)
    slow = FastHub()
    slow.files[f"{USB_ROOT}/2-4/speed"] = "480"
    refused("T1", "second-AR0234 at 2-4 runs at 480 Mbit/s", slow)
    for port in ("2-2", "1-5"):  # also a camera that stays closed
        hub = FastHub()
        hub.files[hub.alt_path(next(camera for camera in hub.cameras if camera.port == port))] = "8"
        refused("T1", "has the alternate setting 8", hub)
    write(results, trial(mb_s=60.0), trial("T2", mb_s=60.0, disk_mb_s=100))
    assert checked(tmp_path, "F1")[1]["seconds"] == pytest.approx(87e9 / 69e6, abs=1), "the length keeps 25 GB free"
    assert checked(tmp_path, "F1")[1]["parts"] == 1
    facts = checked(tmp_path, "F1", free=84e9)[1]
    assert (facts["parts"], facts["seconds"]) == (2, round(59e9 / 69e6)), "under 15 min, the run has two parts, each with its delete"
    assert {key: type(facts[key]) for key in ("seconds", "parts", "mb_s", "disk_mb_s")} == dict(
        seconds=float, parts=int, mb_s=float, disk_mb_s=float), "F1 of 2026-12-24 had an int, and its checks refused it"
    refused("F1", "only 2 x 7 minutes. Ask the user", free=54e9)
    refused("F2", "the disk writes 100 MB/s")
    monkeypatch.setattr(run_linux, "package_temperature", lambda: None)
    refused("T1", "the temperature")
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)
    write(results, dict(kind="out for the night", part="T1", camera=SECOND, port="2-4", code="open-failed"))
    assert [camera.label for camera in checked(tmp_path, "F1")[0].cameras] == [GLOBAL, MAIN, OV]
    write(results, dict(kind="stopped", part="T2", reason="x"))
    refused("T3", "part T2 stopped")


def test_t_unx_222_a_stop_of_one_app_holds_for_both(tmp_path):
    """F5 has two results files, and each step reads both."""
    main, second = tmp_path / "r.jsonl", tmp_path / "r-b.jsonl"
    write(main, trial())
    write(second, dict(kind="out for the night", part="T5B", camera=GLOBAL, port="2-3", code="open-failed"))
    assert [camera.label for camera in checked(tmp_path, "F1")[0].cameras] == [MAIN, SECOND, OV], "it opens a camera that failed in T5B"
    write(second, dict(kind="cleared"), dict(kind="cameras", part="T5B"))
    assert checked(tmp_path, "T5A"), "the other app of this step runs at this time"
    for step in ("T1", "F1", "F5A"):
        with pytest.raises(Refused, match="part T5B has no end line"):
            checked(tmp_path, step)
    write(second, dict(kind="stopped", part="T5B", reason="x"), dict(kind="end", part="T5B"))
    for step, name in (("F1", "r.jsonl"), ("T5A", "r.jsonl"), ("T5B", "r-b.jsonl")):
        with pytest.raises(Refused, match="part T5B stopped"):
            checked(tmp_path, step, name=name)
    write(second, dict(kind="cleared"))
    write(main, dict(kind="stopped", part="T2", reason="x"))
    with pytest.raises(Refused, match="part T2 stopped"):
        checked(tmp_path, "T5B", name="r-b.jsonl")


def test_t_unx_222_the_two_apps_of_f5(tmp_path):
    hub = FastHub()
    for port in ("2-2", "1-1"):  # the other app streams already
        hub.files[hub.alt_path(next(camera for camera in hub.cameras if camera.port == port))] = "8"
    found, _ = checked(tmp_path, "T5B", hub, name="r-b.jsonl")
    assert set(found.allowed) == {"2-3"} and set(found.neighbours) == {"1-5"}
    assert set(checked(tmp_path, "T5A")[0].allowed) == {"2-2", "2-4", "1-1"}
    with pytest.raises(Refused, match="<name>-b.jsonl"):
        checked(tmp_path, "T5B")
    write(tmp_path / "r.jsonl", trial("T5A", mb_s=40.0, cameras=[MAIN, SECOND, OV]))
    with pytest.raises(Refused, match="trial of the other app"):
        checked(tmp_path, "F5A")
    write(tmp_path / "r-b.jsonl", trial("T5B", mb_s=20.0, cameras=[GLOBAL]))
    for step, name in (("F5A", "r.jsonl"), ("F5B", "r-b.jsonl")):  # the disk holds the recordings of both
        assert checked(tmp_path, step, name=name)[1]["seconds"] == pytest.approx(87e9 / 69e6, abs=1)
    assert length_of(1.0, 112.0) == 1800 and length_of(60.0, 20.0) == 0


# ----- T-UNX-223: the checks, the delete and the clock data -----

def rows_at(period_ms, count=200, late=(), lost=(), no_time=()):
    """`late`: {row: ms}. `lost`: numbers that are not there. `no_time`: rows with no stamp."""
    late, found = dict(late), []
    for number in range(count):
        if number in lost:
            continue
        at = round((number * period_ms + late.get(number, 0)) * 1e6)
        found.append(SimpleNamespace(source_frame_number=number, missing=False, sample_ns=None if number in no_time else at, arrival_ns=at + 3_000_000))
    return found


def test_t_unx_223_the_time_between_the_images():
    good = intervals(rows_at(5.0), 200.0)
    assert good["no_time"] == 0 and good["stamp"]["fps"] == 200.0 and good["stamp"]["long"] == good["stamp"]["short"] == 0, good
    late = intervals(rows_at(5.0, late={100: 4.0}), 200.0)
    assert (late["stamp"]["long"], late["stamp"]["short"], late["stamp"]["at"]) == (1, 1, [[0.5, 9.0]]), late
    assert late["arrival"]["most_ms"] == 9.0
    lost = intervals(rows_at(5.0, lost=(50,), no_time=(70,)), 200.0)  # an image that is not there is no long interval
    assert lost["no_time"] == 1 and lost["stamp"]["long"] == 0 and lost["arrival"]["long"] == 0, lost
    assert intervals([], 60.0)["stamp"] is None


def test_t_unx_223_what_reliable_means():
    good = dict(states=["recording"], lost=0, rate=119.8, asked_fps=120.0, unexplained=0.4, stalls=dict(over=[]), corrupt=0, restore_ok=True, usb_alt_left=0)
    steps = {"a": dict(no_time=0)}
    assert reasons_of({"a": good}, steps, 60.0, 59.5, dict(more_mb=5)) == []
    for change, text in ((dict(states=["ready", "recording"]), "its states"), (dict(lost=2), "the driver lost 2"),
                         (dict(lost=None), "the driver lost None"), (dict(unexplained=3.0), "skipped 3.0 images"),
                         (dict(rate=118.7), "its rate was 118.7 fps, not 120"), (dict(rate=121.3), "its rate"), (dict(rate=None), "its rate"),
                         (dict(stalls=dict(over=[[12.5, 1900.0]])), "it stood still 1 times, [s, ms]: [[12.5, 1900.0]]"),
                         (dict(corrupt=3), "3 images are corrupt"),
                         (dict(restore_ok=None), "controls"), (dict(usb_alt_left=8), "reservation")):
        reasons = reasons_of({"a": {**good, **change}}, steps, 60.0, 60.0, None)
        assert len(reasons) == 1 and text in reasons[0], (change, reasons)
    assert reasons_of({"a": good}, {"a": dict(no_time=1)}, 60.0, 60.0, None) == ["a: 1 images have no time"]
    assert reasons_of({"a": {**good, "corrupt": 1}}, {"a": dict(no_time=3)}, 60.0, 60.0, None) == ["a: 1 images are corrupt"]
    assert reasons_of({"a": good}, steps, 60.0, 40.0, dict(more_mb=101), ["b"]) == [
        "b did not record", "it recorded 40 s of 60 s", "101 MB more memory at the end"]
    rows = "the cameras have different counts of rows: {}"
    assert reasons_of({"a": good}, steps, 60.0, 60.0, None, (), [rows, "a: not true: the driver lost no buffer"]) == [rows], (
        "a problem of the checks is a reason. The base check counts the losses from the open to the close, so it is none")


def rate_rows(fps, seconds, skip=()):
    """The rows of a camera at `fps`. `skip`: the numbers of the images that are not in the recording."""
    return [SimpleNamespace(source_frame_number=number, arrival_ns=round(number / fps * 1e9)) for number in range(round(fps * seconds))
            if number not in skip]


def test_t_unx_223_the_rates_explain_the_skipped_images():
    """N4 of 2026-12-24: 252 images skipped in 1800 s with no loss, because the AR0234 is slower than the OV9281."""
    slow, fast = rate_rows(29.946, 1800), rate_rows(30.0862, 1800, skip=range(100, 54000, 214))
    assert len(fast) == pytest.approx(len(slow), abs=2)
    found = losses({"slow": slow, "fast": fast}, {"slow": 0, "fast": 0})
    assert found["fast"]["not_in_a_row"] > 250 and abs(found["fast"]["unexplained"]) < 2 and found["slow"]["unexplained"] == 0, found
    assert found["fast"]["rate"] == pytest.approx(30.0862, abs=0.001)
    hole = range(1000, 1010)  # the app stood still: each camera skips images, and no rate explains that
    found = losses({"slow": rate_rows(29.946, 1800, skip=hole), "fast": rate_rows(30.0862, 1800, skip={*range(100, 54000, 214), *hole})},
                   {"slow": 0, "fast": 0})
    assert found["slow"]["unexplained"] == 10 and found["fast"]["unexplained"] > 8, found
    found = losses({"slow": rate_rows(29.946, 1800, skip=hole)}, {"slow": 10})
    assert found["slow"]["unexplained"] == 0 and found["slow"]["lost"] == 10, "an image that the driver lost is not skipped by the app"
    assert losses({"a": rate_rows(150.0, 10)}, {"a": 0})["a"]["rate"] == pytest.approx(150.0, abs=0.1)
    assert losses({"a": []}, {"a": None})["a"]["rate"] is None


def test_t_unx_223_a_camera_that_stands_still_is_not_reliable():
    """Nine times 1.9 s with no image and no jump of the numbers: a stall needs 2 s, the rate falls by less than 1 %, and the lower rate
    explains the skipped images of the other cameras. Only the time between two images shows it."""
    def rows(still=(), skip=()):
        found, at = [], 0.0
        for number in range(120 * 1800):
            at += 1900.0 if number in still else 1000 / 120
            if number not in skip:
                found.append(SimpleNamespace(source_frame_number=number, sample_ns=round(at * 1e6), arrival_ns=round(at * 1e6)))
        return found
    still = range(20000, 200000, 20000)
    slow = rows(still)
    one = losses({"a": slow, "b": rows()}, {"a": 0, "b": 0})["a"]
    assert len(still) == 9 and abs(one["rate"] / 120 - 1) < fast_run.RATE_LIMIT and one["unexplained"] == 0
    found = fast_run.stalls(slow, 120.0)["over"]
    assert len(found) == 9 and found[0][1] == pytest.approx(1900, abs=1), found
    beside = fast_run.stalls(rows(still, skip={number - 1 for number in still}), 120.0)["over"]
    assert len(beside) == 9, "the app skipped the image before the pause"
    skipped = fast_run.stalls(rows(skip=range(1000, 1050)), 120.0)
    assert skipped["over"] == [] and skipped["longest"][1] == 8.3, "skipped images are no pause of the camera"


@pytest.mark.parametrize("fps, limit", [(30, 100.0), (60, 50.0), (120, 33.3), (200, 30.0)])
def test_t_unx_223_an_image_can_be_as_late_as_in_the_night(fps, limit):
    """15 ms late at 30 fps was a good run. At 200 fps this is 4 periods."""
    def found(late_ms):
        times = [number * 1000 / fps + (late_ms if number == 50 else 0) for number in range(100)]
        return fast_run.stalls([SimpleNamespace(source_frame_number=number, sample_ns=round(at * 1e6), arrival_ns=0)
                                for number, at in enumerate(times)], fps)
    fps = float(fps)
    good, over = found(15.4), found(limit - 1000 / fps + 1)
    assert good["over"] == [] and good["limit_ms"] == limit and good["longest"] == pytest.approx([50 / fps + 0.015, 1000 / fps + 15.4], abs=0.06), good
    assert len(over["over"]) == 1 and found(limit - 1000 / fps - 1)["over"] == [], over


def test_t_unx_223_the_steps_of_a_slow_pass(monkeypatch, tmp_path):
    clock = SimpleNamespace(now=0)
    monkeypatch.setattr(fast_run.time, "perf_counter_ns", lambda: clock.now)

    def spend(ms):
        clock.now += round(ms * 1e6)
    now = {}
    loop = SimpleNamespace(gate_total_ns=0, read_total_ns=0, ring_writer=SimpleNamespace(write=lambda: spend(now.get("ring", 0))),
                           take=SimpleNamespace(give=lambda: spend(now.get("recorder", 0))),
                           _log_drops=lambda: spend(now.get("log", 0)),
                           _publish_diagnostics=lambda: spend(now.get("diagnostics", 0)), _check_updates=lambda: spend(now.get("updates", 0)))
    loop._process = lambda frame: (loop.take.give(), loop.ring_writer.write(), loop._log_drops(), spend(now.get("other", 0)))
    data = fast_run.PassData(loop, tmp_path / "p.bin", 1e9 / 120)
    source = SimpleNamespace(set_controls=lambda values: spend(now["control"]))
    data.watch_controls(source)

    def one(number, **steps):
        now.clear()
        now.update(steps)
        loop._publish_diagnostics()
        loop._check_updates()
        if "control" in steps:
            source.set_controls({})
        for name in ("gate", "camera"):
            before = clock.now
            spend(steps.get(name, 0))
            key = "gate_total_ns" if name == "gate" else "read_total_ns"
            setattr(loop, key, getattr(loop, key) + clock.now - before)
        loop._process(SimpleNamespace(source_frame_number=number))
    one(0, camera=8)
    one(1, camera=7, recorder=1)
    one(2, camera=1, recorder=10, ring=1)
    one(3, gate=12, camera=1)
    one(4, camera=2, control=11)
    one(5, camera=20, log=15)
    for number in range(6, 200):
        one(number, gate=8, other=0.45)  # a camera that waits for a slower one: 1.4 % over its period
    data.file.close(time.monotonic() + 5)
    rows = fast_run.read_passes(tmp_path / "p.bin")
    assert [row["number"] for row in rows] == [2, 3, 4, 5], "an image in time has a row"
    assert rows[0]["recorder"] == 10000 and rows[0]["ring"] == 1000 and rows[0]["total"] == 12000 and rows[1]["gate"] == 12000, rows
    assert rows[2]["beside"] == rows[2]["other"] == 11000 and rows[0]["beside"] == 0 and rows[3]["log"] == 15000 and rows[3]["other"] == 0, rows
    span = [SimpleNamespace(source_frame_number=number, arrival_ns=number * 8_000_000) for number in range(1, 7)]  # the CSV has its own zero
    facts = fast_run.pass_facts(tmp_path / "p.bin", span)
    assert facts["slow"] == 4 and facts["by_step"] == dict(recorder=1, gate=1, other=1, camera=1), facts
    assert facts["longest"][0] == [0.032, 35.0, "camera", 20.0, 0.0], facts
    assert fast_run.pass_facts(tmp_path / "p.bin", span[:3])["slow"] == 2, "a pass after the recording counts"
    with (tmp_path / "p.bin").open("ab") as file:
        file.write(b"half")  # the process ended in a write
    assert len(fast_run.read_passes(tmp_path / "p.bin")) == 4
    assert fast_run.pass_facts(tmp_path / "none", span)["slow"] is None, "not measured is not 0"


def test_t_unx_223_both_files_of_a_camera_share_one_second_at_the_close(monkeypatch, tmp_path):
    """The main process waits 3 s for a camera process, then it ends it by force: a slow disk must not use up that time."""
    monkeypatch.setattr(fast_run.RowFile, "_write", lambda self: time.sleep(6))
    loop = SimpleNamespace(gate_total_ns=0, read_total_ns=0, ring_writer=SimpleNamespace(write=None), take=SimpleNamespace(give=None),
                           _publish_diagnostics=None, _check_updates=None, _log_drops=None, _process=None)
    monkeypatch.setattr(fast_run, "loop_of_this_call", lambda: loop)
    closed = []
    stamps = SimpleNamespace(model=SimpleNamespace(add=None, rejected=0, pairs=[]), add_meta=None, _parts={})
    source = SimpleNamespace(_stamps=stamps, _on_buffer=lambda *a: None, _read_meta=None, set_controls=None, close=lambda: closed.append(1))
    config = SimpleNamespace(camera_id="a", framerate=120)
    fast_run.clocked_source(lambda config: source, tmp_path, 1, {"a": "cam"}, True, config)
    source._on_buffer(None, None, SimpleNamespace(sequence=1, flags=0, timestamp=SimpleNamespace(tv_sec=1, tv_usec=1)), 5)
    loop.pass_data.file.add(b"row")
    began = time.monotonic()
    source.close()
    assert closed == [1] and 0.9 < time.monotonic() - began < 1.6
    assert (tmp_path / "clock-1-cam.json").exists() and (tmp_path / "passes-1-cam.bin").exists()


def test_t_unx_223_the_images_with_a_fault_stay(tmp_path):
    images = [b"image %03d" % number for number in range(100)]
    (tmp_path / "v").write_bytes(b"".join(images))
    rows = [SimpleNamespace(byte_offset=9 * number, byte_size=9) for number in range(100)]

    def keep(at, room=20):
        folder = tmp_path / f"kept{len(list(tmp_path.iterdir()))}"
        count = fast_run.keep_faulty(tmp_path / "v", rows, at, folder, "cam", room)
        names = {path.name: path.read_bytes() for path in folder.iterdir()}
        assert len(names) == count
        return names
    assert keep([["black", 50]]) == {f"cam-row-{number}.jpg": images[number] for number in (49, 50, 51)}
    assert set(keep([["black", 0], ["repeated", 99]])) == {f"cam-row-{number}.jpg" for number in (0, 1, 98, 99)}
    assert len(keep([["black", 3 * number] for number in range(20)])) == 20 and len(keep([["black", 50]], room=1)) == 1
    assert keep([["black", 50]], room=0) == {}


def test_t_unx_223_the_heat_counts_until_it_is_cool_for_10_s():
    def ends(values, near=()):
        limit = HeatLimit(60.0)
        return next((at for at, value in enumerate(values) if limit.over(float(at), value, near)), None)
    assert ends([100.0] * 100) == 61 and ends([99.9] * 200) is None and ends([None] * 100) == 61 and ends([50.0] * 100, ["SEN2"]) == 61
    assert ends(([100.0] * 9 + [99.0]) * 20) == 61, "one reading below 100 C starts the time again"
    assert ends(([100.0] * 50 + [96.0] * 9) * 5) == 61
    assert ends(([100.0] * 50 + [96.0] * 11) * 5) is None, "10 s below 97 C end the hot time"
    assert ends(([100.0] * 50 + [98.0] * 11) * 5) == 61


def test_t_unx_223_black_broken_and_repeated_images(tmp_path):
    normal, black = synthetic_jpeg(1280, 720), synthetic_jpeg(1280, 720, 0)
    assert len(black) < len(normal) / 2

    def faults(images, missing=()):
        rows, at = [], 0
        for number, data in enumerate(images):
            rows.append(SimpleNamespace(missing=number in missing, byte_offset=at, byte_size=len(data)))
            at += len(data)
        (tmp_path / "v").write_bytes(b"".join(images))
        return image_faults(tmp_path / "v", rows, (1280, 720), 60.0)
    images = [with_comment(normal, 100 + number) for number in range(130)]
    assert faults(images) == dict(decoded=3, black=0, broken=0, repeated=0, at=[])
    bad = list(images)
    bad[7], bad[60], bad[90] = black, b"\xff\xd8" + bytes(len(images[0]) - 2), black
    bad[91] = with_comment(black, 1)
    found = faults(bad)
    assert (found["black"], found["broken"], found["repeated"]) == (3, 1, 0), found
    bad[31] = bad[30]
    assert faults(bad)["repeated"] == 1 and ["repeated", 31] in faults(bad)["at"]
    assert faults(bad, missing=(7, 30, 90, 91, 60))["at"] == [], "the black image of a lost one is no fault"
    assert faults([synthetic_jpeg(640, 480)] * 1)["broken"] == 1, "another size"
    assert faults([])["decoded"] == 0


def test_t_unx_223_the_watch_reads_seldom_in_a_recording():
    reads = []
    camera = SimpleNamespace(label="a", camera_id="a", alt_path="x")
    watch = hub_run.Watch(SimpleNamespace(group_or_none=lambda: None),
                          SimpleNamespace(read_text=lambda path: reads.append(path) or "0"), [camera])
    try:
        time.sleep(0.2)
        assert len(reads) > 5
        watch.pace(60.0)
        time.sleep(0.1)
        before = len(reads)
        time.sleep(0.3)
        assert len(reads) == before
        watch.pace(watch.PERIOD_S)
        time.sleep(0.2)
        assert len(reads) > before + 5, "a slow read must not delay the look at the close"
    finally:
        watch.stop()
    assert not watch._thread.is_alive()


def recording(tmp_path, name="T1-1"):
    folder = tmp_path / name
    (folder / "take" / "synchronized_videos").mkdir(parents=True)
    (folder / "take" / "recording_manifest.json").write_text("{}")
    (folder / "take" / "synchronized_videos" / "a.csv").write_text("frame\n0\n")
    (folder / "take" / "synchronized_videos" / "a.mkv").write_bytes(b"v" * 100)
    return folder


def test_t_unx_223_the_delete_takes_only_the_folder_of_the_run(tmp_path):
    other, person = recording(tmp_path, "old"), tmp_path / "person"
    person.mkdir()
    (person / "keep").write_text("x")
    folder = recording(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(folder)
    deep = recording(tmp_path / "deep")
    for path, made in ((other, [folder]), (link, [link]), (deep, [deep]), (tmp_path, [tmp_path]), (tmp_path / "none", [tmp_path / "none"]),
                       (tmp_path / "x" / ".." / "T1-1", [folder])):
        with pytest.raises(ValueError, match="is not a recording of this run"):
            delete_recording(path, tmp_path, made)
    inside = folder / "take" / "to the person"
    inside.symlink_to(person)
    with pytest.raises(ValueError, match="has a link"):
        delete_recording(folder, tmp_path, [folder])
    assert (folder / "take" / "synchronized_videos" / "a.mkv").exists() and (person / "keep").exists()
    inside.unlink()
    assert delete_recording(folder, tmp_path, [folder]) == 110 and not folder.exists()
    assert other.exists() and deep.exists() and (person / "keep").exists()


def test_t_unx_223_the_timing_files_stay(monkeypatch, tmp_path):
    folder = recording(tmp_path)
    names = keep_the_timing(folder, tmp_path / "kept")
    assert names == ["take/recording_manifest.json", "take/synchronized_videos/a.csv"]
    assert (tmp_path / "kept" / names[1]).read_text() == "frame\n0\n" and not list((tmp_path / "kept").rglob("*.mkv"))
    with monkeypatch.context() as broken:
        broken.setattr(fast_run.shutil, "copyfile", lambda path, target: target.write_text("cut"))
        with pytest.raises(OSError, match="is not equal"):
            keep_the_timing(folder, tmp_path / "kept2")
    (folder / "take" / "synchronized_videos" / "a.csv").unlink()
    with pytest.raises(OSError, match="no CSV file"):
        keep_the_timing(folder, tmp_path / "kept3")


def test_t_unx_223_the_speed_of_the_disk_leaves_no_file(tmp_path):
    assert fast_run.disk_speed(tmp_path, 16) > 0 and not list(tmp_path.iterdir())


# ----- T-UNX-224: the steps through the app, on the fake -----

def dry_fast(monkeypatch, tmp_path, step, factory=None, on_run=None, workers="process", name="r.jsonl", seconds=2.0, parts=1, **options):
    """(the problems, the lines of the results, the factory) of one step on the fake. `workers="thread"` only for a test that reaches
    into the fake: four fake cameras in one process keep no steady rate, and the product then refuses some of them at their start.
    `seconds` and `parts` set the limits of `check_step`, so the run takes each value as the check makes it."""
    if workers == "thread":
        monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)
    tmp_path.mkdir(exist_ok=True)
    factory, results = factory or FastFactory(), tmp_path / name
    files = Files(results, paths_of_step(results, step)[0], TEST)
    factory.hub.calls.clear()
    with monkeypatch.context() as short:
        for limit, value in (("TRIAL_S", seconds), ("LONG_S", seconds), ("LEAST_S", seconds + parts - 1)):
            short.setattr(fast_run, limit, value)
        found, facts = checked(tmp_path, step, factory.hub, name=name)
    ours = {camera.camera_id for camera in found.cameras}
    factory.infos = [info.model_copy(update=dict(modes_read=info.camera_id in ours)) for info in factory.infos]
    with made_up(factory) as time_of_machine, v4l2_app(monkeypatch, factory, workers=workers) as app:
        time_of_machine.watch(app)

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
        problems = fast_run.run_step(app, factory.hub, found, facts, files, step, on_run=started, kernel=lambda since: [], **{**dict(
            settle_s=0.5, sample_s=0.3, tick_s=0.1, gap_s=0.0, limit_s=20.0, free_s=0.5, free=lambda folder: 112e9,
            temperature=lambda: 50.0, zones=lambda: [], screen=lambda: True, disk=lambda folder: 900.0), **options})
    assert not any(node.streaming for node in factory.hub.nodes.values()) and factory.hub.handles == {}, "a node is open"
    return problems, read(results), factory


def answer(own, kind, other, *entries):
    """The other app: when the file `own` has a new line `kind`, add `entries` to the file `other`."""
    before = len(kinds(read(own), kind)) if own.exists() else 0

    def wait():
        end = time.monotonic() + 15
        while time.monotonic() < end:
            if own.exists() and len(kinds(read(own), kind)) > before:
                return write(other, *entries)
            time.sleep(0.05)
    threading.Thread(target=wait, daemon=True).start()


def folders(tmp_path):
    return sorted(path.name for path in tmp_path.iterdir() if path.is_dir() and path.name != "kept")


@pytest.mark.capture_timing
def test_t_unx_224_a_trial_with_camera_processes(monkeypatch, tmp_path):
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", seconds=3.0)
    (take,), (fast,), (gone,), (last,) = (kinds(lines, kind) for kind in ("take", "fast take", "deleted", "trial"))
    assert problems == [] and set(take["cameras"]) == {GLOBAL, MAIN, SECOND, OV}, (problems, take)
    assert last["cameras"] == list(take["cameras"]) and last["clock"] is True and last["disk_mb_s"] == 900 and last["mb_s"] > 0, last
    assert fast["reliable"] is (fast["reasons"] == []) and fast["cpu"][2] > 0 and fast["heat_c"] == [50.0] * 3, fast
    for label, one in fast["intervals"].items():
        assert one["asked_ms"] == 16.6667 and 55 < one["stamp"]["fps"] < 65, (label, one)
    assert folders(tmp_path) == [] and gone["gb"] >= 0, "the recording is deleted"
    place = tmp_path / "kept" / fast["folder"]
    assert len(list(place.rglob("*.csv"))) == 4 and not list(place.rglob("*.mkv")), list(place.rglob("*"))
    for label in take["cameras"]:
        rows, facts = read_clock(place / f"clock-1-{label}.bin"), fast["clock"][label]
        assert facts["rows"] == len(rows) > 150 and facts["pairs"] > 100 and facts["refused"] == 0 and facts["cost_us"] > 0, facts
        assert all(b[0] == a[0] + 1 and b[1] > a[1] for a, b in zip(rows, rows[1:])) and sum(row[3] >= 0 for row in rows) > 100
        assert set(fast["passes"][label]) == {"slow", "by_step", "longest"}, "the timer is in the camera process"
        assert (place / f"passes-1-{label}.bin").exists() and fast["passes"][label]["slow"] == sum(fast["passes"][label]["by_step"].values()), fast["passes"]
    text = fast_run.markdown(tmp_path / "r.jsonl")
    assert "the longest time between two images" in text and "not measured" not in text, text
    del fast["passes"], fast["screen"]
    for one in fast["losses"].values():
        del one["stalls"]
    (tmp_path / "old.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines))
    assert "- T1: " in fast_run.markdown(tmp_path / "old.jsonl"), "the lines of the trials of 769f835e"
    log = paths_of_step(tmp_path / "r.jsonl", "T1")[0].read_text()
    assert "recording: 0 s, 50.0 C, CPU" in log and f"{GLOBAL} recording" in log and "lost 0" in log, log
    assert checked(tmp_path, "F1")[1]["seconds"] == 1800


@pytest.mark.capture_timing
def test_t_unx_224_lost_images_in_the_trial_give_a_trial_with_no_clock_data(monkeypatch, tmp_path):
    def lose(run):
        real = run._lost
        run._lost = lambda names, new_counts=False: {label: lost + (2 if new_counts and run.clock else 0)
                                                     for label, lost in real(names, new_counts).items()}
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(room=2), on_run=lose, workers="thread")
    first, second = kinds(lines, "fast take")
    out = [entry["for_good"] for entry in kinds(lines, "left out") if entry["for_good"]]
    assert out == [[SECOND]] and first["cameras"] == second["cameras"] == [GLOBAL, MAIN, OV], "the second trial starts what the first one kept"
    assert first["lost"] >= 6 and first["reliable"] is False and f"{GLOBAL}: the driver lost 2 images in the recording" in first["reasons"], first
    assert all(one["slow"] is not None for one in second["passes"].values()), "the slow passes are measured also with no clock data"
    assert second["clock"] is None and second["lost"] == 0 and kinds(lines, "trial")[0]["clock"] is False, lines
    assert len(kinds(lines, "deleted")) == 2 and folders(tmp_path) == [], problems
    monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.5)
    write(tmp_path / "r.jsonl", dict(part="T5A", kind="ready", number=1))
    answer(tmp_path / "r-b.jsonl", "ready", tmp_path / "r.jsonl", dict(part="T5A", kind="recording", number=1))
    _, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", workers="thread", on_run=lose, name="r-b.jsonl")  # F5: no second trial beside the other app
    assert len(factory.rates) == 1 and kinds(lines, "trial")[0]["clock"] is True, (factory.rates, lines)


@pytest.mark.capture_timing
def test_t_unx_224_a_machine_that_stands_still_costs_no_row(monkeypatch, tmp_path):
    held, factory = [], FastFactory()

    def on_run(run):
        start = run.app.record_start

        def record_start(folder):
            answer_ = start(folder)
            held.append(factory.made_up.hold_the_machine(os.getpid(), *(child.pid for child in multiprocessing.active_children())))
            return answer_
        run.app.record_start = record_start
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", factory, on_run=on_run)
    assert all(one.wait(10) == 0 for one in held)
    take = kinds(lines, "fast take")[-1]
    assert problems == [], (problems, kinds(lines, "take"))
    assert min(one["arrival"]["most_ms"] for one in take["intervals"].values()) > 95, "the machine did not stand still"


@pytest.mark.capture_timing
@pytest.mark.parametrize("room, cameras", [(2, [GLOBAL, MAIN, OV]), (1, [GLOBAL, OV])])
def test_t_unx_224_a_refusal_for_bandwidth_takes_the_next_smaller_set(monkeypatch, tmp_path, room, cameras):
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(room=room), workers="thread")
    out = [entry for entry in kinds(lines, "left out") if entry["for_good"]]  # a slow fake camera gets one more start
    assert [entry["for_good"] for entry in out] == [[SECOND], [MAIN]][:3 - room] and out[0]["cameras"], out
    assert all(why["code"] == "usb-bandwidth" for entry in out for why in entry["cameras"].values()), out
    assert kinds(lines, "trial")[0]["cameras"] == cameras and problems == [], (problems, lines)
    assert f"{SECOND} did not record" in kinds(lines, "fast take")[0]["reasons"]
    found, facts = checked(tmp_path, "F1")
    assert [camera.label for camera in found.cameras] == cameras and SECOND in facts["left_out"]


@pytest.mark.capture_timing
def test_t_unx_249_in_use_or_no_bandwidth(monkeypatch, tmp_path):
    """Windows can give one code for both. While another camera of the set streams, it can be the bandwidth: the next smaller set starts, and
    the camera can open again in the next step. Here `EBUSY` stands in for that code."""
    real = FastHub._streamon

    def busy(hub, *arguments):
        try:
            real(hub, *arguments)
        except OSError as error:
            raise OSError(errno.EBUSY, "Device or resource busy") from error
    monkeypatch.setattr(FastHub, "_streamon", busy)
    monkeypatch.setattr(run_linux, "refused_for_bandwidth", lambda code, native_code, others_stream: native_code == errno.EBUSY and others_stream)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(room=2), workers="thread")
    assert not kinds(lines, "out for the night") and kinds(lines, "trial")[0]["cameras"] == [GLOBAL, MAIN, OV], (problems, lines)
    assert len(checked(tmp_path, "T2")[0].cameras) == 4, "the next step tries each camera again"


@pytest.mark.capture_timing
def test_t_unx_249_a_mode_that_is_gone_stays_a_reason(monkeypatch, tmp_path):
    """The profile gives the camera this mode, so a camera that does not have it is a fault."""
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(slow=True), workers="thread")
    one = kinds(lines, "fast take")[0]
    assert problems == [] and one["reliable"] is False and one["without"] == {} and f"{OV} did not record" in one["reasons"], (problems, one)
    write(tmp_path / "f" / "r.jsonl", trial())
    _, lines, _ = dry_fast(monkeypatch, tmp_path / "f", "F1", FastFactory(slow=True), workers="thread")
    assert f"{OV} did not record" in kinds(lines, "fast take")[0]["reasons"], "it was in the trial"


def test_t_unx_249_a_camera_whose_controls_are_not_back_stays_closed(tmp_path):
    hub = FastHub()
    write(tmp_path / "r.jsonl", trial("T4"))
    found, facts = check_step(hub, tmp_path / "r.jsonl", "T1", proc=str(tmp_path / "no_proc"), free=lambda folder: 112e9, not_back={MAIN})
    assert MAIN not in [camera.label for camera in found.cameras] and facts["left_out"] == facts["closed"] == [MAIN]
    with pytest.raises(Refused, match=f"the controls of {MAIN} are not back"):
        check_step(hub, tmp_path / "r.jsonl", "C4", proc=str(tmp_path / "no_proc"), free=lambda folder: 112e9, not_back={MAIN})


@pytest.mark.capture_timing
def test_t_unx_249_the_verdict_names_a_camera_that_stayed_closed(monkeypatch, tmp_path):
    """Also a long run after its controls are back: the trial had no such camera, so the run has none."""
    real, not_back = check_step, {MAIN}
    monkeypatch.setitem(globals(), "check_step", lambda *arguments, **options: real(*arguments, **options, not_back=set(not_back)))
    why = f"{MAIN} stayed closed, because its controls were not back"
    _, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", workers="thread")
    one = kinds(lines, "fast take")[0]
    assert one["reliable"] is False and one["reasons"][0] == why and why in fast_run.markdown(tmp_path / "r.jsonl"), one
    assert kinds(lines, "trial")[0]["closed"] == [MAIN]
    not_back.clear()
    facts = checked(tmp_path, "F1")[1]
    assert facts["closed"] == [MAIN] and checked(tmp_path, "T1")[1]["closed"] == [], "a new trial has each camera again"


def test_t_unx_249_the_least_mode():
    def mode(width, height, *rates):
        return dict(width=width, height=height, framerates=list(rates))
    assert hub_run.least_mode([mode(640, 480, 30.0), mode(1920, 1080, 30.0, 60.0), mode(1280, 720, 15.0, 60.0, 30.00003)]) == (1280, 720, 30.00003)
    assert hub_run.least_mode([mode(1280, 720, 60.0, 120.0)]) == (1280, 720, 60.0), "a camera needs no mode at 30 fps"
    assert hub_run.least_mode([mode(1280, 720, 25.0), mode(640, 480, 60.0)]) is None


@pytest.mark.capture_timing
def test_t_unx_224_the_modes_of_each_step(monkeypatch, tmp_path):
    seen = {}

    def only_the_modes(run):
        run._recording = lambda part, number: seen.update({part: run.configs})
    write(tmp_path / "r.jsonl", trial("T4"))
    for step in ("T3", "F4", "T5A"):
        dry_fast(monkeypatch, tmp_path, step, on_run=only_the_modes, workers="thread")
    dry_fast(monkeypatch, tmp_path, "T5B", workers="thread", on_run=only_the_modes, name="r-b.jsonl")

    def modes(step):
        return {label: (config.resolution.width, config.resolution.height, config.framerate) for label, config in seen[step].items()}
    assert modes("F4") == {GLOBAL: (1920, 1080, 120), MAIN: (1920, 1080, 120), SECOND: (1920, 1200, 120), OV: (1280, 720, 120)}
    assert set(modes("T3").values()) == {(1920, 1080, 60), (1920, 1200, 60), (1280, 720, 60)}
    assert modes("T5A") == dict.fromkeys((MAIN, SECOND, OV), (1280, 720, 120)) and modes("T5B") == {GLOBAL: (1280, 720, 200)}
    assert {label: config.exposure_mode for label, config in seen["F4"].items()} == {
        GLOBAL: "CAMERA", MAIN: "MANUAL", SECOND: "MANUAL", OV: "MANUAL"}
    _, lines, _ = dry_fast(monkeypatch, tmp_path / "slow", "T1", FastFactory(slow=True), on_run=only_the_modes, workers="thread")
    assert "no mode 1280x720 at 60 fps. It has 1280x720@30" in kinds(lines, "left out")[0]["cameras"][OV]
    assert set(seen["T1"]) == {GLOBAL, MAIN, SECOND}


@pytest.mark.capture_timing
def test_t_unx_224_the_heat_ends_the_recording(monkeypatch, tmp_path):
    write(tmp_path / "r.jsonl", trial())
    for name, options in (("hot", dict(temperature=lambda: 100.0)), ("unknown", dict(temperature=lambda: None)),
                          ("board", dict(zones=lambda: ["the zone SEN2 at 96 C"]))):
        folder = tmp_path / name
        folder.mkdir()
        write(folder / "r.jsonl", trial())
        problems, lines, _ = dry_fast(monkeypatch, folder, "F1", seconds=30.0, hot_s=0.5, **options)
        assert any("it was hot for more than 0.5 s" in text for text in problems), problems
        fast, = kinds(lines, "fast take")
        assert len(kinds(lines, "trial")) == 1, "the line of this test only"
        assert fast["seconds"] < 10 and any("s of 30 s" in text for text in fast["reasons"]) and folders(folder) == [], fast
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "F1", hot_s=0.5, temperature=lambda: 99.9,
                                  zones=lambda: ["the zone x86_pkg_temp at 99.9 C"])
    assert problems == [], "99.9 C ended the run"
    _, lines, _ = dry_fast(monkeypatch, tmp_path / "trial", "T1", seconds=30.0, hot_s=0.5, temperature=lambda: 100.0)
    assert kinds(lines, "fast take") and not kinds(lines, "trial"), "a trial that the heat ended is no good trial"


@pytest.mark.capture_timing
def test_t_unx_224_an_unexpected_fault_keeps_the_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(night_run, "player_reads", lambda folder: dict(error="broken"))
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1")
    kept = folders(tmp_path)  # fake cameras in one process can skip images: then a second trial comes
    assert len(kept) == len(kinds(lines, "fast take")), kept
    assert any("the reader of the player fails" in text for text in problems) and not kinds(lines, "deleted"), problems
    assert all(len(list((tmp_path / folder).rglob("*.mkv"))) == 4 for folder in kept) and "stays, because of" in paths_of_step(tmp_path / "r.jsonl", "T1")[0].read_text()

    def broken(*_, **__):
        raise KeyError("rows of the file")
    monkeypatch.setattr(night_run, "check_camera", broken)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path / "two", "T1")
    assert problems == ["the checks failed, so the recording stays: KeyError: 'rows of the file'"] and len(folders(tmp_path / "two")) == 1
    assert not kinds(lines, "trial") and not kinds(lines, "stopped")


@pytest.mark.capture_timing
def test_t_unx_224_corrupt_images_are_a_result(monkeypatch, tmp_path):
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(faults={"2-2": some}))
    fast = kinds(lines, "fast take")[0]  # with all fake cameras in one process, the app can skip images: then a second trial comes
    assert any(text.startswith(f"{MAIN}: ") and "images are corrupt" in text for text in fast["reasons"]) and problems == [], (problems, fast)
    assert folders(tmp_path) == []


@pytest.mark.capture_timing
def test_t_unx_224_f5a_waits_for_the_camera_of_f5b_and_ends_after_it(monkeypatch, tmp_path):
    mine, others = tmp_path / "r.jsonl", tmp_path / "r-b.jsonl"

    def other_app(run):
        def ends():
            time.sleep(2.5)
            write(others, dict(part="T5B", kind="recorded"))
            time.sleep(1.0)
            write(others, dict(part="T5B", kind="cameras closed"))
        real = run.app.record_start

        def start(folder):
            threading.Thread(target=ends).start()
            return real(folder)
        run.app.record_start = start
        answer(mine, "ready", others, dict(part="T5B", kind="ready", number=1))
    write(others, dict(part="T5B", kind="ready", number=1), dict(part="T5B", kind="end", seconds=1, problems=[]))  # of an earlier run
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T5A", on_run=other_app, seconds=2.0)
    fast, = kinds(lines, "fast take")
    assert problems == [] and 2.1 < fast["seconds"] < 15 and not any("it recorded" in text for text in fast["reasons"]), fast
    times = {line["kind"]: line["utc"] for line in [*lines, *read(others)]}
    assert times["ready"] < times["recording"], "it recorded before the camera of the other app was ready"
    assert times["recorded"] < times["cameras closed"] < times["close"], "a camera stopped before both recordings ended"
    monkeypatch.setattr(fast_run, "PEER_S", 1.0)  # the other app never starts
    monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.5)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path / "alone", "T5A", seconds=0.5)
    assert problems[0] == "step T5A ended: the other app wrote no line 'ready' in 1 s" and not kinds(lines, "recording"), problems
    assert problems[1:] == ["the other app did not stop its camera in 0.5 s"], problems


@pytest.mark.capture_timing
def test_t_unx_224_f5b_starts_after_f5a_and_records_after_it(monkeypatch, tmp_path):
    monkeypatch.setattr(fast_run, "PEER_S", 1.5)
    monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.5)
    mine, others = tmp_path / "r-b.jsonl", tmp_path / "r.jsonl"
    write(others, dict(part="T5A", kind="ready", number=1), dict(part="T5A", kind="end", seconds=1, problems=[]))
    problems, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", workers="thread", name=mine.name)
    assert problems == ["step T5B ended: the other app wrote no line 'ready' in 1.5 s"] and factory.rates == [], (problems, factory.rates)
    write(others, dict(part="T5A", kind="ready", number=1))
    problems, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", workers="thread", name=mine.name)  # F5A does not record
    assert problems == ["step T5B ended: the other app wrote no line 'recording' in 1.5 s"] and not kinds(lines, "recording"), problems
    write(others, dict(part="T5A", kind="ready", number=1))
    answer(mine, "ready", others, dict(part="T5A", kind="leaving"))
    problems, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", workers="thread", name=mine.name)
    assert problems == ["step T5B ended: the other app ended before its line 'recording'"], problems
    write(others, dict(part="T5A", kind="ready", number=1))
    answer(mine, "ready", others, dict(part="T5A", kind="recording", number=1))
    _, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", workers="thread", name=mine.name)
    assert factory.rates == [("2-3", 200.0)] and kinds(lines, "fast take")[-1]["cameras"] == [GLOBAL]
    assert kinds(lines, "recording")[-1]["utc"] > kinds(read(others), "recording")[-1]["utc"], "F5B recorded first"


@pytest.mark.capture_timing
@pytest.mark.parametrize("error", ["refused", "Ctrl-C", "stopped"])
def test_t_unx_224_f5a_with_an_error_waits_for_the_global_shutter(monkeypatch, tmp_path, error):
    """Each camera that stops can damage an image of the Global Shutter, and its bandwidth can block the stop."""
    mine, others, app_closed = tmp_path / "r.jsonl", tmp_path / "r-b.jsonl", []
    raised = {"Ctrl-C": KeyboardInterrupt, "stopped": Stopped}  # `Stopped`: a camera hangs, and the app closes with no `_close`

    def other_app(run):
        def record_start(folder):
            if error in raised:
                raise raised[error]("by the test")
            return SimpleNamespace(status_code=500, text="refused by the test")
        real_close = run.app.close

        def close():
            app_closed.append(hub_run._utc())
            real_close()

        def closes():
            end = time.monotonic() + 30
            while time.monotonic() < end and not kinds(read(mine), "leaving"):
                time.sleep(0.05)
            time.sleep(0.5)
            write(others, dict(part="T5B", kind="cameras closed"))
        run.app.record_start, run.app.close = record_start, close
        answer(mine, "ready", others, dict(part="T5B", kind="ready", number=1))
        threading.Thread(target=closes, daemon=True).start()
    if error in raised:
        with pytest.raises(raised[error]):
            dry_fast(monkeypatch, tmp_path, "T5A", on_run=other_app)
    else:
        problems, _, _ = dry_fast(monkeypatch, tmp_path, "T5A", on_run=other_app)
        assert len(problems) == 1 and "the record start gave 500" in problems[0], problems
    lines = read(mine)
    first_close = min([line["utc"] for line in kinds(lines, "close")] + app_closed)
    other_closed = kinds(read(others), "cameras closed")[0]["utc"]
    assert kinds(lines, "leaving")[0]["utc"] < other_closed < first_close, "its cameras stopped before the Global Shutter"


@pytest.mark.capture_timing
@pytest.mark.parametrize("last", ["recorded", "leaving"])
def test_t_unx_224_f5b_ends_when_f5a_ended(monkeypatch, tmp_path, last):
    """F5A ends early, for example by heat. The Global Shutter must stop first, and its run is not "beside F5A"."""
    mine, others = tmp_path / "r-b.jsonl", tmp_path / "r.jsonl"

    def other_app(run):
        real = run.app.record_start

        def start(folder):
            threading.Timer(1.0, lambda: write(others, dict(part="F5A", kind=last))).start()
            return real(folder)
        run.app.record_start = start
        answer(mine, "ready", others, dict(part="F5A", kind="recording", number=1, parts=facts["parts"], seconds=facts["seconds"]))
    write(others, trial("T5A"))
    write(mine, trial("T5B", cameras=[GLOBAL]))
    with monkeypatch.context() as short:
        short.setattr(fast_run, "LONG_S", 25.0)
        short.setattr(fast_run, "LEAST_S", 25.0)
        facts = checked(tmp_path, "F5A")[1]  # the values of its line, as its own check makes them
    write(others, dict(part="F5A", kind="ready", number=1))
    _, lines, _ = dry_fast(monkeypatch, tmp_path, "F5B", workers="thread", on_run=other_app, name=mine.name, seconds=60.0)
    fast, = kinds(lines, "fast take")
    assert fast["seconds"] < 10 and any("the other app ended first" in text for text in fast["reasons"]), fast
    assert any("s of 25 s" in text for text in fast["reasons"]), "F5B takes the length of F5A"
    assert kinds(lines, "long run")[0]["reliable"] is False


@pytest.mark.capture_timing
def test_t_unx_224_the_slow_passes_name_the_camera_and_the_step(monkeypatch, tmp_path):
    """One camera stands still for 0.2 s in one step, and 0.6 s later in the next one. The others wait for it at the gate."""
    owners = {"camera": ("skellycam.core.camera.capture.v4l2.source.V4L2Source", "read_frame"),
              "recorder": ("skellycam.core.camera.capture.take_sink.TakeSink", "give"),
              "log": ("skellycam.core.camera.capture.camera_loop.CameraLoop", "_log_drops"),
              "ring": ("skellycam.core.ipc.frame_ring.writer.FrameRingWriter", "write"),
              "updates": ("skellycam.core.camera.capture.camera_loop.CameraLoop", "_check_updates")}
    threads, at, calls = [], {}, {}  # `at` and `calls`: of each step, when it stands still

    def patch(step, path, method):
        module, name = path.rsplit(".", 1)
        owner = getattr(importlib.import_module(module), name)
        real = getattr(owner, method)

        def slow(self, *arguments, **options):
            if threading.current_thread() in threads and step not in calls and time.monotonic() > at[step]:
                calls[step] = time.perf_counter_ns()
                time.sleep(0.2)
            return real(self, *arguments, **options)
        monkeypatch.setattr(owner, method, slow)
    for step, where in owners.items():
        patch(step, *where)

    def one_camera(run):
        real_start = run.app.record_start

        def start(folder):
            answer_ = real_start(folder)
            now = time.monotonic()
            at.update({step: now + 1.0 + 0.6 * number for number, step in enumerate(owners)})
            threads[:] = [thread for thread in threading.enumerate() if thread is loops[MAIN]]
            return answer_
        run.app.record_start = start
    loops, make = {}, fast_run.PassData.__init__

    def seen(self, loop, path, period_ns):
        make(self, loop, path, period_ns)
        loops[path.stem.split("-", 2)[2]] = threading.current_thread()
    monkeypatch.setattr(fast_run.PassData, "__init__", seen)
    _, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", on_run=one_camera, workers="thread", seconds=5.0)
    fast = kinds(lines, "fast take")[0]
    assert set(calls) == set(owners) and set(fast["passes"]) == {GLOBAL, MAIN, SECOND, OV}, (calls, fast["passes"])
    steps, place = fast_run.STEPS_OF_A_PASS, tmp_path / "kept" / fast["folder"]
    start = max(int(path.name.split("-")[1]) for path in place.glob("passes-*"))  # a camera that was refused gets a second start
    for label in fast["passes"]:
        passes = fast_run.read_passes(place / f"passes-{start}-{label}.bin")
        for step, called_ns in calls.items():  # the pass that was active in the middle of the 0.2 s
            one, = [one for one in passes if one["end_ns"] - 1000 * one["total"] < called_ns + 100_000_000 < one["end_ns"]]
            assert max(steps, key=one.get) == (step if label == MAIN else "gate"), (label, step, one)
            assert label != MAIN or one[step] >= 200_000, (step, one)
    for step in owners:
        assert any(entry[2] == step and entry[3] >= 200 for entry in fast["passes"][MAIN]["longest"]), (step, fast["passes"][MAIN])


@pytest.mark.capture_timing
def test_t_unx_224_a_good_trial_is_reliable_and_runs_one_time(monkeypatch, tmp_path):
    """The OV9281 is a little faster than its asked rate, as the real one. So the app skips some of its images. With one process for
    each camera, as in the real run: with all fake cameras in one process, the app also skips images for another reason."""
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(speeds={"1-1": 1.008}), seconds=8.0)
    fast, = kinds(lines, "fast take")
    assert problems == [] and fast["losses"][OV]["not_in_a_row"] >= 2, fast["losses"]
    assert fast["reliable"] and fast["lost"] == 0 and kinds(lines, "trial")[0]["clock"] is True, fast["reasons"]


@pytest.mark.capture_timing
def test_t_unx_224_a_camera_with_another_rate_is_not_reliable(monkeypatch, tmp_path):
    slow = FastFactory(speeds=dict.fromkeys(PORTS, 0.98))  # the check at the start allows 3 %
    _, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", slow, seconds=4.0)
    fast = kinds(lines, "fast take")[0]
    assert sum("its rate was" in text for text in fast["reasons"]) == 4, fast["reasons"]


@pytest.mark.capture_timing
def test_t_unx_224_only_a_loss_in_the_recording_counts(monkeypatch, tmp_path):
    """T5B, because it has one trial only. The pause of the feeder leaves numbers out, as a driver that lost images."""
    factories = []

    def lose(when):
        def change(run):
            real = run.app.record_start

            def pause():
                feeder = factories[-1].feeders[run.by_label[GLOBAL].camera_id]
                feeder.paused.set()
                time.sleep(0.1)
                feeder.paused.clear()

            def start(folder):
                if when == "after":
                    threading.Timer(1.0, pause).start()
                return real(folder)
            run.app.record_start = start
            real_lost = run._lost

            def lost(names, new_counts=False):
                if when == "before" and not new_counts:
                    pause()
                    time.sleep(2.2)
                return real_lost(names, new_counts)
            run._lost = lost
            real_stop = run.app.record_stop

            def stop():
                if when == "at the stop":
                    pause()
                return real_stop()
            run.app.record_stop = stop
        return change
    for when in ("before", "after", "at the stop"):
        folder = tmp_path / when
        folder.mkdir()
        write(folder / "r.jsonl", dict(part="T5A", kind="ready", number=1))
        answer(folder / "r-b.jsonl", "ready", folder / "r.jsonl", dict(part="T5A", kind="recording", number=1))
        monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.2)
        factories.append(FastFactory())
        _, lines, _ = dry_fast(monkeypatch, folder, "T5B", factories[-1], workers="thread", on_run=lose(when), name="r-b.jsonl", seconds=3.0)
        fast, take = kinds(lines, "fast take")[0], kinds(lines, "take")[0]
        assert take["cameras"][GLOBAL]["sequence_lost"] > 5, "the fake lost no image"
        lost = fast["losses"][GLOBAL]["lost"]
        assert (lost == 0) if when == "before" else (lost > 5), (when, lost)
        assert any("the driver lost" in text for text in fast["reasons"]) == (when != "before"), fast["reasons"]


@pytest.mark.capture_timing
def test_t_unx_224_a_black_image_stays_and_the_recording_goes(monkeypatch, tmp_path):
    """A recording can have 50 GB: with it, the next steps would be shorter or refused."""
    def black(data, number):
        return with_comment(synthetic_jpeg(1280, 720, 0) if number in (80, 110) else data, number)  # the app can skip one of them
    monkeypatch.setattr(FastFeeder, "IMAGES", {"2-2": black})
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", workers="thread", seconds=3.0)
    fast = kinds(lines, "fast take")[0]
    count = fast["losses"][MAIN]["images"]["black"]
    assert count in (1, 2) and any(text.startswith(f"{MAIN}: {count} images are black") for text in problems), (problems, fast)
    assert not fast["reliable"] and any(f"{count} images are black" in text for text in fast["reasons"]) and folders(tmp_path) == [], fast["reasons"]
    kept = sorted((tmp_path / "kept" / fast["folder"] / "faulty").iterdir(), key=lambda path: path.stat().st_size)
    assert len(kept) == 3 * count and all(path.name.startswith(MAIN) for path in kept), kept
    assert [night_run.is_black(path.read_bytes()) for path in kept] == [True] * count + [False] * 2 * count


def broken_checks(monkeypatch, calls):
    """The checks of the run fail as those of F1 did, after the line `take`. `calls`: what each call of `reasons_of` got."""
    def reasons(*arguments):
        calls.append(arguments)
        raise TypeError("asked_s is an int")
    monkeypatch.setattr(fast_run, "reasons_of", reasons)


@pytest.mark.capture_timing
def test_t_unx_224_a_long_run_goes_through_its_checks(monkeypatch, tmp_path):
    """With the length that `check_step` gives: F1 of 2026-12-24 recorded for 30 min, and then its checks failed on this value."""
    write(tmp_path / "r.jsonl", trial("T2"))
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "F2", seconds=3.0)
    assert not any("the checks failed" in text for text in problems), problems
    fast, = kinds(lines, "fast take")
    whole, = kinds(lines, "long run")
    assert (whole["parts"], whole["of"], whole["ran_s"]) == (1, 1, [fast["seconds"]]) and whole["reliable"] is fast["reliable"], whole
    assert kinds(lines, "deleted") and folders(tmp_path) == [] and "judged" not in fast


@pytest.mark.capture_timing
def test_t_unx_224_a_recording_is_judged_later(monkeypatch, tmp_path):
    results, live, later, real = tmp_path / "r.jsonl", [], [], fast_run.reasons_of
    write(results, trial("T2"))
    with monkeypatch.context() as broken:
        broken_checks(broken, live)
        problems, lines, _ = dry_fast(monkeypatch, tmp_path, "F2", seconds=3.0, screen=lambda: False)
    assert any("the checks failed" in text for text in problems) and not kinds(lines, "fast take"), problems
    folder, = folders(tmp_path)
    before = {path: path.stat().st_mtime_ns for path in (tmp_path / folder).rglob("*")}
    with pytest.raises(Refused, match="is not judged"):
        fast_run.delete(results, folder)
    monkeypatch.setattr(fast_run, "reasons_of", lambda *arguments: later.append(arguments) or real(*arguments))
    fast_run.judge(results, folder)
    assert {path: path.stat().st_mtime_ns for path in (tmp_path / folder).rglob("*")} == before, "the judging changed the recording"
    # the same facts as in the run, and so the same verdict. Only the memory and the heat come from the log lines
    (facts, steps, asked, ran, _, *more), = live
    (facts_, steps_, asked_, ran_, _, *more_), = later
    assert (facts_, steps_, asked_, more_) == (facts, steps, asked, more) and ran_ == pytest.approx(ran, abs=0.06)
    new = read(results)[len(lines):]
    assert [line["kind"] for line in new] == ["take", "fast take", "long run", "judged"] and all(line["judged"] for line in new), new
    take, = kinds(lines, "take")
    assert new[0]["cameras"] == take["cameras"] and new[0]["player"] == take["player"]
    assert new[1]["heat_c"] == [50.0, 50.0, 50.0] and new[1]["cpu"] and new[1]["core"] and new[1]["reliable"] is not bool(new[1]["reasons"])
    assert (new[2]["parts"], new[2]["of"], new[2]["reliable"]) == (1, 1, new[1]["reliable"])
    assert new[1]["screen"] == dict(state="off", seen=[[0.0, False]]) and new[2]["screens"] == ["screen off"], "from the log lines"
    assert "judged later" in fast_run.markdown(results)
    assert checked(tmp_path, "F2"), "the lines of the judging lock the next step"
    (tmp_path / "F2-1-other").mkdir()
    fast_run.delete(results, folder)
    assert folders(tmp_path) == ["F2-1-other"] and kinds(read(results), "deleted")[0]["folder"] == folder
    assert list((tmp_path / "kept" / folder).rglob("*.csv")), "the timing files stay"


@pytest.mark.capture_timing
def test_t_unx_224_what_cannot_be_judged(monkeypatch, tmp_path):
    results = tmp_path / "r.jsonl"
    write(results, trial("T2"))
    with monkeypatch.context() as broken:
        broken_checks(broken, [])
        _, lines, _ = dry_fast(monkeypatch, tmp_path, "F2")
    folder, = folders(tmp_path)
    for name in ("F2-1-other", f"../{tmp_path.name}/{folder}"):
        with pytest.raises(Refused, match="is no recording of a long run"):
            fast_run.judge(results, name)
    for kind, text in (("take", "has no line 'take'"), ("end", "has no line 'end'")):
        cut = tmp_path / f"no-{kind}.jsonl"
        cut.write_text("".join(json.dumps(line) + "\n" for line in lines if line["kind"] != kind))
        with pytest.raises(Refused, match=text):
            fast_run.judge(cut, folder)
    with hub_run.only_run(Files(results, test=TEST)), pytest.raises(Refused, match="another run"):
        fast_run.judge(results, folder)
    # a fault that a person must see: the second call deletes nothing
    monkeypatch.setattr(night_run, "player_reads", lambda place: dict(error="broken"))
    fast_run.judge(results, folder)
    with pytest.raises(Refused, match="a person must look"):
        fast_run.delete(results, folder)
    assert folders(tmp_path) == [folder] and len(list((tmp_path / folder).rglob("*.mkv"))) == 4


@pytest.mark.capture_timing
def test_t_unx_224_two_parts_when_the_disk_holds_less_than_15_minutes(monkeypatch, tmp_path):
    write(tmp_path / "r.jsonl", trial("T2", mb_s=100.0))
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "F2", seconds=3.0, parts=2)
    assert [take["number"] for take in kinds(lines, "fast take")] == [1, 2] and len(kinds(lines, "deleted")) == 2, problems
    order = [line["kind"] for line in lines if line["kind"] in ("recording", "deleted")]
    assert order == ["recording", "deleted", "recording", "deleted"], "the first part must go before the second one"
    whole, = kinds(lines, "long run")
    assert whole["text"] == "2 x 0.05 min, not continuous" and whole["parts"] == 2, whole
    assert "F2, the long run, screen on: 2 x 0.05 min, not continuous" in fast_run.markdown(tmp_path / "r.jsonl")
    monkeypatch.setattr(night_run, "player_reads", lambda folder: dict(error="broken"))
    (tmp_path / "two").mkdir()
    write(tmp_path / "two" / "r.jsonl", trial("T2", mb_s=100.0))
    problems, lines, _ = dry_fast(monkeypatch, tmp_path / "two", "F2", seconds=1.0, parts=2)
    assert len(kinds(lines, "recording")) == 1 and "part 2 did not start, because part 1 did not end well" in problems, problems
    whole, = kinds(lines, "long run")
    assert whole["reliable"] is False and (whole["parts"], whole["of"]) == (1, 2)


@pytest.mark.capture_timing
def test_t_unx_224_ctrl_c_in_the_checks_keeps_the_recording(monkeypatch, tmp_path):
    """In the checks of the first and of the second part: the second ones run after the last close."""
    for part in (1, 2):
        calls, real, folder = [], night_run.player_reads, tmp_path / str(part)

        def press(place):
            calls.append(place)
            if len(calls) == part:
                raise KeyboardInterrupt
            return real(place)
        folder.mkdir()
        write(folder / "r.jsonl", trial("T2", mb_s=100.0))
        with monkeypatch.context() as pressed:
            pressed.setattr(night_run, "player_reads", press)
            with pytest.raises(EndedByPerson):
                dry_fast(monkeypatch, folder, "F2", parts=2)
        lines = read(folder / "r.jsonl")
        assert kinds(lines, "ended by a person") and not kinds(lines, "stopped") and len(folders(folder)) == 1, lines
        assert len(kinds(lines, "deleted")) == part - 1 and checked(folder, "T3"), "a person who ends the checks does not lock the session"


@pytest.mark.capture_timing
def test_t_unx_224_ctrl_c_keeps_the_recording_and_closes_the_cameras(monkeypatch, tmp_path):
    def press(run):
        real = run.app.record_start

        def start(folder):
            threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
            return real(folder)
        run.app.record_start = start
    with pytest.raises(EndedByPerson):
        dry_fast(monkeypatch, tmp_path, "T1", on_run=press, seconds=30.0)
    lines = read(tmp_path / "r.jsonl")
    assert all(one["restore_ok"] for one in kinds(lines, "close")[-1]["cameras"].values()) and not kinds(lines, "stopped"), lines
    folder, = folders(tmp_path)
    manifest, = (tmp_path / folder).glob("take/recording_manifest.json")
    assert json.loads(manifest.read_text())["state"] == "finished" and checked(tmp_path, "T2")


@pytest.mark.capture_timing
def test_t_unx_224_a_stall_ends_the_session(monkeypatch, tmp_path):
    factory = FastFactory()

    def stall(run):
        real = run.app.record_start

        def start(folder):
            answer = real(folder)
            for feeder in factory.feeders.values():
                feeder.paused.set()
            return answer
        run.app.record_start = start
    with pytest.raises(Stopped, match="is dead: stalled"):
        dry_fast(monkeypatch, tmp_path, "T1", factory, on_run=stall, workers="thread", seconds=30.0)
    with pytest.raises(Refused, match="part T1 stopped"):
        checked(tmp_path, "T2")
    assert len(folders(tmp_path)) == 1

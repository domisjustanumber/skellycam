"""The guard of the hardware tests T-UNX-135, 137 and 138 (`camera_guard.py`), on the V4L2 fake. No test opens a camera.

The tests of the hub test T-UNX-142 are in `test_v4l2_hub.py`. Here the functions of the three tests run with their real
detection child and their real camera processes. Only the devices are the fake, which writes the USB port of each open
into a file.
"""

import sys
import time
from functools import partial
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture import camera_guard, test_v4l2_hardware as hardware
from skellycam.tests.capture.camera_guard import Refused
from skellycam.tests.capture.fake_v4l2 import MJPG
from skellycam.tests.capture.test_v4l2_hub import AR0234, C922, GENERIC, KIYO, OV9281, USUAL, WITHOUT_KIYO, FakeHub
from skellycam.tests.capture.test_v4l2_shared_loop import Feeder

ON_LINUX = pytest.mark.skipif(sys.platform != "linux", reason="the V4L2 source runs on Linux")


class LoggedHub(FakeHub):
    log = None

    def open(self, path, flags):
        handle = super().open(path, flags)
        if self.log is not None:
            with self.log.open("a", encoding="utf-8") as file:
                file.write(self.nodes[path].camera.port + "\n")
        return handle


def logged_hub(log, ports, starts=None):
    """The fake of one process. `starts`: the ports in the process of the test (its first call); a camera that is only in
    `ports` is plugged in after the start of the run."""
    in_the_test = starts is not None and not log.exists()
    if in_the_test:
        log.touch()
    hub = LoggedHub(ports=starts if in_the_test else ports)
    hub.log = log
    if not in_the_test:
        for camera in hub.cameras:
            if camera.port == "4-3":  # its first mode is not the one that its open must use
                camera.formats = [(MJPG, [(1920, 1080, [(1, 60), (1, 30)]), (1280, 720, [(1, 60), (1, 30)])])]
            Feeder(hub, camera)
    return hub


@pytest.fixture
def rig(monkeypatch, tmp_path):
    """The hardware tests on the fake. `opened()`: the USB ports whose nodes were opened in any process."""
    log, results = tmp_path / "opens.txt", []

    def make(starts=WITHOUT_KIYO, ports=USUAL, held=("c922",), kiyo_pro_id=""):
        monkeypatch.setattr(detect, "real_system", partial(logged_hub, log, ports, starts))
        monkeypatch.setattr(hardware, "HELD", list(held))
        monkeypatch.setattr(hardware, "KIYO_PRO_ID", kiyo_pro_id)
        monkeypatch.setattr(hardware, "WANTED", "")
        monkeypatch.setattr(hardware, "record_result", lambda test, **data: results.append(data))
        monkeypatch.setattr(hardware, "usb_alternate_settings", lambda: {f"video{number}": 0 for number in range(20)})
        monkeypatch.setattr(hardware, "time", SimpleNamespace(
            monotonic=time.monotonic, sleep=lambda seconds: time.sleep(min(seconds, 1.0))))
        return SimpleNamespace(results=results, opened=lambda: set(log.read_text(encoding="utf-8").split()) if log.exists() else set())
    return make


OURS = {"3-1.1", "3-1.2", "4-1.4"}  # with each C922 held, and the Kiyo Pro plugged in after the start


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_135_opens_no_held_and_no_late_camera(monkeypatch, rig):
    run = rig()
    hardware.test_t_unx_135_a_real_camera_through_the_app(monkeypatch)
    assert run.opened() == OURS and run.results[0]["state"] == "ready", run.results


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_137_opens_no_held_and_no_late_camera(monkeypatch, rig, tmp_path):
    run = rig()
    monkeypatch.setattr(hardware, "RECORD_S", 3.0)
    hardware.test_t_unx_137_a_recording_of_each_camera_through_the_app(monkeypatch, tmp_path / "take")
    assert run.opened() == OURS and len(run.results[0]["cameras"]) == 3, run.results


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_138_opens_no_held_and_no_late_camera(monkeypatch, rig):
    run = rig()
    hardware.test_t_unx_138_each_camera_starts_at_the_same_time(monkeypatch)
    cameras = run.results[0]["cameras"].values()
    assert run.opened() == OURS and [camera["state"] for camera in cameras] == ["ready"] * 3, run.results


@ON_LINUX
def test_the_kiyo_pro_stays_closed_when_no_run_names_it(monkeypatch, rig):
    """It is plugged in at the start, and no name is held."""
    run = rig(starts=USUAL, held=())
    app = hardware.guarded_app(monkeypatch)
    try:
        names = [camera["name"] for camera in hardware.detected(app)]
    finally:
        app.close()
    assert run.opened() == set(USUAL) - {"4-3"} and "Razer Kiyo Pro" not in names, names


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_135_opens_the_kiyo_pro_alone_at_720p30(monkeypatch, rig):
    """Rule 7 of ADR-37MS: its one open is alone, at 1280x720 and 30 fps."""
    run = rig(starts=USUAL, held=(), kiyo_pro_id=camera_guard.KIYO_PRO)
    asked, apply = [], hardware.HardwareApp.apply
    monkeypatch.setattr(hardware.HardwareApp, "apply", lambda app, configs, **more: asked.extend(configs) or
                        apply(app, configs, **more))
    hardware.test_t_unx_135_a_real_camera_through_the_app(monkeypatch)
    config, = asked
    assert run.opened() == {"4-3"} and run.results[0]["camera"] == "Razer Kiyo Pro", run.opened()
    assert (config.resolution.width, config.resolution.height, config.framerate) == (1280, 720, 30.0), config


def run_137(monkeypatch, tmp_path):
    hardware.test_t_unx_137_a_recording_of_each_camera_through_the_app(monkeypatch, tmp_path / "take")


TESTS = {"135": lambda monkeypatch, _: hardware.test_t_unx_135_a_real_camera_through_the_app(monkeypatch),
         "137": run_137,
         "138": lambda monkeypatch, _: hardware.test_t_unx_138_each_camera_starts_at_the_same_time(monkeypatch)}


def refusal(monkeypatch, tmp_path, run, test) -> str:
    """The text of a test that does not start. It opened no node."""
    monkeypatch.setattr(hardware, "RECORD_S", 1.0)
    with pytest.raises(pytest.fail.Exception, match="the test does not start, and it opened no camera") as failed:
        try:
            TESTS[test](monkeypatch, tmp_path)
        except pytest.skip.Exception as skipped:  # it would skip this test too, and hide an open
            raise AssertionError(f"the test started, then skipped: {skipped}") from None
    assert run.opened() == set()
    return str(failed.value)


@ON_LINUX
@pytest.mark.parametrize("test", ["137", "138"])
def test_only_t_unx_135_opens_the_kiyo_pro(monkeypatch, tmp_path, rig, test):
    run = rig(starts=USUAL, held=(), kiyo_pro_id=camera_guard.KIYO_PRO)
    assert "only T-UNX-135 opens the Razer Kiyo Pro" in refusal(monkeypatch, tmp_path, run, test)


@ON_LINUX
def test_t_unx_135_refuses_a_wrong_open_of_the_kiyo_pro(monkeypatch, tmp_path, rig):
    run = rig(starts=USUAL, held=(), kiyo_pro_id="yes")
    assert "holds 'yes', not 1532:0e05" in refusal(monkeypatch, tmp_path, run, "135")
    run = rig(starts=USUAL, held=(), kiyo_pro_id=camera_guard.KIYO_PRO)
    monkeypatch.setattr(hardware, "WANTED", "c922")  # two settings that name a camera: which one is not clear
    assert "SKELLYCAM_HARDWARE_CAMERA" in refusal(monkeypatch, tmp_path, run, "135")


@ON_LINUX
@pytest.mark.parametrize("test", TESTS)
def test_a_hold_that_matches_no_camera_refuses_the_run(monkeypatch, tmp_path, rig, test):
    run = rig(held=("c922", "ov92811"))
    assert "no camera has the held name ov92811" in refusal(monkeypatch, tmp_path, run, test)


def test_the_cameras_that_a_run_can_open():
    hub = FakeHub(ports={"3-1.1": OV9281, "3-1.2": C922, "3-1.3": GENERIC, "4-3": KIYO})
    hub.calls.clear()
    every = {"3-1.1": "1bcf:2cd1", "3-1.2": "046d:085c", "3-1.3": "4c4a:4a55"}
    assert camera_guard.not_held(hub) == every
    assert camera_guard.not_held(hub, ["c922"]) == {"3-1.1": "1bcf:2cd1", "3-1.3": "4c4a:4a55"}
    # the label of the model holds too: the sysfs name of these cameras has no such part
    assert camera_guard.not_held(hub, ["ov9281", "generic"]) == {"3-1.2": "046d:085c"}
    with pytest.raises(Refused, match="no camera has the held name ar0234, c930"):
        camera_guard.not_held(hub, ["c930", "c922", "ar0234"])
    assert hub.calls == [], "no call goes to a node"


def test_the_one_open_of_the_kiyo_pro_is_alone():
    hub = FakeHub(ports={"3-1.1": OV9281, "3-1.2": AR0234, "4-3": KIYO})
    named = camera_guard.KIYO_PRO
    assert camera_guard.not_held(hub, [], named) == {"4-3": named}
    assert camera_guard.not_held(hub, ["ov9281"], named) == {"4-3": named}
    with pytest.raises(Refused, match="1 Razer Kiyo Pro that is not held is needed, and 0 are plugged in"):
        camera_guard.not_held(hub, ["kiyo"], named)
    with pytest.raises(Refused, match="and 0 are plugged in"):
        camera_guard.not_held(FakeHub(ports={"3-1.1": OV9281}), [], named)
    with pytest.raises(Refused, match="and 2 are plugged in"):
        camera_guard.not_held(FakeHub(ports={"4-2": KIYO, "4-3": KIYO}), [], named)
    with pytest.raises(Refused, match="holds 'yes', not 1532:0e05"):
        camera_guard.not_held(hub, [], "yes")

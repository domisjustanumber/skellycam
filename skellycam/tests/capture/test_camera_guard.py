"""The guard of the hardware tests T-UNX-135, 137 and 138 (`camera_guard.py`), on the V4L2 fake. No test opens a camera.

The tests of the hub test T-UNX-142 are in `test_v4l2_hub.py`. Here the functions of the three tests run with their real
detection child and their real camera processes. Only the devices are the fake, which writes the USB port of each open
into a file.
"""

import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture import camera_guard, test_v4l2_hardware as hardware
from skellycam.tests.capture.test_v4l2_hub import C922, GENERIC, KIYO, OV9281, USUAL, WITHOUT_KIYO, FakeHub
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
        monkeypatch.setattr(hardware, "record_result", lambda test, **data: results.append(data))
        monkeypatch.setattr(hardware, "usb_alternate_settings", lambda: {f"video{number}": 0 for number in range(20)})
        monkeypatch.setattr(hardware, "time", SimpleNamespace(
            monotonic=time.monotonic, sleep=lambda seconds: time.sleep(min(seconds, 1.0))))
        return SimpleNamespace(results=results, opened=lambda: set(log.read_text(encoding="utf-8").split()))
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
@pytest.mark.parametrize("kiyo_pro_id, opens", [("", False), (camera_guard.KIYO_PRO, True)])
def test_the_kiyo_pro_opens_only_when_a_run_names_it(monkeypatch, rig, kiyo_pro_id, opens):
    """It is plugged in at the start, and no name is held."""
    run = rig(starts=USUAL, held=(), kiyo_pro_id=kiyo_pro_id)
    app = hardware.guarded_app(monkeypatch)
    try:
        names = [camera["name"] for camera in hardware.detected(app)]
    finally:
        app.close()
    assert run.opened() == set(USUAL) - (set() if opens else {"4-3"}) and ("Razer Kiyo Pro" in names) is opens, names


def test_the_cameras_that_a_run_can_open():
    hub = FakeHub(ports={"3-1.1": OV9281, "3-1.2": C922, "3-1.3": GENERIC, "4-3": KIYO})
    hub.calls.clear()
    every = {"3-1.1": "1bcf:2cd1", "3-1.2": "046d:085c", "3-1.3": "4c4a:4a55"}
    assert camera_guard.not_held(hub) == every
    assert camera_guard.not_held(hub, ["c922"]) == {"3-1.1": "1bcf:2cd1", "3-1.3": "4c4a:4a55"}
    assert camera_guard.not_held(hub, [], camera_guard.KIYO_PRO) == {**every, "4-3": camera_guard.KIYO_PRO}
    assert "4-3" not in camera_guard.not_held(hub, ["kiyo"], camera_guard.KIYO_PRO), "a held name wins"
    with pytest.raises(ValueError, match="only the Kiyo Pro"):
        camera_guard.not_held(hub, [], "yes")
    assert hub.calls == [], "no call goes to a node"

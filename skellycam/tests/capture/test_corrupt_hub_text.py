"""T-UNX-204 to T-UNX-207 and T-UNX-209: the warning `corrupt_images` of a camera behind a USB hub (specs/camera-requests.md 1.5). The loop
runs on a virtual clock, with the source of `corrupt_camera.py`. No camera."""

import plistlib
import subprocess
import sys
import threading
from dataclasses import replace
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import bounded, camera_loop
from skellycam.core.device_detection import usb_connection
from skellycam.core.device_detection.usb_connection import UsbPlace
from skellycam.tests.capture.corrupt_camera import corrupt_loop
from skellycam.tests.capture.test_corrupt_warning import TEXT, run_until, shown
from skellycam.tests.capture.test_usb_connection import (
    USB_CONTROLLER_FILES,
    WINDOWS_CONTROLLER,
    WINDOWS_ROOT_HUB,
    _fake_sysfs_camera,
)

HUB_TEXT = ("This camera's images are getting corrupted, and it's connected through a USB hub. Plug it straight into the "
            "computer.")


def item(behind_hub, camera_id="a1b2"):
    of_hub = dict(text=HUB_TEXT, behind_hub=True) if behind_hub else dict(text=TEXT)
    return dict(kind="corrupt_images", camera_ids=[camera_id]) | of_hub


def opened_loop(monkeypatch, place):
    """A loop after its open, on a camera whose images 100 and 130 of each open are corrupt. `place(path)` is `usb_place`."""
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "split" if n in (100, 130) else None)
    monkeypatch.setattr(camera_loop, "usb_place", place)
    loop._start_up()
    loop.status.set_state("ready")
    return loop, source


@pytest.mark.parametrize("depth, behind_hub", [(0, False), (None, False), (1, True), (2, True)])
def test_t_unx_204_the_text_follows_the_hub_depth(monkeypatch, caplog, depth, behind_hub):
    loop, source = opened_loop(monkeypatch, lambda path: UsbPlace("8086:a36d", depth))
    assert shown(loop) == []
    run_until(loop, source, 170)
    assert shown(loop) == [item(behind_hub)]
    text = item(behind_hub)["text"]
    assert [r.getMessage() for r in caplog.records if "corrupt" in r.getMessage()] == [f"Camera a1b2: {text}"]


def test_t_unx_205_the_place_is_read_one_time_at_each_open(monkeypatch):
    """No read in the frame loop. A camera that a person moved gets the right text after its next open."""
    depths, reads = iter([1, 0]), []

    def place(path):
        reads.append((path, loop_runs[0]))
        return UsbPlace(None, next(depths))

    loop_runs = [False]
    loop, source = opened_loop(monkeypatch, place)
    loop_runs[0] = True
    run_until(loop, source, 170)
    assert shown(loop) == [item(True)] and reads == [("fake", False)]
    loop_runs[0] = False
    loop._start_up()
    loop.status.set_state("ready")
    loop_runs[0] = True
    assert shown(loop) == []
    run_until(loop, source, 170)
    assert shown(loop) == [item(False)] and reads == [("fake", False)] * 2


def test_t_unx_206_no_read_for_a_source_that_cannot_tell(monkeypatch):
    """On macOS, the read starts a program (`ioreg`). OpenCV gives no warning, so its open does not pay for it."""
    loop, source = corrupt_loop(monkeypatch, 30, 30)
    reads = []
    monkeypatch.setattr(camera_loop, "usb_place", lambda path: reads.append(path) or UsbPlace(None, 1))
    source_open = source.open

    def open_with_no_count(request):
        opened = source_open(request)
        source.corrupt_images = None
        return opened

    source.corrupt_images = None
    source.open = open_with_no_count
    loop._start_up()
    assert reads == [] and loop.status.info_dict()["behind_hub"] is False


def linux(monkeypatch, tmp_path, hubs):
    ports = ["3-1", "3-1.4", "3-1.4.2"][:hubs + 1]
    _fake_sysfs_camera(tmp_path, ports, USB_CONTROLLER_FILES)
    read = usb_connection._linux_usb_place
    monkeypatch.setattr(usb_connection, "_linux_usb_place", lambda path: read(path, sys_root=tmp_path))
    return "/dev/video2"


def windows(monkeypatch, tmp_path, hubs):
    ids = [r"USB\VID_046D&PID_0825&MI_00\7&1&0&0000", r"USB\VID_046D&PID_0825\S",
           *[r"USB\VID_05E3&PID_0610\6&2&0&1", r"USB\VID_2109&PID_2817\5&1&0&3"][:hubs], WINDOWS_ROOT_HUB, WINDOWS_CONTROLLER]
    monkeypatch.setattr(usb_connection, "_windows_usb_place",
                        lambda path: usb_connection.windows_place_from_ids(ids, 0x046D, 0x0825))
    return r"\\?\usb#vid_046d&pid_0825&mi_00#7&1&0&0000#{e5323777-f976-4f5b-9b55-b94699c46e44}\global"


def macos(monkeypatch, tmp_path, hubs):
    listing = plistlib.dumps([])
    monkeypatch.setattr(usb_connection.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=listing))
    return ["0x14100000046d0825", "0x14120000046d0825", "0x14123000046d0825"][hubs]


@pytest.mark.parametrize("hubs", [0, 1, 2])
@pytest.mark.parametrize("name, camera", [("Linux", linux), ("Windows", windows), ("Darwin", macos)])
def test_t_unx_207_the_root_hub_does_not_count_on_each_system(monkeypatch, tmp_path, name, camera, hubs):
    path = camera(monkeypatch, tmp_path, hubs)
    loop, source = corrupt_loop(monkeypatch, 30, 30, lambda n: "split" if n in (100, 130) else None)
    monkeypatch.setattr(camera_loop, "usb_place", usb_connection.usb_place)
    monkeypatch.setattr(usb_connection.platform, "system", lambda: name)
    source_open = source.open
    source.open = lambda request: replace(source_open(request), device_path=path)
    loop._start_up()
    loop.status.set_state("ready")
    run_until(loop, source, 170)
    assert shown(loop) == [item(hubs > 0)]



def test_t_unx_209_a_place_read_that_hangs_does_not_fail_the_open(monkeypatch):
    """The text of before stays, the camera is not hung, and its close runs in full while the read still hangs."""
    monkeypatch.setattr(camera_loop, "USB_PLACE_LIMIT_S", 0.1)
    release, reading, before = threading.Event(), threading.Event(), bounded.abandoned()

    def hang(path):
        reading.set()
        release.wait(30)
        return UsbPlace(None, 1)

    try:
        loop, source = opened_loop(monkeypatch, hang)
        assert reading.is_set() and not loop.failed and not loop.hung.is_set()
        run_until(loop, source, 170)
        assert shown(loop) == [item(False)]
        assert bounded.abandoned() == before, "else a camera process on Windows leaves out `MFShutdown` (6.1)"
        closes = []
        monkeypatch.setattr(source, "close", lambda **arguments: closes.append(arguments), raising=False)
        monkeypatch.setattr(loop, "hard_end", lambda: closes.append("hard end"))
        monkeypatch.setattr(loop, "_stop_control", lambda: None)
        loop._end(hung=False)
        assert closes == [dict(restore=True)] and loop.status.closed.value
    finally:
        release.set()


HANGING_PROCESS = """
import threading
from skellycam.core.camera.capture import camera_loop
camera_loop.USB_PLACE_LIMIT_S = 0.1
camera_loop.usb_place = lambda path: threading.Event().wait()
print("depth", camera_loop.read_usb_place("fake").hub_depth, flush=True)
"""


def test_t_unx_209_a_hung_place_read_does_not_hold_the_end_of_the_process():
    done = subprocess.run([sys.executable, "-c", HANGING_PROCESS], capture_output=True, text=True, timeout=60)  # else TimeoutExpired
    assert done.returncode == 0 and "depth None" in done.stdout, done.stderr

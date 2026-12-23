"""T-UNX-06 and T-UNX-134: the setting `SKELLYCAM_LINUX_CAPTURE` of the first build of Linux (specs/unix-capture.md 4.9). Each
system: the test sets the platform that the product reads.
"""

from types import SimpleNamespace

import pytest

from skellycam.core.camera import camera_worker as worker
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.core.camera.capture.v4l2.source import V4L2Source
from skellycam.core.device_detection import detect_cameras_devices
from skellycam.tests.capture import fake_v4l2


def test_t_unx_134_the_setting_selects_the_source(monkeypatch):
    monkeypatch.setattr(worker, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.delenv("SKELLYCAM_LINUX_CAPTURE", raising=False)
    assert worker.select_capture_source() == "opencv"
    for value, selected in (("", "opencv"), ("opencv", "opencv"), ("v4l2", "v4l2")):
        monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", value)
        assert worker.select_capture_source() == selected, value
    assert isinstance(worker.create_capture_source(CameraConfig.model_construct()), V4L2Source)
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "gstreamer")
    with pytest.raises(ValueError) as error:
        worker.select_capture_source()
    assert "SKELLYCAM_LINUX_CAPTURE must be one of opencv, v4l2" in str(error.value)
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    monkeypatch.delenv("SKELLYCAM_WINDOWS_CAPTURE", raising=False)
    monkeypatch.setattr(worker, "sys", SimpleNamespace(platform="win32"))
    assert worker.select_capture_source() == "media_foundation"  # Windows ignores the setting
    monkeypatch.setattr(worker, "sys", SimpleNamespace(platform="darwin"))
    assert worker.select_capture_source() == "opencv"


def test_t_unx_134_the_detection_uses_the_native_scan(monkeypatch):
    monkeypatch.setattr(detect_cameras_devices.platform, "system", lambda: "Linux")
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    monkeypatch.setattr(detect, "real_system", fake_v4l2.two_camera_system)
    monkeypatch.setattr(detect_cameras_devices, "usb_link", lambda path: "USB 2")  # T-UNX-06: the lookup of [req 3.4]
    found = detect_cameras_devices.detect_available_cameras()
    assert [(device.path, device.backend, device.id_source, device.usb_link) for device in found] == [
        ("/dev/video0", "v4l2", "serial", "USB 2"), ("/dev/video2", "v4l2", "id-path", "USB 2")]
    assert found[0].camera_id == detect.camera_id_of("v4l2:serial:046d:085c:S1:1.0")
    assert all(device.modes_read and device.supported_modes for device in found)

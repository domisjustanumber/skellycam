"""T-UNX-135: a real camera of a Linux system through the app with the V4L2 source (specs/unix-capture.md 4.9, the
first build). The marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user.

`SKELLYCAM_HARDWARE_CAMERA` (a part of the camera name, or the path of its node) selects the camera; the default is
the first camera that no other program holds. `SKELLYCAM_HARDWARE_HOLD` (parts of camera names, with commas) names
cameras that this run must not open: each detection holds them, so that they get no call. The test changes no
setting of a driver, and it saves no frame.
"""

import os
import sys
import time

import pytest

from skellycam.tests.capture.capture_hardware import HardwareApp, record_result
from skellycam.tests.capture.capture_session import CaptureApp

pytestmark = [pytest.mark.camera_hardware,
              pytest.mark.skipif(sys.platform != "linux", reason="the V4L2 source runs on Linux")]
WANTED = os.environ.get("SKELLYCAM_HARDWARE_CAMERA", "")
HELD = [part.strip().lower() for part in os.environ.get("SKELLYCAM_HARDWARE_HOLD", "").split(",") if part.strip()]


def hold_cameras(monkeypatch) -> frozenset:
    """The `camera_id` of each camera of `SKELLYCAM_HARDWARE_HOLD`, from sysfs only. Each detection of this process
    then gets them in its `hold`: it opens neither their capture node nor their metadata node."""
    from skellycam.core.camera.capture.v4l2 import detect
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    if not HELD:
        return frozenset()
    held = frozenset(camera.camera_id for camera in detect.scan(V4L2System(), probe=False).cameras
                     if any(part in camera.name.lower() for part in HELD))
    real = detect.detect_v4l2_cameras
    monkeypatch.setattr(detect, "detect_v4l2_cameras",
                        lambda **options: real(**{**options, "hold": frozenset(options.get("hold", ())) | held}))
    return held


def test_t_unx_135_a_real_camera_through_the_app(monkeypatch):
    from skellycam.core.camera.config.camera_config import CameraConfig
    from skellycam.core.camera.config.image_resolution import ImageResolution

    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    held = hold_cameras(monkeypatch)
    app = HardwareApp(monkeypatch)
    try:
        found = CaptureApp.detect(app)["cameras"]
        assert not [camera for camera in found if camera["camera_id"] in held and camera["modes_read"]], found
        cameras = [camera for camera in found
                   if not camera["virtual"] and camera["supported_modes"] and camera["camera_id"] not in held
                   and (WANTED == camera["path"] or WANTED.lower() in camera["name"].lower())]
        assert all(camera["backend"] == "v4l2" for camera in cameras), cameras
        if not cameras:
            pytest.skip(f"no camera with a mode at 30 fps and the name part {WANTED!r}")
        for camera in cameras:
            mode = camera["supported_modes"][0]
            rate = 30.0 if 30.0 in mode["framerates"] else mode["framerates"][0]
            config = CameraConfig(camera_id=camera["camera_id"], camera_index=camera["index"],
                                  camera_name=camera["name"], framerate=rate, exposure_mode="MANUAL", exposure=-7,
                                  resolution=ImageResolution(width=mode["width"], height=mode["height"]))
            response = app.apply([config])
            assert response.status_code == 200, response.text
            app.wait_state(camera["camera_id"], "ready", "too_slow", "failed", "dead", timeout=40)
            status = app.status(camera["camera_id"])
            if (status.get("failure") or {}).get("code") == "camera-in-use" and not WANTED:
                continue  # another program holds this camera: try the next
            break
        else:
            pytest.skip("another program holds each camera")
        camera_id = camera["camera_id"]
        assert status["state"] in ("ready", "too_slow"), status
        # the camera's own JPEG: no encoder of OpenCV (the OpenCV source gives `cv2`)
        assert status["mode"]["format"] == "MJPG" and status["jpeg_encoder"] is None, status
        assert status["controls"]["exposure"] == dict(status["controls"]["exposure"], present=True, auto=False), status
        time.sleep(3.0)
        status = app.status(camera_id)
        counters = status.get("diagnostics") or {}
        record_result("T-UNX-135", camera=camera["name"], state=status["state"], mode=status["mode"],
                      measured_fps=status.get("measured_fps"), exposure=status.get("exposure"), counters=counters,
                      usb_link=camera["usb_link"], id_source=camera["id_source"])
        assert status["state"] in ("ready", "too_slow"), status
        assert status.get("measured_fps") is None or status["measured_fps"] > 0.5 * rate, status
    finally:
        app.close()

"""T-UNX-135, T-UNX-137 and T-UNX-138: the real cameras of a Linux system through the app with the V4L2 source
(specs/unix-capture.md 4.9, the first build). The marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`,
on the word of the user.

T-UNX-138 starts each camera at the same time. `SKELLYCAM_HARDWARE_MODES` is `720p30` (the default) or
`largest@<fps>`, for example `largest@120`. A group has one frame rate.

T-UNX-137 records for `SKELLYCAM_HARDWARE_RECORD_S` seconds (default 60) into `SKELLYCAM_HARDWARE_RECORD_DIR` (default:
the temporary folder of the test). Give a folder outside the repository: a recording is never committed.

`SKELLYCAM_HARDWARE_CAMERA` (a part of the camera name, or the path of its node) selects the camera; the default is
the first camera that no other program holds. `SKELLYCAM_HARDWARE_HOLD` (parts of camera names, with commas) names
cameras or models, for example `ov9281`, that this run must not open. A part that matches no camera refuses the run. The
run can open only the cameras that are plugged in at its start and not held: a check of the USB port and the USB id comes
just before each open (`camera_guard.py`).

The Razer Kiyo Pro stays closed but for its one planned open [37MS 7]. `SKELLYCAM_HARDWARE_OPEN_KIYO_PRO=1532:0e05` (its USB
id) is for that open, after all other runs. T-UNX-135 then opens that camera only, at 1280x720 and 30 fps. The other tests
do not start.

The test changes no setting of a driver, and it saves no frame.
"""

import os
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

from skellycam.tests.capture import camera_guard
from skellycam.tests.capture.capture_hardware import HardwareApp, record_result
from skellycam.tests.capture.capture_session import CaptureApp, take_files, take_rows, take_warnings

pytestmark = [pytest.mark.camera_hardware,
              pytest.mark.skipif(sys.platform != "linux", reason="the V4L2 source runs on Linux")]
WANTED = os.environ.get("SKELLYCAM_HARDWARE_CAMERA", "")
HELD = [part.strip().lower() for part in os.environ.get("SKELLYCAM_HARDWARE_HOLD", "").split(",") if part.strip()]
KIYO_PRO_ID = os.environ.get(camera_guard.KIYO_PRO_SETTING, "")
RECORD_S = float(os.environ.get("SKELLYCAM_HARDWARE_RECORD_S", "60"))
RECORD_DIR = os.environ.get("SKELLYCAM_HARDWARE_RECORD_DIR", "")
MODES = os.environ.get("SKELLYCAM_HARDWARE_MODES", "720p30")
DRIVER_REASONS = ("no-meta-node", "meta-setup-failed", "no-pts", "pts-one-block", "meta-flagged", "no-fit", "pts-scale")


def guarded_app(monkeypatch, opens_the_kiyo_pro=False) -> HardwareApp:
    """The app with the V4L2 source. It can open only the cameras that `not_held` gives now. The test fails before each
    open when the settings are wrong."""
    from skellycam.core.camera.capture.v4l2 import detect

    try:
        if not opens_the_kiyo_pro:
            camera_guard.refuse_the_kiyo_pro(KIYO_PRO_ID)
        elif KIYO_PRO_ID and WANTED:
            raise camera_guard.Refused(f"SKELLYCAM_HARDWARE_CAMERA and {camera_guard.KIYO_PRO_SETTING} are both set")
        system = detect.real_system()
        allowed = camera_guard.not_held(system, HELD, KIYO_PRO_ID)
    except camera_guard.Refused as reason:
        pytest.fail(f"the test does not start, and it opened no camera: {reason}")
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    app = HardwareApp(monkeypatch)
    camera_guard.guard(monkeypatch, app, system, allowed, make=detect.real_system)
    app.held_now = lambda: camera_guard.to_hold(system, allowed)
    return app


def detected(app) -> list:
    """The cameras of a detection that this run can open. A camera that the run must not open has no mode list."""
    found = CaptureApp.detect(app)["cameras"]
    held = app.held_now()
    assert not [camera for camera in found if camera["camera_id"] in held and camera["modes_read"]], found
    return [camera for camera in found if camera["modes_read"]]


def test_t_unx_135_a_real_camera_through_the_app(monkeypatch):
    from skellycam.core.camera.config.camera_config import CameraConfig
    from skellycam.core.camera.config.image_resolution import ImageResolution

    app = guarded_app(monkeypatch, opens_the_kiyo_pro=True)
    try:
        found = detected(app)
        cameras = [camera for camera in found
                   if not camera["virtual"] and camera["supported_modes"]
                   and (WANTED == camera["path"] or WANTED.lower() in camera["name"].lower())]
        assert all(camera["backend"] == "v4l2" for camera in cameras), cameras
        if not cameras:
            pytest.skip(f"no camera with a mode at 30 fps and the name part {WANTED!r}")
        for camera in cameras:
            mode = camera["supported_modes"][0]
            if KIYO_PRO_ID:  # its one open is at 1280x720 and 30 fps, not at its first mode
                mode = next((mode for mode in camera["supported_modes"] if (mode["width"], mode["height"]) == (1280, 720)
                             and 30.0 in mode["framerates"]), None)
                assert mode is not None, camera["supported_modes"]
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


def test_t_unx_137_a_recording_of_each_camera_through_the_app(monkeypatch, tmp_path):
    from skellycam.core.camera.config.camera_config import CameraConfig
    from skellycam.core.camera.config.image_resolution import ImageResolution
    from skellycam.core.take_recorder.sidecar import MISSING

    folder = Path(RECORD_DIR) if RECORD_DIR else tmp_path
    folder.mkdir(parents=True, exist_ok=True)
    app = guarded_app(monkeypatch)
    try:
        found = detected(app)
        cameras = {camera["camera_id"]: camera for camera in found
                   if not camera["virtual"]
                   and any((mode["width"], mode["height"]) == (1280, 720) and 30.0 in mode["framerates"]
                           for mode in camera["supported_modes"])}
        if not cameras:
            pytest.skip("no camera with the mode 1280x720 at 30 fps")
        configs = {camera_id: CameraConfig(camera_id=camera_id, camera_index=camera["index"],
                                           camera_name=camera["name"], framerate=30.0, exposure_mode="MANUAL",
                                           exposure=-7, resolution=ImageResolution(width=1280, height=720))
                   for camera_id, camera in cameras.items()}

        def apply(ids) -> dict:
            response = app.apply([configs[camera_id] for camera_id in ids])
            assert response.status_code == 200, response.text
            for camera_id in ids:
                app.wait_state(camera_id, "ready", "too_slow", "failed", "dead", timeout=60)
            return {camera_id: app.status(camera_id) for camera_id in ids}

        first = apply(list(configs))
        not_started = {cameras[camera_id]["name"]: dict(state=status["state"], failure=status.get("failure"))
                       for camera_id, status in first.items() if status["state"] != "ready"}
        ids = [camera_id for camera_id, status in first.items() if status["state"] == "ready"]
        assert ids, not_started
        if not_started:  # 73SV 6: the largest set that starts. A recording needs each camera of the group `ready`
            response = app.client.delete("/skellycam/camera/group/close/all")
            assert response.status_code == 200, response.text
            again = apply(ids)
            assert all(status["state"] == "ready" for status in again.values()), again
        time.sleep(3.0)  # the first fit of each clock model

        response = app.record_start(folder)
        assert response.status_code == 200, response.text
        end, states = time.monotonic() + RECORD_S, {camera_id: set() for camera_id in ids}
        while time.monotonic() < end:
            time.sleep(min(2.0, max(0.0, end - time.monotonic())))
            for camera_id in ids:
                states[camera_id].add(app.state(camera_id))
        response = app.record_stop()
        assert response.status_code == 200, response.text
        live = {camera_id: app.status(camera_id) for camera_id in ids}
        response = app.client.delete("/skellycam/camera/group/close/all")
        assert response.status_code == 200, response.text
        diagnostics = app.manager.diagnostics()

        results, problems = {}, []
        for camera_id in ids:
            name, data, rows = cameras[camera_id]["name"], diagnostics.get(camera_id) or {}, take_rows(folder, camera_id)
            no_sample = sum(1 for row in rows if row.sample_ns is None)
            missing = sum(1 for row in rows if row.flags & MISSING)
            allowed = (data.get("pts_missing") or 0) + (data.get("pts_out_of_window") or 0)
            numbers = [row.source_frame_number for row in rows]
            # a frame that the gate of the group did not take: a faster camera gives more frames than the group takes
            skipped = sum(after - before - 1 for before, after in zip(numbers, numbers[1:]))
            replaced = live[camera_id].get("replaced_count")
            warned = [w for w in take_warnings(folder, "camera_gap") if w["camera_key"].startswith(camera_id)]
            # recorder.md 7.8: 32 camera time, 64 driver time, 0 in a row with no `sample_ns`
            mark = {"camera": 32, "driver": 64}.get(data.get("ts_kind"))
            marks = Counter((row.sample_ns is not None, row.flags & 96) for row in rows)
            result = dict(states=sorted(states[camera_id]), rows=len(rows), missing_rows=missing, no_sample_ns=no_sample,
                          rows_camera_time=marks[True, 32], rows_driver_time=marks[True, 64],
                          rows_wrong_mark=sum(marks.values()) - marks[True, mark] - marks[False, 0],
                          measured_fps=live[camera_id].get("measured_fps"), skipped_frames=skipped,
                          replaced_count=replaced, camera_gap_warnings=len(warned),
                          **{key: data.get(key) for key in (
                              "ts_kind", "ts_kind_reason", "frames", "pts_frames", "pts_missing", "pts_out_of_window",
                              "sequence_gaps", "sequence_lost", "error_flag_frames", "failed_calls", "fail_code",
                              "restore_ok", "restore_failed", "usb_alt", "usb_alt_left", "meta_node")})
            results[name + " " + camera_id] = result
            checks = {
                "it is `recording` to the stop": states[camera_id] == {"recording"},
                "rows for 80 % of the time at 30 fps or more": len(rows) >= 0.8 * 30.0 * RECORD_S,
                "no `missing` row": missing == 0,
                "no `sequence` gap": (data.get("sequence_gaps"), data.get("sequence_lost")) == (0, 0),
                "no lost frame that the count of replaced frames does not explain":
                    replaced is not None and skipped <= replaced and bool(warned) == bool(skipped),
                "a kind of time": data.get("ts_kind") in ("camera", "driver"),
                "camera stamps in each row": data.get("ts_kind") != "camera" or no_sample <= allowed,
                "a reason and a driver time in each row": data.get("ts_kind") != "driver" or (
                    data.get("ts_kind_reason") in DRIVER_REASONS and no_sample == 0),
                "the kind of time in the flags of each row": mark is not None and set(marks) <= {(True, mark), (False, 0)},
                "no line `# sample_time`": b"# sample_time" not in take_files(folder)[camera_id][1].read_bytes(),
                "the restore passed": data.get("restore_ok") is True,
                "no USB reservation after the close": data.get("usb_alt_left") == 0,
            }
            problems += [f"{name} ({camera_id}): not true: {what}" for what, good in checks.items() if not good]
        record_result("T-UNX-137", seconds=RECORD_S, folder=str(folder), cameras=results, not_started=not_started,
                      problems=problems)
        assert not problems, problems
    finally:
        app.close()


def bandwidth_mode(camera) -> tuple | None:
    """(width, height, rate) of T-UNX-138 for one camera, or None when it has no mode of the scope."""
    if MODES == "720p30":
        return (1280, 720, 30.0) if any((mode["width"], mode["height"]) == (1280, 720) and 30.0 in mode["framerates"]
                                        for mode in camera["supported_modes"]) else None
    assert MODES.startswith("largest@"), MODES
    rate = float(MODES.removeprefix("largest@"))
    assert rate >= 30.0, "73SV 3: no mode below 30 fps"
    sizes = [(mode["width"] * mode["height"], mode["width"], mode["height"]) for mode in camera["supported_modes"]
             if mode["height"] >= 720 and mode["width"] >= 1280 and rate in mode["framerates"]]
    return (*max(sizes)[1:], rate) if sizes else None


def usb_alternate_settings() -> dict:
    """{node name: the alternate setting of its video streaming interface} from sysfs. No camera is opened."""
    found = {}
    for node in sorted(Path("/sys/class/video4linux").glob("video*")):
        device = (node / "device").resolve().parent
        for interface in device.glob(f"{device.name}:*"):
            try:
                if (interface / "bInterfaceClass").read_text().strip() == "0e" and \
                        (interface / "bInterfaceSubClass").read_text().strip() == "02":
                    found[node.name] = int((interface / "bAlternateSetting").read_text())
            except (OSError, ValueError):
                continue
    return found


def test_t_unx_138_each_camera_starts_at_the_same_time(monkeypatch):
    from skellycam.core.camera.config.camera_config import CameraConfig
    from skellycam.core.camera.config.image_resolution import ImageResolution

    app = guarded_app(monkeypatch)
    try:
        found = detected(app)
        cameras = {camera["camera_id"]: camera for camera in found
                   if not camera["virtual"] and bandwidth_mode(camera)}
        if not cameras:
            pytest.skip("no camera with a mode of the scope")
        modes = {camera_id: bandwidth_mode(camera) for camera_id, camera in cameras.items()}
        configs = [CameraConfig(camera_id=camera_id, camera_index=camera["index"], camera_name=camera["name"],
                                framerate=modes[camera_id][2], exposure_mode="MANUAL", exposure=-7,
                                resolution=ImageResolution(width=modes[camera_id][0], height=modes[camera_id][1]))
                   for camera_id, camera in cameras.items()]
        response = app.apply(configs)
        assert response.status_code == 200, response.text
        # camera-requests.md 2.4: a request at 60 fps with a slow camera falls the group back to 30 fps, with a warning
        warnings = [item.get("kind") for item in response.json().get("warnings") or []]
        for camera_id in cameras:
            app.wait_state(camera_id, "ready", "too_slow", "failed", "dead", timeout=90)
        time.sleep(10.0)
        live = {camera_id: app.status(camera_id) for camera_id in cameras}
        response = app.client.delete("/skellycam/camera/group/close/all")
        assert response.status_code == 200, response.text
        diagnostics = app.manager.diagnostics()
        settings = usb_alternate_settings()

        results, problems = {}, []
        for camera_id, camera in cameras.items():
            status, data = live[camera_id], diagnostics.get(camera_id) or {}
            code = (status.get("failure") or {}).get("code")
            node = Path(camera["path"]).name
            results[camera["name"] + " " + camera_id] = dict(
                mode=modes[camera_id], state=status["state"], code=code, reason=(status.get("failure") or {}).get("reason"),
                measured_fps=status.get("measured_fps"), usb_link=camera["usb_link"], sysfs_alt_after=settings.get(node),
                opened=status.get("mode"), frame_count=status.get("frame_count"),
                replaced_count=status.get("replaced_count"),
                **{key: data.get(key) for key in ("usb_alt", "usb_alt_left", "sequence_gaps", "sequence_lost",
                                                  "error_flag_frames", "failed_calls", "call", "restore_ok", "frames",
                                                  "requested_fps_num", "requested_fps_den", "granted_fps_num",
                                                  "granted_fps_den", "granted_w", "granted_h")})
            checks = {
                "it runs, or the bus or the rate check refused it":
                    status["state"] in ("ready", "too_slow") or (status["state"] == "failed"
                                                                 and code in ("usb-bandwidth", "rate-low")),
                "no USB reservation after the close": data.get("usb_alt_left") in (0, None) and settings.get(node) == 0,
            }
            problems += [f"{camera['name']} ({camera_id}): not true: {what}" for what, good in checks.items() if not good]
        record_result("T-UNX-138", modes=MODES, warnings=warnings, cameras=results, problems=problems)
        assert not problems, problems
    finally:
        app.close()

"""A failed camera start says what was requested, what happened, why, and what to try (port from sfn26).

The failure objects are those of specs/windows-capture.md section 12. The manager gives the explanation as one
`start_failure` warning item of the apply response.
"""
import asyncio
import errno
import multiprocessing
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from skellycam.core.camera.capture.media_foundation import errors as windows_errors
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.core.camera.capture.v4l2 import errors as linux_errors
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.core.camera_group import camera_group_manager as manager_module
from skellycam.core.camera_group import camera_start_failure as start_failure
from skellycam.core.camera_group.camera_group import CameraGroup
from skellycam.core.camera_group.camera_start_failure import explain_start_failure
from skellycam.core.ipc.process_management.worker_registry import WorkerRegistry


def configs(*camera_ids, fps=90.0):
    return {camera_id: CameraConfig(camera_id=camera_id, camera_index=index, resolution={"width": 1280, "height": 720},
                                    framerate=fps, capture_fourcc="MJPG")
            for index, camera_id in enumerate(camera_ids)}


def failure(camera_id, stage, reason):
    return {camera_id: dict(camera_id=camera_id, stage=stage, reason=reason)}


def detected(**connections):
    # no mode list: the request opens no YUY2 or NV12 (13.2), also on the Media Foundation default of Windows (14.2)
    return [SimpleNamespace(camera_id=camera_id, usb_link=version, capture_modes=None)
            for camera_id, version in connections.items()]


def test_usb_reset_is_explained_with_connections_and_advice():
    text = explain_start_failure(failure("a272", "first frame", "no frame for 2 s"), configs("1b2b", "891e", "a272"),
                                 detected(**{"1b2b": "USB 3", "891e": "USB 2"}), usb_disconnects=11)
    assert "Could not start 1 of 3 camera(s) with these settings." in text
    assert "1b2b (USB 3): MJPG 1280×720 at 90 fps" in text and "891e (USB 2)" in text
    assert "a272 (USB link unknown)" in text
    assert "Camera a272 failed during first frame: no frame for 2 s." in text
    assert "Windows reported 11 USB device disconnection(s) during the start." in text
    assert "Not detected after the failure: a272." in text
    assert "USB controller reset" in text and "Lower the frame rate or resolution" in text


def test_a_camera_without_frames_is_explained_without_claiming_a_reset():
    text = explain_start_failure(failure("9412", "warm-up", "not ready in 15 s"), configs("1b2b", "9412", fps=30.0),
                                 detected(**{"1b2b": "USB 3", "9412": "USB 3"}), usb_disconnects=0)
    assert "in use by another program" in text and "Close other programs" in text
    assert "reset" not in text


def test_a_camera_that_cannot_open_is_explained():
    text = explain_start_failure(failure("1b2b", "open", "in use by another program"), configs("1b2b"),
                                 detected(**{"1b2b": "USB 3"}), usb_disconnects=None)
    assert "could not be opened" in text and "check its cable" in text


def test_a_reason_that_already_says_what_to_do_gets_no_explanation():
    reason = "declared 30.00 fps, measured 25.76 fps. Camera is slow. Try adding more light"
    assert explain_start_failure(failure("1b2b", "rate check", reason), configs("1b2b"),
                                 detected(**{"1b2b": "USB 3"}), usb_disconnects=0) is None


def refused(camera_id, capture_failure):
    """The failure object of a camera whose source raised `capture_failure`."""
    return {camera_id: dict(camera_id=camera_id, stage=capture_failure.stage, reason=capture_failure.reason,
                            code=capture_failure.code)}


def streamon(number):
    return linux_errors.failure(OSError(number, "refused"), "streamon")


def explained(failures, usb_disconnects=0, missing=()):
    """The lines "Why" and "What to try" for a group of three cameras."""
    links = {"1b2b": "USB 2", "891e": "USB 2", "a272": "USB 3"}
    text = explain_start_failure(failures, configs(*links, fps=30.0),
                                 detected(**{camera_id: link for camera_id, link in links.items()
                                             if camera_id not in missing}), usb_disconnects)
    _, _, _, why, advice = text.split("\n")
    return why, advice


NO_ROOM = ("Why: The USB connection has no room for camera 891e. All cameras on one USB port of the computer share what that "
           "port can carry, also through a hub.")
MAKE_ROOM = ("What to try: Plug it into another USB port of the computer, not into the same hub. Or use fewer cameras on that "
             "port. A lower resolution or frame rate can also help.")


@pytest.mark.parametrize("capture_failure", [
    *(streamon(number) for number in (errno.ENOSPC, errno.EIO, errno.ENOMEM, errno.EFBIG)),
    *(windows_errors.failure(0x800718CF, stage) for stage in ("start stream", "first frame", "set mode"))],
    ids=lambda failure: f"{failure.stage}: {failure.reason}")
def test_t_unx_176_a_camera_that_the_usb_bus_refused_gets_the_text_of_its_code(capture_failure):
    """T-UNX-176: the text of `usb-bandwidth` follows the code, on Linux and on Windows (camera-requests.md 1.5)."""
    assert capture_failure.code == "usb-bandwidth"
    assert explained(refused("891e", capture_failure)) == (NO_ROOM, MAKE_ROOM)


def test_t_unx_176_two_refused_cameras_are_named_in_one_text():
    why, advice = explained(refused("1b2b", streamon(errno.ENOSPC)) | refused("891e", streamon(errno.ENOSPC)))
    assert why == NO_ROOM.replace("camera 891e", "cameras 1b2b and 891e")
    assert advice == MAKE_ROOM.replace("Plug it", "Plug each of them")


def test_t_unx_176_the_text_of_another_failure_comes_after_it_unchanged():
    room = refused("891e", streamon(errno.ENOSPC))
    silent = failure("a272", "first frame", "no frame in 5 s")
    why, advice = explained(silent)
    assert "in use by another program" in why, "the text of a camera that sends no frames stays"
    assert explained(room | silent) == explained(silent | room) == (
        f"{NO_ROOM} {why.removeprefix('Why: ')}", f"{MAKE_ROOM} {advice.removeprefix('What to try: ')}")
    why, advice = explained(silent, usb_disconnects=2, missing=("a272",))
    assert "USB controller reset" in why
    assert explained(room, usb_disconnects=2, missing=("a272",)) == (
        f"{NO_ROOM} {why.removeprefix('Why: ')}", f"{MAKE_ROOM} {advice.removeprefix('What to try: ')}")
    assert explained(room | failure("a272", "rate check", "too slow")) == (NO_ROOM, MAKE_ROOM), "it says what to do itself"


def test_t_unx_176_a_camera_in_use_at_the_start_of_the_stream_keeps_its_text():
    busy = streamon(errno.EBUSY)
    assert (busy.code, busy.stage) == ("camera-in-use", "start stream")
    why, advice = explained(refused("891e", busy))
    assert "in use by another program" in why and "Close other programs" in advice and "no room" not in why


def no_access():
    return linux_errors.failure(OSError(errno.EACCES, "refused"), "open")


def no_image():
    return CaptureFailure("first frame", "no frame in 5 s", code="first-frame-timeout")


CODE_TEXTS = [
    (no_access, "Your user has no permission to use camera 891e.",
     'Add your user to the group "video". Then log out and log in again.'),
    (no_image, "Camera 891e opened but sent no image.",
     "Unplug it and plug it in again. If that does not help, try another cable or USB port.")]


@pytest.fixture
def on_linux(monkeypatch):
    monkeypatch.setattr(start_failure.platform, "system", lambda: "Linux")


@pytest.mark.parametrize("made, why, advice", CODE_TEXTS, ids=["no-access", "first-frame-timeout"])
def test_t_unx_178_no_access_and_no_first_image_get_the_text_of_their_code(on_linux, made, why, advice):
    """T-UNX-178: the texts of camera-requests.md 1.5 on Linux, for one camera and for two."""
    assert explained(refused("891e", made())) == (f"Why: {why}", f"What to try: {advice}")
    both = "cameras 1b2b and 891e"
    assert explained(refused("1b2b", made()) | refused("891e", made())) == (
        f"Why: {why.replace('camera 891e', both).replace('Camera 891e', both.capitalize())}",
        f"What to try: {advice.replace('Unplug it', 'Unplug each of them')}")


def test_t_unx_178_the_texts_of_the_codes_come_in_one_order_and_then_the_other_texts(on_linux):
    (_, access_why, access_advice), (_, image_why, image_advice) = CODE_TEXTS
    image_why = image_why.replace("891e", "a272")
    room = refused("1b2b", streamon(errno.ENOSPC))
    assert explained(refused("a272", no_image()) | refused("891e", no_access()) | room) == (
        f"{NO_ROOM.replace('891e', '1b2b')} {access_why} {image_why}", f"{MAKE_ROOM} {access_advice} {image_advice}")
    silent = failure("1b2b", "warm-up", "not ready in 15 s")
    why, advice = explained(silent)
    assert explained(silent | refused("891e", no_access())) == (
        f"Why: {access_why} {why.removeprefix('Why: ')}", f"What to try: {access_advice} {advice.removeprefix('What to try: ')}")
    why, advice = explained(silent, missing=("1b2b",))
    assert explained(refused("a272", no_image()), missing=("1b2b",)) == (
        f"Why: {image_why} {why.removeprefix('Why: ')}", f"What to try: {image_advice} {advice.removeprefix('What to try: ')}")


def test_t_unx_178_on_windows_a_camera_with_no_first_image_keeps_its_text(monkeypatch):
    monkeypatch.setattr(start_failure.platform, "system", lambda: "Windows")
    why, advice = explained(refused("891e", no_image()))
    assert why.startswith("Why: A camera that opens but sends no frames is usually in use by another program")
    assert advice.startswith("What to try: Close other programs")


def test_ids_that_are_not_detection_ids_do_not_read_as_missing_cameras():
    text = explain_start_failure(failure("cam0", "open", "camera not found"), configs("cam0", "cam1"),
                                 detected(**{"1b2b": "USB 3"}), usb_disconnects=0)
    assert "Not detected after the failure" not in text


def test_default_frame_rate_is_named_as_such():
    text = explain_start_failure(failure("1b2b", "open", "camera not found"), configs("1b2b", fps=-1.0),
                                 detected(**{"1b2b": "USB 3"}), 0)
    assert "at the camera's default frame rate" in text


def test_a_failed_detection_still_gives_the_explanation(monkeypatch):
    def detection_fails():
        raise RuntimeError("no detection")

    monkeypatch.setattr(start_failure, "usb_disconnects_since", lambda started: None)
    text = start_failure.describe_start_failure(failure("1b2b", "open", "camera not found"), configs("1b2b"),
                                                start_failure.datetime.now(start_failure.timezone.utc),
                                                detection_fails)
    assert "1b2b (USB link unknown)" in text and "could not be opened" in text


def test_the_manager_adds_one_start_failure_warning(monkeypatch):
    registry = MagicMock(spec=WorkerRegistry)
    registry.heartbeat_timestamp = multiprocessing.Value("d", 0.0)
    manager = manager_module.CameraGroupManager(global_kill_flag=multiprocessing.Value("b", False),
                                                worker_registry=registry)
    requested = configs("1b2b", "891e")
    manager.detected_cameras = {camera.camera_id: camera for camera in detected(**{"1b2b": "USB 3", "891e": "USB 2"})}
    failures = failure("891e", "first frame", "no frame for 2 s")
    group = Mock(spec=CameraGroup, configs=requested)
    monkeypatch.setattr(manager, "_check_request", lambda *_: ([], True))
    monkeypatch.setattr(manager, "_create_and_start", AsyncMock(return_value=(group, failures)))
    requests = []

    def device_list(**kwargs):
        requests.append(kwargs)
        return detected(**{"1b2b": "unknown", "891e": "unknown"})  # a device list has no link; the stored detection has it

    monkeypatch.setattr(manager_module, "detect_available_cameras", device_list)
    monkeypatch.setattr(start_failure, "usb_disconnects_since", lambda started: None)

    _, returned_failures, warnings = asyncio.run(manager.create_or_update_camera_group(requested))
    assert returned_failures is failures  # the failure objects of section 12 do not change
    [item] = warnings
    assert item["kind"] == "start_failure" and item["camera_ids"] == ["891e"]
    assert "891e (USB 2): MJPG 1280×720 at 90 fps" in item["text"] and "sends no frames" in item["text"]
    assert requests == [dict(modes=False)]  # review item 4: the device list only; no camera is activated

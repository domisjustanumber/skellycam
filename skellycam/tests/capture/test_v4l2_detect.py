"""T-UNX-04, 05, 07, 08, 09 and the detection part of T-UNX-30: the V4L2 detection of specs/unix-capture.md 4.3.1 on
the fake of 6.2. Each system.
"""

import errno
import json
import logging

import pytest

from skellycam.core.camera.capture import bounded
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.core.camera.capture.v4l2 import abi, detect
from skellycam.tests.capture import fake_v4l2
from skellycam.tests.capture.fake_v4l2 import MJPG, YUYV, FakeCamera, FakeV4L2System

PORT = "v4l2:port:046d:085c:pci0000:00/14.0/usb2"  # the port text of the fake (A-2)


def tree() -> tuple[FakeV4L2System, list[FakeCamera]]:
    cameras = [FakeCamera(0, card="C922 Pro Stream Webcam", serial="ABC12345", port="3-1"),
               FakeCamera(2, card="Global Shutter Camera", vendor="32e4", product="9281", port="3-2"),
               FakeCamera(4, card="Global Shutter Camera", vendor="32e4", product="9281", port="3-3.1"),
               FakeCamera(6, card="Dummy video device", driver="v4l2 loopback", port=None, has_meta=False),
               FakeCamera(7, card="Locked Cam", port="3-4", open_errno=errno.EACCES)]
    return FakeV4L2System(*cameras), cameras


def test_t_unx_04_detection_on_a_fake_tree():
    system, cameras = tree()
    found = detect.scan(system)
    assert [camera.path for camera in found.cameras] == ["/dev/video0", "/dev/video2", "/dev/video4", "/dev/video6",
                                                         "/dev/video7"]
    assert (found.nodes_seen, found.nodes_skipped_meta) == (9, 4)  # each metadata node is skipped
    assert [camera.meta_path for camera in found.cameras] == ["/dev/video1", "/dev/video3", "/dev/video5", None,
                                                              "/dev/video8"]
    assert [camera.virtual for camera in found.cameras] == [False, False, False, True, False]
    assert [camera.id_source for camera in found.cameras] == ["serial", "id-path", "id-path", "id-path", "id-path"]
    assert [camera.has_serial for camera in found.cameras] == [True, False, False, False, False]
    assert [camera.access for camera in found.cameras] == ["video-group"] * 4 + ["none"]
    locked = found.cameras[4]
    assert locked.native is None and locked.name == "Locked Cam" and (locked.vendor_id, locked.product_id) == (0x046d, 0x085c)
    infos = [detect.device_info(index, camera) for index, camera in enumerate(found.cameras)]
    assert [info.modes_read for info in infos] == [True, True, True, True, False]
    assert all(info.backend == "v4l2" for info in infos) and infos[0].name == "C922 Pro Stream Webcam"
    assert len({info.camera_id for info in infos}) == 5
    sent = json.dumps([info.model_dump() for info in infos])
    assert "ABC12345" not in sent and "3-3.1" not in sent  # the identity input is never sent
    # the fake checked the number and the struct size of each ioctl; a node is closed after its read
    assert system.handles == {} and all(flags == detect.OPEN_FLAGS for flags in system.open_flags)


def test_t_unx_05_the_mode_lists():
    camera = FakeCamera(0, formats=[
        (YUYV, [(640, 480, [(1, 30)])]),
        (MJPG, [(1920, 1080, [(1, 30), (1, 60), (1, 15), (1001, 30000)]),
                (1280, 720, ("range", (1, 60), (1, 5))),
                (800, 600, [(1, 15)])])])
    found = detect.scan(FakeV4L2System(camera)).cameras[0]
    info = detect.device_info(0, found)
    assert [mode.model_dump() for mode in info.supported_modes] == [
        {"width": 1920, "height": 1080, "framerates": [29.97, 30.0, 60.0]},
        {"width": 1280, "height": 720, "framerates": [29.97, 30.0, 60.0]}]
    assert found.interval_types == "mixed"
    assert {(mode.fps_num, mode.fps_den) for mode in found.native if mode.width == 1280} == {(30000, 1001), (30, 1),
                                                                                           (60, 1)}
    assert all(mode.format == "MJPG" for mode in found.native)  # the first build lists MJPG only


def test_t_unx_07_the_inputs_of_the_camera_id():
    system, cameras = tree()
    found = detect.scan(system).cameras
    assert found[0].id_input == "v4l2:serial:046d:085c:ABC12345:1.0"
    assert (found[1].id_input, found[2].id_input) == ("v4l2:port:32e4:9281:pci0000:00/14.0/usb2/2:1.0",
                                                       "v4l2:port:32e4:9281:pci0000:00/14.0/usb2/3.1:1.0")
    assert found[3].id_input == "v4l2:port:video6"  # no USB device
    assert len({camera.camera_id for camera in found}) == 5
    alone = detect.scan(FakeV4L2System(cameras[0])).cameras[0]
    assert alone.camera_id == found[0].camera_id == detect.camera_id_of("v4l2:serial:046d:085c:ABC12345:1.0")
    other_port = detect.scan(FakeV4L2System(FakeCamera(0, serial="ABC12345", port="3-7"))).cameras[0]
    assert other_port.camera_id == found[0].camera_id  # a camera with a serial keeps its ID on another port
    import hashlib
    assert alone.camera_id == format(int.from_bytes(hashlib.sha256(alone.id_input.encode()).digest()[:2], "big"), "04x")


def test_t_unx_08_one_serial_text_on_two_cameras_and_a_forced_collision(caplog, monkeypatch):
    pair = [FakeCamera(0, card="OV9281", serial="20200316", port="3-1"),
            FakeCamera(2, card="OV9281", serial="20200316", port="3-2"),
            FakeCamera(4, card="Other", serial="XYZ", port="3-3")]
    with caplog.at_level(logging.WARNING):
        found = detect.scan(FakeV4L2System(*pair)).cameras
    assert [camera.id_input for camera in found] == [f"{PORT}/1:1.0", f"{PORT}/2:1.0", "v4l2:serial:046d:085c:XYZ:1.0"]
    assert [camera.id_source for camera in found] == ["id-path", "id-path", "serial"]
    assert [camera.has_serial for camera in found] == [True, True, True]
    assert "same serial number" in caplog.text and "video0, video2" in caplog.text and "20200316" not in caplog.text
    monkeypatch.setattr(detect, "camera_id_of", lambda text: "beef")
    with pytest.raises(ValueError, match="colliding camera IDs: beef. Device paths: /dev/video0 and /dev/video2"):
        detect.scan(FakeV4L2System(*pair))


def test_t_unx_09_a_querycap_that_hangs_in_the_scan():
    system, cameras = tree()
    system.hang("QUERYCAP", cameras[1])
    try:
        with pytest.raises(CaptureFailure) as raised:
            detect.scan(system, call=lambda what, function, camera_id=None: bounded.call(
                "detection", what, function, limit_s=0.2))
    finally:
        system.release_hang.set()
    assert raised.value.hung and raised.value.stage == "detection" and raised.value.code == "hung"


def test_t_unx_09_the_detection_child_ends_after_a_hang(monkeypatch):
    monkeypatch.setattr(detect, "STEP_LIMIT_S", 3.0)
    with pytest.raises(CaptureFailure) as raised:
        detect.detect_v4l2_cameras(factory=fake_v4l2.hanging_system)
    assert raised.value.hung and raised.value.code == "hung" and raised.value.stage == "detection"
    # [W 7.6 item 16]: the failure names the camera of the hang, so that the manager holds it at the next detection
    assert raised.value.hung_camera_id == detect.camera_id_of(f"{PORT}/2:1.0")
    found = detect.detect_v4l2_cameras(factory=fake_v4l2.hanging_system, hold=frozenset({raised.value.hung_camera_id}))
    assert [(info.path, info.modes_read) for info in found] == [("/dev/video0", True), ("/dev/video2", False)]
    # with `modes` False the scan opens no node, so a node that hangs does not stop it
    listed = detect.detect_v4l2_cameras(modes=False, factory=fake_v4l2.hanging_system)
    assert [(info.path, info.modes_read, info.camera_id) for info in listed] == [
        ("/dev/video0", False, found[0].camera_id), ("/dev/video2", False, found[1].camera_id)]
    found = detect.detect_v4l2_cameras(factory=fake_v4l2.two_camera_system)  # the main process runs on
    assert [(info.path, info.backend, info.modes_read) for info in found] == [("/dev/video0", "v4l2", True),
                                                                             ("/dev/video2", "v4l2", True)]
    assert found[0].camera_id == detect.camera_id_of("v4l2:serial:046d:085c:S1:1.0")


def test_a_camera_of_hold_is_not_opened():
    system, cameras = tree()
    held = detect.scan(system).cameras[1].camera_id
    system.calls.clear()
    found = detect.scan(system, hold=frozenset({held}))
    # neither the capture node nor the metadata node of the held camera
    assert not [call for call in system.calls if call.startswith(("video2:", "video3:"))] and "video0:open" in system.calls
    assert found.cameras[1].camera_id == held and found.cameras[1].native is None


def no_access(system):
    system.fail("open", errno.EACCES, system.cameras[1], times=99)


def hold_second(system):
    return frozenset({detect.scan(system, probe=False).cameras[1].camera_id})


@pytest.mark.parametrize("cameras, change", [
    ([FakeCamera(0, serial="S1", port="3-1"), FakeCamera(2, port="3-2")], None),
    ([FakeCamera(0, serial="SAME", port="3-1"), FakeCamera(2, serial="SAME", port="3-2")], None),
    ([FakeCamera(0, serial="S1", port="3-1"), FakeCamera(2, serial="S2", port="3-2")], no_access),
    ([FakeCamera(0, serial="S1", port="3-1"), FakeCamera(2, serial="S2", port="3-2")], hold_second),
])
def test_t_unx_136_a_scan_that_opens_no_node_gives_the_same_cameras(cameras, change):
    """The open of a camera uses this form (4.3.2 step 1): it must find the `camera_id` of the detection."""
    system = FakeV4L2System(*cameras)
    hold = (change(system) if change else None) or frozenset()
    opened = detect.scan(system, hold=hold)
    system.calls.clear()
    quiet = detect.scan(system, probe=False)
    assert system.calls == []
    assert [(c.path, c.camera_id, c.id_source, c.meta_path) for c in quiet.cameras] == [
        (c.path, c.camera_id, c.id_source, c.meta_path) for c in opened.cameras]
    assert all(c.native is None and c.driver is None for c in quiet.cameras)
    assert (quiet.nodes_seen, quiet.nodes_skipped_meta) == (4, 2)


def test_t_unx_136_two_capture_nodes_with_no_metadata_node_between():
    """A driver with capture nodes at `index` 0 and 1 (for example uvcvideo when a metadata node was not made): two
    cameras, not a refused detection. `find` (the search of the open) gives each one by its `camera_id`."""
    first, second = FakeCamera(0, serial="S1", port="3-1", has_meta=False), FakeCamera(1, serial="S1", port="3-1", has_meta=False)
    system = FakeV4L2System(first, second)
    system.files["/sys/class/video4linux/video1/index"] = "1"
    found = detect.scan(system).cameras
    assert [(c.path, c.id_input, c.meta_path) for c in found] == [
        ("/dev/video0", "v4l2:serial:046d:085c:S1:1.0", None), ("/dev/video1", "v4l2:serial:046d:085c:S1:1.0:1", None)]
    assert detect.find(system, found[1].camera_id).path == "/dev/video1"
    assert detect.find(system, found[0].camera_id).path == "/dev/video0" and detect.find(system, "0000") is None


def test_t_unx_136_a_held_camera_keeps_the_modes_of_the_last_detection():
    """[W 7.6 items 6, 13]: the detection does not open a camera of `hold`. Its row of the last result stays."""
    first = detect.detect_v4l2_cameras(factory=fake_v4l2.two_camera_system)
    known = {info.camera_id: info for info in first}
    again = detect.detect_v4l2_cameras(factory=fake_v4l2.two_camera_system, known=known,
                                       hold=frozenset({first[1].camera_id}))
    assert [(info.path, info.modes_read, info.supported_modes) for info in again] == [
        (info.path, True, info.supported_modes) for info in first] and again[1].supported_modes
    unknown = detect.detect_v4l2_cameras(factory=fake_v4l2.two_camera_system, known={},
                                         hold=frozenset({first[1].camera_id}))
    assert (unknown[1].modes_read, unknown[1].needs_detect, unknown[0].needs_detect) == (False, True, False)
    # another model on the same port and the same node is another camera (T-UNX-230): not the old row, and not held
    moved = detect.detect_v4l2_cameras(factory=fake_v4l2.other_model_system, known=known,
                                       hold=frozenset({first[1].camera_id}))
    assert moved[1].camera_id != first[1].camera_id and moved[1].vendor_id == 0x2222
    assert (moved[1].modes_read, moved[1].needs_detect) == (True, False)


def test_t_unx_136_a_hang_at_a_metadata_node_names_its_camera(monkeypatch):
    monkeypatch.setattr(detect, "STEP_LIMIT_S", 3.0)
    with pytest.raises(CaptureFailure) as raised:
        detect.detect_v4l2_cameras(factory=fake_v4l2.hanging_meta_system)
    assert raised.value.hung_camera_id == detect.camera_id_of(f"{PORT}/2:1.0")  # the camera, not its second node


def test_t_unx_136_two_capture_nodes_of_one_device_are_two_cameras():
    """A device with two streams has two capture nodes under one interface folder: `index` 0 and 2."""
    system = FakeV4L2System(FakeCamera(0, serial="S1", port="3-1"), FakeCamera(2, serial="S1", port="3-1"))
    system.files["/sys/class/video4linux/video2/index"] = "2"
    system.files["/sys/class/video4linux/video3/index"] = "3"
    for probe in (True, False):
        found = detect.scan(system, probe=probe).cameras
        assert [(c.path, c.id_input, c.meta_path) for c in found] == [
            ("/dev/video0", "v4l2:serial:046d:085c:S1:1.0", "/dev/video1"),
            ("/dev/video2", "v4l2:serial:046d:085c:S1:1.0:2", "/dev/video3")], probe


@pytest.mark.parametrize("description, release, refused", [
    (abi.AbiDescription(pointer=4, long=4, align64=4, x32=True), "7.0.0", "x32"),
    (abi.ARM32, "5.4.0-rpi", "kernel-before-5.6"),
    (abi.I386, "5.5.19", "kernel-before-5.6"),
])
def test_t_unx_30_detection_refuses_the_system(description, release, refused):
    system = FakeV4L2System(FakeCamera(0), description=description, release=release)
    with pytest.raises(CaptureFailure, match=refused) as raised:
        detect.scan(system)
    assert raised.value.stage == "detection" and system.calls == []  # no node was opened


def test_t_unx_30_a_32_bit_system_on_kernel_5_6_is_not_refused():
    assert abi.refusal(abi.ARM32, "5.6.0") is None and abi.refusal(abi.I386, "6.12.81") is None

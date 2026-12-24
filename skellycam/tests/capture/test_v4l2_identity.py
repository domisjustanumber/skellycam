"""T-UNX-197 to T-UNX-203 and T-UNX-230: the identity of a V4L2 camera from its USB port (specs/unix-capture.md A-2)
and the key of its restore file (4.7.1), on a fake sysfs with the folders of a real system. No camera. Each system.
"""

import json
import logging

import pytest

from skellycam.core.camera.capture import restore_store
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture.fake_v4l2 import FakeCamera, FakeV4L2System
from skellycam.tests.capture.test_device_notifications import real_manager

XHCI = "pci0000:00/0000:00:14.0"
OV9281 = dict(vendor="1bcf", product="2cd1")
AR0234 = dict(vendor="1bcf", product="2d50")


class Tree(FakeV4L2System):
    """`places`: (the interface folder below `/sys/devices/`, the fields of its `FakeCamera`). The root hub gets the
    speed of `speeds` (`usb<N>` -> text), else 480. The nodes are numbered in the order of `places`."""

    def __init__(self, *places, speeds=None):
        cameras = [FakeCamera(2 * n, port=None, **fields) for n, (_, fields) in enumerate(places)]
        super().__init__(*cameras)
        self.speeds = speeds or {}
        for camera, (folder, _) in zip(cameras, places):
            self.plug(camera, folder)

    def plug(self, camera, folder, devnum="5"):
        device = f"/sys/devices/{folder}"
        usb_dir, _, _ = device.rpartition("/")
        for number in (camera.number, camera.number + 1):
            self.links[f"/sys/class/video4linux/video{number}/device"] = device
        self.files.update({f"{usb_dir}/idVendor": camera.vendor, f"{usb_dir}/idProduct": camera.product,
                           f"{usb_dir}/devnum": devnum})
        self.files.pop(f"{usb_dir}/serial", None)
        if camera.serial is not None:
            self.files[f"{usb_dir}/serial"] = camera.serial
        parts = device.split("/")
        root = next((n for n, part in enumerate(parts) if part.startswith("usb")), None)
        if root is not None and self.speeds.get(parts[root], "480") is not None:
            self.files[f"{'/'.join(parts[:root + 1])}/speed"] = self.speeds.get(parts[root], "480")


def inputs(system) -> list:
    return [camera.id_input for camera in detect.scan(system).cameras]


def ids(system, **options) -> list:
    return [camera.camera_id for camera in detect.scan(system, **options).cameras]


def rows(system) -> dict:
    """The rows of a detection, as the main process keeps them."""
    infos = [detect.device_info(index, camera) for index, camera in enumerate(detect.scan(system).cameras)]
    return {info.camera_id: info for info in infos}


def test_t_unx_202_the_restore_key_is_that_of_the_camera_that_the_open_finds(tmp_path):
    """T-UNX-202: two equal cameras are plugged in again in the other order, so `/dev/video0` and `/dev/video2` change
    places, and a group starts with no new detection. Each camera gets the record of its own port."""
    left, right = f"{XHCI}/usb1/1-1/1-1:1.0", f"{XHCI}/usb1/1-2/1-2:1.0"
    system = Tree((left, OV9281), (right, OV9281))
    manager = real_manager()
    manager.restore_store, manager.detected_cameras = tmp_path, rows(system)
    first, second = manager.detected_cameras
    keys = {}
    for camera_id, value in ((first, -4), (second, -6)):
        ident = restore_store.identity(manager.detected_cameras[camera_id], tmp_path)
        record = {"names": ["exposure"], "before": {"exposure": [True, False, value]}, "set": {"exposure": [False, -7]}}
        restore_store.write_entry(tmp_path, ident, record)
        keys[camera_id] = ident["key"]
    assert len(set(keys.values())) == 2
    system.plug(system.cameras[0], right)
    system.plug(system.cameras[1], left)
    assert detect.find(system, first).path == "/dev/video2" and manager.detected_cameras[first].path == "/dev/video0"
    identities = manager._restore_identities([first, second])
    for camera_id, value in ((first, -4), (second, -6)):
        opened = detect.find(system, camera_id)  # the camera process finds the camera again (4.3.2 step 1)
        assert manager.detected_cameras[camera_id].port_text == opened.port_text
        assert identities[camera_id]["key"] == keys[camera_id]
        assert manager.restore_records[camera_id]["before"]["exposure"] == [True, False, value]


def test_t_unx_202_the_three_scans_agree_and_the_port_text_is_never_sent():
    system = Tree((f"{XHCI}/usb1/1-1/1-1:1.0", {}), (f"{XHCI}/usb1/1-2/1-2.1/1-2.1:1.0", OV9281),
                  (f"{XHCI}/usb1/1-3/1-3:1.0", dict(serial="A1234BCD")))
    found = detect.scan(system).cameras
    system.calls.clear()
    assert [(c.id_input, c.port_text) for c in detect.scan(system, probe=False).cameras] == [
        (c.id_input, c.port_text) for c in found]
    assert [detect.find(system, c.camera_id).port_text for c in found] == [c.port_text for c in found]
    assert system.calls == []  # no node was opened
    assert [c.port_text for c in found] == [
        "v4l2:port:046d:085c:pci0000:00/14.0/usb2/1:1.0", "v4l2:port:1bcf:2cd1:pci0000:00/14.0/usb2/2.1:1.0",
        "v4l2:port:046d:085c:pci0000:00/14.0/usb2/3:1.0"]  # also with a serial: the restore key is the port (4.7.1)
    for info in rows(system).values():
        assert info.port_text and "port_text" not in info.model_dump() and "pci0000" not in json.dumps(info.model_dump())


def test_t_unx_202_a_camera_that_is_not_on_usb_has_no_restore_key():
    system = FakeV4L2System(FakeCamera(6, driver="v4l2 loopback", port=None, has_meta=False),
                            FakeCamera(8, port=None))
    system.links["/sys/class/video4linux/video8/device"] = "/sys/devices/platform/vivid.0"
    found = rows(system)
    assert [info.id_input for info in found.values()] == ["v4l2:port:video6", "v4l2:port:vivid.0"]
    for info in found.values():
        assert info.port_text is None and restore_store.identity_input(info) is None
        assert restore_store.identity(info, salt=bytes(32)) is None


def test_t_unx_202_a_row_of_the_last_detection_takes_the_port_text_of_this_one(monkeypatch):
    """A held camera is not opened, so its row stays. The port text in the row is the one of the new scan."""
    system = Tree((f"{XHCI}/usb1/1-1/1-1:1.0", dict(serial="A1234BCD")))
    monkeypatch.setattr(detect.capture_bounded, "in_child",
                        lambda stage, what, target, args, **kwargs: ("ok", detect.scan(system, args[0], probe=args[2])))
    known = {info.camera_id: info.model_copy(update={"port_text": "old"}) for info in detect.detect_v4l2_cameras()}
    again = detect.detect_v4l2_cameras(known=known, hold=frozenset(known))
    assert again[0].modes_read and again[0].port_text == "v4l2:port:046d:085c:pci0000:00/14.0/usb2/1:1.0"


def test_t_unx_197_the_port_text_of_a_laptop():
    """T-UNX-197: the exact inputs: a root port, a port of a hub, both halves, a serial, a second capture node."""
    system = Tree((f"{XHCI}/usb1/1-5/1-5:1.0", dict(serial="200901010001")), (f"{XHCI}/usb1/1-1/1-1:1.0", {}),
                  (f"{XHCI}/usb1/1-2/1-2.1/1-2.1:1.0", OV9281), (f"{XHCI}/usb2/2-2/2-2.4/2-2.4:1.0", AR0234),
                  (f"{XHCI}/usb2/2-2/2-2.4/2-2.4:1.0", AR0234), speeds={"usb2": "10000"})
    system.files["/sys/class/video4linux/video8/index"], system.files["/sys/class/video4linux/video9/index"] = "2", "3"
    assert inputs(system) == [
        "v4l2:serial:046d:085c:200901010001:1.0", "v4l2:port:046d:085c:pci0000:00/14.0/usb2/1:1.0",
        "v4l2:port:1bcf:2cd1:pci0000:00/14.0/usb2/2.1:1.0", "v4l2:port:1bcf:2d50:pci0000:00/14.0/usb3/2.4:1.0",
        "v4l2:port:1bcf:2d50:pci0000:00/14.0/usb3/2.4:1.0:2"]
    assert len(set(ids(system))) == 5


def test_t_unx_198_other_bus_numbers_keep_each_id():
    """T-UNX-198: two controllers whose USB bus numbers swap, and a card in front that gives the bridge another PCI bus
    number: each camera keeps its ID. The two controllers give two IDs for one port chain."""
    before = Tree((f"{XHCI}/usb1/1-1/1-1.3/1-1.3:1.0", OV9281),
                  ("pci0000:00/0000:00:07.0/0000:2b:00.0/0000:2c:02.0/0000:2d:00.0/usb3/3-1/3-1.3/3-1.3:1.0", OV9281))
    after = Tree((f"{XHCI}/usb3/3-1/3-1.3/3-1.3:1.0", OV9281),
                 ("pci0000:00/0000:00:07.0/0000:03:00.0/0000:04:02.0/0000:05:00.0/usb1/1-1/1-1.3/1-1.3:1.0", OV9281))
    assert ids(before) == ids(after) and len(set(ids(before))) == 2
    assert inputs(before)[1] == "v4l2:port:1bcf:2cd1:pci0000:00/07.0/00.0/02.0/00.0/usb2/1.3:1.0"


def test_t_unx_199_a_controller_that_is_not_on_pci(caplog):
    """T-UNX-199: the names of platform folders stay, also a name that only starts like a PCI address."""
    system = Tree(("platform/scb/fd500000.pcie/pci0000:00/0000:00:00.0/0000:01:00.0/usb1/1-1/1-1:1.0", {}),
                  ("platform/axi/1f00200000.usb/xhci-hcd.0/usb3/3-1/3-1:1.0", {}),
                  ("platform/axi/1f00200000.usb/xhci-hcd.1/usb5/5-1/5-1:1.0", {}),
                  ("platform/vhci_hcd.0/usb7/7-1/7-1:1.0", {}),
                  ("platform/0000:01:00.0:a/usb8/8-1/8-1:1.0", {}), ("platform/0000:01:00.0:b/usb9/9-1/9-1:1.0", {}))
    model = "v4l2:port:046d:085c:platform"
    with caplog.at_level(logging.WARNING):
        assert inputs(system) == [
            f"{model}/scb/fd500000.pcie/pci0000:00/00.0/00.0/usb2/1:1.0", f"{model}/axi/1f00200000.usb/xhci-hcd.0/usb2/1:1.0",
            f"{model}/axi/1f00200000.usb/xhci-hcd.1/usb2/1:1.0", f"{model}/vhci_hcd.0/usb2/1:1.0",
            f"{model}/0000:01:00.0:a/usb2/1:1.0", f"{model}/0000:01:00.0:b/usb2/1:1.0"]
    assert caplog.text == ""  # none is a fallback


def test_t_unx_200_the_two_sides_of_a_socket_are_two_ids():
    """T-UNX-200: one port chain on the USB 2 and the USB 3 root hub. The `peer` links change nothing."""
    system = Tree((f"{XHCI}/usb1/1-4/1-4:1.0", AR0234), (f"{XHCI}/usb2/2-4/2-4:1.0", AR0234), speeds={"usb2": "5000"})
    plain = ids(system)
    ports = [f"/sys/devices/{XHCI}/usb{n}/{n}-0:1.0/usb{n}-port4" for n in (1, 2)]
    system.links.update({f"{ports[0]}/peer": ports[1], f"{ports[1]}/peer": ports[0]})
    assert len(set(plain)) == 2 and ids(system) == plain


@pytest.mark.parametrize("speed, half", [("480", "usb2"), ("480.0", "usb2"), ("12", "usb2"), ("1.5", "usb2"),
                                         ("5000", "usb3"), ("5000.0", "usb3"), ("20000", "usb3")])
def test_t_unx_200_the_half_comes_from_the_speed_of_the_root_hub(speed, half):
    system = Tree((f"{XHCI}/usb1/1-4/1-4:1.0", {}), speeds={"usb1": speed})
    assert inputs(system) == [f"v4l2:port:046d:085c:pci0000:00/14.0/{half}/4:1.0"]


@pytest.mark.parametrize("folder, speed, old, why", [
    (f"{XHCI}/usb1/1-2/1-2.1/1-2.1:1.0", None, "1-2.1:1.0", "no speed of the root hub"),
    (f"{XHCI}/usb1/1-2/1-2.1/1-2.1:1.0", "fast", "1-2.1:1.0", "no speed of the root hub"),
    (f"{XHCI}/usb1/9-2:1.0", "480", "9-2:1.0", "unknown folder"),  # another bus than the root hub
    (f"{XHCI}/usb1/1-2/1-2:1.0x", "480", "1-2:1.0x", "unknown folder"),
    (f"{XHCI}/hub1/1-2/1-2:1.0", "480", "1-2:1.0", "unknown folder"),
])
def test_t_unx_201_the_text_with_the_bus_number_when_the_place_is_not_known(caplog, folder, speed, old, why):
    """T-UNX-201: the text of before, with the model, and one log line for the camera, not one for each node."""
    system = Tree((folder, OV9281), (f"{XHCI}/usb3/3-1/3-1:1.0", OV9281), speeds={"usb1": speed})
    with caplog.at_level(logging.WARNING):
        found = detect.scan(system).cameras
    assert [c.id_input for c in found] == [f"v4l2:port:1bcf:2cd1:{old}", "v4l2:port:1bcf:2cd1:pci0000:00/14.0/usb2/1:1.0"]
    assert [c.port_text for c in found] == [c.id_input for c in found]
    lines = [record.getMessage() for record in caplog.records]
    assert len(lines) == 1 and "video0" in lines[0] and why in lines[0], lines


VERSIONS = ["01.00.00", "01.00.000", "1.0", "2.10.3", "0.0.0", "0", "0000", "000000000000"]
SERIALS = ["A1234BCD", "200901010001", "20200316", "12345", "1", "0001", "00000001", "0000000A", "v1.0", "1.0a", "1.0-2",
           ".1", "1.", "1..2", "...", "SN.01.00", "٠١.٠٠"]


def test_t_unx_203_a_version_text_is_no_serial():
    """T-UNX-203: digits in two or more groups with dots, or only zeros, is not the serial of one unit. The camera has
    its port ID from its first use, alone and beside an equal camera."""
    one, two = f"{XHCI}/usb1/1-1/1-1:1.0", f"{XHCI}/usb1/1-2/1-2:1.0"
    for text in VERSIONS:
        fields = dict(OV9281, serial=text)
        alone, other, both = (detect.scan(Tree(*places)).cameras for places in (
            [(one, fields)], [(two, fields)], [(one, fields), (two, fields)]))
        assert [c.camera_id for c in (*alone, *other)] == [c.camera_id for c in both], text
        assert alone[0].camera_id != other[0].camera_id, text
        assert {(c.id_source, c.has_serial) for c in both} == {("id-path", False)}, text
        assert not any(text in c.id_input for c in both if len(text) > 6), text
    for text in SERIALS:
        camera, = detect.scan(Tree((one, dict(OV9281, serial=text)))).cameras
        assert (camera.id_input, camera.id_source, camera.has_serial) == (
            f"v4l2:serial:1bcf:2cd1:{text}:1.0", "serial", True), text


def test_t_unx_230_another_model_in_the_same_socket_is_another_camera():
    """T-UNX-230: the port text has the USB IDs, so the settings and the restore record of one model never go to
    another model in its socket."""
    place = f"{XHCI}/usb1/1-1/1-1:1.0"
    first, = rows(Tree((place, OV9281))).values()
    for other in (dict(OV9281, product="2cd2"), dict(OV9281, vendor="1bd0"), dict(vendor="xxxx", product="2cd1")):
        second, = rows(Tree((place, other))).values()
        assert first.camera_id != second.camera_id
        assert restore_store.identity(first, salt=bytes(32))["key"] != restore_store.identity(second, salt=bytes(32))["key"]

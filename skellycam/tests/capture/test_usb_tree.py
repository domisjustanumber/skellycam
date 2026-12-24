"""The USB tree (specs/camera-requests.md 3.8): the controller of a camera, the boxes of the pop-up and its endpoint:
T-REQ-255 to T-REQ-257, and T-REQ-267 and T-REQ-268 for Linux. The trees are made here, so each test reads no hub, and
each test runs on each system but the tests with `MADE_SYSFS`. Those make a sysfs tree in a temporary folder.
"""

import os
import sys
import threading
import time

import pytest

from skellycam.core.device_detection import usb_tree as tree
from skellycam.core.device_detection.usb_bandwidth import UsbReservation, device_reservation
from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript
from skellycam.tests.capture.test_usb_bandwidth import DEVICE, USB2, USB2_RATES, USB3, configuration, endpoint, interface

GUID = "{e5323777-f976-4f5b-9b55-b94699c46e44}"


def link(camera):
    """The Windows link of the camera `camera`, whose interface is `usb\\vid_...&mi_00\\<camera>`."""
    return rf"\\?\usb#vid_046d&pid_0001&mi_00#{camera}#{GUID}\global"


def port(number, protocols=tree.USB_200, status=tree.NO_DEVICE, speed=2, superspeed=False, user=True, companion=0,
         companion_hub=""):
    return tree.Port(number=number, status=status, speed=speed, protocols=protocols, superspeed=superspeed, user=user,
                     companion=companion, companion_hub=companion_hub)


def device(name, at, camera=False):
    return tree.Device(instance=rf"usb\vid_1&pid_1\{name}", name=name, port=at, ports=None, camera=camera,
                       instances=[rf"usb\vid_1&pid_1\{name}", rf"usb\vid_046d&pid_0001&mi_00\{name}"])


def hub(name, at, ports, *children):
    return tree.Device(instance=rf"usb\{name}\1", name=name, port=at, ports=ports, children=list(children))


def controller(name, *roots):
    return tree.Device(instance=rf"pci\{name}", name=name, port=0, ports=None, children=list(roots))


def two_controllers():
    """The first has camera a on port 3, and a hub on port 5 with the cameras b and c. The second has no camera."""
    used = dict(status=tree.DEVICE_CONNECTED)
    root = hub("root_hub30", 0, [port(3, **used), port(5, **used)], device("a", 3, camera=True),
               hub("hub", 5, [port(1, **used), port(2, **used), port(4)], device("b", 1, camera=True), device("c", 2, camera=True)))
    return [controller("Intel", root), controller("AMD", hub("root_hub31", 0, [port(1)]))]


def test_t_req_255_the_controller_and_the_pc_port_of_each_camera(monkeypatch, tmp_path):
    """T-REQ-255, 3.8: each camera of a hub has the number of the PC port of that hub, because those cameras share the
    bandwidth of that port. Detection sends no request to a hub. A camera that is not in the tree has no controller."""
    asked = []
    monkeypatch.setattr(tree, "SYSFS", tmp_path)  # no video node of the system that runs the test
    monkeypatch.setattr(tree, "usb_controllers", lambda read_ports=True: asked.append(read_ports) or two_controllers())
    found = tree.controllers_of({"A": link("a"), "B": link("b"), "C": link("c"), "gone": link("x"), "other": "/dev/video0"})
    assert {camera_id: (c.number, c.name, c.port) for camera_id, c in found.items()} == {
        "A": (1, "Intel", 3), "B": (1, "Intel", 5), "C": (1, "Intel", 5)}
    assert asked == [False]
    assert tree.controllers_of({"other": "/dev/video0", "none": None}) == {} and asked == [False]


@pytest.mark.parametrize("read_ports", [True, False])
@pytest.mark.parametrize("kind", ["USB\\USB20_HUB", "USB\\USB30_HUB", "USB\\Class_09&SubClass_00"])
def test_t_req_255_an_external_hub_is_a_hub(monkeypatch, kind, read_ports):
    """T-REQ-255, 3.8: Windows gives an external hub the compatible ID `USB\\USB20_HUB` or `USB\\USB30_HUB`. A camera
    behind it is in the tree, also when the ports are not read. Detection then sends no request to the hub."""
    devices = {"root": ("USB\\ROOT_HUB30\\1", "", ["hub"]), "hub": ("USB\\VID_1&PID_1\\h", kind, ["camera"]),
               "camera": ("USB\\VID_2&PID_2\\c", "USB\\Class_0E&SubClass_03", [])}
    asked = []
    monkeypatch.setattr(tree, "_instance", lambda cfgmgr, node: devices[node][0])
    monkeypatch.setattr(tree, "_text", lambda cfgmgr, node, code, every=False: devices[node][1] if every else node)
    monkeypatch.setattr(tree, "_children", lambda cfgmgr, node: devices[node][2])
    monkeypatch.setattr(tree, "_product", lambda cfgmgr, node: None)
    monkeypatch.setattr(tree, "_number", lambda cfgmgr, node, code: 1)
    monkeypatch.setattr(tree, "_hub_ports", lambda instance: asked.append(instance) or [])
    root = tree._windows_device(None, "root", read_ports)
    below, = root.children
    assert below.ports == [] and [child.camera for child in below.children] == [True]
    assert len(asked) == (2 if read_ports else 0)


def free(*ports, others=()):
    """(link, count) of each box of free ports of a root hub with `ports`."""
    nodes = tree.usb_tree([controller("Intel", hub("root_hub30", 0, list(ports))), *others], {})
    return [(node.link, node.count) for node in nodes[0].children if node.kind == "free"]


def test_t_req_256_the_boxes_of_the_tree():
    """T-REQ-256, 3.8: the boxes of the devices and the hubs, with the ID of each known camera; a device that Windows
    cannot read; and the free ports. One USB 3 socket is two ports, so it counts one time, as "USB 2/3", and it is free
    only when its two ports are free. A port that the user cannot reach does not count."""
    nodes = tree.usb_tree(two_controllers(), {"A": link("a"), "B": link("b")})
    assert [(node.kind, node.number, node.name) for node in nodes] == [("controller", 1, "Intel"), ("controller", 2, "AMD")]
    camera, below = nodes[0].children
    assert (camera.kind, camera.camera, camera.camera_id, camera.link, camera.problem) == ("device", True, "A", "USB 2", False)
    assert below.kind == "hub" and [(n.kind, n.camera_id, n.count) for n in below.children] == [
        ("device", "B", None), ("device", None, None), ("free", None, 1)]
    broken = tree.usb_tree([controller("Intel", hub("root", 0, [port(1, status=2)], device("bad", 1)))], {})[0].children[0]
    assert broken.problem and broken.link is None

    usb3 = tree.USB_300
    assert free(port(1), port(2), port(3, user=False)) == [("USB 2", 2)]
    assert free(port(1, companion=2), port(2, usb3, companion=1)) == [("USB 2/3", 1)]
    assert free(port(1, companion=2, status=tree.DEVICE_CONNECTED), port(2, usb3, companion=1)) == []
    # the two halves of one USB-C socket on two controllers: a free half shows on its own controller
    far = dict(companion=7, companion_hub=r"\??\usb#root_hub31#1#{guid}")
    for status, expected in ((tree.NO_DEVICE, [("USB 2", 1)]), (tree.DEVICE_CONNECTED, [])):
        other = controller("AMD", hub("root_hub31", 0, [port(7, usb3, status=status)]))
        assert free(port(1, **far), others=[other]) == expected


def test_t_req_256_no_tree_on_another_system(monkeypatch):
    monkeypatch.setattr(tree.platform, "system", lambda: "Darwin")
    assert tree.usb_controllers() == []


def test_t_req_256_an_error_gives_no_tree(monkeypatch):
    """A missing fact must not break the detection."""
    monkeypatch.setattr(tree.platform, "system", lambda: "Windows")
    monkeypatch.setattr(tree, "_windows_controllers", lambda read_ports: 1 / 0)
    assert tree.usb_controllers() == []


def test_t_req_257_the_endpoint_of_the_tree(monkeypatch, tmp_path):
    """T-REQ-257, 3.8: `GET /camera/usb` gives the tree; during a recording it gives 409 and sends no request to a hub."""
    from skellycam.api.http.cameras import camera_router

    reads = []
    monkeypatch.setattr(camera_router, "usb_controllers", lambda: reads.append(1) or two_controllers())
    with capture_app(monkeypatch, [FakeScript()]) as app:
        answer = app.client.get("/skellycam/camera/usb")
        assert answer.status_code == 200 and [node["number"] for node in answer.json()["nodes"]] == [1, 2], answer.text
        ready_app_steps(app)
        assert app.record_start(tmp_path).status_code == 200
        refused = app.client.get("/skellycam/camera/usb")
        assert refused.status_code == 409 and "recording" in refused.text and len(reads) == 1, refused.text
        assert app.record_stop().status_code == 200


# ----- Linux (T-REQ-267) -----

PCI = "devices/pci0000:00/0000:00:14.0"
MADE_SYSFS = pytest.mark.skipif(sys.platform == "win32", reason="a sysfs name holds a colon, which a Windows path cannot hold")


def usb_device(root, folder, speed="480", product=None, hub_ports=0, interfaces=("0e",), **files):
    """One USB device of the fake sysfs: its files, its interfaces and its link in `bus/usb/devices`."""
    folder = root / folder
    folder.mkdir(parents=True)
    name = folder.name
    values = dict(speed=speed, bDeviceClass="09" if hub_ports else "ef", maxchild=str(hub_ports), idVendor="1234",
                  idProduct="5678", **files)
    if product:
        values["product"] = product
    for key, value in values.items():
        (folder / key).write_text(value + "\n")
    first = f"{name[3:]}-0" if name.startswith("usb") else name
    for index, kind in enumerate(("09",) if hub_ports else interfaces):
        (folder / f"{first}:1.{index}").mkdir()
        (folder / f"{first}:1.{index}" / "bInterfaceClass").write_text(kind + "\n")
    for number in range(1, hub_ports + 1):
        (folder / f"{first}:1.0" / f"{name}-port{number}").mkdir()
    (root / "bus/usb/devices").mkdir(parents=True, exist_ok=True)
    os.symlink(folder, root / "bus/usb/devices" / name)
    return folder


def usb_port(hub, number, connect_type=None, peer=None):
    """`connect_type` and the link `peer` of one port of a hub of the fake sysfs."""
    name = hub.name
    folder = next(hub.glob(f"*:1.0/{name}-port{number}"))
    if connect_type:
        (folder / "connect_type").write_text(connect_type + "\n")
    if peer:
        os.symlink(f"../../../{peer[0]}/x/{peer[0]}-port{peer[1]}", folder / "peer")  # only its last part is read


def video_node(root, node, interface):
    (root / "class/video4linux" / node).mkdir(parents=True)
    os.symlink(interface, root / "class/video4linux" / node / "device")


@pytest.fixture
def laptop(monkeypatch, tmp_path):
    """A laptop with one xHCI controller: the USB 2 root hub `usb1` with 6 ports and the USB 3 root hub `usb2` with
    4 ports. The sockets 1 to 4 have two halves. Camera A is on socket 1 (USB 2). Socket 2 is free. Camera C is on
    socket 3 (USB 3). A hub with 4 ports is on socket 4, with a mouse on its port 2 and camera B on its port 3. Port
    5 holds the built-in webcam. Port 6 is a free USB 2 socket."""
    root = tmp_path / "sys"
    (root / PCI).mkdir(parents=True)
    (root / PCI / "vendor").write_text("0x8086\n")
    (root / PCI / "device").write_text("0xa36d\n")
    usb1 = usb_device(root, f"{PCI}/usb1", product="xHCI Host Controller", hub_ports=6)
    usb2 = usb_device(root, f"{PCI}/usb2", speed="10000", product="xHCI Host Controller", hub_ports=4)
    for number in (1, 2, 3, 4):
        usb_port(usb1, number, "hotplug", peer=("usb2", number))
        usb_port(usb2, number, "hotplug", peer=("usb1", number))
    usb_port(usb1, 5, "hardwired")
    usb_port(usb1, 6, "hotplug")
    a = usb_device(root, f"{PCI}/usb1/1-1", product="Camera A")
    usb_device(root, f"{PCI}/usb1/1-4", product="USB Hub", hub_ports=4)
    usb_device(root, f"{PCI}/usb1/1-4/1-4.2", speed="12", product="Mouse", interfaces=("03",))
    b = usb_device(root, f"{PCI}/usb1/1-4/1-4.3", product="Camera B", interfaces=("01", "0e"))
    usb_device(root, f"{PCI}/usb1/1-5", product="Webcam")
    c = usb_device(root, f"{PCI}/usb2/2-3", speed="5000", product="Camera C")
    video_node(root, "video0", a / "1-1:1.0")
    video_node(root, "video2", b / "1-4.3:1.1")
    video_node(root, "video4", c / "2-3:1.0")
    names = tmp_path / "pci.ids"
    names.write_text("# a comment\n8086  Intel Corporation\n\t1234  Another Device\n\ta36d  USB 3.1 xHCI Host Controller\n"
                     "8087  Another Maker\n")
    monkeypatch.setattr(tree, "SYSFS", root)
    monkeypatch.setattr(tree, "PCI_NAMES", (tmp_path / "none", names))
    monkeypatch.setattr(tree.platform, "system", lambda: "Linux")
    return root


PATHS = {"A": "/dev/video0", "B": "/dev/video2", "C": "/dev/video4", "D": "/dev/video9", "E": None}


@MADE_SYSFS
def test_t_req_267_the_controller_and_the_pc_port_of_each_camera_on_linux(laptop):
    """3.8: the USB 3 ports of a controller count after its USB 2 ports. A camera behind a hub has the port of the
    hub. A node that sysfs does not have, and a camera with no path, have no controller."""
    found = tree.controllers_of(PATHS)
    name = "Intel Corporation USB 3.1 xHCI Host Controller"
    assert {camera: (c.number, c.name, c.port) for camera, c in found.items()} == {
        "A": (1, name, 1), "B": (1, name, 4), "C": (1, name, 9)}


@MADE_SYSFS
def test_t_req_267_the_boxes_of_the_tree_on_linux(laptop):
    """3.8: one tree for each controller. The two root hubs of a controller are one hub, so a socket with two free
    halves counts one time, as "USB 2/3". A port that is hardwired or not used does not count."""
    nodes = tree.usb_tree(tree.usb_controllers(), PATHS)
    assert [(node.kind, node.number, node.name) for node in nodes] == [
        ("controller", 1, "Intel Corporation USB 3.1 xHCI Host Controller")]
    boxes = nodes[0].children
    assert [(box.kind, box.name, box.link, box.camera, box.camera_id, box.count) for box in boxes] == [
        ("device", "Camera A", "USB 2", True, "A", None),
        ("hub", "USB Hub", "USB 2", False, None, None),
        ("device", "Webcam", "USB 2", True, None, None),
        ("device", "Camera C", "USB 3", True, "C", None),
        ("free", None, "USB 2/3", False, None, 1),
        ("free", None, "USB 2", False, None, 1)]
    assert [(box.kind, box.name, box.link, box.camera_id, box.count) for box in boxes[1].children] == [
        ("device", "Mouse", "USB 1", None, None), ("device", "Camera B", "USB 2", "B", None),
        ("free", None, "USB 2", None, 2)]
    assert not any(box.problem for box in boxes + boxes[1].children)


@MADE_SYSFS
def test_t_req_267_a_second_controller_and_names_on_linux(laptop, monkeypatch):
    """A controller with no name in the PCI ID list has its PCI IDs as its name. A controller that is no PCI device
    has the name of its folder. The controllers are in the order of their folder names."""
    other = laptop / "devices/pci0000:00/0000:00:0d.0"
    other.mkdir(parents=True)
    (other / "vendor").write_text("0x1b21\n")
    (other / "device").write_text("0x2142\n")
    usb3 = usb_device(laptop, "devices/pci0000:00/0000:00:0d.0/usb3", product="xHCI Host Controller", hub_ports=2)
    usb_port(usb3, 1, "hotplug")
    usb_port(usb3, 2, "not used")
    usb_device(laptop, "devices/platform/soc/fe980000.usb/usb4", product="DWC OTG Controller", hub_ports=1)
    nodes = tree.usb_tree(tree.usb_controllers(), {})
    assert [(node.number, node.name) for node in nodes] == [
        (1, "USB controller 1b21:2142"), (2, "Intel Corporation USB 3.1 xHCI Host Controller"),
        (3, "USB controller fe980000.usb")]
    assert [(box.kind, box.link, box.count) for box in nodes[0].children] == [("free", "USB 2", 1)]
    # a port with no `connect_type` (no firmware table): the user can reach it
    assert [(box.kind, box.link, box.count) for box in nodes[2].children] == [("free", "USB 2", 1)]
    assert tree.controllers_of(PATHS)["A"].number == 2


@MADE_SYSFS
def test_t_unx_231_a_stuck_device_costs_only_its_own_name_in_the_tree(laptop, monkeypatch):
    """T-UNX-231: a read of a name waits for the lock of its device. The tree still comes, with the USB IDs of the stuck
    device in place of its name, and each other name. The read that waits is on a daemon thread, so it does not stop the end
    of the server. A camera behind the stuck device has its name."""
    free, waiting, read = threading.Event(), [], tree._read

    def stuck(path):
        if path.name in ("product", "manufacturer") and path.parent.name == "1-4":
            waiting.append(threading.current_thread())
            free.wait(20)
        return read(path)
    monkeypatch.setattr(tree, "_read", stuck)
    monkeypatch.setattr(tree, "NAMES_LIMIT_S", 0.2)
    t0 = time.monotonic()
    try:
        children = tree.usb_controllers()[0].children[0].children
        assert time.monotonic() - t0 < 5
    finally:
        free.set()
    assert [child.name for child in children] == ["Camera A", "USB device 1234:5678", "Webcam", "Camera C"]
    assert [child.name for child in children[1].children] == ["Mouse", "Camera B"]
    assert waiting and all(thread.daemon for thread in waiting)


@MADE_SYSFS
def test_t_unx_231_the_tree_of_a_detection_reads_no_name(laptop, monkeypatch):
    seen, read = [], tree._read
    monkeypatch.setattr(tree, "_read", lambda path: seen.append(path.name) or read(path))
    assert tree.controllers_of(PATHS)["A"].port == 1
    assert seen and not {"product", "manufacturer", "serial"} & set(seen)


@MADE_SYSFS
def test_t_req_267_no_ports_for_the_detection_and_no_tree_after_an_error_on_linux(laptop, monkeypatch):
    """`read_ports` False gives the devices with no port, as on Windows, and with no name of their own: a name can wait for
    the lock of a stuck device (T-UNX-231). An error gives an empty list."""
    hub = tree.usb_controllers(read_ports=False)[0].children[0]
    assert hub.ports == [] and len(hub.children) == 4
    assert all(child.name.startswith("USB device ") for child in hub.children)
    assert hub.children[1].ports == []
    monkeypatch.setattr(tree, "_linux_controllers", lambda read_ports: 1 / 0)
    assert tree.usb_controllers() == []
    monkeypatch.setattr(tree, "SYSFS", laptop / "none")
    assert tree.controllers_of(PATHS) == {}


# ----- The reserved bandwidth (T-REQ-268) -----

def stream(folder, descriptors, *active):
    """Give the camera `folder` of the fake sysfs its descriptors and its video streaming interfaces from 1 on, each
    with its present alternate setting."""
    (folder / "descriptors").write_bytes(descriptors)
    for number, alternate in enumerate((0, *active)):
        item = folder / f"{folder.name}:1.{number}"
        item.mkdir(exist_ok=True)
        (item / "bInterfaceClass").write_text("0e\n")
        (item / "bAlternateSetting").write_text(f"{alternate:2d}\n")


def camera(root, name):
    return next((root / "devices").rglob(name))


@MADE_SYSFS
def test_t_req_268_the_reservation_of_a_camera_from_sysfs(laptop):
    """The present value follows `bAlternateSetting`. The domain is the device on the PC port."""
    folder = camera(laptop, "1-4.3")
    stream(folder, USB2, 10)
    assert device_reservation(folder) == UsbReservation(domain="1-4", now=184_320_000, largest=195_840_000,
                                                        alternates=USB2_RATES)
    stream(folder, USB2, 0)
    assert device_reservation(folder).now == 0
    assert tree.camera_reservation(PATHS["B"]).domain == "1-4"
    assert tree.camera_reservation("/dev/video9") is None and tree.camera_reservation(None) is None
    # two streams of one camera: the sum of the two
    both = DEVICE + configuration(1, interface(1, 0), interface(1, 1, endpoint(192)), interface(2, 0),
                                  interface(2, 1, endpoint(384)))
    stream(folder, both, 1, 1)
    assert (device_reservation(folder).now, device_reservation(folder).largest) == (36_864_000, 36_864_000)


@MADE_SYSFS
@pytest.mark.parametrize("damage", [
    lambda folder: (folder / "descriptors").unlink(),
    lambda folder: (folder / "descriptors").write_bytes(b""),
    lambda folder: (folder / "descriptors").write_bytes(USB2[:-3]),
    lambda folder: (folder / "speed").write_text("unknown\n"),
    lambda folder: (folder / f"{folder.name}:1.1" / "bAlternateSetting").unlink(),
    lambda folder: (folder / f"{folder.name}:1.1" / "bAlternateSetting").write_text("99\n"),
], ids=["no descriptors", "empty", "cut", "no speed", "no alternate setting", "an unknown alternate setting"])
def test_t_req_268_a_camera_that_cannot_be_read_has_no_figure(laptop, damage):
    """Also its hub has none: a sum with a missing camera shows room that is not there."""
    for name in ("1-1", "1-4.3"):
        stream(camera(laptop, name), USB2, 10)
    damage(camera(laptop, "1-4.3"))
    assert device_reservation(camera(laptop, "1-4.3")) is None
    boxes = {box.name: box for box in tree.usb_tree(tree.usb_controllers(), PATHS)[0].children}
    assert boxes["USB Hub"].bandwidth is None and boxes["USB Hub"].children[1].bandwidth is None
    assert boxes["Camera A"].bandwidth is not None


@MADE_SYSFS
def test_t_req_268_the_figures_of_the_tree(laptop):
    """The device on a PC port has the limit of its link. A hub there has the sums of its cameras."""
    stream(camera(laptop, "1-1"), USB2, 0)
    stream(camera(laptop, "1-4.3"), USB2, 10)
    stream(usb_device(laptop, f"{PCI}/usb1/1-4/1-4.4", product="Camera F"), USB2, 7)
    stream(camera(laptop, "2-3"), USB3, 8)
    inner = usb_device(laptop, f"{PCI}/usb1/1-6", product="Outer hub", hub_ports=2)
    usb_device(laptop, f"{PCI}/usb1/1-6/{inner.name}.1", product="Inner hub", hub_ports=2)
    boxes = {}

    def collect(node):
        boxes[node.name] = node.bandwidth and tuple(node.bandwidth.model_dump().values())
        for child in node.children:
            collect(child)

    collect(tree.usb_tree(tree.usb_controllers(), PATHS)[0])
    boxes.pop(None)  # the free ports
    assert boxes == {
        "Intel Corporation USB 3.1 xHCI Host Controller": None,
        "Camera A": (0, 195_840_000, 330_000_000),
        "USB Hub": (266_240_000, 391_680_000, 330_000_000),
        "Mouse": None,
        "Camera B": (184_320_000, 195_840_000, None),
        "Camera F": (81_920_000, 195_840_000, None),
        "Webcam": None,  # no descriptors in this tree
        "Outer hub": (0, 0, 330_000_000),
        "Inner hub": None,
        "Camera C": (655_360_000, 3_145_728_000, 3_600_000_000)}


@MADE_SYSFS
def test_t_req_268_the_detection_reads_no_descriptors(laptop, monkeypatch):
    monkeypatch.setattr(tree, "device_reservation", lambda folder: 1 / 0)
    assert tree.controllers_of(PATHS)["A"].port == 1


def test_t_req_268_no_figure_on_windows():
    """The Windows code gives no reservation and no limit, so no box has a figure."""
    found = controller("Intel", hub("Root hub", 0, [port(1), port(2)], device("cam", 1, camera=True),
                                    hub("Hub", 2, [port(1)], device("cam2", 1, camera=True))))
    boxes = tree.usb_tree([found], {"A": link("cam")})[0].children
    assert [(box.kind, box.bandwidth) for box in boxes[:2]] == [("device", None), ("hub", None)]
    assert boxes[1].children[0].bandwidth is None

"""The USB tree (specs/camera-requests.md 3.8): the controller of a camera, the boxes of the pop-up and its endpoint:
T-REQ-255 to T-REQ-257. The trees are made here, so each test runs on each system and reads no hub.
"""

import pytest

from skellycam.core.device_detection import usb_tree as tree
from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript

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


def test_t_req_255_the_controller_and_the_pc_port_of_each_camera(monkeypatch):
    """T-REQ-255, 3.8: each camera of a hub has the number of the PC port of that hub, because those cameras share the
    bandwidth of that port. Detection sends no request to a hub. A camera that is not in the tree has no controller."""
    asked = []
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


@pytest.mark.parametrize("system", ["Linux", "Darwin"])
def test_t_req_256_no_tree_on_another_system(monkeypatch, system):
    monkeypatch.setattr(tree.platform, "system", lambda: system)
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

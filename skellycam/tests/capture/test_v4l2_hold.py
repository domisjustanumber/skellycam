"""T-UNX-231 to T-UNX-233: a camera that a detection must not open keeps its hold when its `camera_id` changes
(specs/unix-capture.md 4.3.1 step 9). A camera with a serial text has another ID while an equal camera is plugged in
(A-2). The rows come from the real scan on a fake sysfs. No camera. Each system.
"""

import types

import pytest

from skellycam.core.camera.capture import bounded
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture import fake_v4l2
from skellycam.tests.capture.test_device_notifications import _detect, real_manager, router_module
from skellycam.tests.capture.test_v4l2_identity import OV9281, XHCI, Tree

FIRST, SECOND = f"{XHCI}/usb1/1-1/1-1:1.0", f"{XHCI}/usb1/1-2/1-2:1.0"
EQUAL = dict(OV9281, serial="20200316")  # one text on each unit


def opened(system) -> set:
    """The nodes that were opened since the last call of this function."""
    nodes = {call.split(":")[0] for call in system.calls if call.endswith(":open")}
    system.calls.clear()
    return nodes


def test_t_unx_231_a_scan_holds_a_camera_by_its_usb_device():
    """T-UNX-231: neither the capture node nor the metadata node is opened. The next plug-in is another `usb_unit`, and
    so is the second capture node of the device."""
    system = Tree((FIRST, EQUAL), (SECOND, EQUAL), (FIRST, EQUAL))
    system.files["/sys/class/video4linux/video4/index"], system.files["/sys/class/video4linux/video5/index"] = "2", "3"
    cameras = detect.scan(system).cameras
    assert opened(system) == {f"video{n}" for n in range(6)} and len({camera.usb_unit for camera in cameras}) == 3
    held = detect.scan(system, hold=frozenset({cameras[0].usb_unit}))
    assert opened(system) == {"video2", "video3", "video4", "video5"}
    assert [camera.native is None for camera in held.cameras] == [True, False, False]
    system.plug(system.cameras[0], FIRST, devnum="6")
    detect.scan(system, hold=frozenset({cameras[0].usb_unit}))
    assert {"video0", "video1"} <= opened(system)
    assert "usb_unit" not in detect.device_info(0, cameras[0]).model_dump()


@pytest.mark.parametrize("make", [fake_v4l2.hanging_system, fake_v4l2.hanging_meta_system])
def test_t_unx_231_a_hang_in_the_child_names_the_usb_device(monkeypatch, make):
    """T-UNX-231: through the real detection child, also for a hang at the metadata node: the unit of the camera."""
    monkeypatch.setattr(detect, "CALL_LIMIT_S", detect.CALL_LIMIT_S)  # `make` changes it, here only for its cameras
    want = detect.scan(make(), probe=False).cameras[1]
    with pytest.raises(CaptureFailure) as raised:
        detect.detect_v4l2_cameras(factory=make)
    assert (raised.value.hung_camera_id, raised.value.hung_usb_unit) == (want.camera_id, want.usb_unit)
    assert want.usb_unit


@pytest.fixture()
def served(monkeypatch):
    """The Detect endpoint with a real manager over `served.system`: the detection runs in this process. `hang`: the
    number of the camera whose `QUERYCAP` hangs, as a hang of the child."""
    ns = types.SimpleNamespace(manager=real_manager(), router=router_module(), system=None, hang=None, passes=0)
    monkeypatch.setattr(ns.router, "get_or_create_camera_group_manager", lambda app: ns.manager)
    monkeypatch.setattr(ns.router, "RETRY_AFTER_S", 0)

    def in_child(stage, what, target, args, *, times, **kwargs):
        ns.passes += 1

        def call(what, function, camera=None):
            times["alive"] = camera
            if ns.hang is not None and what == f"QUERYCAP of video{ns.hang}":
                raise CaptureFailure("detection", "the detection process did not answer", code="hung")
            return function()
        return "ok", detect.scan(ns.system, args[0], call, *args[2:])

    monkeypatch.setattr(detect, "capture_bounded", types.SimpleNamespace(in_child=in_child, call=bounded.call, read_each=bounded.read_each))
    # without the memory of equal cameras (T-UNX-238), so that the ID changes each time that the equal camera comes or goes
    monkeypatch.setattr(ns.router, "detect_available_cameras", lambda *, known, hold, modes=True, **_:
                        detect.detect_v4l2_cameras(modes=modes, known=known, hold=frozenset(hold)))
    return ns


async def listed(ns, new_only=False) -> dict:
    ns.manager.device_changed()
    status, cameras = await _detect(ns, new_only=new_only)
    assert status == 200, cameras
    return cameras


@pytest.mark.parametrize("new_only", [False, True])
async def test_t_unx_232_a_hung_camera_stays_held_when_an_equal_camera_comes_and_goes(served, new_only):
    """T-UNX-232: camera 1 hangs alone. An equal camera comes, so camera 1 has another `camera_id`: no detection opens
    it, its row is marked, and an apply does not open it. The equal camera goes: the same. Its own replug frees it for
    the Detect button."""
    groups_set = served.manager.hung_camera_ids
    served.system, served.hang = Tree((FIRST, EQUAL)), 0
    alone, = await listed(served, new_only)
    served.hang = None
    opened(served.system)
    both = served.system = Tree((FIRST, EQUAL), (SECOND, EQUAL))
    for _ in range(2):
        found = await listed(served, new_only)
        changed = next(camera_id for camera_id, row in found.items() if row.path == "/dev/video0")
        assert changed != alone and opened(both).isdisjoint({"video0", "video1"})
        assert {camera_id: row.hung for camera_id, row in found.items()} == {
            camera_id: camera_id == changed for camera_id in found}
        assert served.manager.hung_camera_ids == {changed} and not served.manager.released_camera_ids
    served.system = Tree((FIRST, EQUAL))
    assert (await listed(served, new_only))[alone].hung and opened(served.system) == set()
    assert served.manager.hung_camera_ids is groups_set and groups_set == {alone}  # each group holds this set
    served.system = Tree()
    assert await listed(served, new_only) == {} and served.manager.released_camera_ids == {alone}
    served.system = Tree((FIRST, EQUAL))
    served.system.plug(served.system.cameras[0], FIRST, devnum="6")
    await listed(served, new_only=True)
    assert opened(served.system) == set()  # a released camera: no rescan reads it (T-CAP-250)
    back = await listed(served)
    assert "video0" in opened(served.system) and back[alone].modes_read and not back[alone].hung


async def test_t_unx_232_a_released_camera_is_read_under_its_new_id(served):
    """T-UNX-232: a hung camera was unplugged, so it is released. It comes back, then an equal camera comes. No rescan
    opens it. The Detect button reads it, and then nothing holds it, also under its old `camera_id`."""
    served.system = Tree((FIRST, EQUAL))
    alone, = await listed(served)
    served.manager.hold_hung({alone})
    served.system = Tree()
    await listed(served)
    served.system = Tree((FIRST, EQUAL))
    served.system.plug(served.system.cameras[0], FIRST, devnum="6")
    await listed(served, new_only=True)
    assert opened(served.system) == set() and served.manager.released_camera_ids == {alone}
    both = served.system = Tree((FIRST, EQUAL), (SECOND, EQUAL))
    both.plug(both.cameras[0], FIRST, devnum="6")
    await listed(served, new_only=True)
    assert opened(both) == {"video2", "video3"} and alone not in served.manager.released_camera_ids
    rows = await listed(served)
    assert "video0" in opened(both) and all(row.modes_read for row in rows.values())
    assert served.manager.held_camera_ids() == set()


async def test_t_unx_232_the_equal_camera_comes_between_the_hang_and_the_next_pass(served):
    """T-UNX-232: no row of the camera that hung exists yet. The failure names its USB device, so the second pass does
    not open it under its new `camera_id`."""
    served.system, served.hang = Tree((FIRST, EQUAL)), 0
    scan = detect.scan

    def scan_after(system, *args, **kwargs):
        if served.passes == 2:
            served.hang, served.system = None, Tree((FIRST, EQUAL), (SECOND, EQUAL))
        return scan(served.system, *args, **kwargs)
    detect.scan, restore = scan_after, scan
    try:
        found = await listed(served)
    finally:
        detect.scan = restore
    assert served.passes == 2 and opened(served.system) == {"video2", "video3"}
    assert [row.hung for row in found.values()] == [True, False]


async def test_t_unx_233_a_failed_camera_stays_held_and_is_not_replugged_by_a_new_id(served):
    """T-UNX-233: the memory of a failed camera has its old `camera_id`. While an equal camera is plugged in, a rescan
    does not open the failed camera and makes no second try. When the equal camera goes, the failed camera has its old
    ID again: it is not marked as replugged, so a tick does not open it. Its own replug marks it."""
    served.system = Tree((FIRST, EQUAL))
    alone, = await listed(served)
    served.manager.closed_failures = {alone: ("dead", {"stage": "streaming", "reason": "test"})}
    both = served.system = Tree((FIRST, EQUAL), (SECOND, EQUAL))
    served.passes = 0
    for _ in range(2):
        assert len(await listed(served, new_only=True)) == 2
        assert opened(both).isdisjoint({"video0", "video1"})
    assert served.passes == 2, "a camera that is held has no second try"
    served.system = Tree((FIRST, EQUAL))
    assert set(await listed(served, new_only=True)) == {alone} and opened(served.system) == set()
    assert alone not in served.manager.replugged_ids | served.manager.gone_ids
    served.system = Tree()
    await listed(served, new_only=True)
    assert alone in served.manager.gone_ids
    served.system = Tree((FIRST, EQUAL))
    served.system.plug(served.system.cameras[0], FIRST, devnum="6")
    await listed(served, new_only=True)
    assert alone in served.manager.replugged_ids


def test_t_unx_233_a_row_that_stays_has_the_texts_of_this_scan(served):
    """T-UNX-233: the row of a camera that this scan did not open is the old one, but its texts are those of the device that
    is there now: the next scan does not read that device again."""
    served.system = Tree((FIRST, EQUAL))
    camera, = detect.detect_v4l2_cameras()
    old = camera.model_copy(update={"usb_texts": ("old", None, None)})
    row, = detect.detect_v4l2_cameras(known={camera.camera_id: old}, hold=frozenset({camera.camera_id}))
    assert row.modes_read and row.usb_texts == camera.usb_texts


async def test_t_unx_233_a_row_that_stays_has_the_usb_device_of_the_last_scan(served):
    """T-UNX-233: a held camera keeps its row of the last detection after a replug. The `usb_unit` in it is the new
    one, so the hold also follows the camera after the replug."""
    served.system = Tree((FIRST, EQUAL))
    alone, = await listed(served)
    served.manager.closed_failures = {alone: ("dead", {"stage": "streaming", "reason": "test"})}
    served.system.plug(served.system.cameras[0], FIRST, devnum="6")
    row, = (await listed(served, new_only=True)).values()
    assert row.modes_read and row.usb_unit.split("#")[1:] == ["6", "1", "0"]
    assert set(served.manager.usb_texts) == {row.usb_unit}, "the texts of the old plug-in are gone"
    both = served.system = Tree((FIRST, EQUAL), (SECOND, EQUAL))
    both.plug(both.cameras[0], FIRST, devnum="6")
    await listed(served, new_only=True)
    assert opened(both) == {"video2", "video3"}

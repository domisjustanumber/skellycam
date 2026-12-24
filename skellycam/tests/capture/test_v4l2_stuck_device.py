"""T-UNX-231, second part: a USB device that keeps its lock, so that a read of its `serial`, `manufacturer` or `product`
in sysfs does not return (specs/unix-capture.md 4.3.1 step 10). It costs only its own camera. A fake sysfs. No camera.
Each system.
"""

import logging
import threading
import time

import pytest

from skellycam.core.camera.capture.source import OpenDevice
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.tests.capture.test_v4l2_hold import FIRST, SECOND, listed, opened, served  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_identity import Tree
from skellycam.tests.capture.test_v4l2_model import C930E, COLOUR, THIRD, TWIN, equal, remembered, try_open  # noqa: F401 - a fixture

C922 = dict(vendor="046d", product="085c", serial="A1234BCD", names=(None, "C922 Pro Stream Webcam"))
PLACES = ((FIRST, C922), (SECOND, C930E), (THIRD, COLOUR))


class StuckTree(Tree):
    """`stick(n)`: the texts of camera `n` do not return, until `free`. `reads`: the texts that a scan read."""

    def __init__(self, *places):
        self.free, self.stuck, self.reads = threading.Event(), set(), []
        super().__init__(*places)

    def stick(self, *numbers):
        self.stuck = {self.links[f"/sys/class/video4linux/video{2 * n}/device"].rpartition("/")[0] for n in numbers}

    def read_text(self, path):
        folder, _, name = path.rpartition("/")
        if name in detect.TEXT_KEYS:
            self.reads.append(path)
            if folder in self.stuck:
                self.free.wait(20)
        return super().read_text(path)


@pytest.fixture()
def tree(monkeypatch):
    monkeypatch.setattr(detect, "TEXT_LIMIT_S", 0.2)
    system = StuckTree(*PLACES)
    yield system
    system.free.set()


def stuck_system() -> StuckTree:
    """For the real detection child: the C930e is stuck for longer than the child lives."""
    detect.TEXT_LIMIT_S = 0.3
    system = StuckTree(*PLACES)
    system.stick(1)
    return system


@pytest.mark.parametrize("number", [0, 1])  # the C922 waits at its serial, the C930e at its name
async def test_t_unx_231_a_stuck_device_costs_only_its_camera_at_the_first_scan(remembered, tree, caplog, number):  # noqa: F811
    """T-UNX-231: the manager does not know it, so the list has no row of it: not one with an ID of another level. The
    other two have their IDs. No node of the stuck one is opened. One warning, with no text of a camera. When it answers
    again, it has its ID."""
    want = [camera.camera_id for camera in detect.scan(Tree(*PLACES)).cameras]
    tree.stick(number)
    remembered.system = tree
    with caplog.at_level(logging.WARNING):
        found = await listed(remembered)
    assert set(found) == {camera_id for n, camera_id in enumerate(want) if n != number}
    assert opened(tree) == {f"video{n}" for n in range(6) if n // 2 != number}
    line, = [record.getMessage() for record in caplog.records if "could not be read" in record.getMessage()]
    assert f"of video{2 * number} " in line and "A1234BCD" not in caplog.text
    assert remembered.passes == 1 and not remembered.manager.held_camera_ids()
    tree.stuck = set()
    assert set(await listed(remembered)) == set(want)


@pytest.mark.parametrize("new_only", [False, True])
@pytest.mark.parametrize("number", [0, 1])  # the C922 waits at its serial, the C930e at its name
async def test_t_unx_231_a_known_device_that_is_stuck_later_keeps_its_id(  # noqa: F811
        remembered, tree, caplog, monkeypatch, number, new_only):
    """T-UNX-231: a later Detect and a rescan while another camera streams. All three keep their IDs, and the scan does not
    read a device that it knows. No scan opens a node of the camera that streams, and a scan with no modes opens none. The
    open of each camera finds it too."""
    remembered.system = tree
    first = await listed(remembered)
    assert len(first) == 3 and len(tree.reads) == 6  # each text that exists, one time: 2 + 1 + 3
    remembered.group(list(first)[2])
    tree.stick(number)
    tree.reads.clear()
    opened(tree)
    t0 = time.monotonic()
    later = await listed(remembered, new_only=new_only)
    assert time.monotonic() - t0 < detect.TEXT_LIMIT_S
    assert list(later) == list(first) and [row.id_source for row in later.values()] == ["serial", "model", "model"]
    assert not tree.reads and "could not be read" not in caplog.text
    assert opened(tree) == {"video0", "video1", "video2", "video3"}
    listed_only = remembered.router.detect_available_cameras(known=None, hold=(), modes=False, **remembered.manager.identity_options())
    assert [row.camera_id for row in listed_only] == list(first) and opened(tree) == set()
    for camera_id, path in zip(first, ("/dev/video0", "/dev/video2", "/dev/video4")):
        assert try_open(tree, camera_id, remembered.manager._open_device(camera_id), monkeypatch) == path
    assert not tree.reads


def test_t_unx_231_an_open_beside_a_stuck_device_that_nobody_knows(tree, monkeypatch):
    """T-UNX-231: the open of a healthy camera waits at most for the limit of the texts, and the stuck one is not found."""
    want = [camera.camera_id for camera in detect.scan(Tree(*PLACES)).cameras]
    tree.stick(1)
    assert [try_open(tree, camera_id, None, monkeypatch) for camera_id in want] == ["/dev/video0", "not-found", "/dev/video4"]


def test_t_unx_231_an_open_does_not_find_a_stuck_device_by_its_port(monkeypatch):
    """T-UNX-231: its port ID is known, but nothing tells which camera is in that port now."""
    monkeypatch.setattr(detect, "TEXT_LIMIT_S", 0.2)
    system = StuckTree((FIRST, TWIN), (SECOND, TWIN))
    first, second = [camera.camera_id for camera in detect.scan(system).cameras]
    system.stick(1)
    try:
        assert [try_open(system, camera_id, OpenDevice(shared=equal(TWIN, TWIN)), monkeypatch)
                for camera_id in (first, second)] == ["/dev/video0", "not-found"]
    finally:
        system.free.set()


def test_t_unx_231_all_stuck_devices_share_one_limit(tree):
    tree.stick(0, 1, 2)
    t0 = time.monotonic()
    assert detect.scan(tree).cameras == [] and time.monotonic() - t0 < 2 * detect.TEXT_LIMIT_S
    assert opened(tree) == set()


def test_t_unx_231_a_text_that_exists_and_cannot_be_read_is_not_no_text(tree):
    """T-UNX-231: a failed read, for example an interrupted one, does not give the camera an ID of another level."""
    read = tree.read_text
    tree.read_text = lambda path: None if path.endswith("1-2/product") else read(path)
    assert [camera.path for camera in detect.scan(tree).cameras] == ["/dev/video0", "/dev/video4"]


async def test_t_unx_231_a_camera_that_hung_is_known_and_stays_held_when_it_is_stuck(remembered, tree):  # noqa: F811
    """T-UNX-231: the first detection hangs at a node of the C930e, and then its device keeps the lock. It has its row with
    `hung`: it does not look unplugged, so nothing releases its hold."""
    remembered.system, remembered.hang = tree, 2
    want = [camera.camera_id for camera in detect.scan(Tree(*PLACES)).cameras]
    scan_first = detect.scan

    def scan(*args, **kwargs):
        try:
            return scan_first(*args, **kwargs)
        finally:
            tree.stick(1)
    detect.scan = scan
    try:
        found = await listed(remembered)
    finally:
        detect.scan = scan_first
    assert remembered.passes == 2 and [found[camera_id].hung for camera_id in want] == [False, True, False]
    assert remembered.manager.hung_camera_ids == {want[1]} and not remembered.manager.released_camera_ids


def test_t_unx_231_the_real_child_answers_with_the_other_cameras(caplog):
    """T-UNX-231: the read that waits does not stop the detection child: it answers, and it ends by itself."""
    t0 = time.monotonic()
    rows = detect.detect_v4l2_cameras(factory=stuck_system)
    assert [row.path for row in rows] == ["/dev/video0", "/dev/video4"] and all(row.modes_read for row in rows)
    assert time.monotonic() - t0 < 15  # the child is not waited for up to its kill, and the fake waits 20 s
    texts = {row.usb_unit: row.usb_texts for row in rows}
    assert "A1234BCD" not in repr(rows) and "usb_texts" not in rows[0].model_dump() and texts[rows[0].usb_unit][0] == "A1234BCD"
    assert len(detect.detect_v4l2_cameras(factory=stuck_system, texts={**texts, **{
        camera.usb_unit: camera.usb_texts for camera in detect.scan(Tree(*PLACES)).cameras}})) == 3


async def test_t_unx_231_another_camera_with_the_same_devnum_is_read_again(remembered):  # noqa: F811
    """T-UNX-231: a dock with its own controller comes back, and its bus and the device numbers start again. Another C922
    is in the socket: the folder and the `devnum` are the same, the inode number of the folder is not. It has its own
    serial and its own ID, and the hold of the first one does not stop its read."""
    remembered.system = Tree((FIRST, C922))
    first, = await listed(remembered)
    remembered.manager.hold_hung({first})
    remembered.system = Tree((FIRST, dict(C922, serial="B5678EFG")))
    remembered.system.plug(remembered.system.cameras[0], FIRST, inode=2)
    second, = await listed(remembered)
    assert second != first and "video0" in opened(remembered.system)


def test_t_unx_231_the_inode_number_of_a_folder(tmp_path):
    """T-UNX-231: the real system gives the number of the folder, and None for a folder that is gone."""
    from skellycam.core.camera.capture.v4l2.device import V4L2System
    inode = V4L2System.inode
    assert inode(None, str(tmp_path)) == tmp_path.stat().st_ino and inode(None, str(tmp_path / "gone")) is None

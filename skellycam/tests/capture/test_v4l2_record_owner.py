"""T-UNX-203, T-UNX-234 and T-UNX-235: what the main process keeps for a `camera_id` belongs to one device
(specs/unix-capture.md 4.7, 4.7.1 and 4.3.1 step 9). Two equal cameras can have one `camera_id`, one after the other.
The rows come from the real scan on a fake sysfs. No camera. Each system.
"""

import copy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from skellycam.core.camera import camera_worker
from skellycam.core.camera.camera_manager import CameraManager
from skellycam.core.camera.capture import restore_store, source as capture_source
from skellycam.core.camera.capture.source import CaptureRequest, OpenDevice
from skellycam.core.camera.capture.v4l2 import abi, detect
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.core.camera_group.camera_orchestrator import CameraOrchestrator
from skellycam.core.camera_group.camera_status import CameraStatus
from skellycam.core.ipc.pubsub.pubsub_manager import TopicSubscriptionQueue
from skellycam.tests.capture.fake_v4l2 import FakeCamera
from skellycam.tests.capture.test_device_notifications import real_manager
from skellycam.tests.capture.test_failed_camera_memory import ipc
from skellycam.tests.capture.test_v4l2_hold import EQUAL, FIRST, SECOND, listed, served  # noqa: F401 - `served` is a fixture
from skellycam.tests.capture.test_v4l2_identity import AR0234, Tree, rows
from skellycam.tests.capture.test_v4l2_source import rig  # noqa: F401 - a fixture

RECORD = {"names": ["exposure"], "before": {"exposure": [True, True, -5]}, "set": {"exposure": [False, -7]}}


def configs(*camera_ids) -> dict:
    return {camera_id: CameraConfig(camera_id=camera_id) for camera_id in camera_ids}


def owned(tmp_path=None):
    """A manager after the close of the first camera, whose restore record stayed: (manager, camera_id)."""
    manager = real_manager()
    manager.restore_store, manager.detected_cameras = tmp_path, rows(Tree((FIRST, EQUAL)))
    camera_id, = manager.detected_cameras
    manager._restore_identities([camera_id])
    manager.restore_records[camera_id] = copy.deepcopy(RECORD)
    return manager, camera_id


def test_t_unx_203_a_record_in_memory_is_only_for_the_device_that_left_it(tmp_path):
    """T-UNX-203: the same device in the same port keeps the record. An equal camera on another port has the same
    `camera_id`, and it gets no record, also when the first one had a file. The first one, back in its port, gets the
    record of its file."""
    for folder in (None, tmp_path):
        manager, camera_id = owned(folder)
        restore_store.write_entry(folder, manager._restore_identities([camera_id]).get(camera_id), RECORD)
        manager._restore_identities([camera_id])
        assert manager.restore_records[camera_id] == RECORD
        manager.detected_cameras = rows(Tree((SECOND, EQUAL)))
        assert set(manager.detected_cameras) == {camera_id}
        manager._restore_identities([camera_id])
        assert not manager.restore_records.get(camera_id)
        manager.detected_cameras = rows(Tree((FIRST, EQUAL)))
        manager._restore_identities([camera_id])
        assert manager.restore_records.get(camera_id) == (RECORD if folder else None)


def test_t_unx_203_a_record_with_no_known_device_is_not_used():
    """T-UNX-203: the camera opened with no row, so nothing tells whose record it is."""
    manager = real_manager()
    manager.restore_records["dead"] = copy.deepcopy(RECORD)
    manager._restore_identities(["dead"])
    assert manager.restore_records == {"dead": RECORD} and manager._open_device("dead").restore_text is None
    manager, camera_id = owned()
    text = manager.restore_owners[camera_id]
    manager.detected_cameras = {}
    manager._restore_identities([camera_id])
    assert manager.restore_records[camera_id] == RECORD, "no row: the open compares the device"
    assert manager._open_device(camera_id).restore_text == text
    manager, camera_id = owned()
    manager.restore_owners.clear()
    manager._restore_identities([camera_id])
    assert not manager.restore_records.get(camera_id)


@pytest.mark.parametrize("unselected", [False, True])
@pytest.mark.parametrize("place, kept", [(FIRST, True), (SECOND, False)])
def test_t_unx_203_a_retry_gives_the_record_only_to_the_same_device(monkeypatch, tmp_path, unselected, place, kept):
    """T-UNX-203: a camera of a running group is dead, or was unselected, and its status has its record. The next start
    in this group has the record, the key of the file and the port of the device that the detection lists now."""
    manager, camera_id = owned(tmp_path)
    status = CameraStatus()
    status.set_restore_record(RECORD)
    started = []
    monkeypatch.setattr(CameraManager, "_create_worker", lambda self, camera_id, config: started.append(
        (self.restore_identities[camera_id]["key"], self.open_devices[camera_id])) or SimpleNamespace(start=lambda: None))
    statuses = CameraOrchestrator.from_statuses({} if unselected else {camera_id: status})
    cameras = CameraManager(ipc=ipc(), camera_workers={}, orchestrator=statuses, restore_records=manager.restore_records,
                            removed_statuses={camera_id: status} if unselected else {})
    manager.detected_cameras = rows(Tree((place, EQUAL)))
    row = manager.detected_cameras[camera_id]
    manager._prepare_starts(cameras, configs(camera_id), () if unselected else (camera_id,))
    assert status.restore_record() == RECORD, "the old process can still write it: the change is after its join"
    cameras.restart_camera(camera_id, configs(camera_id)[camera_id])
    assert status.restore_record() == (RECORD if kept else {})
    (key, device), = started
    assert key == restore_store.identity(row, tmp_path)["key"]
    assert device.restore_text == restore_store.identity_input(row)


def test_t_unx_203_an_apply_does_not_touch_the_record_of_a_camera_that_runs():
    """T-UNX-203: only a camera that the request can start: not a running one, and not one with no row."""
    manager, camera_id = owned()
    cameras = CameraManager(ipc=ipc(), camera_workers={}, orchestrator=CameraOrchestrator.from_statuses(
        {camera_id: CameraStatus(), "gone": CameraStatus()}), restore_records=manager.restore_records,
        restore_identities={"gone": {"key": "kept"}})
    manager.detected_cameras = rows(Tree((SECOND, EQUAL)))
    manager._prepare_starts(cameras, configs(camera_id, "gone"), ("gone",))
    assert not cameras.foreign_records and manager.restore_records[camera_id] == RECORD
    assert cameras.restore_identities == {"gone": {"key": "kept"}}


@pytest.mark.parametrize("same", [True, False])
def test_t_unx_203_an_open_that_finds_another_device_uses_no_record(rig, monkeypatch, same):  # noqa: F811
    """T-UNX-203: Linux has no notice of a replug, so the row can be old. The open compares the port text."""
    r = rig()
    disowned = []
    keeper = SimpleNamespace(restore_record=dict, set_restore_record=lambda record: None, disown=lambda: disowned.append(1))
    monkeypatch.setitem(capture_source.RESTORE_RECORDS, r.camera_id, keeper)
    camera, = detect.scan(r.system, probe=False).cameras
    text = detect.device_info(0, camera).restore_text
    r.system.push(r.camera, *r.frames(2))
    r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0, device=OpenDevice(text if same else text + "x")))
    assert disowned == ([] if same else [1])


def test_t_unx_203_a_camera_process_that_disowns_its_record_writes_none(monkeypatch, tmp_path):
    """T-UNX-203: after `disown`, neither the status nor a file gets a record, and the file of the other camera stays."""
    ident, status = dict(key="a" * 64, vendor_id=1, product_id=2), CameraStatus()
    status.set_restore_record(RECORD)
    restore_store.write_entry(tmp_path, ident, RECORD)
    device = OpenDevice("text")

    def loop(*_):
        keeper = capture_source.RESTORE_RECORDS["cam"]
        assert capture_source.OPEN_DEVICES["cam"] is device and keeper.restore_record() == RECORD
        keeper.disown()
        assert keeper.restore_record() == {}
        keeper.set_restore_record({**RECORD, "set": {"exposure": [False, -3]}})
        keeper.set_restore_record({})
    monkeypatch.setattr(camera_worker, "camera_loop", loop)
    monkeypatch.setattr(camera_worker, "logger", Mock())
    camera_worker.camera_worker_method("cam", CameraConfig(camera_id="cam"), ipc(), CameraOrchestrator.from_statuses(
                                           {"cam": status}), *[Mock(spec=TopicSubscriptionQueue)] * 3, restore_store=tmp_path, restore_identity=ident,
                                       open_device=device)
    assert status.restore_record() == {} and "cam" not in capture_source.OPEN_DEVICES
    assert '"exposure": [false, -7]' in restore_store.entry_path(tmp_path, ident["key"]).read_text()


WEDGED = ("dead", {"camera_id": "", "stage": "streaming", "reason": "test", "code": "hung"})


async def test_t_unx_234_the_memory_of_a_failed_camera_follows_its_new_id(served):  # noqa: F811
    """T-UNX-234: a wedged camera is in the memory of failed cameras. An equal camera comes, so the wedged one has a new
    `camera_id`: it blocks under the new one, not under the old one, and an apply with a carry does not open it. When
    the equal camera goes, it has its old ID and still blocks."""
    memory = served.manager.closed_failures
    served.system = Tree((FIRST, EQUAL))
    alone, = await listed(served)
    memory[alone] = copy.deepcopy(WEDGED)
    served.system = Tree((FIRST, EQUAL), (SECOND, EQUAL))
    for _ in range(2):
        found = await listed(served, new_only=True)
        wedged, healthy = sorted(found, key=lambda camera_id: found[camera_id].path)
        assert set(memory) == {wedged} == set(served.manager.wedged_camera_ids()) and wedged != alone
        assert memory[wedged] == ("dead", {**WEDGED[1], "camera_id": wedged})
        assert served.manager._stays_failed(None, (), carry=True) == {wedged}
    served.system = Tree((FIRST, EQUAL))
    await listed(served, new_only=True)
    assert set(memory) == {alone} and served.manager.closed_failures is memory  # each group holds this dict


async def test_t_unx_234_a_blocking_entry_of_the_new_id_stays(served):  # noqa: F811
    """T-UNX-234: the new `camera_id` already has an entry, from an earlier time with two equal cameras. The one that
    blocks wins; an entry with no failure moves too; another camera keeps its entry."""
    both = [camera.camera_id for camera in detect.scan(Tree((FIRST, EQUAL), (SECOND, EQUAL))).cameras]
    for old, new, wins in ((None, WEDGED[1], "old entry"), (WEDGED[1], None, "moved entry")):
        served.system = Tree((FIRST, EQUAL))
        alone, = await listed(served)
        served.manager.closed_failures.update({alone: ("failed", old), both[0]: ("dead", new), "other": ("failed", None)})
        served.system = Tree((FIRST, EQUAL), (SECOND, EQUAL))
        await listed(served, new_only=True)
        assert set(served.manager.closed_failures) == {both[0], "other"}
        state, failure = served.manager.closed_failures[both[0]]
        assert failure["code"] == "hung" and state == ("dead" if wins == "old entry" else "failed")


def test_t_unx_235_two_cameras_with_a_serial_that_swap_sockets_keep_their_own_records(tmp_path, caplog):
    """T-UNX-235: the port and the USB IDs are the same after the swap, so the key also has the serial text. The serial is
    in no file, no name of a file, no log line, no answer and no `repr`."""
    one, two = dict(serial="A1234BCD"), dict(serial="B5678EFG")
    manager = real_manager()
    manager.restore_store, manager.detected_cameras = tmp_path, rows(Tree((FIRST, one), (SECOND, two)))
    first, second = manager.detected_cameras
    keys = manager._restore_identities([first, second])
    restore_store.write_entry(tmp_path, keys[first], RECORD)
    swapped = Tree((FIRST, two), (SECOND, one))
    manager = real_manager()  # the server was killed, and the sockets were swapped before the next start
    manager.restore_store, manager.detected_cameras = tmp_path, rows(swapped)
    after = manager._restore_identities([first, second])
    assert not any(manager.restore_records.get(camera_id) for camera_id in (first, second))
    assert len({ident["key"] for ident in (*keys.values(), *after.values())}) == 4
    manager.detected_cameras = rows(Tree((FIRST, one), (SECOND, two)))
    assert manager._restore_identities([first])[first] == keys[first] and manager.restore_records[first] == RECORD
    seen = caplog.text + "".join(path.name + path.read_text() for path in tmp_path.iterdir())
    for row in manager.detected_cameras.values():
        seen += str(row.model_dump()) + repr(OpenDevice(row.restore_text)) + repr(manager._open_device(row.camera_id)) + repr(row)
    assert "A1234BCD" not in seen and "B5678EFG" not in seen

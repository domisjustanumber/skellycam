"""T-UNX-236 to T-UNX-239: a camera with no serial of its own is known by its model text, and two cameras with equal texts
by their USB port, from then on (specs/unix-capture.md A-2 and 4.3.1 step 9). A fake sysfs. No camera. Each system, but the
mode of the folder only on POSIX.
"""

import logging
import os
from types import SimpleNamespace

import pytest
from fastapi import FastAPI

from skellycam.core.camera import identity_memory
from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest, OpenDevice
from skellycam.core.camera.capture.v4l2 import detect, source
from skellycam.core.camera.identity_memory import IdentityMemory
from skellycam.core.camera_group import camera_group_manager as manager_module
from skellycam.system import default_paths
from skellycam.tests.capture.fake_v4l2 import usb_descriptors
from skellycam.tests.capture.test_device_notifications import real_manager
from skellycam.tests.capture.test_v4l2_hold import FIRST, SECOND, listed, opened, served  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_identity import XHCI, Tree, ids, rows

THIRD, USB3 = f"{XHCI}/usb1/1-2/1-2.1/1-2.1:1.0", f"{XHCI}/usb2/2-4/2-4:1.0"
COLOUR = dict(vendor="1bcf", product="2d50", serial="01.00.000", names=("DECXIN", "DECXIN Camera"),
              descriptors=usb_descriptors(units=("3f",)))
MONO = dict(COLOUR, names=("DCXIN", "DCXIN Camera"), descriptors=usb_descriptors(units=("2f",)))
TWIN = dict(vendor="1bcf", product="2cd1", serial="01.00.00", names=("DECXIN CAMERA",) * 2, descriptors=usb_descriptors())
C930E = dict(vendor="046d", product="0843", names=(None, "Webcam C930e"), descriptors=usb_descriptors(names=(0, 2, 0)))


def found(*places, **options) -> list:
    return detect.scan(Tree(*places), **options).cameras


def sources(*places, **options) -> list:
    return [camera.id_source for camera in found(*places, **options)]


def equal(*fields) -> frozenset:
    """What the memory has after a detection of these cameras together."""
    places = [(f"{XHCI}/usb1/1-{n + 5}/1-{n + 5}:1.0", one) for n, one in enumerate(fields)]
    return frozenset(text for camera in found(*places) for text in camera.equal)


# ---------------------------------------------------------------------------
# T-UNX-236: the model text
# ---------------------------------------------------------------------------

def test_t_unx_236_a_camera_with_no_serial_of_its_own_keeps_its_id_at_each_port():
    """T-UNX-236: a root port, a port of a hub and the USB 3 half; also other lengths, frame intervals and endpoints, as at
    another USB speed. The two variants with one serial text are two cameras."""
    other_speed = usb_descriptors(units=("3f",), header="4d", interval="40420f00", packet=512)
    for camera in (COLOUR, MONO, TWIN, C930E):
        first, = found((FIRST, camera))
        assert (first.id_source, first.has_serial) == ("model", False) and first.id_input.startswith("v4l2:model:")
        assert {ids(Tree((place, camera)))[0] for place in (FIRST, SECOND, THIRD, USB3)} == {first.camera_id}
    assert ids(Tree((USB3, dict(COLOUR, descriptors=other_speed)))) == ids(Tree((FIRST, COLOUR)))
    assert len({camera.camera_id for camera in found((FIRST, COLOUR), (SECOND, MONO), (THIRD, TWIN), (USB3, C930E))}) == 4


@pytest.mark.parametrize("change", [
    dict(vendor="1bd0"), dict(product="2d51"), dict(serial="01.00.001"), dict(names=("DECXIN", "DECXIN Camerb")),
    dict(names=("DECXIM", "DECXIN Camera")), dict(descriptors=usb_descriptors(units=("3f",), bcd="0200")),
    dict(descriptors=usb_descriptors(units=("3e",))), dict(descriptors=usb_descriptors(units=("3f", "3f")))])
def test_t_unx_236_each_field_makes_another_camera(change):
    """T-UNX-236: the USB IDs, the serial text, the two names, `bcdDevice` and the VideoControl units, one at a time."""
    camera, other = found((FIRST, COLOUR), (SECOND, {**COLOUR, **change}))
    assert camera.id_source == other.id_source == "model" and camera.camera_id != other.camera_id
    assert not camera.equal and not other.equal


def test_t_unx_236_a_camera_with_its_own_serial_has_nothing_added():
    """T-UNX-236: a real serial is the whole identity: other names and descriptors change nothing. A text that looks like a version, or only zeros, is no serial of one unit."""
    for serial in ("A1234BCD", "200901010001", "20200316", "1", "0001", "v1.0", "1.0a", "1.", "1..2"):
        camera, = found((FIRST, dict(COLOUR, serial=serial, names=("x", None), descriptors=usb_descriptors(bcd="0300"))))
        assert (camera.id_input, camera.id_source, camera.has_serial) == (
            f"v4l2:serial:1bcf:2d50:{serial}:1.0", "serial", True)
    pair = found((FIRST, dict(TWIN, serial="A1")), (SECOND, dict(TWIN, serial="B1")))
    assert [(camera.id_source, camera.equal) for camera in pair] == [("serial", ())] * 2, "nothing goes to the memory"
    for serial in ("01.00.00", "01.00.000", "1.0", "0000", "0"):
        camera, = found((FIRST, dict(COLOUR, serial=serial)))
        assert (camera.id_source, camera.has_serial) == ("model", False), serial


@pytest.mark.parametrize("missing", ["manufacturer", "product", "serial"])
def test_t_unx_236_a_name_that_the_kernel_could_not_read_gives_the_port(caplog, missing):
    """T-UNX-236: the descriptor says that the text exists, and sysfs has none: its read failed at the plug-in. The model
    text would be another one until the next plug-in, so the camera has its port ID, with one log line."""
    system = Tree((FIRST, COLOUR))
    del system.files[f"/sys/devices/{FIRST.rpartition('/')[0]}/{missing}"]
    with caplog.at_level(logging.WARNING):
        camera, = detect.scan(system).cameras
    assert camera.id_source == "id-path"
    line, = [record.getMessage() for record in caplog.records]
    assert "video0" in line and "could not be read" in line and "DECXIN" not in line
    caplog.clear()
    system = Tree((FIRST, dict(COLOUR, serial="A1234BCD", names=(None, None))))
    assert detect.scan(system).cameras[0].id_source == "serial" and not caplog.records, "its serial is enough"


@pytest.mark.parametrize("raw", [None, b"", COLOUR["descriptors"][:18], b"\x00" * 60, COLOUR["descriptors"][:20] + b"\x01"])
def test_t_unx_236_no_descriptors_give_the_port(raw):
    assert sources((FIRST, dict(COLOUR, descriptors=raw))) == ["id-path"]


def test_t_unx_236_the_choice_for_a_camera_with_no_serial_is_in_one_place(monkeypatch):
    """T-UNX-236 [Q98]: with the constant off, a camera with no serial text has its port ID, and a camera with a version
    text still has its model ID."""
    assert sources((FIRST, C930E), (SECOND, COLOUR)) == ["model", "model"]
    monkeypatch.setattr(detect, "MODEL_WITHOUT_SERIAL", False)
    assert sources((FIRST, C930E), (SECOND, COLOUR)) == ["id-path", "model"]


def test_t_unx_236_two_variants_that_swap_sockets_do_not_share_a_restore_key():
    """T-UNX-236: the port, the USB IDs and the serial text are equal, so the restore input has the model too: also
    with one shared serial text. The input of a camera does not change when an equal camera comes."""
    shared = dict(serial="20200316")
    for one, two in ((COLOUR, MONO), ({**COLOUR, **shared}, {**MONO, **shared}),
                     (dict(COLOUR, serial="A1"), dict(COLOUR, serial="B1"))):
        first, second = found((FIRST, one))[0], found((FIRST, two))[0]
        assert first.port_text == second.port_text and first.restore_text != second.restore_text
    for camera in (TWIN, {**TWIN, **shared}):
        alone, (_, second) = found((FIRST, camera))[0], found((SECOND, camera), (FIRST, camera))
        assert alone.camera_id != second.camera_id and alone.restore_text == second.restore_text


# ---------------------------------------------------------------------------
# T-UNX-237: the three levels and the memory of equal cameras, in the scan
# ---------------------------------------------------------------------------

def test_t_unx_237_equal_cameras_go_to_their_port_and_stay_there():
    """T-UNX-237: together, two equal cameras have port IDs. With the memory, each of them has the same port ID alone. With
    no memory, a lone one has the model ID: this is the known limit (10.1)."""
    both = found((FIRST, TWIN), (SECOND, TWIN))
    assert [camera.id_source for camera in both] == ["id-path"] * 2 and both[0].camera_id != both[1].camera_id
    memory = equal(TWIN, TWIN)
    assert len(memory) == 1 and all(set(camera.equal) == memory for camera in both)
    for place, camera in ((FIRST, both[0]), (SECOND, both[1])):
        alone, = found((place, TWIN), shared=memory)
        assert (alone.camera_id, alone.id_source, alone.equal) == (camera.camera_id, "id-path", ())
        assert sources((place, TWIN)) == ["model"]
    assert sources((FIRST, COLOUR), (SECOND, C930E), shared=memory) == ["model"] * 2


def test_t_unx_237_a_shared_serial_goes_down_one_level_at_a_time():
    """T-UNX-237: `20200316` on each unit: two variants have model IDs, two equal cameras port IDs. Both texts of an equal
    pair are remembered, and a camera with another serial is not touched."""
    colour, mono = dict(COLOUR, serial="20200316"), dict(MONO, serial="20200316")
    assert sources((FIRST, colour), (SECOND, mono), (THIRD, dict(COLOUR, serial="A1"))) == ["model", "model", "serial"]
    assert len(equal(colour, mono)) == 1 and len(equal(colour, colour)) == 2
    assert sources((FIRST, colour), shared=equal(colour, mono)) == ["model"]
    assert sources((FIRST, colour), shared=equal(colour, colour)) == ["id-path"]
    assert sources((FIRST, colour)) == ["serial"]


def test_t_unx_237_a_pin_keeps_an_id_and_gives_it_to_no_other_camera():
    """T-UNX-237: an open camera keeps its ID when an equal camera comes; the new one has its port ID. A pin of a device
    that is gone, or of an ID that the device never had, does nothing."""
    alone, = found((FIRST, TWIN))
    memory = equal(TWIN, TWIN)
    system = Tree((FIRST, TWIN), (SECOND, TWIN))
    system.plug(system.cameras[1], SECOND, devnum="6")
    for shared in (frozenset(), memory):
        kept, new = detect.scan(system, shared=shared, pins={alone.usb_unit: alone.camera_id}).cameras
        assert (kept.camera_id, kept.id_source) == (alone.camera_id, "model")
        assert new.id_source == "id-path" and new.camera_id != alone.camera_id
        assert detect.find(system, alone.camera_id, shared, {alone.usb_unit: alone.camera_id}).path == "/dev/video0"
        for pins in ({"gone#1#0": alone.camera_id}, {alone.usb_unit: "0000"}):
            assert [camera.id_source for camera in detect.scan(system, shared=shared, pins=pins).cameras] == ["id-path"] * 2
            assert detect.find(system, alone.camera_id, shared, pins) is None


def test_t_unx_237_the_log_line_of_equal_cameras_comes_one_time(caplog):
    """T-UNX-237: both cameras, also when one is pinned; with the memory, no line. No hash and no text of a camera in it."""
    alone, = found((FIRST, TWIN))
    with caplog.at_level(logging.WARNING):
        found((FIRST, TWIN), (SECOND, TWIN), pins={alone.usb_unit: alone.camera_id})
        line, = [record.getMessage() for record in caplog.records]
    memory = equal(TWIN, TWIN)
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        found((FIRST, TWIN), (SECOND, TWIN), shared=memory)
    assert "video0, video2" in line and "01.00.00" not in line and not caplog.records


# ---------------------------------------------------------------------------
# T-UNX-238: the manager and the open
# ---------------------------------------------------------------------------

@pytest.fixture()
def remembered(served, monkeypatch):  # noqa: F811
    """`served`, and each detection gets what the manager gives it. `ask(camera_ids)`: a group with these cameras."""
    monkeypatch.setattr(served.router, "detect_available_cameras", lambda *, known, hold, modes=True, shared=frozenset(),
                        pins=None, texts=None, **_: detect.detect_v4l2_cameras(
                            modes=modes, known=known, hold=frozenset(hold), shared=shared, pins=pins, texts=texts))

    def group(*camera_ids, state="ready"):
        statuses = {camera_id: SimpleNamespace(state=state, recording_in_progress=SimpleNamespace(value=False)) for camera_id in camera_ids}
        served.manager.camera_groups["group"] = SimpleNamespace(configs={}, take_busy=False, cameras=SimpleNamespace(
            orchestrator=SimpleNamespace(camera_statuses=statuses), removed_statuses={}, removed_failed={}, lost_workers=[],
            camera_workers={}, removed_workers={}))
    served.group = group
    return served


def try_open(system, camera_id, device, monkeypatch):
    """The path of the node that the open of a camera process finds, or its failure code."""
    with monkeypatch.context() as patch, pytest.raises(CaptureFailure) as raised:
        patch.setattr(source, "perf_counter_ns", system.clock)
        patch.setattr(source, "sleep", system.sleep)
        patch.setattr(system, "open", lambda path, flags: (_ for _ in ()).throw(CaptureFailure("open", path, code="path")))
        source.V4L2Source(system).open(CaptureRequest(camera_id, 1280, 720, 30.0, device=device))
    return raised.value.reason if raised.value.code == "path" else raised.value.code


@pytest.mark.parametrize("state", ["ready", "dead"])
async def test_t_unx_238_a_retry_never_opens_the_equal_camera(remembered, monkeypatch, state):
    """T-UNX-238: A is open under its model ID. The equal camera B comes, then A is unplugged, and a person clicks Retry of
    A: B does not open. While A is plugged in, A opens under its ID, and B under its own."""
    remembered.system = Tree((FIRST, TWIN))
    a, = await listed(remembered)
    remembered.group(a, state=state)
    both = Tree((FIRST, TWIN), (SECOND, TWIN))
    both.plug(both.cameras[1], SECOND, devnum="6")
    remembered.system = both
    found_ids = await listed(remembered)
    b = next(camera_id for camera_id in found_ids if camera_id != a)
    assert set(found_ids) == {a, b} and found_ids[a].path == "/dev/video0"
    device = remembered.manager._open_device
    assert try_open(both, a, device(a), monkeypatch) == "/dev/video0"
    assert try_open(both, b, device(b), monkeypatch) == "/dev/video2"
    rows_before, remembered.manager.detected_cameras = remembered.manager.detected_cameras, {}
    assert try_open(both, a, device(a), monkeypatch) == "/dev/video0", "a detection missed it: its node gave an error"
    remembered.manager.detected_cameras = rows_before
    only_b = remembered.system = Tree((SECOND, TWIN))
    only_b.plug(only_b.cameras[0], SECOND, devnum="6")
    assert try_open(only_b, a, device(a), monkeypatch) == "not-found", "with no new detection"
    assert set(await listed(remembered)) == {b}
    assert try_open(only_b, a, device(a), monkeypatch) == "not-found", "after a detection"
    assert try_open(only_b, b, device(b), monkeypatch) == "/dev/video0"


def test_t_unx_238_a_reopen_finds_only_the_device_that_the_process_opened(monkeypatch):
    """T-UNX-238: a change of the rate opens the camera again. The process started before the equal camera came, so it does
    not know that the text is shared. A first open with an old row opens the camera after a replug."""
    device = OpenDevice(usb_unit="old#1#0")
    system = Tree((FIRST, TWIN))
    a, = ids(system)
    assert try_open(system, a, device, monkeypatch) == "/dev/video0" and device.opened
    assert try_open(system, a, device, monkeypatch) == "/dev/video0"
    only_b = Tree((SECOND, TWIN))
    only_b.plug(only_b.cameras[0], SECOND, devnum="6")
    assert try_open(only_b, a, device, monkeypatch) == "not-found"
    assert try_open(only_b, a, OpenDevice(), monkeypatch) == "/dev/video0"  # the known limit: B was never seen beside A
    assert try_open(only_b, a, None, monkeypatch) == "/dev/video0"


async def test_t_unx_238_the_id_changes_at_the_close_and_the_row_names_the_old_one(remembered):
    """T-UNX-238: A keeps its ID while its group is open, also when it is unticked or an apply opens it. The first detection
    after the close gives it its port ID, and the row has the ID before. The next detection keeps that. A replug or another
    camera has no such ID."""
    remembered.system = Tree((FIRST, TWIN))
    a, = await listed(remembered)
    remembered.group(a)
    remembered.system = Tree((FIRST, TWIN), (SECOND, TWIN))
    remembered.system.plug(remembered.system.cameras[1], SECOND, devnum="6")
    open_rows = await listed(remembered)
    assert a in open_rows and not any(row.previous_camera_id for row in open_rows.values())
    cameras = remembered.manager.camera_groups["group"].cameras
    cameras.removed_statuses, cameras.orchestrator.camera_statuses = cameras.orchestrator.camera_statuses, {}
    assert a in await listed(remembered)
    remembered.manager.camera_groups.clear()
    remembered.manager.opening_camera_ids.add(a)
    assert a in await listed(remembered)
    remembered.manager.opening_camera_ids.clear()
    for _ in range(2):
        closed = {row.path: row for row in (await listed(remembered)).values()}
        assert closed["/dev/video0"].camera_id != a and closed["/dev/video0"].previous_camera_id == a
        assert closed["/dev/video0"].previous_camera_reason == "equal-camera"
        assert closed["/dev/video2"].previous_camera_id is None and closed["/dev/video2"].previous_camera_reason is None
    remembered.system.plug(remembered.system.cameras[0], FIRST, devnum="7")
    assert not any(row.previous_camera_id for row in (await listed(remembered)).values())


async def test_t_unx_238_the_reason_of_a_new_id_is_only_two_identical_cameras(remembered):
    """T-UNX-238 [Q101]: two variants with one serial text go from the serial to the model: not identical, and not known by
    their ports. Two identical cameras at the first detection have no ID before."""
    colour, mono = dict(COLOUR, serial="20200316"), dict(MONO, serial="20200316")
    remembered.system = Tree((FIRST, colour))
    a, = await listed(remembered)
    remembered.system = Tree((FIRST, colour), (SECOND, mono))
    row = next(row for row in (await listed(remembered)).values() if row.path == "/dev/video0")
    assert (row.previous_camera_id, row.previous_camera_reason, row.id_source) == (a, None, "model")
    remembered.manager.detected_cameras = {}
    remembered.system = Tree((FIRST, TWIN), (SECOND, TWIN))
    assert not any(row.previous_camera_reason for row in (await listed(remembered)).values())


async def test_t_unx_238_each_detection_gets_the_memory_and_the_pins(remembered, monkeypatch):
    """T-UNX-238: the Detect endpoint, the detection of an apply, the list after a failed start and the list for the labels
    of certify. A manager with nothing to give adds no argument."""
    manager, seen = remembered.manager, []
    assert manager.identity_options() == {}
    remembered.system = Tree((FIRST, TWIN))
    a, = await listed(remembered)
    remembered.group(a)
    remembered.system = Tree((FIRST, TWIN), (SECOND, TWIN))
    await listed(remembered)
    want = manager.identity_options()
    assert set(want["shared"]) == equal(TWIN, TWIN) and list(want["pins"].values()) == [a]
    monkeypatch.setattr(manager_module, "detect_available_cameras", lambda **options: seen.append(options) or [])
    manager.camera_ids_for_labels(None)
    assert {name: seen[0][name] for name in ("shared", "pins", "texts")} == want


# ---------------------------------------------------------------------------
# T-UNX-239: the memory on disk
# ---------------------------------------------------------------------------

def test_t_unx_239_the_memory_is_one_empty_file_for_each_text(tmp_path):
    """T-UNX-239: a later server and a second server read what the first one added. Another name in the folder is not used,
    and no name can leave the folder."""
    folder, one, two = tmp_path / "data" / "camera_identity", "a" * 64, "b" * 64
    memory, second = IdentityMemory(folder), IdentityMemory(folder)
    assert memory.shared() == frozenset() and not folder.exists()
    memory.add([one, "../outside", ""])
    second.add([one, two])
    assert memory.shared() == second.shared() == IdentityMemory(folder).shared() == {one, two}
    assert {path.name: path.read_bytes() for path in folder.iterdir()} == {one: b"", two: b""}
    (folder / "README").write_text("x")
    assert IdentityMemory(folder).shared() == {one, two} and sorted(os.listdir(tmp_path)) == ["data"]
    if os.name == "posix":
        assert folder.stat().st_mode & 0o777 == 0o700 and (folder / one).stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("fault", ["read", "write"])
def test_t_unx_239_a_fault_of_the_disk_gives_one_warning(tmp_path, monkeypatch, caplog, fault):
    """T-UNX-239: the memory still works until the server ends."""
    def broken(*_, **__):
        raise PermissionError(13, "no")
    memory = IdentityMemory(tmp_path / "camera_identity")
    monkeypatch.setattr(identity_memory.os, "listdir" if fault == "read" else "open", broken)
    with caplog.at_level(logging.WARNING):
        for text in ("a" * 64, "b" * 64):
            memory.add([text])
            assert text in memory.shared()
    line, = [record.getMessage() for record in caplog.records]
    assert "PermissionError" in line and "a" * 64 not in line and str(tmp_path) not in line


def test_t_unx_239_only_the_server_of_the_app_has_the_folder(tmp_path, monkeypatch):
    """T-UNX-239: `camera_identity` in the data folder of the app. Each other manager has no folder."""
    monkeypatch.setattr(default_paths, "get_default_skellycam_base_folder_path", lambda: str(tmp_path))
    monkeypatch.setattr(manager_module, "_CAMERA_GROUP_MANAGER", None)
    other = real_manager()
    app = FastAPI()
    app.state.global_kill_flag, app.state.worker_registry = other.global_kill_flag, other.worker_registry
    manager = manager_module.get_or_create_camera_group_manager(app)
    assert manager.identity_memory.folder == tmp_path / "camera_identity" and not manager.identity_memory.folder.exists()
    assert other.identity_memory.folder is None


async def test_t_unx_239_a_hash_is_in_no_answer_and_in_no_repr(remembered, tmp_path):
    """T-UNX-239: also a second server with the same folder knows the pair, and then a lone camera has its port ID."""
    remembered.manager.identity_memory = IdentityMemory(tmp_path)
    remembered.system = Tree((FIRST, TWIN), (SECOND, TWIN))
    both = await listed(remembered)
    memory = remembered.manager.identity_memory.shared()
    assert len(memory) == 1 and memory == set(os.listdir(tmp_path))
    text = "".join(repr(row) + str(row.model_dump()) for row in both.values()) + repr(remembered.manager._open_device("x"))
    assert not any(name in text for name in memory) and "shared" not in text and "equal" not in text
    lone, = rows(Tree((FIRST, TWIN)))
    assert lone not in both
    remembered.manager.identity_memory = IdentityMemory(tmp_path)
    remembered.system = Tree((FIRST, TWIN))
    assert set(await listed(remembered)) < set(both)

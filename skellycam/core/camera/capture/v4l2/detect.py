"""Detection of the V4L2 cameras (specs/unix-capture.md 4.3.1, A-1 to A-4, A-16).

`scan(system)` lists the cameras through the seam `V4L2System`; the open of the source runs it in the camera process
(4.3.2 step 1). `detect_v4l2_cameras()` runs it in a short-lived `spawn` child, with each call bounded, and gives the
`V4L2DeviceInfo` of each camera. No value of the diagnostics holds a serial, a path or a port [cert 9.4].
"""

import ctypes
import errno
import hashlib
import logging
import os
import re
from dataclasses import dataclass, field
from fractions import Fraction

from pydantic import Field, computed_field

from skellycam.core.camera.capture import bounded as capture_bounded
from skellycam.core.camera.capture.modes import NativeMode, capture_modes, supported_modes
from skellycam.core.camera.capture.source import BOUNDED_CALL_LIMIT_S, CaptureFailure
from skellycam.core.camera.capture.v4l2 import abi as v4l2_abi
from skellycam.core.camera.capture.v4l2.device import OPEN_FLAGS, ioctl
from skellycam.core.device_detection.detect_cameras_devices import CameraDeviceInfo

logger = logging.getLogger(__name__)
CALL_LIMIT_S = BOUNDED_CALL_LIMIT_S  # each call of the detection child
STEP_LIMIT_S = BOUNDED_CALL_LIMIT_S + 2.0  # the main process waits this long for each message of the child
RANGE_RATES = (Fraction(30000, 1001), Fraction(30), Fraction(60))  # A-4: the rates that a rate range gives
LOOPBACK_DRIVER = "v4l2 loopback"  # A-3


@dataclass(frozen=True)
class FoundCamera:
    """One camera of a scan. `id_input` is the input of the `camera_id` hash (A-2); it never goes to the diagnostics."""
    path: str  # the capture node, as the OS gives it
    name: str
    driver: str | None
    driver_version: int | None
    vendor_id: int | None
    product_id: int | None
    id_input: str
    id_source: str  # "serial" or "id-path"
    has_serial: bool
    virtual: bool
    meta_path: str | None  # the metadata node of the camera (4.3.9), or None
    usb_dir: str | None  # the sysfs folder of the USB device, for `usb_alt` (A-22)
    native: tuple | None  # the MJPG modes; None: not read
    interval_types: str | None  # "discrete", "stepwise" or "mixed"
    access: str  # "seat-acl", "video-group", "root" or "none" (A-16)

    @property
    def camera_id(self) -> str:
        return camera_id_of(self.id_input)


@dataclass
class Scan:
    cameras: list = field(default_factory=list)
    nodes_seen: int = 0
    nodes_skipped_meta: int = 0


def camera_id_of(id_input: str) -> str:
    """The `camera_id` hash of today (4.2 item 9), of the identity input of A-2."""
    return format(int.from_bytes(hashlib.sha256(id_input.encode()).digest()[:2], "big"), "04x")


def _direct(what, function, camera_id=None):
    return function()


def scan(system, hold=frozenset(), call=_direct, probe: bool = True) -> Scan:
    """The cameras of the system (4.3.1). `call(what, function, camera_id)` runs each call that can block; the default
    runs it at once. `camera_id` is the camera of a call on a node, so that a hang has its camera. A camera whose
    `camera_id` is in `hold` is not opened, and its metadata node is not opened. With `probe` False no node is opened:
    the list comes from sysfs only (each capture node of uvcvideo has an even `index`), with no name of the driver
    and no modes. The `camera_id` of a node is the same in both forms. Raises `CaptureFailure` (stage `detection`) on
    a system that native capture refuses (A-23), and `ValueError` when two cameras have one `camera_id`."""
    refused = v4l2_abi.refusal(system.abi(), system.kernel_release())
    if refused is not None:
        raise CaptureFailure("detection", f"native capture does not run on this system ({refused})")
    v = v4l2_abi.build(system.abi())
    nodes = call("the sysfs data", lambda: _sysfs_nodes(system))
    result = Scan(nodes_seen=len(nodes))
    identity = _identities(nodes)
    access = _access(system)
    answers = {}
    for node in nodes:
        camera_id = camera_id_of(identity[node["name"]][0])
        before = _node_before(node, nodes)  # the capture node of a metadata node of uvcvideo
        held = camera_id in hold or (before is not None and camera_id_of(identity[before["name"]][0]) in hold)
        if probe and not held:
            # a hang at a metadata node has the camera of its capture node: the hold of that camera stops both
            owner = camera_id_of(identity[before["name"]][0]) if before is not None else camera_id
            answers[node["name"]] = call(f"QUERYCAP of {node['name']}",
                                         lambda node=node: _querycap(system, v, node["path"]), owner)
    raw = []
    for node in nodes:
        answer, node_access = answers.get(node["name"]), access
        if isinstance(answer, OSError):
            if answer.errno != errno.EACCES or node["index"] % 2:
                continue  # a node that is gone, or a metadata node with no access
            answer, node_access = None, "none"
        if answer is not None and not answer["capture"]:
            result.nodes_skipped_meta += answer["meta"]
            continue
        if answer is None and node["index"] % 2:
            # uvcvideo makes the capture node first (an even index), then its metadata node
            result.nodes_skipped_meta += node["name"] not in answers
            continue
        modes, kinds = (None, None)
        if answer is not None:
            modes, kinds = call(f"the mode list of {node['name']}", lambda node=node: _modes(system, v, node["path"]),
                                camera_id_of(identity[node["name"]][0]))
        raw.append(dict(node=node, answer=answer, modes=modes, kinds=kinds, access=node_access,
                        meta_path=_meta_path(node, nodes, answers)))
    twice = [item["node"]["name"] for item in raw if identity[item["node"]["name"]][2]]
    if twice:  # a firmware fault: two cameras with one serial text; both use the port (A-2)
        logger.warning("Two cameras report the same serial number: " + ", ".join(twice)
                       + ". SkellyCam tells them apart by their USB port.")
    seen: dict[str, str] = {}
    for item in raw:
        camera = _found(item, identity)
        if camera.camera_id in seen:
            raise ValueError(f"Detected devices have colliding camera IDs: {camera.camera_id}. "
                             f"Device paths: {seen[camera.camera_id]} and {camera.path}")
        seen[camera.camera_id] = camera.path
        result.cameras.append(camera)
    return result


def find(system, camera_id: str) -> FoundCamera | None:
    """The node of a `camera_id`, from sysfs only (4.3.2 step 1): no node is opened. A node with an odd `index` can
    match too: the open reads what the node is. `scan` then gave it its `camera_id` after a `QUERYCAP`."""
    nodes = _sysfs_nodes(system)
    identity = _identities(nodes)
    access = _access(system)
    for node in nodes:
        if camera_id_of(identity[node["name"]][0]) == camera_id:
            return _found(dict(node=node, answer=None, modes=None, kinds=None, access=access,
                               meta_path=_meta_path(node, nodes, {})), identity)
    return None


def _found(item: dict, identity: dict) -> FoundCamera:
    node, answer = item["node"], item["answer"]
    id_input, id_source, _ = identity[node["name"]]
    name = answer["card"] if answer else (node["sysfs_name"] or node["name"])
    driver = answer["driver"] if answer else None
    return FoundCamera(
        path=node["path"], name=name, driver=driver, driver_version=answer["version"] if answer else None,
        vendor_id=node["vendor_id"], product_id=node["product_id"], id_input=id_input, id_source=id_source,
        has_serial=node["serial"] is not None,
        virtual=driver == LOOPBACK_DRIVER or node["usb_dir"] is None or "virtual" in name.lower(),
        meta_path=item["meta_path"], usb_dir=node["usb_dir"],
        native=tuple(item["modes"]) if item["modes"] is not None else None, interval_types=item["kinds"],
        access=item["access"])


def _sysfs_nodes(system) -> list:
    names = sorted((n for n in system.listdir(system.dev_root) if re.fullmatch(r"video\d+", n)), key=lambda n: int(n[5:]))
    return [_sysfs_node(system, name) for name in names]


def _node_before(node: dict, nodes: list) -> dict | None:
    """The node of the same device with the `index` before, for a node with an odd `index`."""
    if not node["index"] % 2 or not node["device"]:
        return None
    return next((other for other in nodes if other["device"] == node["device"]
                 and other["index"] == node["index"] - 1), None)


def _meta_path(node: dict, nodes: list, answers: dict) -> str | None:
    """4.3.1 step 4: the node of the same device with the next `index`, when the capture node has an even `index`.
    An answer of that node that shows no metadata capture means that it is not a metadata node."""
    if node["index"] % 2 or not node["device"]:
        return None
    meta = next((other for other in nodes if other["device"] == node["device"]
                 and other["index"] == node["index"] + 1), None)
    if meta is None or (isinstance(answers.get(meta["name"]), dict) and not answers[meta["name"]]["meta"]):
        return None
    return meta["path"]


def _sysfs_node(system, name: str) -> dict:
    """The sysfs facts of one node (A-2): its index, its device (the VideoControl interface) and its USB device."""
    base = f"{system.sys_root}/class/video4linux/{name}"
    index = system.read_text(f"{base}/index")
    device = system.realpath(f"{base}/device") if system.exists(f"{base}/device") else None
    usb_dir = os.path.dirname(device) if device else None
    if usb_dir is None or not system.exists(f"{usb_dir}/idVendor"):
        usb_dir = None

    def usb(key):
        return system.read_text(f"{usb_dir}/{key}") if usb_dir else None

    def usb_id(key):
        text = usb(key)
        return int(text, 16) if text and re.fullmatch(r"[0-9a-fA-F]{4}", text) else None

    return dict(name=name, path=f"{system.dev_root}/{name}", index=int(index) if index and index.isdigit() else 0,
                sysfs_name=system.read_text(f"{base}/name"), device=device, usb_dir=usb_dir,
                vendor_id=usb_id("idVendor"), product_id=usb_id("idProduct"), serial=usb("serial") or None)


def _interface(node: dict) -> str:
    """The name of the interface folder, for example `3-1.4:1.0` (bus, port chain, configuration, interface). A
    node with an `index` above 0 adds its `index`: each node of one device has the same interface folder."""
    name = os.path.basename(node["device"]) if node["device"] else node["name"]
    return f"{name}:{node['index']}" if node["index"] else name


def _serial_input(node: dict) -> str | None:
    if node["serial"] is None or node["vendor_id"] is None or node["product_id"] is None:
        return None
    interface = _interface(node).split(":", 1)[-1]
    return f"v4l2:serial:{node['vendor_id']:04x}:{node['product_id']:04x}:{node['serial']}:{interface}"


def _port_input(node: dict) -> str:
    return f"v4l2:port:{_interface(node)}"


def _identities(nodes: list) -> dict:
    """node name -> (identity input, `id_source`, two nodes have this serial input) (A-2). It reads sysfs facts only,
    so that a scan that opens no node gives the same `camera_id`. Two nodes with one serial input (the same node of
    two cameras with one serial text) both use the port."""
    serials = {node["name"]: _serial_input(node) for node in nodes}
    every = list(serials.values())
    out = {}
    for node in nodes:
        serial = serials[node["name"]]
        twice = serial is not None and every.count(serial) > 1
        by_serial = serial is not None and not twice
        out[node["name"]] = (serial if by_serial else _port_input(node), "serial" if by_serial else "id-path", twice)
    return out


def _access(system) -> str:
    if system.geteuid() == 0:
        return "root"
    video = system.video_group_id()
    return "video-group" if video is not None and video in system.getgroups() else "seat-acl"


def _text(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("utf-8", "replace")


def _querycap(system, v, path: str):
    """The answer of `VIDIOC_QUERYCAP` (A-1), or the `OSError` of the open or of the call."""
    try:
        handle = system.open(path, OPEN_FLAGS)
    except OSError as error:
        return error
    try:
        return capability(system, v, handle)
    except OSError as error:
        return error
    finally:
        system.close(handle)


def capability(system, v, handle) -> dict:
    """`VIDIOC_QUERYCAP` of an open node: its card, its driver, and what the node is. Raises the `OSError` of the call."""
    cap = v.v4l2_capability()
    ioctl(system, handle, v.VIDIOC_QUERYCAP, cap)
    caps = cap.device_caps if cap.capabilities & v4l2_abi.CAP_DEVICE_CAPS else cap.capabilities
    return dict(card=_text(cap.card), driver=_text(cap.driver), version=cap.version,
                capture=bool(caps & v4l2_abi.CAP_VIDEO_CAPTURE and caps & v4l2_abi.CAP_STREAMING),
                meta=bool(caps & v4l2_abi.CAP_META_CAPTURE))


def _each(system, handle, request, make):
    """The structs of an enumeration ioctl, from index 0 until the first error (`EINVAL` ends a list)."""
    index = 0
    while True:
        item = make(index)
        try:
            ioctl(system, handle, request, item)
        except OSError:
            return
        yield item
        index += 1


def _modes(system, v, path: str) -> tuple[list | None, str | None]:
    """The MJPG modes of a node and the type of its intervals (A-4); (None, None) when the node cannot be read."""
    try:
        handle = system.open(path, OPEN_FLAGS)
    except OSError:
        return None, None
    try:
        return list_modes(system, v, handle)
    finally:
        system.close(handle)


def list_modes(system, v, handle) -> tuple[list, str | None]:
    """A discrete interval n/d gives the rate d/n. A stepwise or continuous range gives only 30000/1001, 30 and 60."""
    capture = v4l2_abi.BUF_TYPE_VIDEO_CAPTURE
    modes, kinds = [], set()
    for fmt in _each(system, handle, v.VIDIOC_ENUM_FMT, lambda i: v.v4l2_fmtdesc(index=i, type=capture)):
        if fmt.pixelformat != v4l2_abi.PIX_FMT_MJPEG:
            continue
        for size in _each(system, handle, v.VIDIOC_ENUM_FRAMESIZES,
                          lambda i: v.v4l2_frmsizeenum(index=i, pixel_format=fmt.pixelformat)):
            if size.type != v4l2_abi.FRMSIZE_TYPE_DISCRETE:
                break  # a size range: no UVC camera has one
            width, height = size.u.discrete.width, size.u.discrete.height
            for interval in _each(system, handle, v.VIDIOC_ENUM_FRAMEINTERVALS, lambda i: v.v4l2_frmivalenum(
                    index=i, pixel_format=fmt.pixelformat, width=width, height=height)):
                if interval.type == v4l2_abi.FRMIVAL_TYPE_DISCRETE:
                    kinds.add("discrete")
                    one = interval.u.discrete
                    if one.numerator and one.denominator:
                        modes.append(NativeMode(width, height, one.denominator, one.numerator, "MJPG"))
                    continue
                kinds.add("stepwise")
                low, high = interval.u.stepwise.min, interval.u.stepwise.max
                if low.denominator and high.denominator:
                    shortest, longest = Fraction(low.numerator, low.denominator), Fraction(high.numerator, high.denominator)
                    modes.extend(NativeMode(width, height, rate.numerator, rate.denominator, "MJPG")
                                 for rate in RANGE_RATES if shortest <= 1 / rate <= longest)
                break  # a range is one item
    return modes, ("mixed" if len(kinds) > 1 else next(iter(kinds), None))


# ----- the product detection -----

class V4L2DeviceInfo(CameraDeviceInfo):
    """`path` is the capture node; `camera_id` is the hash of the identity input of A-2, which is never sent."""
    backend: str | None = "v4l2"
    id_input: str = Field(default="", exclude=True)
    usb_dir: str = Field(default="", exclude=True)  # the sysfs folder of the USB device: its bus and its port

    @computed_field
    @property
    def camera_id(self) -> str:
        return camera_id_of(self.id_input)


def real_system():
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    return V4L2System()


def _detect_in_child(hold, factory, probe, sender) -> None:
    """The detection child: each call bounded; after a hang, report and end hard (4.3.1, [W 7.1])."""
    try:
        sender.send(("alive", None))
        system = factory()

        def call(what, function, camera_id=None):
            sender.send(("alive", camera_id))  # [W 7.6 item 16]: a hang from here on is the hang of this camera
            result = capture_bounded.call("detection", what, function, limit_s=CALL_LIMIT_S)
            sender.send(("alive", None))  # not after a failure: the main process reads the camera of the hang
            return result
        sender.send(("ok", scan(system, hold, call, probe)))
    except CaptureFailure as failure:
        sender.send(("failed", failure))
        if failure.hung:
            os._exit(1)
    except Exception as error:  # noqa: BLE001 - the main process gets each failure as a message
        sender.send(("failed", error if isinstance(error, ValueError)
                     else CaptureFailure("detection", f"{type(error).__name__}: {error}")))


def _hung_camera(failure, camera_id):
    """[W 7.6 item 16]: a child that hung or ended during a call on a node names that camera in `hung_camera_id`.
    The manager then holds it, and the next detection does not open it."""
    if camera_id and (getattr(failure, "hung", False) or getattr(failure, "code", None) in ("hung", "process-ended")):
        failure.hung_camera_id = camera_id
    return failure


def detect_v4l2_cameras(*, modes: bool = True, known: dict | None = None, hold=frozenset(),
                        factory=None) -> list[V4L2DeviceInfo]:
    """4.3.1: the V4L2 cameras, from a scan in a short-lived `spawn` child. With `modes` False the scan opens no node
    (`modes_read` False). A camera of `hold` is not opened. `known` (the last detection result, by `camera_id`): a
    camera of it that this scan did not open keeps its row with its modes; with `known`, a camera with no modes after
    the detection has `needs_detect` [W 7.6 items 6, 13, 14]. `factory` makes the system in the child (default:
    `real_system`; a test gives a function of a module that makes a fake). Raises `CaptureFailure` (stage `detection`)
    after a hang, with the camera of the hang in `hung_camera_id`, or on a system that native capture refuses, and
    `ValueError` when two cameras have one `camera_id`."""
    progress = {}
    try:
        kind, found = capture_bounded.in_child("detection", "the detection process", _detect_in_child,
                                               (frozenset(hold), factory or real_system, modes), limit_s=STEP_LIMIT_S,
                                               name="skellycam detection", times=progress)
    except CaptureFailure as failure:
        raise _hung_camera(failure, progress.get("alive")) from None
    if kind == "failed":
        raise _hung_camera(found, progress.get("alive"))
    cameras = []
    for index, camera in enumerate(found.cameras):
        last = (known or {}).get(camera.camera_id)
        if camera.native is None and modes and last is not None and last.modes_read and _same_camera(last, camera):
            cameras.append(last.model_copy(update={"index": index}))  # not opened: the row of the last detection
            continue
        info = device_info(index, camera)
        info.needs_detect = known is not None and modes and camera.native is None
        cameras.append(info)
    return cameras


def _same_camera(last, camera: FoundCamera) -> bool:
    """A row of the last detection is of this camera: the same node, the same model and the same USB port. Another
    model on the port of a camera with no serial has the same `camera_id`, and a camera on another port can have
    another USB speed and thus other modes."""
    return (last.path == camera.path and (last.vendor_id, last.product_id) == (camera.vendor_id, camera.product_id)
            and getattr(last, "usb_dir", None) == (camera.usb_dir or ""))


def device_info(index: int, camera: FoundCamera) -> V4L2DeviceInfo:
    """The `CameraDeviceInfo` of a found camera (4.2 item 8)."""
    native = list(camera.native or [])
    return V4L2DeviceInfo(
        index=index, name=camera.name, vendor_id=camera.vendor_id, product_id=camera.product_id, path=camera.path,
        supported_modes=supported_modes(native), capture_modes=capture_modes(native), virtual=camera.virtual,
        modes_read=camera.native is not None, id_source=camera.id_source, has_serial=camera.has_serial,
        id_input=camera.id_input, usb_dir=camera.usb_dir or "")

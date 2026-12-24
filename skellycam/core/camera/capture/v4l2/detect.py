"""Detection of the V4L2 cameras (specs/unix-capture.md 4.3.1, A-1 to A-4, A-16).

`scan(system)` lists the cameras through the seam `V4L2System`; the open of the source runs it in the camera process
(4.3.2 step 1). `detect_v4l2_cameras()` runs it in a short-lived `spawn` child, with each call bounded, and gives the
`V4L2DeviceInfo` of each camera. No value of the diagnostics holds a serial, a path or a port [cert 9.4].
"""

import ctypes
import errno
import hashlib
import json
import logging
import os
import re
import threading
import time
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
TEXT_LIMIT_S = 2.0  # the names and the serials of all USB devices of one scan (4.3.1 step 10)
TEXT_KEYS = ("serial", "manufacturer", "product")
STEP_LIMIT_S = BOUNDED_CALL_LIMIT_S + 2.0  # the main process waits this long for each message of the child
RANGE_RATES = (Fraction(30000, 1001), Fraction(30), Fraction(60))  # A-4: the rates that a rate range gives
LOOPBACK_DRIVER = "v4l2 loopback"  # A-3
# A-2: the interface folder below `/sys/devices/`: the controller, the root hub, the port chain and the interface
USB_PATH = re.compile(r"(?P<controller>.+)/usb(?P<bus>\d+)/(?:.+/)?(?P=bus)-(?P<chain>\d+(?:\.\d+)*):(?P<interface>\d+\.\d+)")
PCI_ADDRESS = re.compile(r"[0-9a-f]{4,}:[0-9a-f]{2}:(?P<place>[0-9a-f]{2}\.[0-7])")
VERSION_SERIAL = re.compile(r"[0-9]+(?:\.[0-9]+)+|0+")  # A-2: a version, or only zeros: not the serial of one unit
# A-2, a decision of the user (Q98): a camera with no serial is known by its model, so its settings follow it to each port.
# False: by its port, as two equal cameras
MODEL_WITHOUT_SERIAL = True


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
    id_source: str  # "serial", "model" or "id-path"
    has_serial: bool  # a serial of its own, not only a version
    port_text: str | None  # the USB port and the USB IDs (A-2); None: not on USB
    # the port text, the serial text and the model hash: the input of the restore key (4.7.1). It holds a serial number: never log it
    restore_text: str | None = field(repr=False)
    virtual: bool
    meta_path: str | None  # the metadata node of the camera (4.3.9), or None
    usb_dir: str | None  # the sysfs folder of the USB device, for `usb_alt` (A-22)
    usb_unit: str | None  # this node until it is unplugged (4.3.1 step 9); None: not on USB
    native: tuple | None  # the MJPG modes; None: not read
    interval_types: str | None  # "discrete", "stepwise" or "mixed"
    access: str  # "seat-acl", "video-group", "root" or "none" (A-16)
    equal: tuple = ()  # the hashes of its identity texts that another camera of the scan has too (A-2)
    usb_texts: tuple | None = field(default=None, repr=False)  # `_read_texts`: the main process gives them to the next scan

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


def _direct(what, function, camera=None):
    return function()


def scan(system, hold=frozenset(), call=_direct, probe: bool = True, shared=frozenset(), pins: dict | None = None,
         texts: dict | None = None) -> Scan:
    """The cameras of the system (4.3.1). `call(what, function, camera)` runs each call that can block; the default
    runs it at once. `camera` is the (`camera_id`, `usb_unit`, texts) of a call on a node, so that a hang has its camera. A
    camera whose `camera_id` or `usb_unit` is in `hold` is not opened, and its metadata node is not opened. With `probe`
    False no node is opened: the list comes from sysfs only (each capture node of uvcvideo has an even `index`), with no
    name of the driver and no modes. The `camera_id` of a node is the same in both forms. `shared` and `pins`: see
    `_identities`; `texts`: see `_read_texts`. A camera whose texts cannot be read is not in the result. Raises
    `CaptureFailure` (stage `detection`) on a system that native capture refuses (A-23), and `ValueError` when two cameras have one `camera_id`."""
    refused = v4l2_abi.refusal(system.abi(), system.kernel_release())
    if refused is not None:
        raise CaptureFailure("detection", f"native capture does not run on this system ({refused})")
    v = v4l2_abi.build(system.abi())
    nodes = call("the sysfs data", lambda: _sysfs_nodes(system, texts))
    result = Scan(nodes_seen=len(nodes))
    stuck = [node["name"] for node in nodes if node["texts"] is None and not node["index"] % 2]
    if stuck:
        logger.warning(f"The USB data of {', '.join(stuck)} could not be read, so SkellyCam does not list that camera now. "
                       "Unplug it, plug it in again, and click Detect.")
        nodes = _readable(nodes)
    identity = _identities(nodes, shared, pins)
    access = _access(system)
    answers = {}
    cameras = {node["name"]: (camera_id_of(identity[node["name"]].text), node["usb_unit"]) for node in nodes}
    for node in nodes:
        before = _node_before(node, nodes)  # the capture node of a metadata node of uvcvideo
        held = not hold.isdisjoint(cameras[node["name"]] + (cameras[before["name"]] if before is not None else ()))
        if probe and not held:
            # a hang at a metadata node has the camera of its capture node: the hold of that camera stops both
            owner = (*cameras[before["name"] if before is not None else node["name"]], node["texts"])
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
                                (*cameras[node["name"]], node["texts"]))
        raw.append(dict(node=node, answer=answer, modes=modes, kinds=kinds, access=node_access,
                        meta_path=_meta_path(node, nodes, answers)))
    twice = [item["node"]["name"] for item in raw if not shared.issuperset(identity[item["node"]["name"]].equal)]
    if any(identity[name].source == "id-path" for name in twice):  # one time: then the memory has them (A-2)
        logger.warning("Two cameras report the same serial number or the same data: " + ", ".join(twice)
                       + ". SkellyCam tells them apart by their USB port.")
    for item in raw:
        if item["node"]["no_names"] and identity[item["node"]["name"]].source == "id-path":
            logger.warning(f"The names of {item['node']['name']} could not be read when it was plugged in. Until it is "
                           f"plugged in again, SkellyCam knows it by its USB port.")
        if item["node"]["no_place"]:
            logger.warning(f"The USB port of {item['node']['name']} is known by its bus number only "
                           f"({item['node']['no_place']}). Its settings can be lost after a restart of the computer.")
    seen: dict[str, str] = {}
    for item in raw:
        camera = _found(item, identity)
        if camera.camera_id in seen:
            raise ValueError(f"Detected devices have colliding camera IDs: {camera.camera_id}. "
                             f"Device paths: {seen[camera.camera_id]} and {camera.path}")
        seen[camera.camera_id] = camera.path
        result.cameras.append(camera)
    return result


def find(system, camera_id: str, shared=frozenset(), pins: dict | None = None,
         texts: dict | None = None) -> FoundCamera | None:
    """The node of a `camera_id`, from sysfs only (4.3.2 step 1): no node is opened. A node with an odd `index` can
    match too: the open reads what the node is. `scan` then gave it its `camera_id` after a `QUERYCAP`."""
    nodes = _readable(_sysfs_nodes(system, texts))
    identity = _identities(nodes, shared, pins)
    access = _access(system)
    for node in nodes:
        if camera_id_of(identity[node["name"]].text) == camera_id:
            return _found(dict(node=node, answer=None, modes=None, kinds=None, access=access,
                               meta_path=_meta_path(node, nodes, {})), identity)
    return None


def _found(item: dict, identity: dict) -> FoundCamera:
    node, answer = item["node"], item["answer"]
    who = identity[node["name"]]
    name = answer["card"] if answer else (node["sysfs_name"] or node["name"])
    driver = answer["driver"] if answer else None
    return FoundCamera(
        path=node["path"], name=name, driver=driver, driver_version=answer["version"] if answer else None,
        vendor_id=node["vendor_id"], product_id=node["product_id"], id_input=who.text, id_source=who.source,
        has_serial=node["unit_serial"] is not None, port_text=node["port_text"],
        restore_text=node["port_text"] and f"{node['port_text']}#{node['serial'] or ''}#{node['model'] or ''}",
        virtual=driver == LOOPBACK_DRIVER or node["usb_dir"] is None or "virtual" in name.lower(),
        meta_path=item["meta_path"], usb_dir=node["usb_dir"], usb_unit=node["usb_unit"],
        native=tuple(item["modes"]) if item["modes"] is not None else None, interval_types=item["kinds"],
        access=item["access"], equal=who.equal, usb_texts=node["texts"])


def _sysfs_nodes(system, texts: dict | None = None) -> list:
    names = sorted((n for n in system.listdir(system.dev_root) if re.fullmatch(r"video\d+", n)), key=lambda n: int(n[5:]))
    nodes = [_sysfs_node(system, name) for name in names]
    read = _read_texts(system, {node["usb_unit"].rpartition("#")[0]: node["usb_dir"] for node in nodes if node["usb_dir"]}, texts)
    for node in nodes:
        if node["usb_dir"]:
            node["texts"] = read.get(node["usb_unit"].rpartition("#")[0])
        node["serial"] = node["texts"] and node["texts"][0] or None
        if node["serial"] and not VERSION_SERIAL.fullmatch(node["serial"]):
            node["unit_serial"] = node["serial"]
        if node["texts"]:
            _read_model(node)
    return nodes


def _readable(nodes: list) -> list:
    return [node for node in nodes if node["texts"] is not None]


def _read_texts(system, folders: dict, texts: dict | None) -> dict:
    """USB device (its `usb_unit` with no `index`) -> its `TEXT_KEYS`, None for a text that it does not have. A device
    whose texts could not be read is not in it.

    The kernel read the texts at the plug-in, so a device that the main process knows (`texts`: `usb_unit` -> its texts)
    is not read again. A read waits for the lock of the USB device, so each device has its own thread, and all of them
    have one limit: a device that keeps its lock costs only itself. Such a wait ends with the process (4.3.1 step 10)."""
    known = {unit.rpartition("#")[0]: value for unit, value in (texts or {}).items()}
    out = {device: known[device] for device in folders if device in known}

    def read(device, folder):
        there = [system.exists(f"{folder}/{key}") for key in TEXT_KEYS]
        found = tuple(system.read_text(f"{folder}/{key}") if one else None for key, one in zip(TEXT_KEYS, there))
        if not any(one and text is None for one, text in zip(there, found)):  # else a read failed: not "no text"
            out[device] = found
    threads = [threading.Thread(target=read, args=item, name="USB texts", daemon=True)
               for item in folders.items() if item[0] not in known]
    deadline = time.monotonic() + TEXT_LIMIT_S
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(max(0.0, deadline - time.monotonic()))
    return dict(out)  # a thread that ends later does not change it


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

    node = dict(name=name, path=f"{system.dev_root}/{name}", index=int(index) if index and index.isdigit() else 0,
                sysfs_name=system.read_text(f"{base}/name"), device=device, usb_dir=usb_dir,
                vendor_id=usb_id("idVendor"), product_id=usb_id("idProduct"), texts=(None,) * 3, serial=None,
                descriptors=usb_dir and system.read_bytes(f"{usb_dir}/descriptors") or b"", unit_serial=None, model=None, no_names=False, port_text=None, no_place=None, usb_unit=None)
    if usb_dir is not None:
        node["usb_unit"] = f"{usb_dir}#{usb('devnum')}#{node['index']}"  # each plug-in gives a new `devnum`
        place, node["no_place"] = _usb_place(system, device)
        model = ":".join("none" if usb_id is None else f"{usb_id:04x}" for usb_id in (node["vendor_id"], node["product_id"]))
        node["port_text"] = f"v4l2:port:{model}:{_with_index(node, place or os.path.basename(device))}"
    return node


def _usb_place(system, device: str) -> tuple[str | None, str | None]:
    """(the place of the interface folder `device`, None), or (None, why it is not known) (A-2). The place is the path of
    the controller with no PCI bus number, the kind of the root hub, the port chain and the interface. It has no number
    that the start order of the controllers gives."""
    root = f"{system.sys_root}/devices/"
    found = USB_PATH.fullmatch(device.removeprefix(root)) if device.startswith(root) else None
    if found is None:
        return None, "unknown folder"
    try:
        speed = float(system.read_text(f"{root}{found['controller']}/usb{found['bus']}/speed") or "")
    except ValueError:
        return None, "no speed of the root hub"
    folders = (PCI_ADDRESS.fullmatch(folder) or folder for folder in found["controller"].split("/"))
    controller = "/".join(folder if isinstance(folder, str) else folder["place"] for folder in folders)
    return f"{controller}/{'usb3' if speed >= 5000 else 'usb2'}/{found['chain']}:{found['interface']}", None


def _with_index(node: dict, text: str) -> str:
    """A node with an `index` above 0 adds its `index`: each node of one device has the same interface folder."""
    return f"{text}:{node['index']}" if node["index"] else text


def _interface(node: dict) -> str:
    """The name of the interface folder, for example `3-1.4:1.0` (bus, port chain, configuration, interface)."""
    return _with_index(node, os.path.basename(node["device"]) if node["device"] else node["name"])


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _tail(node: dict) -> str:
    """The configuration and the interface, and an `index` above 0: `1.0`, `1.0:2`."""
    return _interface(node).split(":", 1)[-1]


def _serial_input(node: dict) -> str | None:
    if node["unit_serial"] is None or node["vendor_id"] is None or node["product_id"] is None:
        return None
    return f"v4l2:serial:{node['vendor_id']:04x}:{node['product_id']:04x}:{node['unit_serial']}:{_tail(node)}"


def _model_input(node: dict) -> str | None:
    """The model text (A-2), or None. It holds nothing that depends on the port or the bus."""
    if node["model"] is None or node["serial"] is None and not MODEL_WITHOUT_SERIAL:
        return None
    return f"v4l2:model:{node['vendor_id']:04x}:{node['product_id']:04x}:{node['model']}:{_tail(node)}"


def _read_model(node: dict) -> None:
    """`node["model"]`: the hash of what the camera says about itself. It stays None with no USB IDs, with no descriptors,
    and with a name that the kernel could not read at the plug-in (`node["no_names"]`)."""
    raw, (serial, *names) = node["descriptors"], node["texts"]
    controls = _control_descriptors(raw, _tail(node).split(":")[0].rpartition(".")[2])
    if not controls or node["vendor_id"] is None or node["product_id"] is None:
        return
    names.append(serial)
    if any(number and name is None for number, name in zip(raw[14:17], names)):  # iManufacturer, iProduct, iSerialNumber
        node["no_names"] = True
        return
    node["model"] = _hash(json.dumps([raw[12:14].hex(), *names, controls]))  # 12: bcdDevice


def _control_descriptors(raw: bytes, interface: str) -> list[str]:
    """The terminals and the units of the VideoControl interface `interface` in the `descriptors` of sysfs: what the camera
    can do. Not its header: it has the length and the list of the streaming interfaces, which can follow the modes."""
    out, at, inside = [], 18, False
    while at + 2 < len(raw) and raw[at] >= 2:
        one = raw[at:at + raw[at]]
        if one[1] == 0x04:  # an interface: its number, its alternate setting, its class and its subclass
            inside = len(one) >= 9 and str(one[2]) == interface and one[5:7] == b"\x0e\x01"
        elif one[1] == 0x24 and inside and one[2:3] != b"\x01":
            out.append(one.hex())
        at += raw[at]
    return out


def _port_input(node: dict) -> str:
    """The port text. A node that is not on USB has none (4.7.1): its input is its device or its name."""
    return node["port_text"] or f"v4l2:port:{_interface(node)}"


@dataclass(frozen=True)
class _Identity:
    text: str  # the input of the `camera_id` hash
    source: str  # "serial", "model" or "id-path"
    equal: tuple = ()  # the hashes of the texts that another camera of this scan has too


def _identities(nodes: list, shared=frozenset(), pins: dict | None = None) -> dict:
    """node name -> its `_Identity` (A-2): the first of the serial text, the model text and the port text that is there,
    that no other camera of this scan has, and that is not in `shared` (the hashes of the memory of equal cameras).
    `pins`: `usb_unit` -> the `camera_id` that this camera keeps, when one of its texts gives it."""
    texts, equal = {node["name"]: [] for node in nodes}, {node["name"]: [] for node in nodes}
    left = nodes
    for source, text_of in (("serial", _serial_input), ("model", _model_input)):
        found = {node["name"]: text_of(node) for node in left}
        every = list(found.values())
        for name, text in found.items():
            if text is None:
                continue
            twice = every.count(text) > 1
            if twice:
                equal[name].append(_hash(text))
            texts[name].append((source, text, not twice and _hash(text) not in shared))
        left = [node for node in left if not any(own for _, _, own in texts[node["name"]])]
    out = {}
    for node in nodes:
        name, pin = node["name"], (pins or {}).get(node["usb_unit"])
        every = [*texts[name], ("id-path", _port_input(node), True)]
        kept = [item for item in every if camera_id_of(item[1]) == pin] if pin else []
        source, text, _ = (kept or [item for item in every if item[2]])[0]
        out[name] = _Identity(text, source, tuple(equal[name]))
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
    id_input: str = Field(default="", exclude=True, repr=False)  # it can hold a serial number
    usb_dir: str = Field(default="", exclude=True)  # the sysfs folder of the USB device: its bus and its port
    usb_unit: str | None = Field(default=None, exclude=True)  # 4.3.1 step 9: the hold of a camera whose ID changes
    equal: tuple = Field(default=(), exclude=True, repr=False)  # A-2: for the memory of equal cameras
    # 4.3.1 step 10: the next scan does not read them again. They hold a serial number: not sent and not in `repr`
    usb_texts: tuple | None = Field(default=None, exclude=True, repr=False)
    # 4.7.1: the input of the restore key; None: not on USB. It holds a serial number: it is not sent and not in `repr`
    restore_text: str | None = Field(default=None, exclude=True, repr=False)

    @computed_field
    @property
    def camera_id(self) -> str:
        return camera_id_of(self.id_input)


def real_system():
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    return V4L2System()


def _detect_in_child(hold, factory, probe, shared, pins, texts, sender) -> None:
    """The detection child: each call bounded; after a hang, report and end hard (4.3.1, [W 7.1])."""
    try:
        sender.send(("alive", None))
        system = factory()

        def call(what, function, camera=None):
            sender.send(("alive", camera))  # [W 7.6 item 16]: a hang from here on is the hang of this camera
            result = capture_bounded.call("detection", what, function, limit_s=CALL_LIMIT_S)
            sender.send(("alive", None))  # not after a failure: the main process reads the camera of the hang
            return result
        sender.send(("ok", scan(system, hold, call, probe, shared, pins, texts)))
    except CaptureFailure as failure:
        sender.send(("failed", failure))
        if failure.hung:
            os._exit(1)
    except Exception as error:  # noqa: BLE001 - the main process gets each failure as a message
        sender.send(("failed", error if isinstance(error, ValueError)
                     else CaptureFailure("detection", f"{type(error).__name__}: {error}")))


def _hung_camera(failure, camera):
    """[W 7.6 item 16]: a child that hung or ended during a call on a node names that camera in `hung_camera_id`, and in
    `hung_usb_unit` (4.3.1 step 9), with its texts in `hung_usb_texts`. The manager then holds it, and the next detection does not open it."""
    if camera and (getattr(failure, "hung", False) or getattr(failure, "code", None) in ("hung", "process-ended")):
        failure.hung_camera_id, failure.hung_usb_unit, failure.hung_usb_texts = camera
    return failure


def detect_v4l2_cameras(*, modes: bool = True, known: dict | None = None, hold=frozenset(), factory=None,
                        shared=frozenset(), pins: dict | None = None, texts: dict | None = None) -> list[V4L2DeviceInfo]:
    """4.3.1: the V4L2 cameras, from a scan in a short-lived `spawn` child. With `modes` False the scan opens no node
    (`modes_read` False). A camera of `hold` (its `camera_id` or its `usb_unit`) is not opened. `known` (the last detection
    result, by `camera_id`): a camera of it that this scan did not open keeps its row with its modes; with `known`, a
    camera with no modes after the detection has `needs_detect` [W 7.6 items 6, 13, 14]. `factory` makes the system in the
    child (default: `real_system`; a test gives a function of a module that makes a fake). Raises `CaptureFailure` (stage
    `detection`) after a hang, with the camera of the hang in `hung_camera_id`, or on a system that native capture refuses, and
    `ValueError` when two cameras have one `camera_id`. `shared` and `pins`: see `_identities`; `texts`: see `_read_texts`."""
    progress = {}
    try:
        kind, found = capture_bounded.in_child("detection", "the detection process", _detect_in_child,
                                               (frozenset(hold), factory or real_system, modes, frozenset(shared),
                                                dict(pins or {}), dict(texts or {})), limit_s=STEP_LIMIT_S,
                                               name="skellycam detection", times=progress)
    except CaptureFailure as failure:
        raise _hung_camera(failure, progress.get("alive")) from None
    if kind == "failed":
        raise _hung_camera(found, progress.get("alive"))
    cameras = []
    for index, camera in enumerate(found.cameras):
        last = (known or {}).get(camera.camera_id)
        if camera.native is None and modes and last is not None and last.modes_read and _same_camera(last, camera):
            # not opened: the row of the last detection
            cameras.append(last.model_copy(update={
                "index": index, "restore_text": camera.restore_text, "usb_unit": camera.usb_unit,
                "equal": camera.equal, "usb_texts": camera.usb_texts}))
            continue
        info = device_info(index, camera)
        info.needs_detect = known is not None and modes and camera.native is None
        cameras.append(info)
    return cameras


def _same_camera(last, camera: FoundCamera) -> bool:
    """A row of the last detection is of this camera: the same node, the same model and the same USB port. A camera with
    a serial has the same `camera_id` on another port, and it can have another USB speed and thus other modes there."""
    return (last.path == camera.path and (last.vendor_id, last.product_id) == (camera.vendor_id, camera.product_id)
            and getattr(last, "usb_dir", None) == (camera.usb_dir or ""))


def device_info(index: int, camera: FoundCamera) -> V4L2DeviceInfo:
    """The `CameraDeviceInfo` of a found camera (4.2 item 8)."""
    native = list(camera.native or [])
    return V4L2DeviceInfo(
        index=index, name=camera.name, vendor_id=camera.vendor_id, product_id=camera.product_id, path=camera.path,
        supported_modes=supported_modes(native), capture_modes=capture_modes(native), virtual=camera.virtual,
        modes_read=camera.native is not None, id_source=camera.id_source, has_serial=camera.has_serial,
        id_input=camera.id_input, usb_dir=camera.usb_dir or "", usb_unit=camera.usb_unit, equal=camera.equal,
        usb_texts=camera.usb_texts,
        restore_text=camera.restore_text)

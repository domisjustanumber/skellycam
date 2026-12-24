"""The USB controllers of the PC with their hubs, devices and free ports (Windows and Linux; an empty list on each
other system).

On Windows it reads the device information of Windows and the port state that each hub reports. On Linux it reads
sysfs only: it needs no root, and it sends no request to a hub or to a camera. It opens no camera.

One physical USB 3 socket is two ports: a USB 2 port and its companion, a USB 3 port. The two can be on two controllers
(a USB-C socket on a Thunderbolt controller): a USB 2 camera in that socket then uses another controller than a USB 3
camera. So a socket is free only when its two ports are free, and it shows on each controller that it leads to.
"""
import ctypes
import logging
import os
import platform
import re
import struct
import uuid
from ctypes import wintypes
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from pydantic import BaseModel

from skellycam.core.camera.capture.bounded import read_each
from skellycam.core.device_detection.usb_bandwidth import UsbReservation, device_reservation, port_limit
from skellycam.core.device_detection.usb_connection import (
    BUS_REPORTED_DEVICE_DESC, CM_DRP_ADDRESS, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX,
    IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2, OPERATING_AT_SUPERSPEED_OR_HIGHER, USB_HUB_INTERFACE,
    WINDOWS_DEVICE_PATH)

logger = logging.getLogger(__name__)

IOCTL_USB_GET_NODE_INFORMATION = 0x220408
IOCTL_USB_GET_PORT_CONNECTOR_PROPERTIES = 0x220458
USB_CLASS = "{36fc9e60-c465-11cf-8056-444553540000}"  # GUID_DEVCLASS_USB: controllers and hubs
CM_GETIDLIST_FILTER_PRESENT_CLASS = 0x100 | 0x200
CM_DRP_DEVICEDESC, CM_DRP_COMPATIBLEIDS, CM_DRP_FRIENDLYNAME, CM_DRP_BUSNUMBER = 0x01, 0x03, 0x0D, 0x16
VIDEO_CLASS = "USB\\CLASS_0E"  # the compatible ID of each interface of a USB camera
# The compatible IDs of a hub: Windows gives an external hub its own IDs, not the class of the device
HUB_IDS = ("USB\\USB20_HUB", "USB\\USB30_HUB", "USB\\CLASS_09")
PORT_IS_USER_CONNECTABLE = 0x1
USB_200, USB_300 = 0x2, 0x4  # USB_PROTOCOLS
NO_DEVICE, DEVICE_CONNECTED = 0, 1  # USB_CONNECTION_STATUS; each higher value is a device that failed
NAMES_LIMIT_S = 2.0  # Linux: the names of all devices together
DEPTH_LIMIT = 8  # USB allows five hubs in a row


class UsbController(BaseModel):
    number: int  # from 1, in the PCI order; each controller counts, so a camera that moves changes no other number
    name: str
    port: int  # the port of the PC that the camera is on, also through hubs: the cameras on one port share its bandwidth


class UsbBandwidth(BaseModel):
    """The reserved bandwidth of a camera, or of all cameras behind a hub on a PC port, in bit/s."""
    reserved_bps: int  # now; 0 while no camera streams
    largest_bps: int  # the most that the cameras can ask for
    limit_bps: int | None  # of the PC port that this device is on, about; None for a device behind a hub


class UsbNode(BaseModel):
    kind: str  # "controller", "hub", "device" or "free"
    name: str | None = None
    number: int | None = None  # a controller: `UsbController.number`
    link: str | None = None  # "USB 1", "USB 2", "USB 3"; free ports also "USB 2/3": the cameras that they take
    camera: bool = False
    camera_id: str | None = None  # None for a camera that no detection has seen yet
    problem: bool = False  # Windows sees the device, but cannot read it
    count: int | None = None  # free ports
    bandwidth: UsbBandwidth | None = None  # Linux: a camera or a hub on a PC port; None when a value is not known
    children: list["UsbNode"] = []


@dataclass
class Port:
    number: int
    status: int
    speed: int
    protocols: int
    superspeed: bool
    user: bool  # a socket that the user can reach, as the firmware of the PC tells it
    companion: int  # the port number of the other half of the socket; 0 for none
    companion_hub: str  # the link of the hub of the companion, in lower case; "" for this hub


@dataclass
class Device:
    instance: str  # lower case
    name: str
    port: int
    ports: list[Port] | None  # None: not a hub; empty: the ports are not read
    camera: bool = False
    instances: list[str] = field(default_factory=list)  # the device and its interfaces: one is in the link of a camera
    children: list["Device"] = field(default_factory=list)
    reservation: UsbReservation | None = None  # a camera on Linux
    limit_bps: int | None = None  # a device on a PC port on Linux: the bandwidth that the cameras in it can reserve


def usb_controllers(read_ports: bool = True) -> list[Device]:
    """Each USB controller, with its root hubs as children. It never raises: an error gives an empty list.

    With `read_ports` False it sends no request to a hub, and `Device.ports` of a hub is an empty list. Detection uses
    this form: it holds the lock that each open of a camera needs, and a request to a hub has no time limit."""
    system = platform.system()
    if system not in ("Windows", "Linux"):
        return []
    try:
        return _windows_controllers(read_ports) if system == "Windows" else _linux_controllers(read_ports)
    except Exception as error:  # a missing fact must not break detection
        logger.warning(f"The USB connections cannot be read: {type(error).__name__}: {error}")
        return []


def camera_instance(path: str | None) -> str | None:
    """The device instance of a USB camera, as `Device.instances` holds it: from its Windows link, or from sysfs for
    a Linux video node."""
    match = WINDOWS_DEVICE_PATH.match(path or "")
    return match.group("instance").replace("#", "\\").lower() if match else _linux_camera_instance(path)


def controllers_of(paths: dict[str, str | None]) -> dict[str, UsbController]:
    """`{camera_id: controller}` of the cameras of `{camera_id: path}`; a camera that is on none is left out."""
    if not any(camera_instance(path) for path in paths.values()):
        return {}
    found: dict[str, UsbController] = {}

    def walk(device: Device, controller: UsbController) -> None:
        for instance in device.instances:
            found[instance] = controller
        for child in device.children:
            walk(child, controller)

    for number, device in enumerate(usb_controllers(read_ports=False), start=1):
        for child in (child for root in device.children for child in root.children):
            walk(child, UsbController(number=number, name=device.name, port=child.port))
    places = {camera_id: found.get(camera_instance(path) or "") for camera_id, path in paths.items()}
    return {camera_id: controller for camera_id, controller in places.items() if controller is not None}


def _cameras(device: Device) -> list[Device]:
    return [device] if device.camera else [camera for child in device.children for camera in _cameras(child)]


def _bandwidth(device: Device) -> UsbBandwidth | None:
    """None for a box with no figure. A hub with a camera that cannot be read has none: its sum would be too small."""
    if not device.camera and (device.ports is None or device.limit_bps is None):
        return None
    reservations = [camera.reservation for camera in _cameras(device)]
    if None in reservations:
        return None
    return UsbBandwidth(reserved_bps=sum(r.now for r in reservations), largest_bps=sum(r.largest for r in reservations),
                        limit_bps=device.limit_bps)


def usb_tree(controllers: list[Device], paths: dict[str, str | None]) -> list[UsbNode]:
    """The boxes of the USB pop-up. `paths` is `{camera_id: path}` of the last detection."""
    ids = {camera_instance(path): camera_id for camera_id, path in paths.items() if camera_instance(path)}
    hubs: dict[str, Device] = {}

    def collect(device: Device) -> None:
        if device.ports is not None:
            hubs[device.instance.replace("\\", "#")] = device
        for child in device.children:
            collect(child)

    def companion(hub: Device, port: Port) -> tuple[Device, Port] | None:
        other = hub if not port.companion_hub else next(
            (device for link, device in hubs.items() if link in port.companion_hub), None)
        found = next((p for p in (other.ports or []) if p.number == port.companion), None) if other else None
        return (other, found) if found else None

    def free_ports(hub: Device) -> list[UsbNode]:
        counts: dict[str, int] = {}
        for port in hub.ports or []:
            other = companion(hub, port) if port.companion else None
            if not port.user or port.status != NO_DEVICE or (other and other[1].status != NO_DEVICE):
                continue
            here = other is not None and other[0] is hub
            if here and port.protocols & USB_300:
                continue  # its USB 2 half counts the socket
            link = "USB 2/3" if here else "USB 3" if port.protocols & USB_300 else "USB 2"
            counts[link] = counts.get(link, 0) + 1
        return [UsbNode(kind="free", link=link, count=counts[link]) for link in sorted(counts, reverse=True)]

    def node(device: Device, port: Port | None) -> UsbNode:
        if device.ports is not None:
            link = "USB 3" if any(p.protocols & USB_300 for p in device.ports) else "USB 2"
            return UsbNode(kind="hub", name=device.name, link=link, bandwidth=_bandwidth(device), children=below(device))
        link = None if port is None else "USB 3" if port.superspeed else {0: "USB 1", 1: "USB 1", 2: "USB 2"}.get(port.speed, "USB 3")
        problem = port is not None and port.status not in (NO_DEVICE, DEVICE_CONNECTED)
        return UsbNode(kind="device", name=device.name, link=None if problem else link, camera=device.camera, problem=problem,
                       bandwidth=_bandwidth(device),
                       camera_id=next((ids[i] for i in device.instances if i in ids), None))

    def below(hub: Device) -> list[UsbNode]:
        ports = {port.number: port for port in hub.ports or []}
        return [node(child, ports.get(child.port)) for child in sorted(hub.children, key=lambda c: c.port)] + free_ports(hub)

    for controller in controllers:
        collect(controller)
    return [UsbNode(kind="controller", number=number, name=controller.name,
                    children=[box for root in controller.children for box in below(root)])
            for number, controller in enumerate(controllers, start=1)]


# ----- Windows -----

class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


class _DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", ctypes.c_ulong)]


def _guid(text: str) -> _GUID:
    return _GUID((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


def _windows_controllers(read_ports: bool = True) -> list[Device]:
    cfgmgr = ctypes.WinDLL("cfgmgr32")
    size = wintypes.ULONG()
    if cfgmgr.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), USB_CLASS, CM_GETIDLIST_FILTER_PRESENT_CLASS) != 0:
        raise OSError("CM_Get_Device_ID_List_SizeW failed")
    buffer = ctypes.create_unicode_buffer(size.value)
    if cfgmgr.CM_Get_Device_ID_ListW(USB_CLASS, buffer, size.value, CM_GETIDLIST_FILTER_PRESENT_CLASS) != 0:
        raise OSError("CM_Get_Device_ID_ListW failed")
    found = []
    for instance in buffer[:size.value].split("\0"):
        if not instance or instance.upper().startswith("USB\\"):
            continue  # a hub or a device
        node = wintypes.DWORD()
        if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(node), instance, 0) != 0:
            continue
        roots = [child for child in _children(cfgmgr, node)
                 if _instance(cfgmgr, child).upper().startswith("USB\\ROOT_HUB")]
        if roots:
            place = (_number(cfgmgr, node, CM_DRP_BUSNUMBER), _number(cfgmgr, node, CM_DRP_ADDRESS), instance)
            name = _text(cfgmgr, node, CM_DRP_FRIENDLYNAME) or _text(cfgmgr, node, CM_DRP_DEVICEDESC) or "USB"
            found.append((place, Device(instance=instance.lower(), name=name.split(" - ")[0], port=0, ports=None,
                                        children=[_windows_device(cfgmgr, root, read_ports) for root in roots])))
    return [device for _, device in sorted(found, key=lambda item: item[0])]


def _windows_device(cfgmgr, node, read_ports: bool, depth: int = 0) -> Device:
    instance = _instance(cfgmgr, node)
    kinds = (_text(cfgmgr, node, CM_DRP_COMPATIBLEIDS, every=True) or "").upper()
    is_hub = depth == 0 or any(kind in kinds for kind in HUB_IDS)
    ports = None if not is_hub else (_hub_ports(instance) or []) if read_ports else []
    children = list(_children(cfgmgr, node))
    name = (_product(cfgmgr, node) or _text(cfgmgr, node, CM_DRP_FRIENDLYNAME) or _text(cfgmgr, node, CM_DRP_DEVICEDESC)
            or instance.split("\\")[1])
    device = Device(instance=instance.lower(), name=name, port=_number(cfgmgr, node, CM_DRP_ADDRESS), ports=ports)
    if ports is None:  # its children are its interfaces and their drivers, not USB devices
        device.camera = any(VIDEO_CLASS in (_text(cfgmgr, n, CM_DRP_COMPATIBLEIDS, every=True) or "").upper()
                            for n in (node, *children))
        device.instances = [device.instance, *(_instance(cfgmgr, child).lower() for child in children)]
    elif depth < DEPTH_LIMIT:
        device.children = [_windows_device(cfgmgr, child, read_ports, depth + 1) for child in children]
    return device


def _children(cfgmgr, node):
    child = wintypes.DWORD()
    code = cfgmgr.CM_Get_Child(ctypes.byref(child), node, 0)
    while code == 0:
        yield child
        following = wintypes.DWORD()
        code = cfgmgr.CM_Get_Sibling(ctypes.byref(following), child, 0)
        child = following


def _instance(cfgmgr, node) -> str:
    buffer = ctypes.create_unicode_buffer(512)
    if cfgmgr.CM_Get_Device_IDW(node, buffer, len(buffer), 0) != 0:
        raise OSError("CM_Get_Device_IDW failed")
    return buffer.value


def _property(cfgmgr, node, code: int) -> bytes | None:
    buffer, size = ctypes.create_string_buffer(4096), wintypes.ULONG(4096)
    if cfgmgr.CM_Get_DevNode_Registry_PropertyW(node, code, None, buffer, ctypes.byref(size), 0) != 0:
        return None
    return buffer.raw[:size.value]


def _text(cfgmgr, node, code: int, every: bool = False) -> str | None:
    """The text of a property; with `every`, all the texts of a list in one."""
    value = _property(cfgmgr, node, code)
    if value is None:
        return None
    text = value.decode("utf-16-le", "replace")
    return text.replace("\0", " ") if every else text.split("\0")[0]


def _number(cfgmgr, node, code: int) -> int:
    value = _property(cfgmgr, node, code)
    return struct.unpack("<I", value)[0] if value is not None and len(value) == 4 else 0


def _product(cfgmgr, node) -> str | None:
    """The product text in the firmware of the device: Windows names most devices only "USB Composite Device"."""
    fmtid, pid = BUS_REPORTED_DEVICE_DESC
    key = _DEVPROPKEY(_guid(fmtid), pid)
    kind, buffer = wintypes.ULONG(), ctypes.create_unicode_buffer(512)
    size = wintypes.ULONG(ctypes.sizeof(buffer))
    if cfgmgr.CM_Get_DevNode_PropertyW(node, ctypes.byref(key), ctypes.byref(kind), buffer, ctypes.byref(size), 0) != 0:
        return None
    return buffer.value.strip() or None


def _hub_ports(instance: str) -> list[Port] | None:
    """The ports of a hub with their state, or None when the device is not a hub."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    path = "\\\\?\\" + instance.replace("\\", "#") + "#" + USB_HUB_INTERFACE
    hub = kernel32.CreateFileW(path, 0x40000000, 0x2, None, 3, 0, None)  # as _windows_usb_link
    if hub == wintypes.HANDLE(-1).value:
        return None

    def ask(code: int, payload: bytes, size: int) -> bytes | None:
        buffer, returned = ctypes.create_string_buffer(payload, size), wintypes.DWORD()
        if not kernel32.DeviceIoControl(hub, code, buffer, size, buffer, size, ctypes.byref(returned), None):
            return None
        return buffer.raw

    try:
        node = ask(IOCTL_USB_GET_NODE_INFORMATION, b"", 256)
        if node is None:
            return None
        ports = []
        for number in range(1, node[6] + 1):
            info = ask(IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, struct.pack("<I", number), 1024)
            speed = ask(IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2, struct.pack("<IIII", number, 16, 0x7, 0), 16)
            socket = ask(IOCTL_USB_GET_PORT_CONNECTOR_PROPERTIES, struct.pack("<II", number, 1024), 1024)
            if info is None or speed is None:
                continue
            protocols, flags = struct.unpack_from("<II", speed, 8)
            properties, _, companion = struct.unpack_from("<IHH", socket, 8) if socket else (0, 0, 0)
            ports.append(Port(number=number, status=struct.unpack_from("<I", info, 31)[0], speed=info[23],
                              protocols=protocols, superspeed=bool(flags & OPERATING_AT_SUPERSPEED_OR_HIGHER),
                              user=bool(properties & PORT_IS_USER_CONNECTABLE), companion=companion,
                              companion_hub=socket[16:].decode("utf-16-le", "replace").split("\0")[0].lower() if socket else ""))
        return ports
    finally:
        kernel32.CloseHandle(hub)


# ----- Linux -----

SYSFS = Path("/sys")  # a test gives its own tree
PCI_NAMES = (Path("/usr/share/hwdata/pci.ids"), Path("/usr/share/misc/pci.ids"))
LINUX_VIDEO_NODE = re.compile(r"^/dev/(video\d+)$")
LINUX_PORT = re.compile(r"^(?P<hub>.+)-port(?P<number>\d+)$")
NOT_FOR_THE_USER = ("hardwired", "not used")  # `connect_type` of a port that has no socket for the user


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None


def _linux_instance(name: str) -> str:
    """The instance of a sysfs device. The `/` at its end makes `1-4/` no part of `1-4.1/`: `usb_tree` finds the hub
    of a companion port by a part of its link."""
    return name.lower() + "/"


def _linux_camera_folder(path: str | None) -> Path | None:
    """The sysfs folder of the USB device of the video node `/dev/videoN`. It opens no node."""
    match = LINUX_VIDEO_NODE.match(path or "")
    if not match:
        return None
    try:
        device = (SYSFS / "class" / "video4linux" / match.group(1) / "device").resolve().parent
    except OSError:
        return None
    return device if (device / "idVendor").exists() else None


def _linux_camera_instance(path: str | None) -> str | None:
    device = _linux_camera_folder(path)
    return _linux_instance(device.name) if device else None


def camera_reservation(path: str | None) -> UsbReservation | None:
    """The reserved bandwidth of the camera of the video node `/dev/videoN`. It opens no node. None: not known."""
    device = _linux_camera_folder(path)
    return device_reservation(device) if device else None


def _link_rate(device: Path) -> float | None:
    """The sysfs `speed` of a device, in Mbit/s."""
    try:
        return float(_read(device / "speed") or "")
    except ValueError:
        return None


def _speed_code(device: Path) -> tuple[int, bool]:
    """(the speed code of `Port.speed`, SuperSpeed or faster) of a device."""
    rate = _link_rate(device)
    if rate is None:
        return 2, False
    return (0 if rate < 12 else 1 if rate < 480 else 2 if rate < 5000 else 3), rate >= 5000


def _pci_name(controller: Path) -> str:
    """The name of a controller from the PCI ID list of the system, or its PCI IDs, or the name of its folder."""
    vendor, device = ((_read(controller / name) or "").removeprefix("0x").lower() for name in ("vendor", "device"))
    if not vendor or not device:
        return f"USB controller {controller.name}"
    for source in PCI_NAMES:
        try:
            lines = source.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        maker = None
        for line in lines:
            if line.startswith(vendor + "  "):
                maker = line[len(vendor):].strip()
            elif maker is not None and line.startswith("\t" + device + "  "):
                return f"{maker} {line.strip()[len(device):].strip()}"
            elif maker is not None and line[:1] not in ("\t", "#", ""):
                break  # the next vendor: this device has no name in the list
    return f"USB controller {vendor}:{device}"


def _linux_controllers(read_ports: bool = True) -> list[Device]:
    """Each USB controller from sysfs, with one root hub that holds the ports of each root hub of the controller.

    Linux gives an xHCI controller two root hubs: one for its USB 2 ports and one for its USB 3 ports. The ports get
    one number space here, the USB 2 ports first, as Windows numbers them. Thus the two halves of one socket are on one
    hub, and the socket counts one time. A read of sysfs sends no request to a hub or to a camera."""
    roots: dict[Path, list[Path]] = {}
    for link in sorted((SYSFS / "bus" / "usb" / "devices").glob("usb[0-9]*"), key=lambda item: int(item.name[3:])):
        real = link.resolve()
        roots.setdefault(real.parent, []).append(real)
    offsets, home = {}, {}
    for controller in sorted(roots, key=lambda item: item.name):
        count = 0
        for root in sorted(roots[controller], key=lambda item: _speed_code(item)[0]):
            offsets[root.name], home[root.name] = count, controller.name
            count += int(_read(root / "maxchild") or 0)
    names = _linux_names() if read_ports else {}  # the detection needs no name of a device
    controllers = []
    for controller in sorted(roots, key=lambda item: item.name):
        ports, children = [], []
        for root in sorted(roots[controller], key=lambda item: offsets[item.name]):
            hub = _linux_device(root, 0, offsets, home, names, read_ports)
            ports += hub.ports or []
            children += hub.children
        root_hub = Device(instance=_linux_instance(f"{controller.name} root"), name="Root hub", port=0,
                          ports=ports if read_ports else [], children=children)
        controllers.append(Device(instance=_linux_instance(controller.name), name=_pci_name(controller), port=0,
                                  ports=None, children=[root_hub]))
    return controllers


def _linux_names() -> dict[Path, str]:
    """The name of each device but the root hubs. A read of a name waits for the lock of its device, so one stuck device
    costs only its own name (unix-capture.md 4.3.1 step 10)."""
    folders = [link.resolve() for link in (SYSFS / "bus" / "usb" / "devices").glob("[0-9]*") if ":" not in link.name]
    found = read_each({folder: partial(_linux_name, folder) for folder in folders}, NAMES_LIMIT_S)
    return {folder: name for folder, name in found.items() if name}


def _linux_name(folder: Path) -> str | None:
    return _read(folder / "product") or _read(folder / "manufacturer")


def _linux_device(real: Path, port: int, offsets: dict[str, int], home: dict[str, str], names: dict[Path, str],
                  read_ports: bool, depth: int = 0) -> Device:
    name = real.name
    root = name in offsets
    offset = offsets.get(name, 0)
    interfaces = [item for item in real.glob(f"{'[0-9]*' if root else name}:*") if item.is_dir()]
    label = names.get(real) or (
        f"USB device {_read(real / 'idVendor') or '?'}:{_read(real / 'idProduct') or '?'}")
    # the detection needs no bandwidth, and it must stay short (`read_ports` False)
    limit_bps = port_limit(_link_rate(real)) if read_ports and depth == 1 else None
    if _read(real / "bDeviceClass") != "09" or depth >= DEPTH_LIMIT:
        camera = any(_read(item / "bInterfaceClass") == "0e" for item in interfaces)
        return Device(instance=_linux_instance(name), name=label, port=port, ports=None, instances=[_linux_instance(name)],
                      camera=camera, limit_bps=limit_bps,
                      reservation=device_reservation(real) if camera and read_ports else None)
    prefix = f"{name[3:]}-" if root else f"{name}."
    below = {int(item.name[len(prefix):]): item for item in real.iterdir()
             if item.name.startswith(prefix) and item.name[len(prefix):].isdigit() and item.is_dir()}
    children = [_linux_device(below[number], number + offset, offsets, home, names, read_ports, depth + 1)
                for number in sorted(below)]
    ports = []
    superspeed_hub = _speed_code(real)[1]
    for number in range(1, int(_read(real / "maxchild") or 0) + 1 if read_ports else 1):
        folder = next((item / f"{name}-port{number}" for item in interfaces if (item / f"{name}-port{number}").is_dir()),
                      None)
        speed, superspeed = _speed_code(below[number]) if number in below else (2, False)
        companion, companion_hub = 0, ""
        peer = LINUX_PORT.match(os.path.basename(os.readlink(folder / "peer"))) if folder and (
            folder / "peer").is_symlink() else None
        if peer:
            other = peer.group("hub")
            companion = int(peer.group("number")) + offsets.get(other, 0)
            # the root hubs of one controller are one hub here; a root hub of another controller is the root hub of
            # that controller; each other hub has its own link
            companion_hub = ("" if root and home.get(other) == home[name] else
                             _linux_instance(f"{home[other]} root") if other in home else _linux_instance(other))
        ports.append(Port(number=number + offset, status=DEVICE_CONNECTED if number in below else NO_DEVICE, speed=speed,
                          protocols=USB_300 if superspeed_hub else USB_200, superspeed=superspeed,
                          user=(_read(folder / "connect_type") if folder else None) not in NOT_FOR_THE_USER,
                          companion=companion, companion_hub=companion_hub))
    return Device(instance=_linux_instance(name), name=label, port=port, ports=ports, children=children,
                  instances=[_linux_instance(name)], limit_bps=limit_bps)

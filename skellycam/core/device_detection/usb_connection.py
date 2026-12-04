"""The USB link of a camera: "USB 3", "USB 2", "USB 1" or "unknown".

Reported as a fact for the camera list and error messages; it says nothing about which settings
will work. Returns "unknown" whenever the link cannot be determined, so camera detection never
fails because of it.

- Windows: the camera's DirectShow device path leads (Configuration Manager) to the USB device and
  the hub port it is attached to; the hub reports whether that port operates at SuperSpeed
  [@windowsUsbConnectionFlags] [@windowsCfgmgrDeviceAddress].
- Linux: the video4linux device's USB device reports its speed in sysfs [@linuxSysfsUsbSpeed].
- macOS: the AVFoundation unique ID of a USB camera begins with its USB location ID, and the
  IOUSBHostDevice with that location ID reports its connection speed [@macosIOUSBHostSpeed].
  Not yet verified on Mac hardware.

`usb_product_text` gives the product string in the firmware of the USB camera (iProduct), read with no open of
the camera, or None (specs/certify.md 9.4 rule 4): Windows `DEVPKEY_Device_BusReportedDeviceDesc` of the USB
device, Linux the sysfs file `product` of the USB device, macOS `USB Product Name` of the `IOUSBHostDevice`.
"""
import logging
import platform
import plistlib
import re
import struct
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

USB_HUB_INTERFACE = "{f18a0e88-c30c-11d0-8815-00a0c906bed8}"  # GUID_DEVINTERFACE_USB_HUB
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX = 0x220448
IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2 = 0x22045C
CM_DRP_ADDRESS = 0x1D
OPERATING_AT_SUPERSPEED_OR_HIGHER = 0x1
WINDOWS_DEVICE_PATH = re.compile(
    r"^\\\\\?\\(?P<instance>usb#vid_(?P<vid>[0-9a-f]{4})&pid_(?P<pid>[0-9a-f]{4})[^#]*#[^#]+)#\{", re.IGNORECASE)
MACOS_USB_UNIQUE_ID = re.compile(r"0x(?P<location>[0-9a-f]{8})[0-9a-f]{8}", re.IGNORECASE)


def usb_link(device_path: str | None) -> str:
    """The USB link of the camera at the detection `device_path`, or "unknown"."""
    if not device_path:
        return "unknown"
    try:
        system = platform.system()
        if system == "Windows":
            return _windows_usb_link(device_path)
        if system == "Linux":
            return _linux_usb_link(device_path)
        if system == "Darwin":
            return _macos_usb_link(device_path)
    except Exception as error:  # a missing fact must not break camera detection
        logger.debug(f"USB connection of {device_path} unknown: {type(error).__name__} - {error}")
    return "unknown"


def usb_link_from_megabits(megabits_per_second: float | int) -> str:
    """Kernel sysfs speeds: 1.5/12 (USB 1), 480 (USB 2), 5000/10000/20000 (USB 3)."""
    if megabits_per_second >= 5000:
        return "USB 3"
    return "USB 2" if megabits_per_second >= 480 else "USB 1"


def usb_link_from_iokit_speed(speed: int | None) -> str:
    """tIOUSBHostConnectionSpeed: 1 full, 2 low, 3 high, 4 super, 5 super+, 6 super+ x2."""
    if speed is None or speed <= 0:
        return "unknown"
    if speed >= 4:
        return "USB 3"
    return "USB 2" if speed == 3 else "USB 1"


def _linux_usb_link(device_path: str, sys_root: Path = Path("/sys")) -> str:
    # /sys/class/video4linux/videoN/device is the USB interface; the USB device above it has `speed`.
    device = sys_root / "class" / "video4linux" / Path(device_path).name / "device"
    if not device.exists():
        return "unknown"
    resolved = device.resolve()
    for directory in (resolved, *resolved.parents):
        speed = directory / "speed"
        if speed.is_file():
            return usb_link_from_megabits(float(speed.read_text().strip()))
        if directory == sys_root:
            break
    return "unknown"


def _macos_usb_device(device_path: str) -> dict | None:
    """The IOUSBHostDevice of the AVFoundation unique ID, or None."""
    match = MACOS_USB_UNIQUE_ID.fullmatch(device_path)
    if not match:
        return None  # not a USB camera (built-in, Continuity or virtual)
    location = int(match.group("location"), 16)
    listing = subprocess.run(["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-d", "1"],
                             capture_output=True, check=True, timeout=5).stdout
    return next((device for device in plistlib.loads(listing) if device.get("locationID") == location), None)


def _macos_usb_link(device_path: str) -> str:
    device = _macos_usb_device(device_path)
    return "unknown" if device is None else usb_link_from_iokit_speed(device.get("USBSpeed"))


def _windows_usb_link(device_path: str) -> str:
    import ctypes
    from ctypes import wintypes

    match = WINDOWS_DEVICE_PATH.match(device_path)
    if not match:
        return "unknown"  # not a USB camera (built-in PCI, network or virtual)
    vendor, product = int(match.group("vid"), 16), int(match.group("pid"), 16)
    cfgmgr = ctypes.WinDLL("cfgmgr32")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                         ctypes.c_void_p]
    invalid_handle = wintypes.HANDLE(-1).value

    def device_id(node: wintypes.DWORD) -> str:
        buffer = ctypes.create_unicode_buffer(512)
        if cfgmgr.CM_Get_Device_IDW(node, buffer, len(buffer), 0) != 0:
            raise OSError("CM_Get_Device_IDW failed")
        return buffer.value

    def ioctl(handle, code: int, payload: bytes, out_size: int) -> bytes:
        buffer = ctypes.create_string_buffer(payload, max(len(payload), out_size))
        returned = wintypes.DWORD()
        if not kernel32.DeviceIoControl(handle, code, buffer, len(payload), buffer, out_size,
                                        ctypes.byref(returned), None):
            raise OSError(ctypes.get_last_error(), f"DeviceIoControl 0x{code:X} failed")
        return buffer.raw[:returned.value]

    node = wintypes.DWORD()
    if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(node), match.group("instance").replace("#", "\\"), 0) != 0:
        return "unknown"
    for _ in range(4):  # video interface -> USB device -> hub (composite devices add one level)
        parent = wintypes.DWORD()
        if cfgmgr.CM_Get_Parent(ctypes.byref(parent), node, 0) != 0:
            return "unknown"
        hub_path = "\\\\?\\" + device_id(parent).replace("\\", "#") + "#" + USB_HUB_INTERFACE
        hub = kernel32.CreateFileW(hub_path, 0x40000000, 0x2, None, 3, 0, None)  # GENERIC_WRITE, FILE_SHARE_WRITE, OPEN_EXISTING
        if hub == invalid_handle:
            node = parent  # not a hub: keep walking up
            continue
        try:
            address, length = wintypes.DWORD(), wintypes.ULONG(4)
            if cfgmgr.CM_Get_DevNode_Registry_PropertyW(node, CM_DRP_ADDRESS, None, ctypes.byref(address),
                                                        ctypes.byref(length), 0) != 0:
                return "unknown"
            port = address.value
            info = ioctl(hub, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX, struct.pack("<I", port) + b"\0" * 600, 604)
            port_vendor, port_product = struct.unpack_from("<HH", info, 12)
            if (port_vendor, port_product) != (vendor, product):
                return "unknown"  # the address did not identify this camera's port
            flags = struct.unpack_from("<I", ioctl(hub, IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2,
                                                    struct.pack("<IIII", port, 16, 0x7, 0), 16), 12)[0]
            if flags & OPERATING_AT_SUPERSPEED_OR_HIGHER:
                return "USB 3"
            return {0: "USB 1", 1: "USB 1", 2: "USB 2", 3: "USB 3"}.get(info[23], "unknown")
        finally:
            kernel32.CloseHandle(hub)
    return "unknown"


# ----- the product string in the firmware (certify.md 9.4 rule 4) -----

DEVPROP_TYPE_STRING = 0x12
# DEVPKEY_Device_BusReportedDeviceDesc: {540b947e-8b40-45bc-a8a2-6a0b894cbda2}, 4
BUS_REPORTED_DEVICE_DESC = ("{540b947e-8b40-45bc-a8a2-6a0b894cbda2}", 4)


def usb_product_text(device_path: str | None) -> str | None:
    """The product string in the firmware of the USB camera at the detection `device_path`, or None when it cannot
    be read. It opens no camera."""
    if not device_path:
        return None
    try:
        system = platform.system()
        if system == "Windows":
            return _windows_product_text(device_path)
        if system == "Linux":
            return _linux_product_text(device_path)
        if system == "Darwin":
            return _macos_product_text(device_path)
    except Exception as error:  # a missing fact must not break certify
        logger.debug(f"USB product text unknown: {type(error).__name__}")
    return None


def _windows_product_text(device_path: str) -> str | None:
    match = WINDOWS_DEVICE_PATH.match(device_path)
    if not match:
        return None  # not a USB camera
    import ctypes
    import uuid
    from ctypes import wintypes

    class DevPropKey(ctypes.Structure):
        _fields_ = [("fmtid", ctypes.c_byte * 16), ("pid", wintypes.ULONG)]

    cfgmgr = ctypes.WinDLL("cfgmgr32")
    instance = match.group("instance")
    node = wintypes.DWORD()
    if cfgmgr.CM_Locate_DevNodeW(ctypes.byref(node), instance.replace("#", "\\"), 0) != 0:
        return None
    if "&mi_" in instance.lower():  # an interface of a composite device: the iProduct string is on its USB device
        parent = wintypes.DWORD()
        if cfgmgr.CM_Get_Parent(ctypes.byref(parent), node, 0) != 0:
            return None
        node = parent
    fmtid, pid = BUS_REPORTED_DEVICE_DESC
    key = DevPropKey((ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(fmtid).bytes_le), pid)
    kind, buffer = wintypes.ULONG(), ctypes.create_unicode_buffer(512)
    size = wintypes.ULONG(ctypes.sizeof(buffer))
    if cfgmgr.CM_Get_DevNode_PropertyW(node, ctypes.byref(key), ctypes.byref(kind), buffer, ctypes.byref(size),
                                       0) != 0 or kind.value != DEVPROP_TYPE_STRING:
        return None
    return buffer.value or None


def _linux_product_text(device_path: str, sys_root: Path = Path("/sys")) -> str | None:
    # /sys/class/video4linux/videoN/device is the USB interface; the USB device above it has `idProduct` and `product`
    device = sys_root / "class" / "video4linux" / Path(device_path).name / "device"
    if not device.exists():
        return None
    resolved = device.resolve()
    for directory in (resolved, *resolved.parents):
        if (directory / "idProduct").is_file():
            product = directory / "product"
            return (product.read_text(encoding="utf-8", errors="replace").strip() or None) if product.is_file() else None
        if directory == sys_root:
            break
    return None


def _macos_product_text(device_path: str) -> str | None:
    device = _macos_usb_device(device_path)
    return None if device is None else device.get("USB Product Name") or None

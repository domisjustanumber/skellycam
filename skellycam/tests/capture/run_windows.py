"""The Windows part of the runs on the real cameras: the functions of `INTERFACE` of `run_platform.py`, which tells what each one gives.

It uses the Media Foundation detection and source of the product, and hooks of this test around them. The product does not change. Each
call of Windows has the link to its official documentation. Nothing here ran on a Windows computer with cameras: [NV].

**What Windows does not tell.** See `NOT_MEASURED`. Also: which program uses a camera now (the open of such a camera then fails), the
reserved USB bandwidth, and more of the USB speed than its class: 5000 stands for each USB 3 speed.

**Heat.** Windows gives no temperature of the processor. It gives the thermal zones of the firmware, with the part of the full speed that
each zone still allows (https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/examples--requirements-and-diagnostics),
and the limit of the processor clock (`processor_limit`). [NV] A processor that slows itself down, with no part of Windows in it, shows in
neither one. A computer with no thermal zone has no heat stop. A zone can also be a fixed number of the firmware. So the temperature of each
NVIDIA graphics chip counts too: it is not the processor, but it is in the same case. `GRAPHICS_HOT_C` on it is a sign of too much heat, and
a chip that gives no temperature is a sign too, never a cool one.
"""

import contextlib
import ctypes
import errno
import functools
import os
import platform
import re
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from ctypes import wintypes
from functools import partial
from pathlib import Path
from types import SimpleNamespace

from skellycam.core.camera.capture.media_foundation import detect
from skellycam.core.camera.capture.media_foundation.errors import USB_INSUFFICIENT_BANDWIDTH
from skellycam.core.device_detection import usb_tree
from skellycam.core.device_detection.usb_connection import usb_link, usb_product_text
from skellycam.tests.capture.run_platform import EXCLUDED, FLAGGED, ClockRows, Refused

STEP_MODULE = "skellycam.core.camera.capture.media_foundation.source"  # P0 tries to import it
NOT_MEASURED = {"sequence_lost": "the images that the driver lost", "error_flag_frames": "the mark of the driver on a corrupt image, so most corrupt images are not seen",
                "usb_alt": "the USB reservation after the close", "ts_kind": "the kind of the time of an image",
                "heat": "the temperature of the processor"}
MEASURES = {"lost": "the gaps between the stamps", "corrupt": "the JPEG marks", "rate": "the images that came",
            "still": "with the time of a lost image", "heat": "the hottest of the thermal zones of the firmware and the graphics chip"}
HW_START_FAILED = 0xC00D3704  # MF_E_HW_MFT_FAILED_START_STREAMING of mferror.h. [NV] if Windows gives it for a refused bandwidth
SPEEDS = {"USB 1": 12.0, "USB 2": 480.0, "USB 3": 5000.0}  # the least of each class
GRAPHICS_HOT_C = 85.0  # a choice for the laptop of the user, whose thermal zone gives one fixed number. It is no value of NVIDIA
GRAPHICS_S = 10.0  # between two reads of the graphics chip: `FULL_HEAT_S` of `fast_run.py` is 60 s
LOCK_AT = 1 << 40  # a byte far behind the end of each file: the lock of Windows also stops the reads and writes of its bytes
SYSTEM_LINE = re.compile(r"usb|Kernel-Power|Processor-Power|WHEA", re.IGNORECASE)
EVENT = "{http://schemas.microsoft.com/win/2004/08/events/event}"
INSTANCE = re.compile(r"(USB\\VID_\w{4}&(?:amp;)?PID_\w{4}[^\\\s\"]*)\\[^\\\s\"]+", re.IGNORECASE)  # its last part can be a serial number


# ----- the cameras: the device lists of Windows only -----

class WindowsSystem:
    """The seam of this file: what a test with fakes replaces."""

    def cameras(self) -> list:
        """The device list of Media Foundation, from the child process of the product. It activates no camera."""
        return detect.detect_media_foundation_cameras(modes=False)

    def controllers(self) -> list:
        return usb_tree.usb_controllers(read_ports=False)  # no request goes to a hub

    def link(self, path: str) -> str:
        return usb_link(path)

    def product(self, path: str) -> str | None:
        return usb_product_text(path)


def real_system() -> WindowsSystem:
    return WindowsSystem()


def ports_of(controllers: list) -> dict[str, str]:
    """{device instance: port}. `2-4.1` is the port 1 of the hub on port 4 of the second USB controller. The controllers have the order of
    their place on the PCI bus, as in the camera list of the app."""
    found = {}

    def walk(device, port):
        found.update(dict.fromkeys(device.instances, port))
        for child in device.children:
            walk(child, f"{port}.{child.port}")
    for number, controller in enumerate(controllers, start=1):
        for child in (child for root in controller.children for child in root.children):
            walk(child, f"{number}-{child.port}")
    return found


def scan(system) -> list:
    """Each camera that is not virtual. `path` is the link of Media Foundation."""
    ports = ports_of(system.controllers())
    return [SimpleNamespace(name=camera.name, path=camera.path, meta_path=None, camera_id=camera.camera_id, vendor_id=camera.vendor_id,
                            product_id=camera.product_id, port=ports.get(usb_tree.camera_instance(camera.path) or "", ""),
                            product=system.product(camera.path))
            for camera in system.cameras() if not camera.virtual]


def port_and_id(camera) -> tuple[str, str]:
    if not camera.port or camera.vendor_id is None or camera.product_id is None:
        return "", ""
    return camera.port, f"{camera.vendor_id:04x}:{camera.product_id:04x}"


def product_text(camera) -> str:
    return camera.product or camera.name


def speed_of(system, camera) -> float:
    return SPEEDS.get(system.link(camera.path), 0.0)


def alt_paths(system, camera) -> list[str]:
    return []


def usb_facts(system, camera, name: str) -> dict:
    return dict(alt_path=None, reserved={})


def usb_setting(system, alt_path) -> None:
    return None


def refuse_when_in_use(system, found, proc=None) -> None:
    """Windows has no documented call for this. The open of a camera that another program uses fails, and the results then tell it."""


def refused_for_bandwidth(code, native_code, others_stream) -> bool:
    """`HW_START_FAILED` tells that the hardware did not start, for example because another program uses the camera. The product calls it
    "in use". Windows does not tell which program that is. So beside another camera that streams it can also be the bandwidth [NV]."""
    native = None if native_code is None else native_code & 0xFFFFFFFF
    return native == USB_INSUFFICIENT_BANDWIDTH or native == HW_START_FAILED and others_stream


def close_tries(t_close_ms) -> None:
    """The source of Media Foundation has no such tries."""


# ----- the system log -----

def system_version(system) -> str:
    return f"Windows {platform.version()}"


def system_lines(since_s: float, about: re.Pattern = SYSTEM_LINE) -> list | str:
    """The events of the log `System` that name USB, power, a limit of the processor or a hardware error, or `about`.
    https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/wevtutil and, for the query,
    https://learn.microsoft.com/en-us/windows/win32/wes/consuming-events
    [NV] which events Windows writes for a camera that loses its USB connection."""
    query = f"*[System[TimeCreated[timediff(@SystemTime) <= {max(1, round((time.time() - since_s) * 1000))}]]]"
    try:
        done = subprocess.run(["wevtutil", "qe", "System", f"/q:{query}", "/f:xml", "/e:Events", "/uni:true"], capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        return f"the system log cannot be read: {type(error).__name__}"
    if done.returncode:
        return f"the system log cannot be read: exit code {done.returncode}"
    return parse_events(done.stdout, about)


def parse_events(data: bytes, about: re.Pattern = SYSTEM_LINE) -> list | str:
    """[time, provider, number and data] of each event. The text of an event is in the language of Windows, so it is not read. The name of
    the computer and the last part of each device instance stay out."""
    text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-le" if b"\0" in data[:200] else "utf-8", "replace")
    try:
        events = ElementTree.fromstring(text.strip()) if text.strip() else ()
    except ElementTree.ParseError:
        return "the system log cannot be read: it is no XML"
    found = []
    for event in events:
        head = event.find(f"{EVENT}System")
        provider, number = head.find(f"{EVENT}Provider").get("Name"), head.findtext(f"{EVENT}EventID")
        more = " ".join(filter(None, (" ".join((part.text or "").split()) for block in event if block is not head for part in block.iter())))
        line = INSTANCE.sub(r"\1", f"{provider} event {number}: {more[:500]}")
        if about.search(line):
            found.append([head.find(f"{EVENT}TimeCreated").get("SystemTime"), line])
    return found


# ----- the heat and the power -----

class _Value(ctypes.Structure):  # PDH_FMT_COUNTERVALUE
    _fields_ = [("status", wintypes.DWORD), ("number", ctypes.c_double)]


class _Item(ctypes.Structure):  # PDH_FMT_COUNTERVALUE_ITEM_W
    _fields_ = [("name", ctypes.c_wchar_p), ("value", _Value)]


class Counters:
    """Performance counters of Windows by their English names, each for all its instances. No administrator is needed [NV].
    https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhopenqueryw
    https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhaddenglishcounterw
    https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhcollectquerydata
    https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetformattedcounterarrayw"""
    DOUBLE_NOCAP100, MORE_DATA, GOOD = 0x200 | 0x8000, 0x800007D2, (0, 1)  # pdh.h, pdhmsg.h: valid data, new data

    def __init__(self, *paths: str):
        self.pdh, self.query, self.handles = ctypes.WinDLL("pdh"), ctypes.c_void_p(), []
        for name in ("PdhOpenQueryW", "PdhAddEnglishCounterW", "PdhCollectQueryData", "PdhGetFormattedCounterArrayW"):
            getattr(self.pdh, name).restype = wintypes.DWORD
        self._check(self.pdh.PdhOpenQueryW(None, ctypes.c_size_t(0), ctypes.byref(self.query)))
        for path in paths:
            handle = ctypes.c_void_p()
            self._check(self.pdh.PdhAddEnglishCounterW(self.query, ctypes.c_wchar_p(path), ctypes.c_size_t(0), ctypes.byref(handle)))
            self.handles.append(handle)

    @staticmethod
    def _check(code: int) -> None:
        if code:
            raise OSError(f"a performance counter gave 0x{code:08X}")

    def read(self) -> list[dict[str, float]]:
        """{instance: value} for each path."""
        self._check(self.pdh.PdhCollectQueryData(self.query))
        return [self._values(handle) for handle in self.handles]

    def _values(self, handle) -> dict[str, float]:
        size, count = wintypes.DWORD(0), wintypes.DWORD(0)
        code = self.pdh.PdhGetFormattedCounterArrayW(handle, self.DOUBLE_NOCAP100, ctypes.byref(size), ctypes.byref(count), None)
        if code != self.MORE_DATA:
            return {}
        buffer = (ctypes.c_byte * size.value)()
        self._check(self.pdh.PdhGetFormattedCounterArrayW(handle, self.DOUBLE_NOCAP100, ctypes.byref(size), ctypes.byref(count), buffer))
        items = ctypes.cast(buffer, ctypes.POINTER(_Item))
        return {items[at].name: items[at].value.number for at in range(count.value) if items[at].value.status in self.GOOD}


@functools.cache
def _thermal_counters() -> Counters:
    return Counters(r"\Thermal Zone Information(*)\Temperature", r"\Thermal Zone Information(*)\% Passive Limit")


def thermal_zones() -> dict[str, tuple]:
    """{zone: (its temperature in C or None, the part of the full speed that it allows, in %)}. Empty: Windows gives no zone."""
    try:
        kelvin, limits = _thermal_counters().read()
    except OSError:
        return {}
    return {name: (round(kelvin[name] - 273.15, 1) if kelvin.get(name) else None, limit) for name, limit in limits.items()}


def _read_graphics() -> list[float | None]:
    """The temperature of each NVIDIA graphics chip in C, None for one that gives none. Empty: this computer has no NVIDIA driver.
    NVML starts and ends for each read. On the laptop of the user, an NVML that stays open gave one old number for 38 s, while the chip went from
    52 to 58 C. A new start gave each change. It takes about 0.5 s there.
    No administrator is needed. https://docs.nvidia.com/deploy/nvml-api/group__nvmlDeviceQueries.html"""
    try:
        nvml = ctypes.WinDLL("nvml")
    except OSError:
        return []
    if nvml.nvmlInit_v2():
        return [None]
    try:
        count, out = ctypes.c_uint(0), []
        if nvml.nvmlDeviceGetCount_v2(ctypes.byref(count)):
            return [None]
        for number in range(count.value):
            handle, celsius = ctypes.c_void_p(), ctypes.c_uint(0)
            wrong = nvml.nvmlDeviceGetHandleByIndex_v2(ctypes.c_uint(number), ctypes.byref(handle)) or nvml.nvmlDeviceGetTemperature(
                handle, 0, ctypes.byref(celsius))  # 0: NVML_TEMPERATURE_GPU, and as an answer NVML_SUCCESS
            out.append(None if wrong else float(celsius.value))
        return out or [None]
    finally:
        nvml.nvmlShutdown()


_GRAPHICS = SimpleNamespace(at=None, heat=[])


def graphics_heat() -> list[float | None]:
    """`_read_graphics` of at most `GRAPHICS_S` ago. A recording asks more than once a second."""
    if _GRAPHICS.at is None or time.monotonic() - _GRAPHICS.at >= GRAPHICS_S:
        _GRAPHICS.heat = _read_graphics()
        _GRAPHICS.at = time.monotonic()
    return list(_GRAPHICS.heat)


def package_temperature() -> float | None:
    """[NV] if a zone is near the processor. Some firmware gives a fixed number: `no_heat_stop` of a long run looks at the trial. None when a
    graphics chip gives no temperature: the fixed number of a zone must not take its place."""
    graphics = graphics_heat()
    if None in graphics:
        return None
    return max([*graphics, *(celsius for celsius, _ in thermal_zones().values() if celsius is not None)], default=None)


class _ProcessorPower(ctypes.Structure):
    """https://learn.microsoft.com/en-us/windows/win32/power/processor-power-information-str"""
    _fields_ = [(name, wintypes.ULONG) for name in ("number", "max_mhz", "current_mhz", "mhz_limit", "max_idle_state", "current_idle_state")]


def processor_limit() -> tuple[int, int] | None:
    """(the limit of the clock, its maximum) in MHz of the processor with the lowest share, or None. Also a power plan can lower the limit.
    https://learn.microsoft.com/en-us/windows/win32/api/powerbase/nf-powerbase-callntpowerinformation"""
    cores = (_ProcessorPower * (os.cpu_count() or 1))()
    code = ctypes.WinDLL("powrprof").CallNtPowerInformation(11, None, 0, ctypes.byref(cores), ctypes.sizeof(cores))
    known = [(core.mhz_limit, core.max_mhz) for core in cores if core.max_mhz]
    return min(known, key=lambda one: one[0] / one[1]) if not code and known else None


def zones_near_a_trip() -> list[str]:
    found = [f"the thermal zone {name} lets the processor run at {limit:g} %" for name, (_, limit) in thermal_zones().items() if limit < 100]
    limit = processor_limit()
    if limit is not None and limit[0] < limit[1]:
        found.append(f"Windows limits the processor to {limit[0]} of {limit[1]} MHz")
    return found + [f"the graphics chip is at {celsius:g} C, and its limit here is {GRAPHICS_HOT_C:g} C" for celsius in graphics_heat()
                    if celsius is not None and celsius >= GRAPHICS_HOT_C]


def no_heat_stop() -> str | None:
    graphics, zones = graphics_heat(), thermal_zones()
    if None in graphics:
        return "a graphics chip gives no temperature, so nothing here can tell that the computer is too hot"
    if graphics or any(celsius is not None for celsius, _ in zones.values()):
        return None
    return f"Windows gives no {'temperature' if zones else 'thermal zone'} of this computer, so nothing here can tell that the processor is too hot"


class _PowerStatus(ctypes.Structure):
    """https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-system_power_status"""
    _fields_ = [("ac_line", ctypes.c_ubyte), ("battery_flag", ctypes.c_ubyte), ("battery_percent", ctypes.c_ubyte),
                ("system_flag", ctypes.c_ubyte), ("battery_s", wintypes.DWORD), ("battery_full_s", wintypes.DWORD)]


def on_ac_power() -> bool | None:
    """https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getsystempowerstatus"""
    status = _PowerStatus()
    if not ctypes.WinDLL("kernel32").GetSystemPowerStatus(ctypes.byref(status)):
        return None
    return {0: False, 1: True}.get(status.ac_line)


@contextlib.contextmanager
def stay_awake(screen_on: bool = True):
    """The desktop app of the product (Electron) also keeps the screen on in a recording. The Python part, which this suite runs, does not.
    With `screen_on` False, only the system stays awake, and the screen goes off by the
    setting of the user. The state belongs to the thread that calls. It does not stop a person who closes the lid.
    https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate"""
    continuous, system, display = 0x80000000, 0x1, 0x2
    call = ctypes.WinDLL("kernel32").SetThreadExecutionState
    call.argtypes, call.restype = [wintypes.DWORD], wintypes.DWORD
    if not call(continuous | system | (display if screen_on else 0)):
        raise Refused("Windows does not let this program keep the computer awake")
    try:
        yield
    finally:
        call(continuous)


# ----- the memory and the disk -----

def memory_mb(names: dict, skip=()) -> dict:
    """The private memory of each process. Memory that two processes share is not in it. It has one size from the start to the end."""
    import psutil

    found = {}
    for process in [psutil.Process(), *psutil.Process().children(recursive=True)]:
        if process.pid in skip:
            continue
        with contextlib.suppress(psutil.Error):
            name = "main" if process.pid == os.getpid() else names.get(process.pid, "other")
            found[name] = round(found.get(name, 0) + process.memory_info().private / 2**20, 1)
    return found


def file_system(place: Path, mounts=None) -> str | None:
    from skellycam.core.take_recorder import folder_files

    return folder_files.file_system(place)


def memory_folder() -> str:
    """Windows has no folder in memory. The files are small, and the lazy writer of Windows puts them on the disk."""
    return tempfile.gettempdir()


def lock(file) -> None:
    """https://learn.microsoft.com/en-us/cpp/c-runtime-library/reference/locking"""
    import msvcrt

    os.lseek(file.fileno(), LOCK_AT, os.SEEK_SET)
    try:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EDEADLK):
            raise BlockingIOError(error.errno, "another process holds the lock") from None
        raise


def sync_all(folder: Path) -> None:
    """Each file only: Windows has no flush for a folder without administrator rights, and the flush of a file needs the right to write.
    https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers"""
    for path in Path(folder).rglob("*"):
        if path.is_file():
            with path.open("rb+") as file:
                os.fsync(file.fileno())


class _Guid(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


class _PowerSetting(ctypes.Structure):
    """https://learn.microsoft.com/en-us/windows/win32/api/winuser/ns-winuser-powerbroadcast_setting"""
    _fields_ = [("setting", _Guid), ("length", wintypes.DWORD), ("data", wintypes.DWORD)]


class Screen:
    """`on`: True, False, or None when Windows did not tell it. Windows calls back at once, and then at each change.
    https://learn.microsoft.com/en-us/windows/win32/api/powersetting/nf-powersetting-powersettingregisternotification
    The setting is GUID_SESSION_DISPLAY_STATUS: https://learn.microsoft.com/en-us/windows/win32/power/power-setting-guids"""
    SETTING = "2B84C20E-AD23-4DDF-93DB-05FFBD7EFCA5"

    def __init__(self):
        kind = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p)

        class Subscribe(ctypes.Structure):  # DEVICE_NOTIFY_SUBSCRIBE_PARAMETERS
            _fields_ = [("callback", kind), ("context", ctypes.c_void_p)]
        self.on, self.handle = None, ctypes.c_void_p()
        self.subscribe = Subscribe(kind(self._seen), None)  # it must live as long as Windows can call it
        guid = _guid(self.SETTING)
        self.powrprof = ctypes.WinDLL("powrprof")
        self.code = self.powrprof.PowerSettingRegisterNotification(
            ctypes.byref(guid), 2, ctypes.byref(self.subscribe), ctypes.byref(self.handle))  # 2: DEVICE_NOTIFY_CALLBACK

    def _seen(self, context, kind, setting) -> int:
        if setting:
            self.on = ctypes.cast(setting, ctypes.POINTER(_PowerSetting)).contents.data != 0  # 0: off, 1: on, 2: dimmed
        return 0


@functools.cache
def _screen() -> Screen:
    """One for each process. The first value comes from another thread, so wait for it."""
    screen, end = Screen(), time.monotonic() + 2.0
    while screen.on is None and screen.code == 0 and time.monotonic() < end:
        time.sleep(0.01)
    return screen


def screen_on() -> bool | None:
    return _screen().on


def _guid(text: str) -> _Guid:
    import uuid

    return _Guid((ctypes.c_ubyte * 16)(*uuid.UUID(text).bytes_le))


TELLS_SCREEN_TIME = True


def screen_off_after() -> int | None:
    """It reads the setting of the active power plan and changes nothing. A program can keep the screen on longer.
    https://learn.microsoft.com/en-us/windows/win32/api/powersetting/nf-powersetting-powergetactivescheme
    https://learn.microsoft.com/en-us/windows/win32/api/powrprof/nf-powrprof-powerreadacvalueindex
    https://learn.microsoft.com/en-us/windows-hardware/customize/power-settings/display-settings-display-idle-timeout"""
    powrprof, scheme, seconds = ctypes.WinDLL("powrprof"), ctypes.c_void_p(), wintypes.DWORD()
    if powrprof.PowerGetActiveScheme(None, ctypes.byref(scheme)):
        return None
    display, off_after = _guid("7516b95f-f776-4464-8c53-06167f40cc99"), _guid("3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e")
    code = powrprof.PowerReadACValueIndex(None, scheme, ctypes.byref(display), ctypes.byref(off_after), ctypes.byref(seconds))
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free(scheme)
    return None if code else seconds.value


class SystemLook:
    """Windows gives no number of flushes, of requests in flight, of USB interrupts, of the memory that waits for the disk and of
    the file memory that it frees without administrator rights, and none of the swap file: these values are null. So is the time of the processor. The disk values are the sum of all disks."""

    def __init__(self, folder: Path):
        self.screen = _screen()

    def row(self, celsius) -> list:
        import psutil

        now, disk = time.monotonic_ns(), psutil.disk_io_counters()
        counts = [None] * 3 if disk is None else [disk.write_bytes / 1e6, disk.read_bytes / 1e6, disk.write_count]
        return [now, *counts, None, None, None, None, None, celsius, self.screen.on, None, None, None, None]


# ----- the clock data, in the camera process -----

class ClockData(ClockRows):
    """One row for each image that Media Foundation gives: its number, its arrival and the time of the sample as the source gives it, also
    when the product does not use that time. The number counts the images that came, so a lost image makes no gap in it: `late_images.py`
    corrects it. The bit `FLAGGED`
    is the check of the JPEG marks, which the product makes for each image anyway. The file `.json` also has the number of images that came
    after a gap, as Media Foundation tells it (`MFSampleExtension_Discontinuity`).

    The arrival is of `time.perf_counter_ns`, and the runs compare it with `time.monotonic`: from Python 3.13 on, the two are one clock
    (https://docs.python.org/3.13/library/time.html#time.perf_counter)."""

    def __init__(self, source, path: Path):
        super().__init__(path)
        self.source, self.gaps, self._frame = source, 0, source._frame
        source._frame = self.frame

    def frame(self, arrival_ns: int, sample):
        before = self.source.corrupt_images
        count = before.count
        frame = self._frame(arrival_ns, sample)
        began = time.perf_counter_ns()
        now, stamp_ns = self.source.corrupt_images, self.source._frame_log.rows[-1][2]
        self.gaps += frame.discontinuity
        self.add(began, frame.source_frame_number & 0xFFFFFFFF, arrival_ns, -1 if stamp_ns is None else stamp_ns, -1, -1, -1,
                 FLAGGED if now.count > (count if now is before else 0) else 0)
        return frame

    def close(self, until: float, **facts) -> None:
        super().close(until, discontinuities=self.gaps, **facts)
        self.gaps = 0


# ----- only the cameras of the run -----

def ids_of(system, allowed: dict) -> tuple[frozenset, frozenset]:
    """(the `camera_id` of the cameras of `allowed`, of each other camera that is plugged in now)."""
    ours, others = set(), set()
    for camera in scan(system):
        port, usb_id = port_and_id(camera)
        (ours if port and allowed.get(port) == usb_id and usb_id not in EXCLUDED else others).add(camera.camera_id)
    return frozenset(ours), frozenset(others)


@functools.cache
def _start_media_foundation() -> None:
    """The camera process of the product does this only when no `source_factory` is set. As there, no shutdown after a call that hangs."""
    from multiprocessing.util import Finalize

    from skellycam.core.camera.capture.media_foundation import bounded, com

    com.startup()
    Finalize(None, lambda: com.shutdown() if bounded.abandoned() == 0 else None, exitpriority=1)


def guarded_source(ours: frozenset, config):
    """The `source_factory` of the camera processes: the source of the product, with a check at each open."""
    from skellycam.core.camera.capture.media_foundation.source import MediaFoundationSource
    from skellycam.core.camera.capture.source import CaptureFailure

    _start_media_foundation()
    source = MediaFoundationSource()
    open_it = source.open

    def checked(request):
        if request.camera_id not in ours:
            raise CaptureFailure("open", "this test run does not open this camera")
        return open_it(request)
    source.open = checked
    return source


def guarded_app(monkeypatch, system, allowed: dict):
    """Each detection lists the devices again just before it, and activates no camera that is not in `allowed`: the product has `hold` for
    this. The `camera_id` comes from the link of the device, which holds its USB id. What remains: a camera that a person plugs in between
    the two lists of one detection, about a second, can be activated for its mode list."""
    from skellycam.tests.capture.capture_hardware import HardwareApp

    app = HardwareApp(monkeypatch, source="media_foundation")
    real = detect.detect_media_foundation_cameras

    def only_the_set(**options):
        if not options.get("modes", True):
            return real(**options)  # it activates no camera, and `scan` calls it
        return real(**{**options, "hold": frozenset(options.get("hold", ())) | ids_of(system, allowed)[1]})
    monkeypatch.setattr(detect, "detect_media_foundation_cameras", only_the_set)
    app.manager.source_factory = partial(guarded_source, ids_of(system, allowed)[0])
    return app

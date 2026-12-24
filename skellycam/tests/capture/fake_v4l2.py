"""`FakeV4L2System`: a fake of the seam `V4L2System` (specs/unix-capture.md 6.2), for the Linux fake tests on each
system.

It holds nodes with `QUERYCAP` data, a sysfs tree with USB devices and their VideoControl and VideoStreaming
interfaces, formats, sizes and intervals, buffers, controls, a metadata node for each camera, and scripted errors and
hangs. It checks each ioctl number and struct size that the source sends, and it keeps the order of the calls in
`calls`. The fake has a virtual clock (`clock()`): a buffer moves it to its arrival time when the source takes it.

It has the priority rules of the kernel (4.13.1). The permalinks pin the tag v7.0.14 of gregkh/linux; `<v4l2-core>` is
`https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/v4l2-core`:
- The core refuses a call of `PRIORITY_CHECKED` with `EBUSY` before the driver gets it, when the priority of the handle is
  below the highest one: `<v4l2-core>/v4l2-ioctl.c#L3119-L3123`, `<v4l2-core>/v4l2-dev.c#L300-L303`.
- The video node and the metadata node of a camera have one state, that of the UVC video chain:
  `https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_driver.c#L2051`.
  The fake gives each node of one USB device the same chain.
- A new handle has the priority INTERACTIVE. The last release of the file ends it, and frees the buffers and the stream
  of the owner. That is the `close`, or the last `munmap` when a buffer is still mapped:
  `<v4l2-core>/v4l2-fh.c#L43-L54`, `<v4l2-core>/v4l2-fh.c#L69-L80`.

It sets controls as uvcvideo and a camera do (K26 of the spec). `<uvc>` is
`https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc`:
- Before any control goes to the camera, the driver refuses a value whose auto control is not manual with `EACCES`. An auto
  control in the same call counts with its new value: `<uvc>/uvc_ctrl.c#L1469-L1495`.
- Then it sends the controls one by one in the order of `COMMIT_INDEX`, not of the call. An error of the camera ends
  that: the controls before it stay set, the ones after it do not go to the camera: `<uvc>/uvc_ctrl.c#L2243-L2291`.
- The camera refuses a focus value while its own auto focus is on, with "wrong state" (`EACCES`), as the C922 does
  (decisions/evidence/YJ9T-lock-check-on-a-real-camera.md).
"""

import ctypes
import errno
import struct
import threading
import time
from dataclasses import dataclass, field

from skellycam.core.camera.capture.v4l2 import abi
from skellycam.core.camera.capture.v4l2.device import POLLERR, POLLIN

MJPG, YUYV = abi.fourcc("MJPG"), abi.fourcc("YUYV")
DISCRETE_30_60 = [(1, 30), (1, 60)]
STAMP_FLAGS = abi.BUF_FLAG_TIMESTAMP_MONOTONIC | abi.BUF_FLAG_TSTAMP_SRC_SOE
JPEG = b"\xff\xd8\xff\xda\x00\x02fake jpeg %d\xff\xd9"  # the start mark, an empty scan header, the end mark
USB_ROOT = "/sys/devices/pci0000:00/0000:00:14.0/usb3"
INTERACTIVE, RECORD = 2, 3  # `enum v4l2_priority`; a new handle has the first
G_PRIORITY = 0x80045643  # `VIDIOC_G_PRIORITY`: the product does not send it
# a control -> (its auto control, the value of that for manual)
AUTO_OF = {abi.CID_EXPOSURE_ABSOLUTE: (abi.CID_EXPOSURE_AUTO, abi.EXPOSURE_MANUAL),
           abi.CID_FOCUS_ABSOLUTE: (abi.CID_FOCUS_AUTO, 0)}
# `uvc_ctrls` of the driver: the index of each camera control. The others are in another unit, and have no such order here
COMMIT_INDEX = {abi.CID_EXPOSURE_AUTO: 1, abi.CID_EXPOSURE_AUTO_PRIORITY: 2, abi.CID_EXPOSURE_ABSOLUTE: 3,
                abi.CID_FOCUS_ABSOLUTE: 5, abi.CID_FOCUS_AUTO: 17}
# the calls of the source with the flag `INFO_FL_PRIO` (`<v4l2-core>/v4l2-ioctl.c#L2920-L2974`)
PRIORITY_CHECKED = ("S_FMT", "REQBUFS", "STREAMON", "STREAMOFF", "S_PARM", "S_PRIORITY", "S_EXT_CTRLS")
EPOCH_NS = 1_000_000_000_000  # the virtual clock at the start; the clock of each fake camera counts from here


@dataclass
class FakeControl:
    minimum: int
    maximum: int
    step: int = 1
    default: int = 0
    value: int = 0
    flags: int = 0


@dataclass
class FakeBuffer:
    """One frame of the script. `stamp_ns`: the buffer time of the driver (default: 5 ms before the arrival).
    `meta`: the bytes of its metadata buffer, or None for none."""
    data: bytes
    sequence: int
    arrival_ns: int
    stamp_ns: int | None = None
    flags: int = STAMP_FLAGS
    meta: bytes | None = None
    meta_flags: int = STAMP_FLAGS  # with `V4L2_BUF_FLAG_ERROR`: the metadata buffer was full


def split(buffer: FakeBuffer, *cuts: int, flagged: tuple = (1,), step_ns: int = 1_000_000,
          metas: tuple | None = None) -> list[FakeBuffer]:
    """The buffers of one split image (unix-capture.md 4.3.3 step 6): `buffer.data` cut at each byte of `cuts`. The
    pieces have the next sequences and come `step_ns` apart; `flagged`: the pieces with the error flag. `metas`: the
    metadata of each piece; without it, only the first piece has a metadata buffer."""
    ends = [*cuts, len(buffer.data)]
    return [FakeBuffer(buffer.data[start:end], buffer.sequence + i, buffer.arrival_ns + i * step_ns,
                       stamp_ns=None if buffer.stamp_ns is None else buffer.stamp_ns + i * step_ns,
                       flags=buffer.flags | (abi.BUF_FLAG_ERROR if i in flagged else 0), 
                       meta=metas[i] if metas is not None else None if i else buffer.meta)
            for i, (start, end) in enumerate(zip([0, *cuts], ends))]


def meta_block(ns: int, sof: int = 0, pts: int | None = None, scr: tuple[int, int] | None = None, flags: int = 0) -> bytes:
    flags |= (abi.UVC_STREAM_PTS if pts is not None else 0) | (abi.UVC_STREAM_SCR if scr is not None else 0)
    body = (struct.pack("<I", pts) if pts is not None else b"") + (struct.pack("<IH", *scr) if scr is not None else b"")
    return struct.pack("<QHBB", ns, sof, 2 + len(body), flags) + body


@dataclass
class FakeCamera:
    """One camera: the capture node `video<number>` and, with `has_meta`, the metadata node `video<number + 1>`."""
    number: int
    card: str = "Fake Cam"
    driver: str = "uvcvideo"
    port: str | None = "3-1"  # the USB port chain; None: no USB device (a loopback node)
    vendor: str = "046d"
    product: str = "085c"
    serial: str | None = None
    names: tuple = (None, None)  # the manufacturer and the product text
    descriptors: bytes | None = None  # `usb_descriptors()`; None: sysfs has none, so the camera has no model text (A-2)
    has_meta: bool = True
    open_errno: int | None = None
    # (fourcc, [(width, height, intervals)]); intervals: a list of (numerator, denominator), or ("range", low, high)
    formats: list = field(default_factory=lambda: [(MJPG, [(1280, 720, DISCRETE_30_60), (640, 480, DISCRETE_30_60)])])
    controls: dict = field(default_factory=dict)
    menu_items: tuple = (1, 3)  # the items of `V4L2_CID_EXPOSURE_AUTO` that the camera has
    grant_size: tuple | None = None  # `S_FMT` grants this size
    grant_interval: tuple | None = None  # `S_PARM` grants this interval
    grant_buffers: int | None = None
    alt: int = 3  # the alternate setting of the VideoStreaming interface after `STREAMON`
    alt_after_off: list = field(default_factory=list)  # the value after each `STREAMOFF`; empty: 0
    stale_reads: dict = field(default_factory=dict)  # control id -> how many reads give the value before the last set
    brightness: object = None  # a function (exposure native, gain) -> bytes of the next frames; None: the script

    def with_controls(self, exposure=True, gain=True, autogain=True, focus=False, dynamic_framerate=None):
        """The usual controls of a UVC camera, in aperture priority (3) with auto gain on."""
        if exposure:
            self.controls[abi.CID_EXPOSURE_AUTO] = FakeControl(0, 3, 1, 3, 3)
            self.controls[abi.CID_EXPOSURE_ABSOLUTE] = FakeControl(3, 2047, 1, 250, 250, abi.CTRL_FLAG_INACTIVE)
        if gain:
            self.controls[abi.CID_GAIN] = FakeControl(0, 255, 1, 0, 64)
        if gain and autogain:
            self.controls[abi.CID_AUTOGAIN] = FakeControl(0, 1, 1, 1, 1)
        if focus:
            self.controls[abi.CID_FOCUS_ABSOLUTE] = FakeControl(0, 250, 5, 0, 30, abi.CTRL_FLAG_INACTIVE)
            self.controls[abi.CID_FOCUS_AUTO] = FakeControl(0, 1, 1, 1, 1)
        if dynamic_framerate is not None:
            self.controls[abi.CID_EXPOSURE_AUTO_PRIORITY] = FakeControl(0, 1, 1, 0, dynamic_framerate)
        return self


def usb_descriptors(names=(1, 2, 3), bcd="0100", units=("2f",), header="0d", interval="15160500", packet=1024) -> bytes:
    """The `descriptors` file of a UVC camera, short: `names`: the numbers of the manufacturer, product and serial text (0:
    none); `units`: the bitmap of each extension unit; the VideoControl header, one frame interval and one endpoint are in
    it too, because a camera can have others at another USB speed."""
    device = bytes.fromhex("120100020201400000000000") + bytes.fromhex(bcd) + bytes([*names, 1])
    config = bytes.fromhex("090200000201008032")
    control = bytes.fromhex("0904000001" + "0e0100" + "00" + "0d240110" + "01" + header + "00" + "00000000" + "0101")
    unit = b"".join(bytes.fromhex("0a2406" + f"{n + 3:02x}" + "c385b80f" + "01" + bits) for n, bits in enumerate(units))
    streaming = bytes.fromhex("0904010001" + "0e0200" + "00" + "0b2407" + "01" + interval + "000102")
    return device + config + control + unit + streaming + bytes.fromhex("0705" + "8105") + packet.to_bytes(2, "little") + b"\x01"


class _Map:
    """A fake `mmap` of one buffer."""

    def __init__(self, node, handle: int, index: int, length: int):
        self.node, self.handle, self.index, self.data, self.closed = node, handle, index, bytearray(length), False

    def __getitem__(self, key):
        return bytes(self.data[key])

    def close(self):
        self.closed = True
        self.node.system._log(self.node, "munmap")
        self.node.maps.pop(self.index, None)
        self.node.system._last_release(self.handle, self.node)


class _Node:
    def __init__(self, system, camera: FakeCamera, number: int, meta: bool):
        self.system, self.camera, self.number, self.meta = system, camera, number, meta
        self.name = f"video{number}"
        self.size, self.pixelformat, self.interval = (640, 480), MJPG, (1, 30)
        self.dataformat = 0
        self.count, self.maps, self.queued, self.streaming = 0, {}, [], False
        self.pending: list = []  # video: FakeBuffer; meta: (sequence, bytes, ns, flags)
        self.owner = None
        self.poll_error = 0  # this many polls give POLLERR
        self.removed = False
        self.no_meta_capability = False  # the node after a capture node is no metadata node


class FakeV4L2System:
    dev_root, sys_root = "/dev", "/sys"

    def __init__(self, *cameras: FakeCamera, description: abi.AbiDescription | None = None, release: str = "7.0.0-1",
                 groups: tuple = (27, 44), euid: int = 1000, video_gid: int | None = 44):
        self._description = description or abi.host()
        self.v = abi.build(abi.host())  # the fake itself runs on the layouts of the host
        self.release, self.groups, self.euid, self.video_gid = release, list(groups), euid, video_gid
        self.files: dict[str, str] = {}
        self.links: dict[str, str] = {}
        self.blobs: dict[str, bytes] = {}  # the binary files of sysfs
        self.inodes: dict[str, int] = {}  # sysfs folder -> its inode number, other than 1
        self.cameras = list(cameras)
        self.nodes: dict[str, _Node] = {}
        self.handles: dict[int, _Node] = {}
        self.priorities: dict[int, int] = {}  # handle -> its priority, until the last release of its file
        self.chains: dict[int, object] = {}  # handle -> its chain
        self.before_call: dict = {}  # a call -> a function that runs one time just before it: another program
        self._next_handle = 40
        self.calls: list[str] = []
        self.sets: list[list] = []  # the (id, value) pairs of each `S_EXT_CTRLS`
        self.control_log: list[tuple] = []  # ("get" or "set", the control ids), in the order of the calls
        self.unreadable: set = set()  # control ids whose `G_EXT_CTRLS` fails with `EIO`
        self.open_flags: list[int] = []
        self._fails: list[list] = []
        self._hangs: dict = {}
        self.release_hang = threading.Event()
        self._condition = threading.Condition()
        self.now_ns = EPOCH_NS
        self.advance_on_timeout = False
        self.extra_dev_names = ["null", "video", "videosomething", "media0"]
        self.set_parameters(nodrop="1", clock="CLOCK_MONOTONIC", hwtimestamps="0")
        self.files[f"{USB_ROOT}/speed"] = "480"  # the root hub (A-2)
        for camera in self.cameras:
            self._add(camera)

    # ----- the script -----

    def set_parameters(self, **values) -> None:
        for name, value in values.items():
            self.files[f"/sys/module/uvcvideo/parameters/{name}"] = value

    def _add(self, camera: FakeCamera) -> None:
        for offset in range(2 if camera.has_meta else 1):
            node = _Node(self, camera, camera.number + offset, meta=bool(offset))
            self.nodes[f"/dev/{node.name}"] = node
            base = f"/sys/class/video4linux/{node.name}"
            self.files[f"{base}/index"] = str(offset)
            self.files[f"{base}/name"] = camera.card
            if camera.port is not None:
                self.links[f"{base}/device"] = f"{USB_ROOT}/{camera.port}/{camera.port}:1.0"
        if camera.port is not None:
            usb = f"{USB_ROOT}/{camera.port}"
            self.files.update({f"{usb}/idVendor": camera.vendor, f"{usb}/idProduct": camera.product,
                               f"{usb}/{camera.port}:1.0/bInterfaceClass": "0e",
                               f"{usb}/{camera.port}:1.0/bInterfaceSubClass": "01",
                               f"{usb}/{camera.port}:1.0/bAlternateSetting": " 0",
                               f"{usb}/{camera.port}:1.1/bInterfaceClass": "0e",
                               f"{usb}/{camera.port}:1.1/bInterfaceSubClass": "02",
                               f"{usb}/{camera.port}:1.1/bAlternateSetting": " 0",
                               f"{usb}/{camera.port}:1.2/bInterfaceClass": "01",  # audio
                               f"{usb}/{camera.port}:1.2/bInterfaceSubClass": "01",
                               f"{usb}/{camera.port}:1.2/bAlternateSetting": " 0"})
            self.add_texts(camera, usb)

    def add_texts(self, camera: FakeCamera, usb: str) -> None:
        """What the kernel read from the camera at the plug-in, in the sysfs folder `usb` of its device."""
        for name, text in zip(("manufacturer", "product", "serial"), (*camera.names, camera.serial)):
            self.files.pop(f"{usb}/{name}", None)
            if text is not None:
                self.files[f"{usb}/{name}"] = text
        self.blobs.pop(f"{usb}/descriptors", None)
        if camera.descriptors is not None:
            self.blobs[f"{usb}/descriptors"] = camera.descriptors

    def node(self, camera: FakeCamera, meta: bool = False) -> _Node:
        return self.nodes[f"/dev/video{camera.number + (1 if meta else 0)}"]

    def alt_path(self, camera: FakeCamera) -> str:
        return f"{USB_ROOT}/{camera.port}/{camera.port}:1.1/bAlternateSetting"

    def set_alt(self, camera: FakeCamera, value: int) -> None:
        self.files[self.alt_path(camera)] = f"{value:2d}"

    def fail(self, call: str, number: int, camera: FakeCamera | None = None, times: int = 1, skip: int = 0,
             meta: bool = False, error=None) -> None:
        """The call `call` (for example `S_FMT`, `open`, `poll`, `mmap`) raises `OSError(number)` `times` times, after
        `skip` good calls. `error`: an exception class to raise in its place (for example `InterruptedError`)."""
        self._fails.append([call, None if camera is None else self.node(camera, meta), skip, times, number, error])

    def hang(self, call: str, camera: FakeCamera | None = None, meta: bool = False, seconds: float | None = None) -> None:
        """The call `call` does not return until `release_hang` is set, or returns after `seconds`."""
        self._hangs[call, None if camera is None else self.node(camera, meta)] = seconds

    def push(self, camera: FakeCamera, *buffers: FakeBuffer) -> None:
        """Give frames to the camera. The metadata buffer of a frame is complete before its video buffer."""
        with self._condition:
            for buffer in buffers:
                if buffer.meta is not None and camera.has_meta:
                    self.node(camera, meta=True).pending.append(
                        (buffer.sequence, buffer.meta, buffer.arrival_ns, buffer.meta_flags))
                self.node(camera).pending.append(buffer)
            self._condition.notify_all()

    def frames(self, count: int, first: int = 0, period_ns: int = 33_333_333, start_ns: int | None = None,
               pts: bool = True, scr: bool = True, rate_hz: float = 48_000_000.0, skip: tuple = (),
               pts_scale: float = 1.0, early_ns: dict | None = None,
               clock_offset_ns: int = 5_000_000_000, one_block: bool = False) -> list[FakeBuffer]:
        """`count` frames with the sequences from `first` (those of `skip` left out). Each has a metadata buffer of
        three blocks, as uvcvideo stores them: each block has an SCR. The driver gets the first two in one USB
        transfer (their `ns` 3 us apart, 0.1 to 2.1 ms after the first packet) and the third in the next, 4 ms later. The first
        block has the PTS of the frame before, the others the PTS of the frame. The camera takes a frame 20 ms before
        it sends the first packet; the video buffer arrives 4 ms after that packet. `pts`, `scr`: False gives blocks
        with no PTS, or no block at all (the driver stores no block with no SCR). `early_ns`: sequence -> how much
        earlier the PTS of that frame is. `pts_scale`: the PTS counts in another unit. `clock_offset_ns`: the time
        of the camera clock at the start of the virtual clock. `one_block`: only the first block (a camera whose SCR
        changes one time for each frame)."""
        start = self.now_ns + period_ns if start_ns is None else start_ns
        ticks = lambda at: round((at - EPOCH_NS + clock_offset_ns) * rate_hz / 1e9)  # noqa: E731
        out = []
        for i in range(first, first + count):
            if i in skip:
                continue
            sent = start + (i - first) * period_ns  # the camera sends the first packet
            got = sent + 100_000 + (i % 3) * 1_000_000  # the end of the first USB transfer
            taken = sent - 20_000_000 - (early_ns or {}).get(i, 0)
            stamp = round(ticks(taken) * pts_scale) % (1 << 32) if pts else None
            before = round(ticks(taken - period_ns) * pts_scale) % (1 << 32) if pts else None
            scr_of = lambda at: (ticks(at) % (1 << 32), at // 1_000_000 % 2048)  # noqa: E731
            blocks = b"" if not scr else (
                meta_block(got, got // 1_000_000 % 2048, before, scr_of(sent))
                + meta_block(got + 3_000, got // 1_000_000 % 2048, stamp, scr_of(got - 100_000))
                + meta_block(got + 4_000_000, 0, stamp, scr_of(got + 3_900_000), abi.UVC_STREAM_EOF))
            if one_block:
                blocks = meta_block(got, got // 1_000_000 % 2048, before, scr_of(sent))
            out.append(FakeBuffer(JPEG % i, i, sent + 4_000_000, stamp_ns=sent, meta=blocks))
        return out

    def wait_taken(self, camera: FakeCamera, limit_s: float = 5.0) -> None:
        """Wait until the source took each pushed frame of the camera."""
        end = time.monotonic() + limit_s
        with self._condition:
            while self.node(camera).pending:
                left = end - time.monotonic()
                assert left > 0, f"the source did not take {len(self.node(camera).pending)} frames"
                self._condition.wait(min(left, 0.05))

    def highest_priority(self, camera: FakeCamera) -> int:
        """What `VIDIOC_G_PRIORITY` gives to each handle: the highest priority of the chain; 0 with no handle."""
        chain = self._chain(self.node(camera))
        return max((value for handle, value in list(self.priorities.items()) if self.chains.get(handle) == chain),
                   default=0)

    def end_process(self, *handles: int) -> None:
        """The kernel ends a process (a kill or a hard end): it releases each file and each mapped buffer."""
        for handle in handles:
            node = self.handles[handle]
            for one in list(node.maps.values()):
                if one.handle == handle:
                    one.close()
            self.close(handle)

    def _chain(self, node: _Node):
        return node.camera.port or node.camera.number

    def _last_release(self, handle: int, node: _Node) -> None:
        if handle in self.handles or any(one.handle == handle for one in node.maps.values()):
            return
        if node.owner == handle:
            if node.streaming:  # the kernel stops the stream of a file that ends with no `STREAMOFF`
                self._stop(node)
            node.owner, node.count, node.queued = None, 0, []
        self.priorities.pop(handle, None)
        self.chains.pop(handle, None)

    def remove(self, camera: FakeCamera) -> None:
        """The camera is unplugged: its sysfs entries go, and each later call gives `ENODEV`."""
        for offset in range(2 if camera.has_meta else 1):
            name = f"video{camera.number + offset}"
            self.nodes[f"/dev/{name}"].removed = True
            for path in [p for p in self.files if p.startswith(f"/sys/class/video4linux/{name}/")]:
                del self.files[path]
            self.links.pop(f"/sys/class/video4linux/{name}/device", None)
        with self._condition:
            self._condition.notify_all()

    def clock(self) -> int:
        return self.now_ns

    def sleep(self, seconds: float) -> None:
        """A virtual `sleep`: it moves the clock."""
        self.calls.append(f"sleep({seconds:g})")
        self.now_ns += round(seconds * 1e9)

    def names(self, camera: FakeCamera | None = None, only: tuple = ()) -> list[str]:
        """The calls, without the node name when `camera` is given (then only the calls of its capture node)."""
        calls = self.calls
        if camera is not None:
            prefix = f"video{camera.number}:"
            calls = [call[len(prefix):] for call in calls if call.startswith(prefix)]
        return [call for call in calls if not only or call.split("(")[0] in only]

    # ----- the seam -----

    def _log(self, node: _Node, text: str) -> None:
        self.calls.append(f"{node.name}:{text}")

    def _scripted(self, call: str, node: _Node | None) -> None:
        for key in ((call, node), (call, None)):
            if key in self._hangs:
                seconds = self._hangs[key]
                if seconds is None:
                    self.release_hang.wait(60)
                else:
                    time.sleep(seconds)
                    del self._hangs[key]
        for item in self._fails:
            if item[0] == call and item[1] in (None, node):
                if item[2] > 0:
                    item[2] -= 1
                    continue
                if item[3] > 0:
                    item[3] -= 1
                    if item[5] is not None:
                        raise item[5]()
                    raise OSError(item[4], errno.errorcode.get(item[4], "error"))

    def open(self, path: str, flags: int) -> int:
        node = self.nodes.get(path)
        self.open_flags.append(flags)
        if node is None or node.removed:
            raise OSError(errno.ENOENT, "no such node")
        self._scripted("open", node)
        if node.camera.open_errno is not None and not node.meta:
            raise OSError(node.camera.open_errno, "open refused")
        self._log(node, "open")
        self._next_handle += 1
        self.handles[self._next_handle] = node
        self.priorities[self._next_handle], self.chains[self._next_handle] = INTERACTIVE, self._chain(node)
        return self._next_handle

    def close(self, handle: int) -> None:
        node = self.handles.pop(handle)
        self._scripted("close", node)
        self._log(node, "close")
        self._last_release(handle, node)

    def mmap(self, handle: int, length: int, offset: int):
        node = self.handles[handle]
        self._scripted("mmap", node)
        index = offset >> 20
        assert offset == index << 20 and index < node.count and length == self._length(node), (offset, length)
        self._log(node, "mmap")
        node.maps[index] = _Map(node, handle, index, length)
        return node.maps[index]

    def poll(self, handles: tuple, timeout_ms: int) -> list[tuple[int, int]]:
        nodes = [self.handles[handle] for handle in handles if handle in self.handles]
        for node in nodes:
            self._scripted("poll", node)
        with self._condition:
            ready = self._ready(handles)
            if not ready:
                self._condition.wait(min(timeout_ms, 5) / 1000)
                ready = self._ready(handles)
            if not ready and self.advance_on_timeout:
                self.now_ns += timeout_ms * 1_000_000
            return ready

    def _ready(self, handles) -> list[tuple[int, int]]:
        ready = []
        for handle in handles:
            node = self.handles.get(handle)
            if node is None:
                continue
            if node.removed or node.poll_error > 0:
                node.poll_error -= node.poll_error > 0
                ready.append((handle, POLLERR))
            elif node.streaming and node.pending and node.queued:
                ready.append((handle, POLLIN))
        return ready

    def listdir(self, path: str) -> list[str]:
        if path == self.dev_root:
            return [*self.extra_dev_names, *(name[5:] for name, node in self.nodes.items() if not node.removed)]
        prefix = path.rstrip("/") + "/"
        names = {p[len(prefix):].split("/")[0] for p in [*self.files, *self.links] if p.startswith(prefix)}
        if not names:
            raise FileNotFoundError(path)
        return sorted(names)

    def read_text(self, path: str) -> str | None:
        text = self.files.get(path)
        return text.strip() if text is not None else None

    def inode(self, path: str) -> int | None:
        return self.inodes.get(path, 1)

    def read_bytes(self, path: str) -> bytes | None:
        return self.blobs.get(path)

    def exists(self, path: str) -> bool:
        prefix = path.rstrip("/") + "/"
        return path in self.files or path in self.links or any(p.startswith(prefix) for p in [*self.files, *self.links])

    def realpath(self, path: str) -> str:
        return self.links.get(path, path)

    def abi(self) -> abi.AbiDescription:
        return self._description

    def getgroups(self) -> list[int]:
        return self.groups

    def geteuid(self) -> int:
        return self.euid

    def video_group_id(self) -> int | None:
        return self.video_gid

    def kernel_release(self) -> str:
        return self.release

    # ----- the ioctls -----

    def _length(self, node: _Node) -> int:
        return 10240 if node.meta else node.size[0] * node.size[1] * 2

    def ioctl(self, handle: int, request: int, data) -> None:
        v = self.v
        node = self.handles[handle]
        name = "VIDIOC_G_PRIORITY" if request == G_PRIORITY else v.ioctl_names.get(request)
        assert name is not None, f"an ioctl number that the fake does not know: {request:#x}"
        short = name[len("VIDIOC_"):]
        size = ctypes.sizeof(data)
        assert size == request >> 16 & 0x3FFF, f"{name}: a struct of {size} bytes for the number {request:#x}"
        detail = ""
        if short == "REQBUFS":
            detail = f"({data.count})"
        if (other_program := self.before_call.pop(short, None)) is not None:
            other_program()
        self._log(node, short + detail)
        if node.removed:
            raise OSError(errno.ENODEV, "no such device")
        if short in PRIORITY_CHECKED and self.priorities[handle] < self.highest_priority(node.camera):
            raise OSError(errno.EBUSY, "another file has a higher priority")
        self._scripted(short, node)
        getattr(self, f"_{short.lower()}")(node, handle, data)

    def _s_priority(self, node, handle, priority) -> None:
        if priority.value not in (1, INTERACTIVE, RECORD):
            raise OSError(errno.EINVAL, "no such priority")
        self.priorities[handle] = priority.value

    def _g_priority(self, node, handle, priority) -> None:
        priority.value = self.highest_priority(node.camera)

    def _querycap(self, node, handle, cap) -> None:
        caps = (abi.CAP_META_CAPTURE if node.meta and not node.no_meta_capability else abi.CAP_VIDEO_CAPTURE) | abi.CAP_STREAMING
        cap.driver, cap.card = node.camera.driver.encode(), node.camera.card.encode()
        cap.version = 7 << 16
        cap.device_caps = caps
        cap.capabilities = abi.CAP_VIDEO_CAPTURE | abi.CAP_META_CAPTURE | abi.CAP_STREAMING | abi.CAP_DEVICE_CAPS

    def _enum_fmt(self, node, handle, fmt) -> None:
        if node.meta or fmt.type != abi.BUF_TYPE_VIDEO_CAPTURE or fmt.index >= len(node.camera.formats):
            raise OSError(errno.EINVAL, "end of the list")
        fmt.pixelformat = node.camera.formats[fmt.index][0]

    def _sizes(self, node, pixelformat):
        return next((sizes for code, sizes in node.camera.formats if code == pixelformat), [])

    def _enum_framesizes(self, node, handle, size) -> None:
        sizes = self._sizes(node, size.pixel_format)
        if size.index >= len(sizes):
            raise OSError(errno.EINVAL, "end of the list")
        size.type = abi.FRMSIZE_TYPE_DISCRETE
        size.u.discrete.width, size.u.discrete.height = sizes[size.index][:2]

    def _enum_frameintervals(self, node, handle, item) -> None:
        intervals = next((entry[2] for entry in self._sizes(node, item.pixel_format)
                          if entry[:2] == (item.width, item.height)), [])
        if intervals and intervals[0] == "range":
            if item.index:
                raise OSError(errno.EINVAL, "end of the list")
            item.type = 3  # stepwise
            (item.u.stepwise.min.numerator, item.u.stepwise.min.denominator) = intervals[1]
            (item.u.stepwise.max.numerator, item.u.stepwise.max.denominator) = intervals[2]
            return
        if item.index >= len(intervals):
            raise OSError(errno.EINVAL, "end of the list")
        item.type = abi.FRMIVAL_TYPE_DISCRETE
        item.u.discrete.numerator, item.u.discrete.denominator = intervals[item.index]

    def _s_fmt(self, node, handle, fmt) -> None:
        if node.meta:
            assert fmt.type == abi.BUF_TYPE_META_CAPTURE and fmt.fmt.meta.dataformat == abi.META_FMT_UVC
            if node.count:
                raise OSError(errno.EBUSY, "buffers exist")
            node.dataformat = fmt.fmt.meta.dataformat
            fmt.fmt.meta.buffersize = self._length(node)
            return
        assert fmt.type == abi.BUF_TYPE_VIDEO_CAPTURE
        if node.count:  # the kernel refuses a format change while buffers exist
            raise OSError(errno.EBUSY, "buffers exist")
        node.size = node.camera.grant_size or (fmt.fmt.pix.width, fmt.fmt.pix.height)
        node.pixelformat = fmt.fmt.pix.pixelformat
        self._g_fmt(node, handle, fmt)

    def _g_fmt(self, node, handle, fmt) -> None:
        if node.meta:
            fmt.fmt.meta.dataformat, fmt.fmt.meta.buffersize = node.dataformat, self._length(node)
            return
        fmt.fmt.pix.width, fmt.fmt.pix.height = node.size
        fmt.fmt.pix.pixelformat, fmt.fmt.pix.sizeimage = node.pixelformat, self._length(node)

    def _s_parm(self, node, handle, parm) -> None:
        assert parm.type == abi.BUF_TYPE_VIDEO_CAPTURE and not node.meta
        fraction = parm.parm.capture.timeperframe
        node.interval = node.camera.grant_interval or (fraction.numerator, fraction.denominator)
        self._g_parm(node, handle, parm)

    def _g_parm(self, node, handle, parm) -> None:
        parm.parm.capture.capability = abi.CAP_TIMEPERFRAME
        parm.parm.capture.timeperframe.numerator, parm.parm.capture.timeperframe.denominator = node.interval

    def _reqbufs(self, node, handle, request) -> None:
        assert request.memory == abi.MEMORY_MMAP
        assert request.type == (abi.BUF_TYPE_META_CAPTURE if node.meta else abi.BUF_TYPE_VIDEO_CAPTURE)
        if node.owner not in (None, handle):
            raise OSError(errno.EBUSY, "another file owns the queue")
        if node.maps:
            raise OSError(errno.EBUSY, "buffers are still mapped")
        if request.count == 0:
            node.count, node.queued, node.owner = 0, [], None
            return
        node.count = request.count = node.camera.grant_buffers or request.count
        node.owner, node.queued = handle, []

    def _querybuf(self, node, handle, buffer) -> None:
        assert buffer.index < node.count
        buffer.length, buffer.m.offset = self._length(node), buffer.index << 20

    def _owned(self, node, handle) -> None:
        """The kernel gives `EBUSY` to a file that is not the owner of the queue."""
        if node.owner not in (None, handle):
            raise OSError(errno.EBUSY, "another file owns the queue")

    def _qbuf(self, node, handle, buffer) -> None:
        self._owned(node, handle)
        assert buffer.index < node.count and buffer.index not in node.queued, "QBUF of a buffer that is queued"
        with self._condition:
            node.queued.append(buffer.index)
            self._condition.notify_all()

    def _streamon(self, node, handle, kind) -> None:
        self._owned(node, handle)
        if not node.count:  # the kernel refuses a start with no buffers
            raise OSError(errno.EINVAL, "no buffers")
        node.streaming = True
        if not node.meta and node.camera.port is not None:
            self.set_alt(node.camera, node.camera.alt)

    def _streamoff(self, node, handle, kind) -> None:
        self._owned(node, handle)
        self._stop(node)

    def _stop(self, node) -> None:
        node.streaming, node.queued = False, []
        if not node.meta and node.camera.port is not None:
            left = node.camera.alt_after_off
            self.set_alt(node.camera, left.pop(0) if left else 0)

    def _dqbuf(self, node, handle, buffer) -> None:
        self._owned(node, handle)
        with self._condition:
            if not (node.streaming and node.pending and node.queued):
                raise BlockingIOError(errno.EAGAIN, "no buffer")
            index = node.queued.pop(0)
            item = node.pending.pop(0)
            if node.meta:
                sequence, data, stamp, flags = item
            else:
                data, sequence, flags = item.data, item.sequence, item.flags
                self.now_ns = max(self.now_ns, item.arrival_ns)
                stamp = item.arrival_ns - 5_000_000 if item.stamp_ns is None else item.stamp_ns
            node.maps[index].data[:len(data)] = data
            buffer.index, buffer.bytesused, buffer.flags, buffer.sequence = index, len(data), flags, sequence
            buffer.timestamp.tv_sec, buffer.timestamp.tv_usec = stamp // 1_000_000_000, stamp % 1_000_000_000 // 1000
            self._condition.notify_all()

    def _query_ext_ctrl(self, node, handle, query) -> None:
        assert not node.meta, "the metadata node has no control call"
        control = node.camera.controls.get(query.id)
        if control is None:
            raise OSError(errno.EINVAL, "no such control")
        query.minimum, query.maximum, query.step = control.minimum, control.maximum, control.step
        query.default_value, query.flags = control.default, control.flags

    def _items(self, controls):
        return (self.v.v4l2_ext_control * controls.count).from_address(controls.controls)

    def _g_ext_ctrls(self, node, handle, controls) -> None:
        assert not node.meta, "the metadata node has no control call"
        self.control_log.append(("get", tuple(item.id for item in self._items(controls))))
        for index, item in enumerate(self._items(controls)):
            control = node.camera.controls.get(item.id)
            if item.id in self.unreadable:
                controls.error_idx = index
                raise OSError(errno.EIO, "the camera does not answer")
            if control is None:
                controls.error_idx = index
                raise OSError(errno.EINVAL, "no such control")
            stale = node.camera.stale_reads.get(item.id)
            if isinstance(stale, list) and stale[0] > 0:
                stale[0] -= 1
                item.u.value = stale[1]
            else:
                item.u.value = control.value

    def _s_ext_ctrls(self, node, handle, controls) -> None:
        assert not node.meta, "the metadata node has no control call"
        camera = node.camera
        asked = [(item.id, item.u.value) for item in self._items(controls)]
        self.sets.append(asked)
        self.control_log.append(("set", tuple(ident for ident, _ in asked)))
        new = {}
        for index, (ident, value) in enumerate(asked):
            control = camera.controls.get(ident)
            if control is None:
                controls.error_idx = index
                raise OSError(errno.EINVAL, "no such control")
            if ident == abi.CID_EXPOSURE_AUTO and value not in camera.menu_items:
                controls.error_idx = index
                raise OSError(errno.ERANGE, "no such menu item")
            # uvcvideo sends a value outside the range to the camera as it is; the camera of the measurement turned a
            # negative gain into its maximum and reported no error
            new[ident] = control.maximum if value < control.minimum and value < 0 else min(
                max(value, control.minimum), control.maximum)
        for index, (ident, _) in enumerate(asked):  # the check of the driver: nothing of the call is applied
            auto, manual = AUTO_OF.get(ident, (None, None))
            if auto in camera.controls and new.get(auto, camera.controls[auto].value) != manual:
                controls.error_idx = index
                raise OSError(errno.EACCES, "the auto mode of the control is on")
        for ident in sorted(new, key=lambda one: COMMIT_INDEX.get(one, 0)):
            control, value = camera.controls[ident], new[ident]
            if ident == abi.CID_FOCUS_ABSOLUTE and getattr(camera.controls.get(abi.CID_FOCUS_AUTO), "value", 0):
                controls.error_idx = [one for one, _ in asked].index(ident)
                raise OSError(errno.EACCES, "the camera: wrong state")
            if ident in camera.stale_reads and not isinstance(camera.stale_reads[ident], list):
                camera.stale_reads[ident] = [camera.stale_reads[ident], control.value]
            control.value = value
            for slave, (auto, manual) in AUTO_OF.items():
                if ident == auto and slave in camera.controls:
                    camera.controls[slave].flags = 0 if value == manual else abi.CTRL_FLAG_INACTIVE


# ----- systems for a detection child (a `spawn` child gets a function of a module) -----

def two_camera_system() -> FakeV4L2System:
    return FakeV4L2System(FakeCamera(0, serial="S1", port="3-1"), FakeCamera(2, port="3-2"))


def hanging_system() -> FakeV4L2System:
    """`QUERYCAP` of the second camera never returns. The call limit of the child is short."""
    from skellycam.core.camera.capture.v4l2 import detect

    detect.CALL_LIMIT_S = 0.3
    system = two_camera_system()
    system.hang("QUERYCAP", system.cameras[1])
    return system


def hanging_meta_system() -> FakeV4L2System:
    """`QUERYCAP` of the metadata node of the second camera never returns."""
    from skellycam.core.camera.capture.v4l2 import detect

    detect.CALL_LIMIT_S = 0.3
    system = two_camera_system()
    system.hang("QUERYCAP", system.cameras[1], meta=True)
    return system


def other_model_system() -> FakeV4L2System:
    """`two_camera_system` after another model took the port and the node of the second camera."""
    return FakeV4L2System(FakeCamera(0, serial="S1", port="3-1"),
                          FakeCamera(2, port="3-2", vendor="2222", product="bbbb", card="Another model"))


class OtherProgram:
    """Another handle on a node of the camera. Each method gives the errno of its call, or 0."""

    def __init__(self, system: FakeV4L2System, camera: FakeCamera, meta: bool = False):
        self.system, self.v = system, system.v
        self.kind = abi.BUF_TYPE_META_CAPTURE if meta else abi.BUF_TYPE_VIDEO_CAPTURE
        self.handle = system.open(f"/dev/{system.node(camera, meta).name}", 0)

    def call(self, name: str, data) -> int:
        try:
            self.system.ioctl(self.handle, getattr(self.v, f"VIDIOC_{name}"), data)
        except OSError as error:
            return error.errno
        return 0

    def set_control(self, ident: int, value: int) -> int:
        item = self.v.v4l2_ext_control(id=ident)
        item.u.value = value
        return self.call("S_EXT_CTRLS", self.v.v4l2_ext_controls(which=0, count=1, controls=ctypes.addressof(item)))

    def set_format(self, width: int = 640, height: int = 480) -> int:
        wanted = self.v.v4l2_format(type=self.kind)
        if self.kind == abi.BUF_TYPE_META_CAPTURE:
            wanted.fmt.meta.dataformat = abi.META_FMT_UVC
        else:
            wanted.fmt.pix.width, wanted.fmt.pix.height, wanted.fmt.pix.pixelformat = width, height, abi.PIX_FMT_MJPEG
        return self.call("S_FMT", wanted)

    def set_rate(self, numerator: int, denominator: int) -> int:
        wanted = self.v.v4l2_streamparm(type=self.kind)
        wanted.parm.capture.timeperframe.numerator = numerator
        wanted.parm.capture.timeperframe.denominator = denominator
        return self.call("S_PARM", wanted)

    def request_buffers(self, count: int = 0) -> int:
        return self.call("REQBUFS", self.v.v4l2_requestbuffers(count=count, type=self.kind, memory=abi.MEMORY_MMAP))

    def stream_off(self) -> int:
        return self.call("STREAMOFF", ctypes.c_int(self.kind))

    def take_the_lock(self) -> int:
        return self.call("S_PRIORITY", ctypes.c_uint32(RECORD))

    def close(self) -> None:
        self.system.close(self.handle)

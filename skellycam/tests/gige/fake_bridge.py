"""A fake SkellyVision bridge for the GigE tests (specs/gige-capture.md, section 9).

`FakeBridge` is one GigE Vision device on 127.0.0.1 with one stream channel per source. It
answers GVCP on a port that the system chooses, and it sends GVSP JPEG blocks with chunks to the
destination of each channel. The registers, the XML and the wire format are those of the bridge
at skellyvision 28fde30 (src/gev/regs.rs, gvcp.rs and gvsp.rs). The XML file
`data/bridge.xml` is the output of `gige-bridge xml` for the two sources of `DEFAULT_SOURCES`, so
the fake must keep these modes.

The fake has these test controls:

- `device_offset_ns`: the device clock is the host clock (`time.perf_counter_ns`) minus the
  start time plus this offset.
- `drop_once`: a set of (block ID, packet ID) that the first send leaves out. A resend sends them.
- `skip_blocks`: block IDs that the fake does not send. The receiver sees a gap.
- `set_camera_status(source, status)`: 0 is Absent. A source that is not Ready stops its frames.
- `stop()`: closes the device. GVCP does not answer after it.

No camera, no camera frame and no network outside the loopback interface is used.
"""

import contextlib
import dataclasses
import pathlib
import socket
import struct
import threading
import time

import cv2
import numpy as np

XML_PATH = pathlib.Path(__file__).parent / "data" / "bridge.xml"

# GVCP.
KEY = 0x42
FLAG_ACK_REQUIRED = 0x01
FLAG_RESEND_EXTENDED_IDS = 0x10
DISCOVERY, PACKETRESEND = 0x0002, 0x0040
READREG, WRITEREG, READMEM, WRITEMEM = 0x0080, 0x0082, 0x0084, 0x0086
SUCCESS = 0x0000
NOT_IMPLEMENTED = 0x8001
INVALID_PARAMETER = 0x8002
INVALID_ADDRESS = 0x8003
WRITE_PROTECT = 0x8004
BAD_ALIGNMENT = 0x8005
ACCESS_DENIED = 0x8006
MAX_READREG = 135
MAX_READMEM = 536

# Bootstrap registers.
VERSION, DEVICE_MODE, MAC_HIGH, MAC_LOW = 0x0, 0x4, 0x8, 0xC
SUPPORTED_IP_CONFIG, CURRENT_IP_CONFIG = 0x10, 0x14
CURRENT_IP, CURRENT_SUBNET, CURRENT_GATEWAY = 0x24, 0x34, 0x44
STRINGS = {
    "manufacturer": (0x48, 32),
    "model": (0x68, 32),
    "device_version": (0x88, 32),
    "manufacturer_info": (0xA8, 48),
    "serial": (0xD8, 16),
    "user_name": (0xE8, 16),
    "firmware_version": (0x10000, 32),
}
DISCOVERY_DATA_END = 0xF8
XML_URL_0, XML_URL_1, XML_URL_SIZE = 0x200, 0x400, 0x200
NUM_NET_IF, LINK_SPEED = 0x600, 0x670
NUM_MSG_CH, NUM_STREAM_CH, NUM_ACTION = 0x900, 0x904, 0x910
GVCP_CAPABILITY, HEARTBEAT = 0x934, 0x938
TICK_HIGH, TICK_LOW = 0x93C, 0x940
TIMESTAMP_CONTROL, TIMESTAMP_HIGH, TIMESTAMP_LOW = 0x944, 0x948, 0x94C
DISCOVERY_ACK_DELAY, GVCP_CONFIGURATION = 0x950, 0x954
CCP, PRIMARY_APP_PORT, PRIMARY_APP_IP = 0xA00, 0xA04, 0xA14
CCP_EXCLUSIVE, CCP_CONTROL = 0x1, 0x2
CAPABILITY = (1 << 31) | (1 << 30) | (1 << 27) | (1 << 2) | (1 << 1)
TICK_HZ = 1_000_000_000

# Stream channels.
SC_BASE, SC_STRIDE = 0xD00, 0x40
SC_PORT, SC_PACKET_SIZE, SC_PACKET_DELAY = 0x0, 0x4, 0x8
SC_DEST, SC_SOURCE_PORT, SC_CAPABILITY, SC_CONFIGURATION = 0x18, 0x1C, 0x20, 0x24
SCPS_FIRE_TEST, SCPS_DO_NOT_FRAGMENT, SCPS_SIZE_MASK = 1 << 31, 1 << 30, 0xFFFF
MIN_PACKET, MAX_PACKET = 576, 9000
IP_UDP_OVERHEAD, HEADER_LEN = 28, 20

# Feature registers of the bridge.
SOURCE_COUNT, THROUGHPUT_LIMIT, THROUGHPUT_LIMIT_MODE = 0x10040, 0x10044, 0x10048
CHUNK_MODE_ACTIVE, CHUNK_ENABLE_BASE, CHUNK_COUNT = 0x1004C, 0x10050, 5
SOURCE_BASE, SOURCE_STRIDE = 0x20000, 0x1000
S_WIDTH, S_HEIGHT, S_FRAME_RATE, S_EXPOSURE, S_GAIN = 0x00, 0x04, 0x08, 0x10, 0x18
S_EXPOSURE_AUTO, S_PIXEL_FORMAT, S_PAYLOAD_SIZE, S_ACQ_MODE = 0x20, 0x24, 0x28, 0x2C
S_ACQ_START, S_ACQ_STOP, S_COMPRESSION, S_CAMERA_STATUS = 0x30, 0x34, 0x38, 0x3C
S_COUNTERS = (0x40, 0x48, 0x50, 0x58, 0x60)
S_VIDEO_MODE, S_ACQ_STATUS = 0x68, 0x6C
S_EXPOSURE_MIN, S_EXPOSURE_MAX, S_GAIN_MIN, S_GAIN_MAX = 0x70, 0x78, 0x80, 0x88
S_WIDTH_MAX, S_HEIGHT_MAX = 0x90, 0x94
S_MODE_LIST, S_MODE_LIST_LEN = 0x400, 1024
XML_ADDRESS = 0x100000
PIXEL_FORMAT_JPEG = 0x80180001

# Chunks and GVSP.
CHUNK_JPEG, CHUNK_TIMESTAMP, CHUNK_EXPOSURE, CHUNK_GAIN, CHUNK_TS_SOURCE = (
    0xB0000001,
    0xB0000002,
    0xB0000003,
    0xB0000004,
    0xB0000005,
)
PAYLOAD_TYPE_JPEG, PAYLOAD_TYPE_EXTENDED_CHUNK = 0x0006, 0x4000
FORMAT_LEADER, FORMAT_TRAILER, FORMAT_PAYLOAD = 1, 2, 3
EXTENDED_ID_FLAG = 0x80
CAMERA_ABSENT, CAMERA_READY, CAMERA_STREAMING = 0, 1, 2
RESEND_CACHE_BLOCKS = 64


@dataclasses.dataclass
class FakeSourceSpec:
    """The modes and the controls of one source. `modes`: (width, height, rates)."""

    modes: list[tuple[int, int, list[float]]]
    exposure_us: float = 1000.0
    gain: float = 0.0
    exposure_range: tuple[float, float] = (1.0, 1_000_000.0)
    gain_range: tuple[float, float] = (0.0, 100.0)
    ts_source: int = 0


DEFAULT_SOURCES = (
    FakeSourceSpec(modes=[(1280, 720, [120.0, 60.0])]),
    FakeSourceSpec(modes=[(1920, 1080, [60.0])]),
)


@dataclasses.dataclass
class _Source:
    spec: FakeSourceSpec
    width: int
    height: int
    fps: float
    exposure_us: float
    gain: float
    exposure_auto: bool = False
    acquiring: bool = False
    status: int = CAMERA_READY
    pending_high: tuple[int, int] | None = None
    frames_sent: int = 0
    next_block: int = 1
    thread: threading.Thread | None = None


@dataclasses.dataclass
class _Channel:
    host_port: int = 0
    packet_size: int = 1500
    do_not_fragment: bool = False
    packet_delay: int = 0
    dest: int = 0
    sock: socket.socket | None = None


def _rate_text(rate: float) -> str:
    return str(round(rate)) if abs(rate - round(rate)) < 1e-6 else f"{rate:.3f}"


def mode_list_text(spec: FakeSourceSpec) -> str:
    return ";".join(f"{w}x{h}@{','.join(_rate_text(r) for r in rates)}" for w, h, rates in spec.modes)


def _string_word(text: str, size: int, offset: int) -> int:
    data = text.encode()[:size].ljust(size, b"\0")
    return struct.unpack(">I", data[offset : offset + 4])[0]


def _f64_words(value: float) -> tuple[int, int]:
    high, low = struct.unpack(">II", struct.pack(">d", value))
    return high, low


def tiny_jpeg(block_id: int, width: int = 64, height: int = 48) -> bytes:
    """A small synthetic JPEG. A comment segment holds the block ID, so each frame is different."""
    image = np.zeros((height, width, 3), dtype=np.uint8)
    image[:, :, 1] = block_id % 256
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    data = encoded.tobytes()
    comment = f"block {block_id}".encode()
    segment = b"\xff\xfe" + struct.pack(">H", len(comment) + 2) + comment
    return data[:2] + segment + data[2:]


def chunk_payload(jpeg: bytes, chunks: list[tuple[int, bytes]]) -> bytes:
    """The payload of section 2.4 of the bridge spec: the JPEG chunk, then the other chunks."""
    padded = jpeg + b"\0" * (-len(jpeg) % 4)
    out = bytearray(padded + struct.pack(">II", CHUNK_JPEG, len(padded)))
    for chunk_id, data in chunks:
        out += data + struct.pack(">II", chunk_id, len(data))
    return bytes(out)


def _header(block_id: int, status: int, fmt: int, packet_id: int) -> bytes:
    return struct.pack(">HHB3xQI", status, 0, EXTENDED_ID_FLAG | fmt, block_id, packet_id)


def build_block(
    block_id: int, packet_size: int, timestamp: int, payload: bytes, chunks: bool
) -> list[bytes]:
    """The datagrams of one block: the leader, the payload packets and the trailer."""
    payload_type = PAYLOAD_TYPE_JPEG | (PAYLOAD_TYPE_EXTENDED_CHUNK if chunks else 0)
    stride = max(1, packet_size - IP_UDP_OVERHEAD - HEADER_LEN)
    leader = _header(block_id, 0, FORMAT_LEADER, 0) + struct.pack(
        ">BBHQQQI", 0, 0, payload_type, timestamp, len(payload), TICK_HZ, PIXEL_FORMAT_JPEG
    )
    datagrams = [leader]
    packet_id = 1
    for start in range(0, len(payload), stride):
        datagrams.append(_header(block_id, 0, FORMAT_PAYLOAD, packet_id) + payload[start : start + stride])
        packet_id += 1
    trailer = _header(block_id, 0, FORMAT_TRAILER, packet_id) + struct.pack(">HH", 0, payload_type)
    if chunks:
        trailer += struct.pack(">II", len(payload), 0)
    datagrams.append(trailer)
    return datagrams


class FakeBridge:
    """One fake bridge device on 127.0.0.1. Use it as a context manager."""

    def __init__(
        self,
        sources: tuple[FakeSourceSpec, ...] = DEFAULT_SOURCES,
        *,
        serial: str = "FAKE0001",
        model: str = "SkellyVision fake",
        device_offset_ns: int = 0,
        heartbeat_release: bool = True,
    ) -> None:
        self.xml = XML_PATH.read_bytes()
        self.identity = {
            "manufacturer": "FreeMoCap",
            "model": model,
            "device_version": "0.1.0",
            "manufacturer_info": "fake bridge of the SkellyCam tests",
            "serial": serial,
            "user_name": "",
            "firmware_version": "fake",
        }
        self.xml_url = f"Local:gige_bridge.xml;{XML_ADDRESS:x};{len(self.xml):x}"
        self.sources: list[_Source] = []
        for spec in sources:
            width, height, rates = spec.modes[0]
            self.sources.append(
                _Source(spec, width, height, rates[0], spec.exposure_us, spec.gain)
            )
        self.mode_list: list[tuple[int, int, float]] = []
        for spec in sources:
            for width, height, rates in spec.modes:
                for rate in rates:
                    if (width, height, rate) not in self.mode_list:
                        self.mode_list.append((width, height, rate))
        self.channels = [_Channel() for _ in sources]
        self.device_offset_ns = device_offset_ns
        self.heartbeat_release = heartbeat_release
        self.heartbeat_ms = 3000
        self.controller: tuple[tuple[str, int], bool] | None = None
        self.last_controller_packet = time.monotonic()
        self.latched = 0
        self.base_ns = time.perf_counter_ns()
        self.chunk_mode_active = False
        self.chunk_enable = [False] * CHUNK_COUNT
        self.throughput_limit = 900_000_000
        self.throughput_on = True
        self.drop_once: set[tuple[int, int]] = set()
        self.skip_blocks: set[int] = set()
        self.resend_requests: list[tuple[int, int, int, int]] = []
        self.control_writes: list[tuple[int, int]] = []
        self.sent_timestamps: dict[tuple[int, int], int] = {}
        self._cache: dict[tuple[int, int], list[bytes]] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self.gvcp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.gvcp.bind(("127.0.0.1", 0))
        self.gvcp.settimeout(0.05)
        self.port = self.gvcp.getsockname()[1]
        for channel in self.channels:
            channel.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            channel.sock.bind(("127.0.0.1", 0))
        self._thread = threading.Thread(target=self._serve, name="fake-bridge-gvcp", daemon=True)

    # Life.

    def __enter__(self) -> "FakeBridge":
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            for source in self.sources:
                source.acquiring = False
        for source in self.sources:
            if source.thread is not None:
                source.thread.join(timeout=2)
        self._thread.join(timeout=2)
        self.gvcp.close()
        for channel in self.channels:
            if channel.sock is not None:
                channel.sock.close()

    # Test controls.

    def device_time(self) -> int:
        return time.perf_counter_ns() - self.base_ns + self.device_offset_ns

    def host_time_of(self, device_ns: int) -> int:
        return device_ns - self.device_offset_ns + self.base_ns

    def set_camera_status(self, index: int, status: int) -> None:
        with self._lock:
            self.sources[index].status = status

    def source_state(self, index: int) -> _Source:
        return self.sources[index]

    def channel_state(self, index: int) -> _Channel:
        return self.channels[index]

    @property
    def has_controller(self) -> bool:
        return self.controller is not None

    # GVCP.

    def _serve(self) -> None:
        while not self._stop.is_set():
            self._check_heartbeat()
            try:
                data, sender = self.gvcp.recvfrom(2048)
            except (TimeoutError, socket.timeout):
                continue
            except OSError:
                return
            reply = self._handle(data, sender)
            if reply is not None:
                with contextlib.suppress(OSError):
                    self.gvcp.sendto(reply, sender)

    def _check_heartbeat(self) -> None:
        if not self.heartbeat_release:
            return
        with self._lock:
            if self.controller is None:
                return
            if time.monotonic() - self.last_controller_packet > self.heartbeat_ms / 1000:
                self._release_control()

    def _handle(self, data: bytes, sender: tuple[str, int]) -> bytes | None:
        if len(data) < 8 or data[0] != KEY:
            return None
        flags = data[1]
        command, length, req_id = struct.unpack(">HHH", data[2:8])
        payload = data[8 : 8 + length]
        wants_ack = bool(flags & FLAG_ACK_REQUIRED)

        def reply(status: int, body: bytes = b"") -> bytes:
            return struct.pack(">HHHH", status, command + 1, len(body), req_id) + body

        with self._lock:
            if self.controller is not None and self.controller[0] == sender:
                self.last_controller_packet = time.monotonic()
            if command == DISCOVERY:
                body = self._read_mem(0, DISCOVERY_DATA_END)[1]
                return struct.pack(">HHHH", SUCCESS, DISCOVERY + 1, len(body), req_id) + body
            if command == PACKETRESEND:
                self._resend(flags, payload)
                return None
            if command == READREG:
                answer = self._readreg(payload, sender, reply)
            elif command == WRITEREG:
                answer = self._writereg(payload, sender, reply)
            elif command == READMEM:
                answer = self._readmem(payload, sender, reply)
            elif command == WRITEMEM:
                answer = self._writemem(payload, sender, reply)
            else:
                answer = reply(NOT_IMPLEMENTED)
        return answer if wants_ack else None

    def _may_read(self, who: tuple[str, int]) -> bool:
        return self.controller is None or not self.controller[1] or self.controller[0] == who

    def _may_write(self, who: tuple[str, int]) -> bool:
        return self.controller is None or self.controller[0] == who

    def _readreg(self, payload: bytes, sender: tuple[str, int], reply) -> bytes:
        count = len(payload) // 4
        if count == 0 or count > MAX_READREG or len(payload) % 4:
            return reply(INVALID_PARAMETER)
        if not self._may_read(sender):
            return reply(ACCESS_DENIED)
        values = bytearray()
        status = SUCCESS
        for (address,) in struct.iter_unpack(">I", payload):
            if address % 4:
                status = BAD_ALIGNMENT
                break
            result = self._read_u32(address)
            if isinstance(result, tuple):
                status = result[0]
                break
            values += struct.pack(">I", result)
        return reply(status, bytes(values))

    def _writereg(self, payload: bytes, sender: tuple[str, int], reply) -> bytes:
        count = len(payload) // 8
        if count == 0 or count > MAX_READREG or len(payload) % 8:
            return reply(INVALID_PARAMETER, b"\0\0\0\0")
        done = 0
        status = SUCCESS
        for address, value in struct.iter_unpack(">II", payload):
            if address == CCP:
                error = self._write_ccp(sender, value)
            elif address % 4:
                error = BAD_ALIGNMENT
            elif not self._may_write(sender):
                error = ACCESS_DENIED
            else:
                error = self._write_u32(address, value)
            if error:
                status = error
                break
            done += 1
        return reply(status, struct.pack(">HH", 0, done))

    def _readmem(self, payload: bytes, sender: tuple[str, int], reply) -> bytes:
        if len(payload) < 8:
            return reply(INVALID_PARAMETER)
        address, _, count = struct.unpack(">IHH", payload[:8])
        head = struct.pack(">I", address)
        if count == 0 or count > MAX_READMEM or count % 4:
            return reply(INVALID_PARAMETER, head)
        if not self._may_read(sender):
            return reply(ACCESS_DENIED, head)
        status, data = self._read_mem(address, count)
        return reply(status, head + data if status == SUCCESS else head)

    def _writemem(self, payload: bytes, sender: tuple[str, int], reply) -> bytes:
        if len(payload) < 8 or len(payload) - 4 > MAX_READMEM:
            return reply(INVALID_PARAMETER, b"\0\0\0\0")
        address = struct.unpack(">I", payload[:4])[0]
        data = payload[4:]
        if not self._may_write(sender) or (address <= CCP < address + len(data)):
            return reply(ACCESS_DENIED, b"\0\0\0\0")
        if address % 4 or len(data) % 4:
            return reply(BAD_ALIGNMENT, b"\0\0\0\0")
        for i in range(len(data) // 4):
            error = self._write_u32(address + 4 * i, struct.unpack(">I", data[4 * i : 4 * i + 4])[0])
            if error:
                return reply(error, b"\0\0\0\0")
        return reply(SUCCESS, struct.pack(">HH", 0, len(data)))

    def _write_ccp(self, sender: tuple[str, int], value: int) -> int:
        wants = bool(value & (CCP_CONTROL | CCP_EXCLUSIVE))
        if self.controller is not None and self.controller[0] != sender:
            return ACCESS_DENIED
        if self.controller is not None and not wants:
            self._release_control()
            return SUCCESS
        if not wants:
            return SUCCESS
        self.controller = (sender, bool(value & CCP_EXCLUSIVE))
        self.last_controller_packet = time.monotonic()
        return SUCCESS

    def _release_control(self) -> None:
        self.controller = None
        for source in self.sources:
            source.acquiring = False
        for channel in self.channels:
            channel.host_port = 0

    # Registers.

    def _read_mem(self, address: int, count: int) -> tuple[int, bytes]:
        padded = len(self.xml) + (-len(self.xml) % 4)
        if XML_ADDRESS <= address < XML_ADDRESS + max(padded, 1):
            start = address - XML_ADDRESS
            if start + count > padded:
                return INVALID_ADDRESS, b""
            return SUCCESS, self.xml[start : start + count].ljust(count, b"\0")
        if address % 4 or count % 4:
            return BAD_ALIGNMENT, b""
        out = bytearray()
        for i in range(count // 4):
            result = self._read_u32(address + 4 * i)
            if isinstance(result, tuple):
                return result[0], b""
            out += struct.pack(">I", result)
        return SUCCESS, bytes(out)

    def _read_u32(self, address: int) -> int | tuple[int]:
        n = len(self.sources)
        for key, (base, size) in STRINGS.items():
            if base <= address < base + size:
                return _string_word(self.identity[key], size, address - base)
        if XML_URL_0 <= address < XML_URL_0 + XML_URL_SIZE:
            return _string_word(self.xml_url, XML_URL_SIZE, address - XML_URL_0)
        if XML_URL_1 <= address < XML_URL_1 + XML_URL_SIZE:
            return 0
        fixed = {
            VERSION: 0x00020000,
            DEVICE_MODE: 0x80000001,
            MAC_HIGH: 0x00000200,
            MAC_LOW: 0x00000001,
            SUPPORTED_IP_CONFIG: 6,
            CURRENT_IP_CONFIG: 6,
            CURRENT_IP: 0x7F000001,
            CURRENT_SUBNET: 0xFF000000,
            CURRENT_GATEWAY: 0,
            NUM_NET_IF: 1,
            LINK_SPEED: 1000,
            NUM_MSG_CH: 0,
            NUM_STREAM_CH: n,
            NUM_ACTION: 0,
            GVCP_CAPABILITY: CAPABILITY,
            HEARTBEAT: self.heartbeat_ms,
            TICK_HIGH: TICK_HZ >> 32,
            TICK_LOW: TICK_HZ & 0xFFFFFFFF,
            TIMESTAMP_HIGH: self.latched >> 32,
            TIMESTAMP_LOW: self.latched & 0xFFFFFFFF,
            DISCOVERY_ACK_DELAY: 0,
            GVCP_CONFIGURATION: 0,
            SOURCE_COUNT: n,
            THROUGHPUT_LIMIT: self.throughput_limit,
            THROUGHPUT_LIMIT_MODE: int(self.throughput_on),
            CHUNK_MODE_ACTIVE: int(self.chunk_mode_active),
        }
        if address in fixed:
            return fixed[address]
        if address in (0x18, 0x1C, 0x20, 0x28, 0x2C, 0x30, 0x38, 0x3C, 0x40):
            return 0
        if address == CCP:
            if self.controller is None:
                return 0
            return CCP_CONTROL | (CCP_EXCLUSIVE if self.controller[1] else 0)
        if address == PRIMARY_APP_PORT:
            return self.controller[0][1] if self.controller else 0
        if address == PRIMARY_APP_IP:
            if self.controller is None:
                return 0
            return struct.unpack(">I", socket.inet_aton(self.controller[0][0]))[0]
        if CHUNK_ENABLE_BASE <= address < CHUNK_ENABLE_BASE + 4 * CHUNK_COUNT:
            return int(self.chunk_enable[(address - CHUNK_ENABLE_BASE) // 4])
        if SC_BASE <= address < SC_BASE + n * SC_STRIDE:
            return self._read_channel((address - SC_BASE) // SC_STRIDE, (address - SC_BASE) % SC_STRIDE)
        if SOURCE_BASE <= address < SOURCE_BASE + n * SOURCE_STRIDE:
            return self._read_source(
                (address - SOURCE_BASE) // SOURCE_STRIDE, (address - SOURCE_BASE) % SOURCE_STRIDE
            )
        return (INVALID_ADDRESS,)

    def _read_channel(self, index: int, offset: int) -> int | tuple[int]:
        channel = self.channels[index]
        assert channel.sock is not None
        values = {
            SC_PORT: channel.host_port,
            SC_PACKET_SIZE: channel.packet_size | (SCPS_DO_NOT_FRAGMENT if channel.do_not_fragment else 0),
            SC_PACKET_DELAY: channel.packet_delay,
            SC_DEST: channel.dest,
            SC_SOURCE_PORT: channel.sock.getsockname()[1],
            SC_CAPABILITY: 1,
            SC_CONFIGURATION: 0,
        }
        return values.get(offset, (INVALID_ADDRESS,))

    def _read_source(self, index: int, offset: int) -> int | tuple[int]:
        source = self.sources[index]
        spec = source.spec
        if S_MODE_LIST <= offset < S_MODE_LIST + S_MODE_LIST_LEN:
            return _string_word(mode_list_text(spec), S_MODE_LIST_LEN, offset - S_MODE_LIST)
        floats = {
            S_FRAME_RATE: source.fps,
            S_EXPOSURE: source.exposure_us,
            S_GAIN: source.gain,
            S_EXPOSURE_MIN: spec.exposure_range[0],
            S_EXPOSURE_MAX: spec.exposure_range[1],
            S_GAIN_MIN: spec.gain_range[0],
            S_GAIN_MAX: spec.gain_range[1],
        }
        for base, value in floats.items():
            if offset in (base, base + 4):
                return _f64_words(value)[offset - base == 4]
        counters = dict.fromkeys(S_COUNTERS, 0)
        counters[0x40] = counters[0x48] = source.frames_sent
        for base, value in counters.items():
            if offset == base:
                return value >> 32
            if offset == base + 4:
                return value & 0xFFFFFFFF
        mode = (source.width, source.height, source.fps)
        values = {
            S_WIDTH: source.width,
            S_HEIGHT: source.height,
            S_EXPOSURE_AUTO: 2 if source.exposure_auto else 0,
            S_PIXEL_FORMAT: PIXEL_FORMAT_JPEG,
            S_PAYLOAD_SIZE: source.width * source.height * 2 + 4096,
            S_ACQ_MODE: 0,
            S_ACQ_START: 0,
            S_ACQ_STOP: 0,
            S_COMPRESSION: 1,
            S_CAMERA_STATUS: (
                CAMERA_STREAMING if source.acquiring and source.status == CAMERA_READY else source.status
            ),
            S_VIDEO_MODE: self.mode_list.index(mode) if mode in self.mode_list else 0,
            S_ACQ_STATUS: int(source.acquiring),
            S_WIDTH_MAX: max(m[0] for m in spec.modes),
            S_HEIGHT_MAX: max(m[1] for m in spec.modes),
        }
        return values.get(offset, (INVALID_ADDRESS,))

    def _write_u32(self, address: int, value: int) -> int:
        n = len(self.sources)
        if address == HEARTBEAT:
            self.heartbeat_ms = min(max(value, 500), 600_000)
        elif address == TIMESTAMP_CONTROL:
            if value & 1:
                self.base_ns = time.perf_counter_ns() + self.device_offset_ns
            if value & 2:
                self.latched = self.device_time()
        elif address == GVCP_CONFIGURATION:
            pass
        elif address == THROUGHPUT_LIMIT:
            self.throughput_limit = min(max(value, 1_000_000), 0xFFFFFFFF)
        elif address == THROUGHPUT_LIMIT_MODE:
            self.throughput_on = value != 0
        elif address == CHUNK_MODE_ACTIVE:
            self.chunk_mode_active = value != 0
        elif CHUNK_ENABLE_BASE <= address < CHUNK_ENABLE_BASE + 4 * CHUNK_COUNT:
            self.chunk_enable[(address - CHUNK_ENABLE_BASE) // 4] = value != 0
        elif SC_BASE <= address < SC_BASE + n * SC_STRIDE:
            return self._write_channel((address - SC_BASE) // SC_STRIDE, (address - SC_BASE) % SC_STRIDE, value)
        elif SOURCE_BASE <= address < SOURCE_BASE + n * SOURCE_STRIDE:
            return self._write_source(
                (address - SOURCE_BASE) // SOURCE_STRIDE, (address - SOURCE_BASE) % SOURCE_STRIDE, value
            )
        else:
            return WRITE_PROTECT if not isinstance(self._read_u32(address), tuple) else INVALID_ADDRESS
        self.control_writes.append((address, value))
        return SUCCESS

    def _write_channel(self, index: int, offset: int, value: int) -> int:
        channel = self.channels[index]
        self.control_writes.append((SC_BASE + index * SC_STRIDE + offset, value))
        if offset == SC_PORT:
            channel.host_port = value & 0xFFFF
        elif offset == SC_PACKET_SIZE:
            asked = value & SCPS_SIZE_MASK
            size = min(max(asked, MIN_PACKET), MAX_PACKET)
            channel.packet_size = size
            channel.do_not_fragment = bool(value & SCPS_DO_NOT_FRAGMENT)
            if value & SCPS_FIRE_TEST and asked == size:
                self._send(index, self._test_packet(size))
        elif offset == SC_PACKET_DELAY:
            channel.packet_delay = value
        elif offset == SC_DEST:
            channel.dest = value
        elif offset == SC_CONFIGURATION:
            pass
        elif offset in (SC_SOURCE_PORT, SC_CAPABILITY):
            return WRITE_PROTECT
        else:
            return INVALID_ADDRESS
        return SUCCESS

    def _write_source(self, index: int, offset: int, value: int) -> int:
        source = self.sources[index]
        spec = source.spec
        self.control_writes.append((SOURCE_BASE + index * SOURCE_STRIDE + offset, value))
        for base in (S_FRAME_RATE, S_EXPOSURE, S_GAIN):
            if offset == base:
                source.pending_high = (base, value)
                return SUCCESS
            if offset == base + 4:
                if source.pending_high is not None and source.pending_high[0] == base:
                    high = source.pending_high[1]
                else:
                    current = {S_FRAME_RATE: source.fps, S_EXPOSURE: source.exposure_us}.get(base, source.gain)
                    high = _f64_words(current)[0]
                source.pending_high = None
                number = struct.unpack(">d", struct.pack(">II", high, value))[0]
                return self._set_float(source, base, number)
        sizes = [(w, h) for w, h, _ in spec.modes]
        if offset in (S_WIDTH, S_HEIGHT, S_VIDEO_MODE) and source.acquiring:
            return ACCESS_DENIED
        if offset == S_WIDTH:
            if value not in [w for w, _ in sizes]:
                return INVALID_PARAMETER
            source.width = value
            if (value, source.height) not in sizes:
                source.height = next(h for w, h in sizes if w == value)
            self._fix_rate(source)
        elif offset == S_HEIGHT:
            if (source.width, value) not in sizes:
                return INVALID_PARAMETER
            source.height = value
            self._fix_rate(source)
        elif offset == S_VIDEO_MODE:
            if value >= len(self.mode_list):
                return INVALID_PARAMETER
            width, height, rate = self.mode_list[value]
            if not any(w == width and h == height and rate in rates for w, h, rates in spec.modes):
                return INVALID_PARAMETER
            source.width, source.height, source.fps = width, height, rate
        elif offset == S_EXPOSURE_AUTO:
            if value not in (0, 2):
                return INVALID_PARAMETER
            source.exposure_auto = value == 2
        elif offset == S_ACQ_MODE:
            return SUCCESS if value == 0 else INVALID_PARAMETER
        elif offset == S_ACQ_START:
            if value and not source.acquiring:
                source.acquiring = True
                source.thread = threading.Thread(
                    target=self._send_frames, args=(index,), name=f"fake-bridge-source-{index}", daemon=True
                )
                source.thread.start()
        elif offset == S_ACQ_STOP:
            if value:
                source.acquiring = False
        else:
            return WRITE_PROTECT if not isinstance(self._read_source(index, offset), tuple) else INVALID_ADDRESS
        return SUCCESS

    def _rates(self, source: _Source) -> list[float]:
        for width, height, rates in source.spec.modes:
            if (width, height) == (source.width, source.height):
                return rates
        return []

    def _fix_rate(self, source: _Source) -> None:
        rates = self._rates(source)
        if rates:
            source.fps = min(rates, key=lambda rate: abs(rate - source.fps))

    def _set_float(self, source: _Source, base: int, value: float) -> int:
        if value != value or value in (float("inf"), float("-inf")):
            return INVALID_PARAMETER
        if base == S_FRAME_RATE:
            if source.acquiring:
                return ACCESS_DENIED
            rates = self._rates(source)
            if not any(abs(rate - value) < 0.01 for rate in rates):
                return INVALID_PARAMETER
            source.fps = min(rates, key=lambda rate: abs(rate - value))
        elif base == S_EXPOSURE:
            low, high = source.spec.exposure_range
            if not low <= value <= high:
                return INVALID_PARAMETER
            source.exposure_us = value
        else:
            low, high = source.spec.gain_range
            if not low <= value <= high:
                return INVALID_PARAMETER
            source.gain = value
        return SUCCESS

    # GVSP.

    def _test_packet(self, packet_size: int) -> bytes:
        return _header(0, 0, FORMAT_PAYLOAD, 0).ljust(max(packet_size - IP_UDP_OVERHEAD, HEADER_LEN), b"\0")

    def _send(self, index: int, datagram: bytes) -> None:
        channel = self.channels[index]
        if channel.host_port == 0 or channel.dest == 0 or channel.sock is None:
            return
        address = socket.inet_ntoa(struct.pack(">I", channel.dest))
        with contextlib.suppress(OSError):
            channel.sock.sendto(datagram, (address, channel.host_port))

    def _chunks(self, source: _Source, timestamp: int) -> list[tuple[int, bytes]]:
        if not self.chunk_mode_active:
            return []
        chunks: list[tuple[int, bytes]] = []
        if self.chunk_enable[0]:
            chunks.append((CHUNK_TIMESTAMP, struct.pack(">Q", timestamp)))
        if self.chunk_enable[1]:
            chunks.append((CHUNK_EXPOSURE, struct.pack(">d", source.exposure_us)))
        if self.chunk_enable[2]:
            chunks.append((CHUNK_GAIN, struct.pack(">d", source.gain)))
        if self.chunk_enable[3]:
            chunks.append((CHUNK_TS_SOURCE, struct.pack(">I", source.spec.ts_source)))
        return chunks

    def _send_frames(self, index: int) -> None:
        source = self.sources[index]
        next_at = time.perf_counter()
        while not self._stop.is_set():
            with self._lock:
                if not source.acquiring:
                    return
                period = 1.0 / source.fps
                sendable = source.status == CAMERA_READY
                block_id = source.next_block
                if sendable:
                    source.next_block += 1
            next_at += period
            if sendable:
                self._send_block(index, block_id)
            delay = next_at - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            else:
                next_at = time.perf_counter()

    def _send_block(self, index: int, block_id: int) -> None:
        source = self.sources[index]
        channel = self.channels[index]
        exposure_ns = int(source.exposure_us * 1000)
        timestamp = self.device_time() - exposure_ns
        with self._lock:
            chunks = self._chunks(source, timestamp)
            packet_size = channel.packet_size
            self.sent_timestamps[(index, block_id)] = timestamp
        jpeg = tiny_jpeg(block_id)
        payload = chunk_payload(jpeg, chunks) if chunks else jpeg
        datagrams = build_block(block_id, packet_size, timestamp, payload, bool(chunks))
        with self._lock:
            source.frames_sent += 1
            if block_id in self.skip_blocks:  # a lost block: a resend cannot bring it back
                return
            self._cache[(index, block_id)] = datagrams
            stale = [key for key in self._cache if key[0] == index and key[1] <= block_id - RESEND_CACHE_BLOCKS]
            for key in stale:
                del self._cache[key]
            dropped = {packet_id for block, packet_id in self.drop_once if block == block_id}
        for packet_id, datagram in enumerate(datagrams):
            if packet_id in dropped:
                continue
            self._send(index, datagram)

    def _resend(self, flags: int, payload: bytes) -> None:
        if flags & FLAG_RESEND_EXTENDED_IDS:
            if len(payload) < 20:
                return
            channel = struct.unpack(">H", payload[:2])[0]
            first, last = struct.unpack(">II", payload[4:12])
            block_id = struct.unpack(">Q", payload[12:20])[0]
        else:
            if len(payload) < 12:
                return
            channel, block_id = struct.unpack(">HH", payload[:4])
            first, last = (v & 0xFFFFFF for v in struct.unpack(">II", payload[4:12]))
        self.resend_requests.append((channel, block_id, first, last))
        datagrams = self._cache.get((channel, block_id))
        if datagrams is None or channel >= len(self.channels):
            return
        for packet_id in range(first, min(last, len(datagrams) - 1) + 1):
            self._send(channel, datagrams[packet_id])

"""The GigE broker of the server process (specs/gige-capture.md 3, 4 and 6).

The broker holds GVCP control of each GigE device that a camera group uses. Each camera process with a GigE source
calls it over a `multiprocessing.connection` on 127.0.0.1 with a random key. The broker sets the mode, the controls,
the chunks and the destination of a source, starts and stops its acquisition, and keeps the clock fit of its device.
"""
import logging
import os
import secrets
import socket
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from multiprocessing.connection import Client, Connection, Listener
from typing import Any, Callable

from skellycam.core.camera.capture.gige.chunks import ChunkMap, chunk_map, to_wire
from skellycam.core.camera.capture.gige.clock_sync import (
    BURST_INTERVAL_S,
    BURST_PERIOD_S,
    BURST_SAMPLES,
    ClockModel,
    LatchSample,
    ticks_to_ns,
)
from skellycam.core.camera.capture.source import BOUNDED_CALL_LIMIT_S, CaptureFailure

logger = logging.getLogger(__name__)

ENV = "SKELLYCAM_GIGE_BROKER"  # 3.1 item 3: "host:port:key in hex"
BACKEND = "gige"
DEFAULT_TICK_HZ = 1_000_000_000
STATUS_CHECK_AFTER_S = 2.0  # 5.3 item 1


@dataclass(frozen=True)
class GigeMode:
    width: int
    height: int
    fps: float


@dataclass(frozen=True)
class GigeSourceInfo:
    """One source of a device: one camera of skellycam (4.2)."""
    camera_id: str
    path: str
    name: str
    index: int
    modes: tuple[GigeMode, ...]
    serial: str


def source_path(serial: str, index: int) -> str:
    return f"gige/{serial}/{index}"


def camera_id_of(path: str) -> str:
    """The 4-hex digest of the path, as `CameraDeviceInfo.camera_id` (4.2)."""
    import hashlib
    digest = hashlib.sha256(path.encode()).digest()
    return format(int.from_bytes(digest[:2], "big"), "04x")


def parse_mode_list(text: str) -> list[GigeMode]:
    """4.3: "WxH@fps,fps;WxH@fps". A part that does not parse is left out."""
    modes = []
    for part in text.replace("\x00", "").split(";"):
        part = part.strip()
        if "x" not in part or "@" not in part:
            continue
        size, rates = part.split("@", 1)
        try:
            width, height = (int(v) for v in size.lower().split("x", 1))
            for rate in rates.split(","):
                if rate.strip():
                    modes.append(GigeMode(width, height, float(rate)))
        except ValueError:
            continue
    return modes


def host_ip_for(device_ip: str) -> str:
    """The address of this host that reaches the device: the local end of a connected UDP socket. Nothing is
    sent."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect((device_ip, 3956))
        return probe.getsockname()[0]
    finally:
        probe.close()


def _ip_to_int(ip: str) -> int:
    return int.from_bytes(socket.inet_aton(ip), "big")


def _failure(stage: str, reason: str, code: str) -> CaptureFailure:
    return CaptureFailure(stage, reason, code=code)


@dataclass
class _Device:
    info: Any  # viva_genicam.GigeDeviceInfo
    serial: str
    model: str
    sources: list[GigeSourceInfo]
    xml: str = ""
    camera: Any = None  # viva_genicam.Camera while a source is open
    lock: threading.RLock = field(default_factory=threading.RLock)
    open_sources: set[int] = field(default_factory=set)
    packet_sizes: dict[int, int] = field(default_factory=dict)
    clock: ClockModel = field(default_factory=ClockModel)
    chunks: ChunkMap = field(default_factory=dict)
    features: set[str] = field(default_factory=set)
    tick_hz: int = DEFAULT_TICK_HZ
    next_burst: float = 0.0
    latch_failures: int = 0
    ptp_status: str | None = None  # 6.5; None: the device has no PTP features, or it was not read yet
    ptp_locked: bool = False
    ptp_losses: int = 0
    ptp_lost_ns: deque = field(default_factory=lambda: deque(maxlen=100))  # the host times of the newest losses


class GigeBroker:
    """See the module text. `connect(info, exclusive)` and `read_info(info)` are the viva calls; a test gives its
    own."""

    def __init__(self, connect: Callable | None = None, clock_ns: Callable[[], int] = time.perf_counter_ns):
        self._connect = connect or _viva_connect
        self._clock_ns = clock_ns
        self._devices: dict[str, _Device] = {}  # serial -> device
        self._sources: dict[str, tuple[str, int]] = {}  # camera ID -> (serial, index)
        self._lock = threading.Lock()
        self._listener: Listener | None = None
        self._key = secrets.token_bytes(32)
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self.address: tuple[str, int] | None = None

    # ----- life (3.1) -----

    def start(self) -> str:
        """Listen on 127.0.0.1, put the address in the environment of the camera processes that start later."""
        if self._listener is not None:
            return os.environ[ENV]
        self._listener = Listener(("127.0.0.1", 0), authkey=self._key)
        self.address = self._listener.address
        value = f"{self.address[0]}:{self.address[1]}:{self._key.hex()}"
        os.environ[ENV] = value
        for target, name in ((self._accept_loop, "gige-broker-accept"), (self._sync_loop, "gige-broker-clock")):
            thread = threading.Thread(target=target, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)
        return value

    def stop(self) -> None:
        """3.5 item 2: stop each acquisition and release each device."""
        self._stop.set()
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
        for device in list(self._devices.values()):
            with device.lock:
                for index in list(device.open_sources):
                    self._stop_source(device, index)
                self._release(device)
        if os.environ.get(ENV, "").startswith(f"{self.address[0]}:{self.address[1]}:" if self.address else "\0"):
            del os.environ[ENV]

    # ----- devices (4) -----

    def add_device(self, info, sources: list[GigeSourceInfo], serial: str, model: str, xml: str = "") -> None:
        """A device that discovery found, with its sources (4.1 item 3). A known device keeps its state."""
        with self._lock:
            device = self._devices.get(serial)
            if device is None:
                device = _Device(info=info, serial=serial, model=model, sources=sources, xml=xml)
                self._devices[serial] = device
            else:
                device.info, device.sources = info, sources
                device.xml = xml or device.xml
            for source in sources:
                self._sources[source.camera_id] = (serial, source.index)

    def sources(self) -> list[GigeSourceInfo]:
        with self._lock:
            return [s for d in self._devices.values() for s in d.sources]

    def drop_device(self, serial: str) -> None:
        """5.3 item 3: a device that does not answer. The next detection finds it again."""
        with self._lock:
            device = self._devices.pop(serial, None)
            self._sources = {k: v for k, v in self._sources.items() if v[0] != serial}
        if device is not None:
            with device.lock:
                device.open_sources.clear()
                self._release(device)

    def _find(self, camera_id: str) -> tuple[_Device, int]:
        with self._lock:
            where = self._sources.get(camera_id)
            device = self._devices.get(where[0]) if where else None
        if device is None:
            raise _failure("open", f"no GigE source has the camera ID {camera_id}", "not-found")
        return device, where[1]

    # ----- connection to the camera processes -----

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn = self._listener.accept()
            except (OSError, EOFError):
                if self._stop.is_set():
                    return
                continue
            except Exception as error:  # a wrong key: multiprocessing.AuthenticationError
                logger.warning(f"GigE broker: a connection failed: {error}")
                continue
            thread = threading.Thread(target=self._serve, args=(conn,), name="gige-broker-conn", daemon=True)
            thread.start()

    def _serve(self, conn: Connection) -> None:
        with conn:
            while not self._stop.is_set():
                try:
                    name, args = conn.recv()
                except (EOFError, OSError):
                    return
                try:
                    result = ("ok", self.call(name, **args))
                except CaptureFailure as failure:
                    result = ("failure", failure)
                except Exception as error:  # an error of the broker itself goes back as a failure
                    logger.exception(f"GigE broker: call {name} failed")
                    result = ("failure", _failure("open", f"GigE broker: {type(error).__name__}: {error}", "open-failed"))
                try:
                    conn.send(result)
                except (OSError, EOFError):
                    return

    def call(self, name: str, **args):
        """3.2: the calls of a GigE source."""
        handler = {"owns": self.owns, "open": self.open_source, "start": self.start_source,
                   "set_controls": self.set_controls,
                   "fit": self.fit, "close": self.close_source, "diagnostics": self.diagnostics,
                   "status": self.status}.get(name)
        if handler is None:
            raise _failure("open", f"GigE broker: unknown call {name}", "open-failed")
        return handler(**args)

    def owns(self, camera_id: str) -> bool:
        with self._lock:
            return camera_id in self._sources

    # ----- open and close of a source (3.3) -----

    def _ensure_camera(self, device: _Device) -> Any:
        if device.camera is None:
            try:
                device.camera = self._connect(device.info, True)
            except Exception as error:
                raise _failure("open", f"GigE device {device.serial} refused control: {error}", "camera-in-use") from error
            device.xml = device.xml or device.camera.xml
            device.chunks = chunk_map(device.xml)
            device.features = _feature_names(device.camera)
            if "GevTimestampTickFrequency" in device.features:
                try:
                    device.tick_hz = int(device.camera.get_integer("GevTimestampTickFrequency")) or DEFAULT_TICK_HZ
                except Exception:
                    device.tick_hz = DEFAULT_TICK_HZ
            device.clock.reset()
        return device.camera

    def _select(self, device: _Device, index: int) -> None:
        if "SourceSelector" in device.features:
            device.camera.set_enum("SourceSelector", f"Source{index}")

    def open_source(self, camera_id: str, width: int, height: int, fps: float, exposure_us: float | None = None,
                    exposure_auto: bool = False, gain: float | None = None) -> dict:
        """3.3 steps 1 to 4: mode, controls, chunks and packet size. The GigE source then binds its socket with the
        packet size and calls `start`."""
        device, index = self._find(camera_id)
        with device.lock:
            self._ensure_camera(device)
            try:
                if index in device.open_sources:  # a reopen: stop first
                    self._stop_source(device, index)
                self._select(device, index)
                self._set_mode(device, index, width, height, fps)
                controls = self._apply_controls(device, index, exposure_us, exposure_auto, gain)
                self._enable_chunks(device)
                packet_size = self._packet_size(device, index)
                stream_port = self._camera_stream_port(device, index)
                opened = self._read_mode(device, index)
            except CaptureFailure:
                raise
            except Exception as error:
                raise _failure("open", f"GigE source {index} of {device.serial}: {error}", "open-failed") from error
        return {"width": opened.width, "height": opened.height, "fps": opened.fps, "packet_size": packet_size,
                "tick_hz": device.tick_hz, "chunks": to_wire(device.chunks), "controls": controls,
                "device_ip": device.info.ip, "control_port": getattr(device.info, "control_port", 3956),
                "channel": index, "camera_stream_port": stream_port, "path": source_path(device.serial, index)}

    def start_source(self, camera_id: str, stream_port: int) -> dict:
        """3.3 steps 5 and 6: the destination of the stream channel, then `AcquisitionStart`. A burst of latch
        samples follows (6.2 item 4)."""
        device, index = self._find(camera_id)
        with device.lock:
            if device.camera is None:
                raise _failure("start stream", f"GigE source {index} of {device.serial} is not open", "open-failed")
            try:
                self._set_destination(device, index, stream_port)
                self._select(device, index)
                device.camera.execute("AcquisitionStart")
            except Exception as error:
                raise _failure("start stream", f"GigE source {index} of {device.serial}: {error}",
                               "open-failed") from error
            device.open_sources.add(index)
        if device.clock.fit is None or time.monotonic() >= device.next_burst:
            self._burst(device)
        return {"fit": device.clock.fit.as_tuple() if device.clock.fit else None}

    def _set_mode(self, device: _Device, index: int, width: int, height: int, fps: float) -> None:
        cam = device.camera
        if fps <= 0:  # "auto" (windows-capture.md 7.5): the highest rate of the size
            rates = [m.fps for m in self._source_info(device, index).modes if (m.width, m.height) == (width, height)]
            fps = max(rates) if rates else float(cam.get_float("AcquisitionFrameRate"))
        if "BridgeVideoMode" in device.features:
            wanted = None
            for entry in cam.enum_entries("BridgeVideoMode"):
                mode = _parse_mode_entry(entry)
                if mode and mode.width == width and mode.height == height and abs(mode.fps - fps) < 0.01:
                    wanted = entry
                    break
            if wanted is None:
                raise _failure("open", f"source {index} has no mode {width}x{height}@{fps:g}", "no-mode")
            try:
                cam.set_enum("BridgeVideoMode", wanted)
            except Exception as error:
                raise _failure("open", f"source {index} refused {wanted}: {error}", "no-mode") from error
            return
        try:
            cam.set_integer("Width", width)
            cam.set_integer("Height", height)
            cam.set_float("AcquisitionFrameRate", float(fps))
        except Exception as error:
            raise _failure("open", f"source {index} refused {width}x{height}@{fps:g}: {error}", "no-mode") \
                from error

    @staticmethod
    def _source_info(device: _Device, index: int) -> GigeSourceInfo:
        for source in device.sources:
            if source.index == index:
                return source
        raise _failure("open", f"device {device.serial} has no source {index}", "not-found")

    def _read_mode(self, device: _Device, index: int) -> GigeMode:
        cam = device.camera
        self._select(device, index)
        return GigeMode(int(cam.get_integer("Width")), int(cam.get_integer("Height")),
                        float(cam.get_float("AcquisitionFrameRate")))

    def _enable_chunks(self, device: _Device) -> None:
        cam = device.camera
        if not device.chunks or "ChunkModeActive" not in device.features:
            return
        cam.set_bool("ChunkModeActive", True)
        entries = set(cam.enum_entries("ChunkSelector")) if "ChunkSelector" in device.features else set()
        for name in device.chunks:
            entry = name.removeprefix("Chunk")
            if entry in entries:
                cam.set_enum("ChunkSelector", entry)
                cam.set_bool("ChunkEnable", True)

    def _packet_size(self, device: _Device, index: int) -> int:
        """3.4: the packet size test of viva on a short stream of the channel. The size that the device then has
        is the size of the source."""
        cam = device.camera
        try:
            probe = cam.stream(auto_packet_size=True, channel=index, resend=False)
            probe.close()
        except Exception as error:
            logger.warning(f"GigE source {index} of {device.serial}: the packet size test failed: {error}")
        cam.set_integer("GevStreamChannelSelector", index)
        size = int(cam.get_integer("GevSCPSPacketSize")) & 0xFFFF
        device.packet_sizes[index] = size
        return size

    @staticmethod
    def _camera_stream_port(device: _Device, index: int) -> int:
        """3.6: the port that the channel sends from (`GevSCSP`), 0 when the device does not give it."""
        if "GevSCSP" not in device.features:
            return 0
        device.camera.set_integer("GevStreamChannelSelector", index)
        return int(device.camera.get_integer("GevSCSP")) & 0xFFFF

    def _set_destination(self, device: _Device, index: int, port: int) -> None:
        cam = device.camera
        cam.set_integer("GevStreamChannelSelector", index)
        cam.set_integer("GevSCDA", _ip_to_int(host_ip_for(device.info.ip)))
        cam.set_integer("GevSCPHostPort", int(port))
        if "GevSCPD" in device.features:
            cam.set_integer("GevSCPD", 0)

    def _stop_source(self, device: _Device, index: int) -> None:
        cam = device.camera
        if cam is None:
            return
        try:
            self._select(device, index)
            cam.execute("AcquisitionStop")
            cam.set_integer("GevStreamChannelSelector", index)
            cam.set_integer("GevSCPHostPort", 0)
        except Exception as error:
            logger.warning(f"GigE source {index} of {device.serial}: the stop failed: {error}")
        device.open_sources.discard(index)

    def close_source(self, camera_id: str) -> None:
        """3.2 `close`; 3.5 item 1: the close of the last source releases control."""
        try:
            device, index = self._find(camera_id)
        except CaptureFailure:
            return None
        with device.lock:
            self._stop_source(device, index)
            if not device.open_sources:
                self._release(device)
        return None

    def _release(self, device: _Device) -> None:
        if device.camera is not None:
            try:
                device.camera.close()
            except Exception as error:
                logger.warning(f"GigE device {device.serial}: the release failed: {error}")
            device.camera = None

    # ----- controls (7) -----

    def _apply_controls(self, device: _Device, index: int, exposure_us: float | None, exposure_auto: bool,
                        gain: float | None) -> dict:
        cam = device.camera
        if "ExposureAuto" in device.features:
            cam.set_enum("ExposureAuto", "Continuous" if exposure_auto else "Off")
        if exposure_us is not None and not exposure_auto:
            low, high = _range(cam, "ExposureTime")
            cam.set_float("ExposureTime", min(max(float(exposure_us), low), high))
        if gain is not None and "Gain" in device.features:
            low, high = _range(cam, "Gain")
            cam.set_float("Gain", min(max(float(gain), low), high))
        return self._read_controls(device, index)

    def _read_controls(self, device: _Device, index: int) -> dict:
        cam = device.camera
        self._select(device, index)
        out = {}
        if "ExposureTime" in device.features:
            low, high = _range(cam, "ExposureTime")
            auto = "ExposureAuto" in device.features and cam.get_enum("ExposureAuto") != "Off"
            out["exposure"] = {"value_us": float(cam.get_float("ExposureTime")), "auto": auto, "min_us": low,
                               "max_us": high}
        if "Gain" in device.features:
            low, high = _range(cam, "Gain")
            out["gain"] = {"value": float(cam.get_float("Gain")), "auto": False, "min": low, "max": high}
        return out

    def set_controls(self, camera_id: str, exposure_us: float | None = None, exposure_auto: bool | None = None,
                     gain: float | None = None) -> dict:
        device, index = self._find(camera_id)
        with device.lock:
            if device.camera is None:
                raise _failure("set controls", f"GigE source {index} of {device.serial} is not open", "control-failed")
            self._select(device, index)
            auto = bool(exposure_auto) if exposure_auto is not None else (
                "ExposureAuto" in device.features and device.camera.get_enum("ExposureAuto") != "Off")
            try:
                return self._apply_controls(device, index, exposure_us, auto, gain)
            except CaptureFailure:
                raise
            except Exception as error:
                raise _failure("set controls", f"GigE source {index}: {error}", "control-failed") from error

    # ----- status (5.3) -----

    def status(self, camera_id: str) -> str:
        """"streaming", "lost" (the bridge reports the camera of the source as gone) or "device-lost"."""
        device, index = self._find(camera_id)
        with device.lock:
            cam = device.camera
            if cam is None:
                return "device-lost"
            try:
                self._select(device, index)
                if "BridgeCameraStatus" not in device.features:
                    cam.get_integer("Width")  # a read shows that the device answers
                    return "streaming"
                state = cam.get_enum("BridgeCameraStatus")
            except Exception:
                serial = device.serial
                threading.Thread(target=self.drop_device, args=(serial,), daemon=True).start()
                return "device-lost"
        return "streaming" if state in ("Streaming", "Ready") else "lost"

    # ----- clock (6) -----

    def _latch(self, device: _Device) -> LatchSample | None:
        cam = device.camera
        name = "TimestampLatch" if "TimestampLatch" in device.features else "GevTimestampControlLatch"
        value = "TimestampLatchValue" if "TimestampLatchValue" in device.features else "GevTimestampValue"
        t0 = self._clock_ns()
        cam.execute(name, wait=False)
        t1 = self._clock_ns()
        ticks = int(cam.get_integer(value))
        return LatchSample(device_ns=ticks_to_ns(ticks, device.tick_hz), host_ns=(t0 + t1) // 2, rtt_ns=t1 - t0)

    def _burst(self, device: _Device) -> None:
        """6.2 item 3: 20 samples, 5 ms apart. The lock is held for one sample only."""
        samples = []
        for k in range(BURST_SAMPLES):
            with device.lock:
                if device.camera is None:
                    return
                try:
                    samples.append(self._latch(device))
                except Exception as error:
                    device.latch_failures += 1
                    logger.debug(f"GigE device {device.serial}: a latch failed: {error}")
            if k + 1 < BURST_SAMPLES:
                time.sleep(BURST_INTERVAL_S)
        with device.lock:
            if device.camera is None:
                return
            device.clock.add_burst(samples)
            try:
                self._read_ptp(device)
            except Exception as error:  # the latch gives the sync; PTP is only a record
                logger.debug(f"GigE device {device.serial}: the PTP status failed: {error}")
            device.next_burst = time.monotonic() + BURST_PERIOD_S

    def _read_ptp(self, device: _Device) -> None:
        """6.5: the PTP state of the device and the host time of each loss of its lock. The broker never writes
        `PtpEnable`: a change while a stream is active makes the time stamps jump."""
        if not {"PtpDataSetLatch", "PtpStatus", "PtpServoStatus"} <= device.features:
            return
        device.camera.execute("PtpDataSetLatch")  # the values are those of the last latch
        device.ptp_status = device.camera.get_enum("PtpStatus")
        locked = device.camera.get_enum("PtpServoStatus") == "Locked"
        if device.ptp_locked and not locked:
            device.ptp_losses += 1
            device.ptp_lost_ns.append(self._clock_ns())
        device.ptp_locked = locked

    def _sync_loop(self) -> None:
        while not self._stop.wait(0.1):
            for device in list(self._devices.values()):
                if device.camera is not None and device.open_sources and time.monotonic() >= device.next_burst:
                    try:
                        self._burst(device)
                    except Exception as error:
                        logger.warning(f"GigE device {device.serial}: the clock burst failed: {error}")

    def fit(self, camera_id: str):
        device, _ = self._find(camera_id)
        with device.lock:
            return device.clock.fit.as_tuple() if device.clock.fit else None

    # ----- diagnostics (10) -----

    def diagnostics(self, camera_id: str) -> dict:
        device, index = self._find(camera_id)
        with device.lock:
            fit = device.clock.fit
            out = {"gige_device": f"{device.model} {device.serial}", "gige_source": index,
                   "gige_packet_size": device.packet_sizes.get(index), "gige_tick_hz": device.tick_hz,
                   "gige_clock_bursts": device.clock.bursts, "gige_latch_failures": device.latch_failures,
                   "gige_chunks": sorted(device.chunks), "gige_sync_method": "timestamp-latch"}
            if device.ptp_status is not None:
                out.update(gige_ptp_status=device.ptp_status, gige_ptp_locked=device.ptp_locked,
                           gige_ptp_losses=device.ptp_losses, gige_ptp_lost_ns=list(device.ptp_lost_ns))
            if fit is not None:
                out.update(gige_clock_slope=fit.slope, gige_fit_residual_p50_ns=fit.residual_median_ns,
                           gige_fit_residual_max_ns=fit.residual_max_ns, gige_rtt_p50_ns=fit.rtt_median_ns,
                           gige_rtt_max_ns=fit.rtt_max_ns,
                           # 6.5: the latch is somewhere in the round trip, so its time is off by half of it at most
                           gige_sync_error_ns=fit.rtt_median_ns // 2 + fit.residual_median_ns)
            cam = device.camera
            if cam is not None and "BridgeFramesDropped" in device.features:
                try:
                    self._select(device, index)
                    out["gige_bridge_frames_dropped"] = int(cam.get_integer("BridgeFramesDropped"))
                except Exception:
                    pass
        return out


def _range(cam, name: str) -> tuple[float, float]:
    span = cam.feature_state(name).range
    if span is None:
        return float("-inf"), float("inf")
    return float(span.min), float(span.max)


def _feature_names(cam) -> set[str]:
    try:
        return set(cam.nodes())
    except Exception:
        return set()


def _parse_mode_entry(entry: str) -> GigeMode | None:
    """`Mode1280x720at120` of `BridgeVideoMode`."""
    try:
        size, rate = entry.removeprefix("Mode").split("at", 1)
        width, height = size.split("x", 1)
        return GigeMode(int(width), int(height), float(rate.replace("p", ".")))
    except ValueError:
        return None


def _viva_connect(info, exclusive: bool):
    import viva_genicam as vg
    return vg.connect_gige(info, exclusive=exclusive)


# ----- the camera-process side of the connection -----

class BrokerClient:
    """One connection of a camera process to the broker. Each call has the limit of 3.1 item 4."""

    def __init__(self, value: str | None = None):
        value = value or os.environ.get(ENV)
        if not value:
            raise CaptureFailure("open", f"{ENV} is not set: this process has no GigE broker", code="not-found")
        host, port, key = value.rsplit(":", 2)
        self._conn = Client((host, int(port)), authkey=bytes.fromhex(key))
        self._lock = threading.Lock()
        self._broken = False

    def call(self, name: str, timeout_s: float = BOUNDED_CALL_LIMIT_S, stage: str = "open", **args):
        with self._lock:
            if self._broken:
                raise CaptureFailure(stage, "the connection to the GigE broker is broken", hung=True)
            try:
                self._conn.send((name, args))
                answered = self._conn.poll(timeout_s)
            except (OSError, EOFError) as error:
                self._broken = True
                raise CaptureFailure(stage, f"the GigE broker is gone: {error}", code="device-removed") from error
            if not answered:
                self._broken = True  # a late answer would be read as the answer of the next call
                raise CaptureFailure(stage, f"the GigE broker did not answer {name} in {timeout_s:g} s", hung=True)
            kind, value = self._conn.recv()
        if kind == "failure":
            raise value
        return value

    def close(self) -> None:
        try:
            self._conn.close()
        except OSError:
            pass


def broker_env_present() -> bool:
    return bool(os.environ.get(ENV))


# ----- discovery of the sources of a device (4.1 item 3, 4.3) -----

def read_sources(cam, serial: str, model: str) -> list[GigeSourceInfo]:
    """The sources of a connected device and the modes of each."""
    names = _feature_names(cam)
    count = int(cam.get_integer("SourceCount")) if "SourceCount" in names else 1
    sources = []
    for index in range(count):
        if "SourceSelector" in names:
            cam.set_enum("SourceSelector", f"Source{index}")
        if "BridgeCameraStatus" in names and cam.get_enum("BridgeCameraStatus") == "Absent":
            continue  # 4.1 item 3: the bridge keeps the channel of a missing camera
        modes = parse_mode_list(cam.get_string("BridgeModeList")) if "BridgeModeList" in names else []
        if not modes:
            modes = [GigeMode(int(cam.get_integer("Width")), int(cam.get_integer("Height")),
                              float(cam.get_float("AcquisitionFrameRate")))]
        path = source_path(serial, index)
        sources.append(GigeSourceInfo(camera_id=camera_id_of(path), path=path, name=f"{model} source {index}",
                                      index=index, modes=tuple(modes), serial=serial))
    return sources


def device_identity(info) -> tuple[str, str]:
    """(serial, model). 4.2: a device with no serial number uses its MAC address."""
    serial = (getattr(info, "serial", None) or "").strip()
    if not serial:
        serial = (getattr(info, "mac", None) or "unknown").replace(":", "").lower()
    model = (getattr(info, "model", None) or "GigE device").strip()
    return serial, model


def probe_device(broker: "GigeBroker", info) -> list[GigeSourceInfo]:
    """Read the sources of a device that discovery found and give it to the broker. A device whose camera the
    broker holds is read through that camera; else a short connection reads it."""
    serial, model = device_identity(info)
    with broker._lock:
        known = broker._devices.get(serial)
    if known is not None and known.camera is not None:
        with known.lock:
            sources = read_sources(known.camera, serial, model)
            broker.add_device(info, sources, serial, model)
        return sources
    cam = broker._connect(info, False)
    try:
        xml = cam.xml
        sources = read_sources(cam, serial, model)
    finally:
        cam.close()
    broker.add_device(info, sources, serial, model, xml=xml)
    return sources

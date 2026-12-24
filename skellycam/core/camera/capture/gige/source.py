"""The GigE source of a camera process (specs/gige-capture.md 5, 6.4, 7 and 10).

It receives the stream of one source of a GigE device on its own UDP socket. The broker of the server process holds
control of the device, so each control call goes to the broker. The camera loop and the read thread make no such call
while the camera streams: a poll thread asks for the clock fit, the diagnostics and the status.
"""
import logging
import math
import sys
import threading
import time
from collections import Counter
from fractions import Fraction
from typing import Callable

from skellycam.core.camera.capture.gige.broker import BrokerClient, host_ip_for
from skellycam.core.camera.capture.gige.chunks import ChunkMap, chunk_values, from_wire
from skellycam.core.camera.capture.gige.clock_sync import ClockFit, ticks_to_ns
from skellycam.core.camera.capture.source import (
    CaptureFailure,
    CaptureRequest,
    CapturedFrame,
    CaptureWaitingPlace,
    ControlSetting,
    ControlState,
    ControlValue,
    OpenedMode,
    empty_diagnostics,
)
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS

logger = logging.getLogger(__name__)

RCVBUF_BYTES = 64 * 1024 * 1024 if sys.platform == "win32" else 16 * 1024 * 1024  # 5.1 item 3
READ_TIMEOUT_MS = 200
STATS_PERIOD_S = 0.25  # the read thread copies the stream statistics for `diagnostics`
POLL_PERIOD_S = 1.0  # 6.3 item 4
STATUS_PERIOD_S = 0.5  # 5.3 item 1: the bridge can start its camera again
STATUS_CHECK_AFTER_S = 1.0  # 5.3 item 1
LOST_AFTER_S = 2.0  # 5.3 item 2: the stall time of the camera loop (`STALL_NS`)
SAMPLE_AGE_LIMIT_NS = 2_000_000_000  # 6.4 item 6
SAMPLE_AHEAD_LIMIT_NS = 5_000_000
MAX_EXPOSURE_US = 2**32 - 1  # the u32 of the ring (8.1)
TS_SOURCE_DEVICE_CLOCK = 1  # ring section 4; the chunk ChunkBridgeTimestampSource plus one (6.4 item 3)
TS_SOURCE_CHUNKS = 4  # the chunk values 0 to 3 that 8.2 knows; another value gives 0, "not given"


def exposure_us_of(log2_s: int) -> float:
    """7 item 1: the config value on the log2 scale of seconds to µs."""
    return 1e6 * 2.0 ** log2_s


def exposure_log2_of(us: float) -> int:
    return round(math.log2(max(us, 1e-3) / 1e6))


def exposure_range_log2(min_us: float, max_us: float) -> tuple[int, int, int] | None:
    """7 item 2: ceil(log2(min)), floor(log2(max)), step 1. None: the range is not known."""
    if not (math.isfinite(min_us) and math.isfinite(max_us)) or min_us <= 0 or max_us < min_us:
        return None
    low, high = math.ceil(math.log2(min_us / 1e6)), math.floor(math.log2(max_us / 1e6))
    return (low, high, 1) if low <= high else None


def frame_rate_fraction(fps: float) -> tuple[int, int]:
    rate = Fraction(fps).limit_denominator(1001)
    return rate.numerator, rate.denominator


def _listen(**kwargs):
    import viva_genicam as vg
    return vg.listen_stream(**kwargs)


def _lost(kind: str, why: str = "") -> CaptureFailure:
    """5.3. Not `hung`: no call of the camera process itself is stuck."""
    return CaptureFailure("streaming", f"GigE {kind} lost{': ' if why else ''}{why}", code="device-removed",
                          facts={"gige_lost": kind})


class GigESource:
    """A `CaptureSource` (source.py) for one source of a GigE device."""

    name = "gige"  # the status `source` and `device.backend` of a take (recorder.md 6.7)
    searches = True  # camera-requests.md 1.3
    takes_focus_gain = True
    counts_delivered_frames = True  # windows-capture.md 10.6: a push source
    timing_steps = ()
    retrieve_ns = None  # a push source has no retrieve (capture-timings.md 3.1)

    def __init__(self, camera_id: str, client_factory: Callable = BrokerClient, listen: Callable = _listen,
                 clock_ns: Callable[[], int] = time.perf_counter_ns):
        self._camera_id = camera_id
        self._client_factory = client_factory
        self._listen = listen
        self._clock_ns = clock_ns
        self._client = None
        self._stream = None
        self._thread: threading.Thread | None = None
        self._poll_thread: threading.Thread | None = None
        self._last_frame = 0.0  # time.monotonic() of the newest frame
        self._status: str | None = None  # 5.3: the answer to the status question; "asked" until it comes
        self._broker_diag: dict = {}
        self._stop = threading.Event()
        self._waiting = CaptureWaitingPlace()
        self._chunks: ChunkMap = {}
        self._tick_hz = 1_000_000_000
        self._fit: ClockFit | None = None
        self._fit_lock = threading.Lock()
        self._controls: dict = {}
        self._last_block: int | None = None
        self._diag: dict = {**empty_diagnostics("gige"), "frames": 0, "sequence_available": True, "sequence_gaps": 0,
                            "sequence_lost": 0, "discontinuity_flags": 0, "gige_frames_lost": 0,
                            "gige_samples_rejected": 0}
        self._ts_counts: Counter = Counter()
        self._stream_stats: dict = {}
        self._opened: OpenedMode | None = None
        self._open_ns = 0

    # ----- open (5.1) -----

    def open(self, request: CaptureRequest) -> OpenedMode:
        t0 = time.perf_counter()
        self._open_ns = time.perf_counter_ns()
        self._client = self._client_factory()
        answer = self._client.call("open", camera_id=self._camera_id, width=request.width, height=request.height,
                                   fps=float(request.framerate))
        self._chunks = from_wire(answer["chunks"])
        self._tick_hz = int(answer["tick_hz"])
        self._controls = answer["controls"]
        device_ip = answer["device_ip"]
        try:
            self._stream = self._listen(packet_size=int(answer["packet_size"]), port=0, bind=host_ip_for(device_ip),
                                        camera=device_ip, channel=int(answer["channel"]), resend=True,
                                        rcvbuf_bytes=RCVBUF_BYTES, camera_port=int(answer["control_port"]),
                                        camera_stream_port=int(answer["camera_stream_port"]))
        except Exception as error:
            raise CaptureFailure("open", f"GigE source: the stream socket failed: {error}") from error
        started = self._client.call("start", stage="start stream", camera_id=self._camera_id,
                                    stream_port=int(self._stream.local_port))
        self._set_fit(started.get("fit"))
        self._broker_diag = self._client.call("diagnostics", stage="start stream", camera_id=self._camera_id)
        fps_num, fps_den = frame_rate_fraction(answer["fps"])
        self._opened = OpenedMode(width=int(answer["width"]), height=int(answer["height"]), fps_num=fps_num,
                                  fps_den=fps_den, format="MJPG", device_path=answer.get("path", ""))
        self._diag.update(requested_fourcc="MJPG", granted_fourcc="MJPG", requested_w=request.width,
                          requested_h=request.height, granted_w=self._opened.width, granted_h=self._opened.height,
                          granted_fps_num=fps_num, granted_fps_den=fps_den, clock="perf_counter_ns",
                          gige_packet_size=int(answer["packet_size"]), gige_source=int(answer["channel"]),
                          gige_rcvbuf_bytes=RCVBUF_BYTES, t_open_ms=round((time.perf_counter() - t0) * 1000, 1))
        self._stop.clear()
        self._last_frame = time.monotonic()
        self._thread = threading.Thread(target=self._read, name=f"gige-read-{self._camera_id}", daemon=True)
        self._thread.start()
        self._poll_thread = threading.Thread(target=self._poll, name=f"gige-poll-{self._camera_id}", daemon=True)
        self._poll_thread.start()
        return self._opened

    # ----- read (5.2) -----

    def read_frame(self, timeout_s: float) -> CapturedFrame | None:
        frame = self._waiting.take(timeout_s)
        if frame is None and time.monotonic() - self._last_frame >= LOST_AFTER_S:
            status = self._status
            if status not in (None, "streaming"):  # "asked": the device did not answer in the time since the question
                raise _lost("source" if status == "lost" else "device")
        return frame

    @property
    def replaced_count(self) -> int:
        return self._waiting.replaced

    def _set_fit(self, values) -> None:
        with self._fit_lock:
            self._fit = ClockFit.from_tuple(values) if values else None

    def _read(self) -> None:
        try:
            self._read_loop()
        except Exception as error:  # an end with no word looks like a stall
            logger.exception(f"GigE source {self._camera_id}: the read thread failed")
            self._waiting.put_error(
                error if isinstance(error, CaptureFailure)
                else CaptureFailure("streaming", f"GigE source: {type(error).__name__}: {error}"))

    def _read_loop(self) -> None:
        next_stats = time.monotonic()
        while not self._stop.is_set():
            now = time.monotonic()
            if now >= next_stats:
                next_stats = now + STATS_PERIOD_S
                self._read_stream_stats()
            try:
                frame = self._stream.next_frame(READ_TIMEOUT_MS)
            except Exception as error:
                if self._stop.is_set():
                    return
                if "timeout" not in str(error).lower():
                    self._waiting.put_error(CaptureFailure("stream", f"GigE stream: {error}"))
                    return
                continue
            if frame is None:  # the stream ended
                if not self._stop.is_set():
                    self._waiting.put_error(CaptureFailure("stream", "GigE stream ended", code="device-removed"))
                return
            self._last_frame = time.monotonic()
            self._waiting.put(self._captured(frame))

    def _poll(self) -> None:
        """The calls that can wait for the broker, on their own connection: `set_controls` can hold the other one."""
        client, next_poll, next_status = None, 0.0, 0.0
        try:
            client = self._client_factory()
            while not self._stop.wait(0.05):
                if time.monotonic() - self._last_frame < STATUS_CHECK_AFTER_S:
                    self._status = None
                elif self._status is None or time.monotonic() >= next_status:
                    next_status = time.monotonic() + STATUS_PERIOD_S
                    self._status = self._status or "asked"
                    self._status = client.call("status", stage="streaming", camera_id=self._camera_id)
                if time.monotonic() >= next_poll:
                    next_poll = time.monotonic() + POLL_PERIOD_S
                    self._set_fit(client.call("fit", stage="streaming", camera_id=self._camera_id))
                    self._broker_diag = client.call("diagnostics", stage="streaming", camera_id=self._camera_id)
        except Exception as error:  # the broker is gone, or it dropped the device: no clock and no control
            if not self._stop.is_set():
                self._waiting.put_error(_lost("device", str(error)))
        finally:
            if client is not None:
                client.close()

    def _captured(self, frame) -> CapturedFrame:
        arrival_ns = self._clock_ns()
        if not frame.is_jpeg:  # 9 item 2
            raise CaptureFailure("streaming", f"the GigE device sends no JPEG (payload type 0x{frame.payload_type:04X})",
                                 code="no-native-jpeg")
        payload = frame.payload()
        block = int(frame.block_id)
        discontinuity = False
        if self._last_block is not None and block != self._last_block + 1:
            discontinuity = True
            lost = max(block - self._last_block - 1, 0)
            self._diag["sequence_gaps"] += 1
            self._diag["sequence_lost"] += lost
            self._diag["gige_frames_lost"] += lost
            self._diag["discontinuity_flags"] += 1
        self._last_block = block
        values = chunk_values(frame.chunks or {}, self._chunks)
        ticks = values.get("ChunkTimestamp", frame.ts_dev)
        sample_ns, ts_source = NO_SAMPLE_NS, 0
        with self._fit_lock:
            fit = self._fit
        if ticks is not None:
            source = values.get("ChunkBridgeTimestampSource")
            ts_source = TS_SOURCE_DEVICE_CLOCK if source is None else \
                int(source) + 1 if 0 <= int(source) < TS_SOURCE_CHUNKS else 0
            if fit is not None:
                sample_ns = fit.to_host_ns(ticks_to_ns(int(ticks), self._tick_hz))
                if not -SAMPLE_AHEAD_LIMIT_NS <= arrival_ns - sample_ns <= SAMPLE_AGE_LIMIT_NS:
                    sample_ns = NO_SAMPLE_NS  # the device clock jumped, and the next fit is not here yet
                    self._diag["gige_samples_rejected"] += 1
        exposure = values.get("ChunkExposureTime")
        # NaN and an infinite value fail the comparison
        exposure_us = round(exposure) if exposure is not None and 0 <= exposure <= MAX_EXPOSURE_US else 0
        self._diag["frames"] += 1
        self._ts_counts[ts_source] += 1
        if self._diag["frames"] == 1:
            self._diag["t_first_frame_ms"] = round((arrival_ns - self._open_ns) / 1e6, 1)
        return CapturedFrame(payload=payload, format="MJPG", arrival_ns=arrival_ns, sample_ns=sample_ns,
                             delivered_len=len(payload), driver_error=False, source_frame_number=block,
                             discontinuity=discontinuity, exposure_us=exposure_us, ts_source=ts_source)

    # ----- controls (7) -----

    def _state(self) -> ControlState:
        state: ControlState = {}
        exposure = self._controls.get("exposure")
        state["exposure"] = ControlValue(present=exposure is not None, auto=bool(exposure and exposure["auto"]),
                                         value=exposure_log2_of(exposure["value_us"]) if exposure else None)
        gain = self._controls.get("gain")
        state["gain"] = ControlValue(present=gain is not None, auto=False,
                                     value=round(gain["value"]) if gain else None)
        for name in ("focus", "white_balance", "power_line"):
            state[name] = ControlValue(present=False, auto=False, value=None)
        return state

    def set_controls(self, changes: dict[str, ControlSetting]) -> ControlState:
        args: dict = {}
        exposure = changes.get("exposure")
        if exposure is not None and "exposure" in self._controls:
            args["exposure_auto"] = exposure.auto
            if not exposure.auto and exposure.value is not None:
                args["exposure_us"] = exposure_us_of(int(exposure.value))
        gain = changes.get("gain")
        if gain is not None and gain.value is not None and "gain" in self._controls:
            args["gain"] = float(gain.value)
        if args:
            self._controls = self._client.call("set_controls", stage="set controls", camera_id=self._camera_id,
                                               **args)
        return self._state()

    def exposure_range(self) -> tuple[int, int, int] | None:
        exposure = self._controls.get("exposure")
        if not exposure:
            return None
        return exposure_range_log2(exposure["min_us"], exposure["max_us"])

    def control_ranges(self) -> dict[str, tuple]:
        out = {}
        span = self.exposure_range()
        exposure = self._controls.get("exposure")
        if span and exposure:
            out["exposure"] = (span[0], span[1], 1, exposure_log2_of(exposure["value_us"]), True)
        gain = self._controls.get("gain")
        if gain and math.isfinite(gain["min"]) and math.isfinite(gain["max"]):
            out["gain"] = (math.ceil(gain["min"]), math.floor(gain["max"]), 1, round(gain["value"]), False)
        return out

    # ----- close -----

    def close(self, restore: bool = True, keep: tuple = ()) -> None:
        """7 item 6: no control is set at the close. The broker stops the acquisition of the source."""
        t0 = time.perf_counter()
        self._stop.set()
        if self._client is not None:
            try:
                self._client.call("close", stage="close", camera_id=self._camera_id)
            except CaptureFailure as failure:
                logger.warning(f"GigE source {self._camera_id}: the close failed: {failure.reason}")
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._poll_thread is not None:
            self._poll_thread.join(timeout=0.5)  # a daemon thread: a call that waits ends by its own limit
        if self._thread is None or not self._thread.is_alive():
            self._read_stream_stats()  # the last statistics, now that no read waits
        if self._stream is not None:
            try:
                self._stream.close()
            except Exception:
                pass
        if self._client is not None:
            self._client.close()
        self._client = self._stream = self._thread = self._poll_thread = None
        self._diag["t_close_ms"] = round((time.perf_counter() - t0) * 1000, 1)

    # ----- diagnostics (10) -----

    def _read_stream_stats(self) -> None:
        """Only the read thread calls the stream: a call from another thread while `next_frame` waits fails."""
        if self._stream is None:
            return
        try:
            stats = self._stream.stats()
        except Exception as error:
            logger.debug("GigE stream statistics: %s", error)
            return
        self._stream_stats = {"gige_resend_requested": int(stats.resend_requested),
                              "gige_resend_recovered": int(stats.resend_recovered),
                              "gige_frames_incomplete": int(stats.frames_incomplete)}

    def diagnostics(self) -> dict:
        out = dict(self._diag)
        out["gige_ts_source_counts"] = dict(self._ts_counts)
        out.update(self._stream_stats)
        out.update(self._broker_diag)
        return out

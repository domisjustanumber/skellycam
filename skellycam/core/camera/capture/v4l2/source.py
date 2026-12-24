"""`V4L2Source` (specs/unix-capture.md 4.3): the capture interface of [W 4.1] on V4L2, for Linux.

A push source: the thread `v4l2 capture` waits in `poll`, takes each buffer of the video node, copies it, gives it
back and puts the frame in the waiting place [W 4.3]. The same thread reads the metadata node of the camera, which
gives the time stamps of the camera (4.3.9). Each call that can block is a bounded call (A-13).

The source reads the time through the module name `perf_counter_ns`, and waits through the module name `sleep`, so
that a test can give a virtual clock.
"""

import ctypes
import dataclasses
import errno
import logging
import os
import threading
import time
from time import perf_counter_ns, sleep

from skellycam.core.camera.capture import bounded, exposure_units
from skellycam.core.camera.capture.corrupt import CorruptImages, ImageJoin, Part
from skellycam.core.camera.capture.failure_codes import WEDGE_CODES
from skellycam.core.camera.capture.modes import choose_mode, mode_fraction, rates_equal
from skellycam.core.camera.capture.source import (
    AUTO_FOCUS_IS_OFF, FIRST_FRAME_TIMEOUT_S, CapturedFrame, CaptureFailure, CaptureRequest, CaptureWaitingPlace, OpenDevice,
    ControlRestore, ControlSetting, ControlState, ControlValue, FrameLog, OpenedMode, empty_diagnostics)
from skellycam.core.camera.capture.v4l2 import abi, detect, errors
from skellycam.core.camera.capture.v4l2.device import OPEN_FLAGS, POLLERR, POLLHUP, POLLIN, POLLNVAL, ioctl
from skellycam.core.camera.capture.v4l2.stamps import Stamps
from skellycam.core.capture_timings import MEDIA_FOUNDATION_STEPS, OFF_SET

logger = logging.getLogger(__name__)
_worker = threading.local()  # `deadline`: the end of the limit of the bounded call that this thread runs
MIN_BUFFERS, MAX_BUFFERS, BUFFER_SPAN_S = 8, 32, 0.1  # A-11: the buffers hold 0.1 s of frames
POLL_MS = 100  # A-12
JOIN_S = 1.0  # 4.3.7 step 1
LIMIT_S = bounded.DEFAULT_LIMIT_S  # A-13: the limit of a bounded call
SLOW_LIMIT_S = bounded.SLOW_CALL_LIMIT_S  # A-13: `S_FMT`, `S_PARM` and `STREAMON` send two or more USB requests
EIO_LIMIT = 3  # 4.3.3 step 2
META_ERROR_POLLS = 200  # 4.3.3 step 1
READ_AGAIN_S = 0.05  # 4.3.5: the second read-back
# 4.3.10: when a try runs, in seconds. The main process waits 3.0 s for a camera process, then ends it by force
CLOSE_TRIES_S, OPEN_TRIES_S = (0.5, 1.5), (0.0, 0.5, 1.0)
WINDOW_NS = 200_000_000  # [W 4.2]: a stamp can be this long before its arrival, plus the time that the buffers hold
CLOCK_NEAR_NS = 1_000_000_000  # A-9
CAPTURE, META = abi.BUF_TYPE_VIDEO_CAPTURE, abi.BUF_TYPE_META_CAPTURE
# name: (the id of the value, the id of the auto control); white balance and power line come later (4.3.5)
CONTROLS = {"exposure": (abi.CID_EXPOSURE_ABSOLUTE, abi.CID_EXPOSURE_AUTO),
            "gain": (abi.CID_GAIN, abi.CID_AUTOGAIN),
            "focus": (abi.CID_FOCUS_ABSOLUTE, abi.CID_FOCUS_AUTO)}
AUTO_MENU_ITEMS = (abi.EXPOSURE_AUTO, abi.EXPOSURE_APERTURE_PRIORITY)
ABSENT = ControlValue(present=False, auto=False, value=None)
PARAMETERS = ("nodrop", "clock", "hwtimestamps")
POLL_ERRORS = POLLERR | POLLHUP | POLLNVAL


class V4L2Source:
    """Opens the camera whose `camera_id` equals the `camera_id` of the request (4.3.2 step 1). `system`: the seam
    `V4L2System`; a test gives a fake."""

    # the status `source` and `device.backend` of a take. Not `v4l2`: a take of the OpenCV source on Linux has that
    # name, from the backend name of OpenCV (recorder.md 6.7)
    name = "v4l2_native"
    timing_steps = MEDIA_FOUNDATION_STEPS  # the copy of each sample, as the other push source (capture-timings.md 5.4)
    counts_delivered_frames = True  # a push source [W 10.6]
    searches = True  # camera-requests.md 1.3
    takes_focus_gain = True  # 4.3.5
    retrieve_ns = None  # a push source has no retrieve
    priority_record = None  # 4.13.1: true when this open holds the RECORD priority
    timing_set = OFF_SET  # the loop gives each open source its own set

    def __init__(self, system=None):
        if system is None:
            from skellycam.core.camera.capture.v4l2.device import V4L2System

            system = V4L2System()
        self._system = system
        self._lock = threading.Lock()  # guards `_closing` against a control call
        self._hung = False
        self._reset(None)

    def _reset(self, request) -> None:
        self._v = None
        self._place = CaptureWaitingPlace()
        self._first, self._stop = threading.Event(), threading.Event()
        self._thread = None
        self._video = self._meta = None
        self._maps, self._meta_maps = [], []
        self._streaming = self._meta_streaming = self._closing = self._started = False
        self._buffers, self._meta_flagged, self._meta_used = MIN_BUFFERS, 0, False
        self._scan = self._camera = None
        self._streams, self._parameters = [], {}
        self._error = self._last_failure = self._failed_call = self._busy_call = None
        self._failed_calls = 0
        self._first_ok = False  # the wait for the first frame passed
        self._times: dict = {}
        self._count = self._sequence_gaps = self._sequence_lost = self._discontinuities = 0
        self._error_flag_frames = self._zero_bytes = self._poll_timeouts = self._first_dropped = 0
        self._long_with_gap = 0
        self._skip_first, self._last_sequence = True, None
        self._join, self._gap = ImageJoin(), False  # `_gap`: a gap that waits for the next frame
        self._frame_log, self._stamps = FrameLog(), Stamps("no-meta-node")
        self._restore = ControlRestore(request.camera_id if request is not None else "")
        self._ranges: dict = {}
        self._controls: dict = {}
        self._menu_auto = abi.EXPOSURE_APERTURE_PRIORITY
        self._before_exposure = None  # (the native value, the menu item) of before the open
        self._request, self._mode, self._granted = request, None, {}
        self._buffers_granted = None
        self._usb_alt = self._usb_alt_left = self._dynamic_off = self.priority_record = None
        self._clock = self._tstamp_src = None

    @property
    def replaced_count(self) -> int:
        return self._place.replaced

    @property
    def corrupt_images(self) -> CorruptImages:
        return self._join.images

    # ----- the capture interface [W 4.1] -----

    def open(self, request: CaptureRequest) -> OpenedMode:
        try:
            return self._open(request)
        except BaseException as error:
            if not getattr(error, "hung", False):
                try:
                    self.close()  # 4.3.2: the close of 4.3.7 for the steps that ran
                except CaptureFailure as close_failure:
                    raise CaptureFailure(getattr(error, "stage", "open"), getattr(error, "reason", str(error)),
                                         hung=True) from close_failure
            raise

    def read_frame(self, timeout_s: float) -> CapturedFrame | None:
        return self._place.take(timeout_s)

    def set_controls(self, changes: dict[str, ControlSetting]) -> ControlState:
        """Set each change, then read every control back, in one bounded call (4.3.5). A change can be two ioctls."""
        if self._hung:
            raise CaptureFailure("set controls", "an earlier call did not return", hung=True)
        with self._lock:
            video = self._video
            if self._closing or video is None or not self._streaming:
                return {name: ABSENT for name in CONTROLS}  # A-20: no control set on a camera that does not stream
        return self._call("set controls", "s-ext-ctrls", lambda: self._set_and_read(video, changes),
                          timing="t_controls_ms", counts=False)

    def exposure_range(self) -> tuple[int, int, int] | None:
        """(min, max, step) of the exposure in log2 seconds, from the range of `exposure_time_absolute` at the first
        read of the open; None when the camera gives no range."""
        values = self._ranges.get("exposure")
        return exposure_units.log2_range(values[0], values[1]) if values is not None else None

    def control_ranges(self) -> dict:
        """name -> (min, max, step, default, auto supported) of `VIDIOC_QUERY_EXT_CTRL`; the exposure in log2 seconds."""
        ranges = {name: values for name, values in dict(self._ranges).items() if values is not None}
        exposure, in_log2 = ranges.pop("exposure", None), self.exposure_range()
        if exposure is not None and in_log2 is not None:
            ranges["exposure"] = (*in_log2, exposure_units.from_native(exposure[3]), exposure[4])
        return ranges

    def close(self, restore: bool = True, keep: tuple = ()) -> None:
        """Close in the order of 4.3.7. Each step is bounded; a hung step stops the close there."""
        if self._hung:
            return  # a hung call can still use the node; the camera process ends hard [W 6.6]
        t0 = time.perf_counter_ns()
        try:
            self._close(restore, keep)
        finally:
            self._times["t_close_ms"] = (time.perf_counter_ns() - t0) / 1e6

    # ----- open (4.3.2) -----

    def _open(self, request: CaptureRequest) -> OpenedMode:
        self._reset(request)
        system = self._system
        device = request.device if request.device is not None else OpenDevice()
        pins = {device.usb_unit: request.camera_id} if device.usb_unit else {}

        def find():  # step 1: from sysfs only. An open never opens the node of another camera: that call can wait
            # for the lock of a camera that starts, and it would touch a camera that the user must replug
            try:
                found = detect.scan(system, probe=False, shared=device.shared, pins=pins, texts=device.texts)
            except ValueError as error:  # two cameras with one `camera_id` [W D13]
                raise CaptureFailure("open", str(error)) from None
            except CaptureFailure as failure:
                raise CaptureFailure("open", failure.reason) from None
            keep = [camera for camera in found.cameras if camera.camera_id == request.camera_id]
            if not keep:  # a capture node with an odd `index`: the scan with no open does not list it
                keep = [camera for camera in [
                    detect.find(system, request.camera_id, device.shared, pins, device.texts)] if camera is not None]
            if not keep or device.opened and keep[0].usb_unit != device.usb_unit:  # an equal camera is not this one
                raise CaptureFailure("open", "camera not found", code="not-found")
            streams = _streaming_interfaces(system, keep[0].usb_dir)
            parameters = {name: system.read_text(f"{system.sys_root}/module/uvcvideo/parameters/{name}")
                          for name in PARAMETERS}
            return found, keep[0], streams, parameters
        self._scan, camera, self._streams, self._parameters = self._call(
            "open", "the device list", find, timing="t_enumerate_ms")
        self._camera = camera
        device.usb_unit, device.opened = camera.usb_unit, True
        if device.restore_text not in (None, camera.restore_text):
            self._restore.disown()  # the detection knew this `camera_id` as another device (4.7)
        v = self._v = abi.build(system.abi())

        def open_node():  # step 2
            try:
                return system.open(camera.path, OPEN_FLAGS)
            except OSError as error:
                if error.errno == errno.EACCES:
                    self._camera = dataclasses.replace(camera, access="none")  # A-16
                raise errors.failure(error, "open") from None
        video = self._video = self._call("open", "open", open_node, on_late=system.close, timing="t_open_ms")

        def describe():  # A-1, A-4: what the node is, and its modes
            try:
                answer = detect.capability(system, v, video)
            except OSError as error:
                raise errors.failure(error, "querycap") from None
            if not answer["capture"]:
                raise CaptureFailure("open", "camera not found: the node is not a capture node", code="not-found")
            modes, kinds = detect.list_modes(system, v, video)
            return dataclasses.replace(
                camera, name=answer["card"], driver=answer["driver"], driver_version=answer["version"],
                native=tuple(modes), interval_types=kinds,
                virtual=camera.virtual or answer["driver"] == detect.LOOPBACK_DRIVER)
        camera = self._camera = self._call("open", "querycap", describe, timing="t_open_ms")
        self._call("open", "reqbufs", lambda: self._reqbufs(video, 0), timing="t_open_ms")  # step 3 (A-14)

        def read_format():
            got = v.v4l2_format(type=CAPTURE)
            self._io(video, "g-fmt", v.VIDIOC_G_FMT, got, "set mode")
            return got.fmt.pix.width, got.fmt.pix.height, abi.fourcc_text(got.fmt.pix.pixelformat)

        def read_rate():
            got = v.v4l2_streamparm(type=CAPTURE)
            self._io(video, "g-parm", v.VIDIOC_G_PARM, got, "set mode")
            return got.parm.capture.timeperframe.denominator, got.parm.capture.timeperframe.numerator

        def set_format():  # step 4 (A-5)
            mode = choose_mode(list(camera.native or []), request)
            wanted = v.v4l2_format(type=CAPTURE)
            wanted.fmt.pix.width, wanted.fmt.pix.height = mode.width, mode.height
            wanted.fmt.pix.pixelformat, wanted.fmt.pix.field = abi.PIX_FMT_MJPEG, abi.FIELD_ANY
            self._io(video, "s-fmt", v.VIDIOC_S_FMT, wanted, "set mode", _mode_text(mode))
            granted = read_format()
            self._granted.update(granted_w=granted[0], granted_h=granted[1], granted_fourcc=granted[2])
            if granted != (mode.width, mode.height, "MJPG"):
                raise CaptureFailure("set mode", f"the camera set {granted[0]}x{granted[1]} {granted[2]} instead of "
                                                 f"{_mode_text(mode)}", code="no-mode")
            return mode
        mode = self._call("set mode", "s-fmt", set_format, limit_s=SLOW_LIMIT_S, timing="t_set_mode_ms")

        def set_rate():  # step 5 (A-6)
            wanted = v.v4l2_streamparm(type=CAPTURE)
            wanted.parm.capture.timeperframe.numerator = mode.fps_den
            wanted.parm.capture.timeperframe.denominator = mode.fps_num
            self._io(video, "s-parm", v.VIDIOC_S_PARM, wanted, "set mode", _mode_text(mode))
            fps_num, fps_den = read_rate()
            self._granted.update(granted_fps_num=fps_num, granted_fps_den=fps_den)
            if not fps_den or not rates_equal(fps_num / fps_den, mode.fps):
                raise CaptureFailure("set mode", f"the camera set {fps_num}/{fps_den} fps instead of {_mode_text(mode)}",
                                     code="no-mode")
        self._call("set mode", "s-parm", set_rate, limit_s=SLOW_LIMIT_S, timing="t_set_mode_ms")
        self._mode = mode
        period_ns = round(1e9 * mode.fps_den / mode.fps_num)
        self._frame_log = FrameLog(period_ns)
        self._buffers = min(MAX_BUFFERS, max(MIN_BUFFERS, -int(-mode.fps * BUFFER_SPAN_S // 1)))
        self._window_ns = WINDOW_NS + self._buffers * period_ns
        self._stamps = Stamps("no-meta-node", self._window_ns)

        self._free_bandwidth(video, "open", OPEN_TRIES_S)  # step 6
        self._open_meta(camera)  # step 7
        self._call("open", "s-priority", lambda: self._take_priority(video), timing="t_open_ms")  # step 7a

        def check_mode():  # another program could change the mode until the lock
            granted = self._granted
            if (*read_format(), *read_rate()) != (granted["granted_w"], granted["granted_h"], granted["granted_fourcc"],
                                                  granted["granted_fps_num"], granted["granted_fps_den"]):
                raise CaptureFailure("set mode", "another program changed the camera mode during the start",
                                     code="camera-in-use")
        self._call("set mode", "g-fmt", check_mode, timing="t_set_mode_ms")

        def buffers():  # step 8 (A-11)
            granted = self._buffers_granted = self._reqbufs(video, self._buffers)
            if granted < 2:
                raise CaptureFailure("open", f"the driver granted {granted} buffers")
            self._map_buffers(video, CAPTURE, granted, self._maps)
        self._call("open", "the buffer set-up", buffers, timing="t_buffers_ms")

        def stream_on():  # step 9 (A-15, A-22)
            self._io(video, "streamon", v.VIDIOC_STREAMON, ctypes.c_int(CAPTURE))
            self._streaming = self._started = True
            return self._read_alt()
        self._usb_alt = self._call("start stream", "streamon", stream_on, limit_s=SLOW_LIMIT_S,
                                   timing="t_stream_on_ms")

        self._thread = threading.Thread(target=self._run, name="v4l2 capture", daemon=True)  # step 10
        t0 = time.perf_counter_ns()
        self._thread.start()
        first = self._first.wait(FIRST_FRAME_TIMEOUT_S)
        if self._count:
            self._times["t_first_frame_ms"] = (time.perf_counter_ns() - t0) / 1e6
        if not first or self._count == 0:  # a wait, not a hung call
            failure = (CaptureFailure("first frame", self._error.reason, code=self._error.code) if first else
                       CaptureFailure("first frame", f"no frame in {FIRST_FRAME_TIMEOUT_S:g} s", code="first-frame-timeout"))
            self._last_failure = failure  # a failure of the close does not replace it in the diagnostics
            raise failure
        self._first_ok = True

        def first_controls():  # steps 11 and 12: the "before" values come before any set
            self._read_before(video)
            self._dynamic_framerate_off(video)
        self._call("open", "the control read", first_controls, timing="t_controls_ms", counts=False)
        return OpenedMode(width=mode.width, height=mode.height, fps_num=mode.fps_num, fps_den=mode.fps_den,
                          format="MJPG", device_path=camera.path)

    def _take_priority(self, video) -> None:
        """4.3.2 step 7a: with the RECORD priority, the kernel refuses each set of another program, until the close of
        the node (4.13.1). The metadata node has the same priority state, so its set-up comes first. With no lock the
        open goes on, but not when another program holds it."""
        self.priority_record = False
        if len(self._streams) > 1:
            # it would refuse the open of the other stream. The streams can share their controls, so the loop must not
            # take a set of the other camera for a change of another program: None gives no warning
            self.priority_record, reason = None, f"the device has {len(self._streams)} video streams"
        elif self._camera.driver != "uvcvideo":
            reason = f"its driver is {self._camera.driver}"
        else:
            try:
                self._io(video, "s-priority", self._v.VIDIOC_S_PRIORITY, ctypes.c_uint32(abi.PRIORITY_RECORD))
                self.priority_record = True
                return
            except CaptureFailure as failure:
                if failure.hung or failure.code == "camera-in-use" or failure.native_code == errno.ENODEV:
                    raise
                self._failed_calls += 1
                reason = failure.reason
        logger.warning(f"Camera {self._restore.camera_id}: another program can change its settings while SkellyCam uses "
                       f"it. Close other camera programs. ({reason})")

    def _open_meta(self, camera) -> None:
        """4.3.2 step 7: the metadata node streams before the video node starts. A failure closes the node and does
        not fail the open; only a hang does."""
        if camera.meta_path is None:
            return
        system, v = self._system, self._v

        def set_up():
            try:
                meta = self._meta = system.open(camera.meta_path, OPEN_FLAGS)
            except OSError as error:
                raise errors.failure(error, "open") from None
            try:
                answer = detect.capability(system, v, meta)
            except OSError as error:
                answer = error
            if isinstance(answer, OSError) or not answer["meta"]:
                # 4.3.1 step 4: the open found the node by its `index` only. No other call goes to a node that did
                # not show that it is the metadata node
                self._meta = None
                try:
                    system.close(meta)
                except OSError:
                    pass
                if isinstance(answer, OSError):
                    raise errors.failure(answer, "open")
                raise CaptureFailure("open", "the next node is not a metadata node")
            wanted = v.v4l2_format(type=META)
            wanted.fmt.meta.dataformat = abi.META_FMT_UVC
            self._io(meta, "s-fmt", v.VIDIOC_S_FMT, wanted, "open")
            if wanted.fmt.meta.dataformat != abi.META_FMT_UVC:
                raise CaptureFailure("open", "the metadata node has no format UVCH")
            granted = self._reqbufs(meta, self._buffers, META)
            self._map_buffers(meta, META, granted, self._meta_maps)
            self._io(meta, "streamon", v.VIDIOC_STREAMON, ctypes.c_int(META), "open")
            self._meta_streaming = True
        try:
            self._call("open", "the metadata node", set_up, counts=False)
            self._stamps, self._meta_used = Stamps(None, self._window_ns), True
        except CaptureFailure as failure:
            if failure.hung:
                raise
            logger.warning(f"Camera {self._restore.camera_id} does not give its own image times. SkellyCam uses the times "
                           f"of the computer. You do not need to do anything. ({failure.reason})")
            self._failed_calls += 1
            self._close_meta()
            self._stamps = Stamps("meta-setup-failed", self._window_ns)

    def _map_buffers(self, handle, kind, count, maps) -> None:
        """`QUERYBUF` and `mmap` of each buffer, then `QBUF` of each. `maps` gets each map at once, so that a close
        after a failure frees it."""
        system, v = self._system, self._v
        for index in range(count):
            buffer = v.v4l2_buffer(type=kind, memory=abi.MEMORY_MMAP, index=index)
            self._io(handle, "querybuf", v.VIDIOC_QUERYBUF, buffer)
            try:
                maps.append(system.mmap(handle, buffer.length, buffer.m.offset))
            except OSError as error:
                raise errors.failure(error, "mmap") from None
        for index in range(count):
            self._io(handle, "qbuf", v.VIDIOC_QBUF, v.v4l2_buffer(type=kind, memory=abi.MEMORY_MMAP, index=index), "open")

    # ----- calls -----

    def _call(self, stage, name, function, *, limit_s=None, timing=None, counts=True, on_late=None):
        """A bounded call. `name`: the call name of 4.6.3, also in the reason of a hang. `counts`: a failure is the
        failure of the camera (a failed control call is not [W 11.2])."""
        t0 = time.perf_counter_ns()
        limit = limit_s or LIMIT_S
        deadline = time.monotonic() + limit  # before the wait of `bounded.call` starts, so not after its end

        def with_deadline():
            _worker.deadline = deadline
            return function()
        try:
            return bounded.call(stage, name, with_deadline, on_late, limit_s=limit)
        except CaptureFailure as failure:
            self._hung = self._hung or failure.hung
            if counts or failure.hung:
                self._last_failure, self._failed_calls = failure, self._failed_calls + 1
                self._failed_call = getattr(failure, "call", name)
            if failure.code == "camera-in-use":
                self._busy_call = getattr(failure, "call", name)
            raise
        finally:
            if timing:
                self._times[timing] = self._times.get(timing, 0.0) + (time.perf_counter_ns() - t0) / 1e6

    def _quiet(self, stage, name, function) -> None:
        """A bounded step of the close: a failure is logged, and the close goes on; a hang raises."""
        earlier = (self._last_failure, self._failed_call, self._busy_call)
        try:
            self._call(stage, name, function)
        except CaptureFailure as failure:
            if failure.hung:
                raise
            if earlier[0] is not None:  # the first failure stays the failure of the camera; the count has both
                self._last_failure, self._failed_call, self._busy_call = earlier
            logger.warning(f"{stage}: {name} failed: {failure.reason}")

    def _io(self, handle, call, request, data, stage=None, what="") -> None:
        """One ioctl on the worker of a bounded call; an errno becomes the failure of table 4.3.6. After a hung call
        the source sends no other call [W 6.6]: the worker of that call can return later, and its next steps (for
        example the `STREAMON` of a bandwidth try) must not reach the camera. The worker knows the end of its own
        limit, so it does not depend on the time at which the caller records the hang."""
        if self._hung or time.monotonic() > getattr(_worker, "deadline", float("inf")):
            raise CaptureFailure(stage or "open", "an earlier call did not return", hung=True)
        try:
            ioctl(self._system, handle, request, data)
        except OSError as error:
            raise errors.failure(error, call, stage, what) from None

    def _reqbufs(self, handle, count, kind=CAPTURE, stage=None) -> int:
        request = self._v.v4l2_requestbuffers(count=count, type=kind, memory=abi.MEMORY_MMAP)
        self._io(handle, "reqbufs", self._v.VIDIOC_REQBUFS, request, stage)
        return request.count

    # ----- the capture thread (4.3.3) -----

    def _run(self) -> None:
        system, v, video, meta = self._system, self._v, self._video, self._meta
        handles = (video, meta) if meta is not None and self._meta_streaming else (video,)
        node = f"{system.sys_root}/class/video4linux/{os.path.basename(self._camera.path)}"
        removed = CaptureFailure("streaming", errors.REMOVED_REASON, code="device-removed")
        eio = meta_errors = 0
        try:
            while not self._stop.is_set():
                if len(handles) == 2 and self._stamps.kind == "driver":
                    handles = (video,)  # the open uses the buffer time: no more reads of the metadata node
                try:
                    events = system.poll(handles, POLL_MS)
                except InterruptedError:
                    continue
                except OSError as error:
                    return self._fail(errors.failure(error, "poll"))
                if not events:
                    self._poll_timeouts += 1
                    continue
                bits = dict(events)
                video_bits, meta_bits = bits.get(video, 0), bits.get(meta, 0) if len(handles) == 2 else 0
                if meta_bits & POLLIN:
                    self._read_meta(meta)
                elif meta_bits and not video_bits:  # an error of the metadata node alone never fails the camera
                    meta_errors += 1
                    if meta_errors >= META_ERROR_POLLS:
                        handles = (video,)
                if not video_bits & POLLIN:
                    if video_bits & POLL_ERRORS:
                        if not system.exists(node):
                            return self._fail(removed)
                        eio += 1
                        if eio >= EIO_LIMIT:
                            return self._fail(CaptureFailure("streaming", "stream error (POLLERR)", code="stream-error"))
                    continue
                buffer = v.v4l2_buffer(type=CAPTURE, memory=abi.MEMORY_MMAP)
                try:
                    ioctl(system, video, v.VIDIOC_DQBUF, buffer)
                except BlockingIOError:
                    continue
                except OSError as error:
                    if error.errno != errno.EIO:
                        return self._fail(errors.failure(error, "dqbuf"))
                    if not system.exists(node):
                        return self._fail(removed)
                    eio += 1
                    if eio >= EIO_LIMIT:
                        failure = errors.failure(error, "dqbuf")
                        failure.reason = "stream error (EIO)"
                        return self._fail(failure)
                    continue
                arrival_ns = perf_counter_ns()  # first after the call [W D28]
                eio = 0
                self._on_buffer(video, meta if len(handles) == 2 else None, buffer, arrival_ns)
        except CaptureFailure as failure:
            self._fail(failure)
        except BaseException as error:  # noqa: BLE001 - the thread never ends with no marker
            self._fail(CaptureFailure("streaming", f"{type(error).__name__}: {error}"))

    def _on_buffer(self, video, meta, buffer, arrival_ns: int) -> None:
        v = self._v
        steps = self.timing_set
        on = steps.control.on
        if on:
            t0 = steps.control.clock()
        payload = self._maps[buffer.index][:buffer.bytesused]  # one new `bytes` object
        if on:
            steps.add("camera_sample_copy", steps.control.clock() - t0)
        try:  # give the buffer back at once
            ioctl(self._system, video, v.VIDIOC_QBUF,
                  v.v4l2_buffer(type=CAPTURE, memory=abi.MEMORY_MMAP, index=buffer.index))
        except OSError as error:
            raise errors.failure(error, "qbuf") from None
        sequence = buffer.sequence
        if meta is not None:
            self._read_meta(meta)  # the metadata buffer of this frame is complete before its video buffer
        if self._skip_first:  # 4.3.3 step 4: the first buffer after `STREAMON`
            self._skip_first, self._last_sequence = False, None
            self._first_dropped += 1
            self._stamps.drop(sequence)
            return
        last = self._last_sequence
        if last is not None and sequence < last:
            # the driver started the stream again with no `STREAMON` (a resume after a suspend): its first buffer
            # has the faults of a first buffer, and the clock of the camera can have jumped
            self._last_sequence, self._gap = None, False
            self._first_dropped += 1
            self._stamps.restart()
            self._join.restart()
            return
        flagged, empty = bool(buffer.flags & abi.BUF_FLAG_ERROR), buffer.bytesused == 0
        part, corrupt, marks = self._join.add(payload, arrival_ns, flagged)  # 4.3.3 step 6
        if part is Part.EARLY:  # 4.3.3 step 4: no start mark since the start
            self._first_dropped += 1
            self._stamps.drop(sequence)
            return
        gap = last is not None and sequence != last + 1  # A-10
        if gap:
            self._sequence_gaps += 1
            self._sequence_lost += sequence - last - 1
            self._gap = True
        self._last_sequence = sequence
        buffer_ns = buffer.timestamp.tv_sec * 1_000_000_000 + buffer.timestamp.tv_usec * 1000
        kept = self._stamps.driver_kept
        sample_ns = self._stamps.frame(sequence, buffer_ns, arrival_ns, piece=part is Part.PIECE,
                                       clean=self._join.feeds_clock(part, corrupt, flagged))
        if self._clock is None:
            monotonic = buffer.flags & abi.BUF_FLAG_TIMESTAMP_MASK == abi.BUF_FLAG_TIMESTAMP_MONOTONIC
            self._clock = "monotonic" if monotonic else "unknown"
            self._tstamp_src = {abi.BUF_FLAG_TSTAMP_SRC_SOE: "soe", abi.BUF_FLAG_TSTAMP_SRC_EOF: "eof"}.get(
                buffer.flags & abi.BUF_FLAG_TSTAMP_SRC_MASK, "unknown")
        if kept and not self._stamps.driver_kept and abs(buffer_ns - arrival_ns) > CLOCK_NEAR_NS:
            self._clock = "realtime" if abs(buffer_ns - time.time_ns()) < CLOCK_NEAR_NS else "unknown"  # A-9
        self._error_flag_frames += flagged
        self._zero_bytes += empty
        log, size = self._frame_log, -len(payload) if flagged else len(payload)
        if part is Part.PIECE:
            log.add(self._count - 1, sequence, buffer_ns, arrival_ns, size, marks, piece=True)
            return
        number, self._count = self._count, self._count + 1
        gap, self._gap = self._gap, False
        if gap and log.period_ns and log.last_arrival_ns is not None:
            self._long_with_gap += arrival_ns - log.last_arrival_ns > 1.5 * log.period_ns
        log.add(number, sequence, buffer_ns, arrival_ns, size, marks)
        self._discontinuities += gap
        self._place.put(CapturedFrame(payload=payload, format="MJPG", arrival_ns=arrival_ns, sample_ns=sample_ns,
                                      delivered_len=buffer.bytesused, driver_error=flagged or empty,
                                      source_frame_number=number, discontinuity=gap,
                                      sample_source=self._stamps.kind, corrupt=corrupt))
        self._first.set()

    def _read_meta(self, meta) -> None:
        """Each metadata buffer that waits (4.3.3 step 5). An error here never fails the camera."""
        v = self._v
        while True:
            buffer = v.v4l2_buffer(type=META, memory=abi.MEMORY_MMAP)
            try:
                ioctl(self._system, meta, v.VIDIOC_DQBUF, buffer)
                flagged = bool(buffer.flags & abi.BUF_FLAG_ERROR)  # the buffer was full, or the frame has an error
                self._meta_flagged += flagged
                self._stamps.add_meta(buffer.sequence, self._meta_maps[buffer.index][:buffer.bytesused], flagged)
                ioctl(self._system, meta, v.VIDIOC_QBUF,
                      v.v4l2_buffer(type=META, memory=abi.MEMORY_MMAP, index=buffer.index))
            except OSError:  # `EAGAIN`: no buffer waits
                return

    def _fail(self, failure: CaptureFailure) -> None:
        """Keep the first error; the marker wakes the loop [W 4.3]."""
        if self._error is None:
            self._error = failure
            self._place.put_error(failure)
        self._first.set()

    # ----- controls (4.3.5) -----

    def _query(self, video, ident):
        """The answer of `VIDIOC_QUERY_EXT_CTRL`, or None for a control that the camera does not list."""
        query = self._v.v4l2_query_ext_ctrl(id=ident)
        try:
            ioctl(self._system, video, self._v.VIDIOC_QUERY_EXT_CTRL, query)
        except OSError:
            return None
        return None if query.flags & abi.CTRL_FLAG_DISABLED else query

    def _get(self, video, ident) -> int | None:
        v = self._v
        item = v.v4l2_ext_control(id=ident)
        block = v.v4l2_ext_controls(which=abi.CTRL_WHICH_CUR_VAL, count=1, controls=ctypes.addressof(item))
        try:
            ioctl(self._system, video, v.VIDIOC_G_EXT_CTRLS, block)
        except OSError:
            return None
        return item.u.value

    def _set(self, video, name: str, pairs: list) -> None:
        """One `VIDIOC_S_EXT_CTRLS` with the controls of `pairs`, in their order (A-17)."""
        v = self._v
        items = (v.v4l2_ext_control * len(pairs))()
        for item, (ident, value) in zip(items, pairs):
            item.id, item.u.value = ident, value
        block = v.v4l2_ext_controls(which=abi.CTRL_WHICH_CUR_VAL, count=len(pairs), controls=ctypes.addressof(items))
        self._io(video, "s-ext-ctrls", v.VIDIOC_S_EXT_CTRLS, block, "set controls", name)

    def _read(self, video, name: str):
        """(ControlValue, facts) of one control. The value of the exposure is in log2 seconds; `facts` holds the
        native values and the answer of the query."""
        value_id, auto_id = CONTROLS[name]
        query = self._query(video, value_id)
        native = self._get(video, value_id) if query is not None else None
        if native is None:
            return ABSENT, None
        auto_listed = self._query(video, auto_id) is not None
        auto_native = self._get(video, auto_id) if auto_listed else None
        if name == "exposure":
            value, auto = exposure_units.from_native(native), auto_native in AUTO_MENU_ITEMS
        else:
            value, auto = native, bool(auto_native)
        # an auto control that the open found, and that gives no value now: `auto` is not known
        auto_read = auto_native is not None or not (auto_listed or (name in self._ranges and self._ranges[name][4]))
        return ControlValue(present=True, auto=auto, value=value, auto_read=auto_read), dict(
            native=native, auto_native=auto_native, auto_listed=auto_listed, query=query)

    def _read_all(self, video) -> dict:
        return {name: self._read(video, name) for name in CONTROLS}

    def _dynamic_framerate_off(self, video) -> None:
        """4.3.2 step 11 (A-17): `exposure_dynamic_framerate` to 0 when the camera lists it with another value."""
        ident = abi.CID_EXPOSURE_AUTO_PRIORITY
        if self._query(video, ident) is None:
            return
        value = self._get(video, ident)
        if value == 0:
            return
        try:
            if value is None:
                raise CaptureFailure("set controls", "its value cannot be read", code="control-failed")
            self._set(video, "exposure_dynamic_framerate", [(ident, 0)])
            self._dynamic_off = True
        except CaptureFailure as failure:
            if failure.hung:  # the worker passed its limit: a hang of the open, not a failed set
                raise
            self._dynamic_off = False
            self._failed_calls += 1
            logger.warning(f"Camera {self._restore.camera_id}: exposure_dynamic_framerate can still be on "
                           f"({failure.reason}); the camera can lower its frame rate in dim light")

    def _read_before(self, video) -> dict:
        """The first read of an open, before any set: the ranges and the "before" values of 4.7."""
        read = self._read_all(video)
        ranges, steps, limits = {}, {}, {}
        for name, (value, facts) in read.items():
            if facts is None:
                continue
            query = facts["query"]
            ranges[name] = (query.minimum, query.maximum, query.step, query.default_value, facts["auto_listed"])
            in_log2 = exposure_units.log2_range(query.minimum, query.maximum) if name == "exposure" else None
            steps[name] = 1 if name == "exposure" else query.step
            if name != "exposure":
                limits[name] = (query.minimum, query.maximum)
            elif in_log2 is not None:
                limits[name] = in_log2[:2]
        menu = (read["exposure"][1] or {}).get("auto_native")
        if menu in AUTO_MENU_ITEMS:
            self._menu_auto = menu
        # 4.7: the exposure of before the open in the units of the camera. The log2 value of the restore record is
        # not exact (100 becomes 78), and it has one manual mode only
        self._before_exposure = (read["exposure"][1]["native"], menu) if read["exposure"][1] else None
        self._ranges = ranges
        self._controls = read
        self._restore.read({name: value for name, (value, _) in read.items()}, steps, limits)
        return read

    def _set_and_read(self, video, changes, clamp: bool = False) -> ControlState:
        """On the worker of a bounded call: read before, set, read every control back. `clamp` (the restore): a value
        outside the range goes to the nearest end of the range."""
        if self._restore.before is None:
            self._read_before(video)
        found = {name: self._read(video, name) if name in CONTROLS else (ABSENT, None) for name in changes}
        for name in changes:
            if not found[name][0].present:
                raise CaptureFailure("set controls", f"no {name} control", code="control-failed")
        given = {name for name, setting in changes.items() if setting.value is not None}
        changes = {name: setting if name in given else ControlSetting(setting.auto, found[name][0].value)
                   for name, setting in changes.items()}
        sets = {name: self._calls(name, setting, name in given, found[name][1], clamp)
                for name, setting in changes.items()}
        # a focus set of two calls: the restore record holds the state after each call before that call, so a kill of the
        # process between the two leaves a camera that the next open knows (4.7)
        between = "focus" in sets and len(sets["focus"][0]) == 2 and found["focus"][1]["auto_native"] != 0
        focus = found["focus"][0].value if between else None
        self._restore.changed({**changes, "focus": ControlSetting(False, focus)} if between else changes)
        for name, (calls, _) in sets.items():
            for number, pairs in enumerate(calls):
                if name == "focus" and number and between:
                    now = self._get(video, abi.CID_FOCUS_ABSOLUTE)  # auto focus can have moved the lens since the read
                    focus = focus if now is None else now
                    self._restore.after_set({"focus": ControlValue(True, False, focus)})
                    self._restore.changed(changes)
                try:
                    self._set(video, name, pairs)
                except CaptureFailure as failure:
                    if name == "focus" and number and not clamp:  # the restore: auto focus was off before the open
                        self._auto_focus_back(video, found[name][1]["auto_native"], focus, failure)
                    raise
        read = self._read_all(video)
        for name, (_, sent) in sets.items():
            facts = read[name][1]
            if sent is not None and facts is not None and facts["native"] != sent:
                sleep(READ_AGAIN_S)  # one model gave the old value just after the set
                read[name] = self._read(video, name)
        state = {name: value for name, (value, _) in read.items()}
        self._restore.after_set(state)
        self._controls = read
        return state

    def _auto_focus_back(self, video, before: int | None, focus: int | None, failure: CaptureFailure) -> None:
        """The focus value failed (`failure`) after auto focus went off: auto focus goes back to `before` (A-17). When it
        cannot, the reason of the failure says it. No call after a hang or an unplug."""
        if failure.hung or getattr(failure, "native_code", None) == errno.ENODEV or before == 0:
            return
        try:
            if before is not None:
                self._restore.changed({"focus": ControlSetting(True, focus)})  # a kill after this set (4.7)
                self._set(video, "focus", [(abi.CID_FOCUS_AUTO, before)])
                return
        except CaptureFailure as second:
            if second.hung:
                raise
        failure.reason += f"; {AUTO_FOCUS_IS_OFF}"

    def _calls(self, name: str, setting: ControlSetting, given: bool, facts: dict, clamp: bool = False):
        """(the calls of one change, the native value that they send or None). A call is a list of (id, value) pairs.
        uvcvideo sends the controls of one call in its own order, and it checks a value against its auto control (A-17).
        No ioctl here: a value outside the range raises before any set."""
        value_id, auto_id = CONTROLS[name]
        query, auto_listed = facts["query"], facts["auto_listed"]
        refused = None
        if setting.auto:
            if not auto_listed:
                refused = "the camera has no auto control"
            calls, sent = [[(auto_id, self._menu_auto if name == "exposure" else 1)]], None
        elif name == "exposure":
            sent, menu = exposure_units.to_native(setting.value, query.minimum, query.maximum, query.step), abi.EXPOSURE_MANUAL
            before = self._before_exposure if clamp else None
            if before is not None and exposure_units.from_native(before[0]) == setting.value:
                # the restore: the exact value and the manual mode of before the open. A "before" value from the
                # record of 4.7.1 is in log2 seconds only; when it differs from the value of this open, it is used
                sent = min(max(before[0], query.minimum), query.maximum)
                menu = before[1] if before[1] is not None and before[1] not in AUTO_MENU_ITEMS else menu
            calls = [([(auto_id, abi.EXPOSURE_MANUAL)] if auto_listed else []) + [(value_id, sent)]]  # the menu first
            if auto_listed and menu != abi.EXPOSURE_MANUAL:
                calls.append([(auto_id, menu)])  # the driver takes a value only with the menu item MANUAL
        else:
            calls, sent = ([[(auto_id, 0)]] if auto_listed else []), None
            if given:
                value = setting.value
                if not query.minimum <= value <= query.maximum:
                    if clamp:
                        value = min(max(value, query.minimum), query.maximum)
                        logger.warning(f"Camera {self._restore.camera_id}: the {name} value {setting.value} of before "
                                       f"the open is outside the range of the camera; the restore sets {value}")
                    else:
                        refused = f"{value} is outside the range {query.minimum} to {query.maximum}"
                sent = value
                if name == "focus" or not calls:
                    calls.append([(value_id, value)])  # auto focus off in its own call: the driver sends the value first
                else:
                    calls[0].append((value_id, value))
        if sent is not None and query.flags & abi.CTRL_FLAG_INACTIVE and not auto_listed:
            refused = "the control is inactive"
        if refused is not None:
            raise CaptureFailure("set controls", f"{name}: {refused}", code="control-failed")
        return calls, sent

    # ----- USB bandwidth (4.3.10, A-22) -----

    def _read_alt(self) -> int | None:
        """`bAlternateSetting` of the VideoStreaming interface: the one value that is not 0; None for two such values
        or when no value can be read."""
        values = []
        for path in self._streams:
            text = self._system.read_text(f"{path}/bAlternateSetting")
            if text is not None and text.strip().isdigit():
                values.append(int(text))
        if not values:
            return None
        used = [value for value in values if value]
        return 0 if not used else used[0] if len(used) == 1 else None

    def _free_bandwidth(self, video, stage: str, tries_s: tuple) -> None:
        """A start and a stop of the stream at each time of `tries_s` while the camera keeps an alternate setting
        that is not 0. Only for a USB device with one VideoStreaming interface: with two, the value can be that of
        another stream, and a start and a stop here can damage its frames. With no time in `tries_s`, only the
        read of the value."""
        if len(self._streams) != 1:
            return
        v = self._v
        left = self._call(stage, "the USB state", self._read_alt, counts=False)
        if left:
            def one_try():
                for step in (lambda: self._reqbufs(video, self._buffers, stage=stage),
                             lambda: self._io(video, "streamon", v.VIDIOC_STREAMON, ctypes.c_int(CAPTURE), stage),
                             lambda: self._io(video, "streamoff", v.VIDIOC_STREAMOFF, ctypes.c_int(CAPTURE), stage),
                             lambda: self._reqbufs(video, 0, stage=stage)):
                    try:
                        step()
                    except CaptureFailure as failure:
                        # a refusal for USB bandwidth at `STREAMON` (for example `ENOSPC`) is what a try is for: its
                        # later steps still run. Each other error ends the tries at that call: the camera is not
                        # in a good state, or (`camera-in-use`) another program has the node
                        if failure.hung:  # the worker passed its limit: a hang, not an error of the try
                            raise
                        if failure.code != "usb-bandwidth":
                            return self._read_alt(), failure.code == "camera-in-use" or None
                return self._read_alt(), False
            waited, end = 0.0, False
            for at in tries_s:
                if at > waited:
                    sleep(at - waited)
                    waited = at
                left, end = self._call(stage, "the USB bandwidth release", one_try, limit_s=SLOW_LIMIT_S, counts=False)
                if not left or end is not False:
                    break
            if end:  # another program has the queue of the node now: the value is the value of its stream
                left = None
            if left:
                logger.warning(f"Camera {self._restore.camera_id}: the camera keeps USB bandwidth after its stream "
                               f"stopped (alternate setting {left}). Another camera on this USB controller can fail "
                               f"to start.")
        self._usb_alt_left = left

    # ----- close (4.3.7) -----

    def _close(self, restore: bool, keep: tuple) -> None:
        system, v = self._system, self._v
        with self._lock:
            self._closing = True
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:  # step 1
            thread.join(JOIN_S)
            if thread.is_alive():
                self._hung = True
                raise CaptureFailure("close", f"the capture thread did not stop in {JOIN_S:g} s", hung=True)
        video = self._video
        failed_before = self._failed_calls
        if video is not None:
            # step 2 (4.7): before the stream stops (A-20); never after a wedge
            if restore and self._streaming and (self._error is None or self._error.code not in WEDGE_CODES):
                self._restore.restore(lambda changes: self._call(
                    "close", "s-ext-ctrls", lambda: self._set_and_read(video, changes, clamp=True), counts=False), keep)
            if self._streaming:  # step 3
                self._quiet("close", "streamoff", lambda: self._io(video, "streamoff", v.VIDIOC_STREAMOFF,
                                                                   ctypes.c_int(CAPTURE), "close"))
                self._streaming = False
            maps, self._maps = self._maps, []

            def free():  # step 4
                for one in maps:
                    one.close()
                self._reqbufs(video, 0, stage="close")
            self._quiet("close", "reqbufs", free)
            # step 5. A try starts the stream again: not on a camera that the loop closes with no restore (a wedge),
            # that has an error, whose wait for the first frame did not pass, or that failed a call of this close
            # (for example the `STREAMOFF`, or a set of the restore). The value is read in each case, except after
            # a removal
            if self._started and (self._error is None or self._error.code != "device-removed"):
                healthy = (restore and self._first_ok and self._error is None
                           and self._failed_calls == failed_before and not self._restore.failed)
                self._free_bandwidth(video, "close", CLOSE_TRIES_S if healthy else ())
            self._video = None
            self._quiet("close", "close", lambda: _close_node(system, video))  # step 6
        self._close_meta()  # step 7

    def _close_meta(self) -> None:
        meta, self._meta = self._meta, None
        if meta is None:
            return
        system, v = self._system, self._v
        maps, self._meta_maps = self._meta_maps, []
        streaming, self._meta_streaming = self._meta_streaming, False

        def end():
            steps = [one.close for one in maps]
            if streaming:
                steps.insert(0, lambda: self._io(meta, "streamoff", v.VIDIOC_STREAMOFF, ctypes.c_int(META), "close"))
            steps += [lambda: self._reqbufs(meta, 0, META, "close"), lambda: _close_node(system, meta)]
            for step in steps:
                try:
                    step()
                except (CaptureFailure, OSError) as error:
                    if getattr(error, "hung", False):  # the worker passed its limit: no other call on the node
                        raise
                    logger.warning(f"close: the metadata node: {getattr(error, 'reason', error)}")
        self._quiet("close", "the metadata node", end)

    # ----- diagnostics (4.6.2) -----

    def diagnostics(self) -> dict:
        data = empty_diagnostics("v4l2")
        request, mode, camera, found = self._request, self._mode, self._camera, self._scan
        if request is not None:
            fps = mode_fraction(request.framerate) if request.framerate > 0 else (None, None)
            data.update(requested_fourcc=request.capture_fourcc, requested_w=request.width, requested_h=request.height,
                        requested_fps_num=fps[0], requested_fps_den=fps[1])
        data.update(self._granted)
        if mode is not None:
            data.update(delivered="jpeg")
        stamps = self._stamps
        in_camera_time = stamps.kind == "camera"
        data.update(
            clock=self._clock, tstamp_src="camera-pts" if in_camera_time else self._tstamp_src,
            ts_conversion="uvc-pts-scr-fit" if in_camera_time else "timeval-to-ns",
            sample_time_kept=stamps.driver_kept, frames=self._count, sequence_available=True,
            sequence_gaps=self._sequence_gaps, sequence_lost=self._sequence_lost,
            discontinuity_flags=self._discontinuities, error_flag_frames=self._error_flag_frames,
            zero_bytes=self._zero_bytes, corrupt_images=self.corrupt_images.count,
            corrupt_pieces=self.corrupt_images.pieces, poll_timeouts=self._poll_timeouts,
            long_intervals_with_seq_gap=self._long_with_gap, native_domain="errno", failed_calls=self._failed_calls,
            call=self._failed_call, busy_call=self._busy_call, usb_alt=self._usb_alt, usb_alt_left=self._usb_alt_left,
            buffers_requested=self._buffers if self._buffers_granted is not None else None,
            buffers_granted=self._buffers_granted, meta_node=self._meta_used, meta_flagged=self._meta_flagged,
            first_frames_dropped=self._first_dropped, dynamic_framerate_off=self._dynamic_off,
            priority_record=self.priority_record,
            kernel=".".join(self._system.kernel_release().split(".")[:2]), **self._times)
        data.update({f"{name}_param": self._parameters.get(name) for name in PARAMETERS})
        if camera is not None:
            sizes = {(m.width, m.height) for m in camera.native or ()}
            data.update(id_source=camera.id_source, has_serial=camera.has_serial, access=camera.access,
                        driver=camera.driver, interval_types=camera.interval_types, nodes_seen=found.nodes_seen,
                        nodes_skipped_meta=found.nodes_skipped_meta,
                        modes_listed=len(camera.native) if camera.native is not None else None, mjpg_sizes=len(sizes))
        self._frame_log.fill(data)
        stamps.fill(data)
        self._restore.fill(data)
        for name, values in dict(self._ranges).items():
            data.update(zip((f"{name}_min", f"{name}_max", f"{name}_step", f"{name}_default",
                             f"{name}_auto_supported"), values))
            if name == "exposure":
                data["exposure_native_at_m7"] = exposure_units.to_native(-7, values[0], values[1], values[2])
        for name, (value, facts) in dict(self._controls).items():
            data.update({f"{name}_present": value.present, f"{name}_auto": value.auto if value.present else None,
                         f"{name}_value": facts["native"] if facts else None, f"{name}_native_id": CONTROLS[name][0]})
            if name == "exposure":
                data.update(control_path="v4l2" if value.present else "none",
                            exposure_unit="100us" if value.present else "none")
        failure = self._error or self._last_failure
        if failure is not None:
            data.update(fail_code=failure.code, fail_stage=failure.stage,
                        native_code=getattr(failure, "native_code", None))
        return data


def _mode_text(mode) -> str:
    return f"{mode.width}x{mode.height} MJPG at {mode.fps:g} fps"


def _close_node(system, handle) -> None:
    try:
        system.close(handle)
    except OSError as error:
        raise errors.failure(error, "close", "close") from None


def _streaming_interfaces(system, usb_dir: str | None) -> list[str]:
    """The sysfs folders of the VideoStreaming interfaces of a USB device (A-22): class 0e, subclass 02."""
    if usb_dir is None:
        return []
    try:
        names = system.listdir(usb_dir)
    except OSError:
        return []
    return [f"{usb_dir}/{name}" for name in sorted(names)
            if (system.read_text(f"{usb_dir}/{name}/bInterfaceClass") or "").lower() == "0e"
            and system.read_text(f"{usb_dir}/{name}/bInterfaceSubClass") == "02"]

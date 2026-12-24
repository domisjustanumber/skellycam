"""A camera with corrupt images in the shared loop, on a virtual clock (T-CAP-350, T-CAP-351). No camera and no real wait.

`CorruptSource` gives one frame for each image, as the V4L2 source does (unix-capture.md 4.3.3 step 6): a split image has
the time of its first piece, up to one period early. `NowControl` does each set of the exposure search at once, in the
thread of the test.
"""

import threading
from types import SimpleNamespace

from skellycam.core.camera.capture import camera_loop
from skellycam.core.camera.capture.corrupt import CorruptImages
from skellycam.core.camera.capture.source import CapturedFrame, ControlValue, OpenedMode
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS
from skellycam.tests.capture.fake_source import synthetic_jpeg, with_comment
from skellycam.tests.capture_timings.loop_harness import ScriptSource, VClock, make_loop

EARLY = 0.9  # the first piece of a split image comes this part of a period before the image is complete
GRAY = {value: 20 + 25 * (value + 12) for value in range(-12, -4)}  # the image of each exposure value
CONTROL_THREAD = camera_loop._ControlThread


class CorruptSource(ScriptSource):
    """Image `n` is complete at `(n + 1) / fps` s after the open. `fault(n)`: None, "split" (its first piece comes early),
    "flagged" (whole, with the error flag of the driver) or "cut" (half an image with no flag)."""

    searches = True

    def __init__(self, clock, mode, fps, fault=lambda n: None, jitter=lambda n: 0):
        super().__init__(clock)
        self.mode, self.period_ns, self.fault, self.jitter = mode, 1e9 / fps, fault, jitter
        self.images, self.exposure, self.start = {}, -7, clock.now()
        self.arrivals = {}
        self.corrupt_images = CorruptImages()

    def open(self, request):
        self.start, self.frames, self.corrupt_images = self.clock.now(), 0, CorruptImages()  # as a new source
        return OpenedMode(width=1280, height=720, fps_num=self.mode, fps_den=1, format="MJPG", device_path="fake")

    def exposure_range(self):
        return -12, -5, 1

    def set_controls(self, changes):
        if "exposure" in changes:
            self.exposure = changes["exposure"].value
        return {"exposure": ControlValue(present=True, auto=False, value=self.exposure)}

    def read_frame(self, timeout_s):
        n, now = self.frames, self.clock.now()
        fault = self.fault(n)
        early = EARLY * self.period_ns if fault == "split" else 0
        arrival = self.start + round((n + 1) * self.period_ns - early) + self.jitter(n)
        if arrival > now + round(timeout_s * 1e9):
            self.clock.advance(round(timeout_s * 1e9))
            return None
        self.clock.advance(max(0, arrival - now))
        self.frames += 1
        self.arrivals[n] = arrival
        if self.exposure not in self.images:
            self.images[self.exposure] = synthetic_jpeg(1280, 720, GRAY[self.exposure])
        payload = with_comment(self.images[self.exposure], n)
        if fault in ("split", "cut"):
            payload = payload[:len(payload) // 2]
        if self.corrupt_images is not None:
            self.corrupt_images.add_image(arrival, fault is not None, fault == "flagged")
        return CapturedFrame(payload=payload, format="MJPG", arrival_ns=arrival, sample_ns=NO_SAMPLE_NS,
                             delivered_len=len(payload), driver_error=fault == "flagged", source_frame_number=n,
                             discontinuity=False, corrupt=fault is not None)


class NowControl:
    """In place of the control thread: `requests.put(("search", value))` sets the value at once."""

    def __init__(self, loop):
        self.loop, self.answered, self.stop = loop, 0, threading.Event()
        self.thread = threading.current_thread()
        self.requests = SimpleNamespace(put=lambda request: CONTROL_THREAD._search_set(self, request[1]))


def corrupt_loop(monkeypatch, mode, fps, fault=lambda n: None, *, jitter=lambda n: 0, exposure_mode="MANUAL",
                 state="ready"):
    """A real `CameraLoop` with a `CorruptSource`. (loop, source). The first image is image 0, one period from now."""
    from skellycam.core.camera.config.camera_config import CameraConfig

    monkeypatch.setattr(camera_loop, "_ControlThread", NowControl)
    clock = VClock()
    source = CorruptSource(clock, mode, fps, fault, jitter)
    loop = make_loop(monkeypatch, clock, source, state=state, config=CameraConfig(
        camera_id="a1b2", camera_index=0, exposure_mode=exposure_mode, exposure=-7, framerate=mode))
    loop.reference_rate = float(mode)
    loop.ring_writer.set_first_group_frame = lambda value: None
    loop.control = NowControl(loop)
    return loop, source

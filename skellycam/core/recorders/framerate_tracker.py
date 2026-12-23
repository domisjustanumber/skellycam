# skellycam/core/recorders/framerate_tracker.py
import time
from collections import deque
from dataclasses import dataclass

import msgspec
import numpy as np

from skellycam.core.camera.capture.rate_check import is_slow, measured_rate
from skellycam.core.ipc.frame_ring import FrameRead

MAX_FRAMERATE_TRACKER_WINDOW = 1000
FRAMERATE_UPDATE_INTERVAL = 1.0
NO_FRAME_S = 1.0  # no new frame for this time: the camera has no rate
JUDGE_AFTER_S = 1.0  # a shorter window gives no slow flag: two late frames would show as a slow camera
RATE_WINDOW_S = 3.0  # long enough that one late frame does not look like a slow camera


class CurrentFramerate(msgspec.Struct):
    mean_frame_duration_ms: float
    mean_frames_per_second: float
    frame_duration_max: float
    frame_duration_min: float
    frame_duration_mean: float
    frame_duration_stddev: float
    frame_duration_median: float
    frame_duration_coefficient_of_variation: float
    calculation_window_size: int
    framerate_source: str = ""

    @classmethod
    def from_durations_ms(cls, durations_ms: np.ndarray, framerate_source: str) -> "CurrentFramerate":
        """Compute framerate statistics from an array of frame durations in milliseconds."""
        if len(durations_ms) < 1:
            raise ValueError(f"Need at least 1 duration to compute framerate, got {len(durations_ms)}")
        mean_dur = float(np.nanmean(durations_ms))
        if mean_dur <= 0:
            raise ValueError(f"Mean frame duration is non-positive ({mean_dur}), cannot compute framerate")
        std_dur = float(np.nanstd(durations_ms))
        return cls(
            mean_frame_duration_ms=mean_dur,
            mean_frames_per_second=1e3 / mean_dur,
            frame_duration_max=float(np.nanmax(durations_ms)),
            frame_duration_min=float(np.nanmin(durations_ms)),
            frame_duration_mean=mean_dur,
            frame_duration_stddev=std_dur,
            frame_duration_median=float(np.nanmedian(durations_ms)),
            frame_duration_coefficient_of_variation=std_dur / mean_dur,
            calculation_window_size=len(durations_ms),
            framerate_source=framerate_source,
        )


class ServerFramerateCalculator:
    """The rate at which a camera delivers frames, and the frames that the app dropped, over the last `window_s`.

    `frame_number` counts each frame that the camera delivered, so a frame that the preview skips or that the app
    drops does not change the rate. `dropped_total` is the running count of the dropped frames of the camera.
    """

    def __init__(self, source_name: str, window_s: float = RATE_WINDOW_S):
        self._source_name: str = source_name
        self._window_ns: float = window_s * 1e9
        self._points: deque[tuple[int, float, int]] = deque()

    def update(self, frame_number: int | np.integer, capture_timestamp_ns: int | float, dropped_total: int = 0) -> None:
        if self._points and frame_number <= self._points[-1][0]:
            if frame_number == self._points[-1][0]:
                return
            self._points.clear()  # the camera opened again: its numbers start from 0
        self._points.append((int(frame_number), capture_timestamp_ns, dropped_total))
        while len(self._points) > 2 and self._points[1][1] <= capture_timestamp_ns - self._window_ns:
            self._points.popleft()

    @property
    def current_framerate(self) -> CurrentFramerate | None:
        if len(self._points) < 2 or self._points[-1][0] - self._points[0][0] < 2:
            return None
        numbers, times, _ = (np.array(column) for column in zip(*self._points, strict=True))
        frames = np.diff(numbers)
        # one duration for each delivered frame; the limit keeps a large jump of the number from a large array
        durations_ms = np.repeat(np.diff(times) / frames / 1e6, np.minimum(frames, MAX_FRAMERATE_TRACKER_WINDOW))
        framerate = CurrentFramerate.from_durations_ms(durations_ms=durations_ms, framerate_source=self._source_name)
        framerate.mean_frames_per_second = measured_rate(*self._points[0][:2], *self._points[-1][:2])
        return framerate

    @property
    def span_s(self) -> float:
        return (self._points[-1][1] - self._points[0][1]) / 1e9 if self._points else 0.0

    @property
    def dropped(self) -> int:
        """The frames dropped in the window; 0 when the count started again in it."""
        return max(0, self._points[-1][2] - self._points[0][2]) if self._points else 0

    def clear(self) -> None:
        """Start a new window. Keep the last point, so that the next update() gives one interval."""
        while len(self._points) > 1:
            self._points.popleft()


class CameraRateMeter:
    """The rate, the dropped frames and the slow flag of one camera for a display. The preview of SkellyCam uses it, and
    a host with its own websocket, such as FreeMoCap, uses it too: this is the one measurement of a camera rate.

    `feed` takes each frame that the host reads from the ring of the camera. `dropped_total` is
    `CameraGroup.dropped_count(camera_id)`. `report` gives the three values, some times a second. `counts` is
    `CameraGroup.capture_counts(camera_id)`."""

    def __init__(self, camera_id: str) -> None:
        self.calculator = ServerFramerateCalculator(source_name=camera_id)
        self._newest = -1
        self._newest_at = 0.0

    def feed(self, read: FrameRead, dropped_total: int) -> None:
        # The OpenCV loop before phase 3 writes source_frame_number -1 (preview.md 6.3).
        number = read.frame_number if read.source_frame_number == -1 else read.source_frame_number
        if number != self._newest:
            self._newest, self._newest_at = number, time.monotonic()
        self.calculator.update(number, read.arrival_ns, dropped_total)

    def report(self, counts: tuple[int, int | None, float | None]) -> dict:
        _, dropped_in_take, must_keep = counts
        if time.monotonic() - self._newest_at > NO_FRAME_S:
            self.calculator.clear()
        framerate = self.calculator.current_framerate
        dropped = self.calculator.dropped if dropped_in_take is None else dropped_in_take
        slow = (framerate is not None and must_keep is not None and self.calculator.span_s >= JUDGE_AFTER_S
                and is_slow(framerate.mean_frames_per_second, must_keep))
        if must_keep is None:
            self.calculator.clear()  # the frames of an opening or a search do not count for a ready camera
        return {"delivered_framerate": framerate, "dropped_count": dropped, "rate_warning": slow}


@dataclass
class FramerateTrackers:
    backend: CurrentFramerate
    frontend: CurrentFramerate


@dataclass
class FramerateTracker:
    frame_durations_ns: deque[float]
    framerate_source: str
    _last_timestamp_ns: float | None

    @classmethod
    def create(cls, framerate_source: str, recency_window_size: int = MAX_FRAMERATE_TRACKER_WINDOW) -> "FramerateTracker":
        return cls(
            frame_durations_ns=deque(maxlen=recency_window_size),
            framerate_source=framerate_source,
            _last_timestamp_ns=None,
        )

    def update(self, timestamp_ns: int) -> None:
        if self._last_timestamp_ns is not None:
            self.frame_durations_ns.append(timestamp_ns - self._last_timestamp_ns)
        self._last_timestamp_ns = timestamp_ns

    def clear(self) -> None:
        self.frame_durations_ns.clear()
        self._last_timestamp_ns = None

    @property
    def has_data(self) -> bool:
        return len(self.frame_durations_ns) >= 1

    @property
    def current_framerate(self) -> CurrentFramerate:
        if not self.has_data:
            raise ValueError(f"No frame durations recorded yet for '{self.framerate_source}'")
        durations_ms = np.array(self.frame_durations_ns) / 1e6
        return CurrentFramerate.from_durations_ms(
            durations_ms=durations_ms,
            framerate_source=self.framerate_source,
        )

    def to_string_list(self) -> list[str]:
        current = self.current_framerate
        return [
            f"Mean Frame Duration (ms): {current.mean_frame_duration_ms:.2f}",
            f"Mean FPS: {current.mean_frames_per_second:.2f}",
            f"Min Frame Duration (ms): {current.frame_duration_min:.2f}",
            f"Max Frame Duration (ms): {current.frame_duration_max:.2f}",
            f"Median Frame Duration (ms): {current.frame_duration_median:.2f}",
            f"Frame Duration StdDev (ms): {current.frame_duration_stddev:.2f}",
        ]

    def __str__(self) -> str:
        return "\n".join(self.to_string_list())

"""Clock sync of a GigE device to `time.perf_counter_ns` (specs/gige-capture.md 6.2 and 6.3).

Pure code: the broker takes the samples, this module keeps them and fits a line. No I/O.
"""
import math
from collections import deque
from dataclasses import dataclass

BURST_SAMPLES = 20  # 6.2 item 3
BURST_INTERVAL_S = 0.005
BURST_KEEP = 5
BURST_PERIOD_S = 2.0  # 6.2 item 4
WINDOW_NS = 60_000_000_000  # 6.3 item 1
MIN_SLOPE_SPAN_NS = 10_000_000_000  # 6.3 item 2
JUMP_FLOOR_NS = 1_000_000  # 6.3 item 5
JUMP_DRIFT = 500e-6  # 6.3 item 5: past each real crystal


@dataclass(frozen=True)
class LatchSample:
    """One latch: the device time in ns, the host time at the middle of the round trip, and the round trip."""
    device_ns: int
    host_ns: int
    rtt_ns: int


@dataclass(frozen=True)
class ClockFit:
    """host_ns = y0 + slope x (device_ns - x0). The residuals and round trips are for the diagnostics (6.3 item 3)."""
    x0: int
    y0: int
    slope: float
    samples: int
    residual_median_ns: int
    residual_max_ns: int
    rtt_median_ns: int
    rtt_max_ns: int
    newest_host_ns: int

    def to_host_ns(self, device_ns: int) -> int:
        return self.y0 + round(self.slope * (device_ns - self.x0))

    def as_tuple(self) -> tuple:
        """The small tuple that goes over the broker connection (6.3 item 4)."""
        return (self.x0, self.y0, self.slope, self.samples, self.residual_median_ns, self.residual_max_ns,
                self.rtt_median_ns, self.rtt_max_ns, self.newest_host_ns)

    @classmethod
    def from_tuple(cls, values) -> "ClockFit":
        return cls(*values)


def ticks_to_ns(ticks: int, tick_hz: int) -> int:
    """Device ticks to ns. The bridge counts ns (1 GHz), so this is the identity there."""
    if tick_hz == 1_000_000_000:
        return ticks
    return (ticks * 1_000_000_000) // tick_hz


def keep_best(burst: list[LatchSample], keep: int = BURST_KEEP) -> list[LatchSample]:
    """6.2 item 3: the `keep` samples with the shortest round trip, in time order."""
    best = sorted(burst, key=lambda s: s.rtt_ns)[:keep]
    return sorted(best, key=lambda s: s.host_ns)


def _median(values: list[int]) -> int:
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0
    mid = n // 2
    return ordered[mid] if n % 2 else (ordered[mid - 1] + ordered[mid]) // 2


class ClockModel:
    """The samples of one device in the window of 60 s, and its fit."""

    def __init__(self, window_ns: int = WINDOW_NS):
        self._window_ns = window_ns
        self._samples: deque[LatchSample] = deque()
        self._bursts = 0
        self.jumps = 0
        self.fit: ClockFit | None = None

    @property
    def bursts(self) -> int:
        return self._bursts

    def add_burst(self, burst: list[LatchSample]) -> ClockFit | None:
        """Keep the best samples of a burst, drop the samples older than the window, and fit again."""
        kept = keep_best(burst)
        if not kept:
            return self.fit
        offsets = [s.host_ns - s.device_ns for s in kept]
        if max(offsets) - min(offsets) > JUMP_FLOOR_NS + max(s.rtt_ns for s in kept):
            return self.fit  # the clock jumped inside the burst: the next burst shows the jump
        if self._jumped(kept):
            self.jumps += 1
            self._samples.clear()
        self._bursts += 1
        self._samples.extend(kept)
        newest = self._samples[-1].host_ns
        while self._samples and newest - self._samples[0].host_ns > self._window_ns:
            self._samples.popleft()
        span = self._samples[-1].host_ns - self._samples[0].host_ns
        self.fit = fit_line(list(self._samples), slope_free=span >= MIN_SLOPE_SPAN_NS)
        return self.fit

    def _jumped(self, burst: list[LatchSample]) -> bool:
        """6.3 item 5: the burst is further from the fit than the drift since the last burst and its round trips
        explain. A new fit for no reason costs little: it is as good as the first fit of an open."""
        if self.fit is None or not self._samples:
            return False
        off = _median([s.host_ns - self.fit.to_host_ns(s.device_ns) for s in burst])
        idle_ns = burst[0].host_ns - self._samples[-1].host_ns
        rtt_ns = _median([s.rtt_ns for s in burst]) + self.fit.rtt_median_ns
        return abs(off) > JUMP_FLOOR_NS + rtt_ns + idle_ns * JUMP_DRIFT

    def reset(self) -> None:
        """A new connection to the device: forget the window."""
        self._samples.clear()
        self._bursts = 0
        self.fit = None


def fit_line(samples: list[LatchSample], slope_free: bool = True) -> ClockFit | None:
    """6.3: least squares of host on device time, about the means of the window. `slope_free` False: slope 1."""
    if not samples:
        return None
    n = len(samples)
    # The means as integers: ns values near 2**62 lose precision in a float sum.
    x0 = sum(s.device_ns for s in samples) // n
    y0 = sum(s.host_ns for s in samples) // n
    slope = 1.0
    if slope_free and n >= 2:
        sxx = sum((s.device_ns - x0) ** 2 for s in samples)
        if sxx > 0:
            sxy = sum((s.device_ns - x0) * (s.host_ns - y0) for s in samples)
            slope = sxy / sxx
            if not math.isfinite(slope) or not 0.99 < slope < 1.01:  # 1 % is far past each real crystal
                slope = 1.0
    residuals = [abs(s.host_ns - (y0 + round(slope * (s.device_ns - x0)))) for s in samples]
    rtts = [s.rtt_ns for s in samples]
    return ClockFit(x0=x0, y0=y0, slope=slope, samples=n, residual_median_ns=_median(residuals),
                    residual_max_ns=max(residuals), rtt_median_ns=_median(rtts), rtt_max_ns=max(rtts),
                    newest_host_ns=max(s.host_ns for s in samples))

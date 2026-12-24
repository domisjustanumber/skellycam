# script-purpose: local-study (the clock models that ADR-Y81B compares; measure_camera_clock_line.py runs them)
"""The clock model of the product and the candidates of ADR-Y81B, each a subclass. Pure: no camera and no file. Python 3.13.18.

The product keeps `CameraClock`. The candidates are here only to make the numbers of the entry again."""

import statistics
from collections import deque

from skellycam.core.camera.capture.v4l2 import clock
from skellycam.core.camera.capture.v4l2.clock import CameraClock, _signed


class Blend(CameraClock):
    """(a) The old line goes into the new one over 1 s of camera time. The check of a pair uses the new line at once."""

    def __init__(self):
        super().__init__()
        self._old, self._from = None, 0  # (the time at the last fit, the ns for each tick before it), its ticks

    def reset(self):
        super().reset()
        self._old = None

    def _mix(self, ticks):
        ticks0, ns0, slope, offset = self._line
        new = ns0 + offset + slope * (ticks - ticks0)
        weight = (ticks - self._from) * slope / 1e9
        if self._old is None or weight >= 1:
            return new
        old = self._old[0] + self._old[1] * (ticks - self._from)
        return old + (new - old) * max(weight, 0)

    def _fit(self, now_ns):
        before, ticks, fits = self._line, self.pairs[-1][0], self.fits
        start = self._mix(ticks) if before is not None else None
        super()._fit(now_ns)
        if self.fits != fits and before is not None:
            self._old, self._from = (start, before[2]), ticks

    def to_ns(self, pts):
        last = self.pairs[-1][0] if self.pairs else 0
        return int(self._mix(last + _signed(pts - last))) if self._line is not None else None


class BlendFullWindow(Blend):
    """(a2) As (a), but only when the pairs of the window span 9 s or more. Made after the first result of (a)."""

    def _fit(self, now_ns):
        young = now_ns - self.pairs[0][1] < 0.9 * clock.WINDOW_NS
        super()._fit(now_ns)
        if young:
            self._old = None


class Refit(CameraClock):
    """(b) The refused pairs in a row are kept. When 30 or more span 1 s and lie on one line within 10 ms, the model uses
    that line at once. When they do not agree, the model starts again, as the product does."""
    AGREE_NS, LIMIT, SPAN_NS, OLD_RATE = 10_000_000, clock.REJECT_LIMIT, clock.MIN_SPAN_NS, False

    def __init__(self):
        self.refused, self.refits = deque(maxlen=clock.MAX_PAIRS), 0
        super().__init__()

    def reset(self):
        super().reset()
        self.refused.clear()

    def add(self, stc, ns):
        if self._line is None or not self.pairs:
            return super().add(stc, ns)
        if ns - (self.refused or self.pairs)[-1][1] > clock.GAP_NS:
            self.reset()
            return super().add(stc, ns)
        ticks0, ns0, slope, offset = self._line
        last = self.pairs[-1][0]
        late = ns - (ns0 + offset + slope * (last + _signed(stc - last) - ticks0))
        if -clock.EARLY_NS <= late <= clock.LATE_NS:
            self.refused.clear()
            return super().add(stc, ns)
        self.rejected += 1
        last = self.refused[-1][0] if self.refused else last
        self.refused.append((last + _signed(stc - last), ns))
        if len(self.refused) >= self.LIMIT and ns - self.refused[0][1] >= self.SPAN_NS:
            self._try(ns)

    def _try(self, ns):
        pairs = list(self.refused)
        slope = self._line[2] if self.OLD_RATE else half_slope(pairs)
        rest = [n - pairs[0][1] - slope * (t - pairs[0][0]) for t, n in pairs]
        if slope > 0 and max(rest) - min(rest) <= self.AGREE_NS:
            self.reset()
            self.pairs.extend(pairs)
            self.refits += 1
            if self.OLD_RATE:
                self._line, self._fit_ns, self.fits = (*pairs[0], slope, min(rest)), ns, self.fits + 1
            else:
                self._fit(ns)
        elif len(pairs) >= clock.REJECT_LIMIT:
            self.reset()


class RefitOldRate(Refit):
    """(b2) The rate of the clock does not change when its counter jumps: 10 refused pairs in a row that agree with the old
    rate move the line at once."""
    AGREE_NS, LIMIT, SPAN_NS, OLD_RATE = 5_000_000, 10, 0, True

    def _fit(self, now_ns):
        if now_ns - self.pairs[0][1] >= clock.MIN_SPAN_NS:
            super()._fit(now_ns)


class RefitQuiet(Refit):
    """(b3) As (b), but the old line gives no stamp from the 30th refused pair. Made after the first result of (b)."""

    def to_ns(self, pts):
        return None if len(self.refused) >= clock.REJECT_LIMIT else super().to_ns(pts)


def slopes(pairs, step=None):
    """The ns for each tick of the pairs `step` apart, or of all pairs."""
    count = len(pairs)
    both = ((pairs[i], pairs[i + step]) for i in range(count - step)) if step else (
        (pairs[i], pairs[j]) for i in range(count) for j in range(i + 1, count))
    return [(b[1] - a[1]) / (b[0] - a[0]) for a, b in both if b[0] != a[0]]


def half_slope(pairs):
    return statistics.median(slopes(pairs, max(1, len(pairs) // 2)) or [0])


class FirstRobust(CameraClock):
    """(c) The rate of the first line is the median of all slopes (Theil-Sen). The pairs far from that line leave the window."""

    def _rate(self, pairs):
        thin = pairs if len(pairs) <= 256 else pairs[::len(pairs) // 128]
        return statistics.median(slopes(thin) or [0])

    def _fit(self, now_ns):
        if self._line is not None:
            return super()._fit(now_ns)
        pairs = list(self.pairs)
        (ticks0, ns0), slope = pairs[0], self._rate(pairs)
        if slope <= 0:
            return
        rest = [n - ns0 - slope * (t - ticks0) for t, n in pairs]
        middle = statistics.median(rest)
        offset = min(value for value in rest if value >= middle - clock.EARLY_NS)
        self._line, self._fit_ns, self.fits = (ticks0, ns0, slope, offset), now_ns, self.fits + 1
        keep = [pair for pair, value in zip(pairs, rest) if -clock.EARLY_NS <= value - offset <= clock.LATE_NS]
        self.pairs.clear()
        self.pairs.extend(keep)


class FirstRobustHalf(FirstRobust):
    """(c2) As (c), with only the slopes of the pairs half a window apart."""

    def _rate(self, pairs):
        return half_slope(pairs)


class Window60(CameraClock):
    """Outside the question: the fit of the product with a window of 60 s."""

    def add(self, stc, ns):
        kept, clock.WINDOW_NS = clock.WINDOW_NS, 60_000_000_000
        try:
            super().add(stc, ns)
        finally:
            clock.WINDOW_NS = kept


CANDIDATES = {"today": CameraClock, "a": Blend, "a2": BlendFullWindow, "b": Refit, "b2": RefitOldRate, "b3": RefitQuiet,
              "c": FirstRobust, "c2": FirstRobustHalf, "window60": Window60}

"""The clock model of a camera: a line from the clock of the camera to the time of the laptop
(specs/unix-capture.md 4.3.9 item 3). Pure.

The model gets one pair for each good image: the camera clock of an SCR (a 32-bit counter of unknown rate) and the laptop
time at which the driver got that packet. The laptop time is late by the USB transfer (0 to about 4 ms on the system
of the measurements) and never early. One time each second the model fits a line: the rate by least squares, and the
offset so that no pair of the window is earlier than the line.
"""

from collections import deque

WRAP = 1 << 32
HALF = 1 << 31
WINDOW_NS = 10_000_000_000  # the pairs of the last 10 s
MAX_PAIRS = 2048
MIN_PAIRS = 30
MIN_SPAN_NS = 1_000_000_000  # the model is ready when its pairs span 1 s or more
REFIT_NS = 1_000_000_000
GAP_NS = 5_000_000_000  # after 5 s with no pair the counter can have wrapped unseen: the model starts again
EARLY_NS = 2_000_000  # a pair this much earlier than the line is a fault of the camera clock value: it is not used
# A pair this much later than the line is a fault too. The latest packet of a good image was 6.7 ms late in the saved
# runs of six cameras, and the longest USB transfer holds 32 packets of 1 ms.
LATE_NS = 40_000_000
REJECT_LIMIT = 30  # this many pairs in a row not used: the line is wrong, and the model starts again


def _signed(delta: int) -> int:
    """A difference of two 32-bit counter values as a number between -2^31 and 2^31."""
    delta %= WRAP
    return delta - WRAP if delta >= HALF else delta


class CameraClock:
    def __init__(self):
        self.pairs: deque[tuple[int, int]] = deque(maxlen=MAX_PAIRS)  # (camera clock counted on past its wrap, ns)
        self.fits = 0
        self.rejected = 0  # the pairs that were not used
        self._in_a_row = 0  # how many of them since the last pair that was used
        self._line: tuple[int, int, float, float] | None = None  # (ticks0, ns0, ns for each tick, offset in ns)
        self._fit_ns = 0

    @property
    def ready(self) -> bool:
        return self._line is not None

    @property
    def ticks_per_second(self) -> float | None:
        """The measured rate of the camera clock, or None before the first fit."""
        return 1e9 / self._line[2] if self._line is not None else None

    def add(self, stc: int, ns: int) -> None:
        """The pair of one frame: the camera clock `stc` of its first SCR and the laptop time `ns` of that packet."""
        if self.pairs and ns - self.pairs[-1][1] > GAP_NS:
            self.reset()
        ticks = self.pairs[-1][0] + _signed(stc - self.pairs[-1][0]) if self.pairs else stc
        if self._line is not None:
            # the offset is the earliest pair of the window, so one clock value that is too high would move each stamp;
            # one that is too low bends the line until it leaves the window
            ticks0, ns0, slope, offset = self._line
            if not -EARLY_NS <= ns - (ns0 + offset + slope * (ticks - ticks0)) <= LATE_NS:
                self.rejected += 1
                self._in_a_row += 1
                if self._in_a_row >= REJECT_LIMIT:
                    self.reset()
                return
            self._in_a_row = 0
        self.pairs.append((ticks, ns))
        while ns - self.pairs[0][1] > WINDOW_NS:
            self.pairs.popleft()
        if (len(self.pairs) >= MIN_PAIRS and ns - self.pairs[0][1] >= MIN_SPAN_NS
                and (self._line is None or ns - self._fit_ns >= REFIT_NS)):
            self._fit(ns)

    def reset(self) -> None:
        """Start again: no pair and no line."""
        self.pairs.clear()
        self._line, self._in_a_row = None, 0

    def _fit(self, now_ns: int) -> None:
        ticks0, ns0 = self.pairs[0]
        xs = [float(ticks - ticks0) for ticks, _ in self.pairs]
        ys = [float(ns - ns0) for _, ns in self.pairs]
        count = len(xs)
        mean_x, mean_y = sum(xs) / count, sum(ys) / count
        spread = sum((x - mean_x) ** 2 for x in xs)
        if spread <= 0:
            return  # a clock that does not move gives no line
        slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / spread
        if slope <= 0:
            return
        offset = min(y - slope * x for x, y in zip(xs, ys))  # the earliest pair touches the line
        self._line, self._fit_ns, self.fits = (ticks0, ns0, slope, offset), now_ns, self.fits + 1

    def to_ns(self, pts: int) -> int | None:
        """The laptop time of the camera stamp `pts` (32 bits) on the line, or None before the first fit. The stamp is
        counted past the wrap from the newest pair."""
        if self._line is None:
            return None
        ticks0, ns0, slope, offset = self._line
        ticks = self.pairs[-1][0] + _signed(pts - self.pairs[-1][0])
        return ns0 + int(offset + slope * (ticks - ticks0))

    def seconds_apart(self, pts: int, stc: int) -> float | None:
        """How far a PTS is from an SCR clock value of the same frame, in seconds by the measured rate (4.3.9 item 4)."""
        return abs(_signed(pts - stc)) * self._line[2] / 1e9 if self._line is not None else None

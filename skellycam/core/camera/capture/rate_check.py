"""The rate formula, the limits and the early decision (specs/windows-capture.md, section 10). Pure functions."""

LIMIT = 0.03  # D22: 3 % below or above the mode rate
WARM_UP_FRAMES = 90  # D21
WINDOW_FIRST = 6  # D22: warm-up frames 6 to 90
CHECK_SKIP = 15  # D32: after a live change, skip 15 frames
CHECK_FRAMES = 60  # D32: then measure over 60 frames
RECORDING_WINDOW_NS = 10**9  # 10.3: one window during a recording
SLOW_WINDOWS = 3  # 10.3 [ADR-8Z30]: a slow camera; one late or lost frame is in one window only
AUTO_REFERENCE_FPS = 30.0  # ADR-PDD3 W2: "auto" with no reported rate is checked against 30


def measured_rate(s_a: int, t_a: int, s_b: int, t_b: int) -> float:
    """(s_b - s_a) / (t_b - t_a): `s` counts each delivered frame, so missed frames do not change it (10.1)."""
    return (s_b - s_a) * 1e9 / (t_b - t_a)


def window_end(start: int, good: tuple[int, int] | None, end: tuple[int, int], corrupt: bool) -> tuple[int, int]:
    """The (number, arrival) that ends a window [86DB]: of the last good frame (`good`) when the end frame is `corrupt`,
    because the first piece of a split image comes early. `start`: the number of the first frame. When `good` is less than
    half of the window after it, of the end frame: in a short window, a frame that is some ms late gives a wrong rate."""
    return good if corrupt and good is not None and 2 * (good[0] - start) >= end[0] - start else end


def within_limit(measured: float, mode_rate: float) -> bool:
    return (1 - LIMIT) * mode_rate <= measured <= (1 + LIMIT) * mode_rate


def is_slow(measured: float, mode_rate: float) -> bool:
    return measured < (1 - LIMIT) * mode_rate


SLOW_TEXT = "Camera is slow. Try adding more light"  # camera-requests.md 1.5a [G3]
FAST_TEXT = "The camera delivers more frames than its mode rate"  # camera-requests.md 1.5a [AC5B]


def slow_reason(declared: float, measured: float) -> str:
    """The reason of a camera that fails the start-up rate check (10.4): the text by the direction (1.5a)."""
    return f"declared {declared:.2f} fps, measured {measured:.2f} fps. {SLOW_TEXT if measured < declared else FAST_TEXT}"


def early_deadline_ns(t_a: int, mode_rate: float) -> int:
    """10.2: too slow when frame s_a + 59 has not arrived by t_a + 59 / (0.97 x r)."""
    return t_a + round((CHECK_FRAMES - 1) / ((1 - LIMIT) * mode_rate) * 1e9)


class RecordingRate:
    """10.3: the rate of a camera in windows that follow each other during a recording. A window ends at the first frame
    1 s or more after its start, and the next window starts at that frame."""

    def __init__(self, mode_rate: float):
        self.mode_rate = mode_rate
        self.start: tuple[int, int] | None = None
        self.slow_windows = 0  # the slow windows that follow each other, up to the last one

    def feed(self, sfn: int, arrival_ns: int) -> float | None:
        """The rate of the window that this frame ends, else None."""
        if self.start is None:
            self.start = sfn, arrival_ns
        if arrival_ns - self.start[1] < RECORDING_WINDOW_NS:
            return None
        measured = measured_rate(*self.start, sfn, arrival_ns)
        self.start = sfn, arrival_ns
        self.slow_windows = self.slow_windows + 1 if is_slow(measured, self.mode_rate) else 0
        return measured

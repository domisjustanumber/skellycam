"""The exposure unit map of specs/unix-capture.md A-18. Pure.

SkellyCam keeps the exposure as a power of two in seconds [W D35]. V4L2 `exposure_time_absolute` is in units of
100 µs [K2].
"""

import math

NATIVE_PER_SECOND = 10_000  # 100 µs units


def to_native(value: int, low: int, high: int, step: int) -> int:
    """`clamp(floor(2^value × 10000 + 0.5), low, high)`, on the step grid of the control from its minimum (`step`
    0 or less: not known)."""
    native = min(max(math.floor(2.0 ** value * NATIVE_PER_SECOND + 0.5), low), high)
    if step and step > 1:
        native = low + int((native - low) / step + 0.5) * step
        if native > high:
            native -= step
    return native


def from_native(native: int) -> int | None:
    """The read-back: `round(log2(native / 10000))`; None for a value that is not above 0."""
    return round(math.log2(native / NATIVE_PER_SECOND)) if native > 0 else None


def log2_range(low: int, high: int) -> tuple[int, int, int] | None:
    """(min, max, step) of the control in log2 seconds, for `exposure_range()`; None when the range is not known."""
    ends = from_native(low), from_native(high)
    return (ends[0], ends[1], 1) if None not in ends and ends[0] <= ends[1] else None

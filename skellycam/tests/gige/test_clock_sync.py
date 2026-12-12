"""The clock fit of a GigE device (specs/gige-capture.md 6.2 and 6.3). Pure code, no device."""

import pytest

from skellycam.core.camera.capture.gige.clock_sync import (
    BURST_KEEP,
    MIN_SLOPE_SPAN_NS,
    ClockModel,
    LatchSample,
    fit_line,
    keep_best,
    ticks_to_ns,
)

BASE_DEVICE = 2**61  # a device clock far from the host clock, near the top of the range


def _samples(offset_ns: int, drift: float, count: int, step_ns: int, jitter_ns: int = 0) -> list[LatchSample]:
    out = []
    for i in range(count):
        device = BASE_DEVICE + i * step_ns
        host = round((device - BASE_DEVICE) * (1 + drift)) + offset_ns + (jitter_ns if i % 2 else -jitter_ns)
        out.append(LatchSample(device_ns=device, host_ns=host, rtt_ns=50_000))
    return out


def test_fit_gives_back_a_known_offset_and_drift():
    """T-GIGE-1."""
    samples = _samples(offset_ns=123_456_789, drift=40e-6, count=30, step_ns=2_000_000_000)
    fit = fit_line(samples)
    assert fit is not None
    for sample in samples:
        assert abs(fit.to_host_ns(sample.device_ns) - sample.host_ns) < 1_000
    assert fit.slope == pytest.approx(1 + 40e-6, abs=1e-9)
    assert fit.residual_max_ns < 1_000


def test_a_burst_keeps_the_samples_of_shortest_round_trip():
    """T-GIGE-2."""
    burst = [LatchSample(device_ns=i, host_ns=1000 + i, rtt_ns=rtt) for i, rtt in enumerate([9, 3, 7, 1, 8, 2, 6, 4, 5])]
    kept = keep_best(burst)
    assert len(kept) == BURST_KEEP
    assert sorted(s.rtt_ns for s in kept) == [1, 2, 3, 4, 5]
    assert [s.host_ns for s in kept] == sorted(s.host_ns for s in kept)


def test_the_slope_is_one_until_the_samples_span_ten_seconds():
    """6.3 item 2: a short span gives slope 1; a long one gives the drift."""
    model = ClockModel()
    step = 2_000_000_000
    drift = 50e-6
    bursts = MIN_SLOPE_SPAN_NS // step + 2
    for b in range(bursts):
        device = BASE_DEVICE + b * step
        host = 10**15 + round(b * step * (1 + drift))
        fit = model.add_burst([LatchSample(device + k, host + k, 40_000 + k) for k in range(8)])
        assert fit is not None
        span = (b * step)
        if span < MIN_SLOPE_SPAN_NS:
            assert fit.slope == 1.0
    assert fit.slope == pytest.approx(1 + drift, abs=1e-7)
    assert model.bursts == bursts


def test_a_slope_far_from_one_is_refused():
    samples = [LatchSample(BASE_DEVICE + i * 10**9, i * 2 * 10**9, 1) for i in range(5)]
    fit = fit_line(samples)
    assert fit is not None and fit.slope == 1.0


def test_reset_forgets_the_window():
    model = ClockModel()
    model.add_burst(_samples(0, 0.0, 5, 1_000_000))
    model.reset()
    assert model.fit is None and model.bursts == 0


def test_ticks_to_ns():
    assert ticks_to_ns(123, 1_000_000_000) == 123
    assert ticks_to_ns(125_000_000, 125_000_000) == 1_000_000_000


def test_the_fit_goes_over_the_connection_as_a_tuple():
    fit = fit_line(_samples(5, 0.0, 6, 1_000_000))
    assert fit is not None
    assert type(fit).from_tuple(fit.as_tuple()) == fit

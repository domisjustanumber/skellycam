"""Mirror tests for vendored FrameBundleId (keep aligned with freemocap)."""

from skellycam.core.types.bundle_id import FrameBundleId


def test_ordering_matches_freemocap_contract() -> None:
    low = FrameBundleId(capture_time_ns=10, grab_sequence=1)
    high = FrameBundleId(capture_time_ns=20, grab_sequence=0)
    assert low < high
    assert {low: True}[low] is True

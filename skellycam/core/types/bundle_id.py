# Vendored copy of freemocap.core.types.bundle_id.FrameBundleId — keep in sync with FMC.
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, order=True)
class FrameBundleId:
    """Opaque handle for one synchronized multicam capture.

    Assigned in skellycam at multiframe complete. FreeMoCap passes this type
    through messages and dict keys only; do not interpret ``grab_sequence``
    arithmetically in freemocap code.
    """

    capture_time_ns: int
    grab_sequence: int

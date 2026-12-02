from __future__ import annotations

from dataclasses import dataclass, field

from skellycam.core.types.bundle_id import FrameBundleId
from skellycam.core.types.type_overloads import CameraIdString


@dataclass
class BundleRetentionEntry:
    """One retained bundle: shared logical slot, per-camera ring indices (I3)."""

    bundle_id: FrameBundleId
    logical_slot_id: int
    per_camera_ring_index: dict[CameraIdString, int]
    pinned: bool = False
    jpeg_ready: bool = False


@dataclass
class BundleRetentionMap:
    """Maps ``FrameBundleId`` → retention entry for one camera group."""

    by_bundle_id: dict[FrameBundleId, BundleRetentionEntry] = field(default_factory=dict)
    by_logical_slot: dict[int, FrameBundleId] = field(default_factory=dict)

    def register(self, entry: BundleRetentionEntry) -> None:
        self.store(entry)

    def store(self, entry: BundleRetentionEntry) -> None:
        """Insert or replace an entry (required for Manager proxy dicts)."""
        self.by_bundle_id[entry.bundle_id] = entry
        self.by_logical_slot[entry.logical_slot_id] = entry.bundle_id

    def evict(self, bundle_id: FrameBundleId) -> BundleRetentionEntry | None:
        entry = self.by_bundle_id.pop(bundle_id, None)
        if entry is None:
            return None
        self.by_logical_slot.pop(entry.logical_slot_id, None)
        return entry

    def get(self, bundle_id: FrameBundleId) -> BundleRetentionEntry | None:
        return self.by_bundle_id.get(bundle_id)

"""Cross-process ref-counts keyed by logical retention slot (I4, R25)."""

from __future__ import annotations

import multiprocessing
from dataclasses import dataclass, field


@dataclass
class SharedBundleRefCounts:
    """Admission pin + view leases per logical slot, safe across processes via Value locks."""

    pool_size: int
    admission_pins: list = field(default_factory=list)
    view_counts: list = field(default_factory=list)

    @classmethod
    def create(cls, pool_size: int) -> SharedBundleRefCounts:
        return cls(
            pool_size=pool_size,
            admission_pins=[multiprocessing.Value("i", 0) for _ in range(pool_size)],
            view_counts=[multiprocessing.Value("i", 0) for _ in range(pool_size)],
        )

    def _admission(self, logical_slot_id: int):
        return self.admission_pins[logical_slot_id]

    def _views(self, logical_slot_id: int):
        return self.view_counts[logical_slot_id]

    def admission_pin_count(self, logical_slot_id: int) -> int:
        with self._admission(logical_slot_id).get_lock():
            return int(self._admission(logical_slot_id).value)

    def set_admission_pin(self, logical_slot_id: int, pinned: bool) -> None:
        with self._admission(logical_slot_id).get_lock():
            self._admission(logical_slot_id).value = 1 if pinned else 0

    def view_count(self, logical_slot_id: int) -> int:
        with self._views(logical_slot_id).get_lock():
            return int(self._views(logical_slot_id).value)

    def increment_views(self, logical_slot_id: int) -> int:
        with self._views(logical_slot_id).get_lock():
            self._views(logical_slot_id).value += 1
            return int(self._views(logical_slot_id).value)

    def decrement_views(self, logical_slot_id: int) -> int:
        with self._views(logical_slot_id).get_lock():
            self._views(logical_slot_id).value = max(0, self._views(logical_slot_id).value - 1)
            return int(self._views(logical_slot_id).value)

    def clear_slot(self, logical_slot_id: int) -> None:
        with self._admission(logical_slot_id).get_lock():
            self._admission(logical_slot_id).value = 0
        with self._views(logical_slot_id).get_lock():
            self._views(logical_slot_id).value = 0

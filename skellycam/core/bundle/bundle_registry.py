"""Per camera-group bundle retention: write/ready/in-flight index pool.

Race mitigations implemented here (see PLAN_realtime_pipeline_ring.md):
  R1  index pool ``2+D``; new write only from free logical slots
  R2  ``release_bundle`` requires view_count==0 (and JPEG ready)
  R3  ``get_frame_view`` raises if bundle evicted from map
  R5  ``CameraGroupBundleLock`` serializes promote vs pin/release/read
  R16 retained slot count under single lock in promote/pin paths
  R20 promote only via ``on_multiframe_complete`` (all cameras' indices supplied)
"""

from __future__ import annotations

import logging
import multiprocessing
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import uuid4

import numpy as np

from skellycam.core.bundle.bundle_refcount import SharedBundleRefCounts
from skellycam.core.bundle.bundle_retention_types import (
    BundleRetentionEntry,
    BundleRetentionMap,
)
from skellycam.core.ipc.shared_memory.camera_group_shared_memory import CameraGroupSharedMemory
from skellycam.core.types.bundle_id import FrameBundleId
from skellycam.core.types.frontend_payload_bytearray import assemble_frontend_jpeg_from_slot_views
from skellycam.core.types.type_overloads import CameraGroupIdString, CameraIdString

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ViewHandle:
    """Lease from ``acquire_view``; must ``release_view`` before ``release_bundle`` (R2)."""

    handle_id: str
    camera_group_id: CameraGroupIdString
    bundle_id: FrameBundleId
    camera_id: CameraIdString
    logical_slot_id: int


@dataclass
class BundleRetentionMetrics:
    capture_write_dropped_no_slot: int = 0
    capture_ready_slot_replaced: int = 0


class CameraGroupBundleLock:
    """One mutex per camera group for promote / pin / release / latest_complete (R5)."""

    def __init__(self) -> None:
        self._lock = multiprocessing.RLock()

    def acquire(self) -> None:
        self._lock.acquire()

    def release(self) -> None:
        self._lock.release()

    def __enter__(self) -> CameraGroupBundleLock:
        self.acquire()
        return self

    def __exit__(self, *args: object) -> None:
        self.release()


@dataclass
class CameraGroupBundleRegistry:
    """Retention state for one camera group."""

    camera_group_id: CameraGroupIdString
    lock: CameraGroupBundleLock = field(default_factory=CameraGroupBundleLock)
    metrics: BundleRetentionMetrics = field(default_factory=BundleRetentionMetrics)
    retention_map: BundleRetentionMap = field(default_factory=BundleRetentionMap)

    processing_slots: int = 0
    pool_size: int = 0
    _shm: CameraGroupSharedMemory | None = None
    _refcounts: SharedBundleRefCounts | None = None
    _ready_bundle_id: FrameBundleId | None = None
    _write_logical_slot: int | None = None
    _in_flight: Any = field(default_factory=set)
    _free_logical_slots: Any = field(default_factory=set)
    _realtime_pipeline_active: bool = False
    _active_views: dict[str, ViewHandle] = field(default_factory=dict)
    _cross_process: bool = False
    _shared_state: Any = None

    def __post_init__(self) -> None:
        self._grab_sequence = multiprocessing.Value("q", 0)

    def __getstate__(self) -> dict[str, Any]:
        state = self.__dict__.copy()
        # Shared-memory handles and active view leases are process-local. Worker
        # processes recreate SHM from DTOs after spawn instead of unpickling it.
        state["_shm"] = None
        state["_active_views"] = {}
        return state

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._shm = None
        self._active_views = {}

    def _get_ready_bundle_id(self) -> FrameBundleId | None:
        if self._shared_state is not None:
            return self._shared_state.ready_bundle_id
        return self._ready_bundle_id

    def _set_ready_bundle_id(self, value: FrameBundleId | None) -> None:
        if self._shared_state is not None:
            self._shared_state.ready_bundle_id = value
        else:
            self._ready_bundle_id = value

    def _get_write_logical_slot(self) -> int | None:
        if self._shared_state is not None:
            slot = self._shared_state.write_logical_slot
            return None if slot is None else int(slot)
        return self._write_logical_slot

    def _set_write_logical_slot(self, value: int | None) -> None:
        if self._shared_state is not None:
            self._shared_state.write_logical_slot = value
        else:
            self._write_logical_slot = value

    @classmethod
    def create_cross_process(
        cls,
        *,
        camera_group_id: CameraGroupIdString,
        retention_by_bundle_id: Any,
        retention_by_logical_slot: Any,
        in_flight: Any,
        free_logical_slots: Any,
        shared_state: Any,
    ) -> CameraGroupBundleRegistry:
        retention_map = BundleRetentionMap()
        retention_map.by_bundle_id = retention_by_bundle_id
        retention_map.by_logical_slot = retention_by_logical_slot
        return cls(
            camera_group_id=camera_group_id,
            retention_map=retention_map,
            _in_flight=in_flight,
            _free_logical_slots=free_logical_slots,
            _shared_state=shared_state,
            _cross_process=True,
        )

    def _in_flight_contains(self, bundle_id: FrameBundleId) -> bool:
        return bundle_id in self._in_flight

    def _in_flight_add(self, bundle_id: FrameBundleId) -> None:
        if isinstance(self._in_flight, set):
            self._in_flight.add(bundle_id)
        elif bundle_id not in self._in_flight:
            self._in_flight.append(bundle_id)

    def _in_flight_discard(self, bundle_id: FrameBundleId) -> None:
        if isinstance(self._in_flight, set):
            self._in_flight.discard(bundle_id)
        elif bundle_id in self._in_flight:
            self._in_flight.remove(bundle_id)

    def _in_flight_clear(self) -> None:
        if isinstance(self._in_flight, set):
            self._in_flight.clear()
        else:
            del self._in_flight[:]

    def _in_flight_len(self) -> int:
        return len(self._in_flight)

    def _in_flight_items(self) -> list[FrameBundleId]:
        return list(self._in_flight)

    def _free_slots_add(self, slot_id: int) -> None:
        if isinstance(self._free_logical_slots, set):
            self._free_logical_slots.add(slot_id)
        elif slot_id not in self._free_logical_slots:
            self._free_logical_slots.append(slot_id)

    def _free_slots_discard(self, slot_id: int) -> None:
        if isinstance(self._free_logical_slots, set):
            self._free_logical_slots.discard(slot_id)
        elif slot_id in self._free_logical_slots:
            self._free_logical_slots.remove(slot_id)

    def _free_slots_sorted(self) -> list[int]:
        return sorted(self._free_logical_slots)

    def _reset_free_slots(self, pool_size: int) -> None:
        if isinstance(self._free_logical_slots, set):
            self._free_logical_slots = set(range(pool_size))
        else:
            self._free_logical_slots[:] = list(range(pool_size))

    def set_shm(self, shm: CameraGroupSharedMemory) -> None:
        self._shm = shm

    @property
    def realtime_pipeline_active(self) -> bool:
        return self._realtime_pipeline_active

    def set_realtime_pipeline_active(self, active: bool) -> None:
        self._realtime_pipeline_active = active

    def set_retention_depth(self, processing_slots: int) -> None:
        """Size index pool to ``2 + processing_slots`` (I19)."""
        if processing_slots < 1:
            raise ValueError("processing_slots must be >= 1")
        pool_size = 2 + processing_slots
        with self.lock:
            if self._shared_state is not None:
                shared_slots = int(self._shared_state.processing_slots)
                if shared_slots >= 1:
                    self.processing_slots = shared_slots
                    self.pool_size = int(self._shared_state.pool_size)
                    return
            self.processing_slots = processing_slots
            self.pool_size = pool_size
            if self._refcounts is None:
                self._refcounts = SharedBundleRefCounts.create(pool_size)
            elif self._refcounts.pool_size < pool_size:
                raise ValueError(
                    f"Requested pool_size {pool_size} exceeds preallocated "
                    f"refcount pool {self._refcounts.pool_size}"
                )
            if self._cross_process:
                self.retention_map.by_bundle_id.clear()
                self.retention_map.by_logical_slot.clear()
                if self._shared_state is not None:
                    self._shared_state.processing_slots = processing_slots
                    self._shared_state.pool_size = pool_size
            else:
                self.retention_map = BundleRetentionMap()
            self._in_flight_clear()
            self._set_ready_bundle_id(None)
            self._reset_free_slots(pool_size)
            self._set_write_logical_slot(self._take_free_logical_slot_locked())
            logger.info(
                "Bundle retention for group %s: processing_slots=%s pool_size=%s",
                self.camera_group_id,
                processing_slots,
                pool_size,
            )

    @property
    def retention_configured(self) -> bool:
        return self.pool_size > 0 and self._refcounts is not None

    def latest_complete_bundle_id(self) -> FrameBundleId | None:
        with self.lock:
            return self._get_ready_bundle_id()

    def clear_ready_slot(self) -> None:
        """Clear the **ready** slot after admission (shared when cross-process)."""
        with self.lock:
            self._set_ready_bundle_id(None)

    def bundle_readable(self, bundle_id: FrameBundleId) -> bool:
        with self.lock:
            return self._bundle_readable_locked(bundle_id)

    def on_multiframe_complete(
        self,
        capture_time_ns: int,
        per_camera_ring_index: dict[CameraIdString, int],
    ) -> FrameBundleId | None:
        """Promote write→ready; assign ``FrameBundleId``; pick new write (R1, R20)."""
        with self.lock:
            if not self.retention_configured:
                return None
            if self._get_write_logical_slot() is None:
                self.metrics.capture_write_dropped_no_slot += 1
                return None
            if not self._can_promote_locked():
                self.metrics.capture_write_dropped_no_slot += 1
                return None

            new_write_slot = self._take_free_logical_slot_locked()
            if new_write_slot is None:
                self.metrics.capture_write_dropped_no_slot += 1
                return None

            with self._grab_sequence.get_lock():
                self._grab_sequence.value += 1
                grab_sequence = int(self._grab_sequence.value)

            bundle_id = FrameBundleId(
                capture_time_ns=capture_time_ns,
                grab_sequence=grab_sequence,
            )
            write_slot = self._get_write_logical_slot()
            entry = BundleRetentionEntry(
                bundle_id=bundle_id,
                logical_slot_id=write_slot,
                per_camera_ring_index=dict(per_camera_ring_index),
            )
            self.retention_map.register(entry)

            ready_id = self._get_ready_bundle_id()
            if ready_id is not None:
                ready_entry = self.retention_map.get(ready_id)
                if ready_entry is not None and not ready_entry.pinned:
                    self._evict_bundle_locked(ready_id)
                    self.metrics.capture_ready_slot_replaced += 1

            self._set_ready_bundle_id(bundle_id)
            self._set_write_logical_slot(new_write_slot)
            logger.debug(
                "Promoted bundle %s for group %s (ready slot)",
                bundle_id,
                self.camera_group_id,
            )
            return bundle_id

    def pin_bundle(self, bundle_id: FrameBundleId) -> bool:
        with self.lock:
            entry = self.retention_map.get(bundle_id)
            if entry is None or not self._bundle_readable_locked(bundle_id):
                return False
            if entry.pinned:
                return True
            if self._get_ready_bundle_id() != bundle_id:
                return False
            self.retention_map.store(replace(entry, pinned=True))
            self._refcounts.set_admission_pin(entry.logical_slot_id, True)
            self._in_flight_add(bundle_id)
            self._set_ready_bundle_id(None)
            return True

    def mark_bundle_jpeg_ready(self, bundle_id: FrameBundleId) -> None:
        with self.lock:
            entry = self.retention_map.get(bundle_id)
            if entry is not None:
                self.retention_map.store(replace(entry, jpeg_ready=True))

    def release_bundle(self, bundle_id: FrameBundleId) -> bool:
        """Free SHM slot when admission pin cleared, no views, JPEG ready (R2)."""
        with self.lock:
            entry = self.retention_map.get(bundle_id)
            if entry is None:
                return False
            if not entry.pinned:
                return False
            if not entry.jpeg_ready:
                return False
            if self._refcounts.view_count(entry.logical_slot_id) != 0:
                return False
            if self._refcounts.admission_pin_count(entry.logical_slot_id) == 0:
                return False

            self._refcounts.set_admission_pin(entry.logical_slot_id, False)
            self._refcounts.clear_slot(entry.logical_slot_id)
            self._evict_bundle_locked(bundle_id)
            self._in_flight_discard(bundle_id)
            self._free_slots_add(entry.logical_slot_id)
            return True

    def acquire_view(
        self,
        camera_id: CameraIdString,
        bundle_id: FrameBundleId,
    ) -> ViewHandle | None:
        with self.lock:
            entry = self.retention_map.get(bundle_id)
            if entry is None or not entry.pinned:
                return None
            if camera_id not in entry.per_camera_ring_index:
                return None
            self._refcounts.increment_views(entry.logical_slot_id)
            handle = ViewHandle(
                handle_id=uuid4().hex,
                camera_group_id=self.camera_group_id,
                bundle_id=bundle_id,
                camera_id=camera_id,
                logical_slot_id=entry.logical_slot_id,
            )
            self._active_views[handle.handle_id] = handle
            return handle

    def release_view(self, handle: ViewHandle) -> None:
        with self.lock:
            stored = self._active_views.pop(handle.handle_id, None)
            if stored is None:
                return
            self._refcounts.decrement_views(stored.logical_slot_id)

    def get_frame_view(
        self,
        camera_id: CameraIdString,
        bundle_id: FrameBundleId,
    ) -> np.ndarray:
        """Zero-copy image view; caller should hold an active view lease (R3)."""
        with self.lock:
            entry = self.retention_map.get(bundle_id)
            if entry is None or not self._bundle_readable_locked(bundle_id):
                raise ValueError(f"Bundle {bundle_id} is not readable")
            if camera_id not in entry.per_camera_ring_index:
                raise ValueError(f"Camera {camera_id} not in bundle {bundle_id}")
            ring_index = entry.per_camera_ring_index[camera_id]
            shm = self._shm
            if shm is None:
                raise RuntimeError("Shared memory not attached to bundle registry")
        frame = shm.camera_shms[camera_id].view_slot_at_index(index=ring_index)
        return np.asarray(frame.image[0])

    def build_frontend_jpeg(
        self,
        bundle_id: FrameBundleId,
        display_image_sizes: dict[CameraIdString, dict[str, float]] | None = None,
    ) -> bytearray:
        with self.lock:
            entry = self.retention_map.get(bundle_id)
            if entry is None or self._shm is None:
                raise ValueError(f"Bundle {bundle_id} not available for JPEG encode")
            slot_views = {
                camera_id: self._shm.camera_shms[camera_id].view_slot_at_index(
                    index=entry.per_camera_ring_index[camera_id],
                )
                for camera_id in entry.per_camera_ring_index
            }
        _frame_number, _timestamp, payload = assemble_frontend_jpeg_from_slot_views(
            slot_views,
            display_image_sizes=display_image_sizes,
        )
        return payload

    def force_release_all_in_flight(self) -> None:
        """Resync helper (R18): drop all pinned in-flight bundles."""
        with self.lock:
            for bundle_id in self._in_flight_items():
                entry = self.retention_map.get(bundle_id)
                if entry is None:
                    continue
                self._refcounts.clear_slot(entry.logical_slot_id)
                self._evict_bundle_locked(bundle_id)
                self._free_slots_add(entry.logical_slot_id)
            self._in_flight_clear()
            ready = self._get_ready_bundle_id()
            if ready is not None:
                ready_entry = self.retention_map.get(ready)
                if ready_entry is not None and not ready_entry.pinned:
                    self._evict_bundle_locked(ready)
                self._set_ready_bundle_id(None)

    def _bundle_readable_locked(self, bundle_id: FrameBundleId) -> bool:
        entry = self.retention_map.get(bundle_id)
        return entry is not None and bundle_id in self.retention_map.by_bundle_id

    def _can_promote_locked(self) -> bool:
        """Need room for former write (ready) + new write index (R16)."""
        occupied = self._in_flight_len()
        if self._get_ready_bundle_id() is not None:
            occupied += 1
        write_slot = self._get_write_logical_slot()
        if write_slot is not None:
            occupied += 1
        return occupied < self.pool_size

    def _take_free_logical_slot_locked(self) -> int | None:
        pinned_slots = {
            self.retention_map.get(bid).logical_slot_id
            for bid in self._in_flight_items()
            if self.retention_map.get(bid) is not None
        }
        write_slot = self._get_write_logical_slot()
        if write_slot is not None:
            pinned_slots.add(write_slot)
        ready_id = self._get_ready_bundle_id()
        if ready_id is not None:
            ready_entry = self.retention_map.get(ready_id)
            if ready_entry is not None:
                pinned_slots.add(ready_entry.logical_slot_id)

        for slot_id in self._free_slots_sorted():
            if slot_id not in pinned_slots:
                self._free_slots_discard(slot_id)
                return slot_id
        return None

    def _evict_bundle_locked(self, bundle_id: FrameBundleId) -> None:
        entry = self.retention_map.evict(bundle_id)
        if entry is None:
            return
        if self._get_ready_bundle_id() == bundle_id:
            self._set_ready_bundle_id(None)
        self._in_flight_discard(bundle_id)
        self._free_slots_add(entry.logical_slot_id)

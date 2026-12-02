"""FMC-facing bundle API — import this module from FreeMoCap (Stage 02 boundary)."""

from __future__ import annotations

import logging
import multiprocessing
from multiprocessing.managers import SyncManager
from multiprocessing.sharedctypes import Synchronized

import numpy as np

from skellycam.core.bundle.bundle_registry import (
    BundleRetentionMetrics,
    CameraGroupBundleRegistry,
    ViewHandle,
)
from typing import Protocol, runtime_checkable

from skellycam.core.ipc.shared_memory.camera_group_shared_memory import (
    CameraGroupSharedMemory,
    CameraGroupSharedMemoryDTO,
)
from skellycam.core.types.bundle_id import FrameBundleId
from skellycam.core.types.type_overloads import CameraGroupIdString, CameraIdString

logger = logging.getLogger(__name__)


@runtime_checkable
class _CameraGroupForBundleRegistry(Protocol):
    """Duck-typed camera group (avoids circular import of ``CameraGroup``)."""

    @property
    def id(self) -> CameraGroupIdString: ...

    shm: CameraGroupSharedMemory | None
    bundle_registry: object | None

_REGistries: dict[CameraGroupIdString, CameraGroupBundleRegistry] = {}
_REGISTRY_MANAGER: SyncManager | None = None
_MAX_PROCESSING_SLOTS = 8
_PROCESSING_SLOTS_BY_GROUP: dict[CameraGroupIdString, Synchronized] = {}


def _registry_manager() -> SyncManager:
    global _REGISTRY_MANAGER
    if _REGISTRY_MANAGER is None:
        _REGISTRY_MANAGER = multiprocessing.Manager()
    return _REGISTRY_MANAGER


def get_or_create_bundle_processing_slots(
    camera_group_id: CameraGroupIdString,
) -> Synchronized:
    """Shared slot count for retention depth (pass into camera worker spawn kwargs)."""
    if camera_group_id not in _PROCESSING_SLOTS_BY_GROUP:
        _PROCESSING_SLOTS_BY_GROUP[camera_group_id] = multiprocessing.Value("i", 0)
    return _PROCESSING_SLOTS_BY_GROUP[camera_group_id]


def register_process_bundle_registry(
    registry: CameraGroupBundleRegistry,
    *,
    processing_slots: Synchronized | None = None,
) -> None:
    """Bind a registry in this process (camera/aggregator workers on Windows spawn)."""
    _REGistries[registry.camera_group_id] = registry
    if processing_slots is not None:
        _PROCESSING_SLOTS_BY_GROUP[registry.camera_group_id] = processing_slots


def bind_bundle_processing_slots(
    camera_group_id: CameraGroupIdString,
    processing_slots: Synchronized,
) -> None:
    """Set shared processing_slots Value (same object camera workers hold)."""
    _PROCESSING_SLOTS_BY_GROUP[camera_group_id] = processing_slots


def ensure_bundle_retention_configured(camera_group_id: CameraGroupIdString) -> None:
    """Apply ``set_retention_depth`` in this process when startup gate ran elsewhere."""
    slots = _PROCESSING_SLOTS_BY_GROUP.get(camera_group_id)
    if slots is None:
        return
    depth = int(slots.value)
    if depth < 1:
        return
    registry = _REGistries.get(camera_group_id)
    if registry is None or registry.retention_configured:
        return
    registry.set_retention_depth(depth)
    logger.info(
        "Bundle retention mirrored in worker for group %s: processing_slots=%s",
        camera_group_id,
        depth,
    )


def attach_bundle_registry(
    camera_group: _CameraGroupForBundleRegistry,
) -> CameraGroupBundleRegistry:
    """Register a camera group for bundle APIs; call when the group is created."""
    existing = _REGistries.get(camera_group.id)
    if existing is not None:
        camera_group.bundle_registry = existing
        if camera_group.shm is not None:
            existing.set_shm(camera_group.shm)
        return existing

    mgr = _registry_manager()
    pool_cap = 2 + _MAX_PROCESSING_SLOTS
    from skellycam.core.bundle.bundle_refcount import SharedBundleRefCounts

    shared_state = mgr.Namespace()
    shared_state.ready_bundle_id = None
    shared_state.write_logical_slot = None
    shared_state.processing_slots = 0
    shared_state.pool_size = 0

    registry = CameraGroupBundleRegistry.create_cross_process(
        camera_group_id=camera_group.id,
        retention_by_bundle_id=mgr.dict(),
        retention_by_logical_slot=mgr.dict(),
        in_flight=mgr.list(),
        free_logical_slots=mgr.list(),
        shared_state=shared_state,
    )
    registry._refcounts = SharedBundleRefCounts.create(pool_cap)
    if camera_group.shm is not None:
        registry.set_shm(camera_group.shm)
    _REGistries[camera_group.id] = registry
    camera_group.bundle_registry = registry
    get_or_create_bundle_processing_slots(camera_group.id)
    return registry


def detach_bundle_registry(camera_group_id: CameraGroupIdString) -> None:
    _REGistries.pop(camera_group_id, None)
    _PROCESSING_SLOTS_BY_GROUP.pop(camera_group_id, None)


def get_or_create_bundle_registry(
    camera_group_id: CameraGroupIdString,
) -> CameraGroupBundleRegistry:
    if camera_group_id not in _REGistries:
        raise KeyError(
            f"No bundle registry for camera group {camera_group_id!r}; "
            "attach_bundle_registry when the group starts."
        )
    return _REGistries[camera_group_id]


def _registry(camera_group_id: CameraGroupIdString) -> CameraGroupBundleRegistry:
    return get_or_create_bundle_registry(camera_group_id)


def set_retention_depth(camera_group_id: CameraGroupIdString, processing_slots: int) -> None:
    _registry(camera_group_id).set_retention_depth(processing_slots)


def set_realtime_pipeline_active(camera_group_id: CameraGroupIdString, active: bool) -> None:
    _registry(camera_group_id).set_realtime_pipeline_active(active)


def latest_complete_bundle_id(camera_group_id: CameraGroupIdString) -> FrameBundleId | None:
    return _registry(camera_group_id).latest_complete_bundle_id()


def clear_ready_slot(camera_group_id: CameraGroupIdString) -> None:
    _registry(camera_group_id).clear_ready_slot()


def bundle_readable(camera_group_id: CameraGroupIdString, bundle_id: FrameBundleId) -> bool:
    return _registry(camera_group_id).bundle_readable(bundle_id)


def pin_bundle(camera_group_id: CameraGroupIdString, bundle_id: FrameBundleId) -> bool:
    return _registry(camera_group_id).pin_bundle(bundle_id)


def mark_bundle_jpeg_ready(camera_group_id: CameraGroupIdString, bundle_id: FrameBundleId) -> None:
    _registry(camera_group_id).mark_bundle_jpeg_ready(bundle_id)


def release_bundle(camera_group_id: CameraGroupIdString, bundle_id: FrameBundleId) -> bool:
    return _registry(camera_group_id).release_bundle(bundle_id)


def acquire_view(
    camera_group_id: CameraGroupIdString,
    camera_id: CameraIdString,
    bundle_id: FrameBundleId,
) -> ViewHandle | None:
    return _registry(camera_group_id).acquire_view(camera_id, bundle_id)


def release_view(handle: ViewHandle) -> None:
    _registry(handle.camera_group_id).release_view(handle)


def get_frame_view(
    camera_group_id: CameraGroupIdString,
    camera_id: CameraIdString,
    bundle_id: FrameBundleId,
) -> np.ndarray:
    return _registry(camera_group_id).get_frame_view(camera_id, bundle_id)


def build_frontend_jpeg(
    camera_group_id: CameraGroupIdString,
    bundle_id: FrameBundleId,
    display_image_sizes: dict[CameraIdString, dict[str, float]] | None = None,
) -> bytearray:
    return _registry(camera_group_id).build_frontend_jpeg(
        bundle_id,
        display_image_sizes=display_image_sizes,
    )


def on_multiframe_complete(
    camera_group_id: CameraGroupIdString,
    capture_time_ns: int,
    per_camera_ring_index: dict[CameraIdString, int],
) -> FrameBundleId | None:
    """Capture/orchestrator entry: promote write→ready (grab_sequence increment)."""
    return _registry(camera_group_id).on_multiframe_complete(
        capture_time_ns,
        per_camera_ring_index,
    )


def get_bundle_retention_metrics(
    camera_group_id: CameraGroupIdString,
) -> BundleRetentionMetrics:
    return _registry(camera_group_id).metrics


def sync_bundle_registry_shm(camera_group: _CameraGroupForBundleRegistry) -> None:
    """Attach SHM after camera group start."""
    if camera_group.id in _REGistries and camera_group.shm is not None:
        _REGistries[camera_group.id].set_shm(camera_group.shm)


def sync_bundle_registry_shm_dto(
    camera_group_id: CameraGroupIdString,
    shm_dto: CameraGroupSharedMemoryDTO,
    *,
    read_only: bool = True,
) -> None:
    """Attach group SHM in a worker process from the published DTO."""
    if camera_group_id not in _REGistries:
        return
    shm = CameraGroupSharedMemory.recreate(shm_dto=shm_dto, read_only=read_only)
    _REGistries[camera_group_id].set_shm(shm)

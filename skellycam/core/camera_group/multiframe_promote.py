"""Promote a synchronized multiframe wave into the bundle retention registry."""

from __future__ import annotations

import logging
import time

from skellycam.core.camera_group.camera_orchestrator import CameraOrchestrator
from skellycam.core.ipc.shared_memory.camera_group_shared_memory import CameraGroupSharedMemory
from skellycam.core.types.bundle_id import FrameBundleId
from skellycam.core.types.type_overloads import CameraGroupIdString, CameraIdString

logger = logging.getLogger(__name__)


def _capture_time_ns_for_multiframe(
    shm: CameraGroupSharedMemory,
    frame_number: int,
    camera_ids: list[CameraIdString],
) -> int:
    midpoints: list[int] = []
    try:
        frames = shm.get_images_by_frame_number(frame_number)
    except Exception as exc:
        logger.warning(
            "bundle promote: could not read multiframe %s from SHM: %s",
            frame_number,
            exc,
        )
        return time.perf_counter_ns()

    for camera_id in camera_ids:
        rec = frames.get(camera_id)
        if rec is None:
            continue
        pre = int(rec.frame_metadata.timestamps.pre_frame_grab_ns[0])
        post = int(rec.frame_metadata.timestamps.post_frame_grab_ns[0])
        if pre > 0 and post > 0:
            midpoints.append((pre + post) // 2)
    if not midpoints:
        return time.perf_counter_ns()
    return min(midpoints)


def try_promote_multiframe_bundle(
    camera_group_id: CameraGroupIdString,
    *,
    orchestrator: CameraOrchestrator,
    frame_number: int,
) -> FrameBundleId | None:
    """Call after SHM write when all cameras share ``frame_number``."""
    if not orchestrator.try_claim_multiframe_promote(frame_number):
        return None
    from skellycam.core.bundle.bundle_api import (
        ensure_bundle_retention_configured,
        get_or_create_bundle_registry,
        on_multiframe_complete,
    )

    ensure_bundle_retention_configured(camera_group_id)

    try:
        registry = get_or_create_bundle_registry(camera_group_id)
    except KeyError:
        return None
    if not registry.retention_configured:
        return None
    shm = registry._shm  # noqa: SLF001 — capture path is skellycam-internal
    if shm is None:
        return None

    per_camera_ring_index = {
        camera_id: frame_number for camera_id in orchestrator.camera_ids
    }
    capture_time_ns = _capture_time_ns_for_multiframe(
        shm,
        frame_number,
        orchestrator.camera_ids,
    )
    return on_multiframe_complete(
        camera_group_id,
        capture_time_ns,
        per_camera_ring_index,
    )

"""Stage 02: bundle retention pool, promote, ref-count (R1, R2, R5, R25)."""

from __future__ import annotations

import multiprocessing as mp
import sys
from typing import Any

import numpy as np
import pytest

from skellycam.core.bundle.bundle_api import (
    acquire_view,
    attach_bundle_registry,
    detach_bundle_registry,
    latest_complete_bundle_id,
    mark_bundle_jpeg_ready,
    on_multiframe_complete,
    pin_bundle,
    release_bundle,
    release_view,
    set_retention_depth,
)
from skellycam.core.bundle.bundle_registry import CameraGroupBundleRegistry
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.core.ipc.shared_memory.camera_group_shared_memory import CameraGroupSharedMemory
from skellycam.core.timestamps.timebase_mapping import TimebaseMapping
from skellycam.core.types.bundle_id import FrameBundleId
from skellycam.core.types.type_overloads import CameraIdString


CAM_A: CameraIdString = "cam_a"
CAM_B: CameraIdString = "cam_b"
GROUP_ID = "test_group"


def _camera_configs() -> dict[CameraIdString, CameraConfig]:
    return {
        CAM_A: CameraConfig(camera_id=CAM_A, camera_index=0),
        CAM_B: CameraConfig(camera_id=CAM_B, camera_index=1),
    }


@pytest.fixture()
def registry_with_shm() -> CameraGroupBundleRegistry:
    configs = _camera_configs()
    shm = CameraGroupSharedMemory.create(
        camera_configs=configs,
        timebase_mapping=TimebaseMapping(),
        read_only=False,
    )
    registry = CameraGroupBundleRegistry(camera_group_id=GROUP_ID)
    registry.set_shm(shm)
    try:
        yield registry
    finally:
        shm.unlink_and_close()


def _complete(
    registry: CameraGroupBundleRegistry,
    capture_time_ns: int,
    ring_index: int,
) -> FrameBundleId | None:
    return registry.on_multiframe_complete(
        capture_time_ns=capture_time_ns,
        per_camera_ring_index={CAM_A: ring_index, CAM_B: ring_index},
    )


def _write_frame(shm: CameraGroupSharedMemory, camera_id: CameraIdString, index: int) -> None:
    cam = shm.camera_shms[camera_id]
    frame = cam.get_data_by_index(index=index) if cam.last_written_index.value >= index else None
    if frame is None:
        frame = np.recarray(1, dtype=cam.dtype)
        frame.frame_metadata.frame_number = index
        frame.image[0] = np.zeros(frame.image[0].shape, dtype=np.uint8)
    else:
        frame.frame_metadata.frame_number = index
    cam.put_frame(frame, overwrite=True)


class TestRetentionSizing:
    def test_pool_size_two_plus_processing_slots(self, registry_with_shm: CameraGroupBundleRegistry) -> None:
        registry_with_shm.set_retention_depth(3)
        assert registry_with_shm.pool_size == 5
        registry_with_shm.set_retention_depth(1)
        assert registry_with_shm.pool_size == 3


class TestPromoteAndGrabSequence:
    def test_grab_sequence_increments_once_per_complete(
        self, registry_with_shm: CameraGroupBundleRegistry
    ) -> None:
        registry_with_shm.set_retention_depth(1)
        b1 = _complete(registry_with_shm, 100, 0)
        b2 = _complete(registry_with_shm, 100, 1)
        assert b1 is not None and b2 is not None
        assert b1.grab_sequence == 1
        assert b2.grab_sequence == 2
        assert b1.capture_time_ns == b2.capture_time_ns
        assert b1 != b2

    def test_latest_complete_is_ready_bundle(
        self, registry_with_shm: CameraGroupBundleRegistry
    ) -> None:
        registry_with_shm.set_retention_depth(1)
        _complete(registry_with_shm, 10, 0)
        b2 = _complete(registry_with_shm, 20, 1)
        assert registry_with_shm.latest_complete_bundle_id() == b2


class TestReadySupersede:
    def test_unpinned_ready_replaced_increments_metric(
        self, registry_with_shm: CameraGroupBundleRegistry
    ) -> None:
        registry_with_shm.set_retention_depth(1)
        first = _complete(registry_with_shm, 1, 0)
        assert first is not None
        _complete(registry_with_shm, 2, 1)
        assert registry_with_shm.metrics.capture_ready_slot_replaced == 1
        assert registry_with_shm.latest_complete_bundle_id() != first
        assert not registry_with_shm.bundle_readable(first)


class TestPinAndIndexReuse:
    def test_pool_full_drops_writes_while_in_flight_pinned(
        self, registry_with_shm: CameraGroupBundleRegistry
    ) -> None:
        """R1: with D=1 (pool=3), one pinned in-flight blocks a fourth promote."""
        registry_with_shm.set_retention_depth(1)
        b1 = _complete(registry_with_shm, 0, 0)
        assert b1 is not None
        assert registry_with_shm.pin_bundle(b1)
        b2 = _complete(registry_with_shm, 1, 1)
        assert b2 is not None
        assert _complete(registry_with_shm, 2, 2) is None
        assert registry_with_shm.metrics.capture_write_dropped_no_slot >= 1
        assert registry_with_shm.bundle_readable(b1)
        mark_ready_and_release(registry_with_shm, b1)
        assert not registry_with_shm.bundle_readable(b1)
        b3 = _complete(registry_with_shm, 3, 3)
        assert b3 is not None


def mark_ready_and_release(registry: CameraGroupBundleRegistry, bundle_id: FrameBundleId) -> None:
    registry.mark_bundle_jpeg_ready(bundle_id)
    registry.release_bundle(bundle_id)


class TestRefCount:
    def test_two_concurrent_views_while_pinned(
        self, registry_with_shm: CameraGroupBundleRegistry
    ) -> None:
        registry_with_shm.set_retention_depth(1)
        shm = registry_with_shm._shm
        assert shm is not None
        _write_frame(shm, CAM_A, 0)
        _write_frame(shm, CAM_B, 0)
        bundle_id = _complete(registry_with_shm, 99, 0)
        assert bundle_id is not None
        assert registry_with_shm.pin_bundle(bundle_id)
        v1 = registry_with_shm.acquire_view(CAM_A, bundle_id)
        v2 = registry_with_shm.acquire_view(CAM_B, bundle_id)
        assert v1 is not None and v2 is not None
        registry_with_shm.get_frame_view(CAM_A, bundle_id)
        assert registry_with_shm.release_bundle(bundle_id) is False
        registry_with_shm.release_view(v1)
        assert registry_with_shm.release_bundle(bundle_id) is False
        registry_with_shm.release_view(v2)
        registry_with_shm.mark_bundle_jpeg_ready(bundle_id)
        assert registry_with_shm.release_bundle(bundle_id) is True

    def test_release_bundle_requires_views_closed(
        self, registry_with_shm: CameraGroupBundleRegistry
    ) -> None:
        registry_with_shm.set_retention_depth(1)
        bundle_id = _complete(registry_with_shm, 1, 0)
        assert bundle_id is not None
        registry_with_shm.pin_bundle(bundle_id)
        view = registry_with_shm.acquire_view(CAM_A, bundle_id)
        assert view is not None
        registry_with_shm.mark_bundle_jpeg_ready(bundle_id)
        assert registry_with_shm.release_bundle(bundle_id) is False
        registry_with_shm.release_view(view)
        assert registry_with_shm.release_bundle(bundle_id) is True


def _child_increment_view(
    refcounts: Any,
    logical_slot: int,
    barrier: Any,
) -> None:
    refcounts.increment_views(logical_slot)
    barrier.wait()
    refcounts.decrement_views(logical_slot)


@pytest.mark.skipif(sys.platform == "win32", reason="spawn barrier test flaky on Windows CI")
class TestCrossProcessRefCount:
    def test_shared_view_count_across_processes(self) -> None:
        from skellycam.core.bundle.bundle_refcount import SharedBundleRefCounts

        ctx = mp.get_context("spawn")
        refcounts = SharedBundleRefCounts.create(2)
        barrier = ctx.Barrier(2)
        proc = ctx.Process(
            target=_child_increment_view,
            args=(refcounts, 0, barrier),
        )
        proc.start()
        barrier.wait(timeout=10)
        assert refcounts.view_count(0) == 1
        proc.join(timeout=10)
        assert refcounts.view_count(0) == 0


class TestBundleApiModule:
    def test_set_retention_depth_before_admit_stub(self) -> None:
        from skellycam.core.bundle import bundle_api

        registry = CameraGroupBundleRegistry(camera_group_id=GROUP_ID)
        bundle_api._REGistries[GROUP_ID] = registry
        try:
            set_retention_depth(GROUP_ID, 3)
            assert latest_complete_bundle_id(GROUP_ID) is None
            bid = on_multiframe_complete(GROUP_ID, 1, {CAM_A: 0, CAM_B: 0})
            assert bid is not None
            assert pin_bundle(GROUP_ID, bid) is True
            assert latest_complete_bundle_id(GROUP_ID) is None
            mark_bundle_jpeg_ready(GROUP_ID, bid)
            assert release_bundle(GROUP_ID, bid) is True
        finally:
            detach_bundle_registry(GROUP_ID)

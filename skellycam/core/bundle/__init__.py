"""Realtime bundle retention and FMC-facing bundle APIs."""

from skellycam.core.bundle.bundle_api import (
    acquire_view,
    attach_bundle_registry,
    build_frontend_jpeg,
    bundle_readable,
    detach_bundle_registry,
    get_frame_view,
    get_or_create_bundle_registry,
    latest_complete_bundle_id,
    mark_bundle_jpeg_ready,
    on_multiframe_complete,
    pin_bundle,
    release_bundle,
    release_view,
    set_realtime_pipeline_active,
    set_retention_depth,
)
from skellycam.core.bundle.bundle_registry import (
    BundleRetentionMetrics,
    CameraGroupBundleRegistry,
    ViewHandle,
)

__all__ = [
    "BundleRetentionMetrics",
    "CameraGroupBundleRegistry",
    "ViewHandle",
    "acquire_view",
    "attach_bundle_registry",
    "build_frontend_jpeg",
    "mark_bundle_jpeg_ready",
    "on_multiframe_complete",
    "bundle_readable",
    "detach_bundle_registry",
    "get_frame_view",
    "get_or_create_bundle_registry",
    "latest_complete_bundle_id",
    "pin_bundle",
    "release_bundle",
    "release_view",
    "set_realtime_pipeline_active",
    "set_retention_depth",
]

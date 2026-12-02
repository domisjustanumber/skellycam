import logging

import cv2
import numpy as np

from skellycam.core.types.frontend_jpeg_assembler import (
    assemble_frontend_jpeg_payload,
    camera_frame_source_from_recarray,
    camera_frame_source_from_slot_view,
)
from skellycam.core.types.frontend_payload_dtypes import (
    FRONTEND_FRAME_HEADER_DTYPE,
    FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE,
    MessageType,
)
from skellycam.core.types.type_overloads import FrameNumberInt, MultiframeTimestampFloat

logger = logging.getLogger(__name__)


JPEG_ENCODING_PARAMETERS = [int(cv2.IMWRITE_JPEG_QUALITY), 80]


def create_frontend_payload(
        latest_frames: dict[str, np.recarray],
        display_image_sizes: dict[str, dict[str, float]] | None = None,
        jpeg_encoding_parameters: list[int] | None = None,
) -> tuple[FrameNumberInt, MultiframeTimestampFloat, bytearray]:
    """Convert a multi-frame record array into bytes for websocket transmission."""
    jpeg_quality = None
    if jpeg_encoding_parameters is not None and len(jpeg_encoding_parameters) >= 2:
        jpeg_quality = int(jpeg_encoding_parameters[1])

    sources = [
        camera_frame_source_from_recarray(camera_id, latest_frames[camera_id])
        for camera_id in latest_frames
    ]
    return assemble_frontend_jpeg_payload(
        sources,
        display_image_sizes=display_image_sizes,
        jpeg_quality=jpeg_quality,
    )


def assemble_frontend_jpeg_from_slot_views(
    slot_views: dict[str, np.recarray],
    *,
    display_image_sizes: dict[str, dict[str, float]] | None = None,
    jpeg_quality: int | None = None,
) -> tuple[FrameNumberInt, MultiframeTimestampFloat, bytearray]:
    """Build a websocket JPEG payload from zero-copy SHM slot views."""
    sources = [
        camera_frame_source_from_slot_view(camera_id, slot_views[camera_id])
        for camera_id in slot_views
    ]
    return assemble_frontend_jpeg_payload(
        sources,
        display_image_sizes=display_image_sizes,
        jpeg_quality=jpeg_quality,
    )

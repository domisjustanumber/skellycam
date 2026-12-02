"""Assemble multiframe JPEG websocket payloads from zero-copy SHM views."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

import cv2
import numpy as np

from skellycam.core.types.frontend_payload_dtypes import (
    FRONTEND_FRAME_HEADER_DTYPE,
    FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE,
    MessageType,
)
from skellycam.core.types.jpeg_encode import (
    encode_bgr_to_jpeg,
    resolve_display_dimensions,
)
from skellycam.core.types.type_overloads import FrameNumberInt, MultiframeTimestampFloat

logger = logging.getLogger(__name__)

_MAX_PARALLEL_CAMERA_ENCODES = 8


@dataclass(frozen=True, slots=True)
class CameraFrameSource:
    camera_id: str
    frame_number: int
    camera_index: int
    color_channels: int
    rotation: int
    pre_frame_grab_ns: int
    post_frame_grab_ns: int
    image_view: np.ndarray


@dataclass(frozen=True, slots=True)
class EncodedCameraFrame:
    camera_id: str
    frame_number: int
    camera_index: int
    color_channels: int
    width: int
    height: int
    jpeg_bytes: bytes
    timestamp_ns: float


def camera_frame_source_from_recarray(
    camera_id: str,
    frame_recarray: np.recarray,
) -> CameraFrameSource:
    metadata = frame_recarray.frame_metadata
    return CameraFrameSource(
        camera_id=camera_id,
        frame_number=int(metadata.frame_number[0]),
        camera_index=int(metadata.camera_info.camera_index[0]),
        color_channels=int(metadata.camera_info.color_channels[0]),
        rotation=int(metadata.camera_info.rotation[0]),
        pre_frame_grab_ns=int(metadata.timestamps.pre_frame_grab_ns[0]),
        post_frame_grab_ns=int(metadata.timestamps.post_frame_grab_ns[0]),
        image_view=np.asarray(frame_recarray.image[0]),
    )


def camera_frame_source_from_slot_view(
    camera_id: str,
    slot_view: np.recarray,
) -> CameraFrameSource:
    return camera_frame_source_from_recarray(camera_id, slot_view)


def encode_camera_frame(
    source: CameraFrameSource,
    *,
    display_image_sizes: dict[str, dict[str, float]] | None = None,
    jpeg_quality: int | None = None,
) -> EncodedCameraFrame:
    if source.rotation != -1:
        working_image = cv2.rotate(source.image_view, rotateCode=source.rotation)
    else:
        working_image = source.image_view

    src_h, src_w = working_image.shape[:2]
    resize_w, resize_h = resolve_display_dimensions(
        camera_id=source.camera_id,
        source_width=src_w,
        source_height=src_h,
        display_image_sizes=display_image_sizes,
    )
    if resize_w != src_w or resize_h != src_h:
        interpolation = (
            cv2.INTER_AREA if resize_w < src_w or resize_h < src_h else cv2.INTER_LINEAR
        )
        working_image = cv2.resize(
            working_image,
            dsize=(resize_w, resize_h),
            interpolation=interpolation,
        )

    jpeg_bytes = encode_bgr_to_jpeg(working_image, quality=jpeg_quality)
    timestamp_ns = (source.pre_frame_grab_ns + source.post_frame_grab_ns) / 2.0
    return EncodedCameraFrame(
        camera_id=source.camera_id,
        frame_number=source.frame_number,
        camera_index=source.camera_index,
        color_channels=source.color_channels,
        width=resize_w,
        height=resize_h,
        jpeg_bytes=jpeg_bytes,
        timestamp_ns=timestamp_ns,
    )


def _encode_frames_parallel(
    sources: list[CameraFrameSource],
    *,
    display_image_sizes: dict[str, dict[str, float]] | None,
    jpeg_quality: int | None,
) -> list[EncodedCameraFrame]:
    if len(sources) <= 1:
        return [
            encode_camera_frame(
                source,
                display_image_sizes=display_image_sizes,
                jpeg_quality=jpeg_quality,
            )
            for source in sources
        ]

    worker_count = min(len(sources), _MAX_PARALLEL_CAMERA_ENCODES)
    encoded_by_id: dict[str, EncodedCameraFrame] = {}
    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        futures = {
            pool.submit(
                encode_camera_frame,
                source,
                display_image_sizes=display_image_sizes,
                jpeg_quality=jpeg_quality,
            ): source.camera_id
            for source in sources
        }
        for future in as_completed(futures):
            encoded = future.result()
            encoded_by_id[encoded.camera_id] = encoded

    return [encoded_by_id[source.camera_id] for source in sources]


def _frame_header_bytes(encoded: EncodedCameraFrame) -> bytes:
    frame_header = np.recarray(1, dtype=FRONTEND_FRAME_HEADER_DTYPE)
    frame_header.message_type = MessageType.FRAME_HEADER
    frame_header.frame_number = encoded.frame_number
    frame_header.camera_id = encoded.camera_id.encode("utf-8")[:16]
    frame_header.camera_index = encoded.camera_index
    frame_header.color_channels = encoded.color_channels
    frame_header.image_width = encoded.width
    frame_header.image_height = encoded.height
    frame_header.jpeg_string_length = len(encoded.jpeg_bytes)
    return frame_header.tobytes()


def assemble_frontend_jpeg_payload(
    sources: list[CameraFrameSource],
    *,
    display_image_sizes: dict[str, dict[str, float]] | None = None,
    jpeg_quality: int | None = None,
) -> tuple[FrameNumberInt, MultiframeTimestampFloat, bytearray]:
    if not sources:
        raise ValueError("assemble_frontend_jpeg_payload requires at least one camera")

    frame_numbers = [source.frame_number for source in sources]
    if len(set(frame_numbers)) != 1:
        logger.warning(
            "All cameras in multiframe payload must share frame_number; got %s",
            frame_numbers,
        )
    frame_number = int(frame_numbers[0])
    number_of_cameras = len(sources)

    encoded_frames = _encode_frames_parallel(
        sources,
        display_image_sizes=display_image_sizes,
        jpeg_quality=jpeg_quality,
    )

    payload_header = np.recarray(1, dtype=FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE)
    payload_header.message_type = MessageType.PAYLOAD_HEADER
    payload_header.frame_number = frame_number
    payload_header.number_of_cameras = number_of_cameras
    header_bytes = payload_header.tobytes()

    segments: list[bytes] = [header_bytes]
    for encoded in encoded_frames:
        segments.append(_frame_header_bytes(encoded))
        segments.append(encoded.jpeg_bytes)

    payload_footer = np.array(
        [(MessageType.PAYLOAD_FOOTER, frame_number, number_of_cameras)],
        dtype=FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE,
    )
    segments.append(payload_footer.tobytes())

    total_size = sum(len(segment) for segment in segments)
    payload = bytearray(total_size)
    offset = 0
    for segment in segments:
        payload[offset:offset + len(segment)] = segment
        offset += len(segment)

    mean_timestamp = float(np.mean([frame.timestamp_ns for frame in encoded_frames]))
    return frame_number, mean_timestamp, payload

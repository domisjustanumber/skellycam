"""Regression tests for zero-copy frontend JPEG assembly."""

import numpy as np
import pytest

from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.core.camera.config.image_resolution import ImageResolution
from skellycam.core.ipc.shared_memory.ring_buffer_shared_memory import SharedMemoryRingBuffer
from skellycam.core.types.frontend_payload_bytearray import (
    FRONTEND_FRAME_HEADER_DTYPE,
    FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE,
    create_frontend_payload,
)
from skellycam.core.types.frame_dtype_factories import create_frame_dtype


def _write_camera_frame(
    ring: SharedMemoryRingBuffer,
    *,
    camera_id: str,
    frame_number: int,
) -> None:
    config = CameraConfig(
        camera_id=camera_id,
        camera_index=0,
        resolution=ImageResolution(height=48, width=64),
    )
    frame_dtype = create_frame_dtype(config)
    frame = np.recarray(1, dtype=frame_dtype)
    frame.frame_metadata.camera_info[0] = config.to_frame_camera_info()
    frame.frame_metadata.frame_number[0] = frame_number
    frame.frame_metadata.timestamps.pre_frame_grab_ns[0] = 1_000_000_000
    frame.frame_metadata.timestamps.post_frame_grab_ns[0] = 1_001_000_000
    frame.image[0] = np.random.randint(0, 255, (48, 64, 3), dtype=np.uint8)
    ring.put_data(frame)


def test_create_frontend_payload_does_not_call_get_data_by_index(monkeypatch) -> None:
    def fail_get_data_by_index(*args, **kwargs):
        raise AssertionError("get_data_by_index must not be used on display encode path")

    monkeypatch.setattr(
        SharedMemoryRingBuffer,
        "get_data_by_index",
        fail_get_data_by_index,
    )

    example = np.recarray((1,), dtype=create_frame_dtype(
        CameraConfig(camera_id="cam0", camera_index=0, resolution=ImageResolution(height=48, width=64)),
    ))
    ring = SharedMemoryRingBuffer.create(
        example_data=example,
        read_only=False,
        ring_buffer_length=4,
    )
    try:
        _write_camera_frame(ring, camera_id="cam0", frame_number=12)
        slot_view = ring.view_slot_at_index(index=0)
        _, _, payload = create_frontend_payload(
            latest_frames={"cam0": slot_view},
            display_image_sizes={"cam0": {"width": 32.0, "height": 24.0}},
        )
        header_size = FRONTEND_PAYLOAD_HEADER_FOOTER_DTYPE.itemsize
        frame_header = np.frombuffer(
            payload[header_size:header_size + FRONTEND_FRAME_HEADER_DTYPE.itemsize],
            dtype=FRONTEND_FRAME_HEADER_DTYPE,
        )
        assert int(frame_header["image_width"][0]) == 32
        assert int(frame_header["image_height"][0]) == 24
    finally:
        ring.close_and_unlink()

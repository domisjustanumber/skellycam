import logging
from typing import TYPE_CHECKING

import numpy as np

from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_config import (
    FrameFormat,
    UIShmConfig,
)
from skellycam.core.ipc.shared_memory.ui_shm.ui_shared_memory_ring_buffer import (
    UISharedMemoryRingBuffer,
)

if TYPE_CHECKING:
    from skellycam.core.camera_group.camera_group import CameraGroup

logger = logging.getLogger(__name__)


class UIShmWriter:
    def __init__(self, config: UIShmConfig | None = None):
        self._config = config or UIShmConfig()
        self._ring_buffer: UISharedMemoryRingBuffer | None = None

    @property
    def enabled(self) -> bool:
        return self._config.enabled

    @property
    def config(self) -> UIShmConfig:
        return self._config

    def start(self) -> bool:
        if not self._config.enabled:
            logger.info("UIShmWriter is disabled")
            return False
        try:
            self._ring_buffer = UISharedMemoryRingBuffer.create(self._config)
            logger.info(
                f"UIShmWriter started with SHM '{self._ring_buffer.name}', "
                f"format={self._config.frame_format.name}"
            )
            return True
        except Exception as e:
            logger.warning(f"Failed to create UISharedMemoryRingBuffer: {e}")
            self._ring_buffer = None
            return False

    def write_frames_from_camera_group(
        self,
        camera_group: "CameraGroup",
        frame_number: int,
    ) -> int | None:
        if self._ring_buffer is None:
            return None
        try:
            frames = camera_group.shm.get_images_by_frame_number(
                frame_number=frame_number
            )
            if not frames:
                return None
        except Exception as e:
            logger.warning(
                f"Failed to read frames from camera group for frame {frame_number}: {e}"
            )
            return None
        last_slot = None
        for camera_id, frame_recarray in frames.items():
            raw_image: np.ndarray = frame_recarray.image[0]
            image_data = raw_image.tobytes()
            height, width = raw_image.shape[:2]
            channels = raw_image.shape[2] if raw_image.ndim == 3 else 1
            timestamp_ns = int(
                np.mean(
                    [
                        frame_recarray.frame_metadata.timestamps.pre_frame_grab_ns,
                        frame_recarray.frame_metadata.timestamps.post_frame_grab_ns,
                    ]
                )
            )
            try:
                last_slot = self._ring_buffer.write_frame(
                    camera_id=str(camera_id),
                    frame_number=int(frame_number),
                    image_data=image_data,
                    width=width,
                    height=height,
                    channels=channels,
                    frame_format=FrameFormat.RAW_BGR,
                    timestamp_ns=timestamp_ns,
                )
            except Exception as e:
                logger.warning(
                    f"Failed to write frame {frame_number} camera {camera_id} to SHM: {e}"
                )
        return last_slot

    def write_jpeg_frames(
        self,
        camera_id: str,
        frame_number: int,
        jpeg_bytes: bytes,
        width: int,
        height: int,
        channels: int = 3,
    ) -> int | None:
        if self._ring_buffer is None:
            return None
        try:
            return self._ring_buffer.write_frame(
                camera_id=camera_id,
                frame_number=frame_number,
                image_data=jpeg_bytes,
                width=width,
                height=height,
                channels=channels,
                frame_format=FrameFormat.JPEG,
            )
        except Exception as e:
            logger.warning(
                f"Failed to write JPEG frame {frame_number} to SHM: {e}"
            )
            return None

    def stop(self):
        if self._ring_buffer is not None:
            try:
                self._ring_buffer.close_and_unlink()
            except Exception as e:
                logger.warning(f"Error closing/unlinking SHM ring buffer: {e}")
            self._ring_buffer = None
            logger.info("UIShmWriter stopped")

    @property
    def ring_buffer(self) -> UISharedMemoryRingBuffer | None:
        return self._ring_buffer

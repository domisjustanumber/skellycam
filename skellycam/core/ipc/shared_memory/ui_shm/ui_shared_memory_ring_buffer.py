import logging
import struct
import time
from multiprocessing import shared_memory

import numpy as np

from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_config import (
    UI_SHM_CONTROL_BLOCK_SIZE,
    UI_SHM_MAGIC,
    UI_SHM_SLOT_HEADER_SIZE,
    FrameFormat,
    SlotState,
    UIShmConfig,
)

logger = logging.getLogger(__name__)

CONTROL_FORMAT = "<I I I q q B I I I 64s I q q 3x"
CONTROL_FIELD_NAMES = [
    "magic",
    "num_slots",
    "slot_size",
    "write_index",
    "read_index",
    "frame_format",
    "frame_width",
    "frame_height",
    "num_cameras",
    "slot_states",
    "total_shm_size",
    "heartbeat_ns",
    "frames_written",
]

_HEARTBEAT_OFFSET = struct.calcsize("<I I I q q B I I I 64s I")
_FRAMES_WRITTEN_OFFSET = _HEARTBEAT_OFFSET + 8

SLOT_HEADER_FORMAT = "<q 16s i i i i i B q 11x"
SLOT_HEADER_SIZE = struct.calcsize(SLOT_HEADER_FORMAT)


class UISharedMemoryRingBuffer:
    def __init__(self, config: UIShmConfig | None = None):
        self._config = config or UIShmConfig()
        self._shm: shared_memory.SharedMemory | None = None
        self._original = False
        self._closed = False

    @property
    def config(self) -> UIShmConfig:
        return self._config

    @property
    def is_open(self) -> bool:
        return self._shm is not None and not self._closed

    @property
    def name(self) -> str | None:
        if self._shm is None:
            return None
        return self._shm.name

    @classmethod
    def create(cls, config: UIShmConfig | None = None) -> "UISharedMemoryRingBuffer":
        instance = cls(config)
        instance._shm = shared_memory.SharedMemory(
            name=instance._config.name, create=True, size=instance._config.total_shm_size
        )
        instance._original = True
        instance._verify_shm_size()
        instance._init_control_block()
        logger.info(
            f"Created UISharedMemoryRingBuffer '{instance._shm.name}' "
            f"({instance._config.total_shm_size} bytes, {instance._config.num_slots} slots "
            f"of {instance._config.slot_size} bytes each)"
        )
        return instance

    @classmethod
    def attach(cls, config: UIShmConfig | None = None) -> "UISharedMemoryRingBuffer":
        instance = cls(config)
        instance._shm = shared_memory.SharedMemory(name=instance._config.name)
        instance._original = False
        logger.info(
            f"Attached to UISharedMemoryRingBuffer '{instance._shm.name}'"
        )
        return instance

    def _init_control_block(self):
        buf = self._shm.buf
        slot_states = (b"\x00" * 64)
        packed = struct.pack(
            CONTROL_FORMAT,
            UI_SHM_MAGIC,
            self._config.num_slots,
            self._config.slot_size,
            -1,
            -1,
            int(self._config.frame_format),
            0,
            0,
            0,
            slot_states,
            self._config.total_shm_size,
            0,
            0,
        )
        buf[:UI_SHM_CONTROL_BLOCK_SIZE] = packed

    def _verify_shm_size(self):
        expected = self._config.total_shm_size
        try:
            mmap_attr = getattr(self._shm, "_mmap", None) or getattr(self._shm, "_map", None)
            if mmap_attr is None:
                logger.debug("Cannot verify SHM size — no _mmap/_map attribute")
                return
            actual = len(mmap_attr)
        except Exception as e:
            logger.warning(f"Could not determine actual SHM size: {e}")
            return

        if actual == expected:
            return
        if actual < UI_SHM_CONTROL_BLOCK_SIZE:
            raise RuntimeError(
                f"SHM '{self._shm.name}' is only {actual} bytes "
                f"(smaller than control block size {UI_SHM_CONTROL_BLOCK_SIZE})"
            )
        safe_slots = max(1, (actual - UI_SHM_CONTROL_BLOCK_SIZE) // self._config.slot_size)
        safe_size = UI_SHM_CONTROL_BLOCK_SIZE + safe_slots * self._config.slot_size
        logger.warning(
            f"SHM '{self._shm.name}' has mismatched size: "
            f"expected {expected}, got {actual}. "
            f"Adapting to {safe_slots} slots ({safe_size} bytes). "
            f"Restart both Python and Electron to fully resize."
        )
        self._config = UIShmConfig(
            name=self._config.name,
            num_slots=safe_slots,
            slot_size=self._config.slot_size,
            frame_format=self._config.frame_format,
            enabled=self._config.enabled,
        )

    def _update_heartbeat(self):
        now = time.time_ns()
        struct.pack_into("<q", self._shm.buf, _HEARTBEAT_OFFSET, now)
        struct.pack_into("<q", self._shm.buf, _FRAMES_WRITTEN_OFFSET, self._read_control_field(12))

    def _read_control_block(self) -> dict:
        buf = bytes(self._shm.buf[:UI_SHM_CONTROL_BLOCK_SIZE])
        magic, num_slots, slot_size, write_idx, read_idx, fmt, width, height, num_cams, _slot_states, total_size, heartbeat, frames_written = (
            struct.unpack(CONTROL_FORMAT, buf)
        )
        return {
            "magic": magic,
            "num_slots": num_slots,
            "slot_size": slot_size,
            "write_index": write_idx,
            "read_index": read_idx,
            "frame_format": fmt,
            "frame_width": width,
            "frame_height": height,
            "num_cameras": num_cams,
            "total_shm_size": total_size,
            "heartbeat_ns": heartbeat,
            "frames_written": frames_written,
        }

    def _write_control_field(self, offset: int, value, fmt: str = "<q"):
        struct.pack_into(fmt, self._shm.buf, offset, value)

    def _read_control_field(self, offset: int, fmt: str = "<q"):
        return struct.unpack_from(fmt, self._shm.buf, offset)[0]

    @property
    def write_index(self) -> int:
        return self._read_control_field(12)

    @write_index.setter
    def write_index(self, value: int):
        self._write_control_field(12, value)

    @property
    def read_index(self) -> int:
        return self._read_control_field(20)

    @read_index.setter
    def read_index(self, value: int):
        self._write_control_field(20, value)

    def _slot_state_offset(self, slot: int) -> int:
        return 41 + slot

    def _get_slot_state(self, slot: int) -> SlotState:
        val = self._shm.buf[self._slot_state_offset(slot)]
        return SlotState(val)

    def _set_slot_state(self, slot: int, state: SlotState):
        self._shm.buf[self._slot_state_offset(slot)] = state.value

    def _slot_data_offset(self, slot: int) -> int:
        return UI_SHM_CONTROL_BLOCK_SIZE + slot * self._config.slot_size

    def write_frame(
        self,
        camera_id: str,
        frame_number: int,
        image_data: bytes,
        width: int,
        height: int,
        channels: int = 3,
        frame_format: FrameFormat | None = None,
        timestamp_ns: int | None = None,
    ) -> int:
        if not self.is_open:
            raise RuntimeError("UISharedMemoryRingBuffer is not open")
        if frame_format is None:
            frame_format = self._config.frame_format

        config = self._config
        next_idx = self.write_index + 1
        slot = (next_idx) % config.num_slots

        slot_state = self._get_slot_state(slot)
        if slot_state == SlotState.READY:
            logger.warning(
                f"Slot {slot} is still READY (unconsumed by UI) — overwriting"
            )

        data_size = len(image_data)
        if data_size > config.slot_size - UI_SHM_SLOT_HEADER_SIZE:
            raise ValueError(
                f"Image data ({data_size} bytes) exceeds slot capacity "
                f"({config.slot_size - UI_SHM_SLOT_HEADER_SIZE} bytes)"
            )

        self._set_slot_state(slot, SlotState.WRITING)

        data_offset = self._slot_data_offset(slot)
        header_data = struct.pack(
            SLOT_HEADER_FORMAT,
            frame_number,
            camera_id.encode("utf-8")[:15],
            0,
            width,
            height,
            channels,
            data_size,
            int(frame_format),
            timestamp_ns or time.time_ns(),
        )
        self._shm.buf[data_offset : data_offset + SLOT_HEADER_SIZE] = header_data
        self._shm.buf[
            data_offset
            + SLOT_HEADER_SIZE : data_offset
            + SLOT_HEADER_SIZE
            + data_size
        ] = image_data

        self._set_slot_state(slot, SlotState.READY)
        self.write_index = next_idx
        self._update_heartbeat()

        return slot

    def has_new_frames(self) -> bool:
        return self.write_index > self.read_index

    def num_new_frames(self) -> int:
        diff = self.write_index - self.read_index
        return max(0, min(diff, self._config.num_slots))

    def acknowledge_frame(self, frame_number: int) -> None:
        pass

    def advance_read(self) -> None:
        if self.has_new_frames():
            self.read_index = self.read_index + 1

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._shm is not None:
            self._shm.close()
            logger.debug(f"Closed UISharedMemoryRingBuffer '{self._shm.name}'")

    def unlink(self) -> None:
        if not self._original:
            raise RuntimeError("Only the original creator can unlink")
        if self._shm is not None:
            self._shm.unlink()
            logger.info(
                f"Unlinked UISharedMemoryRingBuffer '{self._shm.name}'"
            )

    def close_and_unlink(self) -> None:
        self.close()
        self.unlink()

    def __enter__(self) -> "UISharedMemoryRingBuffer":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

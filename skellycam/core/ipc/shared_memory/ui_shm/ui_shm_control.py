import logging
import struct
import time
from multiprocessing import shared_memory

from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_config import SlotState

logger = logging.getLogger(__name__)

UI_SHM_CONTROL_DEFAULT_NAME = "skellycam_ui_shm_ctrl"
UI_SHM_CONTROL_BLOCK_SIZE = 128
UI_SHM_CONTROL_SLOT_HEADER_SIZE = 24
UI_SHM_CONTROL_MAGIC = 0x534B4354
_CTRL_PAD = 8

_CTRL_CONTROL_FORMAT = "<I I I q q I q q q 64s 8x"
_CTRL_HEARTBEAT_OFFSET = struct.calcsize("<I I I q q I")
_CTRL_READER_HEARTBEAT_OFFSET = _CTRL_HEARTBEAT_OFFSET + 8
_CTRL_MESSAGES_WRITTEN_OFFSET = _CTRL_READER_HEARTBEAT_OFFSET + 8

_CTRL_SLOT_HEADER_FORMAT = f"<I I q {_CTRL_PAD}x"


class ControlMessageType:
    LOG_RECORD = 0
    FRAMERATE_UPDATE = 1
    APP_STATE = 2


class UIShmControlBuffer:
    def __init__(self, name: str = UI_SHM_CONTROL_DEFAULT_NAME,
                 num_slots: int = 32,
                 slot_size: int = 8 * 1024):
        self._name = name
        self._num_slots = num_slots
        self._slot_size = slot_size
        self._shm: shared_memory.SharedMemory | None = None
        self._original = False
        self._closed = False

    @property
    def is_open(self) -> bool:
        return self._shm is not None and not self._closed

    @property
    def name(self) -> str | None:
        if self._shm is None:
            return None
        return self._shm.name

    @property
    def total_size(self) -> int:
        return UI_SHM_CONTROL_BLOCK_SIZE + self._num_slots * self._slot_size

    @classmethod
    def create(cls,
               name: str = UI_SHM_CONTROL_DEFAULT_NAME,
               num_slots: int = 32,
               slot_size: int = 8 * 1024) -> "UIShmControlBuffer":
        instance = cls(name=name, num_slots=num_slots, slot_size=slot_size)
        instance._shm = shared_memory.SharedMemory(
            name=instance._name, create=True, size=instance.total_size
        )
        instance._original = True
        instance._verify_shm_size()
        instance._init_control_block()
        logger.info(
            f"Created UIShmControlBuffer '{instance._shm.name}' "
            f"({instance.total_size} bytes, {instance._num_slots} slots "
            f"of {instance._slot_size} bytes each)"
        )
        return instance

    @classmethod
    def attach(cls,
               name: str = UI_SHM_CONTROL_DEFAULT_NAME,
               num_slots: int = 32,
               slot_size: int = 8 * 1024) -> "UIShmControlBuffer":
        instance = cls(name=name, num_slots=num_slots, slot_size=slot_size)
        instance._shm = shared_memory.SharedMemory(name=instance._name)
        instance._original = False
        logger.info(f"Attached to UIShmControlBuffer '{instance._shm.name}'")
        return instance

    def _init_control_block(self):
        buf = self._shm.buf
        slot_states = b"\x00" * 64
        packed = struct.pack(
            _CTRL_CONTROL_FORMAT,
            UI_SHM_CONTROL_MAGIC,
            self._num_slots,
            self._slot_size,
            -1,
            -1,
            self.total_size,
            0,
            0,
            0,
            slot_states,
        )
        buf[:UI_SHM_CONTROL_BLOCK_SIZE] = packed

    def _verify_shm_size(self):
        expected = self.total_size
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
        safe_slots = max(1, (actual - UI_SHM_CONTROL_BLOCK_SIZE) // self._slot_size)
        self._num_slots = safe_slots
        logger.warning(
            f"SHM '{self._shm.name}' has mismatched size: "
            f"expected {expected}, got {actual}. "
            f"Adapting to {safe_slots} slots."
        )

    def _read_field(self, offset: int, fmt: str = "<q"):
        return struct.unpack_from(fmt, self._shm.buf, offset)[0]

    def _write_field(self, offset: int, value, fmt: str = "<q"):
        struct.pack_into(fmt, self._shm.buf, offset, value)

    @property
    def write_index(self) -> int:
        return self._read_field(12)

    @write_index.setter
    def write_index(self, value: int):
        self._write_field(12, value)

    @property
    def read_index(self) -> int:
        return self._read_field(20)

    @property
    def heartbeat_ns(self) -> int:
        return self._read_field(_CTRL_HEARTBEAT_OFFSET)

    @property
    def reader_heartbeat_ns(self) -> int:
        return self._read_field(_CTRL_READER_HEARTBEAT_OFFSET)

    @property
    def messages_written(self) -> int:
        return self._read_field(_CTRL_MESSAGES_WRITTEN_OFFSET)

    @property
    def has_reader(self) -> bool:
        if not self.is_open:
            return False
        reader_hb = self.reader_heartbeat_ns
        if reader_hb == 0:
            return False
        age_ns = time.time_ns() - reader_hb
        return age_ns < 5_000_000_000

    def _slot_state_offset(self, slot: int) -> int:
        return 56 + slot

    def _get_slot_state(self, slot: int) -> SlotState:
        val = self._shm.buf[self._slot_state_offset(slot)]
        return SlotState(val)

    def _set_slot_state(self, slot: int, state: SlotState):
        self._shm.buf[self._slot_state_offset(slot)] = state.value

    def _slot_data_offset(self, slot: int) -> int:
        return UI_SHM_CONTROL_BLOCK_SIZE + slot * self._slot_size

    def write_message(self, message_type: int, data: bytes) -> int:
        if not self.is_open:
            raise RuntimeError("UIShmControlBuffer is not open")
        data_size = len(data)
        max_data = self._slot_size - UI_SHM_CONTROL_SLOT_HEADER_SIZE
        if data_size > max_data:
            logger.warning(f"Control message too large ({data_size} > {max_data}), truncating")
            data = data[:max_data]
            data_size = len(data)

        next_idx = self.write_index + 1
        slot = next_idx % self._num_slots

        self._set_slot_state(slot, SlotState.WRITING)

        data_offset = self._slot_data_offset(slot)
        header = struct.pack(_CTRL_SLOT_HEADER_FORMAT, message_type, data_size, time.time_ns())
        self._shm.buf[data_offset : data_offset + UI_SHM_CONTROL_SLOT_HEADER_SIZE] = header
        self._shm.buf[
            data_offset + UI_SHM_CONTROL_SLOT_HEADER_SIZE :
            data_offset + UI_SHM_CONTROL_SLOT_HEADER_SIZE + data_size
        ] = data

        self._set_slot_state(slot, SlotState.READY)
        self.write_index = next_idx

        self._write_field(_CTRL_HEARTBEAT_OFFSET, time.time_ns())
        new_count = self.messages_written + 1
        self._write_field(_CTRL_MESSAGES_WRITTEN_OFFSET, new_count)

        return slot

    def write_reader_heartbeat(self):
        self._write_field(_CTRL_READER_HEARTBEAT_OFFSET, time.time_ns())

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._shm is not None:
            self._shm.close()
            logger.debug(f"Closed UIShmControlBuffer '{self._shm.name}'")

    def unlink(self) -> None:
        if not self._original:
            raise RuntimeError("Only the original creator can unlink")
        if self._shm is not None:
            self._shm.unlink()
            logger.info(f"Unlinked UIShmControlBuffer '{self._shm.name}'")

    def close_and_unlink(self) -> None:
        self.close()
        self.unlink()

    def __enter__(self) -> "UIShmControlBuffer":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

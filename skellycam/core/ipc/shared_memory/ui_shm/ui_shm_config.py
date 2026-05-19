import enum
import os
from dataclasses import dataclass, field

ONE_KILOBYTE = 1024
ONE_MEGABYTE = 1024 ** 2

UI_SHM_DEFAULT_NAME = "skellycam_ui_shm"
UI_SHM_CONTROL_BLOCK_SIZE = 128
UI_SHM_SLOT_HEADER_SIZE = 64
UI_SHM_MAGIC = 0x55495348


class FrameFormat(enum.IntEnum):
    JPEG = 0
    RAW_BGR = 1


class SlotState(enum.IntEnum):
    EMPTY = 0
    WRITING = 1
    READY = 2
    READING = 3


@dataclass
class UIShmConfig:
    name: str = field(
        default_factory=lambda: os.environ.get(
            "SKELLYCAM_UI_SHM_NAME", UI_SHM_DEFAULT_NAME
        )
    )
    num_slots: int = int(os.environ.get("SKELLYCAM_UI_SHM_NUM_SLOTS", "8"))
    slot_size: int = int(
        os.environ.get("SKELLYCAM_UI_SHM_SLOT_SIZE", str(4 * ONE_MEGABYTE))
    )
    frame_format: FrameFormat = FrameFormat(
        int(os.environ.get("SKELLYCAM_UI_SHM_FRAME_FORMAT", str(FrameFormat.JPEG)))
    )
    enabled: bool = os.environ.get("SKELLYCAM_UI_SHM_ENABLED", "1") == "1"

    @property
    def total_shm_size(self) -> int:
        return UI_SHM_CONTROL_BLOCK_SIZE + self.num_slots * self.slot_size

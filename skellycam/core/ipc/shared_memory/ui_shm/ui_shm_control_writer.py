import json
import logging

import msgspec

from skellycam.api.websocket.websocket_message_types import WebsocketMessageType
from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_control import (
    ControlMessageType,
    UIShmControlBuffer,
)

logger = logging.getLogger(__name__)

_json_encoder = msgspec.json.Encoder()


class UIShmControlWriter:
    def __init__(self, buffer: UIShmControlBuffer):
        self._buffer = buffer

    @property
    def is_open(self) -> bool:
        return self._buffer.is_open

    @property
    def has_reader(self) -> bool:
        return self._buffer.has_reader

    def write_log_record(self, log_data: dict) -> bool:
        try:
            payload = _json_encoder.encode(log_data)
            self._buffer.write_message(ControlMessageType.LOG_RECORD, payload)
            return True
        except Exception as e:
            logger.warning(f"Failed to write log record to SHM control: {e}")
            return False

    def write_framerate(self, framerate_data: dict) -> bool:
        try:
            payload = _json_encoder.encode(framerate_data)
            self._buffer.write_message(ControlMessageType.FRAMERATE_UPDATE, payload)
            return True
        except Exception as e:
            logger.warning(f"Failed to write framerate to SHM control: {e}")
            return False

    def write_app_state(self, state_data: dict) -> bool:
        try:
            message = {
                "message_type": WebsocketMessageType.APP_STATE,
                "state": state_data,
            }
            payload = _json_encoder.encode(message)
            self._buffer.write_message(ControlMessageType.APP_STATE, payload)
            return True
        except Exception as e:
            logger.warning(f"Failed to write app state to SHM control: {e}")
            return False

    def close(self):
        if self._buffer is not None:
            try:
                self._buffer.close_and_unlink()
            except Exception as e:
                logger.warning(f"Error closing/unlinking SHM control buffer: {e}")
            logger.info("UIShmControlWriter stopped")

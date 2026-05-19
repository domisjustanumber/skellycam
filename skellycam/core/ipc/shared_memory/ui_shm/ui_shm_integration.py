import logging
import time
from multiprocessing import shared_memory

from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_config import UIShmConfig
from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_writer import UIShmWriter
from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_control import UIShmControlBuffer
from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_control_writer import UIShmControlWriter

logger = logging.getLogger(__name__)

_LOCAL_UI_PRESENCE_SHM_NAME = "skellycam_ui_present"
_PRESENCE_CHECK_INTERVAL_S = 2.0

_shm_writer: UIShmWriter | None = None
_shm_control_buffer: UIShmControlBuffer | None = None
_shm_control_writer: UIShmControlWriter | None = None
_local_ui_present: bool = False
_last_presence_check: float = 0.0


def _check_local_ui_present() -> bool:
    global _local_ui_present, _last_presence_check
    now = time.monotonic()
    if now - _last_presence_check < _PRESENCE_CHECK_INTERVAL_S:
        return _local_ui_present
    _last_presence_check = now
    try:
        shm = shared_memory.SharedMemory(name=_LOCAL_UI_PRESENCE_SHM_NAME)
        shm.close()
        if not _local_ui_present:
            _local_ui_present = True
            logger.info("Local UI presence detected — enabling SHM delivery")
    except FileNotFoundError:
        _local_ui_present = False
    return _local_ui_present


def _should_create_shm() -> bool:
    config = UIShmConfig()
    if not config.enabled:
        return False
    if not _check_local_ui_present():
        return False
    return True


def get_shm_writer() -> UIShmWriter | None:
    global _shm_writer
    if _shm_writer is None:
        if not _should_create_shm():
            return None
        config = UIShmConfig()
        writer = UIShmWriter(config)
        if writer.start():
            _shm_writer = writer
        else:
            logger.warning("UIShmWriter failed to start — SHM frame delivery disabled")
    return _shm_writer


def get_shm_control_writer() -> UIShmControlWriter | None:
    global _shm_control_buffer, _shm_control_writer
    if _shm_control_writer is not None:
        return _shm_control_writer
    if not _should_create_shm():
        return None
    try:
        _shm_control_buffer = UIShmControlBuffer.create()
        _shm_control_writer = UIShmControlWriter(_shm_control_buffer)
        logger.info(f"UIShmControlWriter started with SHM '{_shm_control_buffer.name}'")
        return _shm_control_writer
    except Exception as e:
        logger.warning(f"Failed to create UIShmControlBuffer: {e}")
        _shm_control_buffer = None
        _shm_control_writer = None
        return None


def is_shm_active() -> bool:
    if not _local_ui_present:
        return False
    writer = _shm_writer
    if writer is None or not writer.enabled:
        return False
    ctrl = _shm_control_writer
    if ctrl is None:
        return False
    return ctrl.has_reader or ctrl.is_open


def shutdown_shm_writer() -> None:
    global _shm_writer, _shm_control_writer, _shm_control_buffer, _local_ui_present, _last_presence_check
    if _shm_writer is not None:
        _shm_writer.stop()
        _shm_writer = None
        logger.info("UIShmWriter shut down")
    if _shm_control_writer is not None:
        _shm_control_writer.close()
        _shm_control_writer = None
        logger.info("UIShmControlWriter shut down")
    _shm_control_buffer = None
    _local_ui_present = False
    _last_presence_check = 0.0

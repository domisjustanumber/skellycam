import logging

from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_config import UIShmConfig
from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_writer import UIShmWriter

logger = logging.getLogger(__name__)

_shm_writer: UIShmWriter | None = None


def get_shm_writer() -> UIShmWriter | None:
    global _shm_writer
    if _shm_writer is None:
        config = UIShmConfig()
        if config.enabled:
            writer = UIShmWriter(config)
            if writer.start():
                _shm_writer = writer
            else:
                logger.warning("UIShmWriter failed to start — SHM frame delivery disabled")
        else:
            logger.info("UIShmWriter disabled via config")
    return _shm_writer


def shutdown_shm_writer() -> None:
    global _shm_writer
    if _shm_writer is not None:
        _shm_writer.stop()
        _shm_writer = None
        logger.info("UIShmWriter shut down")

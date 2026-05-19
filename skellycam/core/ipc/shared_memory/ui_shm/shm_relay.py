import asyncio
import logging

from skellycam.core.camera_group.camera_group_manager import get_or_create_camera_group_manager
from skellycam.core.ipc.shared_memory.ui_shm.ui_shm_integration import (
    get_shm_writer,
    get_shm_control_writer,
)
from skellycam.utilities.wait_functions import await_10ms

logger = logging.getLogger(__name__)

_SHM_RELAY_TASK: asyncio.Task | None = None


async def _shm_relay_loop(app) -> None:
    logger.info("SHM relay background task started")
    cgm = get_or_create_camera_group_manager(app=app)
    last_sent_frame_number = -1

    while not app.state.global_kill_flag.value:
        await await_10ms()

        shm_ctrl = get_shm_control_writer()
        if shm_ctrl is None:
            await asyncio.sleep(1.0)
            continue

        shm_writer = get_shm_writer()

        new_payloads = cgm.get_latest_frontend_payloads(
            if_newer_than=last_sent_frame_number,
            display_image_sizes=None,
        )
        for camera_group_id, (frame_number, _mf_ts, _payload_bytes) in new_payloads.items():
            last_sent_frame_number = int(frame_number)
            if shm_writer is not None:
                camera_group = cgm.get_camera_group(camera_group_id)
                shm_writer.write_frames_from_camera_group(
                    camera_group=camera_group,
                    frame_number=int(frame_number),
                )

    logger.info("SHM relay background task stopped")


def start_shm_relay(app) -> None:
    global _SHM_RELAY_TASK
    if _SHM_RELAY_TASK is not None:
        return
    _SHM_RELAY_TASK = asyncio.create_task(_shm_relay_loop(app))


def stop_shm_relay() -> None:
    global _SHM_RELAY_TASK
    if _SHM_RELAY_TASK is not None and not _SHM_RELAY_TASK.done():
        _SHM_RELAY_TASK.cancel()
        _SHM_RELAY_TASK = None

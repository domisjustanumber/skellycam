"""The links between the GigE receiver and the app (specs/gige-capture.md 3.1, 3.2, 4.1 and 8)."""

import asyncio
import json
import multiprocessing
import socket
import time
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI

from skellycam.core.camera.capture.gige import discovery
from skellycam.core.camera.capture.gige.broker import CAMERAS_ENV, ENV, camera_id_of
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.tests.capture.capture_session import quiet_logging

FIRST, SECOND = camera_id_of("gige/FAKE0001/0"), camera_id_of("gige/FAKE0001/1")
SETTINGS = "/skellycam/camera/gige/settings"


@pytest.fixture
def clean(monkeypatch):
    for name in (ENV, CAMERAS_ENV, discovery.DISCOVERY_ENV, discovery.ADDRESSES_ENV):
        monkeypatch.delenv(name, raising=False)
    discovery.reset()
    yield monkeypatch
    discovery.reset()


@pytest.fixture
def typed(vg, fake, clean):
    clean.setenv(discovery.ADDRESSES_ENV, f"127.0.0.1:{fake.port}")
    return fake


def test_the_settings_endpoints_change_the_discovery(client, clean):
    """T-GIGE-34: 4.1 item 4."""
    assert client.get(SETTINGS).json() == {"discovery": False, "addresses": [], "library_available": None}
    answer = client.post(SETTINGS, json={"discovery": True, "add_addresses": ["192.0.2.7", "192.0.2.8:4000"]})
    assert answer.status_code == 200
    assert answer.json()["discovery"] is True
    assert client.get(SETTINGS).json()["addresses"] == ["192.0.2.7:3956", "192.0.2.8:4000"]
    client.post(SETTINGS, json={"discovery": False, "remove_addresses": ["192.0.2.7"]})
    assert discovery.settings()["discovery"] is False
    assert discovery.settings()["addresses"] == ["192.0.2.8:4000"]


def test_a_bad_address_is_refused_with_422(client, clean):
    """T-GIGE-34."""
    answer = client.post(SETTINGS, json={"add_addresses": ["camera.local"]})
    assert answer.status_code == 422
    assert "camera.local" in answer.json()["detail"]
    assert discovery.settings()["addresses"] == []


def test_the_detect_endpoint_gives_the_gige_cameras(client, typed):
    """T-GIGE-35: the detection of the user."""
    with patch("skellycam.api.http.cameras.camera_router.detect_available_cameras", return_value=[]):
        answer = client.post("/skellycam/camera/detect")
    assert [camera["camera_id"] for camera in answer.json()["cameras"]] == [FIRST, SECOND]


def test_a_failed_gige_detection_leaves_the_usb_cameras(clean):
    clean.setattr(discovery, "detect_gige_cameras", Mock(side_effect=RuntimeError("a fault of the test")))
    assert discovery.with_gige(lambda: [])() == []


def test_a_usb_camera_never_asks_the_broker(typed, clean):
    """T-GIGE-36: a broker that hangs or is gone does not reach a USB camera."""
    discovery.detect_gige_cameras()
    clean.setattr("skellycam.core.camera.capture.gige.broker.BrokerClient", Mock(side_effect=AssertionError))
    assert discovery.capture_source_for(CameraConfig(camera_id="beef")) is None


def test_a_gige_camera_never_opens_as_a_usb_camera(typed, monkeypatch):
    """T-GIGE-36: with the broker gone the open fails; no USB source takes the camera ID."""
    from skellycam.core.camera.capture.gige.source import GigESource
    from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest

    discovery.detect_gige_cameras()
    with socket.create_server(("127.0.0.1", 0)) as nobody:
        port = nobody.getsockname()[1]
    monkeypatch.setenv(ENV, f"127.0.0.1:{port}:{'00' * 32}")
    source = discovery.capture_source_for(CameraConfig(camera_id=FIRST))
    assert isinstance(source, GigESource)
    with pytest.raises(CaptureFailure):
        source.open(CaptureRequest(camera_id=FIRST, width=1280, height=720, framerate=120.0))
    source.close()


async def test_the_shutdown_of_the_server_stops_the_broker(typed, monkeypatch, tmp_path):
    """T-GIGE-25: after the close of the camera groups."""
    import skellycam.app as app_module

    async def close():
        assert typed.has_controller

    for name in ("ensure_bytecode_compiled", "initialize_telemetry", "shutdown_telemetry"):
        monkeypatch.setattr(app_module, name, lambda: None)
    monkeypatch.setattr(app_module, "get_default_skellycam_base_folder_path", lambda: tmp_path)
    monkeypatch.setattr(app_module, "close_camera_groups_before_exit", close)
    monkeypatch.setattr(app_module, "DeviceNotifier", Mock())
    monkeypatch.setattr(app_module, "logger", Mock())
    app = FastAPI()
    app.state.global_kill_flag = multiprocessing.Value("b", False)
    async with app_module.app_lifespan(app):
        discovery.detect_gige_cameras()
        broker = discovery.gige_broker()
        broker.open_source(FIRST, 1280, 720, 120.0)
        broker.start_source(FIRST, 40000)
    deadline = time.monotonic() + 2
    while typed.has_controller and time.monotonic() < deadline:
        await asyncio.sleep(0.01)
    assert not typed.has_controller and not typed.source_state(0).acquiring


def test_a_take_of_two_gige_cameras_in_real_camera_processes(typed, monkeypatch, tmp_path):
    """T-GIGE-35: the detection of an apply, the camera processes, the ring, a take and the close. `exposure_us` and
    `ts_source` of each frame go from the camera loop into the ring."""
    quiet_logging(monkeypatch)
    from skellycam.core.camera.config.image_resolution import ImageResolution
    from skellycam.core.camera_group import camera_group_manager as manager_module
    from skellycam.core.ipc.frame_ring import FrameRingReader, ts_source_of
    from skellycam.core.ipc.process_management.managed_worker import WorkerMode
    from skellycam.core.ipc.process_management.worker_registry import WorkerRegistry
    from skellycam.core.recorders.videos.recording_info import RecordingInfo

    monkeypatch.setattr(manager_module, "detect_available_cameras", lambda *args, **kwargs: [])
    for source in typed.sources:
        source.spec.ts_source = 3
    kill = multiprocessing.Value("b", False)
    registry = WorkerRegistry(global_kill_flag=kill, worker_mode=WorkerMode.PROCESS)
    registry.start_heartbeat()
    manager = manager_module.CameraGroupManager(global_kill_flag=kill, worker_registry=registry)
    configs = {
        camera_id: CameraConfig(camera_id=camera_id, camera_index=discovery.INDEX_BASE + n, framerate=60, exposure_mode="MANUAL", exposure=-8,
                                resolution=ImageResolution(width=width, height=height))
        for n, (camera_id, width, height) in enumerate(((FIRST, 1280, 720), (SECOND, 1920, 1080)))}

    async def run():
        group, failures, _ = await manager.create_or_update_camera_group(configs)
        assert not failures
        for info in group.ring_snapshot()[1].values():
            reader = FrameRingReader.attach(info.jpeg_ring_name)
            deadline = time.monotonic() + 5
            while (frame := reader.read_newest()).frame_number < 0 and time.monotonic() < deadline:
                await asyncio.sleep(0.01)
            assert frame.exposure_us == round(1e6 / 2 ** 8)
            assert ts_source_of(frame.flags) == 4
            assert 0 < frame.arrival_ns - frame.sample_ns < 1_000_000_000
            reader.close()
        await manager.start_recording_all_groups(RecordingInfo(recording_name="take", recording_directory=str(tmp_path)))
        await asyncio.sleep(1)
        await manager.stop_recording_all_groups()
        assert {d["backend"] for d in manager.diagnostics().values()} == {"gige"}
        await manager.close_all_camera_groups()

    try:
        asyncio.run(run())
        assert not any(source.acquiring for source in typed.sources)
        deadline = time.monotonic() + 2
        while typed.has_controller and time.monotonic() < deadline:
            time.sleep(0.01)
        assert not typed.has_controller
        infos = [json.loads(path.read_text(encoding="utf-8")) for path in tmp_path.rglob("*info*.json")]
        assert infos and "gige" in json.dumps(infos)
    finally:
        kill.value = True
        registry.shutdown_all()

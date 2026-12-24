"""GigE discovery for the camera list and the choice of the source (specs/gige-capture.md 3.2, 4.1 and 4.2)."""

import sys

import pytest

from skellycam.core.camera.capture.gige import discovery
from skellycam.core.camera.capture.gige.broker import CAMERAS_ENV, ENV, camera_id_of


@pytest.fixture
def clean(monkeypatch):
    """No broker and no discovery settings before and after each test."""
    for name in (ENV, CAMERAS_ENV, discovery.DISCOVERY_ENV, discovery.ADDRESSES_ENV):
        monkeypatch.delenv(name, raising=False)
    discovery.reset()
    yield monkeypatch
    discovery.reset()


@pytest.fixture
def typed(vg, fake, clean):
    """The address of the fake, typed."""
    clean.setenv(discovery.ADDRESSES_ENV, f"127.0.0.1:{fake.port}")
    return fake


def test_discovery_is_off_by_default(clean):
    """T-GIGE-15, the first part: with no setting, a detection asks no device and starts no broker."""
    assert discovery.settings() == {"discovery": False, "addresses": [], "library_available": None}
    assert discovery.detect_gige_cameras() == []
    assert discovery._broker is None


def test_a_typed_address_finds_the_fake(typed):
    """T-GIGE-15, the second part."""
    rows = discovery.detect_gige_cameras()
    assert [row.path for row in rows] == ["gige/FAKE0001/0", "gige/FAKE0001/1"]
    assert discovery.settings()["library_available"] is True


def test_each_source_is_a_row_of_the_camera_list(typed):
    """T-GIGE-6, the part of the camera list: the fields of 4.2."""
    rows = discovery.detect_gige_cameras()
    first, second = rows
    assert first.camera_id == camera_id_of("gige/FAKE0001/0")
    assert second.camera_id == camera_id_of("gige/FAKE0001/1")
    assert first.backend == "gige"
    assert first.id_source == "serial"
    assert first.has_serial is True
    assert first.usb_link == "unknown"
    assert first.modes_read is True
    assert first.name == "SkellyVision fake source 0"
    assert [(m.width, m.height, m.framerates) for m in first.supported_modes] == [(1280, 720, [60.0, 120.0])]
    assert [(m.width, m.height, m.framerates) for m in second.supported_modes] == [(1920, 1080, [60.0])]
    assert first.index != second.index and first.index >= discovery.INDEX_BASE


def test_the_detection_adds_the_gige_rows_to_the_usb_rows(typed):
    from skellycam.core.device_detection.detect_cameras_devices import CameraDeviceInfo

    usb = CameraDeviceInfo(index=0, name="usb camera", path="/dev/video0")
    calls = []

    def detect(**kwargs):
        calls.append(kwargs)
        return [usb]

    rows = discovery.with_gige(detect)(known=None, hold=frozenset())
    assert calls == [{"known": None, "hold": frozenset()}]
    assert rows[0] is usb
    assert [row.backend for row in rows[1:]] == ["gige", "gige"]


def test_a_source_of_a_known_device_gets_the_gige_source(typed):
    """3.2: the environment of a camera process gives the camera IDs of the GigE sources."""
    from skellycam.core.camera.camera_worker import create_capture_source
    from skellycam.core.camera.capture.gige.source import GigESource
    from skellycam.core.camera.config.camera_config import CameraConfig

    rows = discovery.detect_gige_cameras()
    source = create_capture_source(CameraConfig(camera_id=rows[0].camera_id))
    assert isinstance(source, GigESource)
    assert discovery.capture_source_for(CameraConfig(camera_id="beef")) is None


def test_with_no_broker_a_camera_gets_no_gige_source(clean):
    from skellycam.core.camera.config.camera_config import CameraConfig

    assert discovery.capture_source_for(CameraConfig(camera_id=camera_id_of("gige/FAKE0001/0"))) is None


def test_no_library_gives_no_gige_camera(clean):
    """2 item 3: a system with no wheel shows its USB cameras, and the settings say that the library is missing."""
    clean.setenv(discovery.ADDRESSES_ENV, "127.0.0.1")
    clean.setitem(sys.modules, "viva_genicam", None)
    assert discovery.detect_gige_cameras() == []
    assert discovery.settings()["library_available"] is False


def test_the_typed_addresses_are_checked(clean):
    assert discovery.add_address("192.0.2.7") == "192.0.2.7:3956"
    assert discovery.add_address("192.0.2.7:3956") == "192.0.2.7:3956"
    assert discovery.add_address("192.0.2.8:4000") == "192.0.2.8:4000"
    assert discovery.settings()["addresses"] == ["192.0.2.7:3956", "192.0.2.8:4000"]
    discovery.remove_address("192.0.2.7")
    assert discovery.settings()["addresses"] == ["192.0.2.8:4000"]
    for bad in ("", "camera.local", "300.1.1.1", "192.0.2.7:0", "192.0.2.7:x"):
        with pytest.raises(ValueError):
            discovery.parse_address(bad)
    discovery.set_discovery(True)
    assert discovery.settings()["discovery"] is True


def test_an_address_that_does_not_answer_gives_no_camera(vg, clean):
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as silent:  # a port that the system chose; it never answers
        silent.bind(("127.0.0.1", 0))
        clean.setenv(discovery.ADDRESSES_ENV, f"127.0.0.1:{silent.getsockname()[1]}")
        assert discovery.detect_gige_cameras() == []
    assert discovery._broker is None

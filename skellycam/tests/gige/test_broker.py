"""The GigE broker against the fake bridge (specs/gige-capture.md 3, 4 and 6)."""

import time

import pytest

from skellycam.core.camera.capture.gige.broker import (
    BrokerClient,
    GigeBroker,
    GigeMode,
    _Device,
    camera_id_of,
    parse_mode_list,
    probe_device,
    source_path,
)
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.tests.gige import fake_bridge


def test_the_mode_list_gives_the_modes():
    """T-GIGE-5."""
    assert parse_mode_list("1920x1080@120,60;1280x720@120,59.940,30\0\0") == [
        GigeMode(1920, 1080, 120.0),
        GigeMode(1920, 1080, 60.0),
        GigeMode(1280, 720, 120.0),
        GigeMode(1280, 720, 59.94),
        GigeMode(1280, 720, 30.0),
    ]
    assert parse_mode_list("garbage;640x480@x;320x240@30") == [GigeMode(320, 240, 30.0)]
    assert parse_mode_list("") == []


def test_each_source_is_a_camera_with_its_path_and_id(sources):
    """T-GIGE-6, the part of the broker: the path and the camera ID of 4.2."""
    assert [s.path for s in sources] == [source_path("FAKE0001", 0), source_path("FAKE0001", 1)]
    assert [s.path for s in sources] == ["gige/FAKE0001/0", "gige/FAKE0001/1"]
    assert [s.camera_id for s in sources] == [camera_id_of(s.path) for s in sources]
    assert len({s.camera_id for s in sources}) == 2
    assert all(len(s.camera_id) == 4 for s in sources)
    assert sources[0].modes == (GigeMode(1280, 720, 120.0), GigeMode(1280, 720, 60.0))
    assert sources[1].modes == (GigeMode(1920, 1080, 60.0),)
    assert [s.serial for s in sources] == ["FAKE0001", "FAKE0001"]


def test_a_source_with_an_absent_camera_is_not_a_camera(vg, broker, fake):
    """T-GIGE-20: the bridge keeps the channel of a missing camera; the camera that is there keeps its number."""
    fake.set_camera_status(0, 0)
    found = probe_device(broker, vg.discover_ip("127.0.0.1", timeout_ms=1000, port=fake.port))
    assert [s.path for s in found] == ["gige/FAKE0001/1"]


class PtpCamera:
    """The PTP calls of a device. It logs each write."""

    def __init__(self):
        self.servo, self.calls = "Locked", []

    def execute(self, name):
        self.calls.append(name)

    def get_enum(self, name):
        self.calls.append(name)
        return {"PtpStatus": "Slave", "PtpServoStatus": self.servo}[name]


def test_each_loss_of_the_ptp_lock_has_its_time():
    """T-GIGE-21: the broker latches the PTP data before each read, never turns PTP on or off, and keeps the host
    time of each change from Locked to not Locked."""
    now = iter([100, 200])
    broker = GigeBroker(connect=lambda info, exclusive: None, clock_ns=lambda: next(now))
    camera = PtpCamera()
    device = _Device(info=None, serial="S", model="M", sources=[], camera=camera,
                     features={"PtpDataSetLatch", "PtpStatus", "PtpServoStatus"})
    for servo in ("Unknown", "Locked", "Unknown", "Unknown", "Locked", "Unknown"):
        camera.servo = servo
        broker._read_ptp(device)
    assert device.ptp_status == "Slave"
    assert device.ptp_losses == 2 and list(device.ptp_lost_ns) == [100, 200]
    assert camera.calls == ["PtpDataSetLatch", "PtpStatus", "PtpServoStatus"] * 6


def test_the_broker_owns_only_its_cameras(sources, broker):
    assert broker.owns(sources[0].camera_id)
    assert not broker.owns("ffff")


def test_close_stops_the_source_and_the_last_close_releases_control(sources, broker, fake):
    """T-GIGE-13."""
    first, second = sources
    broker.open_source(first.camera_id, 1280, 720, 120.0)
    broker.start_source(first.camera_id, 40000)
    broker.open_source(second.camera_id, 1920, 1080, 60.0)
    broker.start_source(second.camera_id, 40001)
    assert fake.has_controller
    assert fake.source_state(0).acquiring and fake.source_state(1).acquiring
    assert fake.channel_state(0).host_port == 40000

    broker.close_source(first.camera_id)
    assert not fake.source_state(0).acquiring
    assert fake.channel_state(0).host_port == 0
    assert fake.source_state(1).acquiring
    assert fake.has_controller

    broker.close_source(second.camera_id)
    deadline = time.monotonic() + 2
    while fake.has_controller and time.monotonic() < deadline:
        time.sleep(0.02)
    assert not fake.has_controller
    assert not fake.source_state(1).acquiring
    assert fake.channel_state(1).host_port == 0


def test_open_sets_the_mode_and_the_chunks(sources, broker, fake):
    result = broker.open_source(sources[0].camera_id, 1280, 720, 60.0)
    assert (result["width"], result["height"], result["fps"]) == (1280, 720, 60.0)
    assert fake.source_state(0).fps == 60.0
    assert fake.chunk_mode_active
    assert fake.chunk_enable[:4] == [True, True, True, True]
    assert result["channel"] == 0
    assert result["packet_size"] >= fake_bridge.MIN_PACKET
    broker.close_source(sources[0].camera_id)


def test_open_with_rate_zero_takes_the_highest_rate(sources, broker, fake):
    result = broker.open_source(sources[0].camera_id, 1280, 720, 0.0)
    assert result["fps"] == 120.0
    broker.close_source(sources[0].camera_id)


def test_a_mode_that_the_source_does_not_have_fails_with_no_mode(sources, broker):
    with pytest.raises(CaptureFailure) as caught:
        broker.open_source(sources[1].camera_id, 1280, 720, 120.0)
    assert caught.value.code == "no-mode"


def test_the_clock_fit_maps_the_device_time_to_the_host_clock(sources, broker, fake):
    broker.open_source(sources[0].camera_id, 1280, 720, 120.0)
    broker.start_source(sources[0].camera_id, 40002)
    fit_values = broker.fit(sources[0].camera_id)
    assert fit_values is not None
    from skellycam.core.camera.capture.gige.clock_sync import ClockFit

    fit = ClockFit.from_tuple(fit_values)
    device_now = fake.device_time()
    assert abs(fit.to_host_ns(device_now) - fake.host_time_of(device_now)) < 1_000_000
    broker.close_source(sources[0].camera_id)


def test_a_client_reaches_the_broker_with_the_key_of_the_environment(sources, broker):
    client = BrokerClient()
    try:
        assert client.call("owns", camera_id=sources[0].camera_id) is True
    finally:
        client.close()


def test_a_client_with_a_wrong_key_is_refused(sources, broker, monkeypatch):
    from skellycam.core.camera.capture.gige.broker import ENV

    import os

    host, port, _ = os.environ[ENV].split(":")
    with pytest.raises(Exception):
        client = BrokerClient(f"{host}:{port}:{'00' * 16}")
        client.call("owns", camera_id=sources[0].camera_id)

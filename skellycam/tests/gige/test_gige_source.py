"""The GigE source against the fake bridge (specs/gige-capture.md 5, 6 and 7).

The broker and the source run in the test process; in the product the source runs in a camera
process and reaches the broker over the same connection.
"""

import time

import pytest

from skellycam.core.camera.capture.gige.source import GigESource, exposure_us_of
from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest, ControlSetting
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS


def _open(source_info, width, height, fps) -> GigESource:
    source = GigESource(source_info.camera_id)
    source.open(CaptureRequest(camera_id=source_info.camera_id, width=width, height=height, framerate=fps))
    return source


def _frames(source: GigESource, count: int, timeout_s: float = 2.0) -> list:
    frames = []
    deadline = time.monotonic() + 10
    while len(frames) < count and time.monotonic() < deadline:
        frame = source.read_frame(timeout_s)
        if frame is not None:
            frames.append(frame)
    assert len(frames) == count
    return frames


@pytest.fixture
def opened(sources, fake):
    source = _open(sources[0], 1280, 720, 120.0)
    try:
        yield source
    finally:
        source.close()


def test_the_frames_have_the_block_ids(opened, fake):
    """T-GIGE-7."""
    frames = _frames(opened, 20)
    numbers = [f.source_frame_number for f in frames]
    assert numbers == sorted(numbers)
    assert all((0, n) in fake.sent_timestamps for n in numbers)
    assert all(f.format == "MJPG" and f.payload[:2] == b"\xff\xd8" for f in frames)
    assert all(f.payload.find(f"block {f.source_frame_number}".encode()) > 0 for f in frames)


def test_sample_ns_is_the_device_time_on_the_host_clock(opened, fake):
    """T-GIGE-8."""
    for frame in _frames(opened, 20):
        assert frame.sample_ns != NO_SAMPLE_NS
        sent = fake.sent_timestamps[(0, frame.source_frame_number)]
        assert abs(frame.sample_ns - fake.host_time_of(sent)) < 1_000_000
        assert frame.sample_ns < frame.arrival_ns


def test_exposure_and_time_stamp_source_come_from_the_chunks(sources, fake):
    """T-GIGE-9."""
    fake.sources[0].spec.ts_source = 2
    fake.sources[0].exposure_us = 2500.4
    source = _open(sources[0], 1280, 720, 120.0)
    try:
        frames = _frames(source, 5)
    finally:
        source.close()
    assert {f.exposure_us for f in frames} == {2500}
    assert {f.ts_source for f in frames} == {3}


@pytest.mark.parametrize("chunk, ts_source", [(3, 4), (4, 0), (9, 0)])
def test_a_csi_time_stamp_is_not_auto_exposure_and_an_unknown_source_is_0(sources, fake, chunk, ts_source):
    """T-GIGE-9: 3 is the CSI frame start of the bridge; a value that this spec does not know is not given."""
    fake.sources[0].spec.ts_source = chunk
    source = _open(sources[0], 1280, 720, 120.0)
    try:
        frames = _frames(source, 5)
    finally:
        source.close()
    assert {f.ts_source for f in frames} == {ts_source}


def test_the_diagnostics_give_the_sync_method_and_its_error(opened):
    """T-GIGE-19: the timestamp latch, and half of the median round trip plus the median residual."""
    _frames(opened, 1)
    diagnostics = opened.diagnostics()
    assert diagnostics["gige_sync_method"] == "timestamp-latch"
    assert diagnostics["gige_sync_error_ns"] == (
        diagnostics["gige_rtt_p50_ns"] // 2 + diagnostics["gige_fit_residual_p50_ns"])
    assert "gige_ptp_status" not in diagnostics  # the fake has no PTP features


def test_each_stream_socket_sends_one_packet_to_the_port_of_the_channel(sources, fake):
    """T-GIGE-22: the packet makes a stateful firewall take the stream as an answer (3.6)."""
    source = _open(sources[1], 1920, 1080, 60.0)
    try:
        stream_port = fake.channels[1].host_port
    finally:
        source.close()
    channel = fake.channels[1].sock
    channel.setblocking(False)
    senders = []
    while True:
        try:
            senders.append(channel.recvfrom(64)[1][1])
        except BlockingIOError:
            break
        except ConnectionResetError:  # Windows: a stream packet of the fake reached a closed socket
            continue
    assert len(senders) == 2 and senders[1] == stream_port  # the packet size test, then the stream


def test_a_block_id_gap_is_a_discontinuity(opened, fake):
    """T-GIGE-10."""
    first = _frames(opened, 1)[0].source_frame_number
    fake.skip_blocks.update({first + 30, first + 31})  # 250 ms ahead at 120 fps
    frames = _frames(opened, 50)
    gaps = [f for f in frames if f.discontinuity]
    assert [f.source_frame_number for f in gaps] == [first + 32]
    assert opened.diagnostics()["gige_frames_lost"] == 2


def test_a_lost_packet_comes_back_with_a_resend(opened, fake):
    """T-GIGE-17: packet resend recovers a packet that the first send left out."""
    first = _frames(opened, 1)[0].source_frame_number
    fake.drop_once.update({(first + 30, 1), (first + 31, 1)})  # 250 ms ahead at 120 fps
    frames = _frames(opened, 50)
    assert frames[-1].source_frame_number > first + 31
    assert not any(f.discontinuity for f in frames)
    diagnostics = opened.diagnostics()
    assert diagnostics["gige_frames_lost"] == 0
    assert diagnostics["sequence_lost"] == 0
    asked = {block for _, block, _, _ in fake.resend_requests}
    assert {first + 30, first + 31} <= asked
    deadline = time.monotonic() + 2  # the read thread copies the statistics each 0.25 s
    while diagnostics.get("gige_resend_recovered", 0) < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
        diagnostics = opened.diagnostics()
    assert diagnostics["gige_resend_requested"] >= 2
    assert diagnostics["gige_resend_recovered"] >= 2


def test_two_sources_stream_at_the_same_time(sources, fake):
    """T-GIGE-11."""
    first = _open(sources[0], 1280, 720, 120.0)
    second = _open(sources[1], 1920, 1080, 60.0)
    try:
        a = _frames(first, 30)
        b = _frames(second, 15)
    finally:
        first.close()
        second.close()
    assert all((0, f.source_frame_number) in fake.sent_timestamps for f in a)
    assert all((1, f.source_frame_number) in fake.sent_timestamps for f in b)
    assert first.diagnostics()["gige_source"] == 0
    assert second.diagnostics()["gige_source"] == 1


def test_exposure_and_gain_on_the_log2_scale(opened, fake):
    """T-GIGE-12."""
    assert opened.exposure_range() == (-19, 0, 1)
    state = opened.set_controls({"exposure": ControlSetting(auto=False, value=-8)})
    assert state["exposure"].value == -8 and not state["exposure"].auto
    assert fake.sources[0].exposure_us == pytest.approx(exposure_us_of(-8))
    assert not fake.sources[0].exposure_auto
    state = opened.set_controls({"gain": ControlSetting(auto=False, value=12)})
    assert state["gain"].value == 12
    assert fake.sources[0].gain == 12.0
    state = opened.set_controls({"exposure": ControlSetting(auto=True, value=None)})
    assert state["exposure"].auto
    assert fake.sources[0].exposure_auto
    assert not state["focus"].present


def test_a_lost_camera_gives_device_removed(opened, fake):
    """T-GIGE-18: no frame for 2 s and a source that is not streaming (5.3)."""
    _frames(opened, 3)
    fake.set_camera_status(0, fake_bridge_absent())
    deadline = time.monotonic() + 8
    with pytest.raises(CaptureFailure) as caught:
        while time.monotonic() < deadline:
            opened.read_frame(0.5)
    assert caught.value.code == "device-removed"
    assert caught.value.facts.get("gige_lost") == "source"


def fake_bridge_absent() -> int:
    from skellycam.tests.gige.fake_bridge import CAMERA_ABSENT

    return CAMERA_ABSENT

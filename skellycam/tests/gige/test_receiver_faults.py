"""Faults of the network, the device and the processes against the GigE receiver (specs/gige-capture.md 3, 5 and 6)."""

import multiprocessing
import socket
import threading
import time
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.camera_loop import CameraLoop
from skellycam.core.camera.capture.gige import broker as broker_module
from skellycam.core.camera.capture.gige.broker import ENV, BrokerClient
from skellycam.core.camera.capture.gige.clock_sync import ClockModel, LatchSample
from skellycam.core.camera.capture.gige.source import GigESource
from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS
from skellycam.tests.gige import fake_bridge

MODES = ((1280, 720, 120.0), (1920, 1080, 60.0))


def _open(sources, index) -> GigESource:
    width, height, fps = MODES[index]
    source = GigESource(sources[index].camera_id)
    source.open(CaptureRequest(camera_id=sources[index].camera_id, width=width, height=height, framerate=fps))
    return source


@pytest.fixture
def opened(sources):
    source = _open(sources, 0)
    try:
        yield source
    finally:
        source.close()


def _wait_for(condition, limit_s: float = 5.0) -> bool:
    deadline = time.monotonic() + limit_s
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def _read_until_it_fails(source: GigESource, limit_s: float = 8.0) -> CaptureFailure:
    """The failure that the camera loop reports: the real `_read` with its stall watch of 2 s."""
    loop = SimpleNamespace(source=source, stage="streaming", check=None, search=None, last_wait_end=0, last_number=0,
                           last_arrival=time.perf_counter_ns())
    deadline = time.monotonic() + limit_s
    with pytest.raises(CaptureFailure) as caught:
        while time.monotonic() < deadline:
            CameraLoop._read(loop)
    return caught.value


# ----- open, close and the end of a camera process (3.3, 3.5) -----


def test_the_close_of_one_source_leaves_a_source_that_opens(sources, broker, fake):
    """T-GIGE-23: a source counts as open from `open`, not from `start`."""
    first, second = sources
    broker.open_source(second.camera_id, *MODES[1])
    broker.start_source(second.camera_id, 40001)
    broker.open_source(first.camera_id, *MODES[0])
    broker.close_source(second.camera_id)
    broker.start_source(first.camera_id, 40000)
    assert fake.source_state(0).acquiring
    broker.close_source(first.camera_id)


def _client_opens(source, port: int) -> BrokerClient:
    width, height, fps = MODES[source.index]
    client = BrokerClient()
    client.call("open", camera_id=source.camera_id, width=width, height=height, fps=fps)
    client.call("start", camera_id=source.camera_id, stream_port=port)
    return client


def test_the_end_of_a_camera_process_stops_its_source(sources, broker, fake):
    """T-GIGE-24: the connection ends with no `close`, as after a crash."""
    client = _client_opens(sources[0], 40000)
    assert fake.source_state(0).acquiring
    client.close()
    assert _wait_for(lambda: not fake.source_state(0).acquiring and not fake.has_controller)
    assert fake.channel_state(0).host_port == 0


def test_the_end_of_an_old_connection_leaves_a_source_that_opened_again(sources, broker, fake):
    """T-GIGE-24: a new camera process can open the source before the broker sees the end of the old one."""
    old = _client_opens(sources[0], 40000)
    new = _client_opens(sources[0], 40002)
    old.close()
    time.sleep(0.3)
    assert fake.source_state(0).acquiring and fake.channel_state(0).host_port == 40002
    new.call("close", camera_id=sources[0].camera_id)
    new.close()
    assert _wait_for(lambda: not fake.has_controller)


def test_a_reopen_stops_the_source_first(sources, broker, fake):
    broker.open_source(sources[0].camera_id, *MODES[0])
    broker.start_source(sources[0].camera_id, 40000)
    broker.open_source(sources[0].camera_id, 1280, 720, 60.0)
    assert not fake.source_state(0).acquiring
    broker.close_source(sources[0].camera_id)


def test_the_stop_of_the_broker_releases_the_device(sources, broker, fake):
    """T-GIGE-25: 3.5 item 2."""
    broker.open_source(sources[0].camera_id, *MODES[0])
    broker.start_source(sources[0].camera_id, 40000)
    broker.stop()
    assert not fake.source_state(0).acquiring
    assert _wait_for(lambda: not fake.has_controller)


# ----- packet size test (3.4) -----


@pytest.fixture
def narrow_path(vg, fake, monkeypatch):
    """A host interface with an MTU of 9000 and a path that drops each packet over 1500. The loopback has an MTU of
    1500, so the test gives the start size that the MTU would give."""
    stream, send = vg.Camera.stream, fake._send
    monkeypatch.setattr(vg.Camera, "stream", lambda self, *args, auto_packet_size=False, **kwargs: stream(
        self, *args, **kwargs, **({"packet_size": 9000} if auto_packet_size else {})))
    monkeypatch.setattr(fake, "_send", lambda index, datagram: send(index, datagram)
                        if len(datagram) + fake_bridge.IP_UDP_OVERHEAD <= 1500 else None)


@pytest.mark.alone  # Q1584: a limit on the gap between two frames
def test_the_open_of_a_second_source_does_not_stop_the_first(narrow_path, sources, fake):
    """T-GIGE-26: the sources of a device use one path, so the test runs one time for each time that the broker holds
    the device."""
    first = _open(sources, 0)
    try:
        assert first.read_frame(2.0) is not None
        times = [time.monotonic()]
        stop = threading.Event()

        def read():
            while not stop.is_set():
                if first.read_frame(0.1) is not None:
                    times.append(time.monotonic())

        reader = threading.Thread(target=read)
        reader.start()
        t0 = time.monotonic()
        second = _open(sources, 1)
        took = time.monotonic() - t0
        stop.set()
        reader.join()
        try:
            assert second.read_frame(2.0) is not None
            assert second.diagnostics()["gige_packet_size"] == first.diagnostics()["gige_packet_size"] <= 1500
        finally:
            second.close()
        assert took < 1.5  # the test alone takes over 3 s here
        assert first.diagnostics()["gige_frames_lost"] == 0
        gap = max(b - a for a, b in zip(times, times[1:]))
        assert gap < 0.5  # both camera processes, the broker and the fake share one process here
    finally:
        first.close()


@pytest.mark.alone  # Q1584: the test of 3 s must end inside the call limit of 5 s
def test_two_sources_open_at_the_same_time_on_a_narrow_path(narrow_path, sources, fake):
    """T-GIGE-26: the second open waits for the test of the first and stays inside its limit of 5 s."""
    results = {}

    def run(index):
        try:
            source = _open(sources, index)
            results[index] = source.read_frame(2.0) is not None
            source.close()
        except CaptureFailure as failure:
            results[index] = failure.reason

    threads = [threading.Thread(target=run, args=(index,)) for index in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == {0: True, 1: True}


# ----- control calls and the frames (5.2) -----


@pytest.mark.alone  # Q1584: limits on the time of a call and on the replaced frames
def test_a_slow_control_call_costs_no_frame(opened, sources, broker, fake):
    """T-GIGE-27: a lost control packet holds the device for up to some seconds. The diagnostics and the read of the
    frames do not wait for it."""
    assert opened.read_frame(2.0) is not None
    device, _ = broker._find(sources[0].camera_id)
    held, end = threading.Event(), threading.Event()

    def hold():
        with device.lock:
            held.set()
            end.wait(10)

    holder = threading.Thread(target=hold)
    holder.start()
    held.wait()
    try:
        replaced, lost, slowest, frames = opened.replaced_count, opened.diagnostics()["gige_frames_lost"], 0.0, 0
        t0 = time.monotonic()
        while time.monotonic() - t0 < 3.0:  # over the 2 s of the next clock fit
            t = time.monotonic()
            diagnostics = opened.diagnostics()
            slowest = max(slowest, time.monotonic() - t)
            for _ in range(20):
                frames += opened.read_frame(0.1) is not None
            t = time.monotonic()
            broker.fit(sources[0].camera_id)
            slowest = max(slowest, time.monotonic() - t)
    finally:
        end.set()
        holder.join()
    assert slowest < 0.1
    assert diagnostics["gige_frames_lost"] == lost
    assert opened.replaced_count - replaced <= 5
    assert frames > 300


def test_the_source_takes_each_new_clock_fit(opened, broker):
    """6.3 item 4."""
    first = opened._fit
    assert first is not None
    assert _wait_for(lambda: opened._fit.newest_host_ns > first.newest_host_ns, 6.0)


# ----- lost source (5.3) -----


def test_a_lost_source_is_reported_through_the_camera_loop(opened, fake):
    """T-GIGE-18: the reason reaches the camera loop before its own stall watch gives "no frame for 2 s"."""
    assert opened.read_frame(2.0) is not None
    fake.set_camera_status(0, fake_bridge.CAMERA_ABSENT)
    failure = _read_until_it_fails(opened)
    assert (failure.code, failure.facts, failure.hung) == ("device-removed", {"gige_lost": "source"}, False)


def test_a_silent_device_is_reported_and_dropped(opened, sources, broker, fake, monkeypatch):
    """T-GIGE-28: 5.3 item 3."""
    assert opened.read_frame(2.0) is not None
    monkeypatch.setattr(fake, "_send", lambda index, datagram: None)
    monkeypatch.setattr(fake, "_handle", lambda data, sender: None)
    failure = _read_until_it_fails(opened)
    assert (failure.code, failure.facts, failure.hung) == ("device-removed", {"gige_lost": "device"}, False)
    assert _wait_for(lambda: not broker.sources(), 20.0)


def test_a_source_that_streams_again_is_not_lost(opened, fake):
    assert opened.read_frame(2.0) is not None
    fake.set_camera_status(0, fake_bridge.CAMERA_ABSENT)
    time.sleep(1.2)  # over the time to the status question, under the 2 s of the failure
    fake.set_camera_status(0, fake_bridge.CAMERA_READY)
    deadline = time.monotonic() + 2.5
    while time.monotonic() < deadline:
        opened.read_frame(0.1)
    assert opened.read_frame(1.0) is not None
    assert _wait_for(lambda: opened._status is None, 1.0)  # else the next loss gives the old answer


# ----- values of a frame (5.2, 6.4) -----


@pytest.mark.parametrize("exposure", [float("nan"), float("inf"), -5.0, 5e9])
def test_an_exposure_that_is_no_exposure_gives_0(sources, fake, exposure):
    """T-GIGE-29: the frame stays; only its exposure is not known."""
    fake.sources[0].exposure_us = 2500.0
    real = fake._chunks

    def chunks(source, timestamp):
        import struct
        return [(i, struct.pack(">d", exposure) if i == fake_bridge.CHUNK_EXPOSURE else data)
                for i, data in real(source, timestamp)]

    fake._chunks = chunks
    source = _open(sources, 0)
    try:
        frames = [source.read_frame(2.0) for _ in range(5)]
    finally:
        source.close()
    assert [frame.exposure_us for frame in frames] == [0] * 5


def test_an_error_in_the_read_thread_reaches_the_camera_loop(opened, monkeypatch):
    """T-GIGE-29: no silent end of the thread, which looks like a stall."""
    def broken(frame):
        raise RuntimeError("a fault of the test")

    monkeypatch.setattr(opened, "_captured", broken)
    failure = _read_until_it_fails(opened)
    assert "a fault of the test" in failure.reason and failure.code == "stream-error"


def test_a_frame_that_is_not_jpeg_ends_the_camera(sources, fake, monkeypatch):
    """T-GIGE-30: payload type 0x0001, an image that is not compressed."""
    monkeypatch.setattr(fake_bridge, "PAYLOAD_TYPE_JPEG", 0x0001)
    source = None
    try:
        with pytest.raises(CaptureFailure) as caught:
            source = _open(sources, 0)
            for _ in range(50):
                source.read_frame(2.0)
    finally:
        if source is not None:
            source.close()
    assert caught.value.code == "no-native-jpeg"


# ----- jump of the device clock (6.3) -----


def _burst(host_ns: int, offset_ns: int, rtt_ns: int = 200_000) -> list[LatchSample]:
    return [LatchSample(device_ns=host_ns + k * 5_000_000 + offset_ns, host_ns=host_ns + k * 5_000_000, rtt_ns=rtt_ns)
            for k in range(8)]


@pytest.mark.parametrize("step_ns", [3_600_000_000_000, -3_600_000_000_000, 20_000_000, -20_000_000])
def test_a_jump_of_the_device_clock_starts_a_new_fit(step_ns):
    """T-GIGE-31."""
    model = ClockModel()
    for k in range(20):
        model.add_burst(_burst(k * 2_000_000_000, 7_000))
    assert model.jumps == 0
    now = 40_000_000_000
    fit = model.add_burst(_burst(now, 7_000 + step_ns))
    assert model.jumps == 1
    assert abs(fit.to_host_ns(now + 7_000 + step_ns) - now) < 100_000


def test_the_drift_of_a_crystal_and_a_slow_answer_are_no_jump():
    """T-GIGE-31: 100 ppm, also after 60 s with no burst, and round trips of 4 ms."""
    model = ClockModel()
    times = [*range(0, 40, 2), 100, 102, 104]
    for seconds in times:
        device = [LatchSample(device_ns=round(s.device_ns * 1.0001), host_ns=s.host_ns + 1_500_000, rtt_ns=4_000_000)
                  for s in _burst(seconds * 1_000_000_000, 0)]
        model.add_burst(device)
    assert model.jumps == 0


def test_a_frame_never_gets_a_time_of_the_old_clock(opened, fake):
    """T-GIGE-31: between a jump and the next fit the time of a frame is not known, and no frame gets a wrong one."""
    for _ in range(20):
        assert opened.read_frame(2.0).sample_ns != NO_SAMPLE_NS
    fake.device_offset_ns += 3_600_000_000_000
    deadline = time.monotonic() + 6
    seen = []
    while time.monotonic() < deadline:
        frame = opened.read_frame(0.5)
        if frame is not None:
            seen.append(frame)
    known = [frame for frame in seen if frame.sample_ns != NO_SAMPLE_NS]
    assert all(0 < frame.arrival_ns - frame.sample_ns < 1_000_000_000 for frame in known)
    assert seen[-1].sample_ns != NO_SAMPLE_NS
    diagnostics = opened.diagnostics()
    assert diagnostics["gige_clock_jumps"] == 1
    assert diagnostics["gige_samples_rejected"] == len(seen) - len(known) > 0


# ----- connection to the broker (3.1) -----


def test_a_silent_connection_does_not_block_the_next_one(sources, broker):
    """T-GIGE-32: the key exchange of one connection does not hold the others."""
    with socket.create_connection(broker.address):
        t0 = time.monotonic()
        client = BrokerClient()
        try:
            client.call("fit", camera_id=sources[0].camera_id)
        finally:
            client.close()
        assert time.monotonic() - t0 < 1.0


def test_a_broker_that_does_not_answer_fails_the_open(vg, monkeypatch):
    """T-GIGE-32: 3.1 item 4 holds for the connection too."""
    monkeypatch.setattr(broker_module, "CONNECT_LIMIT_S", 0.3)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        monkeypatch.setenv(ENV, f"127.0.0.1:{silent.getsockname()[1]}:{'00' * 32}")
        t0 = time.monotonic()
        with pytest.raises(CaptureFailure) as caught:
            BrokerClient()
    assert time.monotonic() - t0 < 2.0
    assert not caught.value.hung


def test_a_broker_that_went_away_gives_a_capture_failure(sources, broker):
    """An `EOFError` of the connection went past the close of the source and of the camera loop."""
    client = BrokerClient()
    client.call("fit", camera_id=sources[0].camera_id)
    server_end = multiprocessing.connection.Listener(("127.0.0.1", 0))
    client._conn = multiprocessing.connection.Client(server_end.address)
    peer = server_end.accept()
    threading.Timer(0.1, peer.close).start()
    with pytest.raises(CaptureFailure):
        client.call("fit", camera_id=sources[0].camera_id)
    server_end.close()


def test_many_camera_processes_connect_at_once(sources, broker):
    """T-GIGE-33."""
    errors, ready = [], threading.Barrier(24)

    def connect():
        ready.wait()
        try:
            client = BrokerClient()
            client.call("fit", camera_id=sources[0].camera_id)
            client.close()
        except Exception as error:
            errors.append(repr(error))

    threads = [threading.Thread(target=connect) for _ in range(24)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []


# ----- a device that is dropped, a device that takes the control back, a detection (3.5, 4.1, 5.3) -----


def test_an_open_that_waits_for_a_dropped_device_does_not_take_control(sources, broker, fake):
    """T-GIGE-37: the open has the device object and waits for its lock while the broker drops the device."""
    device, _ = broker._find(sources[0].camera_id)
    failures = []

    def late_open():
        try:
            broker.open_source(sources[1].camera_id, *MODES[1])
        except CaptureFailure as failure:
            failures.append(failure.code)

    with device.lock:
        opener = threading.Thread(target=late_open)
        opener.start()
        time.sleep(0.2)  # the open waits for the lock
        broker.drop_device(device)
    opener.join()
    assert failures == ["not-found"]
    assert not fake.has_controller


def test_an_open_after_the_stop_of_the_broker_does_not_take_control(sources, broker, fake):
    """T-GIGE-37."""
    broker.stop()
    with pytest.raises(CaptureFailure):
        broker.open_source(sources[0].camera_id, *MODES[0])
    assert not fake.has_controller


def test_a_late_drop_leaves_the_device_that_a_detection_found_again(vg, sources, broker, fake):
    """T-GIGE-37."""
    old, _ = broker._find(sources[0].camera_id)
    broker.drop_device(old)
    broker_module.probe_device(broker, vg.discover_ip("127.0.0.1", timeout_ms=1000, port=fake.port))
    broker.drop_device(old)
    assert len(broker.sources()) == 2


def test_a_lost_control_is_reported_and_the_camera_opens_again(sources, broker, fake):
    """T-GIGE-38: a bridge that restarted, or a heartbeat that came too late. The device answers, and the source is
    `Ready`."""
    first, second = _open(sources, 0), _open(sources, 1)
    try:
        assert first.read_frame(2.0) is not None
        with fake._lock:
            fake._release_control()
        failure = _read_until_it_fails(first)
        assert (failure.code, failure.facts) == ("device-removed", {"gige_lost": "device"})
        first.close()
        first = _open(sources, 0)  # the second source is not closed yet
        assert first.read_frame(2.0) is not None
    finally:
        first.close()
        second.close()


def test_a_camera_that_the_bridge_has_not_started_yet_is_not_lost(opened, sources, broker, fake):
    """T-GIGE-38: `Ready` while the broker has the control."""
    fake.source_state(0).acquiring = False
    assert broker.status(sources[0].camera_id) == "streaming"
    assert fake.has_controller and _read_until_it_fails(opened).code == "stalled"


def test_an_error_of_one_source_leaves_the_others(opened, sources, broker, fake):
    """T-GIGE-38: 5.3 item 2. The device answers with a status that its XML does not have."""
    fake.set_camera_status(1, 9)
    assert broker.status(sources[1].camera_id) == "lost"
    assert len(broker.sources()) == 2
    assert opened.read_frame(2.0) is not None


def test_a_detection_does_not_disturb_an_open(vg, sources, broker, fake):
    """T-GIGE-39: a detection takes the control of an idle device for a short time."""
    info = vg.discover_ip("127.0.0.1", timeout_ms=1000, port=fake.port)
    stop, errors = threading.Event(), []

    def detect():
        while not stop.wait(0.02):
            try:
                broker_module.probe_device(broker, info)
            except Exception as error:
                errors.append(repr(error))

    detector = threading.Thread(target=detect)
    detector.start()
    try:
        for _ in range(10):
            _open(sources, 0).close()
    finally:
        stop.set()
        detector.join()
    assert errors == []


def test_a_silent_device_does_not_hold_the_release_of_the_others(broker, monkeypatch):
    """T-GIGE-25: the shutdown waits 3 s at the most for all devices together."""
    released = []
    for serial in ("SILENT", "HEALTHY"):
        broker.add_device(SimpleNamespace(ip="127.0.0.1"), [], serial, "")
    silent = broker._devices["SILENT"]
    monkeypatch.setattr(broker, "_release", lambda device: released.append(device.serial))
    end = threading.Event()

    def hold():
        with silent.lock:
            end.wait(10)

    holder = threading.Thread(target=hold)
    holder.start()
    stopper = threading.Thread(target=broker.stop)
    stopper.start()
    try:
        assert _wait_for(lambda: released == ["HEALTHY"], 2.0)
    finally:
        end.set()
        holder.join()
        stopper.join()


def test_a_late_call_of_an_old_connection_leaves_the_new_one(sources, broker, fake):
    """T-GIGE-24: a late `start` and a late `close`."""
    width, height, fps = MODES[0]
    old = BrokerClient()
    old.call("open", camera_id=sources[0].camera_id, width=width, height=height, fps=fps)
    new = _client_opens(sources[0], 40002)
    with pytest.raises(CaptureFailure):
        old.call("start", camera_id=sources[0].camera_id, stream_port=40000)
    old.call("close", camera_id=sources[0].camera_id)
    assert fake.source_state(0).acquiring and fake.channel_state(0).host_port == 40002
    old.close()
    new.close()


# ----- details of the clock and of the poll thread (5.2, 6.2, 6.3) -----


def test_a_jump_is_in_the_log(sources, broker, fake, caplog):
    device, _ = broker._find(sources[0].camera_id)
    broker.open_source(sources[0].camera_id, *MODES[0])
    broker._burst(device)
    fake.device_offset_ns += 3_600_000_000_000
    broker._burst(device)
    assert "clock jumped" in caplog.text
    broker.close_source(sources[0].camera_id)


def test_a_burst_with_a_jump_inside_is_not_used():
    """6.3 item 5."""
    model = ClockModel()
    before = model.add_burst(_burst(0, 0))
    whole = _burst(2_000_000_000, 0)
    assert model.add_burst(whole[:3] + _burst(2_015_000_000, 50_000_000)[:3]) is before
    assert model.jumps == 0


def test_a_slow_round_trip_and_an_old_fit_are_no_jump():
    """6.3 item 5: an error of the sample that its round trip explains, and the drift after a pause."""
    model = ClockModel()
    model.add_burst(_burst(0, 0))
    model.add_burst(_burst(2_000_000_000, 4_000_000, rtt_ns=9_000_000))
    assert model.jumps == 0
    model = ClockModel()
    model.add_burst(_burst(0, 0))
    model.add_burst(_burst(50_000_000_000, 15_000_000))
    assert model.jumps == 0


def test_a_silent_device_ends_its_burst_at_the_first_latch(sources, broker, monkeypatch):
    """6.2 item 5."""
    calls = []
    monkeypatch.setattr(broker, "_latch", lambda device: calls.append(1) or 1 / 0)
    broker.open_source(sources[0].camera_id, *MODES[0])
    device, _ = broker._find(sources[0].camera_id)
    calls.clear()
    device.next_burst = time.monotonic() + 60  # the sync thread leaves the device alone
    broker._burst(device)
    assert len(calls) == 1
    broker.close_source(sources[0].camera_id)


def test_a_broker_that_stops_ends_the_camera(opened, broker, monkeypatch):
    """5.3 item 3: with no broker the clock fit gets old, and the times drift with no warning."""
    monkeypatch.setattr(broker, "fit", lambda camera_id: 1 / 0)
    deadline = time.monotonic() + 4
    with pytest.raises(CaptureFailure) as caught:
        while time.monotonic() < deadline:
            opened.read_frame(0.1)
    assert caught.value.facts == {"gige_lost": "device"}

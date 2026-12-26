"""T-CAP-01 to T-CAP-04 and T-CAP-367: the capture interface and its waiting place (specs/windows-capture.md, 4.1 to 4.3).

The fake source puts each frame into `CaptureWaitingPlace` of the product (ADR-HP7D). Thus these
tests check the product rules of 4.3, through the calls of 4.1.
"""

import dataclasses
import sys
import threading
import time

import numpy as np
import pytest

from skellycam.tests.capture.capture_session import SOURCE_MODULE, product
from skellycam.tests.capture.fake_source import FakeScript, FakeSource, RealClock, VirtualClock
from skellycam.tests.pace import bound, one_run


def _request(source_module, width=1280, height=720, framerate=30.0):
    return source_module.CaptureRequest(camera_id="0", width=width, height=height, framerate=framerate,
                                        capture_fourcc="MJPG")


FIELDS_4_2 = {"payload": bytes, "format": str, "arrival_ns": int, "sample_ns": int, "delivered_len": int,
              "driver_error": bool, "source_frame_number": int, "discontinuity": bool, "sample_source": str,
              "corrupt": bool}


def test_t_cap_01_each_frame_has_the_fields_of_4_2():
    """T-CAP-01, section 4.2: read 100 frames from a fake source. Each `CapturedFrame` has every field
    of 4.2 with its type; `source_frame_number` increases by 1 per delivered frame; `arrival_ns`
    increases."""
    source_module = product(SOURCE_MODULE)
    fake = FakeSource(FakeScript(), clock=VirtualClock())
    fake.open(_request(source_module))
    frames = [fake.read_frame(1.0) for _ in range(100)]
    assert [field.name for field in dataclasses.fields(source_module.CapturedFrame)] == list(FIELDS_4_2)
    for frame in frames:
        assert isinstance(frame, source_module.CapturedFrame)
        for name, kind in FIELDS_4_2.items():
            assert isinstance(getattr(frame, name), kind), f"{name} is {type(getattr(frame, name)).__name__}"
    numbers = [frame.source_frame_number for frame in frames]
    assert numbers == list(range(numbers[0], numbers[0] + 100)), "one step per delivered frame"
    arrivals = [frame.arrival_ns for frame in frames]
    assert all(b > a for a, b in zip(arrivals, arrivals[1:]))


def test_t_cap_02_newest_frame_wins_and_replaced_frames_count():
    """T-CAP-02, section 4.3 [D26]: the fake delivers frames 0 to 4 before the first `read_frame`,
    then frame 5 after it. The read gives frame 4; `replaced_count` is 4; the next read waits and
    gives frame 5."""
    source_module = product(SOURCE_MODULE)
    clock = VirtualClock()
    fake = FakeSource(FakeScript(), clock=clock)
    fake.open(_request(source_module))  # frame 0 comes in the open (6.4)
    frame_4_arrival = fake.log.first_read_sample_ns.value + round(4e9 / 30)
    clock.advance_to(frame_4_arrival)  # frames 1 to 4 arrive; nothing reads
    frame = fake.read_frame(1.0)
    assert frame.source_frame_number == 4
    assert fake.replaced_count == 4
    frame = fake.read_frame(1.0)
    assert frame.source_frame_number == 5
    assert clock.now_ns() == frame.arrival_ns > frame_4_arrival, "the second read waited for frame 5"


DELIVERY_OF_WINDOWS_NS = 8_000_000  # `DELIVERY_NS` of `MediaFoundationSource`, which only Windows can import


def _place_with(delivery_ns, arrivals_ms, marked=()):
    """A waiting place after a put of one frame at each time; a frame in `marked` has a discontinuity."""
    source_module = product(SOURCE_MODULE)
    place = source_module.CaptureWaitingPlace(delivery_ns)
    for number, at_ms in enumerate(arrivals_ms):
        place.put(source_module.CapturedFrame(
            payload=b"", format="MJPG", arrival_ns=round(at_ms * 1e6), sample_ns=0, delivered_len=0, driver_error=False,
            source_frame_number=number, discontinuity=number in marked))
    return place


def _taken(place):
    frames = iter(lambda: place.take(0.0), None)
    return [(frame.source_frame_number, frame.discontinuity) for frame in frames]


@pytest.mark.parametrize("arrivals_ms, first_kept", [((0, 1, 16, 17), 2), ((0, 2, 4, 16, 18, 20), 3), ((0, 16.7, 33.3), 2)],
                         ids=["120 fps", "200 fps", "60 fps"])
def test_t_cap_367_the_frames_of_one_delivery_of_windows_all_wait(arrivals_ms, first_kept):
    """T-CAP-367, section 4.3 [ADR-0DNG]: Windows delivers each 16 ms. The frames of the newest delivery come out, oldest
    first. The ones before count as replaced, and a discontinuity of them goes to the oldest frame that waits."""
    place = _place_with(DELIVERY_OF_WINDOWS_NS, arrivals_ms, marked=(0,))
    assert place.replaced == first_kept
    assert _taken(place) == [(number, number == first_kept) for number in range(first_kept, len(arrivals_ms))]


def test_t_cap_367_one_frame_waits_with_no_delivery_time():
    """T-CAP-367, section 4.3 [D26]: the other sources keep only the newest frame, also when two come at the same time."""
    place = _place_with(0, (0, 1, 1), marked=(0,))
    assert place.replaced == 2
    assert _taken(place) == [(2, True)]


@pytest.mark.skipif(sys.platform != "win32", reason="the source of Windows")
def test_t_cap_367_the_source_of_windows_keeps_one_delivery(monkeypatch):
    """T-CAP-367: each open of `MediaFoundationSource` makes its waiting place with `DELIVERY_NS`."""
    from skellycam.core.camera.capture.media_foundation import source as media_foundation

    class Made(Exception):
        pass

    def make(*arguments):
        raise Made(*arguments)

    source = media_foundation.MediaFoundationSource()
    monkeypatch.setattr(media_foundation, "CaptureWaitingPlace", make)
    with pytest.raises(Made) as made:
        source._open(_request(product(SOURCE_MODULE)))
    assert made.value.args == (media_foundation.DELIVERY_NS,) == (DELIVERY_OF_WINDOWS_NS,)


@pytest.mark.alone  # Q1584: a put p99 of 1 ms of real time
def test_t_cap_03_a_put_never_waits_on_the_consumer():
    """T-CAP-03, section 4.3 [D26, ring 8.3]: a consumer holds the waiting place busy; the producer
    puts 1,000 frames. Each put takes at most 1 ms at p99; no put waits on the consumer.

    The consumer takes in a loop and then works 50 ms on each frame, without the place. A put that
    waited on the consumer would take 40 ms or more."""
    source_module = product(SOURCE_MODULE)
    place = source_module.CaptureWaitingPlace()
    stop = threading.Event()

    def consumer():
        while not stop.is_set():
            if place.take(0.001) is not None:
                time.sleep(0.05)

    thread = threading.Thread(target=consumer, daemon=True)
    thread.start()
    durations = []
    try:
        for k in range(1000):
            frame = source_module.CapturedFrame(payload=b"\xff\xd8\xff\xd9", format="MJPG", arrival_ns=k, sample_ns=k,
                                                delivered_len=4, driver_error=False, source_frame_number=k,
                                                discontinuity=False)
            t0 = time.perf_counter_ns()
            place.put(frame)
            durations.append(time.perf_counter_ns() - t0)
            time.sleep(0.0005)
    finally:
        stop.set()
        thread.join(5)
    p99_ms = np.percentile(durations, 99) / 1e6
    assert p99_ms <= 1.0, f"put p99 {p99_ms:.3f} ms"
    assert max(durations) < 40e6, f"a put waited {max(durations) / 1e6:.1f} ms: it waited on the consumer"


def _t_cap_04_run():
    """The run of T-CAP-04: `read_frame(2.0)` with no frame, in real time. Gives (frame, elapsed s, thread CPU s)."""
    source_module = product(SOURCE_MODULE)
    fake = FakeSource(FakeScript(stop_after_frame=0), clock=RealClock())
    fake.open(_request(source_module))
    try:
        assert fake.read_frame(1.0).source_frame_number == 0
        cpu0, t0 = time.thread_time(), time.perf_counter()
        frame = fake.read_frame(2.0)
        return frame, time.perf_counter() - t0, time.thread_time() - cpu0
    finally:
        fake.close()


@pytest.mark.capture_timing  # real time: 2 s with no frame
def test_t_cap_04_read_frame_times_out_without_spinning():
    """T-CAP-04, sections 4.1 and 4.3 [ring 8.10]: `read_frame(2.0)` with no frame. It returns `None`, not before
    1.9 s; the thread uses under 2 % of one core while it waits. Real time. Blocking: the bound above is loose (10
    times the limit); `test_t_cap_04_read_frame_returns_within_its_tolerance` holds the bound of 2.1 s (16.1)
    [ADR-F4N7]."""
    frame, elapsed, cpu = one_run("T-CAP-04", _t_cap_04_run)
    assert frame is None
    assert 1.9 <= elapsed <= 20.0, f"read_frame returned after {elapsed:.3f} s"
    assert cpu / elapsed < 0.02, f"the waiting thread used {cpu / elapsed:.1%} of one core"


@pytest.mark.pace  # Q669: only the bound of time; the tolerance of 0.1 s grows by the margin on a hosted runner
@pytest.mark.capture_timing
def test_t_cap_04_read_frame_returns_within_its_tolerance():
    """T-CAP-04, the bound of time: `read_frame(2.0)` returns within 0.1 s (times the margin) after 2.0 s. A CI run
    on macOS: a plain wait of 2 s returned after 2.141 s (CI run 45401541234) [ADR-F4N7]."""
    _, elapsed, _ = one_run("T-CAP-04", _t_cap_04_run)
    assert elapsed <= bound(2.0, 2.1), f"read_frame returned after {elapsed:.3f} s"

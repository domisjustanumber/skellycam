"""`V4L2Source` on the fake of specs/unix-capture.md 6.2: T-UNX-10, 11, 13 to 17, 19 to 24, 26 to 28, 128 to 133, 149, 153
and 168. Each system. The fake has a virtual clock; no test opens a camera.
"""

import ctypes
import errno
import inspect
import json
import random
import re
import time
from types import SimpleNamespace

import pytest

from skellycam.core.camera.camera_manager import CameraManager
from skellycam.core.camera.capture import bounded, camera_loop, source as capture_source
from skellycam.core.camera.capture.restore_store import valid_record
from skellycam.core.camera.capture.source import (
    SOURCE_KEYS, CaptureFailure, CaptureRequest, ControlRestore, ControlSetting, ControlValue, missing_members)
from skellycam.core.camera.capture.v4l2 import abi, detect, source
from skellycam.core.camera.capture.v4l2.source import V4L2Source
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS
from skellycam.tests.capture.fake_v4l2 import (
    DISCRETE_30_60, JPEG, MJPG, FakeBuffer, FakeCamera, FakeControl, FakeV4L2System, OtherProgram, meta_block, split)

MS = 1_000_000
EXPOSURE, MENU = abi.CID_EXPOSURE_ABSOLUTE, abi.CID_EXPOSURE_AUTO
GAIN, AUTOGAIN = abi.CID_GAIN, abi.CID_AUTOGAIN
FOCUS, FOCUS_AUTO = abi.CID_FOCUS_ABSOLUTE, abi.CID_FOCUS_AUTO
OPEN_CALLS = ("open", "REQBUFS", "S_FMT", "G_FMT", "S_PARM", "G_PARM", "QUERYBUF", "mmap", "QBUF", "STREAMON",
              "S_PRIORITY")


class Rig:
    """One fake camera, its system and a source on it."""

    def __init__(self, monkeypatch, camera: FakeCamera | None = None, *others: FakeCamera, **system_arguments):
        self.camera = camera if camera is not None else FakeCamera(0, serial="SER-0042", card="Fake C922").with_controls()
        self.system = FakeV4L2System(self.camera, *others, **system_arguments)
        monkeypatch.setattr(source, "perf_counter_ns", self.system.clock)
        monkeypatch.setattr(source, "sleep", self.system.sleep)
        self.camera_id = detect.scan(self.system).cameras[0].camera_id
        self.system.calls.clear()
        self.source = V4L2Source(self.system)
        self.next = 0  # the sequence of the next frame
        self.at_ns = 0  # the time of the last frame that was made

    def frames(self, count: int, **arguments) -> list[FakeBuffer]:
        start = max(self.system.now_ns, self.at_ns) + 33 * MS
        made = self.system.frames(count, first=self.next, start_ns=start, **arguments)
        self.next += count
        self.at_ns = made[-1].arrival_ns
        return made

    def open(self, width=1280, height=720, framerate=30.0, first=None, drain=True):
        """Open the camera. `first`: the frames that wait at the open (default: two; the source drops the first).
        `drain`: read the frame that waits after the open into `self.first`."""
        self.system.push(self.camera, *(self.frames(2) if first is None else first))
        mode = self.source.open(CaptureRequest(self.camera_id, width, height, framerate))
        self.system.wait_taken(self.camera)
        self.first = self.source.read_frame(1.0) if drain else None
        return mode

    def take(self, buffers) -> list:
        """Give the frames one at a time, and read each."""
        out = []
        for buffer in buffers:
            self.system.push(self.camera, buffer)
            frame = self.source.read_frame(5.0)
            assert frame is not None, f"no frame for the sequence {buffer.sequence}"
            out.append(frame)
        return out

    def calls(self, only=()) -> list[str]:
        return self.system.names(self.camera, only)

    def plain(self, count: int, stamp_offset_ns: int = -5 * MS, flags: int | None = None) -> list[FakeBuffer]:
        """Frames with no metadata, with a buffer time `stamp_offset_ns` from the arrival."""
        out = []
        for _ in range(count):
            arrival = self.at_ns = max(self.system.now_ns, self.at_ns) + 33 * MS
            out.append(FakeBuffer(JPEG % self.next, self.next, arrival, stamp_ns=arrival + stamp_offset_ns,
                                  **({} if flags is None else {"flags": flags})))
            self.next += 1
        return out


@pytest.fixture
def rig(monkeypatch):
    made = []

    def make(camera=None, *others, **arguments) -> Rig:
        made.append(Rig(monkeypatch, camera, *others, **arguments))
        return made[-1]
    yield make
    for one in made:
        one.system.release_hang.set()
        if not one.source._hung:
            one.source.close()


def no_meta(**arguments) -> FakeCamera:
    return FakeCamera(0, has_meta=False, **arguments).with_controls()


def test_the_source_has_each_member_of_the_interface():
    assert missing_members(V4L2Source) == []
    assert (V4L2Source.name, V4L2Source.searches, V4L2Source.takes_focus_gain, V4L2Source.counts_delivered_frames) == (
        "v4l2_native", True, True, True)


# ----- open -----

def test_t_unx_10_the_open_steps_in_order(rig):
    r = rig()
    mode = r.open()
    assert (mode.width, mode.height, mode.fps_num, mode.fps_den, mode.format, mode.device_path) == (
        1280, 720, 30, 1, "MJPG", "/dev/video0")
    calls = r.system.calls
    start = len(calls) - calls[::-1].index("video0:open") - 1  # the open of step 2, after the detection of step 1
    end = calls.index("video0:STREAMON")
    steps = [call for call in calls[start:end + 1] if call.split(":")[1].split("(")[0] in OPEN_CALLS]
    assert steps == (["video0:open", "video0:REQBUFS(0)", "video0:S_FMT", "video0:G_FMT", "video0:S_PARM", "video0:G_PARM",
                      "video1:open", "video1:S_FMT", "video1:REQBUFS(8)"] + ["video1:QUERYBUF", "video1:mmap"] * 8
                     + ["video1:QBUF"] * 8 + ["video1:STREAMON", "video0:S_PRIORITY", "video0:G_FMT", "video0:G_PARM",
                                                                "video0:REQBUFS(8)"]
                     + ["video0:QUERYBUF", "video0:mmap"] * 8 + ["video0:QBUF"] * 8 + ["video0:STREAMON"])
    assert set(r.system.open_flags) == {detect.OPEN_FLAGS}
    r.source.set_controls({"exposure": ControlSetting(auto=False, value=-7)})
    names = r.calls()
    assert names.index("G_EXT_CTRLS") < names.index("S_EXT_CTRLS")  # the controls are read before any set


@pytest.mark.parametrize("grant, framerate, opens", [
    (dict(grant_size=(640, 480)), 30.0, False),
    (dict(grant_interval=(1, 15)), 30.0, False),
    (dict(grant_interval=(1001, 30000)), 29.97, True),
    (dict(grant_interval=(1, 30)), 29.97, False),
])
def test_t_unx_11_the_read_back_of_the_mode(rig, grant, framerate, opens):
    formats = [(MJPG, [(1280, 720, [(1, 30), (1001, 30000)]), (640, 480, DISCRETE_30_60)])]
    r = rig(FakeCamera(0, formats=formats, **grant))
    if opens:
        r.open(framerate=framerate)
    else:
        r.system.push(r.camera, *r.frames(2))
        with pytest.raises(CaptureFailure) as raised:
            r.source.open(CaptureRequest(r.camera_id, 1280, 720, framerate))
        assert (raised.value.code, raised.value.stage) == ("no-mode", "set mode")
        assert r.system.handles == {} and r.calls()[-1] == "close"  # the close ran
    data = r.source.diagnostics()
    size = grant.get("grant_size", (1280, 720))
    assert (data["granted_w"], data["granted_h"], data["granted_fourcc"]) == (*size, "MJPG")
    assert (data["requested_w"], data["requested_h"], data["requested_fourcc"]) == (1280, 720, "MJPG")
    if "grant_interval" in grant:
        assert (data["granted_fps_num"], data["granted_fps_den"]) == grant["grant_interval"][::-1]
        assert (data["fail_code"], data["call"]) == ((None, None) if opens else ("no-mode", "s-parm"))


@pytest.mark.parametrize("call, name, sent", [("REQBUFS", "reqbufs", False), ("S_FMT", "s-fmt", True)])
def test_t_unx_13_in_use_by_another_program(rig, call, name, sent):
    r = rig()
    r.system.fail(call, errno.EBUSY, r.camera)
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert (raised.value.code, raised.value.reason) == ("camera-in-use", "in use by another program")
    data = r.source.diagnostics()
    assert (data["busy_call"], data["call"], data["native_code"], data["native_domain"]) == (name, name, errno.EBUSY, "errno")
    assert ("S_FMT" in r.calls()) is sent and r.system.handles == {}


@pytest.mark.parametrize("number, code", [(errno.EIO, "usb-bandwidth"), (errno.ENOSPC, "usb-bandwidth"),
                                          (errno.ENOMEM, "usb-bandwidth"), (errno.EFBIG, "usb-bandwidth"),
                                          (errno.EINVAL, "open-failed")])
def test_t_unx_14_a_refused_start_of_the_stream(rig, number, code):
    r = rig()
    r.system.fail("STREAMON", number, r.camera)
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert (raised.value.code, raised.value.stage) == (code, "start stream")
    assert (errno.errorcode[number] in raised.value.reason) and r.system.handles == {}
    # 4.3.10: no USB bandwidth tries at the close of an open whose stream did not start
    assert r.calls(only=("STREAMON", "STREAMOFF")) == ["STREAMON"]
    assert r.system.names(only=("video1:munmap",)) == ["video1:munmap"] * 8  # the metadata node was closed too


def test_no_access_and_not_found(rig):
    r = rig(FakeCamera(0, open_errno=errno.EACCES))
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert (raised.value.code, raised.value.stage, r.source.diagnostics()["access"]) == ("no-access", "open", "none")
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest("0000", 1280, 720, 30.0))
    assert (raised.value.code, raised.value.reason) == ("not-found", "camera not found")


def test_no_first_frame(rig, monkeypatch):
    monkeypatch.setattr(source, "FIRST_FRAME_TIMEOUT_S", 0.2)
    r = rig()
    r.system.push(r.camera, *r.frames(1))  # only the buffer that the source drops
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert raised.value.code == "first-frame-timeout" and r.system.handles == {}
    assert r.source.diagnostics()["first_frames_dropped"] == 1


# ----- frames -----

def test_t_unx_15_sequence_gaps_and_damaged_frames(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    buffers = r.plain(300)
    del buffers[3]  # the sequence that the driver did not deliver
    buffers[100].flags |= abi.BUF_FLAG_ERROR
    buffers[200].data = b""
    frames = r.take(buffers)
    assert [frame.source_frame_number for frame in frames] == list(range(1, 300))
    assert [index for index, frame in enumerate(frames) if frame.discontinuity] == [3]
    assert [index for index, frame in enumerate(frames) if frame.driver_error] == [100, 200]
    assert frames[5].payload == buffers[5].data and frames[5].delivered_len == len(buffers[5].data)
    assert (frames[5].format, frames[200].payload, frames[200].delivered_len) == ("MJPG", b"", 0)
    data = r.source.diagnostics()
    assert (data["sequence_gaps"], data["sequence_lost"], data["discontinuity_flags"]) == (1, 1, 1)
    assert (data["error_flag_frames"], data["zero_bytes"], data["frames"], data["sequence_available"]) == (1, 1, 300, True)
    assert all(row[4] > 0 for row in data["frame_log"])  # the last 64 frames have no error flag
    assert data["long_intervals"] == data["long_intervals_with_seq_gap"] == 1  # the gap of the lost frame


def test_t_unx_16_the_buffer_time_of_the_driver(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    assert r.first.sample_ns != NO_SAMPLE_NS
    good = r.take(r.plain(5))
    assert all(frame.sample_ns == frame.arrival_ns - 5 * MS for frame in good)
    assert good[0].sample_ns % 1000 == 0  # tv_sec x 10^9 + tv_usec x 1000
    late = r.take(r.plain(1, stamp_offset_ns=1 * MS) + r.plain(3))
    assert all(frame.sample_ns == NO_SAMPLE_NS for frame in late)  # for the rest of the open
    r.take(r.plain(1, stamp_offset_ns=1 * MS))
    data = r.source.diagnostics()
    assert (data["later_than_arrival"], data["sample_time_kept"], data["clock"]) == (2, False, "monotonic")
    assert (data["tstamp_src"], data["ts_conversion"], data["ts_kind"], data["ts_kind_reason"]) == (
        "soe", "timeval-to-ns", "driver", "no-meta-node")
    assert data["sample_minus_arrival_p50_ms"] == -5.0 and data["sample_minus_arrival_p95_ms"] == 1.0


def test_t_unx_16_a_buffer_time_too_long_before_the_arrival(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    inside = r.take(r.plain(1, stamp_offset_ns=-400 * MS))  # 200 ms and the 8 buffers of 33 ms each: 466 ms
    assert inside[0].sample_ns == inside[0].arrival_ns - 400 * MS
    early = r.take(r.plain(1, stamp_offset_ns=-500 * MS) + r.plain(1))
    assert [frame.sample_ns for frame in early] == [NO_SAMPLE_NS] * 2
    assert r.source.diagnostics()["clock"] == "monotonic"


def test_t_unx_16_a_realtime_clock_and_an_unknown_clock(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    offset = time.time_ns() - (r.system.now_ns + 33 * MS)
    frames = r.take(r.plain(1, stamp_offset_ns=offset))
    assert frames[0].sample_ns == NO_SAMPLE_NS and r.source.diagnostics()["clock"] == "realtime"
    r.source.close()
    r2 = rig(no_meta())
    r2.open(first=r2.plain(2, flags=0))  # the time stamp type `UNKNOWN`
    assert (r2.source.diagnostics()["clock"], r2.source.diagnostics()["tstamp_src"]) == ("unknown", "eof")


def test_t_unx_17_the_newest_frame_wins(rig):
    r = rig(no_meta())
    r.open(first=r.plain(6), drain=False)  # the first buffer is dropped; the frames 0 to 4 wait
    frame = r.source.read_frame(1.0)
    assert (frame.source_frame_number, r.source.replaced_count) == (4, 4)
    assert r.source.read_frame(0.01) is None


@pytest.mark.parametrize("case", ["dqbuf-enodev", "qbuf-enodev", "eio-node-gone", "poll-node-gone", "eio-three-times"])
def test_t_unx_19_a_removed_camera(rig, case):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    r.source.set_controls({"gain": ControlSetting(auto=False, value=90)})  # a change that a restore sets back
    if case == "dqbuf-enodev":
        r.system.fail("DQBUF", errno.ENODEV, r.camera)
    elif case == "qbuf-enodev":
        r.system.fail("QBUF", errno.ENODEV, r.camera)
    elif case == "eio-node-gone":
        r.system.fail("DQBUF", errno.EIO, r.camera)
        del r.system.files["/sys/class/video4linux/video0/index"], r.system.files["/sys/class/video4linux/video0/name"]
        del r.system.links["/sys/class/video4linux/video0/device"]
    elif case == "poll-node-gone":
        r.system.remove(r.camera)
    else:
        r.system.fail("DQBUF", errno.EIO, r.camera, times=3)
    r.system.push(r.camera, *r.plain(1))
    with pytest.raises(CaptureFailure) as raised:
        for _ in range(3):
            r.source.read_frame(2.0)
    failure = raised.value
    if case == "eio-three-times":
        assert (failure.code, failure.stage, failure.reason) == ("stream-error", "streaming", "stream error (EIO)")
    else:
        assert (failure.code, failure.stage, failure.reason) == ("device-removed", "streaming", "device removed")
    names = r.calls()
    before = len(names)
    r.source.close()
    after = r.calls()[before:]
    assert r.system.handles == {}
    # no restore after a removal (4.7); a stream error is no wedge, so the restore runs
    assert ("S_EXT_CTRLS" in after) == (case == "eio-three-times")
    assert r.camera.controls[AUTOGAIN].value == (1 if case == "eio-three-times" else 0)  # auto gain, as before


def test_two_eio_and_then_a_frame_is_no_failure(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    r.system.fail("DQBUF", errno.EIO, r.camera, times=2)
    assert len(r.take(r.plain(3))) == 3


def test_t_unx_20_an_interrupted_call_is_tried_again(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    for buffer in r.plain(10):
        r.system.fail("DQBUF", 0, r.camera, error=InterruptedError)
        r.take([buffer])
    assert r.source.diagnostics()["frames"] == 11 and r.source.diagnostics()["fail_code"] is None


def test_t_unx_130_the_first_buffer_of_each_start_is_dropped(rig):
    r = rig(no_meta())
    first = r.plain(1, stamp_offset_ns=-900 * MS)  # its buffer time is wrong, and it has the error flag
    first[0].flags |= abi.BUF_FLAG_ERROR
    r.next = 7  # the next buffer does not follow the first by one
    r.open(first=first + r.plain(1))
    frame = r.first
    assert (frame.source_frame_number, frame.discontinuity, frame.driver_error) == (0, False, False)
    assert frame.sample_ns != NO_SAMPLE_NS and frame.payload == JPEG % 7
    data = r.source.diagnostics()
    assert (data["first_frames_dropped"], data["sequence_gaps"], data["error_flag_frames"], data["frames"]) == (1, 0, 0, 1)
    assert len(data["frame_log"]) == 1 and data["later_than_arrival"] == 0
    r.source.close()
    r.next = 0
    r.open(first=r.plain(2))
    assert r.first.source_frame_number == 0 and r.source.diagnostics()["first_frames_dropped"] == 1


def test_a_stream_that_the_driver_started_again(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    r.take(r.plain(3))
    r.next = 0  # after a resume, the driver counts from 0 again
    again = r.plain(1, stamp_offset_ns=-900 * MS) + r.plain(2)
    r.system.push(r.camera, again[0])
    r.system.wait_taken(r.camera)
    assert r.source.read_frame(0.05) is None  # the first buffer of the new start is dropped
    frames = r.take(again[1:])
    assert [frame.discontinuity for frame in frames] == [False, False]
    assert all(frame.sample_ns != NO_SAMPLE_NS for frame in frames)
    data = r.source.diagnostics()
    assert (data["first_frames_dropped"], data["sequence_gaps"], data["sample_time_kept"]) == (2, 0, True)


# ----- one image in several buffers (4.3.3 step 6) -----

def split_image(r, *cuts, **arguments) -> list[FakeBuffer]:
    """The next image of the camera in `len(cuts) + 1` buffers."""
    pieces = split(r.plain(1)[0], *cuts, **arguments)
    r.next += len(pieces) - 1
    r.at_ns = pieces[-1].arrival_ns
    return pieces


def give(r, buffers):
    """The one frame that the source makes of `buffers`; no second frame waits after it."""
    replaced = r.source.replaced_count
    r.system.push(r.camera, *buffers)
    r.system.wait_taken(r.camera)
    frame = r.source.read_frame(1.0)
    assert r.source.read_frame(0.05) is None and r.source.replaced_count == replaced
    return frame


def test_t_unx_149_a_split_image_is_one_frame(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    first, *pieces = three = split_image(r, 8, 10)
    frame = give(r, three)
    assert (frame.source_frame_number, frame.payload, frame.delivered_len) == (1, first.data, 8)
    assert (frame.arrival_ns, frame.sample_ns) == (first.arrival_ns, first.stamp_ns)  # the times of the first piece
    assert (frame.corrupt, frame.driver_error, frame.discontinuity) == (True, False, False)
    whole = r.take(r.plain(1))[0]
    assert (whole.source_frame_number, whole.corrupt, whole.discontinuity) == (2, False, False)
    five = split_image(r, 6, 8, 10, 12, flagged=(1, 3))
    assert give(r, five).source_frame_number == 3
    flagged = r.plain(1, flags=abi.BUF_FLAG_ERROR)
    assert r.take(flagged)[0].corrupt is True
    assert r.take(r.plain(1))[0].source_frame_number == 5
    data = r.source.diagnostics()
    assert (data["frames"], data["corrupt_images"], data["corrupt_pieces"]) == (6, 3, 6)
    assert (data["sequence_gaps"], data["discontinuity_flags"], data["error_flag_frames"]) == (0, 0, 4)
    assert data["long_intervals"] == 0
    rows = data["frame_log"]
    assert [(row[0], row[5]) for row in rows] == [
        (0, 3), (1, 1), (1, 0), (1, 2), (2, 3), (3, 1), (3, 0), (3, 0), (3, 0), (3, 2), (4, 3), (5, 3)]
    assert [row[1:5] for row in rows[1:4]] == [
        [piece.sequence, piece.stamp_ns // 1000 * 1000, piece.arrival_ns, len(piece.data) * (-1 if index == 1 else 1)]
        for index, piece in enumerate(three)]
    images = r.source.corrupt_images
    now = r.system.now_ns
    assert images.last_10_s(now)[1] == 3 and [flag for _, flag in images.last_10_s(now)[0]] == [True, True, True]


def test_t_unx_149_a_piece_makes_no_interval(rig):
    """The intervals of `frame_log` go from image to image: the time to the last piece is no interval, and the pieces do
    not hide a long one."""
    r = rig(no_meta())
    r.open(first=r.plain(2))
    give(r, split_image(r, 8, 10, step_ns=14 * MS))
    r.at_ns += 24 * MS  # the next image comes 85 ms after the start of the split one, and 57 ms after its last piece
    r.take(r.plain(1))
    assert r.source.diagnostics()["long_intervals"] == 1
    assert len(r.source._frame_log.differences) == 3


def test_t_unx_149_a_gap_at_a_piece_goes_to_the_next_frame(rig):
    r = rig(no_meta())
    r.open(first=r.plain(2))
    first, _, last = split_image(r, 8, 10)  # nodrop=0: the driver drops the middle piece
    assert give(r, [first, last]).discontinuity is False
    frames = r.take(r.plain(3))
    assert [frame.discontinuity for frame in frames] == [True, False, False]
    data = r.source.diagnostics()
    assert (data["sequence_gaps"], data["sequence_lost"], data["discontinuity_flags"]) == (1, 1, 1)
    first, _, last = split_image(r, 8, 10)
    give(r, [first, last])
    r.next = 0  # a resume: the gap of before it does not go to a frame after it
    first, *good = r.plain(3)
    r.system.push(r.camera, first)
    assert [frame.discontinuity for frame in r.take(good)] == [False, False]


@pytest.mark.parametrize("gap", [False, True])
@pytest.mark.parametrize("start", ["open", "resume"])
def test_t_unx_149_the_late_pieces_of_the_first_image(rig, start, gap):
    """The first image of a start in three buffers: the pieces come 1604 ms after the first one. `gap`: the driver
    dropped a fourth buffer between them, so the pieces have a gap in `sequence`. It counts nowhere."""
    r = rig(no_meta())
    if start == "resume":
        r.open(first=r.plain(2))
        give(r, split_image(r, 8, 10)[:1])  # an open image: the resume closes it
        r.next = 0
    pieces = split_image(r, 8, 10, 12, step_ns=802 * MS) if gap else split_image(r, 8, 10, step_ns=802 * MS)
    if gap:
        del pieces[2]
    buffers = [*pieces, *r.plain(1)]
    if start == "open":
        r.open(first=buffers)
        frame, number, dropped = r.first, 0, 3
    else:
        frame, number, dropped = give(r, buffers), 2, 4
    assert (frame.source_frame_number, frame.payload, frame.corrupt) == (number, buffers[-1].data, False)
    assert (frame.discontinuity, frame.driver_error) == (False, False) and frame.sample_ns != NO_SAMPLE_NS
    data = r.source.diagnostics()
    assert (data["first_frames_dropped"], data["sequence_gaps"], data["corrupt_pieces"]) == (dropped, 0, 0)
    assert data["corrupt_images"] == (start == "resume") and len(data["frame_log"]) == number + 1


def test_t_unx_149_a_camera_with_no_start_mark(rig, monkeypatch):
    monkeypatch.setattr(source, "FIRST_FRAME_TIMEOUT_S", 0.2)
    r = rig(no_meta())
    buffers = r.plain(10)
    for buffer in buffers:
        buffer.data = buffer.data[2:]
    r.system.push(r.camera, *buffers)
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert raised.value.code == "first-frame-timeout" and r.source.diagnostics()["first_frames_dropped"] == 10


def test_t_unx_149_the_time_stamps_of_the_camera_with_split_images(rig):
    """The metadata of the first piece gives the stamp of the image, and a piece takes no stamp of the next image."""
    r = rig()
    r.open()
    r.take(r.frames(60))
    made = r.frames(3)
    pieces = split(made[0], 8, 10)
    for later in made[1:]:
        later.sequence += 2
    frames = [give(r, pieces), *r.take(made[1:])]
    assert all(abs(frame.sample_ns - (frame.arrival_ns - 24 * MS + 100_000)) < 20_000 for frame in frames)


def test_t_unx_149_the_counts_of_the_stamps_have_no_piece(rig):
    """`pts_frames` and `pts_missing` count frames, also when each piece has metadata (4.3.9 item 2)."""
    r = rig()
    r.open()
    r.take(r.frames(60))

    def counts():
        data = r.source.diagnostics()
        return data["pts_frames"], data["pts_missing"], data["pts_out_of_window"]
    with_stamp, missing, outside = counts()
    for _ in range(20):
        whole = r.frames(1)[0]
        pieces = split(whole, 8, 10, metas=(whole.meta,) * 3)
        r.next, r.at_ns = r.next + 2, pieces[-1].arrival_ns
        frame = give(r, pieces)
        assert abs(frame.sample_ns - (frame.arrival_ns - 24 * MS + 100_000)) < 20_000
    assert counts() == (with_stamp + 20, missing, outside)
    # the first piece has only the block with the PTS of the frame before, so its frame has no stamp; the later pieces
    # have the PTS of the image, and they are no frames
    whole, = r.frames(1)
    first, = r.system.frames(1, first=whole.sequence, start_ns=whole.stamp_ns, one_block=True)
    assert give(r, split(whole, 8, 10, metas=(first.meta, whole.meta, whole.meta))).sample_ns == NO_SAMPLE_NS
    assert counts() == (with_stamp + 20, missing + 1, outside)
    # a piece still tells the last PTS: the next frame with the same PTS gets no stamp, which would be one frame early
    r.at_ns += 2 * MS
    later, = r.frames(1)
    later.sequence, later.meta, r.next = later.sequence + 2, whole.meta, r.next + 2
    assert r.take([later])[0].sample_ns == NO_SAMPLE_NS


# ----- the time stamp of the camera (4.3.9) -----

def test_t_unx_128_the_time_stamp_of_the_camera(rig):
    r = rig()
    r.open()
    frames = [r.first] + r.take(r.frames(60))
    ready = [index for index, frame in enumerate(frames) if frame.sample_ns != NO_SAMPLE_NS]
    assert ready and ready[0] >= 29 and ready == list(range(ready[0], len(frames)))  # none before the first fit
    data = r.source.diagnostics()
    assert (data["ts_kind"], data["ts_kind_reason"], data["tstamp_src"], data["ts_conversion"]) == (
        "camera", "fit", "camera-pts", "uvc-pts-scr-fit")
    assert data["meta_node"] is True and data["clock"] == "monotonic"
    for frame in frames[ready[0]:]:
        # the camera took the frame 24 ms before the video buffer arrived (the fake); the first block of the frame has
        # the PTS of the frame before, which is 33 ms earlier, and is not used. The line is late by the 0.1 ms between
        # the packet of the clock pair and the time at which the driver got it: the source cannot know that delay.
        assert abs(frame.sample_ns - (frame.arrival_ns - 24 * MS + 100_000)) < 20_000, frame.source_frame_number
    assert [frame.sample_source for frame in frames] == [None] * ready[0] + ["camera"] * (len(frames) - ready[0])  # T-UNX-139
    assert abs(data["camera_clock_hz"] / 48e6 - 1) < 100e-6
    early = r.frames(3, early_ns={r.next + 1: 600 * MS})  # the window is 200 ms and the 8 buffers of 33 ms each
    lost = r.frames(1)
    lost[0].meta = None
    after = r.take(early + lost + r.frames(2))
    assert [frame.sample_ns == NO_SAMPLE_NS for frame in after] == [False, True, False, True, False, False]
    data = r.source.diagnostics()
    assert (data["pts_out_of_window"], data["pts_missing"], data["sample_time_kept"]) == (1, 1, True)
    assert data["pts_frames"] == len(frames) - ready[0] + 4 and data["later_than_arrival"] == 0
    # the column `raw_ts_ns` of the log stays the buffer time of the driver
    assert all(row[2] == (row[3] - 4 * MS) // 1000 * 1000 for row in data["frame_log"])


def test_t_unx_168_a_camera_with_its_own_jpeg_form(rig):
    """No image has an end mark, and the first one has the error flag and a random clock pair. The others feed the clock
    model, because the camera has its own JPEG form (4.3.9 item 3). The flagged one does not."""
    r = rig()
    images = r.frames(62)
    for image in images:
        image.data = image.data[:-2]
    images[1].flags |= abi.BUF_FLAG_ERROR  # `images[0]` is the first buffer of the start: the source drops it
    images[1].meta_flags |= abi.BUF_FLAG_ERROR  # as the driver does for an image with the flag (4.3.9 item 2)
    images[1].meta = meta_block(images[1].stamp_ns + 100_000, 0, 1, (123_456_789, 0)) * 2
    r.open(first=images[:2])
    frames = [r.first] + r.take(images[2:])
    data = r.source.diagnostics()
    assert (data["ts_kind"], data["ts_kind_reason"], data["clock_pairs_rejected"]) == ("camera", "fit", 0)
    assert all(frame.corrupt for frame in frames) and frames[0].driver_error
    first = next(index for index, frame in enumerate(frames) if frame.sample_ns != NO_SAMPLE_NS)
    assert first == 32  # the first pair is that of image 1, and 31 periods of 33.3 ms are the first span of 1 s or more
    for frame in frames[first:]:
        assert abs(frame.sample_ns - (frame.arrival_ns - 24 * MS + 100_000)) < MS, frame.source_frame_number


def test_t_unx_128_the_wrap_of_the_camera_clock(rig):
    r = rig()
    r.open(first=r.frames(2, rate_hz=300e6))
    # the 32-bit counter of a clock of 300 MHz wraps each 14.3 s: the PTS and the SCR of some frames are on the two
    # sides of the wrap
    frames = r.take(r.frames(600, rate_hz=300e6))
    stamped = [frame for frame in frames if frame.sample_ns != NO_SAMPLE_NS]
    assert len(stamped) > 560 and r.source.diagnostics()["ts_kind"] == "camera"
    assert all(abs(frame.sample_ns - (frame.arrival_ns - 24 * MS + 100_000)) < 20_000 for frame in stamped)
    assert r.source.diagnostics()["pts_out_of_window"] == 0


def test_t_unx_168_corrupt_images_do_not_move_the_time_of_the_good_ones(rig):
    """The hub: a packet with no UVC header gives a random PTS and SCR (4.3.9 item 2). Each kind of corrupt image, before
    the first fit and after it: no such pair comes to the clock model, and each good image keeps its right time."""
    r, rng = rig(), random.Random(7)
    r.open()
    good, corrupt, flagged = [], [], []
    for turn in range(90):
        image, = r.frames(1)
        kind = {1: "flag", 3: "piece", 5: "cut"}.get(turn % 7)
        wrong = meta_block(image.stamp_ns + 100_000, 0, rng.getrandbits(32), (rng.getrandbits(32), 0)) * 2
        if kind == "piece":  # the first piece has the metadata of the image, the second one is a packet with no header
            pieces = split(image, 8, 10, metas=(image.meta, wrong, image.meta), flagged=(1,) if turn % 2 else ())
            r.next, r.at_ns = r.next + 2, pieces[-1].arrival_ns
            corrupt.append(give(r, pieces))
        elif kind is None:
            good += r.take([image])
        else:
            image.meta = wrong
            if kind == "flag":
                image.flags |= abi.BUF_FLAG_ERROR
            else:  # no error flag: only the marks tell it
                image.data = image.data[:-2]
            corrupt += r.take([image])
            flagged += corrupt[-1:] if kind == "flag" else []
    data = r.source.diagnostics()
    assert (data["ts_kind"], data["ts_kind_reason"], data["clock_pairs_rejected"]) == ("camera", "fit", 0)
    assert all(frame.corrupt for frame in corrupt) and not any(frame.corrupt for frame in good)
    first = next(index for index, frame in enumerate(good) if frame.sample_ns != NO_SAMPLE_NS)
    assert first <= 30 and len(good) - first >= 20
    for frame in good[first:]:
        assert abs(frame.sample_ns - (frame.arrival_ns - 24 * MS + 100_000)) < MS, frame.source_frame_number
    assert flagged and all(frame.sample_ns == NO_SAMPLE_NS for frame in flagged)


@pytest.mark.parametrize("case, reason", [("no-node", "no-meta-node"), ("busy", "meta-setup-failed"),
                                          ("no-pts", "no-pts"), ("one-block", "pts-one-block"),
                                          ("milliseconds", "pts-scale"),
                                          ("milliseconds-near", "pts-scale")])
def test_t_unx_129_the_kind_driver(rig, caplog, case, reason):
    r = rig(no_meta() if case == "no-node" else None)
    if case == "busy":
        r.system.fail("S_FMT", errno.EBUSY, r.camera, meta=True)
    arguments = {"no-pts": dict(scr=False), "one-block": dict(one_block=True), "milliseconds": dict(rate_hz=30e6, pts_scale=1000 / 30e6),
                 # the SCR is 0.4 s before its wrap at the first fit, so the small PTS in milliseconds is near it
                 "milliseconds-near": dict(rate_hz=30e6, pts_scale=1000 / 30e6,
                                           clock_offset_ns=round((2 ** 32 / 30e6 - 1.5) * 1e9))}.get(case, {})
    made = r.frames(70, **arguments)
    r.open(first=made[:2])
    frames = [r.first] + r.take(made[2:])
    data = r.source.diagnostics()
    assert (data["ts_kind"], data["ts_kind_reason"]) == ("driver", reason)
    assert (data["pts_frames"], data["camera_clock_hz"], data["tstamp_src"]) == (0, None, "soe")
    buffer_ns = lambda frame: (frame.arrival_ns - 4 * MS) // 1000 * 1000  # noqa: E731 - the buffer time of the fake
    assert all(frame.sample_ns in (NO_SAMPLE_NS, buffer_ns(frame)) for frame in frames)
    assert frames[-1].sample_ns == buffer_ns(frames[-1])
    assert [frame.sample_source for frame in frames] == [
        None if frame.sample_ns == NO_SAMPLE_NS else "driver" for frame in frames]  # T-UNX-139: None before the decision
    if case == "busy":
        assert data["meta_node"] is False and list(r.system.handles.values()) == [r.system.node(r.camera)]
    assert [line for line in caplog.messages if "time" in line] == ([
        f"Camera {r.camera_id} does not give its own image times. SkellyCam uses the times of the computer. You do not "
        "need to do anything. (in use by another program)"] if case == "busy" else [])
    if case in ("no-node", "busy"):
        assert all(frame.sample_ns != NO_SAMPLE_NS for frame in frames)  # the kind is known from the open


# ----- controls -----

def test_t_unx_21_the_exposure(rig):
    r = rig()
    r.open()
    assert r.source.exposure_range() == (-12, -2, 1)
    states = [r.source.set_controls({"exposure": ControlSetting(auto=False, value=value)}) for value in (-7, -12, -5)]
    assert r.system.sets == [[(MENU, 1), (EXPOSURE, 78)], [(MENU, 1), (EXPOSURE, 3)], [(MENU, 1), (EXPOSURE, 313)]]
    assert [state["exposure"] for state in states] == [ControlValue(True, False, value) for value in (-7, -12, -5)]
    data = r.source.diagnostics()
    assert (data["exposure_native_at_m7"], data["exposure_unit"], data["exposure_value"], data["control_path"]) == (
        78, "100us", 313, "v4l2")
    assert [data[f"exposure_{key}"] for key in ("min", "max", "step", "default", "auto_supported", "native_id")] == [
        3, 2047, 1, 250, True, EXPOSURE]
    assert (data["exposure_before"], data["exposure_before_auto"]) == (-5, True)  # 250 x 100 us is 2^-5.3 s
    assert r.source.control_ranges() == {"exposure": (-12, -2, 1, -5, True), "gain": (0, 255, 1, 0, True)}


def test_t_unx_22_an_absolute_value_alone_in_an_auto_mode(rig):
    r = rig()
    r.open()
    with pytest.raises(CaptureFailure) as raised:
        r.source._set(r.source._video, "exposure", [(EXPOSURE, 100)])  # the source never sends this
    assert (raised.value.code, raised.value.stage, raised.value.reason) == ("control-failed", "set controls",
                                                                           "exposure: EACCES")
    assert (r.camera.controls[EXPOSURE].value, r.camera.controls[MENU].value) == (250, 3)
    assert r.source.diagnostics()["fail_code"] is None


def test_t_unx_23_the_restore_at_the_close_sets_the_auto_mode_again(rig):
    r = rig()
    r.open()
    for value in (-9, -8, -7):  # the values of a search
        r.source.set_controls({"exposure": ControlSetting(auto=False, value=value)})
    assert all(pairs[0] == (MENU, 1) and len(pairs) == 2 for pairs in r.system.sets)  # the menu MANUAL first, each time
    r.source.close()
    assert r.system.sets[3:] == [[(MENU, 3)]]
    assert r.camera.controls[MENU].value == 3
    data = r.source.diagnostics()
    assert (data["restore_ok"], data["restore_failed"]) == (True, 0)


def test_t_unx_24_gain_and_focus(rig):
    r = rig(FakeCamera(0).with_controls(focus=True))
    r.open()
    state = r.source.set_controls({"gain": ControlSetting(auto=False, value=None)})  # the auto gain off, no value
    assert r.system.sets == [[(AUTOGAIN, 0)]] and state["gain"] == ControlValue(True, False, 64)
    state = r.source.set_controls({"gain": ControlSetting(auto=False, value=100),
                                   "focus": ControlSetting(auto=False, value=120)})
    assert r.system.sets[1:] == [[(AUTOGAIN, 0), (GAIN, 100)], [(FOCUS_AUTO, 0)], [(FOCUS, 120)]]  # focus: two calls
    assert (state["gain"], state["focus"]) == (ControlValue(True, False, 100), ControlValue(True, False, 120))
    assert state["exposure"] == ControlValue(True, True, -5)  # the exposure is still in the auto mode of the camera
    assert set(state) == {"exposure", "gain", "focus"}
    data = r.source.diagnostics()
    assert (data["focus_min"], data["focus_max"], data["focus_step"], data["focus_auto_supported"]) == (0, 250, 5, True)
    assert all(data[f"{name}_{key}"] is None for name in ("white_balance", "power_line") for key in ("present", "value"))
    r.source.close()  # the order of the restore: focus, gain; each gets its auto control again
    assert r.system.sets[4:] == [[(FOCUS_AUTO, 1)], [(AUTOGAIN, 1)]]


# ----- the two calls of a focus set (A-17) -----

def focus_state(r):
    return r.camera.controls[FOCUS_AUTO].value, r.camera.controls[FOCUS].value


def test_t_unx_153_the_fake_sends_the_controls_as_the_driver_does():
    """The table of K26 and the measurement on the C922: one call with auto focus off and a value gives `EACCES`, and auto
    focus stays on. The exposure menu goes before its value, so one call passes. The menu item 2 is not manual."""
    camera = FakeCamera(0, menu_items=(1, 2, 3)).with_controls(focus=True)
    system = FakeV4L2System(camera)
    other = OtherProgram(system, camera)

    def one_call(*pairs):
        items = (other.v.v4l2_ext_control * len(pairs))()
        for item, (ident, number) in zip(items, pairs):
            item.id, item.u.value = ident, number
        block = other.v.v4l2_ext_controls(which=0, count=len(pairs), controls=ctypes.addressof(items))
        return other.call("S_EXT_CTRLS", block), block.error_idx
    values = lambda *ids: tuple(camera.controls[ident].value for ident in ids)  # noqa: E731
    assert one_call((FOCUS, 90)) == (errno.EACCES, 0)
    assert one_call((FOCUS_AUTO, 0), (FOCUS, 90)) == (errno.EACCES, 1) and values(FOCUS_AUTO, FOCUS) == (1, 30)
    assert [one_call((FOCUS_AUTO, 0))[0], one_call((FOCUS, 90))[0]] == [0, 0] and values(FOCUS_AUTO, FOCUS) == (0, 90)
    assert one_call((FOCUS_AUTO, 0), (FOCUS, 60))[0] == 0 and values(FOCUS_AUTO, FOCUS) == (0, 60)
    assert one_call((EXPOSURE, 100), (MENU, 1))[0] == 0 and values(MENU, EXPOSURE) == (1, 100)
    assert one_call((MENU, 2), (EXPOSURE, 200)) == (errno.EACCES, 1) and values(MENU, EXPOSURE) == (1, 100)
    # the camera takes the menu, and refuses the focus value: the menu stays set
    assert one_call((FOCUS_AUTO, 1))[0] == 0
    assert one_call((FOCUS, 90), (FOCUS_AUTO, 0), (MENU, 3)) == (errno.EACCES, 0)
    assert values(MENU, FOCUS_AUTO, FOCUS) == (3, 1, 60)


@pytest.mark.parametrize("auto, fails, after, reason", [
    (1, 1, (1, 30), "focus: EACCES"),  # the mode is as before the set
    (0, 1, (0, 30), "focus: EACCES"),  # auto focus was off: no third call
    (1, 2, (0, 30), "focus: EACCES; auto focus is off now"),  # the mode did not go back
    (None, 1, (0, 30), "focus: EACCES; auto focus is off now")])  # its value of before is not known
def test_t_unx_153_a_focus_value_that_fails_leaves_auto_focus_as_before(rig, auto, fails, after, reason):
    r = rig(FakeCamera(0).with_controls(focus=True))
    r.open()
    if auto == 0:
        r.source.set_controls({"focus": ControlSetting(auto=False, value=None)})
    if auto is None:
        r.system.unreadable.add(FOCUS_AUTO)
    r.system.sets.clear()
    r.system.fail("S_EXT_CTRLS", errno.EACCES, r.camera, skip=1, times=fails)
    with pytest.raises(CaptureFailure) as raised:
        r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})
    assert (raised.value.code, raised.value.reason, raised.value.hung) == ("control-failed", reason, False)
    assert focus_state(r) == after
    # the fake keeps only the sets that it takes: the mode off, and the mode back
    assert r.system.sets == [[(FOCUS_AUTO, 0)]] + ([[(FOCUS_AUTO, 1)]] if after[0] else [])
    r.system.unreadable.clear()
    assert r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})["focus"] == ControlValue(True, False, 120)


def test_t_unx_153_a_failed_first_call_sends_nothing_more(rig):
    """Auto focus did not go off, so nothing must go back."""
    r = rig(FakeCamera(0).with_controls(focus=True))
    r.open()
    at = len(r.system.calls)
    r.system.fail("S_EXT_CTRLS", errno.EACCES, r.camera)
    with pytest.raises(CaptureFailure) as raised:
        r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})
    assert (raised.value.reason, focus_state(r)) == ("focus: EACCES", (1, 30))
    assert sum(call == "video0:S_EXT_CTRLS" for call in r.system.calls[at:]) == 1


def test_t_unx_153_an_unplug_between_the_two_calls_sends_no_third(rig):
    r = rig(FakeCamera(0).with_controls(focus=True))
    r.open()
    r.system.fail("S_EXT_CTRLS", errno.ENODEV, r.camera, skip=1)
    with pytest.raises(CaptureFailure) as raised:
        r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})
    assert "ENODEV" in raised.value.reason and "auto focus" not in raised.value.reason
    assert r.system.sets == [[(FOCUS_AUTO, 0)]]


@pytest.mark.parametrize("hangs", ["the value", "the way back", "the limit ends before the way back"])
def test_t_unx_153_a_hang_after_the_first_call_is_a_hang_of_the_set(rig, monkeypatch, hangs):
    """The calls have the limit of one bounded call together, and no call follows the hang."""
    r = rig(FakeCamera(0).with_controls(focus=True))
    r.open()
    monkeypatch.setattr(source, "LIMIT_S", 0.3)
    real, calls = FakeV4L2System._s_ext_ctrls, []

    def then_hang(self, node, handle, controls):
        calls.append(1)
        if hangs == "the value":
            self.hang("S_EXT_CTRLS", r.camera)
        elif len(calls) == 2:  # the value fails
            if hangs == "the way back":
                self.hang("S_EXT_CTRLS", r.camera)
            else:
                source._worker.deadline = 0.0
            raise OSError(errno.EACCES, "the camera refuses the value")
        real(self, node, handle, controls)
    monkeypatch.setattr(FakeV4L2System, "_s_ext_ctrls", then_hang)
    at, t0 = len(r.system.calls), time.monotonic()
    with pytest.raises(CaptureFailure) as raised:
        r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})
    assert raised.value.hung and raised.value.code == "hung" and time.monotonic() - t0 < 1.3
    assert r.system.sets == [[(FOCUS_AUTO, 0)]]
    assert sum(call == "video0:S_EXT_CTRLS" for call in r.system.calls[at:]) == (3 if hangs == "the way back" else 2)


def states_at_each_step(monkeypatch, r, action) -> list:
    """`action`, with a copy of (the restore record, the controls of the camera) at each step: before and after each set
    of the camera, and after each write of the record. A kill at that step leaves this state."""
    copies = []

    def copy():
        copies.append((json.loads(json.dumps(r.store)), {ident: (one.value, one.flags)
                                                         for ident, one in r.camera.controls.items()}))
    real, write = FakeV4L2System._s_ext_ctrls, r.keeper.set_restore_record

    def sets(self, node, handle, controls):
        copy()
        try:
            real(self, node, handle, controls)
        finally:
            copy()
    with monkeypatch.context() as patch:
        patch.setattr(FakeV4L2System, "_s_ext_ctrls", sets)
        patch.setattr(r.keeper, "set_restore_record", lambda record: (write(record), copy()))
        action()
        copy()
    return copies


def kept_rig(rig, monkeypatch, camera, record=None):
    """A rig whose restore record stays, as the file of 4.7.1 does."""
    r = rig(camera)
    r.store = {"record": record or {}}
    r.keeper = SimpleNamespace(restore_record=lambda: r.store["record"],
                               set_restore_record=lambda new: r.store.update(record=new))
    monkeypatch.setitem(capture_source.RESTORE_RECORDS, r.camera_id, r.keeper)
    return r


@pytest.mark.parametrize("earlier", ["auto on", "manual 50, then auto on by the app"])
@pytest.mark.parametrize("case", ["passes", "the value fails", "the way back fails", "the auto mode is not readable",
                                  "auto focus moves the lens", "the restore"])
def test_t_unx_153_a_kill_at_each_step_of_a_focus_set(rig, monkeypatch, case, earlier):
    """The camera process is killed at a step of the set. The next open finds its own state in the record, so its close
    gives the focus of before the first open back."""
    camera = FakeCamera(0).with_controls(focus=True)
    if earlier != "auto on":
        camera.controls[FOCUS_AUTO].value, camera.controls[FOCUS].value, camera.controls[FOCUS].flags = 0, 50, 0
    r = kept_rig(rig, monkeypatch, camera)
    r.open()
    if earlier != "auto on":
        r.source.set_controls({"focus": ControlSetting(auto=True, value=None)})
        camera.controls[FOCUS].value = 90  # auto focus at work
    fails = {"the value fails": 1, "the way back fails": 2, "the auto mode is not readable": 1}.get(case, 0)
    if fails:
        r.system.fail("S_EXT_CTRLS", errno.EIO, r.camera, skip=1, times=fails)
    if case == "the auto mode is not readable":
        r.system.unreadable.add(FOCUS_AUTO)
    if case == "auto focus moves the lens":  # after the read of the source, and before auto focus is off
        changed = r.source._restore.changed
        monkeypatch.setattr(r.source._restore, "changed", lambda changes: (
            changed(changes), setattr(camera.controls[FOCUS], "value", 200) if camera.controls[FOCUS_AUTO].value else None))

    def action():
        if case == "the restore":
            r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})
            r.source.close()
            return
        try:
            r.source.set_controls({"focus": ControlSetting(auto=False, value=120)})
        except CaptureFailure:
            assert fails
    copies = states_at_each_step(monkeypatch, r, action)
    if case == "auto focus moves the lens":  # one short time stays: auto focus is off, and its value is not read yet
        copies = [copy for number, copy in enumerate(copies)
                  if not (copy[1][FOCUS_AUTO][0] == 0 and copy[1][FOCUS][0] == 200
                          and copy[0]["record"]["set"].get("focus") != [False, 200])]
        assert any((controls[FOCUS_AUTO][0], controls[FOCUS][0]) == (0, 200) for _, controls in copies)
    assert len(copies) >= 4 and any(controls[FOCUS_AUTO][0] == 0 for _, controls in copies)
    if case != "the restore":
        r.source.close()
    for number, (store, controls) in enumerate(copies):
        assert store["record"] == {} or valid_record(store["record"]), (number, store)
        after = FakeCamera(0).with_controls(focus=True)
        for ident, (now, flags) in controls.items():
            after.controls[ident].value, after.controls[ident].flags = now, flags
        again = kept_rig(rig, monkeypatch, after, store["record"])
        again.open()
        again.source.close()
        auto, focus = focus_state(again)
        assert (auto, focus if not auto else None) == ((1, None) if earlier == "auto on" else (0, 50)), (number, store, controls)
        assert again.source.diagnostics()["restore_ok"] in (True, None) and again.store["record"] == {}, (number, store)


def test_t_unx_136_a_kill_between_the_two_calls_of_the_exposure_restore(rig, monkeypatch):
    """SHUTTER_PRIORITY before the open. After a kill between the two calls, the next open takes the value of before from
    the record. The record has no menu item, so the camera stays in MANUAL (4.7)."""
    camera = FakeCamera(0, menu_items=(1, 2, 3)).with_controls()
    camera.controls[MENU].value, camera.controls[EXPOSURE].value, camera.controls[EXPOSURE].flags = 2, 100, 0
    r = kept_rig(rig, monkeypatch, camera)
    r.open()
    r.source.set_controls({"exposure": ControlSetting(auto=False, value=-6)})
    copies = states_at_each_step(monkeypatch, r, r.source.close)
    between = [copy for copy in copies if copy[1][MENU][0] == 1 and copy[1][EXPOSURE][0] == 100]
    assert between
    for store, controls in between:
        after = FakeCamera(0, menu_items=(1, 2, 3)).with_controls()
        for ident, (now, flags) in controls.items():
            after.controls[ident].value, after.controls[ident].flags = now, flags
        again = kept_rig(rig, monkeypatch, after, store["record"])
        again.open()
        assert again.source._restore.names == {"exposure"}  # the record matched
        again.source.close()
        assert (after.controls[MENU].value, after.controls[EXPOSURE].value) == (1, 100)


@pytest.mark.parametrize("fails", [False, True])
def test_t_unx_153_the_restore_of_a_manual_focus(rig, fails):
    """Focus was manual before the open, and the app turned auto focus on. When the value fails at the restore, auto focus
    stays off, as before the open."""
    camera = FakeCamera(0).with_controls(focus=True)
    camera.controls[FOCUS_AUTO].value, camera.controls[FOCUS].value, camera.controls[FOCUS].flags = 0, 60, 0
    r = rig(camera)
    r.open()
    assert r.source.set_controls({"focus": ControlSetting(auto=True, value=None)})["focus"].auto
    camera.controls[FOCUS].value = 200  # auto focus at work
    if fails:
        r.system.fail("S_EXT_CTRLS", errno.EIO, r.camera, skip=1)
    r.source.close()
    data = r.source.diagnostics()
    assert (focus_state(r), data["restore_ok"], data["restore_failed"]) == (
        ((0, 200), False, 1) if fails else ((0, 60), True, 0))
    assert r.system.sets[1:] == [[(FOCUS_AUTO, 0)]] + ([] if fails else [[(FOCUS, 60)]]) and not r.system.handles


def test_t_unx_24_a_camera_with_no_focus_and_an_inactive_gain(rig):
    camera = FakeCamera(0).with_controls(autogain=False)
    camera.controls[GAIN].flags = abi.CTRL_FLAG_INACTIVE
    r = rig(camera)
    r.open()
    state = r.source.set_controls({})
    assert state["focus"] == ControlValue(False, False, None) and "focus" not in r.source.control_ranges()
    for name, text in (("focus", "no focus control"), ("gain", "gain: the control is inactive")):
        with pytest.raises(CaptureFailure) as raised:
            r.source.set_controls({name: ControlSetting(auto=False, value=10)})
        assert (raised.value.code, raised.value.reason) == ("control-failed", text)
    assert r.system.sets == [] and r.source.diagnostics()["fail_code"] is None


@pytest.mark.parametrize("listed, expected_sets, flag", [(1, [[(abi.CID_EXPOSURE_AUTO_PRIORITY, 0)]], True),
                                                         (0, [], None), (None, [], None)])
def test_t_unx_131_the_dynamic_frame_rate_is_off(rig, listed, expected_sets, flag):
    r = rig(FakeCamera(0).with_controls(dynamic_framerate=listed))
    r.open()
    assert r.system.sets == expected_sets and r.source.diagnostics()["dynamic_framerate_off"] is flag
    names = r.calls()
    if listed:
        # the "before" values of each control of the restore are read before the one set of the open
        log = r.system.control_log
        first_set = log.index(("set", (abi.CID_EXPOSURE_AUTO_PRIORITY,)))
        read = {ident for kind, ids in log[:first_set] if kind == "get" for ident in ids}
        assert {EXPOSURE, MENU, GAIN, AUTOGAIN} <= read
        assert "DQBUF" in names[:names.index("S_EXT_CTRLS")]  # after the first frame
    r.source.close()
    assert r.system.sets == expected_sets  # the close does not set it back


def test_t_unx_131_a_failed_set_does_not_fail_the_open(rig):
    r = rig(FakeCamera(0).with_controls(dynamic_framerate=1))
    r.system.fail("S_EXT_CTRLS", errno.EIO, r.camera)
    r.open()
    data = r.source.diagnostics()
    assert (data["dynamic_framerate_off"], data["fail_code"], data["failed_calls"]) == (False, None, 1)


def test_t_unx_131_a_failed_read_is_not_taken_as_off(rig, caplog):
    r = rig(FakeCamera(0).with_controls(dynamic_framerate=1))
    r.system.unreadable.add(abi.CID_EXPOSURE_AUTO_PRIORITY)
    r.open()
    assert r.system.sets == [] and r.source.diagnostics()["dynamic_framerate_off"] is False
    assert "exposure_dynamic_framerate" in caplog.text


@pytest.mark.parametrize("menu", [abi.EXPOSURE_MANUAL, abi.EXPOSURE_SHUTTER_PRIORITY])
def test_t_unx_136_the_restore_sets_the_exact_value_of_before(rig, menu):
    """4.7: the "before" value of the exposure is kept in the units of the camera. 100 is between two values of the
    log2 scale (78 and 156), and the menu item 2 is a manual mode too."""
    camera = FakeCamera(0, menu_items=(1, 2, 3)).with_controls()
    camera.controls[MENU].value, camera.controls[EXPOSURE].value, camera.controls[EXPOSURE].flags = menu, 100, 0
    r = rig(camera)
    r.open()
    assert r.source.set_controls({"exposure": ControlSetting(auto=False, value=-6)})["exposure"].value == -6
    assert (camera.controls[MENU].value, camera.controls[EXPOSURE].value) == (abi.EXPOSURE_MANUAL, 156)
    r.source.close()
    assert (camera.controls[MENU].value, camera.controls[EXPOSURE].value) == (menu, 100)
    assert r.source.diagnostics()["restore_ok"] is True
    # the driver takes a value only with the menu item 1 (A-17): the item 2 has its own call
    assert r.system.sets[1:] == [[(MENU, 1), (EXPOSURE, 100)]] + ([[(MENU, 2)]] if menu == 2 else [])


def test_t_unx_132_a_value_outside_the_range_and_a_stale_read_back(rig):
    r = rig()
    r.open()
    for value in (-5, 256):
        with pytest.raises(CaptureFailure) as raised:
            r.source.set_controls({"gain": ControlSetting(auto=False, value=value)})
        assert raised.value.code == "control-failed" and "outside the range 0 to 255" in raised.value.reason
    assert r.system.sets == [] and r.camera.controls[GAIN].value == 64
    r.camera.stale_reads[GAIN] = 1  # the next read after a set gives the old value one time
    r.system.calls.clear()
    state = r.source.set_controls({"gain": ControlSetting(auto=False, value=90)})
    assert state["gain"].value == 90 and r.system.calls.count("sleep(0.05)") == 1
    r.system.calls.clear()
    assert r.source.set_controls({"gain": ControlSetting(auto=False, value=91)})["gain"].value == 91
    assert "sleep(0.05)" not in r.system.calls  # a read-back that agrees needs no second read


def test_no_control_set_after_the_close(rig):
    r = rig()
    r.open()
    r.source.close()
    state = r.source.set_controls({"gain": ControlSetting(auto=False, value=10)})
    assert all(not value.present for value in state.values()) and r.system.sets == []


# ----- close -----

def test_t_unx_27_the_close_order(rig, monkeypatch):
    r = rig()
    r.open()
    r.source.set_controls({"exposure": ControlSetting(auto=False, value=-7), "gain": ControlSetting(auto=False, value=9)})
    at = len(r.system.calls)
    r.source.close()
    closing = [call for call in r.system.calls[at:] if "EXT_CTRL" not in call and "DQBUF" not in call
               and not call.endswith(":QBUF")]
    assert closing == (["video0:STREAMOFF"] + ["video0:munmap"] * 8 + ["video0:REQBUFS(0)", "video0:close",
                       "video1:STREAMOFF"] + ["video1:munmap"] * 8 + ["video1:REQBUFS(0)", "video1:close"])
    last_set = max(index for index, call in enumerate(r.system.calls) if call == "video0:S_EXT_CTRLS")
    assert last_set < r.system.calls.index("video0:STREAMOFF")  # the restore runs while the camera streams
    assert r.system.sets[2:] == [[(AUTOGAIN, 1)], [(MENU, 3)]]  # gain, then the exposure
    data = r.source.diagnostics()
    assert (data["restore_ok"], data["restore_failed"], data["usb_alt"], data["usb_alt_left"]) == (True, 0, 3, 0)
    assert data["t_close_ms"] >= 0 and r.system.handles == {}
    r.source.close()  # a second close does nothing


def test_t_unx_27_no_restore_with_the_setting_0_and_a_restore_that_fails(rig, monkeypatch):
    r = rig()
    r.open()
    r.source.set_controls({"gain": ControlSetting(auto=False, value=9)})
    monkeypatch.setenv("SKELLYCAM_RESTORE_CONTROLS", "0")
    r.source.close()
    assert len(r.system.sets) == 1 and r.system.handles == {}
    monkeypatch.delenv("SKELLYCAM_RESTORE_CONTROLS")
    r2 = rig()
    r2.open()
    r2.source.set_controls({"gain": ControlSetting(auto=False, value=9)})
    r2.system.fail("S_EXT_CTRLS", errno.EIO, r2.camera)
    r2.source.close()
    data = r2.source.diagnostics()
    assert (data["restore_ok"], data["restore_failed"], data["fail_code"]) == (False, 1, None)
    assert r2.system.handles == {} and r2.calls()[-1] == "close"  # the close went on


def test_t_unx_27_a_before_value_outside_the_range_is_clamped_at_the_restore(rig):
    camera = FakeCamera(0).with_controls(autogain=False)
    camera.controls[GAIN].value = 300  # the camera reports a value above its own maximum of 255
    r = rig(camera)
    r.open()
    r.source.set_controls({"gain": ControlSetting(auto=False, value=9)})
    r.source.close()
    assert r.system.sets == [[(GAIN, 9)], [(GAIN, 255)]]


@pytest.mark.parametrize("call, stage, slow", [("STREAMOFF", "close", False), ("S_FMT", "set mode", True)])
def test_t_unx_26_a_call_that_hangs(rig, monkeypatch, call, stage, slow):
    monkeypatch.setattr(source, "LIMIT_S", 0.2)
    monkeypatch.setattr(source, "SLOW_LIMIT_S", 0.5)
    r = rig()
    if call == "STREAMOFF":
        r.open()
    r.system.hang(call, r.camera)
    t0 = time.monotonic()
    with pytest.raises(CaptureFailure) as raised:
        r.source.close() if call == "STREAMOFF" else r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    waited = time.monotonic() - t0
    limit = 0.5 if slow else 0.2
    assert raised.value.hung and (raised.value.code, raised.value.stage) == ("hung", stage)
    assert raised.value.reason == f"{call.lower().replace('_', '-')} did not return in {limit:g} s"
    assert limit <= waited + 0.002 < limit + 1.0
    data = r.source.diagnostics()
    assert (data["fail_code"], data["call"]) == ("hung", call.lower().replace("_", "-"))
    r.source.close()  # after a hang the source does not touch the node again
    with pytest.raises(CaptureFailure):
        r.source.set_controls({})


def test_t_unx_26_a_slow_mode_set_passes(rig, monkeypatch):
    monkeypatch.setattr(source, "LIMIT_S", 0.1)
    monkeypatch.setattr(source, "SLOW_LIMIT_S", 2.0)
    r = rig()
    r.system.hang("S_FMT", r.camera, seconds=0.4)  # longer than the limit of a plain call
    r.open()
    assert r.source.diagnostics()["t_set_mode_ms"] >= 400


# ----- USB bandwidth (4.3.10) -----

def test_t_unx_140_the_last_try_of_the_close_ends_before_the_main_process_stops_to_wait():
    """The time rule behind T-UNX-140, with no clock: the last try, the last diagnostics and 0.3 s for the calls fit in the
    first wait of `CameraManager.close` for a camera process."""
    first_wait = re.search(r"worker\.join\((.*)\)", inspect.getsource(CameraManager.close))[1]
    limit = re.fullmatch(r"timeout=([0-9]+\.?[0-9]*)", first_wait)
    assert limit is not None, f"the first wait is no number any more: {first_wait}"
    assert max(source.CLOSE_TRIES_S) + camera_loop.DIAGNOSTICS_FLUSH_S + 0.3 <= float(limit[1])


def test_t_unx_133_the_camera_keeps_its_usb_bandwidth_after_the_stop(rig):
    r = rig()
    r.open()
    r.camera.alt_after_off = [11, 11, 0]  # 0 at the second try
    at = len(r.system.calls)
    r.source.close()
    tail = [call for call in r.system.calls[at:] if call.startswith(("sleep", "video0:")) and "munmap" not in call]
    one_try = ["video0:REQBUFS(8)", "video0:STREAMON", "video0:STREAMOFF", "video0:REQBUFS(0)"]
    assert tail == (["video0:STREAMOFF", "video0:REQBUFS(0)", "sleep(0.5)"] + one_try + ["sleep(1)"] + one_try
                    + ["video0:close"])
    assert r.source.diagnostics()["usb_alt_left"] == 0 and r.system.handles == {}


def test_t_unx_133_the_bandwidth_never_comes_back(rig, caplog):
    r = rig()
    r.open()
    r.camera.alt_after_off = [11] * 20
    r.system.fail("STREAMON", errno.ENOSPC, r.camera)  # an error of a try does not end the tries
    r.source.close()
    assert r.calls(only=("STREAMOFF",)) == ["STREAMOFF"] * 3 and r.system.handles == {}  # no third try
    assert r.source.diagnostics()["usb_alt_left"] == 11
    assert caplog.text.count("keeps USB bandwidth") == 1


def test_t_unx_133_bandwidth_kept_before_an_open(rig):
    r = rig()
    r.system.set_alt(r.camera, 11)
    r.camera.alt_after_off = [11, 0]
    r.open()
    names = r.calls(only=("REQBUFS", "STREAMON", "STREAMOFF", "S_PARM"))
    assert names[names.index("S_PARM") + 1:][:9] == ["REQBUFS(8)", "STREAMON", "STREAMOFF", "REQBUFS(0)",
                                                    "REQBUFS(8)", "STREAMON", "STREAMOFF", "REQBUFS(0)", "REQBUFS(8)"]
    assert r.system.calls.count("sleep(0.5)") == 1
    assert (r.source.diagnostics()["usb_alt_left"], r.source.diagnostics()["usb_alt"]) == (0, 3)


@pytest.mark.parametrize("case", ["no-restore", "no-frame", "stream-error", "good"])
def test_t_unx_133_no_tries_on_a_camera_that_failed(rig, monkeypatch, case):
    """4.3.10: a try starts the stream again. The close does not do that to a camera that gave no frame, that has
    an error, or that the loop closes with no restore (a wedge). It still reads the value."""
    r = rig(no_meta())
    r.camera.alt_after_off = [11] * 20
    if case == "no-frame":
        monkeypatch.setattr(source, "FIRST_FRAME_TIMEOUT_S", 0.2)
        r.system.push(r.camera, *r.plain(1))  # only the buffer that the source drops
        with pytest.raises(CaptureFailure):
            r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    else:
        r.open(first=r.plain(2))
        if case == "stream-error":
            r.system.fail("DQBUF", errno.EIO, r.camera, times=3)
            r.system.push(r.camera, *r.plain(1))
            with pytest.raises(CaptureFailure) as raised:
                for _ in range(3):
                    r.source.read_frame(2.0)
            assert raised.value.code == "stream-error"
        r.source.close(restore=case != "no-restore")
    # "good" is the control case: the close of a camera with no failure makes the tries
    assert r.calls(only=("STREAMOFF",)) == ["STREAMOFF"] * (3 if case == "good" else 1)
    assert r.source.diagnostics()["usb_alt_left"] == 11 and r.system.handles == {}


def test_t_unx_133_no_tries_after_a_failed_stop_of_the_stream(rig):
    r = rig()
    r.open()
    r.system.fail("STREAMOFF", errno.EIO, r.camera)  # the stream stays (alternate setting 3)
    r.source.close()
    assert r.calls(only=("STREAMOFF", "STREAMON")) == ["STREAMON", "STREAMOFF"] and r.system.handles == {}


def test_t_unx_133_no_tries_when_a_frame_comes_after_the_first_frame_timeout(rig, monkeypatch):
    """The capture thread still runs for a short time after the timeout. A frame in that time does not make the
    camera a good one."""
    monkeypatch.setattr(source, "FIRST_FRAME_TIMEOUT_S", 0.2)
    r = rig(no_meta())
    r.camera.alt_after_off = [11] * 20
    close = r.source._close

    def late_frame_then_close(restore, keep):
        r.system.push(r.camera, *r.plain(1))
        deadline = time.monotonic() + 2
        while not r.source._count and time.monotonic() < deadline:
            time.sleep(0.01)
        assert r.source._count == 1
        close(restore, keep)
    monkeypatch.setattr(r.source, "_close", late_frame_then_close)
    r.system.push(r.camera, *r.plain(1))  # only the buffer that the source drops
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert raised.value.code == "first-frame-timeout"
    assert r.calls(only=("STREAMOFF", "STREAMON")) == ["STREAMON", "STREAMOFF"]


def test_t_unx_133_no_tries_after_a_failed_restore(rig):
    r = rig()
    r.open()
    r.camera.alt_after_off = [11] * 20
    r.source.set_controls({"exposure": ControlSetting(auto=False, value=-5)})
    r.system.fail("S_EXT_CTRLS", errno.EIO, r.camera, times=99)  # the camera does not answer its controls
    r.source.close()
    data = r.source.diagnostics()
    assert data["restore_ok"] is False and data["usb_alt_left"] == 11
    assert r.calls(only=("STREAMOFF", "STREAMON")) == ["STREAMON", "STREAMOFF"] and r.system.handles == {}


@pytest.mark.parametrize("call, number, starts", [
    ("STREAMON", errno.EPROTO, 1), ("STREAMON", errno.ENODEV, 1), ("STREAMOFF", errno.EIO, 1),
    ("REQBUFS", errno.EIO, 0), ("STREAMON", errno.ENOSPC, 2)])
def test_t_unx_133_an_error_of_a_try_that_is_not_a_bandwidth_refusal_ends_the_tries(rig, call, number, starts):
    """4.3.10 item 2: only a refusal for USB bandwidth at `STREAMON` lets the tries go on."""
    r = rig()
    r.open()
    r.camera.alt_after_off = [11] * 20
    at = len(r.system.calls)
    # after the good calls of the close itself: its `STREAMOFF` and its `REQBUFS(0)`
    r.system.fail(call, number, r.camera, skip=0 if call == "STREAMON" else 1)
    r.source.close()
    tail = [one.split(":")[1] for one in r.system.calls[at:] if one.startswith("video0:")]
    assert tail.count("STREAMON") == starts and r.system.handles == {}
    if starts < 2:  # the failed call is the last call before the close of the node
        assert tail[-2].startswith(call) and tail[-1] == "close"


@pytest.mark.parametrize("late_s, log_s", [(0.6, 0.0), (0.22, 0.1)])
def test_t_unx_133_no_call_after_a_hang_inside_a_try(rig, monkeypatch, late_s, log_s):
    """[W 6.6]: a hung call stops the close. When the call returns later in its worker, the worker sends no other
    call: the camera is not started again. Second case: the call returns while the caller still writes the log line
    of the hang."""
    r = rig()
    r.open()
    r.camera.alt_after_off = [11] * 20
    monkeypatch.setattr(source, "SLOW_LIMIT_S", 0.2)
    monkeypatch.setattr(bounded.logger, "error", lambda text: time.sleep(log_s))
    # at the wait before the first try: its `REQBUFS(8)` returns after the limit
    monkeypatch.setattr(source, "sleep", lambda seconds: r.system.hang("REQBUFS", r.camera, seconds=late_s))
    at = len(r.system.calls)
    with pytest.raises(CaptureFailure) as raised:
        r.source.close()
    assert raised.value.hung
    time.sleep(1.0)  # the call returned in its worker
    tail = [one.split(":")[1] for one in r.system.calls[at:] if one.startswith("video0:")]
    assert tail[-1] == "REQBUFS(8)" and "STREAMON" not in tail


def refuse_after_the_limit(monkeypatch, name: str, skip: int = 0) -> None:
    """`_io` refuses the call `name` (after `skip` good ones) as it does on a worker whose limit ended."""
    real, seen = V4L2Source._io, [0]

    def _io(self, handle, call, request, data, stage=None, what=""):
        if call == name:
            seen[0] += 1
            if seen[0] > skip:
                raise CaptureFailure(stage or "open", "an earlier call did not return", hung=True)
        return real(self, handle, call, request, data, stage, what)
    monkeypatch.setattr(V4L2Source, "_io", _io)


def test_t_unx_133_a_refused_call_of_a_try_is_a_hang_of_the_close(rig, monkeypatch):
    """[W 6.6]: a worker that passed its limit refuses its next call. A step that only logs a failure must not take
    that refusal as an ordinary error: the close would go on with a camera whose call did not return in time."""
    r = rig()
    r.open()
    r.camera.alt_after_off = [11] * 20
    refuse_after_the_limit(monkeypatch, "streamoff", skip=1)  # the `STREAMOFF` of the first try
    at = len(r.system.calls)
    with pytest.raises(CaptureFailure) as raised:
        r.source.close()
    tail = [one.split(":")[1] for one in r.system.calls[at:] if one.startswith("video0:")]
    assert raised.value.hung and tail[-1] == "STREAMON"  # no `REQBUFS(0)` and no close of the node after it


def test_t_unx_131_a_refused_set_of_the_dynamic_frame_rate_is_a_hang_of_the_open(rig, monkeypatch):
    r = rig(FakeCamera(0).with_controls(dynamic_framerate=1))
    refuse_after_the_limit(monkeypatch, "s-ext-ctrls")
    r.system.push(r.camera, *r.plain(3))
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert raised.value.hung and r.system.sets == []


def test_t_unx_136_a_refused_call_on_the_metadata_node_is_a_hang_of_the_close(rig, monkeypatch):
    r = rig()
    r.open()
    refuse_after_the_limit(monkeypatch, "streamoff", skip=1)  # the `STREAMOFF` of the metadata node
    at = len(r.system.calls)
    with pytest.raises(CaptureFailure) as raised:
        r.source.close()
    assert raised.value.hung
    assert [one for one in r.system.calls[at:] if one.startswith("video1:")] == []  # no call on it after the refusal


def test_t_unx_133_another_program_took_the_camera_during_the_tries(rig, caplog):
    r = rig()
    r.open()
    r.camera.alt_after_off = [11] * 20
    r.system.fail("REQBUFS", errno.EBUSY, r.camera, times=3, skip=1)  # each try, after the `REQBUFS(0)` of the close
    at = len(r.system.calls)
    r.source.close()
    # one try, and it ends at the first refusal: no start or stop of a stream that is not of this source
    tail = [call for call in r.system.calls[at:] if call.startswith("video0:")]
    assert tail[tail.index("video0:REQBUFS(8)"):] == ["video0:REQBUFS(8)", "video0:close"]
    assert r.source.diagnostics()["usb_alt_left"] is None and "keeps USB bandwidth" not in caplog.text
    assert r.system.handles == {}


def test_t_unx_136_the_restore_from_a_record_does_not_use_the_value_of_this_open(rig, monkeypatch):
    """4.7.1: when the "before" value comes from the record of a process that ended with no restore, the camera
    holds a value that the app set. The restore then writes the log2 value of the record."""
    camera = FakeCamera(0, menu_items=(1, 2, 3)).with_controls()
    camera.controls[MENU].value, camera.controls[EXPOSURE].value, camera.controls[EXPOSURE].flags = 1, 156, 0
    r = rig(camera)
    stored = ControlValue(present=True, auto=False, value=-7)  # the record: the camera had about 78 before
    original = ControlRestore.read

    def read(self, state, steps, limits):
        original(self, state, steps, limits)
        self.before = dict(self.before, exposure=stored)
    monkeypatch.setattr(ControlRestore, "read", read)
    r.open()
    r.source.set_controls({"exposure": ControlSetting(auto=False, value=-5)})
    r.source.close()
    assert camera.controls[EXPOSURE].value == 78  # the log2 value of the record, not the 156 of this open


def test_t_unx_136_the_first_failure_stays_after_a_first_frame_timeout(rig, monkeypatch):
    monkeypatch.setattr(source, "FIRST_FRAME_TIMEOUT_S", 0.2)
    r = rig()
    r.system.fail("STREAMOFF", errno.EIO, r.camera)
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    data = r.source.diagnostics()
    assert raised.value.code == "first-frame-timeout"
    assert (data["fail_code"], data["fail_stage"]) == ("first-frame-timeout", "first frame")


def test_t_unx_136_a_node_after_the_camera_that_is_no_metadata_node(rig):
    """4.3.2 step 7: the open found the next node by its `index`. It is not used, and it gets no other call."""
    r = rig()
    r.system.node(r.camera, meta=True).no_meta_capability = True
    r.open()
    data = r.source.diagnostics()
    assert (data["ts_kind"], data["ts_kind_reason"], data["meta_node"]) == ("driver", "meta-setup-failed", False)
    assert [call.split(":")[1] for call in r.system.calls if call.startswith("video1:")] == ["open", "QUERYCAP", "close"]


def test_t_unx_136_a_failure_of_the_close_does_not_hide_the_failure_of_the_open(rig):
    r = rig()
    r.system.fail("S_FMT", errno.EBUSY, r.camera)
    r.system.fail("REQBUFS", errno.EIO, r.camera, skip=1)  # the `REQBUFS(0)` of the close
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    data = r.source.diagnostics()
    assert raised.value.code == "camera-in-use"
    assert (data["fail_code"], data["fail_stage"], data["failed_calls"]) == ("camera-in-use", "set mode", 2)


def test_t_unx_136_an_open_touches_no_other_camera(rig):
    """4.3.2 step 1: the open finds its node in sysfs and opens only that node and its metadata node. A call on the
    node of another camera can wait for a camera that starts, and it would touch a camera that must be left alone."""
    other = FakeCamera(2, serial="OTHER", port="3-2")
    r = rig(FakeCamera(0, serial="MINE"), other)
    r.system.hang("open", other)
    r.system.hang("QUERYCAP", other)
    r.open()
    r.source.close()
    assert not [call for call in r.system.calls if call.startswith(("video2:", "video3:"))]


def test_t_unx_133_no_tries_on_a_device_with_two_streaming_interfaces(rig):
    r = rig()
    usb = r.system.alt_path(r.camera).rsplit("/", 2)[0]
    r.system.files.update({f"{usb}/3-1:1.3/bInterfaceClass": "0e", f"{usb}/3-1:1.3/bInterfaceSubClass": "02",
                           f"{usb}/3-1:1.3/bAlternateSetting": " 5"})  # another stream of the device runs
    r.open()
    assert r.source.diagnostics()["usb_alt"] is None  # two values that are not 0
    r.source.close()
    assert r.calls(only=("STREAMOFF",)) == ["STREAMOFF"] and r.source.diagnostics()["usb_alt_left"] is None


# ----- diagnostics -----

@pytest.mark.parametrize("arguments, access", [(dict(groups=(27, 44)), "video-group"), (dict(groups=(27,)), "seat-acl"),
                                               (dict(euid=0), "root")])
def test_t_unx_28_the_diagnostics(rig, arguments, access):
    r = rig(**arguments)
    r.system.set_parameters(nodrop="0", clock="CLOCK_REALTIME", hwtimestamps="1")
    r.open()
    r.take(r.frames(100))
    data = r.source.diagnostics()
    assert set(data) == set(SOURCE_KEYS)
    assert (data["backend"], data["access"], data["usb_alt"], data["kernel"], data["driver"]) == (
        "v4l2", access, 3, "7.0", "uvcvideo")
    assert (data["nodrop_param"], data["clock_param"], data["hwtimestamps_param"]) == ("0", "CLOCK_REALTIME", "1")
    assert (data["buffers_requested"], data["buffers_granted"], data["id_source"], data["has_serial"]) == (8, 8, "serial", True)
    assert (data["nodes_seen"], data["nodes_skipped_meta"], data["modes_listed"], data["mjpg_sizes"]) == (2, 1, 4, 2)
    assert (data["interval_types"], data["delivered"], data["frames"]) == ("discrete", "jpeg", 101)
    assert len(data["frame_log"]) == 64 and all(len(row) == 6 for row in data["frame_log"])
    times = {key: data[key] for key in SOURCE_KEYS if key.startswith("t_") and key != "t_close_ms"}
    assert all(isinstance(value, float) and value >= 0 for value in times.values()), times
    assert all(data[key] is None for key in ("tcc", "macos", "subtypes", "drops_reported", "format_changes"))
    text = json.dumps(data)
    assert not any(private in text for private in ("SER-0042", "/dev/video", "Fake C922", "3-1"))


def test_the_buffer_count_follows_the_frame_rate(rig):
    formats = [(MJPG, [(1280, 720, [(1, 120)])])]
    r = rig(FakeCamera(0, formats=formats))
    r.open(framerate=120.0)
    assert "video0:REQBUFS(12)" in r.system.calls and "video1:REQBUFS(12)" in r.system.calls
    assert r.source.diagnostics()["buffers_granted"] == 12


def test_fewer_than_two_buffers(rig):
    r = rig(FakeCamera(0, grant_buffers=1))
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert (raised.value.code, raised.value.stage) == ("open-failed", "open") and r.system.handles == {}


def test_a_metadata_buffer_that_was_full_is_counted(rig):
    r = rig()
    r.open()
    frames = r.frames(2)
    frames[1].meta_flags |= abi.BUF_FLAG_ERROR
    r.take(frames)
    assert r.source.diagnostics()["meta_flagged"] == 1

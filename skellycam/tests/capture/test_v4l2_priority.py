"""The RECORD priority of `V4L2Source` (specs/unix-capture.md 4.13.1): T-UNX-102 and T-UNX-143 to T-UNX-145, on the fake
of 6.2 with the priority rules of the kernel. Each system; no test opens a camera.
"""

import collections
import errno
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import camera_loop
from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest, ControlSetting, ControlValue
from skellycam.core.camera.capture.v4l2 import abi, detect, source
from skellycam.core.camera.capture.v4l2.source import V4L2Source
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.tests.capture.capture_session import capture_app, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript
from skellycam.tests.capture.fake_v4l2 import INTERACTIVE, RECORD, FakeCamera, FakeControl, OtherProgram
from skellycam.tests.capture.test_camera_requests import DARK, GAIN_20, GAIN_RANGE, bare_loop
from skellycam.tests.capture.test_v4l2_source import no_meta, rig  # noqa: F401 - `rig` is a fixture

GAIN, WHITE_BALANCE = abi.CID_GAIN, abi.CID_AUTO_WHITE_BALANCE
BUSY = errno.EBUSY


def refuse_open(r, code: str) -> CaptureFailure:
    with pytest.raises(CaptureFailure) as raised:
        r.source.open(CaptureRequest(r.camera_id, 1280, 720, 30.0))
    assert raised.value.code == code
    return raised.value


# ----- the fake itself: the rules of the kernel -----

def test_the_fake_shares_the_priority_between_the_two_nodes_of_a_camera(rig):  # noqa: F811
    """RECORD on the video node before the set-up of the metadata node: each call of that set-up gets `EBUSY`. This is why
    the source takes the priority after it."""
    r = rig()
    video, meta = OtherProgram(r.system, r.camera), OtherProgram(r.system, r.camera, meta=True)
    assert video.take_the_lock() == 0 and r.system.highest_priority(r.camera) == RECORD
    assert (meta.set_format(), meta.request_buffers(8), meta.stream_off(), meta.take_the_lock()) == (BUSY,) * 4
    assert (video.set_format(), video.request_buffers(), video.set_control(GAIN, 5)) == (0, 0, 0)
    video.close()
    assert r.system.highest_priority(r.camera) == INTERACTIVE and meta.set_format() == 0


def test_the_fake_keeps_the_priority_until_the_last_buffer_is_unmapped(rig):  # noqa: F811
    r = rig()
    video = OtherProgram(r.system, r.camera)
    assert video.take_the_lock() == 0 and video.request_buffers(2) == 0
    mapped = r.system.mmap(video.handle, r.system._length(r.system.node(r.camera)), 0)
    video.close()
    assert r.system.highest_priority(r.camera) == RECORD
    # the buffers have their owner until then, as the priority
    late = OtherProgram(r.system, r.camera)
    assert r.system.node(r.camera).owner == video.handle and late.request_buffers(4) == BUSY
    mapped.close()
    assert r.system.highest_priority(r.camera) == INTERACTIVE and late.request_buffers(4) == 0


# ----- the open (4.3.2 step 7a) -----

@pytest.mark.parametrize("has_meta", [True, False])
def test_t_unx_102_the_priority_comes_after_the_metadata_node(rig, has_meta):  # noqa: F811
    r = rig(None if has_meta else no_meta())
    r.open(first=None if has_meta else r.plain(2))
    calls = r.system.calls
    at = calls.index("video0:S_PRIORITY")
    assert calls[at - 1] == ("video1:STREAMON" if has_meta else "video0:G_PARM")
    assert calls[at + 1:at + 4] == ["video0:G_FMT", "video0:G_PARM", "video0:REQBUFS(8)"]
    assert calls.count("video0:S_PRIORITY") == 1 and "video1:S_PRIORITY" not in calls
    r.take(r.frames(60) if has_meta else r.plain(3))
    data = r.source.diagnostics()
    assert (data["priority_record"], data["meta_node"], data["ts_kind"], data["failed_calls"]) == (
        True, has_meta, "camera" if has_meta else "driver", 0)
    assert r.system.highest_priority(r.camera) == RECORD


def test_t_unx_102_another_program_takes_the_lock_during_the_open(rig):  # noqa: F811
    """Another program takes RECORD just before step 7a. The `REQBUFS(0)` of the close gets `EBUSY` too, and it does not
    replace `s-priority` in the diagnostics."""
    r = rig()
    other = OtherProgram(r.system, r.camera)
    r.system.before_call["S_PRIORITY"] = lambda: other.take_the_lock()
    failure = refuse_open(r, "camera-in-use")
    assert (failure.stage, failure.reason) == ("open", "in use by another program")
    data = r.source.diagnostics()
    assert (data["busy_call"], data["call"], data["native_code"], data["fail_code"], data["priority_record"]) == (
        "s-priority", "s-priority", BUSY, "camera-in-use", False)
    assert "video0:STREAMON" not in r.system.calls and list(r.system.handles) == [other.handle]


@pytest.mark.parametrize("first", ["priority", "buffers"])
def test_t_unx_102_another_program_has_the_camera_already(rig, first):  # noqa: F811
    r = rig()
    other = OtherProgram(r.system, r.camera)
    assert (other.take_the_lock() if first == "priority" else other.request_buffers(4)) == 0
    assert refuse_open(r, "camera-in-use").reason == "in use by another program"
    assert r.source.diagnostics()["busy_call"] == "reqbufs" and "S_FMT" not in r.calls()
    assert list(r.system.handles) == [other.handle]


@pytest.mark.parametrize("change", ["size", "rate"])
def test_t_unx_102_another_program_changes_the_mode_before_the_lock(rig, change):  # noqa: F811
    r = rig()
    other = OtherProgram(r.system, r.camera)
    r.system.before_call["S_PRIORITY"] = lambda: other.set_format() if change == "size" else other.set_rate(1, 60)
    failure = refuse_open(r, "camera-in-use")
    assert (failure.stage, failure.reason) == ("set mode", "another program changed the camera mode during the start")
    assert r.source.diagnostics()["busy_call"] == "g-fmt"
    assert "video0:STREAMON" not in r.system.calls and list(r.system.handles) == [other.handle]


def test_t_unx_102_a_hang_of_the_lock_is_a_hang_of_the_open(rig, monkeypatch):  # noqa: F811
    monkeypatch.setattr(source, "LIMIT_S", 0.2)
    r = rig()
    r.system.hang("S_PRIORITY", r.camera)
    failure = refuse_open(r, "hung")
    assert failure.hung and failure.reason == "s-priority did not return in 0.2 s"
    assert "video0:STREAMON" not in r.system.calls


# ----- another program while the camera is open -----

def test_t_unx_143_another_program_can_change_nothing_while_the_camera_is_open(rig):  # noqa: F811
    camera = FakeCamera(0).with_controls(focus=True, dynamic_framerate=1)
    camera.controls[WHITE_BALANCE] = FakeControl(0, 1, 1, 1, 1)  # a control that SkellyCam does not offer
    r = rig(camera)
    r.open()
    assert r.source.diagnostics()["dynamic_framerate_off"] is True  # an own set, just after the first frame
    before = {ident: control.value for ident, control in camera.controls.items()}
    other, other_meta = OtherProgram(r.system, r.camera), OtherProgram(r.system, r.camera, meta=True)
    refused = [other.set_control(ident, 1) for ident in camera.controls]
    refused += [other.set_format(), other.set_rate(1, 60), other.request_buffers(), other.stream_off(),
                other.take_the_lock(), other_meta.set_format(), other_meta.stream_off()]
    assert refused == [BUSY] * len(refused)
    assert {ident: control.value for ident, control in camera.controls.items()} == before
    # the source itself: frames, camera stamps, each control, and the read of each second
    frames = r.take(r.frames(60))
    assert len(frames) == 60 and frames[-1].sample_source == "camera"
    state = r.source.set_controls({"exposure": ControlSetting(False, -7), "gain": ControlSetting(False, 9),
                                   "focus": ControlSetting(False, 120)})
    assert [state[name].value for name in ("exposure", "gain", "focus")] == [-7, 9, 120]
    assert r.source.set_controls({}) == state


@pytest.mark.parametrize("tries", [False, True])
def test_t_unx_143_the_close_ends_the_lock_and_a_new_open_passes(rig, caplog, tries):  # noqa: F811
    r = rig()
    r.system.set_alt(r.camera, 11 if tries else 0)
    r.camera.alt_after_off = [0]
    r.open()
    r.source.set_controls({"gain": ControlSetting(False, 9)})
    r.camera.alt_after_off = [11, 0] if tries else []
    late = OtherProgram(r.system, r.camera)
    r.system.before_call["STREAMOFF"] = lambda: late.set_control(GAIN, 77)  # the lock holds during the close
    r.source.close()
    data = r.source.diagnostics()
    assert (data["restore_ok"], data["usb_alt_left"], data["failed_calls"], data["busy_call"]) == (True, 0, 0, None)
    assert "failed" not in caplog.text and "metadata node" not in caplog.text
    assert r.camera.controls[GAIN].value == 9 and r.camera.controls[abi.CID_AUTOGAIN].value == 1
    assert r.system.highest_priority(r.camera) == INTERACTIVE and late.set_control(GAIN, 5) == 0
    late.close()
    r.next = 0
    r.open()
    assert r.source.diagnostics()["priority_record"] is True


@pytest.mark.parametrize("call, code", [("REQBUFS", "open-failed"), ("STREAMON", "usb-bandwidth")])
def test_t_unx_143_a_failed_open_ends_the_lock(rig, call, code):  # noqa: F811
    r = rig()
    r.system.fail(call, errno.ENOSPC, r.camera, skip=1 if call == "REQBUFS" else 0)
    refuse_open(r, code)
    assert "S_PRIORITY" in r.calls() and r.system.handles == {} and r.system.highest_priority(r.camera) == 0


@pytest.mark.parametrize("end", ["hang", "kill"])
def test_t_unx_143_the_end_of_the_process_ends_the_lock(rig, monkeypatch, end):  # noqa: F811
    """After a hang the source sends no other call, so the lock stays until the camera process ends hard [W 6.6]. The
    fake then does what the kernel does at the end of a process."""
    r = rig()
    r.open()
    own = [handle for handle, node in r.system.handles.items()]
    other = OtherProgram(r.system, r.camera)
    if end == "hang":
        monkeypatch.setattr(source, "LIMIT_S", 0.2)
        r.system.hang("STREAMOFF", r.camera)
        with pytest.raises(CaptureFailure) as raised:
            r.source.close()
        assert raised.value.hung
    assert other.set_control(GAIN, 5) == BUSY
    r.source._stop.set()
    if r.source._thread is not None:
        r.source._thread.join(2)
    r.system.end_process(*own)
    assert r.system.highest_priority(r.camera) == INTERACTIVE and other.set_control(GAIN, 5) == 0
    other.close()
    r.system.release_hang.set()
    monkeypatch.undo()
    again = V4L2Source(r.system)
    monkeypatch.setattr(source, "perf_counter_ns", r.system.clock)
    r.system._hangs.clear()
    r.next = 0
    r.source._hung, r.source = True, again
    r.open()
    assert again.diagnostics()["priority_record"] is True
    again.close()


# ----- no lock -----

def no_lock_line(camera_id, reason):
    return (f"Camera {camera_id}: another program can change its settings while SkellyCam uses it. Close other camera "
            f"programs. ({reason})")


def no_lock_lines(caplog):
    return [line for line in caplog.messages if "can change its settings" in line or "cannot lock" in line]


@pytest.mark.parametrize("number", [errno.ENOTTY, errno.EINVAL])
def test_t_unx_144_a_driver_with_no_priority(rig, caplog, number):  # noqa: F811
    """The open goes on as before, and the camera has no failure."""
    r = rig()
    r.system.fail("S_PRIORITY", number, r.camera)
    r.open()
    data = r.source.diagnostics()
    assert (data["priority_record"], data["fail_code"], data["busy_call"], data["meta_node"]) == (False, None, None, True)
    assert r.source.priority_record is False and OtherProgram(r.system, r.camera).set_control(GAIN, 5) == 0
    assert no_lock_lines(caplog) == [no_lock_line(r.camera_id, f"s-priority: {errno.errorcode[number]}")]


def test_t_unx_144_an_unplug_at_the_lock(rig, caplog):  # noqa: F811
    """The camera is gone, so the open fails, and no line says that another program can change its settings."""
    r = rig()
    r.system.before_call["S_PRIORITY"] = lambda: r.system.remove(r.camera)
    assert refuse_open(r, "open-failed").reason == "s-priority: ENODEV"
    assert no_lock_lines(caplog) == []


def test_t_unx_144_another_driver_gets_no_priority_call(rig, caplog):  # noqa: F811
    r = rig(FakeCamera(0, driver="other").with_controls())
    r.open()
    assert "S_PRIORITY" not in r.calls() and r.source.diagnostics()["priority_record"] is False
    assert no_lock_lines(caplog) == [no_lock_line(r.camera_id, "its driver is other")]
    assert r.source.diagnostics()["failed_calls"] == 0


def test_t_unx_144_the_second_stream_of_a_device_is_not_blocked(rig, caplog):  # noqa: F811
    """A USB device with two video streams has one priority state for its four nodes. The lock of the first stream would
    refuse the open of the second, so the source takes none. The two can also share their controls, so an own set of one
    is no change of another program in the other: the loop gets None, and it does not warn."""
    second = FakeCamera(2, serial="SER-0042", port="3-1").with_controls()
    r = rig(FakeCamera(0, serial="SER-0042", port="3-1").with_controls())
    r.system.cameras.append(second)
    r.system._add(second)
    usb = r.system.alt_path(r.camera).rsplit("/", 2)[0]
    r.system.files.update({f"{usb}/3-1:1.3/bInterfaceClass": "0e", f"{usb}/3-1:1.3/bInterfaceSubClass": "02",
                           f"{usb}/3-1:1.3/bAlternateSetting": " 0",
                           "/sys/class/video4linux/video2/index": "2", "/sys/class/video4linux/video3/index": "3"})
    r.camera_id, second_id = [camera.camera_id for camera in detect.scan(r.system).cameras]
    r.open()
    other = V4L2Source(r.system)
    r.system.push(second, *r.system.frames(2, start_ns=r.system.now_ns + 33_000_000))
    try:
        other.open(CaptureRequest(second_id, 1280, 720, 30.0))
        for one in (r.source, other):
            data = one.diagnostics()
            assert (data["priority_record"], data["meta_node"], data["fail_code"]) == (None, True, None)
        assert no_lock_lines(caplog) == [no_lock_line(camera_id, "the device has 2 video streams")
                                         for camera_id in (r.camera_id, second_id)]
        assert not [call for call in r.system.calls if "S_PRIORITY" in call]
    finally:
        other.close()


def test_t_unx_144_a_new_open_forgets_the_lock_of_the_earlier_open(rig):  # noqa: F811
    r = rig()
    r.open()
    r.source.close()
    r.system.fail("S_FMT", errno.EINVAL, r.camera)
    refuse_open(r, "no-mode")
    assert r.source.diagnostics()["priority_record"] is None


# ----- the warning when there is no lock (4.13.1 item 8) -----

def value(number, auto=False, present=True, auto_read=True):
    return ControlValue(present=present, auto=auto, value=number, auto_read=auto_read)


@pytest.mark.parametrize("name, auto_id", [("exposure", abi.CID_EXPOSURE_AUTO), ("gain", abi.CID_AUTOGAIN),
                                           ("focus", abi.CID_FOCUS_AUTO)])
def test_t_unx_145_a_failed_read_of_an_auto_control_is_marked(rig, name, auto_id):  # noqa: F811
    r = rig(FakeCamera(0).with_controls(focus=True))
    r.open()
    assert all(one.auto_read for one in r.source.set_controls({}).values() if one.present)
    r.system.unreadable.add(auto_id)
    assert {key for key, one in r.source.set_controls({}).items() if one.present and not one.auto_read} == {name}
    r.system.unreadable.clear()
    assert r.source.set_controls({})[name].auto_read
    # the query of the auto control fails: the source knows from the open that the camera has it
    control = r.system.cameras[0].controls.pop(auto_id)
    assert {key for key, one in r.source.set_controls({}).items() if one.present and not one.auto_read} == {name}
    r.system.cameras[0].controls[auto_id] = control
    assert r.source.set_controls({})[name].auto_read


@pytest.mark.parametrize("name", ["exposure", "gain", "focus"])
@pytest.mark.parametrize("auto", [False, True])
def test_t_unx_145_a_failed_read_is_no_change(name, auto, caplog):
    """One failed read, of the auto control or of the value, gives no warning; the next good read gives none too, but a
    change that came in between is found. The gain needs the auto flag of the exposure, so it is not compared then."""
    good = dict(exposure=value(-7), gain=value(4), focus=value(30))
    good[name] = value(good[name].value, auto=auto)
    loop = bare_loop(CameraConfig(camera_id="a1b2"))
    loop.source = SimpleNamespace(takes_focus_gain=True, control_ranges=dict, priority_record=False)
    for failed in (value(good[name].value, auto_read=False), value(None, present=False)):
        for read in (good, {**good, name: failed}, {**good, name: failed}, good):
            loop._publish_controls(read)
        assert loop.status.warning_items("camera_warnings") == [] and "another program" not in caplog.text
    changed = value(good[name].value + 10, auto=not auto)
    loop._publish_controls({**good, name: value(good[name].value, auto_read=False)})
    loop._publish_controls({**good, name: changed})
    assert [item["control"] for item in loop.status.warning_items("camera_warnings")] == [name]


def test_t_unx_145_an_own_exposure_set_can_move_the_gain():
    """The set of the app ends the auto exposure of the camera, and the gain then reads another value."""
    loop = bare_loop(CameraConfig(camera_id="a1b2"))
    loop.source = SimpleNamespace(takes_focus_gain=True, control_ranges=dict, priority_record=False)
    loop._publish_controls(dict(exposure=value(-7, auto=True), gain=value(255), focus=value(30)))
    loop._own_set("exposure")
    loop._publish_controls(dict(exposure=value(-6), gain=value(4), focus=value(30)))
    assert loop.status.warning_items("camera_warnings") == []
    # an own set of the gain clears its item, also just after an exposure set with no read-back
    loop._publish_controls(dict(exposure=value(-6), gain=value(9), focus=value(30)))
    assert [item["control"] for item in loop.status.warning_items("camera_warnings")] == ["gain"]
    loop._own_set("exposure")
    assert [item["control"] for item in loop.status.warning_items("camera_warnings")] == ["gain"]
    loop._own_set("gain")
    assert loop.status.warning_items("camera_warnings") == []


def warning_loop(*reads):
    """The controls with an item of the warning after `reads`. A read is the values that are not as usual; a text is an own
    set of that control."""
    usual = dict(exposure=value(-7), gain=value(4), focus=value(30))
    loop = bare_loop(CameraConfig(camera_id="a1b2"))
    loop.source = SimpleNamespace(takes_focus_gain=True, control_ranges=dict, priority_record=False)
    for read in reads:
        loop._own_set(read) if isinstance(read, str) else loop._publish_controls({**usual, **read})
    return [item["control"] for item in loop.status.warning_items("camera_warnings")]


@pytest.mark.parametrize("failed", [value(None, present=False), value(-6, auto_read=False)])
def test_t_unx_145_a_failed_exposure_read_after_an_own_exposure_set(failed):
    """The gain of that read is not kept: the auto exposure of the camera can have ended, and the gain settles after it."""
    before = dict(exposure=value(-7, auto=True), gain=value(255))
    assert warning_loop(before, "exposure", dict(exposure=failed, gain=value(12)), dict(gain=value(20))) == []
    # the next change is found again
    assert warning_loop(before, "exposure", dict(exposure=failed, gain=value(12)), {}, dict(gain=value(9))) == ["gain"]


def test_t_unx_145_the_gain_is_not_compared_in_a_failed_exposure_read():
    """Another program turned the auto exposure on, and it moved the gain. The first read does not show the auto flag."""
    moved = dict(gain=value(90))
    assert warning_loop({}, dict(exposure=value(-7, auto_read=False), **moved)) == []
    assert warning_loop({}, dict(exposure=value(-7, auto_read=False), **moved),
                        dict(exposure=value(-7, auto=True), **moved)) == ["exposure"]


def test_t_unx_145_an_own_set_keeps_the_items_of_the_other_controls():
    changed = dict(gain=value(9), focus=value(60))
    assert sorted(warning_loop({}, changed)) == ["focus", "gain"]
    assert warning_loop({}, changed, "gain") == ["focus"]


def test_t_unx_145_a_value_that_moves_at_each_read_gives_one_line(caplog):
    loop = bare_loop(CameraConfig(camera_id="a1b2"))
    loop.source = SimpleNamespace(takes_focus_gain=True, control_ranges=dict, priority_record=False)
    for step in range(100):
        loop._publish_controls(dict(exposure=value(-7), gain=value(step), focus=value(30)))
    assert caplog.text.count("another program changed the gain") == 1
    loop._own_set("gain")
    for step in range(100):
        loop._publish_controls(dict(exposure=value(-7), gain=value(step), focus=value(30)))
    assert caplog.text.count("another program changed the gain") == 2  # an own set starts it again


@pytest.mark.parametrize("before, after, changed", [
    (dict(gain=value(4)), dict(gain=value(4)), []),
    (dict(gain=value(4)), dict(gain=value(9)), ["gain"]),
    (dict(exposure=value(-7)), dict(exposure=value(-5)), ["exposure"]),
    (dict(exposure=value(-7)), dict(exposure=value(-7, auto=True)), ["exposure"]),
    (dict(focus=value(30, auto=True)), dict(focus=value(90, auto=True)), []),  # auto focus at work
    (dict(focus=value(30, auto=True)), dict(focus=value(30)), ["focus"]),  # its auto mode went off
    # the auto exposure of the camera can move the gain
    (dict(exposure=value(-7, auto=True), gain=value(4)), dict(exposure=value(-7, auto=True), gain=value(9)), []),
    # also when another program turns that auto exposure on or off: the gain that moves with it is no second change
    (dict(exposure=value(-7, auto=True), gain=value(4)), dict(exposure=value(-7), gain=value(9)), ["exposure"]),
    (dict(exposure=value(-7), gain=value(4)), dict(exposure=value(-7, auto=True), gain=value(9)), ["exposure"]),
    (dict(gain=value(None, present=False)), dict(gain=value(4)), []),
    # a camera with no exposure control: no auto exposure moves its gain
    (dict(exposure=value(None, present=False)), dict(exposure=value(None, present=False), gain=value(9)), ["gain"]),
])
def test_t_unx_145_what_counts_as_a_change_of_another_program(before, after, changed):
    usual = dict(exposure=value(-7), gain=value(4), focus=value(30))
    loop = bare_loop(CameraConfig(camera_id="a1b2"))
    loop.source = SimpleNamespace(takes_focus_gain=True, control_ranges=dict, priority_record=False)
    loop._publish_controls({**usual, **before})
    assert loop.status.warning_items("camera_warnings") == []  # the first read of an open
    for _ in range(2):  # the second read shows no new change: no second log line, and the item stays
        loop._publish_controls({**usual, **after})
        items = loop.status.warning_items("camera_warnings")
        assert items == [dict(kind="control_changed_by_other", camera_ids=["a1b2"], control=name,
                              text=f"Camera a1b2: another program changed the {name}.") for name in changed]


def test_t_unx_145_an_own_set_is_no_change_of_another_program(caplog):
    """An own set clears the item of its control, also when the set fails and leaves the camera between two states. A
    change by another program of the other control is still found."""
    loop = bare_loop(CameraConfig(camera_id="a1b2"))
    readings = collections.deque()

    def set_controls(changes):
        read = readings.popleft()
        if isinstance(read, Exception):
            raise read
        return read
    loop.source = SimpleNamespace(takes_focus_gain=True, control_ranges=dict, set_controls=set_controls,
                                  priority_record=False)
    loop.ipc = SimpleNamespace(pubsub=SimpleNamespace(topics=collections.defaultdict(
        lambda: SimpleNamespace(publish=lambda message: None))))
    thread = camera_loop._ControlThread.__new__(camera_loop._ControlThread)
    thread.loop, thread.stop = loop, SimpleNamespace(is_set=lambda: False)
    loop._publish_controls(dict(exposure=value(-7), gain=value(4), focus=value(30)))
    loop._publish_controls(dict(exposure=value(-7), gain=value(5), focus=value(30)))
    kinds = lambda: [(item["kind"], item["control"]) for item in loop.status.warning_items("camera_warnings")]  # noqa: E731
    assert kinds() == [("control_changed_by_other", "gain")]
    readings.append(dict(exposure=value(-7), gain=value(8), focus=value(60)))  # another program moved the focus
    thread._live_change(loop.config, {"gain": ControlSetting(False, 8)})
    assert kinds() == [("control_changed_by_other", "focus")]
    readings.append(CaptureFailure("set controls", "gain: EIO", code="control-failed"))
    thread._live_change(loop.config, {"gain": ControlSetting(False, 20)})
    loop._publish_controls(dict(exposure=value(-7), gain=value(20), focus=value(60)))
    assert ("control_changed_by_other", "gain") not in kinds()
    assert caplog.text.count("another program changed") == 2


@pytest.mark.parametrize("lock", [False, True, None])
def test_t_unx_145_the_warning_through_the_app(monkeypatch, caplog, lock):
    """The read of each second finds the change. A source with the lock, and a source that states none, gives no
    warning."""
    script = FakeScript(controls=(("exposure", True, False, -7), ("gain", True, False, 4), ("focus", True, False, 30)),
                        control_ranges=(("gain", 0, 255, 1, 0, True),), priority_record=lock,
                        control_at_frame=(("gain", False, 90, 150),))
    with capture_app(monkeypatch, [script], warm_up_frames=20) as app:
        camera_id = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(camera_id, exposure_mode="MANUAL", exposure=-7)])
        app.wait(lambda: app.status(camera_id)["controls"]["gain"]["value"] == 90, "the read of the change")
        items = [item for item in app.status(camera_id)["warnings"] if item["kind"] == "control_changed_by_other"]
        text = f"Camera {camera_id}: another program changed the gain."
        assert items == ([dict(kind="control_changed_by_other", camera_ids=[camera_id], control="gain", text=text)]
                         if lock is False else [])
        app.wait_clock(3)
        assert caplog.text.count(text) == (1 if lock is False else 0)
        assert app.state(camera_id) == "ready"


def changed_items(app, camera_id):
    return [item["control"] for item in app.status(camera_id)["warnings"] if item["kind"] == "control_changed_by_other"]


def test_t_unx_145_the_exposure_search_is_no_change_of_another_program(monkeypatch, caplog):
    """A camera in `AUTO` with no lock: each set of the search moves its exposure, and none is a change of another
    program."""
    script = FakeScript(controls=GAIN_20, control_ranges=(GAIN_RANGE,), brightness=DARK, priority_record=False)
    with capture_app(monkeypatch, [script]) as app:
        camera_id = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(camera_id, exposure_mode="AUTO")])
        assert app.status(camera_id)["exposure_search"]["count"] == 1
        exposures = [changes["exposure"].value for changes in app.factory.logs[camera_id].settings if "exposure" in changes]
        assert len(set(exposures)) >= 3, exposures
        app.wait_clock(3)
        assert changed_items(app, camera_id) == [] and "another program changed" not in caplog.text


def test_t_unx_145_a_reopen_starts_again(monkeypatch, caplog):
    """Another program changes the gain, and then a new size reopens the camera. The item goes, and the values of the
    earlier open are not compared with those of the new one."""
    script = FakeScript(modes=((1280, 720, 30, 1, "MJPG"), (1920, 1080, 30, 1, "MJPG")), priority_record=False,
                        controls=(("exposure", True, False, -7), ("gain", True, False, 4), ("focus", True, False, 30)))
    with capture_app(monkeypatch, [script], warm_up_frames=20) as app:
        camera_id = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(camera_id, exposure_mode="MANUAL", exposure=-7)])
        source = app.factory.sources[camera_id]
        source._controls["gain"][1:], source._controls["focus"][1:] = [False, 90], [False, 60]
        app.wait(lambda: changed_items(app, camera_id) == ["focus", "gain"], "the read of the changes")
        assert caplog.text.count("another program changed") == 2
        size = dict(width=1920, height=1080)
        assert app.apply([app.config(camera_id, exposure_mode="MANUAL", exposure=-7, **size)]).status_code == 200
        app.wait_state(camera_id, "ready")
        assert app.factory.sources[camera_id] is not source
        assert app.status(camera_id)["controls"]["gain"]["value"] == 4
        app.wait_clock(3)
        assert changed_items(app, camera_id) == [] and caplog.text.count("another program changed") == 2

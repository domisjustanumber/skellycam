# script-purpose: local-study (the RECORD priority on one real UVC camera of a Linux system, ADR-YJ9T)
"""The check of the RECORD priority (specs/unix-capture.md 4.13.1) on one real camera, and its dry run on the fake (ADR-YJ9T).

Run: `uv run python -B decisions/scripts/check_v4l2_record_priority.py --port 3-1 --usb-id 046d:085c --log FILE`.
`--part f` runs only the forced kill. `--dry-run` runs the same steps on the V4L2 fake of the tests and opens no camera.

It opens one camera: the one with this USB id at this USB port. It reads the two in sysfs just before each open of a
node. It refuses the Razer Kiyo Pro, a camera that streams, and a camera that a program of this user has open. Each stream
is MJPG 1280x720 at 30 fps. Each step is in the log, on the disk, before it runs. The first answer that is not as
expected stops the run (exit code 1). Ctrl+C, SIGTERM and SIGHUP also stop it, at the next step or frame.

Before the first part, the check reads each control and writes it into the log. At the end of the run, also after a stop,
it ends the camera process if one runs, and waits for the alternate setting 0. Then it reads each control again and puts
back what differs: the manual values first, and the auto modes last. No signal stops this restore. The value of a control
in an auto mode can move by itself, so such a difference is only in the log. When a control is not as before, or when the
alternate setting is not 0, the exit code is 1 and the log has the old values. SIGKILL of the check itself has no restore.

- a: no stream. RECORD on a video handle: `S_FMT` of the metadata node gives `EBUSY`, and passes after the close.
- b: the source streams for 20 s with one own live set. It has the lock, the metadata node and the camera stamps.
- c: in that stream, another process: `G_PRIORITY` gives 3, a set of the value that a control has now gives `EBUSY`, and
  `S_PRIORITY` gives `EBUSY`.
- d: after the close: priority 2, the alternate setting 0, no warning about the metadata node, and the same set passes.
- e: the source with no lock, 60 s in auto and 60 s in manual: the loop gives no warning about another program. The stamps
  are also from the camera. The part of the frames with a PTS in b, after the first fit of the camera clock, is not lower
  than here (-0.01), and that fit is at most 30 frames later.
- f: only when it is named. It ends the camera process with SIGKILL, and measures the time until a new handle reads
  priority 2. The alternate setting must be 0 before the next open. Then a new open.

Know this when you read a result:
- The product rounds the manual exposure of b and e to a log2 step, so the camera has another exposure value until the
  restore.
- The product sets the control `exposure_dynamic_framerate` to 0 and does not put it back. The restore of this check does.
- A camera whose gain moves in auto exposure can give a false stop at the own set of b and at the reads of e.

The parts a to e take about 3 minutes, and the part f about 20 s. The log has the USB port, the USB id, control values and
times. It has no serial and no name of a program.
"""

import argparse
import contextlib
import ctypes
import errno
import logging
import multiprocessing
import os
import re
import signal
import sys
import time
from multiprocessing import resource_tracker
from pathlib import Path

from skellycam.core.camera.capture.camera_loop import CONTROL_READ_INTERVAL_S
from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest, ControlSetting
from skellycam.core.camera.capture.v4l2 import abi, detect
from skellycam.core.camera.capture.v4l2.device import OPEN_FLAGS, ioctl
from skellycam.core.camera.capture.v4l2.source import V4L2Source, _streaming_interfaces
from skellycam.core.camera.config.camera_config import CameraConfig
from skellycam.tests.capture.camera_guard import KIYO_PRO, OnlyTheSet, Refused, port_and_id
from skellycam.tests.capture.hub_run import Files, files_of_the_run
from skellycam.tests.capture.test_camera_requests import bare_loop

WIDTH, HEIGHT, RATE = 1280, 720, 30
G_PRIORITY = 0x80045643  # `VIDIOC_G_PRIORITY`, `_IOR('V', 67, __u32)`: the product does not send it
FREE, RECORD = 2, 3
FLAG_GRABBED, FLAG_READ_ONLY, FLAG_WRITE_ONLY = 0x2, 0x4, 0x40
NO_VALUE_TYPES = (4, 5, 6, 7)  # a button, a 64-bit value, the title of a class, a text
CONTROL_IDS = (*range(abi.CID_BASE, abi.CID_BASE + 48), *range(abi.CID_CAMERA_BASE + 1, abi.CID_CAMERA_BASE + 40))
AUTO_IDS = (abi.CID_AUTO_WHITE_BALANCE, abi.CID_AUTOGAIN, abi.CID_EXPOSURE_AUTO, abi.CID_EXPOSURE_AUTO_PRIORITY,
            abi.CID_FOCUS_AUTO)
# a control that an auto mode moves -> (the control of that mode, its value for manual)
AUTO_OF = {abi.CID_EXPOSURE_ABSOLUTE: (abi.CID_EXPOSURE_AUTO, 1), abi.CID_GAIN: (abi.CID_AUTOGAIN, 0),
           abi.CID_FOCUS_ABSOLUTE: (abi.CID_FOCUS_AUTO, 0)}
HARMLESS_IDS = (abi.CID_BASE, abi.CID_BASE + 1, abi.CID_BASE + 2, abi.CID_GAIN)  # brightness, contrast, saturation, gain
ANSWER_LIMIT_S = 12.0
STOP_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
STREAM_S, NO_LOCK_S, NEW_OPEN_S = 20.0, 60.0, 5.0


class Stopped(Exception):
    """An answer is not as expected. The run does nothing more with the camera, but for the close of what is open."""


class StopSignals:
    """Ctrl+C, SIGTERM and SIGHUP. A signal is only written down, and `check` raises it at the next step or frame. So it
    cuts no call of the source, and it does not stop the restore, which calls no `check`."""

    def __init__(self):
        self.name, self._old = None, {}

    def __enter__(self):
        for number in STOP_SIGNALS:
            if signal.getsignal(number) is not signal.SIG_IGN:  # `nohup` ignores SIGHUP: it stays ignored
                self._old[number] = signal.signal(number, self._asked)
        return self

    def __exit__(self, *_):
        for number, old in self._old.items():
            signal.signal(number, old)

    def _asked(self, number, _frame):
        self.name = signal.Signals(number).name

    def check(self) -> None:
        if self.name is not None:
            raise Stopped(f"the signal {self.name}")


def find_camera(system, port: str, usb_id: str):
    """The camera at `port`, from sysfs only. `Refused` when it is not there or it has another USB id."""
    if usb_id == KIYO_PRO:
        raise Refused("this check never opens the Razer Kiyo Pro")
    found = [camera for camera in detect.scan(system, probe=False).cameras if port_and_id(camera) == (port, usb_id)]
    if len(found) != 1:
        raise Refused(f"{len(found)} cameras with the USB id {usb_id} are at the port {port}, and this check needs 1")
    return found[0]


class Raw:
    """Raw handles on the two nodes of the camera, one call for each method. `do` gives an errno as its name."""

    def __init__(self, system, port: str, usb_id: str):
        camera = find_camera(system, port, usb_id)
        self.system, self.v = system, abi.build(system.abi())
        self.paths, self.handles = dict(video=camera.path, meta=camera.meta_path), {}

    def do(self, name: str, *arguments):
        try:
            return getattr(self, name)(*arguments)
        except OSError as error:
            return errno.errorcode.get(error.errno, f"errno {error.errno}")

    def open(self, node: str) -> str:
        self.handles[node] = self.system.open(self.paths[node], OPEN_FLAGS)
        return "ok"

    def close(self, node: str) -> str:
        self.system.close(self.handles.pop(node))
        return "ok"

    def priority(self) -> int:
        value = ctypes.c_uint32()
        ioctl(self.system, self.handles["video"], G_PRIORITY, value)
        return value.value

    def take_record(self) -> str:
        ioctl(self.system, self.handles["video"], self.v.VIDIOC_S_PRIORITY, ctypes.c_uint32(RECORD))
        return "ok"

    def meta_format(self) -> str:
        wanted = self.v.v4l2_format(type=abi.BUF_TYPE_META_CAPTURE)
        wanted.fmt.meta.dataformat = abi.META_FMT_UVC
        ioctl(self.system, self.handles["meta"], self.v.VIDIOC_S_FMT, wanted)
        return "ok"

    def _control(self, request: int, ident: int, value: int = 0) -> int:
        item = self.v.v4l2_ext_control(id=ident)
        item.u.value = value
        ioctl(self.system, self.handles["video"], request, self.v.v4l2_ext_controls(
            which=abi.CTRL_WHICH_CUR_VAL, count=1, controls=ctypes.addressof(item)))
        return item.u.value

    def get(self, ident: int) -> int:
        return self._control(self.v.VIDIOC_G_EXT_CTRLS, ident)

    def set(self, ident: int, value: int) -> str:
        self._control(self.v.VIDIOC_S_EXT_CTRLS, ident, value)
        return "ok"

    def controls(self, idents=CONTROL_IDS) -> dict:
        """id -> (value, flags) of each control of `idents` that a program can set. None: its value cannot be read."""
        found = {}
        for ident in idents:
            query = self.v.v4l2_query_ext_ctrl(id=ident)
            try:
                ioctl(self.system, self.handles["video"], self.v.VIDIOC_QUERY_EXT_CTRL, query)
            except OSError as error:
                if error.errno != errno.EINVAL:  # EINVAL: the camera has no such control
                    raise
                continue
            if query.flags & (abi.CTRL_FLAG_DISABLED | FLAG_READ_ONLY | FLAG_WRITE_ONLY) or query.type in NO_VALUE_TYPES:
                continue
            value = self.do("get", ident)
            found[ident] = (value if isinstance(value, int) else None, query.flags)
        return found


def _raw_child(connection, make, port, usb_id):
    raw = Raw(OnlyTheSet(make(), {port: usb_id}), port, usb_id)
    connection.send("ready")
    with contextlib.suppress(EOFError):
        while True:
            connection.send(raw.do(*connection.recv()))


class Child:
    """A process of this check. An answer that does not come in time stops the run: a call hangs in the driver.

    A terminal sends Ctrl+C and SIGHUP to each process of the check. The child gets none of `STOP_SIGNALS`, from its first
    moment: it inherits the blocked signals. It ends when the check closes the pipe."""

    def __init__(self, target, *arguments):
        context = multiprocessing.get_context("spawn")
        self.connection, other = context.Pipe()
        self.process = context.Process(target=target, args=(other, *arguments), daemon=True)
        resource_tracker.ensure_running()  # its first start, in `start`, would unblock two of the signals
        earlier = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
        try:
            self.process.start()
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, earlier)  # a signal of this time comes now
        other.close()

    def answer(self, limit_s: float = ANSWER_LIMIT_S):
        if not self.connection.poll(limit_s):
            raise Stopped(f"no answer in {limit_s:g} s: a call hangs")
        try:
            return self.connection.recv()
        except EOFError:
            raise Stopped("the process of the check ended with no answer") from None

    def end(self) -> None:
        self.connection.close()  # the process sees it and ends: it closes its source, and the kernel its handles
        self.process.join(ANSWER_LIMIT_S)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(5)


class RawChild(Child):
    """`Raw` in another process: another program, for the kernel."""

    def __init__(self, make, port, usb_id):
        super().__init__(_raw_child, make, port, usb_id)
        self.answer(30)

    def do(self, name: str, *arguments):
        self.connection.send((name, *arguments))
        return self.answer()


def _camera_child(connection, make, port, usb_id):
    system = OnlyTheSet(make(), {port: usb_id})
    source = V4L2Source(system=system)
    try:
        source.open(request_for(find_camera(system, port, usb_id)))
        own_set(source)
        for _ in range(RATE):
            source.read_frame(5.0)
        connection.send({key: source.diagnostics()[key] for key in ("priority_record", "meta_node", "fail_code")})
        while not connection.poll(0):  # until SIGKILL, or until the check stops and closes its end
            source.read_frame(5.0)
    except CaptureFailure as failure:
        connection.send(dict(failure=failure.reason))
    finally:
        source.close()


class NoLock(V4L2Source):
    """The source of a system with no lock. No other program changes a control, so each warning is false."""

    def _take_priority(self, video) -> None:
        self.priority_record = False


def request_for(camera) -> CaptureRequest:
    return CaptureRequest(camera.camera_id, WIDTH, HEIGHT, float(RATE))


def own_set(source):
    """One live set, of the value that the control has now: (name, value, the read-back). Its auto mode goes off."""
    now = source.set_controls({})
    name = next((name for name in ("gain", "exposure") if name in now and now[name].present), None)
    if name is None:
        return None
    return name, now[name].value, source.set_controls({name: ControlSetting(auto=False, value=now[name].value)})[name]


class Warnings(logging.Handler):
    """The warnings of the product during the run, also in the log."""

    def __init__(self, files):
        super().__init__(logging.WARNING)
        self.files, self.texts = files, []

    def emit(self, record):
        self.texts.append(record.getMessage())
        with contextlib.suppress(Exception):  # this runs in a call of the product: a full disk must not cut it
            self.files.log(f"warning of the product: {self.texts[-1]}")


class Check:
    """The steps. `make` gives the system in each process; `raw` and `camera_process` are changed by the dry run."""

    def __init__(self, files, make, port, usb_id, *, scale: float = 1.0, proc: str | None = "/proc"):
        self.files, self.make, self.port, self.usb_id, self.scale, self.proc = files, make, port, usb_id, scale, proc
        self.system = OnlyTheSet(make(), {port: usb_id})
        self.camera = find_camera(self.system, port, usb_id)
        self.streams = _streaming_interfaces(self.system, self.camera.usb_dir)
        self.source, self.children, self.warnings = None, [], Warnings(files)
        self.signals, self.restoring = StopSignals(), False
        self.old = None  # id -> (value, flags) of each control before the first part

    # ----- the tools of the steps -----

    def say(self, text: str) -> None:
        """One line of the log. It is also the place where a signal stops the run, but not in the restore."""
        if self.restoring:
            with contextlib.suppress(Exception):  # a full disk must not stop the restore
                self.files.log(text)
            return
        self.files.log(text)
        self.signals.check()

    def step(self, what: str, expected, action, *arguments):
        """Log the step, run it, log its answer. `expected`: the answer, or a function that tells if an answer is good."""
        self.say(f"next: {what}")
        got = action(*arguments)
        self.say(f"  got: {got}")
        if not (expected(got) if callable(expected) else got == expected):
            raise Stopped(f"{what}: the answer is {got}" + ("" if callable(expected) else f", not {expected}"))
        return got

    def raw(self):
        self.children.append(RawChild(self.make, self.port, self.usb_id))
        return self.children[-1]

    def camera_process(self):
        self.children.append(Child(_camera_child, self.make, self.port, self.usb_id))
        return self.children[-1]

    def alternate_setting(self) -> str | None:
        return self.system.read_text(f"{self.streams[0]}/bAlternateSetting")

    def wait_for(self, read, wanted, limit_s: float) -> dict:
        """Read until the answer is `wanted`, for at most `limit_s`."""
        start = time.perf_counter()
        while (got := read()) != wanted and time.perf_counter() - start < limit_s:
            time.sleep(0.01)
        return dict(got=got, after_ms=round((time.perf_counter() - start) * 1000, 1))

    def open_source(self, source_class, what: str):
        self.step("the alternate setting before the open", "0", self.alternate_setting)
        self.source = source_class(system=self.system)

        def opened():
            mode = self.source.open(request_for(self.camera))
            return mode.width, mode.height, mode.fps_num / mode.fps_den, mode.format
        self.step(f"open the source {what}: MJPG {WIDTH}x{HEIGHT} at {RATE} fps", (WIDTH, HEIGHT, RATE, "MJPG"), opened)
        return self.source

    def stream(self, seconds: float, each_read=None) -> int:
        """Take the frames for `seconds`. `each_read` runs at the interval of the control reads of the loop."""
        end = time.perf_counter() + seconds * self.scale
        frames, interval = 0, CONTROL_READ_INTERVAL_S * self.scale
        next_read = time.perf_counter() + interval
        while time.perf_counter() < end:
            self.signals.check()
            if self.source.read_frame(5.0) is None:
                raise Stopped("no frame in 5 s")
            frames += 1
            if each_read is not None and time.perf_counter() >= next_read:
                each_read()
                next_read += interval
        return frames

    def close_source(self) -> None:
        def closed():
            self.source.close()
            data = self.source.diagnostics()
            return {key: data[key] for key in ("restore_ok", "failed_calls", "usb_alt_left", "busy_call")}
        self.step("close the source", dict(restore_ok=True, failed_calls=0, usb_alt_left=0, busy_call=None), closed)
        self.source = None

    def stamps(self, part: str, **expected) -> tuple[float, int]:
        """Check the kind of the stamps. Gives the part of the frames with a PTS, and the count of the frames before the
        first fit of the camera clock. These have no stamp in each open, so the part does not count them: b is shorter
        than e, and they are a larger part of it."""
        data = self.source.diagnostics()
        expected = dict(expected, meta_node=True, ts_kind="camera", ts_kind_reason="fit", fail_code=None)
        self.step(f"{part}: the lock, the metadata node and the kind of the time stamps", expected,
                  lambda: {key: data[key] for key in expected})
        after_fit = data["pts_frames"] + data["pts_missing"] + data["pts_out_of_window"]
        share, before_fit = data["pts_frames"] / max(1, after_fit), data["frames"] - after_fit
        self.say(f"{part}: frames {data['frames']}, pts_frames {data['pts_frames']}; {before_fit} frames before the first "
                 f"fit; the part with a PTS after it {share:.4f}")
        return share, before_fit

    def read_controls(self, raw, what: str) -> dict:
        self.say(f"next: {what}")
        got = raw.do("controls")
        if not isinstance(got, dict):
            raise Stopped(f"{what}: the answer is {got}")
        self.say("  got (id=value/flags): " + shown(got))
        return got

    # ----- the parts -----

    def before(self) -> None:
        if self.camera.meta_path is None or len(self.streams) != 1:
            raise Refused(f"the check needs a metadata node and 1 video stream, and the device has {len(self.streams)}")
        self.step("the alternate setting", "0", self.alternate_setting)
        self.step("programs of this user that have a node of the camera open", 0, self.programs)

    def programs(self) -> int:
        nodes, found = {self.camera.path, self.camera.meta_path}, set()
        for link in Path(self.proc).glob("[0-9]*/fd/*") if self.proc else ():
            with contextlib.suppress(OSError):
                if os.readlink(link) in nodes:
                    found.add(link.parent.parent.name)
        return len(found)

    def write_down(self) -> None:
        raw = self.raw()
        self.step("open the video node", "ok", raw.do, "open", "video")
        self.old = self.read_controls(raw, "write down each control")
        self.step("close the video node", "ok", raw.do, "close", "video")

    def part_a(self) -> None:
        raw = self.raw()
        self.step("a: open the video node", "ok", raw.do, "open", "video")
        self.step("a: open the metadata node", "ok", raw.do, "open", "meta")
        self.step("a: G_PRIORITY", FREE, raw.do, "priority")
        self.step("a: S_PRIORITY RECORD on the video node", "ok", raw.do, "take_record")
        self.step("a: S_FMT of the metadata node under the lock", "EBUSY", raw.do, "meta_format")
        self.step("a: close the video node", "ok", raw.do, "close", "video")
        self.step("a: S_FMT of the metadata node with no lock", "ok", raw.do, "meta_format")
        self.step("a: close the metadata node", "ok", raw.do, "close", "meta")

    def parts_b_to_d(self) -> tuple[float, int]:
        source = self.open_source(V4L2Source, "with the lock")
        self.say(f"b: stream for {STREAM_S:g} s, with one own live set in the middle")
        frames = self.stream(STREAM_S / 2)
        self.step("b: an own live set of the value that the control has now",
                  lambda got: got is None or (got[2].value == got[1] and not got[2].auto), own_set, source)
        frames += self.stream(STREAM_S / 2)
        self.say(f"b: {frames} frames")
        stamps = self.stamps("b", priority_record=True)
        other = self.raw()
        self.step("c: another process opens the video node", "ok", other.do, "open", "video")
        self.step("c: G_PRIORITY", RECORD, other.do, "priority")
        controls = self.step("c: the controls", lambda got: isinstance(got, dict) and got, other.do, "controls", HARMLESS_IDS)
        ident = next((one for one in HARMLESS_IDS if one in controls
                      and controls[one][0] is not None
                      and not controls[one][1] & (abi.CTRL_FLAG_INACTIVE | FLAG_GRABBED)), None)
        if ident is None:
            raise Stopped("c: the camera has no brightness, contrast, saturation or gain to set")
        now = self.step(f"c: the value of the control {ident:#x}", lambda got: isinstance(got, int), other.do, "get", ident)
        self.step(f"c: S_EXT_CTRLS of {ident:#x} to its own value {now}", "EBUSY", other.do, "set", ident, now)
        self.step("c: S_PRIORITY RECORD", "EBUSY", other.do, "take_record")
        self.step("c: close the video node", "ok", other.do, "close", "video")
        self.stream(1.0)
        self.close_source()
        self.step("d: open a new handle", "ok", other.do, "open", "video")
        self.step("d: G_PRIORITY", FREE, other.do, "priority")
        self.step("d: the alternate setting", "0", self.alternate_setting)
        self.step("d: the warnings about the metadata node", [],
                  lambda: [text for text in self.warnings.texts if "metadata node" in text])
        now = self.step(f"d: the value of {ident:#x}", lambda got: isinstance(got, int), other.do, "get", ident)
        self.step(f"d: S_EXT_CTRLS of {ident:#x} to its own value {now}", "ok", other.do, "set", ident, now)
        self.step(f"d: the value of {ident:#x} after it", now, other.do, "get", ident)
        self.step("d: close the handle", "ok", other.do, "close", "video")
        return stamps

    def part_e(self, with_lock: tuple[float, int]) -> None:
        source = self.open_source(NoLock, "with no lock")
        loop = bare_loop(CameraConfig(camera_id="a1b2"))
        loop.source = source
        ranges = source.control_ranges()

        def read(changes=None):
            state = source.set_controls(changes or {})
            loop._publish_controls(state)
            self.say("  " + ", ".join(
                f"{name} {'auto' if one.auto else 'manual'} {one.value}" for name, one in state.items() if one.present))
            if items := loop.status.warning_items("camera_warnings"):
                raise Stopped(f"e: a false warning: {[item['text'] for item in items]}")
            return state
        for auto in (True, False):
            state = source.set_controls({})
            changes = {name: ControlSetting(auto=auto, value=None if auto else state[name].value)
                       for name in ("exposure", "gain", "focus")
                       if name in state and state[name].present and (not auto or ranges[name][4])}
            self.say(f"next: e: {NO_LOCK_S:g} s in {'auto' if auto else 'manual'}: {', '.join(changes) or 'no control'}")
            for name, change in changes.items():
                loop._own_set(name)
                read({name: change})
            self.stream(NO_LOCK_S, read)
        share, before_fit = self.stamps("e", priority_record=False)
        self.step("e: the part of the frames with a PTS and the frames before the first fit: with the lock "
                  f"{with_lock[0]:.4f} and {with_lock[1]}, with no lock {share:.4f} and {before_fit}", True,
                  lambda: with_lock[0] >= share - 0.01 and with_lock[1] <= before_fit + RATE)
        self.close_source()

    def part_f(self) -> None:
        raw = self.raw()
        self.step("f: a camera process opens the source and streams",
                  dict(priority_record=True, meta_node=True, fail_code=None), lambda: self.camera_process().answer(40))
        camera = self.children[-1].process
        self.step("f: open another handle", "ok", raw.do, "open", "video")
        self.step("f: G_PRIORITY", RECORD, raw.do, "priority")
        self.step("f: close it", "ok", raw.do, "close", "video")

        def kill():
            start = time.perf_counter()
            camera.kill()
            opened = raw.do("open", "video")
            found = self.wait_for(lambda: raw.do("priority"), FREE, 10.0)
            return dict(opened=opened, priority=found["got"], after_ms=round((time.perf_counter() - start) * 1000, 1))
        self.step("f: SIGKILL of the camera process, a new handle, and the time until it reads priority 2",
                  lambda got: (got["opened"], got["priority"]) == ("ok", FREE), kill)
        camera.join(5)
        self.step("f: the alternate setting goes to 0", lambda got: got["got"] == "0",
                  self.wait_for, self.alternate_setting, "0", 5.0)
        self.step("f: close the handle", "ok", raw.do, "close", "video")
        source = self.open_source(V4L2Source, "after the kill")
        self.step("f: the lock", True, lambda: source.priority_record)
        self.stream(NEW_OPEN_S)
        self.close_source()

    # ----- the restore -----

    def end(self) -> bool:
        """Close what is open, end each process of the check, and put the controls back. True: they are as before."""
        source, self.source = self.source, None
        if source is not None:
            self.say("next: close the source after the stop; it puts its controls back")
            try:
                source.close()  # a source with a hung call gets no other call: this returns at once
            except Exception as failure:
                self.say(f"the close failed: {getattr(failure, 'reason', failure)}")
        self.end_children()
        if self.old is None:
            return True  # no part started
        for _ in range(2):  # the second time for a set that failed one time
            try:
                if self.put_back():
                    return True
            except Exception as error:
                self.say(f"the restore: {type(error).__name__}: {error}")
            finally:
                self.end_children()
        self.say(f"NOT each control is as before. The old values (id=value/flags): {shown(self.old)}")
        return False

    def end_children(self) -> None:
        while self.children:
            try:
                self.children.pop().end()
            except Exception as error:
                self.say(f"the end of a process of the check: {type(error).__name__}: {error}")

    def put_back(self) -> bool:
        """Read each control, and put back what differs from `old`: the manual values first, then the auto modes. A failed
        set does not stop the others."""
        self.say("next: the restore waits for the alternate setting 0")
        alt = self.wait_for(self.alternate_setting, "0", 10.0)
        self.say(f"  got: {alt}")
        if alt["got"] != "0":
            raise Stopped(f"the alternate setting is {alt['got']}, so the restore opens no node")
        raw, old = self.raw(), self.old
        if (opened := raw.do("open", "video")) != "ok":
            raise Stopped(f"the open of the video node gives {opened}")

        def put(ident, value):
            self.say(f"next: set {ident:#x} to {value}")
            self.say(f"  got: {raw.do('set', ident, value)}")

        def different(now):
            return [ident for ident, (value, _) in sorted(old.items())
                    if value is not None and now.get(ident, (None, 0))[0] != value]

        def in_auto(ident) -> bool:
            mode, manual = AUTO_OF.get(ident, (None, None))
            return mode in old and old[mode][0] not in (None, manual)
        now = self.read_controls(raw, "read each control again")
        if changed := different(now):
            values = [ident for ident in changed if ident not in AUTO_IDS]
            modes = {AUTO_OF[ident][0]: AUTO_OF[ident][1] for ident in values if in_auto(ident)}
            for mode, manual in modes.items():  # an auto mode holds its value: off for the set, and then as before
                if now.get(mode, (None, 0))[0] != manual:
                    put(mode, manual)
            for ident in values:
                if in_auto(ident) or not old[ident][1] & abi.CTRL_FLAG_INACTIVE:
                    put(ident, old[ident][0])
            for mode in AUTO_IDS:
                if mode in changed or mode in modes:
                    put(mode, old[mode][0])
            changed = different(self.read_controls(raw, "read each control after the restore"))
        # the auto exposure of a camera can move its gain
        moves = {ident for ident in changed if in_auto(ident) or old[ident][1] & abi.CTRL_FLAG_INACTIVE
                 or (ident == abi.CID_GAIN and in_auto(abi.CID_EXPOSURE_ABSOLUTE))}
        self.say(f"the controls that are not as before: {[f'{ident:#x}' for ident in changed if ident not in moves]}; "
                 f"that an auto mode can move: {[f'{ident:#x}' for ident in sorted(moves)]}")
        self.say(f"  close the video node: {raw.do('close', 'video')}")
        return set(changed) <= moves

    # ----- the run -----

    def run(self, part: str) -> int:
        product = logging.getLogger("skellycam")
        product.addHandler(self.warnings)
        passed = back = False
        try:
            with self.signals:
                try:
                    self.say(f"START part {part}: the USB id {self.usb_id} at the port {self.port}")
                    self.before()
                    self.write_down()
                    if part == "f":
                        self.part_f()
                    else:
                        self.part_a()
                        self.part_e(self.parts_b_to_d())
                    passed = True
                except BaseException as error:
                    self.restoring = True
                    self.say(f"STOPPED: {getattr(error, 'reason', None) or f'{type(error).__name__}: {error}'}")
                    if not isinstance(error, (Stopped, CaptureFailure, OSError)):
                        raise
                finally:
                    self.restoring = True
                    back = self.end()
                    if self.signals.name is not None:
                        self.say(f"the signal {self.signals.name} came; the restore ran to its end")
        finally:
            product.removeHandler(self.warnings)
        if passed and back:
            self.say(f"PASSED part {part}")
            return 0
        self.say("STOPPED: see the lines above" if back else "STOPPED: a control is not as before")
        return 1


def shown(controls: dict) -> str:
    return ", ".join(f"{ident:#x}={'?' if value is None else value}/{flags:#x}"
                     for ident, (value, flags) in sorted(controls.items()))


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", required=True, help="the USB port of the camera, for example 3-1.2")
    parser.add_argument("--usb-id", required=True, help="its USB id, for example 046d:085c")
    parser.add_argument("--log", required=True, help="the log: a file on a disk, outside the repository")
    parser.add_argument("--part", choices=("a-e", "f"), default="a-e", help="f: only the forced kill")
    parser.add_argument("--dry-run", action="store_true", help="on the fake: no camera is opened")
    asked = parser.parse_args(arguments)
    usb_id = asked.usb_id.lower()
    try:
        if not re.fullmatch("[0-9a-f]{4}:[0-9a-f]{4}", usb_id):
            raise Refused(f"{asked.usb_id} is no USB id")
        if usb_id == KIYO_PRO:
            raise Refused("this check never opens the Razer Kiyo Pro")
        if asked.dry_run:
            check = dry(Check(Files(Path(f"{asked.log}.json"), Path(asked.log)), dry_system, asked.port, usb_id,
                              scale=0.1, proc=None))
        else:
            files = files_of_the_run(dict(SKELLYCAM_HARDWARE_RESULTS=f"{asked.log}.json", SKELLYCAM_HARDWARE_LOG=asked.log))
            check = Check(files, detect.real_system, asked.port, usb_id)
        result = check.run(asked.part)
    except Refused as refused:
        print(f"REFUSED: {refused}")
        return 2
    with contextlib.suppress(OSError):  # the terminal is closed
        print(f"{'PASSED' if result == 0 else 'STOPPED'}: see {asked.log}")
    return result


# ----- the dry run -----

_dry = None


def dry_system():
    """The fake with one camera at the port 3-1 with the USB id 046d:085c. One for each process, with its feeder."""
    global _dry
    from skellycam.tests.capture.fake_v4l2 import FakeCamera, FakeV4L2System
    from skellycam.tests.capture.test_v4l2_shared_loop import Feeder

    if _dry is None:
        camera = FakeCamera(0, port="3-1", serial="S1").with_controls(focus=True, dynamic_framerate=1)
        _dry = FakeV4L2System(camera)
        _dry.feeder = Feeder(_dry, camera)
    return _dry


class DryRaw:
    """`Raw` in this process. The kernel tells programs apart by their handles, as the fake does."""

    def __init__(self, check):
        self.raw = Raw(check.system, check.port, check.usb_id)

    def do(self, name, *arguments):
        return self.raw.do(name, *arguments)

    def end(self):
        for node in list(self.raw.handles):
            self.raw.do("close", node)


class DryCamera:
    """The camera process in this process. `kill` does what the kernel does at its end."""

    def __init__(self, check):
        self.fake, earlier = check.make(), set(check.make().handles)
        self.source, self.process = V4L2Source(system=check.system), self
        self.source.open(request_for(check.camera))
        own_set(self.source)
        self.own = set(self.fake.handles) - earlier

    def answer(self, limit_s):
        return {key: self.source.diagnostics()[key] for key in ("priority_record", "meta_node", "fail_code")}

    def kill(self):
        self.source._stop.set()
        self.source._thread.join(2)
        self.source._hung = True  # the process is gone: no other call of it
        self.fake.end_process(*self.own)

    def join(self, limit_s):
        pass

    def end(self):
        if not self.source._hung:
            self.kill()


def dry(check):
    check.raw = lambda: check.children.append(DryRaw(check)) or check.children[-1]
    check.camera_process = lambda: check.children.append(DryCamera(check)) or check.children[-1]
    return check


if __name__ == "__main__":
    sys.exit(main())

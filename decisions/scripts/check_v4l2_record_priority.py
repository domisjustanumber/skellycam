# script-purpose: local-study (the RECORD priority on one real UVC camera of a Linux system, ADR-YJ9T)
"""The check of the RECORD priority (specs/unix-capture.md 4.13.1) on one real camera, and its dry run on the fake (ADR-YJ9T).

Run: `uv run python -B decisions/scripts/check_v4l2_record_priority.py --port 3-1 --usb-id 046d:085c --log FILE`.
`--part f` runs only the forced kill. `--dry-run` runs the same steps on the V4L2 fake of the tests and opens no camera.

It opens one camera: the one with this USB id at this USB port. It reads the two in sysfs just before each open of a
node. It refuses the Razer Kiyo Pro, a camera that streams, and a camera that a program of this user has open. Each stream
is MJPG 1280x720 at 30 fps. Each step is in the log, on the disk, before it runs. The first answer that is not as
expected stops the run (exit code 1); the source is then closed, and it puts its controls back.

- a: no stream. RECORD on a video handle: `S_FMT` of the metadata node gives `EBUSY`, and passes after the close.
- b: the source streams for 20 s with one own live set. It has the lock, the metadata node and the camera stamps.
- c: in that stream, another process: `G_PRIORITY` gives 3, a set of the value that a control has now gives `EBUSY`, and
  `S_PRIORITY` gives `EBUSY`.
- d: after the close: priority 2, the alternate setting 0, no warning about the metadata node, and the same set passes.
- e: the source with no lock, 60 s in auto and 60 s in manual: the loop gives no warning about another program. The part of
  the frames with no PTS in b is not higher than here (+0.01).
- f: only when it is named. It writes down each control, ends the camera process with SIGKILL, and measures the time until a
  new handle reads priority 2. The alternate setting must be 0 before the next open. Then a new open, and the values back.

The log has the USB port, the USB id, control values and times. It has no serial and no name of a program.
"""

import argparse
import contextlib
import ctypes
import errno
import logging
import multiprocessing
import os
import re
import sys
import time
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
HARMLESS_IDS = (abi.CID_BASE, abi.CID_BASE + 1, abi.CID_BASE + 2, abi.CID_GAIN)  # brightness, contrast, saturation, gain
ANSWER_LIMIT_S = 12.0
STREAM_S, NO_LOCK_S, NEW_OPEN_S = 20.0, 60.0, 5.0


class Stopped(Exception):
    """An answer is not as expected. The run does nothing more with the camera, but for the close of what is open."""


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
    """A process of this check. An answer that does not come in time stops the run: a call hangs in the driver."""

    def __init__(self, target, *arguments):
        context = multiprocessing.get_context("spawn")
        self.connection, other = context.Pipe()
        self.process = context.Process(target=target, args=(other, *arguments), daemon=True)
        self.process.start()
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
        self.files.log(f"warning of the product: {self.texts[-1]}")


class Check:
    """The steps. `make` gives the system in each process; `raw` and `camera_process` are changed by the dry run."""

    def __init__(self, files, make, port, usb_id, *, scale: float = 1.0, proc: str | None = "/proc"):
        self.files, self.make, self.port, self.usb_id, self.scale, self.proc = files, make, port, usb_id, scale, proc
        self.system = OnlyTheSet(make(), {port: usb_id})
        self.camera = find_camera(self.system, port, usb_id)
        self.streams = _streaming_interfaces(self.system, self.camera.usb_dir)
        self.source, self.children, self.warnings = None, [], Warnings(files)

    # ----- the tools of the steps -----

    def step(self, what: str, expected, action, *arguments):
        """Log the step, run it, log its answer. `expected`: the answer, or a function that tells if an answer is good."""
        self.files.log(f"next: {what}")
        got = action(*arguments)
        self.files.log(f"  got: {got}")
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

    def missing(self) -> float:
        """The part of the frames with no PTS."""
        data = self.source.diagnostics()
        return round((data["pts_missing"] or 0) / max(1, data["frames"]), 4)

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

    def parts_b_to_d(self) -> float:
        source = self.open_source(V4L2Source, "with the lock")
        self.files.log(f"b: stream for {STREAM_S:g} s, with one own live set in the middle")
        frames = self.stream(STREAM_S / 2)
        self.step("b: an own live set of the value that the control has now",
                  lambda got: got is None or (got[2].value == got[1] and not got[2].auto), own_set, source)
        frames += self.stream(STREAM_S / 2)
        data, missing = source.diagnostics(), self.missing()
        self.files.log(f"b: {frames} frames, the part with no PTS {missing}")
        self.step("b: the lock, the metadata node and the kind of the time stamps",
                  dict(priority_record=True, meta_node=True, ts_kind="camera", ts_kind_reason="fit", fail_code=None),
                  lambda: {key: data[key] for key in ("priority_record", "meta_node", "ts_kind", "ts_kind_reason",
                                                      "fail_code")})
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
        return missing

    def part_e(self, missing_with_lock: float) -> None:
        source = self.open_source(NoLock, "with no lock")
        loop = bare_loop(CameraConfig(camera_id="a1b2"))
        loop.source = source
        ranges = source.control_ranges()

        def read(changes=None):
            state = source.set_controls(changes or {})
            loop._publish_controls(state)
            self.files.log("  " + ", ".join(
                f"{name} {'auto' if one.auto else 'manual'} {one.value}" for name, one in state.items() if one.present))
            if items := loop.status.warning_items("camera_warnings"):
                raise Stopped(f"e: a false warning: {[item['text'] for item in items]}")
            return state
        for auto in (True, False):
            state = source.set_controls({})
            changes = {name: ControlSetting(auto=auto, value=None if auto else state[name].value)
                       for name in ("exposure", "gain", "focus")
                       if name in state and state[name].present and (not auto or ranges[name][4])}
            self.files.log(f"next: e: {NO_LOCK_S:g} s in {'auto' if auto else 'manual'}: {', '.join(changes) or 'no control'}")
            for name, change in changes.items():
                loop._own_set(name)
                read({name: change})
            self.stream(NO_LOCK_S, read)
        missing = self.missing()
        self.step(f"e: the part of the frames with no PTS: {missing_with_lock} with the lock, {missing} with no lock", True,
                  lambda: missing_with_lock <= missing + 0.01)
        self.close_source()

    def part_f(self) -> None:
        raw = self.raw()
        self.step("f: open the video node", "ok", raw.do, "open", "video")
        before = self.step("f: write down each control (id: value, flags)", lambda got: isinstance(got, dict),
                           raw.do, "controls")
        self.step("f: close the video node", "ok", raw.do, "close", "video")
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
        self.step("f: open the video node", "ok", raw.do, "open", "video")
        self.put_back(raw, before)
        self.step("f: close the video node", "ok", raw.do, "close", "video")

    def put_back(self, raw, before: dict) -> None:
        """The values of before the kill: the manual values first, then the auto modes. A value that an auto mode moves is
        not set."""
        def read():
            return self.step("f: read each control", lambda got: isinstance(got, dict) and got.keys() == before.keys(),
                             raw.do, "controls")
        now = read()
        for ident in sorted(before, key=lambda one: (one in AUTO_IDS, one)):
            if now[ident][0] != before[ident][0] and before[ident][0] is not None and (
                    not now[ident][1] & abi.CTRL_FLAG_INACTIVE):
                self.step(f"f: put {ident:#x} back from {now[ident][0]} to {before[ident][0]}", "ok",
                          raw.do, "set", ident, before[ident][0])
        now = read()
        left = {f"{ident:#x}": (now[ident][0], before[ident][0]) for ident in before if now[ident][0] != before[ident][0]}
        self.files.log(f"f: (now, before) of each control that is not as before; an auto mode can move a value: {left}")
        self.step("f: the auto modes that are not as before", [],
                  lambda: [f"{ident:#x}" for ident in AUTO_IDS if ident in before and now[ident][0] != before[ident][0]])

    # ----- the run -----

    def run(self, part: str) -> int:
        product = logging.getLogger("skellycam")
        product.addHandler(self.warnings)
        try:
            self.files.log(f"START part {part}: the USB id {self.usb_id} at the port {self.port}")
            self.before()
            if part == "f":
                self.part_f()
            else:
                self.part_a()
                self.part_e(self.parts_b_to_d())
            self.files.log(f"PASSED part {part}")
            return 0
        except (Stopped, CaptureFailure, OSError) as error:
            self.files.log(f"STOPPED: {getattr(error, 'reason', error)}")
            return 1
        except BaseException as error:
            self.files.log(f"STOPPED: {type(error).__name__}: {error}")
            raise
        finally:
            self.end()
            product.removeHandler(self.warnings)

    def end(self) -> None:
        """Close what is open. A source with a hung call gets no other call: its `close` returns at once."""
        source, self.source = self.source, None
        try:
            if source is not None:
                self.files.log("next: close the source after the stop; it puts its controls back")
                source.close()
        except CaptureFailure as failure:
            self.files.log(f"the close failed: {failure.reason}")
        finally:
            for child in self.children:
                child.end()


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
        Feeder(_dry, camera)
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

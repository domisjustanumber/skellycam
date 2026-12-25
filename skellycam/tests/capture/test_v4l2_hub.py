r"""T-UNX-142 (specs/unix-capture.md 6.3): the hub test, with the cameras that run at USB 2 speed behind one USB hub.

The dry part runs the code of `hub_run.py` on the V4L2 fake, through the app. It needs no camera.

The hardware part has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user, at
1280x720 and 30 fps only. One pytest call runs one part; a call with more parts is refused. For example, for B1:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HARDWARE_RESULTS=<file>.jsonl uv run pytest \
        "skellycam/tests/capture/test_v4l2_hub.py::test_t_unx_142_the_hub_run[B1]"

| Part | What it does | About (A and B: measured with 3 cameras; the others: an estimate) |
|---|---|---|
| A1 to A6 | One camera alone, 3 times. A1 is the camera a, and so on; a part with no camera is skipped | 26 s each |
| B1, B2 | All cameras at once, 5 times | 50 s each |
| C1 to C6 | One order of the cameras by joins, 2 times | 75 s each |
| D1, D2 | After a refusal: unselect a running camera and retry the refused one, in one request (D1) or two (D2), 2 times | 50 s each |
| E1 | All cameras at once, then the close, 3 times | 45 s |
| F1 | The USB 3 camera of the hub with no other camera, 5 times, with 6 s of frames. It needs `SKELLYCAM_HUB_USB3=1` | 70 s |

C and D need three cameras; with two, they are skipped with the reason, and A, B, E1 and F1 run. F1
needs no camera at USB 2 speed.

- `SKELLYCAM_HARDWARE_RESULTS`: the file of the results, one JSON object in each line. It must be set, on a disk (not
  tmpfs) and outside each git repository. Use one file for all parts of a session: the stop rule reads it.
- `SKELLYCAM_HARDWARE_LOG`: the log (default: the results file with `.log` added), with the same rules. It gets a line
  before each open.
- `SKELLYCAM_HUB_PORT`: the hub, for example `1-2`. The default is the hub with the most cameras at USB 2 speed.
- `SKELLYCAM_HUB_USB3=1`: B1 and B2 also start the cameras behind the USB 3 half of the same hub. They must run and must
  not lose a frame. F1 starts only these.
- `SKELLYCAM_HARDWARE_HOLD`: parts of camera names or models (for example `ov9281`), with commas: these cameras are not
  in the test. A part that matches no camera refuses the run.

Each camera that is not in the test, and always the Razer Kiyo Pro and the generic camera, stays closed. With
`SKELLYCAM_HARDWARE_OPEN_KIYO_PRO` set, no part starts: that open is for T-UNX-135 only. The test does
not start when the hub has fewer than two cameras of the test or an unknown model, when a camera behind the hub streams,
or when another program has a camera of the test open. It takes no frame out of the app.

**The rows.** Each start and each look has `rows` for each camera: [number, `sequence`, time in ns, arrival in ns, size].
They are the 3 buffers on each side of a damaged buffer (negative size) and of a buffer that comes less than half a period
after the one before it, by the time or by the arrival. Two buffers of one frame would show there: two times close
together, and two sizes that are one frame together. After a blocked read, only the arrivals are close together. For
this, a camera process of the test keeps 256 rows, and the product keeps 64.

A camera that fails with `rate-high` (too many frames) is a problem: the part goes on, and pytest fails at its end.

**After a stop.** A part stops when a camera is dead, fails for another reason than `ENOSPC` or its rate, is ended by
force, keeps its USB reservation 5 s after the close, or does not restore its controls. The results then have a line
`stopped`. After a freeze or a kill, the line `end` of the part is missing. No later part starts with that file. Ctrl-C
also writes `stopped`, in a run with no fault too. Look at the cameras first. After a kept reservation, replug that
camera, or stream it with another program: until its alternate setting is 0, the next part is refused again. Then a
person clears the stop with a new line:

    printf '\n{"kind": "cleared", "reason": "<what was checked>"}\n' >> <file>.jsonl

A part holds a lock on the results file, so a second run with that file does not start.
"""

import errno
import json
import multiprocessing
import os
import pickle
import signal
import subprocess
import sys
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest

from skellycam.core.camera_group.camera_group import CameraGroup
from skellycam.core.camera.capture import camera_loop
from skellycam.core.camera.capture import source as capture_source
from skellycam.core.camera.capture.source import CaptureFailure, CaptureRequest
from skellycam.core.camera.capture.v4l2 import abi, detect
from skellycam.tests.capture import capture_hardware, hub_run, run_linux, run_platform
from skellycam.tests.capture.camera_guard import KIYO_PRO_SETTING, OnlyTheSet, guard, refuse_the_kiyo_pro
from skellycam.tests.capture.capture_hardware import HardwareApp
from skellycam.tests.capture.fake_v4l2 import USB_ROOT, FakeCamera, FakeV4L2System
from skellycam.tests.capture.hub_run import Files, Refused, Stopped
from skellycam.tests.capture.test_v4l2_shared_loop import Feeder, V4L2AppFactory, v4l2_app

ON_LINUX = pytest.mark.skipif(sys.platform != "linux", reason="the hub test runs on Linux")
HELD_NAMES = [part.strip().lower() for part in os.environ.get("SKELLYCAM_HARDWARE_HOLD", "").split(",") if part.strip()]


@pytest.fixture(autouse=True)
def the_linux_parts(monkeypatch):
    """The cameras here are fakes of V4L2, on each system."""
    monkeypatch.setitem(run_platform.MODULES, sys.platform, "run_linux")


@pytest.mark.camera_hardware
@ON_LINUX
@pytest.mark.parametrize("part", hub_run.PARTS)
def test_t_unx_142_the_hub_run(monkeypatch, request, part):
    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        hub_run.one_part(request.session.items)
        files = hub_run.files_of_the_run(os.environ)
        lock = hub_run.only_run(files)
    except Refused as reason:
        pytest.fail(f"the hub test does not start, and it opened no camera: {reason}")
    with lock:
        run_on_the_cameras(monkeypatch, files, part)


def run_on_the_cameras(monkeypatch, files, part):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    system = V4L2System()
    try:
        hub_run.refuse_after_a_stop(files.results)
        found = hub_run.set_of_part(system, part, os.environ.get("SKELLYCAM_HUB_PORT") or None,
                                    os.environ.get("SKELLYCAM_HUB_USB3") == "1", HELD_NAMES)
        reason = hub_run.not_for(part, found.count)
        if reason is not None:
            files.record(part=part, kind="skipped", reason=reason)
            pytest.skip(reason)
        run_linux.refuse_when_in_use(system, found)
    except Refused as reason:
        files.record(part=part, kind="refused", reason=str(reason))
        pytest.fail(f"the hub test does not start, and it opened no camera: {reason}")
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    app = HardwareApp(monkeypatch)
    guard(monkeypatch, app, system, found.allowed)
    try:
        problems = hub_run.run_part(app, system, found, files, part)
    except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
        capture_hardware.STOPPED.append(f"T-UNX-142 {part}: {type(error).__name__}: {error}")
        raise
    print(f"T-UNX-142 {part}: results in {files.results}, log in {files.log_path}")
    assert not problems, problems


# ----- the dry part -----

SETTINGS = {8: 1280, 9: 1984, 10: 2880}  # alternate setting -> bytes in each microframe


def descriptors(settings=SETTINGS) -> bytes:
    """Configuration 1: a VideoControl interface, then a VideoStreaming interface (number 1) with one isochronous endpoint
    in each setting."""
    def interface(number, setting, endpoints):
        return bytes((9, 4, number, setting, endpoints, 0x0E, number + 1, 0, 0))

    def endpoint(size):
        more = -(-size // 1024) - 1
        return bytes((7, 5, 0x81, 5, *(size // (more + 1) | more << 11).to_bytes(2, "little"), 1))
    out = bytes((18, 1, *16 * [0])) + bytes((9, 2, 0, 0, 2, 1, 0, 0, 0)) + interface(0, 0, 0) + interface(1, 0, 0)
    for setting, size in settings.items():
        out += interface(1, setting, 1) + endpoint(size)
    return out


AR0234, OV9281, C922, KIYO = (1, "1bcf", "2d50"), (2, "1bcf", "2cd1"), (3, "046d", "085c"), (4, "1532", "0e05")
GENERIC, OTHER, DCXIN = (5, "4c4a", "4a55"), (6, "0bda", "5521"), (7, "1bcf", "2d50")  # DCXIN: an AR0234 too
GLOBAL_SHUTTER = (8, "32e4", "5234")
CARDS = {AR0234: "DECXIN Camera", OV9281: "DECXIN CAMERA", C922: "C922 Pro Stream Webcam", KIYO: "Razer Kiyo Pro",
         GENERIC: "USB Camera", OTHER: "Laptop Camera", DCXIN: "DCXIN Camera", GLOBAL_SHUTTER: "Global Shutter Camera"}
ALTS = {AR0234: 10, DCXIN: 10, OV9281: 10, C922: 9, KIYO: 10, GENERIC: 10, OTHER: 10, GLOBAL_SHUTTER: 10}
# the hub of the user: `3-1` is its USB 2 half, and `4-1` its USB 3 half. The two OV9281 have one serial text
USUAL = {"3-1.1": OV9281, "3-1.2": OV9281, "3-1.3": C922, "4-1.4": AR0234, "3-5": C922, "4-3": KIYO}


class FakeHub(FakeV4L2System):
    """The cameras of `ports`. The USB 2 half of the hub `3-1` has `budget` bytes in each microframe: a `STREAMON` past it
    gives `ENOSPC`. A camera on the bus 4 is at USB 3 speed."""

    def __init__(self, budget=6000, ports=USUAL, kept=()):
        self.budget, self.budget_lock = budget, threading.Lock()
        super().__init__(*(FakeCamera(2 * index, card=CARDS[model], port=port, vendor=model[1], product=model[2],
                                      serial=f"SECRET{model[0]}", alt=ALTS[model],
                                      alt_after_off=[ALTS[model]] * 20 if port in kept else []).with_controls()
                           for index, (port, model) in enumerate(ports.items())))
        for port in ports:
            self.files[f"{USB_ROOT}/{port}/speed"] = "5000" if port.startswith("4") else "480"
        for half, other in (("3-1", "usb4/4-1"), ("4-1", "usb3/3-1")):
            self.links[f"/sys/bus/usb/devices/{half}/port/peer/device"] = f"/sys/devices/pci0000:00/0000:00:14.0/{other}"

    def read_bytes(self, path):
        assert path.endswith("/descriptors")
        return descriptors()

    def _streamon(self, node, handle, kind):
        with self.budget_lock:
            on_the_hub = [camera for camera in self.cameras if camera.port.startswith("3-1.")]
            if not node.meta and node.camera in on_the_hub:
                others = [int(self.files[self.alt_path(camera)]) for camera in on_the_hub if camera is not node.camera]
                if sum(SETTINGS.get(alt, 0) for alt in others) + SETTINGS[node.camera.alt] > self.budget:
                    raise OSError(errno.ENOSPC, "No space left on device")
            super()._streamon(node, handle, kind)


class HubFactory(V4L2AppFactory):
    """The cameras of one `FakeHub` for each camera thread, so that they share the budget of the hub."""

    def __init__(self, hub):
        self.hub = hub
        super().__init__(count=len(hub.cameras))
        self.log, self.opened_after = None, []  # the last line of the log at each open

    def system(self):
        return self.hub

    def __call__(self, config):
        old = self.feeders.get(config.camera_id)
        if old is not None:  # the fake lives on after a close: its old feeder and its old frames do not
            old.stop.set()
            old.thread.join(5)
        camera = self.hub.cameras[self.camera_ids.index(config.camera_id)]
        for meta in (False, True):
            self.hub.node(camera, meta).pending.clear()
        if self.log is not None:
            self.opened_after.append((camera, self.log.read_text(encoding="utf-8").splitlines()[-1]))
        return super().__call__(config)


def dry_run(monkeypatch, tmp_path, hub, part, usb3=False, break_run=None, kernel=lambda since: [], **options):
    """(the problems, the lines of the results, the factory) of one part on the fake."""
    monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))  # THREAD workers: no child is of this run
    files = Files(tmp_path / "results.jsonl")
    factory = HubFactory(hub)  # it opens each fake node for the mode lists of the fake detection
    hub.calls.clear()
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)  # the run makes it longer
    found = hub_run.set_of_part(hub, part, usb3=usb3)
    assert hub_run.not_for(part, found.count) is None
    run_linux.refuse_when_in_use(hub, found, proc=str(tmp_path / "no_proc"))
    ours = {camera.camera_id for camera in found.cameras}
    factory.infos = [info if info.camera_id in ours else info.model_copy(update=dict(modes_read=False))
                     for info in factory.infos]
    with v4l2_app(monkeypatch, factory) as app:
        def close_dict_arrives(loop):  # a camera process flushes its last diagnostics before it ends; a thread does not
            end = time.monotonic() + 2.0
            while app.group.diagnostics(loop.camera_id).get("t_close_ms") is None and time.monotonic() < end:
                time.sleep(0.005)
        monkeypatch.setattr("skellycam.core.camera.capture.camera_loop.CameraLoop._flush_diagnostics", close_dict_arrives)

        def on_run(run):
            factory.log = files.log_path
            if break_run is not None:
                break_run(run, factory)
        problems = hub_run.run_part(app, hub, found, files, part, on_run, kernel,
                                    **{**dict(rounds=1, look_s=1.2, gap_s=0.0, limit_s=20.0, free_s=0.5), **options})
    return problems, lines_of(files), factory


def stopped_run(monkeypatch, tmp_path, hub, part, match, **options) -> list:
    """The lines of the results of a part that stops with the text `match`: the line `stopped`, then the line `end`."""
    with pytest.raises(Stopped, match=match):
        dry_run(monkeypatch, tmp_path, hub, part, **options)
    files = Files(tmp_path / "results.jsonl")
    lines = lines_of(files)
    assert [line["kind"] for line in lines[-2:]] == ["stopped", "end"] and lines[-1]["problems"][-1] == lines[-2]["reason"]
    with pytest.raises(Refused, match=f"part {part} stopped"):
        hub_run.refuse_after_a_stop(files.results)
    return lines


def lines_of(files):
    text = files.results.read_text(encoding="utf-8")
    assert "SECRET" not in text + files.log_path.read_text(encoding="utf-8"), "a serial in the results"
    return [json.loads(line) for line in text.splitlines()]


def kinds(lines, kind):
    return [line for line in lines if line["kind"] == kind]


OV1, OV2, C9, AR = "a-OV9281", "b-OV9281", "c-C922", "d-AR0234"


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_camera_alone(monkeypatch, tmp_path):
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "A2")
    assert problems == []
    header, request, look, close, end = lines
    assert list(header["cameras"]) == [OV1, OV2, C9]
    assert header["cameras"][OV2] == dict(usb_id="1bcf:2cd1", port="3-1.2", usb3=False,
                                          reserved_mbit_s={"0": 0.0, "8": 81.9, "9": 127.0, "10": 184.3})
    facts = request["cameras"][OV2]
    assert (facts["state"], facts["code"], facts["usb_alt"], facts["usb_alt_mbit_s"]) == ("ready", None, 10, 184.3), facts
    assert 0 < facts["grant_ms"] < facts["end_state_ms"] and facts["t_first_frame_ms"] > 0, facts
    counters = look["counters"][OV2]
    assert counters["reserved_mbit_s"] == 184.3 and counters["sent_mbit_s"] > 0, counters
    assert (counters["error_flag_frames"], counters["sequence_gaps"]) == (0, 0) and counters["frames"] > 0, counters
    assert (counters["first_frames_dropped"], counters["meta_flagged"], counters["rows"]) == (1, 0, []), counters
    assert counters["measured_fps"] == facts["measured_fps"] and 29 < facts["measured_fps"] < 31, counters
    done = close["cameras"][OV2]
    assert (done["usb_alt_before"], done["usb_alt_after"], done["usb_alt_left"], done["tries"]) == (10, 0, 0, 0), done
    assert done["free_ms"] is not None and done["restore_ok"] is True and close["cut"] == {} and end["problems"] == []
    assert end["usb_alt"] == {OV1: "0", OV2: "0", C9: "0"}
    # the open comes after its line in the log, and no call went to a node of another camera
    (camera, line), = factory.opened_after
    assert camera.port == "3-1.2" and " open: part A2 round 1" in line and OV2 in line, line
    assert {call.split(":")[0] for call in factory.hub.calls if call.startswith("video")} == {"video2", "video3"}


@pytest.mark.capture_timing
def test_t_unx_142_dry_all_at_once_with_a_refusal(monkeypatch, tmp_path):
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "B1", rounds=2)
    assert problems == [] and len(kinds(lines, "close")) == 2
    for request in kinds(lines, "request"):
        refused = [label for label, facts in request["cameras"].items() if facts["state"] == "failed"]
        assert len(refused) == 1, request
        facts = request["cameras"][refused[0]]
        assert (facts["code"], facts["errno"], facts["grant_ms"]) == ("usb-bandwidth", errno.ENOSPC, None), facts
        assert sorted([*request["grant_order"], *refused]) == [OV1, OV2, C9], request


@pytest.mark.capture_timing
def test_t_unx_142_dry_the_usb_3_camera_of_the_hub(monkeypatch, tmp_path):
    """`SKELLYCAM_HUB_USB3=1`: it runs beside the refusal, and a frame that it loses is a problem."""
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), "B2", usb3=True)
    assert problems == [] and kinds(lines, "cameras")[0]["cameras"][AR]["usb3"] is True
    states = {label: facts["state"] for label, facts in kinds(lines, "request")[0]["cameras"].items()}
    assert states[AR] == "ready" and sorted(states.values()) == ["failed", "ready", "ready", "ready"], states

    def lose_a_frame(run, factory):
        real = run._diagnostics
        run._diagnostics = lambda label: {**real(label), **(dict(sequence_gaps=1, sequence_lost=2) if label == AR else {})}
    problems, _, _ = dry_run(monkeypatch, tmp_path / "lost", FakeHub(), "B2", usb3=True, break_run=lose_a_frame)
    assert len(problems) == 1 and f"the USB 3 camera {AR} is ready with" in problems[0] and "(1, 2)" in problems[0]


def change_buffers(factory, camera, change):
    """`change(buffer)` gives the buffers that the fake driver gives in place of one. Each has its own `sequence`, as in
    uvcvideo."""
    push, more = factory.hub.push, [0]

    def push_changed(target, buffer):
        if target is not camera:
            return push(target, buffer)
        if buffer.sequence == 0:  # a new stream
            more[0] = 0
        changed, first = change(buffer), buffer.sequence + more[0]
        for step, one in enumerate(changed):
            one.sequence = first + step
        more[0] += len(changed) - 1
        push(target, *changed)
    factory.hub.push = push_changed


def second_buffer(buffer, after_ns, **values):
    """A copy with no metadata, `after_ns` later."""
    stamp = buffer.arrival_ns - 5_000_000 if buffer.stamp_ns is None else buffer.stamp_ns
    return replace(buffer, stamp_ns=stamp + after_ns, arrival_ns=buffer.arrival_ns + after_ns, meta=None, **values)


@pytest.mark.capture_timing
def test_t_unx_142_dry_the_usb_3_camera_alone(monkeypatch, tmp_path):
    """F1: no other camera opens. The look has the rows around a damaged buffer and around a buffer that comes too early."""
    def damage(run, factory):
        def change(buffer):
            if buffer.sequence == 30:
                buffer.flags |= abi.BUF_FLAG_ERROR
            return [buffer, second_buffer(buffer, 3_000_000)] if buffer.sequence == 40 else [buffer]
        change_buffers(factory, factory.hub.cameras[3], change)
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "F1", usb3=True, look_s=2.0, break_run=damage)
    assert problems == [] and list(kinds(lines, "cameras")[0]["cameras"]) == [AR]
    assert [camera.port for camera, _ in factory.opened_after] == ["4-1.4"]
    assert {call.split(":")[0] for call in factory.hub.calls if call.startswith("video")} == {"video6", "video7"}
    counters = kinds(lines, "look")[0]["counters"][AR]
    assert (counters["error_flag_frames"], counters["sequence_gaps"], counters["first_frames_dropped"]) == (1, 0, 1), counters
    rows = {row[1]: row for row in counters["rows"]}
    assert list(rows) == [*range(27, 34), *range(38, 45)], rows  # 3 rows on each side of 30, and of the early buffer 41
    assert [sequence for sequence, row in rows.items() if row[4] < 0] == [30], rows
    assert rows[41][2] - rows[40][2] == 3_000_000 and all(len(row) == 6 for row in rows.values()), rows
    assert hub_run.PARTS["F1"] == 5 and hub_run.HubRun(None, None, [], None, "F1").look_s == 6.0


@pytest.mark.capture_timing
def test_t_unx_142_dry_too_many_frames_are_a_problem_and_no_stop(monkeypatch, tmp_path):
    """`rate-high`: the camera failed and closed in a normal way, so the next round runs, and the next part can start."""
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), "F1", usb3=True, rounds=2, break_run=lambda run, factory:
                                 change_buffers(factory, factory.hub.cameras[3],
                                                lambda buffer: [buffer, second_buffer(buffer, 3_000_000)]))
    assert len(problems) == 2 and all(f"round {number}: {AR} is failed: rate-high (declared 30.00 fps" in text
                                      for number, text in enumerate(problems, 1)), problems
    assert not kinds(lines, "stopped") and lines[-1]["problems"] == problems
    for request, close in zip(kinds(lines, "request"), kinds(lines, "close"), strict=True):
        facts = request["cameras"][AR]
        assert (facts["code"], facts["error_flag_frames"], facts["sequence_gaps"]) == ("rate-high", 0, 0), facts
        assert facts["measured_fps"] > 40 and facts["first_frames_dropped"] == 1 and len(facts["rows"]) > 10, facts
        assert close["cameras"][AR]["restore_ok"] is True, close
    assert hub_run.refuse_after_a_stop(tmp_path / "results.jsonl") is None


@pytest.mark.capture_timing
@pytest.mark.parametrize("code, change", [
    ("rate-high", lambda buffer: [buffer, second_buffer(buffer, 3_000_000)]),
    ("rate-low", lambda buffer: [buffer] if buffer.sequence % 3 == 0 else [])])
def test_t_unx_142_dry_a_wrong_rate_and_no_close_dict_end_the_run(monkeypatch, tmp_path, code, change):
    """A camera that failed its rate check ran, so its controls were set: with no result of the restore, the run ends."""
    def lose_the_close_dict(run, factory):
        change_buffers(factory, factory.hub.cameras[3], change)
        real, delete, closed = CameraGroup.diagnostics, run.app.client.delete, []
        run.app.client.delete = lambda path: (delete(path), closed.append(path))[0]
        monkeypatch.setattr(CameraGroup, "diagnostics", lambda group, camera_id: {} if closed else real(group, camera_id))
    lines = stopped_run(monkeypatch, tmp_path, FakeHub(), "F1", f"{AR} gave no result of the restore", usb3=True, rounds=3,
                        break_run=lose_the_close_dict)
    assert [request["cameras"][AR]["code"] for request in kinds(lines, "request")] == [code]


@pytest.mark.capture_timing
def test_t_unx_142_dry_the_long_frame_log_fits_the_diagnostics(monkeypatch, tmp_path):
    """The product does not send a dict over 32 KiB: a full log must leave room, or `restore_ok` is lost with it."""
    message, sizes = camera_loop.DiagnosticsMessage, []

    def full(**values):
        log = values["diagnostics"].get("frame_log")
        if log:
            fill = capture_source.FRAME_LOG_ROWS - len(log)
            values["diagnostics"]["frame_log"] = [[10**6, 10**6, 10**15, 10**15 + 1, -10**6, 3] for _ in range(fill)] + log
        made = message(**values)
        sizes.append(len(pickle.dumps(made)))
        return made
    monkeypatch.setattr(camera_loop, "DiagnosticsMessage", full)
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), "A1")
    assert problems == [] and kinds(lines, "close")[0]["cameras"][OV1]["restore_ok"] is True
    assert hub_run.LOG_ROWS == capture_source.FRAME_LOG_ROWS == 256
    assert 5_000 < max(sizes) < camera_loop.DIAGNOSTICS_LIMIT_BYTES * 3 / 4, max(sizes)


@pytest.mark.capture_timing
def test_t_unx_142_dry_an_order_by_joins(monkeypatch, tmp_path):
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "C6")
    joins = kinds(lines, "request")
    assert problems == [] and [list(join["cameras"]) for join in joins] == [[C9], [OV2], [OV1]]
    assert [join["cameras"][label]["state"] for join, label in zip(joins, (C9, OV2, OV1))] == ["ready", "ready", "failed"]
    assert sorted(joins[2]["counters_before"]) == [OV2, C9]  # the running cameras before the refused join, and after it
    assert sorted(kinds(lines, "look")[2]["counters"]) == [OV2, C9]
    assert [camera.port for camera, _ in factory.opened_after] == ["3-1.3", "3-1.2", "3-1.1"]


@pytest.mark.capture_timing
@pytest.mark.parametrize("part", ["D1", "D2"])
def test_t_unx_142_dry_a_retry_after_a_refusal(monkeypatch, tmp_path, part):
    # each pair fits, so the retry passes after any unselect
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), part)
    first, *later = kinds(lines, "request")
    refused, = [label for label, facts in first["cameras"].items() if facts["state"] == "failed"]
    assert problems == [] and len(later) == (1 if part == "D1" else 2)
    assert later[-1]["cameras"][refused]["state"] == "ready", later
    (stopped, free_ms), = later[0]["unselected_free_ms"].items()
    assert stopped != refused and free_ms is not None
    assert sorted(kinds(lines, "look")[-1]["counters"]) == sorted({OV1, OV2, C9} - {stopped})


def at_the_unselect(run, action):
    """`action(camera_id)` just before the app unselects a camera."""
    apply = run.app.apply

    def apply_after(configs, **more):
        for config in configs:
            if not config.use_this_camera:
                action(config.camera_id)
        return apply(configs, **more)
    run.app.apply = apply_after


@pytest.mark.capture_timing
@pytest.mark.parametrize("part", ["D1", "D2"])
def test_t_unx_142_dry_a_restore_that_failed_at_the_unselect_ends_the_run(monkeypatch, tmp_path, part):
    hub = FakeHub()

    def fail(run, factory):
        at_the_unselect(run, lambda camera_id: hub.fail(
            "S_EXT_CTRLS", errno.EIO, hub.cameras[factory.camera_ids.index(camera_id)], times=99))
    lines = stopped_run(monkeypatch, tmp_path, hub, part, "the restore of the controls of .* failed", rounds=2, break_run=fail)
    (_, facts), = kinds(lines, "request")[1]["unselected"].items()
    assert facts["restore_ok"] is False and len(kinds(lines, "request")) == 2 and kinds(lines, "close") == [], facts


@pytest.mark.capture_timing
def test_t_unx_142_dry_no_dict_at_the_unselect_ends_the_run(monkeypatch, tmp_path):
    lost = []

    def lose(run, factory):
        real = run._diagnostics
        at_the_unselect(run, lost.append)
        run._diagnostics = lambda label: {} if run.by_label[label].camera_id in lost else real(label)
    stopped_run(monkeypatch, tmp_path, FakeHub(), "D1", "gave no result of the restore", break_run=lose)


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_dict_of_an_earlier_round_is_not_used(monkeypatch, tmp_path):
    def leave_old_dicts(run, factory):
        old = {camera_id: dict(t_close_ms=99999.0, restore_ok=True) for camera_id in factory.camera_ids}
        run.app.manager.closed_diagnostics.update(old)
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), "D1", rounds=2, break_run=leave_old_dicts)
    rounds = [(request["unselected"], close["cameras"]) for request, close in zip(
        [request for request in kinds(lines, "request") if request["unselected"]], kinds(lines, "close"), strict=True)]
    assert problems == [] and len(rounds) == 2
    for unselected, closed in rounds:
        (label, facts), = unselected.items()
        assert facts["restore_ok"] is True and closed[label]["t_close_ms"] == facts["t_close_ms"] < 5000, (facts, closed)
        assert all(camera["t_close_ms"] < 5000 for camera in closed.values()), closed


@pytest.mark.capture_timing
def test_t_unx_142_dry_no_refusal_and_a_late_reservation(monkeypatch, tmp_path):
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(budget=9000), "D1")
    assert problems == [] and "refused no camera" in kinds(lines, "note")[0]["text"]
    # a reservation that goes 0.3 s after the close is a result; one that stays ends the run
    hub = FakeHub(budget=9000, kept=("3-1.2",))
    real, freed = type(hub).read_text, []

    def read_text(system, path):
        text = real(system, path)
        if path == system.alt_path(system.cameras[1]) and text == "10" and threading.current_thread().name == "hub watch":
            if not system.node(system.cameras[1]).streaming and not system.handles:
                freed.append(time.monotonic())
                return "0" if freed[-1] - freed[0] > 0.3 else text
        return text
    monkeypatch.setattr(FakeHub, "read_text", read_text)
    problems, lines, _ = dry_run(monkeypatch, tmp_path / "late", hub, "E1", free_s=5.0)
    facts = kinds(lines, "close")[0]["cameras"]
    assert problems == [] and (facts[OV2]["tries"], facts[OV2]["usb_alt_left"], facts[OV2]["usb_alt_after"]) == (2, 10, 0), facts
    assert facts[OV2]["usb_alt_at_the_close"] == 10 and facts[OV2]["free_ms"] >= 1800, facts
    assert facts[OV1]["tries"] == 0 and facts[OV1]["free_ms"] is not None


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_kept_reservation_ends_the_run(monkeypatch, tmp_path):
    hub = FakeHub(budget=9000, kept=("3-1.2",))
    lines = stopped_run(monkeypatch, tmp_path, hub, "E1", f"{OV2} has the alternate setting 10 0.5 s after", rounds=3)
    facts = kinds(lines, "close")[0]["cameras"][OV2]
    assert len(kinds(lines, "close")) == 1 and (facts["usb_alt_after"], facts["free_ms"]) == (10, None), facts


@pytest.mark.capture_timing
@pytest.mark.parametrize("number", [errno.EIO, errno.ENOMEM, errno.EFBIG])
def test_t_unx_142_dry_only_enospc_is_a_refusal(monkeypatch, tmp_path, number):
    """The other errnos of the code `usb-bandwidth` stop the run, also in D before the retry. The results keep the errno
    and the lines of the kernel, which come after the close of the app."""
    hub, order = FakeHub(budget=9000), []
    part = "D1" if number == errno.ENOMEM else "A2"

    def fail(run, factory):
        close = run.app.close
        run.app.close = lambda: (order.append("close"), close())
        hub.fail("STREAMON", number, hub.cameras[1], times=99)
    lines = stopped_run(monkeypatch, tmp_path, hub, part, f"{OV2} is failed: usb-bandwidth .*errno {number}", rounds=3,
                        break_run=fail, kernel=lambda since: order.append("kernel") or ["a line"])
    request, = kinds(lines, "request")
    assert request["cameras"][OV2]["errno"] == number and lines[-1]["kernel_lines"] == ["a line"]
    assert order[:2] == ["close", "kernel"], order


@pytest.mark.capture_timing
@pytest.mark.parametrize("restored, text", [(False, "restore of the controls of b-OV9281 failed"),
                                            (None, "b-OV9281 gave no result of the restore")])
def test_t_unx_142_dry_a_restore_that_failed_ends_the_run(monkeypatch, tmp_path, restored, text):
    def fail(run, factory):
        real = CameraGroup.diagnostics
        monkeypatch.setattr(CameraGroup, "diagnostics", lambda group, camera_id: {
            **real(group, camera_id), **({"restore_ok": restored} if real(group, camera_id) else {})})
    lines = stopped_run(monkeypatch, tmp_path, FakeHub(), "A2", text, rounds=3, break_run=fail)
    assert kinds(lines, "close")[0]["cameras"][OV2]["restore_ok"] is restored and len(kinds(lines, "close")) == 1


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_dead_camera_ends_the_run(monkeypatch, tmp_path):
    def stop_the_frames(run, factory):
        look = run._look

        def paused(name):
            factory.feeders[run.by_label[OV2].camera_id].paused.set()
            time.sleep(2.5)
            look(name)
        run._look = paused
    hub = FakeHub()
    lines = stopped_run(monkeypatch, tmp_path, hub, "A2", f"{OV2} is dead: stalled", rounds=3, break_run=stop_the_frames)
    assert len(kinds(lines, "request")) == 1
    assert not any(node.streaming for node in hub.nodes.values()) and hub.handles == {}, "a node is open"


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_timeout_gives_no_camera_id(monkeypatch, tmp_path):
    ids = []

    def never(run, factory):
        ids.extend(camera.camera_id for camera in run.cameras)
        real = run.app.wait_state
        run.app.wait_state = lambda camera_id, *states, timeout: real(camera_id, "no such state", timeout=0.05)
    with pytest.raises(AssertionError, match="timed out"):
        dry_run(monkeypatch, tmp_path, FakeHub(), "A2", break_run=never)
    text = "".join(path.read_text(encoding="utf-8") for path in tmp_path.iterdir())
    assert f"timed out: camera {OV2} in" in text and not [i for i in ids if f"camera {i}" in text], text


@pytest.fixture
def own_children(monkeypatch):
    """`multiprocessing.active_children()` gives only the children that this test started. A child of an earlier test of the
    same pytest worker can still be there: the hub test must not end it, and it is no fault of the hub test."""
    real, earlier = multiprocessing.active_children, set(multiprocessing.active_children())
    monkeypatch.setattr(multiprocessing, "active_children", lambda: [child for child in real() if child not in earlier])


@pytest.mark.capture_timing
def test_t_unx_142_dry_no_camera_process_stays_after_a_failure(monkeypatch, tmp_path, own_children):
    """With real camera processes: the run fails while they stream."""
    files = Files(tmp_path / "results.jsonl")
    with pytest.raises(RuntimeError, match="the test breaks"):
        with v4l2_app(monkeypatch, V4L2AppFactory(count=2), workers="process") as app:
            with hub_run.closed_at_the_end(app, files):
                app.detect()
                assert app.apply_all().status_code == 200
                running = multiprocessing.active_children()
                assert len(running) >= 2
                raise RuntimeError("the test breaks")
    assert not multiprocessing.active_children() and not any(child.is_alive() for child in running)
    assert "ended by force: none; still run: none" in files.log_path.read_text(encoding="utf-8")


def test_t_unx_142_sigterm_closes_the_app(tmp_path, monkeypatch):
    closed, old = [], signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    with pytest.raises(KeyboardInterrupt, match="SIGTERM"):
        with hub_run.closed_at_the_end(SimpleNamespace(close=lambda: closed.append(True)), Files(tmp_path / "r.jsonl")):
            signal.raise_signal(signal.SIGTERM)
    assert closed == [True] and signal.getsignal(signal.SIGTERM) is old


def _sleep_long():
    time.sleep(60)


def test_t_unx_142_a_child_that_does_not_end_is_ended_by_force(own_children):
    child = multiprocessing.get_context("spawn").Process(target=_sleep_long, name="stuck")
    child.start()
    assert hub_run.end_children() == (["stuck"], []) and not child.is_alive()
    assert child.exitcode in (-signal.SIGTERM, -getattr(signal, "SIGKILL", signal.SIGTERM)), child.exitcode


@pytest.mark.skipif(os.name != "posix", reason="Windows has no `waitpid`: each caller can read the exit code")
def test_t_unx_142_a_child_that_another_call_collected_does_not_run(monkeypatch, own_children):
    """As psutil does: it took the exit code, so `is_alive()` stays True. The child is no fault of the run, and its pid can
    belong to another process: it gets no signal."""
    child = multiprocessing.get_context("spawn").Process(target=_sleep_long, name="collected")
    child.start()
    try:
        os.kill(child.pid, signal.SIGKILL)
        assert os.waitpid(child.pid, 0)[0] == child.pid and child.is_alive()
        signals = []
        monkeypatch.setattr(child, "terminate", lambda: signals.append("terminate"))
        monkeypatch.setattr(child, "kill", lambda: signals.append("kill"))
        assert (hub_run.end_children(), signals) == (([], []), [])
    finally:
        child._popen.returncode = -signal.SIGKILL  # else it stays in `active_children()` of this pytest worker
        child.join(5)


def test_t_unx_142_a_child_that_still_runs_ends_the_run(monkeypatch, tmp_path):
    sentinel, keeps_open = multiprocessing.Pipe(duplex=False)  # with no data and no end, as the sentinel of a child that runs
    child = SimpleNamespace(name="Camera0-2360-Worker", is_alive=lambda: True, terminate=lambda: None, kill=lambda: None,
                            join=lambda limit: None, sentinel=sentinel)
    monkeypatch.setattr(multiprocessing, "active_children", lambda: [child])
    assert hub_run.end_children() == ([], [child.name])
    files = Files(tmp_path / "r.jsonl")
    files.names = {"2360": OV2}
    with pytest.raises(Stopped, match="1 child processes still run"):
        with hub_run.closed_at_the_end(SimpleNamespace(close=lambda: None), files):
            pass
    assert f"still run: Camera0-{OV2}-Worker" in files.log_path.read_text(encoding="utf-8")


def test_t_unx_142_a_log_that_cannot_be_written_does_not_skip_the_close(monkeypatch, tmp_path):
    """For example on a full disk."""
    files, closed = Files(tmp_path / "r.jsonl"), []
    monkeypatch.setattr(multiprocessing, "active_children", lambda: [])

    def full(path, line):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(files, "_append", full)
    with hub_run.closed_at_the_end(SimpleNamespace(close=lambda: closed.append(1)), files):
        files.log("record: stop")  # a line before a stop or a close must not skip it
    assert closed == [1]
    with pytest.raises(OSError, match="No space left"):  # a result that is lost ends the run
        files.record(kind="a")


# ----- the start of a part -----

def items(*parts):
    return [SimpleNamespace(name=f"test_t_unx_142_the_hub_run[{part}]", originalname="test_t_unx_142_the_hub_run")
            for part in parts] + [SimpleNamespace(name="other", originalname="other")]


def start(monkeypatch, results, *parts):
    """The hardware test up to the point where it would read the cameras of the system."""
    class Reached(Exception):
        pass

    def reached(*_):
        raise Reached
    monkeypatch.setattr("skellycam.core.camera.capture.v4l2.device.V4L2System", reached)
    monkeypatch.delenv("SKELLYCAM_HARDWARE_LOG", raising=False)
    monkeypatch.delenv("SKELLYCAM_HARDWARE_RESULTS", raising=False)
    if results is not None:
        monkeypatch.setenv("SKELLYCAM_HARDWARE_RESULTS", str(results))
    try:
        test_t_unx_142_the_hub_run(monkeypatch, SimpleNamespace(session=SimpleNamespace(items=items(*parts))), parts[0])
    except Reached:
        return "reached"
    except pytest.fail.Exception as error:
        return str(error)


@ON_LINUX
def test_t_unx_142_the_kiyo_pro_setting_refuses_the_run(monkeypatch, tmp_path):
    """Its one open is that of T-UNX-135, alone."""
    monkeypatch.setenv("SKELLYCAM_HARDWARE_OPEN_KIYO_PRO", "1532:0e05")
    assert "only T-UNX-135 opens the Razer Kiyo Pro" in start(monkeypatch, tmp_path / "r.jsonl", "A1")


def test_t_unx_142_one_pytest_call_runs_one_part(monkeypatch):
    assert "one pytest call runs one part, and this one has 2" in start(monkeypatch, None, "A1", "A2")
    # `-k` matches a part of a name with no regard to case: the name of a part is in the item of that part only
    names = [f"test_v4l2_hub.py test_t_unx_142_the_hub_run[{part}]".lower() for part in hub_run.PARTS]
    for part in hub_run.PARTS:
        assert sum(part.lower() in name for name in names) == 1, part
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-k", "hub_run and E1", __file__],
                          capture_output=True, text=True, timeout=60)
    assert done.stdout.count("the_hub_run[") == 1 and "the_hub_run[E1]" in done.stdout, done.stdout


@ON_LINUX
def test_t_unx_142_the_results_are_on_a_disk(monkeypatch, tmp_path):
    assert "SKELLYCAM_HARDWARE_RESULTS is not set" in start(monkeypatch, None, "A1")
    assert "inside a git repository" in start(monkeypatch, os.path.join(os.path.dirname(__file__), "r.jsonl"), "A1")
    disk, volatile = tmp_path / "a disk", tmp_path / "a disk" / "volatile"
    volatile.mkdir(parents=True)
    mounts = tmp_path / "mounts"

    def place(results, log=None, kind="tmpfs"):
        name = str(tmp_path).replace(" ", "\\040")
        mounts.write_text(f"root / tmpfs rw 0 0\nx {name}/a\\040disk ext4 rw 0 0\n"
                          f"x {name}/a\\040disk/volatile ext4 rw 0 0\nx {name}/a\\040disk/volatile {kind} rw 0 0\n")
        environ = {"SKELLYCAM_HARDWARE_RESULTS": str(results), **({"SKELLYCAM_HARDWARE_LOG": str(log)} if log else {})}
        return hub_run.files_of_the_run(environ, str(mounts))
    assert place(disk / "new" / "r.jsonl").log_path == disk / "new" / "r.jsonl.log"
    os.symlink(volatile, disk / "link")
    for kind in ("tmpfs", "ramfs"):
        for results, log in ((volatile / "r.jsonl", None), (disk / "link" / "r.jsonl", None), (disk / "r.jsonl", volatile / "l")):
            with pytest.raises(Refused, match=f"would be on the file system {kind}"):
                place(results, log, kind)
    with pytest.raises(Refused, match="one file"):
        place(disk / "r.jsonl", disk / "r.jsonl")
    with pytest.raises(Refused, match="unknown"):
        hub_run.files_of_the_run({"SKELLYCAM_HARDWARE_RESULTS": str(disk / "r.jsonl")}, str(tmp_path / "no mounts"))


@ON_LINUX
def test_t_unx_142_one_run_holds_the_results_file(monkeypatch, tmp_path):
    files = Files(tmp_path / "r.jsonl")
    monkeypatch.setattr(hub_run, "files_of_the_run", lambda environ: files)
    with hub_run.only_run(files):
        files.record(part="A1", kind="cameras")  # the run itself can write
        assert "another run uses this results file" in start(monkeypatch, None, "A1")
    seen = []

    def in_the_part(*_):
        with pytest.raises(Refused, match="another run"):
            hub_run.only_run(files)
        seen.append(True)
    monkeypatch.setattr(sys.modules[__name__], "run_on_the_cameras", in_the_part)
    assert start(monkeypatch, None, "A1") is None and seen == [True]
    hub_run.only_run(files).close()


@ON_LINUX
def test_t_unx_142_the_command_of_the_docstring_clears_a_stop(tmp_path):
    files = Files(tmp_path / "r.jsonl")
    files.record(part="A1", kind="stopped", reason="x")
    command = next(line.strip() for line in __doc__.splitlines() if line.strip().startswith("printf"))
    subprocess.run(command.replace("<file>.jsonl", str(files.results)), shell=True, check=True)
    hub_run.refuse_after_a_stop(files.results)
    assert json.loads(files.results.read_text().splitlines()[-1])["kind"] == "cleared"


def test_t_unx_142_a_stop_lives_until_a_person_clears_it(tmp_path):
    files = Files(tmp_path / "r.jsonl")

    def refused():
        try:
            hub_run.refuse_after_a_stop(files.results)
        except Refused as reason:
            return str(reason)
    assert refused() is None
    files.record(part="A1", kind="cameras")
    assert "part A1 has no end line" in refused()  # a freeze or a kill
    files.record(part="A1", kind="end", problems=["the USB 3 camera lost a frame"])
    files.record(part="A2", kind="refused", reason="x")
    assert refused() is None  # a problem with no stop
    files.record(part="B1", kind="cameras")
    files.record(part="B1", kind="stopped", reason="a camera is dead")
    files.record(part="B1", kind="end", problems=["a camera is dead"])
    files.record(part="B2", kind="refused", reason="part B1 stopped")
    assert "part B1 stopped: a camera is dead" in refused()
    with files.results.open("a") as file:
        file.write('\n{"kind": "cleared", "reason": "the hub was replugged"}\n')
    assert refused() is None
    with files.results.open("a") as file:
        file.write('{"test": "T-UNX-142", "part": "B2", "ki')  # the computer froze in a write
    assert "is damaged" in refused()
    files.record(part="B2", kind="refused", reason="damaged")  # it starts a new line
    assert json.loads(files.results.read_text().splitlines()[-1])["kind"] == "refused" and "is damaged" in refused()


# ----- the guard -----

WITHOUT_KIYO = {port: model for port, model in USUAL.items() if model is not KIYO}


def hub_with_a_late_kiyo():
    """For the detection child."""
    return FakeHub()


def hub_with_the_kiyo_on_a_port_of_the_set():
    return FakeHub(ports={**WITHOUT_KIYO, "3-1.2": KIYO})


@pytest.mark.parametrize("seen_by_the_scan", [True, False])
def test_t_unx_142_the_guard_keeps_a_late_camera_closed(monkeypatch, seen_by_the_scan):
    """The Kiyo Pro comes after the choice of the set. The new scan before the detection holds it. When it comes after
    that scan too, the check at the open in the child stops it."""
    system, app = FakeHub(ports=WITHOUT_KIYO), SimpleNamespace(manager=SimpleNamespace())
    found = hub_run.find_set(system)
    real, holds = detect.detect_v4l2_cameras, []
    monkeypatch.setattr(detect, "detect_v4l2_cameras", lambda **options: holds.append(options["hold"]) or real(**options))
    kiyo = next(camera.camera_id for camera in detect.scan(FakeHub(), probe=False).cameras if camera.name == "Razer Kiyo Pro")
    guard(monkeypatch, app, FakeHub() if seen_by_the_scan else system, found.allowed, make=hub_with_a_late_kiyo)
    cameras = {camera.name + camera.path: camera for camera in detect.detect_v4l2_cameras(hold=frozenset({"beef"}))}
    assert (kiyo in holds[0]) is seen_by_the_scan and "beef" in holds[0]
    ours = {camera.path for camera in found.cameras}
    assert {camera.path for camera in cameras.values() if camera.modes_read} == ours and len(cameras) == 6, cameras
    # it takes the port of a camera of the set, and with no serial also its `camera_id`
    monkeypatch.setattr(detect, "detect_v4l2_cameras", real)
    guard(monkeypatch, app, system, found.allowed, make=hub_with_the_kiyo_on_a_port_of_the_set)
    assert "3-1.2" not in {os.path.basename(camera.usb_dir) for camera in detect.detect_v4l2_cameras() if camera.modes_read}


def test_t_unx_142_the_guard_of_a_camera_process():
    """The source of the camera process opens a camera of the set, and no other camera on its port."""
    system = FakeHub()
    found = hub_run.find_set(system)
    ov2 = found.cameras[1]
    guarded = OnlyTheSet(system, found.allowed)
    system.calls.clear()
    guarded.close(guarded.open(ov2.path, 0))
    guarded.close(guarded.open(ov2.meta_path, 0))
    assert [call for call in system.calls if call.endswith(":open")] == ["video2:open", "video3:open"]
    swapped = hub_with_the_kiyo_on_a_port_of_the_set()
    app = SimpleNamespace(manager=SimpleNamespace())
    with pytest.MonkeyPatch.context() as monkeypatch:
        guard(monkeypatch, app, system, found.allowed, make=lambda: swapped)
        source = app.manager.source_factory(None)
    kiyo = next(camera for camera in detect.scan(swapped, probe=False).cameras if camera.name == "Razer Kiyo Pro")
    swapped.calls.clear()
    with pytest.raises(CaptureFailure) as raised:
        source.open(CaptureRequest(camera_id=kiyo.camera_id, width=1280, height=720, framerate=30.0))
    assert raised.value.code == "no-access" and swapped.calls == [], swapped.calls
    for node in ("/dev/video99", "/dev/null"):
        with pytest.raises(PermissionError):
            guarded.open(node, 0)


def hub_with_frames():
    """For the detection child and for a camera process: each camera gives frames while it streams."""
    hub = FakeHub()
    for camera in hub.cameras:
        Feeder(hub, camera)
    return hub


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_142_dry_the_path_of_the_hardware_run(monkeypatch, tmp_path, own_children):
    """`HardwareApp`, the real detection child and real camera processes, with the guard: only the devices are the fake.
    The watch reads the hub of this process, where no camera streams, so the grants and the budget are not in this run."""
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    hub, files = FakeHub(), Files(tmp_path / "results.jsonl")
    found = hub_run.find_set(hub)
    app = HardwareApp(monkeypatch)
    guard(monkeypatch, app, hub, found.allowed, make=hub_with_frames)
    lengths = []

    def on_run(run):
        real = run._diagnostics
        run._diagnostics = lambda label: (data := real(label), lengths.append(len(data.get("frame_log") or [])))[0]
    assert hub_run.run_part(app, hub, found, files, "E1", on_run, lambda since: [], rounds=1, look_s=1.0) == []
    assert max(lengths) > 64, "the log of a camera process is as short as that of the product"
    lines = lines_of(files)
    assert [line["kind"] for line in lines] == ["cameras", "request", "look", "close", "end"]
    states = {label: (facts["state"], facts["usb_alt"]) for label, facts in lines[1]["cameras"].items()}
    assert states == {OV1: ("ready", 10), OV2: ("ready", 10), C9: ("ready", 9)}, states
    closes = lines[3]["cameras"]
    assert all(facts["restore_ok"] is True and facts["tries"] == 0 for facts in closes.values()), closes
    assert not multiprocessing.active_children() and hub_run.refuse_after_a_stop(files.results) is None


@pytest.mark.capture_timing
def test_t_unx_142_dry_the_detection_opened_another_camera(monkeypatch, tmp_path):
    def open_all(run, factory):
        factory.infos = [info.model_copy(update=dict(modes_read=True)) for info in factory.infos]
    lines = stopped_run(monkeypatch, tmp_path, FakeHub(), "A2", "opened cameras that are not in the test: .*Razer Kiyo Pro",
                        break_run=open_all)
    assert kinds(lines, "request") == []


def ports_of(found):
    return [(camera.label, camera.port) for camera in found.cameras]


def test_t_unx_142_the_set_comes_from_the_hub():
    """Two cameras with one USB id and one serial text differ by their port. The other cameras are held."""
    hub = FakeHub()
    found = hub_run.find_set(hub)
    assert (found.hub, found.count, ports_of(found)) == ("3-1", 3, [(OV1, "3-1.1"), (OV2, "3-1.2"), (C9, "3-1.3")])
    assert len({camera.camera_id for camera in found.cameras}) == 3
    assert ports_of(hub_run.find_set(hub, usb3=True))[3:] == [(AR, "4-1.4")]
    # the hub with the most cameras, or the one that is named, also a hub behind a hub
    two = {"3-1.1": OV9281, "3-1.2": C922, "3-2.1": AR0234, "3-2.3.10": OV9281, "3-2.3.2": C922}
    assert ports_of(hub_run.find_set(FakeHub(ports=two))) == [
        ("a-AR0234", "3-2.1"), ("b-C922", "3-2.3.2"), ("c-OV9281", "3-2.3.10")]
    assert [port for _, port in ports_of(hub_run.find_set(FakeHub(ports=two), "3-1"))] == ["3-1.1", "3-1.2"]
    assert [port for _, port in ports_of(hub_run.find_set(FakeHub(ports=two), "3-2.3"))] == ["3-2.3.2", "3-2.3.10"]
    # the Kiyo Pro, the generic camera and a camera of SKELLYCAM_HARDWARE_HOLD are never in the set, also behind the hub
    ports = {"3-1.1": KIYO, "3-1.2": OV9281, "3-1.3": C922, "3-1.4": AR0234, "3-1.5": GENERIC, "3-1.6": OTHER}
    found = hub_run.find_set(FakeHub(ports=ports), held_names=["c922", "laptop"])
    assert ports_of(found) == [("a-OV9281", "3-1.2"), ("b-AR0234", "3-1.4")]
    assert list(found.neighbours) == ["3-1.1", "3-1.3", "3-1.5", "3-1.6"]
    # the label holds too: the name of this camera has no `ar0234`
    assert [port for _, port in ports_of(hub_run.find_set(FakeHub(ports=ports), held_names=["ar0234", "laptop"]))] == [
        "3-1.2", "3-1.3"]
    with pytest.raises(Refused, match="no camera has the held name c930, ov92811"):
        hub_run.find_set(FakeHub(ports=ports), held_names=["ov92811", "laptop", "c930"])
    with pytest.raises(Refused, match="0bda:5521 at 3-1.6 is not a known model"):
        hub_run.find_set(FakeHub(ports=ports))
    broken = FakeHub()
    broken.read_bytes = lambda path: descriptors()[:-3]
    with pytest.raises(Refused, match="the USB descriptors of a-OV9281 at 3-1.1 cannot be read"):
        hub_run.find_set(broken)


def test_t_unx_142_the_run_refuses_a_hub_with_too_few_cameras():
    # the cameras of the other half do not count
    hub = FakeHub(ports={"3-1.2": C922, "3-3": OV9281, "4-1.1": AR0234, "4-1.3": AR0234, "4-3": KIYO})
    hub.calls.clear()
    with pytest.raises(Refused, match=r"the hub 3-1 has 1\. Found: C922 at 3-1\.2 \(USB 2\), OV9281 at 3-3 \(USB 2\), AR0234 at "
                                      r"4-1\.1 \(USB 3\), .*Kiyo Pro at 4-3 \(USB 3, held\)"):
        hub_run.find_set(hub)
    with pytest.raises(Refused, match="the hub 3-7 has 0"):
        hub_run.find_set(FakeHub(), "3-7")
    with pytest.raises(Refused, match=r"the hub \(none\) has 0. Found: no camera"):
        hub_run.find_set(FakeHub(ports={}))
    with pytest.raises(Refused, match="no camera of the test is behind the USB 3 half 4-1"):
        hub_run.find_set(FakeHub(ports={"3-1.1": OV9281, "3-1.2": C922}), usb3=True)
    lost = FakeHub()
    lost.links.pop("/sys/bus/usb/devices/3-1/port/peer/device")
    with pytest.raises(Refused, match="does not tell the USB 3 half"):
        hub_run.find_set(lost, usb3=True)
    assert hub.calls == [], "no call goes to a node"


def test_t_unx_142_the_parts_for_a_count_of_cameras():
    def run(count):
        return [part for part in hub_run.PARTS if hub_run.not_for(part, count) is None]
    assert run(2) == ["A1", "A2", "B1", "B2", "E1", "F1"]
    assert "only A, B, E1 and F1 run" in hub_run.not_for("C1", 2)
    assert run(3) == ["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "C4", "C5", "C6", "D1", "D2", "E1", "F1"]
    assert len(set(hub_run.orders(3))) == 6
    for count in (4, 5, 6):
        found = hub_run.orders(count)
        assert len(set(found)) == 6 and all(sorted(order) == list(range(count)) for order in found)
        assert {order[0] for order in found} == {order[-1] for order in found} == set(range(count))


@ON_LINUX
def test_t_unx_142_the_set_of_the_usb_3_part():
    """F1 holds the cameras at USB 2 speed behind the hub, and they must not stream."""
    hub = FakeHub()
    hub.calls.clear()
    found = hub_run.set_of_part(hub, "F1", usb3=True)
    assert found.allowed == {"4-1.4": "1bcf:2d50"} and sorted(found.neighbours) == ["3-1.1", "3-1.2", "3-1.3"]
    assert [camera.label for camera in found.cameras] == [AR]
    with pytest.raises(Refused, match="F1 needs SKELLYCAM_HUB_USB3=1"):
        hub_run.set_of_part(hub, "F1")
    # only B and F take it: each other part has the cameras at USB 2 speed only
    assert [part for part in hub_run.PARTS if AR in [camera.label for camera in hub_run.set_of_part(hub, part, usb3=True).cameras]
            ] == ["B1", "B2", "F1"]
    assert hub.calls == [], "no call goes to a node"


def test_t_unx_142_the_usb_3_part_needs_no_usb_2_camera():
    def f1(ports, hub=None):
        found = hub_run.set_of_part(FakeHub(ports=ports), "F1", hub, usb3=True)
        return found.hub, ports_of(found), sorted(found.neighbours)
    assert f1({"4-1.4": AR0234}) == ("3-1", [("a-AR0234", "4-1.4")], [])
    assert f1({"4-1.4": AR0234}, "3-1") == ("3-1", [("a-AR0234", "4-1.4")], [])
    assert f1({"3-1.1": OV9281, "4-1.4": AR0234, "4-3": KIYO}) == ("3-1", [("b-AR0234", "4-1.4")], ["3-1.1"])
    # another hub has more cameras at USB 2 speed, but no camera at USB 3 speed
    more = {"3-2.1": OV9281, "3-2.2": C922, "4-1.4": AR0234}
    assert f1(more) == ("3-1", [("a-AR0234", "4-1.4")], [])
    with pytest.raises(Refused, match="no camera of the test is behind the USB 3 half of a hub"):
        f1({"3-1.1": OV9281, "3-1.2": C922, "4-3": KIYO})
    with pytest.raises(Refused, match="2 to 6 cameras"):  # each other part needs two, also B with the USB 3 camera
        hub_run.set_of_part(FakeHub(ports={"3-1.1": OV9281, "4-1.4": AR0234}), "B1", usb3=True)


def test_t_unx_142_the_rows_around_a_damaged_or_early_buffer():
    period = 33_333_333
    log = [[n, n, n * period, n * period + 9, 100] for n in range(20)]
    assert hub_run.rows_around(log) == [] == hub_run.rows_around([])
    log[1][4], log[19][4], log[10][2] = -100, 0, log[9][2] + period // 3  # damaged; empty; early
    assert [row[0] for row in hub_run.rows_around(log)] == [0, 1, 2, 3, 4, *range(7, 14), 16, 17, 18, 19]
    late = [[n, n, n * period, n * period + 9, 100] for n in range(20)]
    late[9][3] = late[10][3] - 1_000_000  # the read was blocked: the times of the driver are right, the arrival is late
    assert [row[0] for row in hub_run.rows_around(late)] == list(range(7, 14))


def test_t_unx_142_a_camera_in_use_refuses_the_run(tmp_path):
    hub = FakeHub(ports={**USUAL, "3-1.4": KIYO})
    found = hub_run.find_set(hub)
    folder = tmp_path / "123" / "fd"
    folder.mkdir(parents=True)
    (tmp_path / "123" / "comm").write_text("other-app\n")
    run_linux.refuse_when_in_use(hub, found, proc=str(tmp_path))
    os.symlink("/dev/video3", folder / "7")  # the metadata node of the second OV9281
    with pytest.raises(Refused, match="other-app has b-OV9281 at 3-1.2 open"):
        run_linux.refuse_when_in_use(hub, found, proc=str(tmp_path))
    hub.set_alt(hub.cameras[6], 10)
    with pytest.raises(Refused, match="the held camera at 3-1.4 has the alternate setting 10"):
        run_linux.refuse_when_in_use(hub, found, proc=str(tmp_path / "none"))
    hub.set_alt(hub.cameras[2], 9)
    with pytest.raises(Refused, match="c-C922 at 3-1.3 has the alternate setting 9"):
        run_linux.refuse_when_in_use(hub, found, proc=str(tmp_path / "none"))


def test_t_unx_142_the_kernel_lines_and_the_sent_bytes():
    entry = dict(__REALTIME_TIMESTAMP="1000000", _HOSTNAME="secret-host")
    text = "\n".join(json.dumps({**entry, "MESSAGE": message}) for message in (
        "usb 1-4.2: Not enough bandwidth for altsetting 9", "usb 1-4.2: SerialNumber: 123", [1, 2]))
    assert run_linux.parse_kernel_lines(text) == [
        ["1970-01-01T00:00:01.000+00:00", "usb 1-4.2: Not enough bandwidth for altsetting 9"]]
    damaged = text + '\n{"MESSAGE": "Not enough bandwidth"}\n{"MESS\n[]'
    assert run_linux.parse_kernel_lines(damaged)[0][1].startswith("usb 1-4.2: Not enough")
    assert run_linux.parse_kernel_lines(damaged)[1:] == ["3 lines of the journal cannot be read"]
    # 60 frames of 100 kB in 2 s; a frame with the error flag has a negative size
    assert hub_run.sent_mbit_s([[i, i, 0, i * 33_333_333, -100_000 if i % 3 else 100_000] for i in range(61)]) == 24.0
    assert hub_run.sent_mbit_s([]) is None

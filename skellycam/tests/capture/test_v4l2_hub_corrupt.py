r"""T-UNX-160 to 165 (specs/unix-capture.md 6.3): why are images of the AR0234 behind the USB hub corrupt?

T-UNX-160 is the run on the real cameras, in ten steps. The other tests run the code of `hub_corrupt_run.py` on the V4L2
fake, and need no camera.

T-UNX-160 has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user. One command
runs one step, and no camera streams between two steps:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HUB_MAIN=<name> SKELLYCAM_HARDWARE_RESULTS=<file>.jsonl uv run pytest -s \
        "skellycam/tests/capture/test_v4l2_hub_corrupt.py::test_t_unx_160_the_corrupt_run[01-A]"

`SKELLYCAM_HUB_MAIN` is a part of the name of the AR0234 under test that the other AR0234 does not have. Use one results
file, on a disk and outside each git repository, for all steps.

| Step | What a person does before it | What runs |
|---|---|---|
| 01-A | Take the Razer Kiyo Pro and one OV9281 out of the hub. Put the two AR0234 into the hub | The AR0234 under test |
| 02-B | Nothing | The same camera, the OV9281 and the C922 |
| 03-A | Nothing | As 01-A |
| 04-C | Nothing | The two AR0234 |
| 05-A | Nothing | As 01-A |
| 06-F | Change the cable between the hub and the camera under test. Use the same socket | As 01-A |
| 07-A | Put the first cable back, in the same socket | As 01-A |
| 08-J | Unplug the hub from the laptop. Put the camera under test, with its first cable, into that port of the laptop | The camera with no hub |
| 09-A | Put the hub back into that port, and the camera back into its socket of the hub | As 01-A |
| 10-E | Nothing | The camera alone at each rate above 30 fps that it lists at 1280x720, up to 120 fps |

Do not move the camera under test and do not change the light in the whole session: both change the size of the images. When
the cable of the camera cannot be changed, leave 06-F out; the summary then names it as missing.

A step takes about 2.5 minutes, and 10-E about 3.5 minutes. Before it opens a camera, a step reads the USB ports, and it
stops with a text when a camera is not in its place.

Each step has its log (`<results>.<step>.log`) and the lines of its buffers (`<results>.<step>.buffers.jsonl`). This prints
the summary:

    uv run python -m skellycam.tests.capture.hub_corrupt_run <file>.jsonl

Ctrl-C ends a step, and the next step can start. After a stop, a freeze or a kill, the docstring of `test_v4l2_hub.py` tells
how a person clears the stop. Then start the same step again, or the next one.
"""

import json
import os
import signal
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.core.camera.capture.source import CaptureRequest
from skellycam.core.camera.capture.v4l2 import abi, detect
from skellycam.core.camera.capture.v4l2.source import V4L2Source
from skellycam.tests.capture import capture_hardware, hub_corrupt_run, hub_run
from skellycam.tests.capture.camera_guard import KIYO_PRO_SETTING, guard, refuse_the_kiyo_pro
from skellycam.tests.capture.capture_hardware import HardwareApp
from skellycam.tests.capture.fake_source import synthetic_jpeg
from skellycam.tests.capture.fake_v4l2 import MJPG, USB_ROOT, FakeCamera, FakeV4L2System, meta_block, split
from skellycam.tests.capture.hub_corrupt_run import MAIN, STEPS, TEST, Buffer, ImageCounts
from skellycam.tests.capture.hub_run import EndedByPerson, Files, Refused, Stopped
from skellycam.tests.capture.test_v4l2_hub import (
    AR0234, C922, DCXIN, GENERIC, KIYO, OV9281, FakeHub, HubFactory, kinds, own_children)  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_shared_loop import HEIGHT, WIDTH, Feeder, V4L2AppFactory, v4l2_app

ON_LINUX = pytest.mark.skipif(sys.platform != "linux", reason="the hub test runs on Linux")


@pytest.mark.camera_hardware
@ON_LINUX
@pytest.mark.parametrize("step", STEPS)
def test_t_unx_160_the_corrupt_run(monkeypatch, request, step):
    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        hub_run.one_part(request.session.items)
        results = hub_run.files_of_the_run(os.environ).results
        files = Files(results, hub_corrupt_run.paths_of_step(results, step)[0], TEST)
        lock = hub_run.only_run(files)
    except Refused as reason:
        pytest.fail(f"the step does not start, and it opened no camera: {reason}")
    with lock:
        run_on_the_cameras(monkeypatch, files, step)


def run_on_the_cameras(monkeypatch, files, step):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    system = V4L2System()
    try:
        found, facts = hub_corrupt_run.check_step(system, files.results, step, os.environ.get("SKELLYCAM_HUB_MAIN", ""),
                                                  hub_corrupt_run.boot_time())
    except Refused as reason:
        files.record(part=step, kind="refused", reason=str(reason))
        pytest.fail(f"the step does not start, and it opened no camera: {reason}")
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    app = HardwareApp(monkeypatch)
    guard(monkeypatch, app, system, found.allowed)
    print(f"\n{step} runs: {hub_corrupt_run.ARMS[step[-1]]}. Do not move a plug now.")
    try:
        problems = hub_corrupt_run.run_step(app, system, found, facts, files, step)
    except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
        capture_hardware.STOPPED.append(f"{TEST} {step}: {type(error).__name__}: {error}")
        raise
    print(hub_corrupt_run.markdown(hub_corrupt_run.summarize(files.results)))
    print(f"\n{step} is done. Problems: {'; '.join(problems) or 'none'}. The log: {files.log_path}")
    assert not any(hub_corrupt_run.NO_RECORD in problem for problem in problems), problems


# ----- the fake -----

HUB_PORTS = {"3-1.1": OV9281, "3-1.2": C922, "4-1.3": DCXIN, "4-1.4": AR0234, "3-5": C922, "4-3": KIYO}
STRAIGHT = {"4-1": DCXIN, "3-5": C922, "4-3": KIYO}
OV, C9, SECOND = "a-OV9281", "b-C922", "second-AR0234"
TIME_S = 1_790_000_000


class CorruptHub(FakeHub):
    """`FakeHub` with `devnum`, and with the rates 30, 60 and 120 fps of the AR0234."""

    def __init__(self, ports=None, devnum=7):
        super().__init__(budget=9000, ports=ports or HUB_PORTS)
        for camera in self.cameras:
            self.files[f"{USB_ROOT}/{camera.port}/devnum"] = str(devnum)
            if camera.product == "2d50":
                camera.formats = [(MJPG, [(WIDTH, HEIGHT, [(1, 30), (1, 60), (1, 120), (1, 200)]), (640, 480, [(1, 30)])])]


def meta_of(buffer, error=False, own=False):
    """The metadata of a buffer: two blocks with the PTS of its image, and with `own` none of the image before it."""
    from skellycam.core.camera.capture.v4l2 import meta

    blocks = meta.blocks(buffer.meta)
    out = b"" if own else meta_block(blocks[0].ns, blocks[0].sof, blocks[0].pts, (blocks[0].stc, blocks[0].sof))
    for block in blocks[1:]:
        flags = (block.flags & abi.UVC_STREAM_EOF) | (abi.UVC_STREAM_ERR if error else 0)
        out += meta_block(block.ns, block.sof, block.pts, (block.stc, block.sof), flags)
    return out


def faulty(buffer, fault):
    """The buffers of one image. "split": two buffers. "cut": no end mark. "tail": no start mark."""
    half, whole = len(buffer.data) // 2, buffer.meta
    if fault == "split":
        return split(buffer, half, flagged=(0,), step_ns=500_000, metas=(whole, meta_of(buffer, error=True, own=True)))
    if fault in ("cut", "tail"):
        buffer.data = buffer.data[:half] if fault == "cut" else buffer.data[half:]
        buffer.flags |= abi.BUF_FLAG_ERROR
        buffer.meta = meta_of(buffer, error=True)
    return [buffer]


def some(image):
    """Images 10 and 30 of each start and so on are split, and image 20 and so on is cut."""
    return {10: "split", 0: "cut" if image else None}.get(image % 20)


def none(image):
    return None


class CorruptFeeder(Feeder):
    """Frames at `fps` with the fault of `faults(image)`."""

    def __init__(self, system, camera, *, fps, faults, speed=1.0, **options):
        self.period_ns, self.faults = round(1e9 / fps / speed), faults
        super().__init__(system, camera, **options)

    def _run(self):
        node, data = self.system.node(self.camera), synthetic_jpeg(WIDTH, HEIGHT)
        while not self.stop.is_set():
            if not node.streaming:
                self.stop.wait(0.002)
                continue
            start, image, sequence = time.perf_counter_ns() + self.period_ns + self.phase_ns, 0, 0
            while node.streaming and not self.stop.is_set():
                buffer = self.system.frames(1, first=sequence, period_ns=self.period_ns,
                                            start_ns=start + image * self.period_ns)[0]
                buffer.data = data
                time.sleep(max(0.0, (buffer.arrival_ns - time.perf_counter_ns()) / 1e9))
                buffers = faulty(buffer, self.faults(image))
                if not self.paused.is_set():
                    self.system.push(self.camera, *buffers)
                image, sequence = image + 1, sequence + len(buffers)


class StepFactory(HubFactory):
    """`faults`: camera port -> the faults of its images. `fast`: how many opens of the camera under test give images 20 %
    too fast. It can go to a camera process, which then makes its own fake."""

    def __init__(self, ports=None, faults=None, fast=0, devnum=7):
        self.ports, self.faults, self.fast = ports, faults or {}, fast
        super().__init__(CorruptHub(ports, devnum))
        self.rates = []

    def __getstate__(self):
        return dict(self.__dict__, hub=None, systems={}, feeders={}, opened={camera_id: [] for camera_id in self.camera_ids})

    def __setstate__(self, state):
        self.__dict__.update(state)
        self.hub = CorruptHub(self.ports)

    def __call__(self, config):
        source = super().__call__(config)
        camera = self.hub.cameras[self.camera_ids.index(config.camera_id)]
        old = self.feeders[config.camera_id]
        old.stop.set()
        old.thread.join(5)
        main = camera.card == "DCXIN Camera"
        speed = 1.2 if main and self.fast > 0 else 1.0
        self.fast -= main
        self.rates.append((camera.port, config.framerate))
        self.feeders[config.camera_id] = CorruptFeeder(self.hub, camera, fps=config.framerate, speed=speed,
                                                       faults=self.faults.get(camera.port, none), phase_ns=old.phase_ns)
        return source


def dry_step(monkeypatch, tmp_path, step, factory=None, on_run=None, workers="thread", **options):
    """(the problems, the lines of the results, the factory) of one step on the fake."""
    if workers == "thread":
        monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    factory = factory or StepFactory()
    results = tmp_path / "results.jsonl"
    files = Files(results, hub_corrupt_run.paths_of_step(results, step)[0], TEST)
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)
    factory.hub.calls.clear()
    found, facts = hub_corrupt_run.check_step(factory.hub, results, step, "DCXIN", TIME_S, proc=str(tmp_path / "no_proc"))
    ours = {camera.camera_id for camera in found.cameras}
    factory.infos = [info.model_copy(update=dict(modes_read=info.camera_id in ours)) for info in factory.infos]
    with v4l2_app(monkeypatch, factory, workers=workers) as app:
        if workers == "thread":
            def close_dict_arrives(loop):  # a camera process flushes its last diagnostics before it ends
                end = time.monotonic() + 2.0
                while app.group.diagnostics(loop.camera_id).get("t_close_ms") is None and time.monotonic() < end:
                    time.sleep(0.005)
            monkeypatch.setattr("skellycam.core.camera.capture.camera_loop.CameraLoop._flush_diagnostics", close_dict_arrives)

        def started(run):
            factory.log = files.log_path
            if on_run is not None:
                on_run(run)
        problems = hub_corrupt_run.run_step(app, factory.hub, found, facts, files, step, on_run=started,
                                            kernel=lambda since: [],
                                            **{**dict(images=90, gap_s=0.0, limit_s=20.0, free_s=0.5), **options})
    return problems, read(results), factory


def read(path):
    text = Path(path).read_text(encoding="utf-8")
    assert "SECRET" not in text, "a serial in the results"
    return [json.loads(line) for line in text.splitlines() if line]


# ----- T-UNX-161: the places of the cameras -----

def place(tmp_path, step, hub, main="DCXIN", boot=TIME_S):
    return hub_corrupt_run.check_step(hub, tmp_path / "r.jsonl", step, main, boot, proc=str(tmp_path / "no_proc"))


def refused(tmp_path, step, hub, **options):
    with pytest.raises(Refused) as reason:
        place(tmp_path, step, hub, **options)
    assert not hub.calls, "a refusal opened a node"
    return str(reason.value)


def ran(tmp_path, step, facts):
    Files(tmp_path / "r.jsonl", test=TEST).record(part=step, kind="place", **facts)


def test_t_unx_161_the_cameras_of_each_step(tmp_path):
    def cameras(step, hub):
        found, facts = place(tmp_path, step, hub)
        ran(tmp_path, step, facts)
        assert all(camera.usb_id != "1532:0e05" for camera in found.cameras)
        return {camera.label: camera.port for camera in found.cameras}
    hub = CorruptHub()
    hub.calls.clear()
    alone = {MAIN: "4-1.3"}
    assert cameras("01-A", hub) == alone
    assert cameras("02-B", hub) == {**alone, OV: "3-1.1", C9: "3-1.2"}
    assert cameras("04-C", hub) == {**alone, SECOND: "4-1.4"}
    assert cameras("06-F", CorruptHub(devnum=8)) == alone
    assert cameras("07-A", CorruptHub(devnum=9)) == alone
    assert cameras("08-J", CorruptHub(STRAIGHT, devnum=10)) == {MAIN: "4-1"}
    assert cameras("09-A", CorruptHub(devnum=11)) == alone
    assert cameras("10-E", CorruptHub(devnum=11)) == alone
    assert not hub.calls, "the check of the places opened a node"


def test_t_unx_161_a_wrong_place_refuses_the_step(tmp_path):
    def without(*ports, **more):
        hub = CorruptHub({**{port: model for port, model in HUB_PORTS.items() if port not in ports}, **more.pop("add", {})},
                         **more)
        hub.calls.clear()
        return hub
    assert "SKELLYCAM_HUB_MAIN is not set" in refused(tmp_path, "01-A", without(), main="")
    assert "2 are plugged in" in refused(tmp_path, "01-A", without(), main="xin")
    assert "0 are plugged in. Found: OV9281 at 3-1.1" in refused(tmp_path, "01-A", without("4-1.3"))
    assert "is straight in the port 4-2 of the laptop" in refused(
        tmp_path, "01-A", without("4-1.3", add={"4-2": DCXIN}))
    assert "runs at USB 2 speed" in refused(tmp_path, "01-A", without("4-1.3", add={"3-1.3": DCXIN}))
    assert "it has C922" in refused(tmp_path, "02-B", without("3-1.1"))
    assert "it has OV9281 and OV9281" in refused(tmp_path, "02-B", without("3-1.2", add={"3-1.2": OV9281}))
    assert "it has none" in refused(tmp_path, "02-B", without("3-1.1", "3-1.2", add={"3-1.1": GENERIC}))
    assert "1 more USB 3 camera" in refused(tmp_path, "04-C", without("4-1.4", add={"4-1.4": KIYO}))
    assert "run the step 01-A first" in refused(tmp_path, "08-J", CorruptHub(STRAIGHT))
    assert "'11-Z' is no step" in refused(tmp_path, "11-Z", without())
    ran(tmp_path, "01-A", place(tmp_path, "01-A", without())[1])
    assert "in the socket of the hub that it had (4-1.3), and it is at 4-1.2" in refused(
        tmp_path, "03-A", without("4-1.3", add={"4-1.2": DCXIN}))
    assert "must be straight in the port 4-1 of the laptop" in refused(tmp_path, "08-J", without())
    assert "was not unplugged since the step 01-A" in refused(tmp_path, "06-F", without())
    ran(tmp_path, "06-F", place(tmp_path, "06-F", without(devnum=8))[1])
    assert place(tmp_path, "06-F", without(devnum=8))  # the same step again
    assert "was not unplugged since the step 06-F" in refused(tmp_path, "07-A", without(devnum=8))
    assert "replugged" not in place(tmp_path, "07-A", without(devnum=8), boot=TIME_S + 1)[1]  # `devnum` starts again


def test_t_unx_161_a_camera_in_use_refuses_the_step(tmp_path):
    hub = CorruptHub()
    hub.calls.clear()
    hub.files[hub.alt_path(hub.cameras[2])] = "8"
    assert "has the alternate setting 8: it streams" in refused(tmp_path, "01-A", hub)
    hub.files[hub.alt_path(hub.cameras[2])] = "0"
    if sys.platform != "win32":
        folder = tmp_path / "proc" / "77" / "fd"
        folder.mkdir(parents=True)
        (folder.parent / "comm").write_text("obs\n")
        os.symlink(place(tmp_path, "01-A", hub)[0].cameras[0].path, folder / "5")
        with pytest.raises(Refused, match="the program obs has main-AR0234 at 4-1.3 open"):
            hub_corrupt_run.check_step(hub, tmp_path / "r.jsonl", "01-A", "DCXIN", TIME_S, proc=str(tmp_path / "proc"))
    Files(tmp_path / "r.jsonl", test=TEST).record(part="01-A", kind="stopped", reason="x")
    assert "part 01-A stopped" in refused(tmp_path, "02-B", hub)


# ----- T-UNX-162: the counts -----

PERIOD = 1_600_000  # of the PTS, at 48 MHz and 30 fps


def counted(*buffers):
    """`buffers`: (part, number, marks, flagged, PTS or None, corrupt). One arrives each 33 ms."""
    counts = ImageCounts()
    for at, (part, number, marks, flagged, pts, corrupt) in enumerate(buffers):
        ns = at * 33_333_333
        counts.add(Buffer(part, number, at, 1000, flagged, marks, b"", b"", ns, ns, None, False, corrupt),
                   [["40", 1]] if flagged else [], [] if pts is None else [pts % (1 << 32)], 0 if pts is None else 2)
    return counts.facts()


def good(number, pts):
    return "image", number, 3, False, pts, False


def test_t_unx_162_the_kinds_of_corrupt_images():
    facts = counted(("first", None, None, True, None, False), ("early", None, 2, False, None, False), good(0, 0),
                    ("image", 1, 1, True, PERIOD, True), ("piece", 1, 0, False, PERIOD, False),
                    ("piece", 1, 2, False, None, False),  # split in 3
                    ("image", 2, 1, True, 2 * PERIOD, True), ("image", 3, 2, False, 3 * PERIOD, True),  # cut, no start
                    ("image", 4, 3, True, 4 * PERIOD, True), good(5, 5 * PERIOD), good(6, 6 * PERIOD))
    assert {key: facts[key] for key in ("buffers", "images", "corrupt", "split", "cut", "flag_only", "no_start", "no_end",
                                        "early", "pieces", "flagged", "flagged_with_error_bit", "pieces_with_no_pts")} == dict(
        buffers=10, images=6, corrupt=4, split=1, cut=2, flag_only=1, no_start=1, no_end=1, early=1, pieces=2, flagged=3,
        flagged_with_error_bit=3, pieces_with_no_pts=1), facts  # image 6 waits for its later pieces
    assert facts["most_buffers_of_an_image"] == 3 and (facts["numbers_too_many"], facts["images_with_no_number"]) == (0, 0)
    assert facts["bytes"] == 10_000 and facts["sequence_gaps"] == 0, facts


def test_t_unx_162_the_open_case_and_its_runs():
    lost = [("image", 1, 1, True, PERIOD, True)] + [("piece", 1, 0, True, step * PERIOD, False) for step in (2, 2, 3)]
    facts = counted(good(0, 0), *lost, good(2, 4 * PERIOD), ("image", 3, 1, True, 5 * PERIOD, True),
                    ("piece", 3, 2, True, 6 * PERIOD, False), good(4, 7 * PERIOD), good(5, 8 * PERIOD))
    # the images 2 and 3 of the camera, and later 6, have no number
    assert (facts["open_cases"], facts["longest_open_run"], facts["images_with_no_number"]) == (3, 2, 3), facts
    assert (facts["images"], facts["corrupt"], facts["cut"], facts["split"]) == (8, 5, 4, 1), facts  # the image 2 has two buffers
    assert facts["no_start"] == 3, facts
    assert facts["numbers_too_many"] == 0 and facts["longest_ms_with_no_mark"] == 100.0, facts


def test_t_unx_162_numbers_against_the_time_of_the_camera():
    near_the_wrap = (1 << 32) - 2 * PERIOD
    facts = counted(*(good(number, near_the_wrap + number * PERIOD) for number in range(6)))
    assert (facts["numbers_too_many"], facts["images_with_no_number"], facts["camera_fps"]) == (0, 0, 30.0), facts
    # one image with two numbers: the second one is at the same time of the camera
    twice = [good(0, 0), good(1, PERIOD), good(2, PERIOD), good(3, 2 * PERIOD), good(4, 3 * PERIOD), good(5, 4 * PERIOD)]
    assert counted(*twice)["numbers_too_many"] == 1


# ----- T-UNX-163: the lines of the buffers -----

def id_of(system):
    return detect.scan(system, probe=False).cameras[0].camera_id


def recorded(monkeypatch, tmp_path, faults, count):
    """The lines of `Recorder` for one open of the source on the fake, and the JPEG of each image."""
    system = FakeV4L2System(FakeCamera(0).with_controls())
    camera, path = system.cameras[0], tmp_path / "buffers.jsonl"
    data = synthetic_jpeg(WIDTH, HEIGHT)
    buffers, sequence = [], 0
    for image, base in enumerate(system.frames(count)):
        base.data, base.sequence = data, sequence
        parts = faulty(base, faults(image))
        buffers, sequence = buffers + parts, sequence + len(parts)
    source = V4L2Source(system=system)
    synced = []
    fsync = os.fsync
    monkeypatch.setattr(hub_corrupt_run.os, "fsync", lambda number: (synced.append(threading.current_thread().name),
                                                                     fsync(number)))
    hub_corrupt_run.Recorder(source, path, dict(part="01-A", run="x", start=1, fps=30.0, camera=MAIN))
    system.push(camera, *buffers)
    source.open(CaptureRequest(id_of(system), WIDTH, HEIGHT, 30.0))
    end = time.monotonic() + 5
    while system.node(camera).pending and time.monotonic() < end:
        source.read_frame(0.05)
    time.sleep(0.1)
    source.close()
    return read(path), data, synced, source


def test_t_unx_163_the_lines_around_each_corrupt_buffer(monkeypatch, tmp_path):
    faults = {10: "split", 25: "cut", 26: "tail"}
    lines, data, synced, source = recorded(monkeypatch, tmp_path, faults.get, 40)
    buffers, half = kinds(lines, "buffer"), len(data) // 2
    # image 10 has the sequences 10 and 11; the images 25 and 26 have 26 and 27
    assert [line["sequence"] for line in buffers] == [*range(7, 15), *range(23, 31)], buffers
    by = {line["sequence"]: line for line in buffers}
    assert [(by[at]["part_of"], by[at]["number"], by[at]["start_mark"], by[at]["end_mark"], by[at]["flag"], by[at]["size"])
            for at in (9, 10, 11, 12, 26, 27)] == [
        ("image", 8, True, True, False, len(data)), ("image", 9, True, False, True, half),
        ("piece", 9, False, True, False, len(data) - half), ("image", 10, True, True, False, len(data)),
        ("image", 24, True, False, True, half), ("piece", 24, False, True, True, len(data) - half)]
    assert by[10]["head"] == data[:16].hex() and by[10]["tail"] == data[half - 16:half].hex()
    assert by[11]["head"] == data[half:half + 16].hex() and by[11]["tail"] == data[-16:].hex()
    assert set(by[10]) == {"test", "part", "run", "start", "fps", "camera", "kind", "part_of", "number", "sequence", "size",
                           "flag", "start_mark", "end_mark", "head", "tail", "driver_ns", "camera_ns", "arrival_ns", "pts", "headers",
                           "meta_flag"}
    assert by[11]["headers"] == [["4c", 1], ["4e", 1]] and len(by[11]["pts"]) == 1, by[11]  # error, SCR, PTS; then the end
    assert by[10]["pts"][-1] == by[11]["pts"][0] and len(by[10]["pts"]) == 2
    assert by[27]["camera_ns"] is not None and 0 < by[27]["driver_ns"] - by[27]["camera_ns"] < 40_000_000, by[27]
    counts = kinds(lines, "counts")[-1]
    assert counts["final"] is True and (counts["corrupt"], counts["split"], counts["cut"]) == (3, 1, 2), counts
    assert (counts["open_cases"], counts["no_start"], counts["images"]) == (1, 1, 38), counts  # the app counts 37
    assert synced and set(synced) == {"buffer record"}, "the capture thread wrote to the disk"
    # no other byte of an image: each line is short
    assert max(len(json.dumps(line)) for line in buffers) < 1500


def test_t_unx_163_a_second_open_goes_on_in_the_file(monkeypatch, tmp_path):
    lines, _, _, source = recorded(monkeypatch, tmp_path, lambda image: None, 12)
    assert kinds(lines, "buffer") == [] and kinds(lines, "counts")[-1]["images"] == 10  # the first is dropped, the last waits
    system = source._system
    system.push(system.cameras[0], *system.frames(3))
    source.open(CaptureRequest(id_of(system), WIDTH, HEIGHT, 30.0))
    source.close()
    assert len(kinds(read(tmp_path / "buffers.jsonl"), "counts")) == 2


def test_t_unx_163_a_disk_that_is_slow_does_not_stop_the_capture(monkeypatch, tmp_path):
    monkeypatch.setattr(hub_corrupt_run.os, "fsync", lambda number: time.sleep(0.4))
    source = SimpleNamespace(_on_buffer=lambda *_: None, _read_meta=lambda meta: None, close=lambda: None, _join=SimpleNamespace(add=None), _count=0,
                             _stamps=SimpleNamespace(add_meta=None))
    recorder = hub_corrupt_run.Recorder(source, tmp_path / "b.jsonl", {})
    buffer = SimpleNamespace(sequence=1, bytesused=0, flags=abi.BUF_FLAG_ERROR, timestamp=SimpleNamespace(tv_sec=0, tv_usec=0))
    longest = 0.0
    for _ in range(100):
        began = time.perf_counter()
        recorder.on_buffer(None, None, buffer, 0)
        longest = max(longest, time.perf_counter() - began)
        time.sleep(0.001)
    assert longest < 0.2, longest


# ----- T-UNX-164: the summary -----

def test_t_unx_164_compare():
    compare = hub_corrupt_run.compare
    assert compare((80, 3900), (125, 3900), 1.0) == "more"  # a factor of 1.56 at the least share that was seen
    assert compare((80, 3900), (125, 3900), 4.0) == "unclear"  # the A steps differ much
    assert compare((125, 3900), (80, 3900), 1.0) == "less"
    assert compare((200, 3900), (220, 3900), 1.0) == "same"
    assert compare((200, 3900), (0, 3900), 1.0) == "near 0"
    assert compare((9, 3900), (90, 3900), 1.0) == "no comparison"
    assert compare((200, 3900), (0, 0), 1.0) == "no comparison"


def test_t_unx_164_the_length_shows_a_factor_of_one_and_a_half():
    """In 4 of 5 runs, at the least share of this camera (2.1 % of the images)."""
    import random

    draw, seen = random.Random(5), 0
    for _ in range(300):
        low, high = (sum(draw.random() < share for _ in range(hub_corrupt_run.IMAGES)) for share in (0.021, 0.0315))
        ratio = (high / low)
        z = hub_corrupt_run.math.log(ratio) / (1 / low + 1 / high) ** 0.5
        seen += z > 1.96
    assert seen >= 0.75 * 300, seen


@pytest.mark.parametrize("against, overload, cable", [
    (dict(B="more", C="more", F="same", J="near 0"), "fits", "does not fit"),
    (dict(B="same", C="more", F="same", J="near 0"), "fits", "does not fit"),
    (dict(B="more", C="more", F="less", J="near 0"), "does not fit", "does not fit"),
    (dict(B="more", C="more"), "open", "does not fit"),
    (dict(B="same", C="same", F="less", J="near 0"), "does not fit", "fits"),
    (dict(B="same", C="same", F="same", J="near 0"), "does not fit", "open"),
    ({"B": "same", "C": "same", "F": "less", "E at 120 fps": "more"}, "does not fit", "open"),
    (dict(B="same", C="unclear", F="less"), "open", "open"),
    (dict(B="no comparison", C="no comparison"), "open", "open")])
def test_t_unx_164_the_prediction_that_fits(against, overload, cable):
    found = hub_corrupt_run.predictions(against, True)
    assert (found["overload"], found["cable_plug_or_signal"]) == (overload, cable)
    assert "broken" not in found["text"] and "no step A" in hub_corrupt_run.predictions(against, False)["text"]


def session(results, shares, images=3900):
    """The files of a session: step -> the corrupt images of the camera under test."""
    for step, corrupt in shares.items():
        fps = 60.0 if step == "10-E" else 30.0
        Files(results, test=TEST).record(part=step, kind="request", fps=fps, cameras={MAIN: dict(code=None, usb_alt_mbit_s=655.4)})
        counts = dict(ImageCounts().counts, images=images, corrupt=corrupt, cut=corrupt, buffers=images, bytes=images * 120_000)
        line = dict(counts, kind="counts", part=step, run="x", start=1, fps=fps, camera=MAIN, numbers_too_many=0,
                    images_with_no_number=0, images_with_a_pts=images, seconds=images / fps, most_buffers_of_an_image=1,
                    longest_open_run=0, longest_ms_with_no_mark=0.0)
        path = hub_corrupt_run.paths_of_step(results, step)[1]
        for number in (1, images):  # the last line of an open is right
            Files(path, test=TEST).record(**{**line, "images": number})


def test_t_unx_164_the_summary_of_a_session(tmp_path):
    results = tmp_path / "r.jsonl"
    session(results, {"01-A": 200, "02-B": 410, "03-A": 210, "04-C": 600, "06-F": 205, "08-J": 0})
    found = hub_corrupt_run.summarize(results)
    assert found["against"] == dict(B="more", C="more", F="same", J="near 0") and found["overload"] == "fits", found
    row = found["rows"][0]
    assert (row["per_1000"], row["per_gb"], row["sent_mbit_s"], row["reserved_mbit_s"]) == (51.28, 427.35, 28.8, 655.4), row
    text = hub_corrupt_run.markdown(found)
    assert "Missing arms: E (A at each higher rate); D (" in text and "| 02-B | main-AR0234 | 30 | 3900 | 410 |" in text, text
    assert "does not say which part is broken" in text and "The overload prediction fits." in text
    # with no step at all
    empty = hub_corrupt_run.summarize(tmp_path / "none.jsonl")
    assert set(empty["missing"]) == set("ABCFJE") | set("DGHIKL") and hub_corrupt_run.markdown(empty)


# ----- T-UNX-165: the steps through the app -----

@pytest.mark.capture_timing
def test_t_unx_165_the_whole_order(monkeypatch, tmp_path):
    layouts = {"06-F": (HUB_PORTS, 8), "07-A": (HUB_PORTS, 9), "08-J": (STRAIGHT, 10), "09-A": (HUB_PORTS, 11),
               "10-E": (HUB_PORTS, 11)}
    opened = {}
    for step in STEPS:
        ports, devnum = layouts.get(step, (HUB_PORTS, 7))
        faults = {} if step == "08-J" else {"4-1.3": some}
        problems, lines, factory = dry_step(monkeypatch, tmp_path, step, StepFactory(ports, faults, devnum=devnum))
        assert problems == [], (step, problems)
        assert lines[-1]["kind"] == "end" and set(lines[-1]["usb_alt"].values()) == {"0"}
        opened[step] = factory.rates
        assert not any(port == "4-3" for port, _ in factory.rates), "the Razer Kiyo Pro was opened"
    main = [("4-1.3", 30.0)] * 2
    assert all(opened[step] == main for step in STEPS if step[-1] in "AF")
    assert sorted(set(opened["02-B"])) == [("3-1.1", 30.0), ("3-1.2", 30.0), ("4-1.3", 30.0)]
    assert sorted(set(opened["04-C"])) == [("4-1.3", 30.0), ("4-1.4", 30.0)] and opened["08-J"] == [("4-1", 30.0)] * 2
    assert opened["10-E"] == [("4-1.3", 60.0), ("4-1.3", 120.0)] * 2  # not 200 fps, and not 30
    found = hub_corrupt_run.summarize(tmp_path / "results.jsonl")
    rows = {(row["step"], row["camera"], row["fps"]): row for row in found["rows"]}
    row = rows["01-A", MAIN, 30.0]
    assert row["images"] > 60 and row["split"] >= 4 and row["cut"] >= 2 and row["corrupt"] == row["split"] + row["cut"], row
    assert (row["numbers_too_many"], row["images_with_no_number"], row["too_fast"], row["starts"]) == (0, 0, 0, 2), row
    assert (row["open_cases"], row["no_start"], row["reserved_mbit_s"]) == (0, 0, 184.3) and row["warning_on"] >= 1, row
    for key, one in rows.items():
        assert (one["numbers_too_many"], one["images_with_no_number"]) == (0, 0), (key, one)
        assert one["images_with_a_pts"] >= one["images"] > 60 and one["pieces_with_no_pts"] == 0, (key, one)
        assert abs(one["camera_fps"] / key[2] - 1) < 0.02, (key, one)
        # the last image of each start is not counted, and it can be a cut one: its buffer is in the flagged ones
        assert 0 <= one["flagged_with_error_bit"] - one["cut"] <= one["starts"], (key, one)
    assert rows["02-B", OV, 30.0]["corrupt"] == 0 and rows["08-J", MAIN, 30.0]["corrupt"] == 0
    assert set(found["missing"]) == set("DGHIKL") and set(found["against"]) == {*"BCFJ", "E at 60 fps", "E at 120 fps"}


@pytest.mark.capture_timing
def test_t_unx_165_a_false_too_fast_is_a_result(monkeypatch, tmp_path):
    problems, lines, factory = dry_step(monkeypatch, tmp_path, "01-A", StepFactory(fast=1))
    assert any("no images, because main-AR0234 did not run" in text for text in problems), problems
    assert len(factory.rates) == 3 and len(kinds(lines, "look")) == 2 and not kinds(lines, "stopped")
    row, = hub_corrupt_run.summarize(tmp_path / "results.jsonl")["rows"]
    assert (row["starts"], row["too_fast"]) == (3, 1), row


@pytest.mark.capture_timing
def test_t_unx_165_a_record_that_stops_is_a_problem(monkeypatch, tmp_path):
    monkeypatch.setattr(hub_corrupt_run.Recorder, "_write", lambda recorder: None)
    problems, lines, _ = dry_step(monkeypatch, tmp_path, "01-A")
    assert problems == [f"step 01-A: {hub_corrupt_run.NO_RECORD}"] and not kinds(lines, "stopped")


@pytest.mark.capture_timing
def test_t_unx_165_the_limits_of_the_run(monkeypatch, tmp_path):
    def fast(run):
        detect = run.detect

        def detect_and_break():
            detect()
            change(run)
        run.detect = detect_and_break

    def change(run):
        run.configs[SECOND] = run.configs[SECOND].model_copy(update=dict(framerate=60.0))
    with pytest.raises(Stopped, match="above 30 fps runs alone"):
        dry_step(monkeypatch, tmp_path / "two", "04-C", on_run=fast)

    def change(run):  # noqa: F811 - the next change
        run.configs[MAIN].resolution.width, run.configs[MAIN].resolution.height = 640, 480
    with pytest.raises(Stopped, match="640x480 at 30 fps is outside the limits"):
        dry_step(monkeypatch, tmp_path / "small", "01-A", on_run=fast)
    config = SimpleNamespace(resolution=SimpleNamespace(width=1280, height=720), framerate=30.0)
    hub_corrupt_run.within_limits([config, config])
    for wrong in (15.0, 200.0):
        with pytest.raises(Stopped, match="outside the limits"):
            hub_corrupt_run.within_limits([SimpleNamespace(resolution=config.resolution, framerate=wrong)])


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_165_ctrl_c_closes_the_cameras_and_the_next_step_runs(monkeypatch, tmp_path, own_children):  # noqa: F811
    """With a real camera process."""
    children = []

    def press(run):
        stream = run._stream

        def pressed(fps):
            children.extend(hub_run.multiprocessing.active_children())
            threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
            stream(fps)
        run._stream = pressed
    with pytest.raises(EndedByPerson):
        dry_step(monkeypatch, tmp_path, "01-A", StepFactory(faults={"4-1.3": some}), on_run=press, workers="process", images=3900)
    assert children and not any(child.is_alive() for child in children)
    lines = read(tmp_path / "results.jsonl")
    close, = kinds(lines, "close")
    assert close["cameras"][MAIN]["restore_ok"] is True and lines[-1]["kind"] == "end"
    assert [line["kind"] for line in lines[-2:]] == ["ended by a person", "end"]
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
    counts = kinds(read(hub_corrupt_run.paths_of_step(tmp_path / "results.jsonl", "01-A")[1]), "counts")
    assert counts[-1]["final"] is True and counts[-1]["images"] > 10, counts
    assert dry_step(monkeypatch, tmp_path, "02-B")[0] == []


@pytest.mark.capture_timing
def test_t_unx_165_a_stopped_session_goes_on(monkeypatch, tmp_path):
    def pause(run):
        stream = run._stream

        def paused(fps):
            time.sleep(0.5)
            for feeder in factory.feeders.values():
                feeder.paused.set()
            stream(fps)
        run._stream = paused
    factory = StepFactory(faults={"4-1.3": some})
    with pytest.raises(Stopped, match="main-AR0234 is dead: stalled"):
        dry_step(monkeypatch, tmp_path, "01-A", factory, on_run=pause, images=600)
    assert not any(node.streaming for node in factory.hub.nodes.values()) and factory.hub.handles == {}, "a node is open"
    results = tmp_path / "results.jsonl"
    with pytest.raises(Refused, match="part 01-A stopped"):
        dry_step(monkeypatch, tmp_path, "02-B")
    assert hub_corrupt_run.summarize(results)["rows"][0]["images"] > 5  # the images before the stop count
    with results.open("a") as file:
        file.write('\n{"kind": "cleared", "reason": "x"}\n')
    assert dry_step(monkeypatch, tmp_path, "03-A")[0] == []

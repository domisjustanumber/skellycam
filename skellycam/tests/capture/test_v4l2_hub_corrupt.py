r"""T-UNX-160 to 165 (specs/unix-capture.md 6.3): why are images of the AR0234 behind the USB hub corrupt?

T-UNX-160 is the run on the real cameras, in 14 steps. The other tests run the code of `hub_corrupt_run.py` on the V4L2
fake, and need no camera.

T-UNX-160 has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user. One command
runs one step, and no camera streams between two steps:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HUB_MAIN=<name> SKELLYCAM_HARDWARE_RESULTS=<file>.jsonl uv run pytest -s \
        "skellycam/tests/capture/test_v4l2_hub_corrupt.py::test_t_unx_160_the_corrupt_run[01-A]"

`SKELLYCAM_HUB_MAIN` is a part of the name of the AR0234 under test: `DCXIN`. The other AR0234 has the name `DECXIN Camera`, so
look at the letters with care. To find the camera, run this command and unplug one AR0234. It opens no camera:

    uv run python -m skellycam.tests.capture.hub_corrupt_run --find DCXIN

Use one results file, on a disk and outside each git repository, for all steps. `SKELLYCAM_HARDWARE_HOLD` must not be set.

| Step | What a person does before it | What runs |
|---|---|---|
| 01-A | Take the Razer Kiyo Pro and one OV9281 out of the hub. Put the two AR0234 into the hub, each with a USB 3 cable | The AR0234 under test |
| 02-B, 06-B | Nothing | The same camera, the OV9281 and the C922 |
| 04-C, 08-C | Nothing | The two AR0234 |
| 03-A, 05-A, 07-A, 09-A | Nothing | As 01-A |
| 10-F | Put another USB 3 cable between the hub and the camera under test. Use the same socket | As 01-A |
| 11-A | Put the first cable back, in the same socket | As 01-A |
| 12-J | Unplug the hub from the laptop. Put the camera under test, with its first cable, into that port of the laptop | The camera with no hub |
| 13-A | Put the hub back into that port, and the camera back into its socket of the hub | As 01-A |
| 14-E | Nothing | The camera alone at each rate above 30 fps that it lists at 1280x720, up to 120 fps |

Do not move the camera under test and do not change the light in the whole session: both change the size of the images.

A step takes about 3 minutes, and 14-E about 5 minutes. For a session that is 12 minutes shorter, leave out 06-B to 09-A: it
decides less often (ADR-V9AG item 2). Before it opens a camera, a step reads the USB ports, and it stops with a text when a
camera is not in its place. With a cable that has no USB 3, 10-F stops and says so: take another cable and start it again.

Each step has its log (`<results>.<step>.log`) and the lines of its buffers (`<results>.<step>.buffers.jsonl`). This prints
the summary:

    uv run python -m skellycam.tests.capture.hub_corrupt_run <file>.jsonl

Ctrl-C ends a step, and the next step can start. After a stop, a freeze or a kill, the docstring of `test_v4l2_hub.py` tells
how a person clears the stop. Then start the same step again, or the next one.
"""

import contextlib
import json
import math
import mmap
import os
import random
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.core.camera.capture.source import CaptureRequest
from skellycam.core.camera.capture.v4l2 import abi, detect
from skellycam.core.camera.capture.v4l2 import source as v4l2_source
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

# T-UNX-142 (`test_v4l2_hub.py`) and the source run on each system. This run does not: on Windows, two camera threads that add
# lines to the one file of the buffers write over each other's lines. Linux moves to the end and writes in one step
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the run runs on Linux only: cameras add lines to one file")


@pytest.mark.camera_hardware
@pytest.mark.parametrize("step", STEPS)
def test_t_unx_160_the_corrupt_run(monkeypatch, request, step):
    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        hub_corrupt_run.refuse_held(os.environ)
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
    print(f"\n{step} runs: {hub_corrupt_run.ARMS[step[-1]]}. The camera under test, {facts['name']}, is at {facts['port']}. "
          "Do not move a plug now.")
    try:
        problems = hub_corrupt_run.run_step(app, system, found, facts, files, step)
    except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
        capture_hardware.STOPPED.append(f"{TEST} {step}: {type(error).__name__}: {error}")
        raise
    print(hub_corrupt_run.markdown(hub_corrupt_run.summarize(files.results)))
    print(f"\n{step} is done. Problems: {'; '.join(problems) or 'none'}. The log: {files.log_path}")
    assert not any(text in problem for problem in problems
                   for text in (hub_corrupt_run.NO_RECORD, hub_corrupt_run.NO_START)), problems


# ----- the fake -----

HUB_PORTS = {"3-1.1": OV9281, "3-1.2": C922, "4-1.3": DCXIN, "4-1.4": AR0234, "3-5": C922, "4-3": KIYO}
STRAIGHT = {"4-1": DCXIN, "3-5": C922, "4-3": KIYO}
OV, C9, SECOND = "a-OV9281", "b-C922", "second-AR0234"
TIME_S = 1_790_000_000


class CorruptHub(FakeHub):
    """`FakeHub` with `devnum`, and with the rates 30, 60 and 120 fps of the AR0234."""

    def __init__(self, ports=None, devnum=7, calls=True):
        super().__init__(budget=9000, ports=ports or HUB_PORTS)
        for camera in self.cameras:
            self.files[f"{USB_ROOT}/{camera.port}/devnum"] = str(devnum)
            if camera.product == "2d50":
                camera.formats = [(MJPG, [(WIDTH, HEIGHT, [(1, 30), (1, 60), (1, 120), (1, 200)]), (640, 480, [(1, 30)])])]
        self.made_up = None
        if not calls:
            self.calls.clear()

    def _dqbuf(self, node, handle, buffer):
        with self._condition:
            image = node.pending[0] if node.pending and not node.meta else None
            super()._dqbuf(node, handle, buffer)
        _taken.image = self.made_up, image


_taken = threading.local()  # the image that this thread, the one of a source, took last


def arrival_clock():
    """The clock of `V4L2Source` for the arrival of the image that it took. A stop of the machine while the image was on its way to the app is
    not in it: see `MadeUp`."""
    (made_up, image), _taken.image = getattr(_taken, "image", (None, None)), (None, None)
    now = time.perf_counter_ns()
    if made_up is None or image is None or not made_up.recording or now - image.arrival_ns < WAIT_NS:
        return now
    return now - max(0, min(now - image.arrival_ns, made_up.stopped_since(getattr(image, "stopped_ns", made_up.stopped_ns))))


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


WAIT_NS = 20_000_000  # an image that waits less for the app is not looked at
LEAST_STOP_NS = 10_000_000  # a shorter pause of the witness is no stop of the machine
WITNESS = """
import mmap, os, sys, time
values, parent = memoryview(mmap.mmap(os.open(sys.argv[1], os.O_RDWR), 0)).cast("q"), os.getppid()
last = time.perf_counter_ns()
while os.getppid() == parent:
    time.sleep(0.002)
    now = time.perf_counter_ns()
    if now - last > %d:
        values[1] += now - last - 2_000_000
    values[0] = last = now
""" % LEAST_STOP_NS


class MadeUp:
    """The time that the fake cameras stood still, because the whole machine did, for example a CI runner. A feeder then gave all late images at
    once, the app keeps only the newest one, and the check "rows for 90 % of the time" measured the machine. In a recording, a feeder that is
    more than one image late now goes on from there at its rate, and the stop waits until it gave each image that was due before the stop. The
    arrival of an image that was on its way to the app has no stop in it (`arrival_clock`).

    A witness tells if the machine stood still: a small process of its own that wakes each 2 ms and adds up its pauses. The feeders are in the
    process of the camera loop, so code of the app that holds the GIL makes them late too. The witness then runs on, nothing is made up, and
    the app loses the same images as before."""

    LIMIT_S = 20.0

    def __init__(self, count):
        handle, self.path = tempfile.mkstemp(prefix="skellycam-witness-")
        os.truncate(handle, 8 * (3 + count))
        os.close(handle)
        self._mapped, self.witness = None, subprocess.Popen([sys.executable, "-I", "-S", "-c", WITNESS, self.path])
        assert self.stopped_since(0) >= 0 and self.values[0], "the witness does not run"

    def __getstate__(self):  # to a camera process
        return dict(path=self.path, _mapped=None, witness=None)

    @property
    def values(self):
        """The last sign of the witness, the time that it stood still, if a recording runs, and for each camera when its next image is due with
        no stop of the machine (0: no stream)."""
        if self._mapped is None:
            with open(self.path, "r+b") as file:
                self._mapped = memoryview(mmap.mmap(file.fileno(), 0)).cast("q")
        return self._mapped

    @property
    def stopped_ns(self):
        return self.values[1]

    @property
    def recording(self):
        return bool(self.values[2])

    def stopped_since(self, before_ns):
        """How long the witness stood still since its count was `before_ns`. A stop that is not in the count yet makes its last sign old: this then
        waits for the next one. With a new sign it does not wait, because in one process with 6 cameras each wait makes all of them late."""
        now, end = time.perf_counter_ns(), time.monotonic() + 5.0
        while self.values[0] < now - LEAST_STOP_NS and time.monotonic() < end:
            time.sleep(0.001)
        return self.stopped_ns - before_ns

    def due(self, index, at_ns):
        self.values[3 + index] = at_ns

    def watch(self, app):
        start, stop = app.record_start, app.record_stop

        def record_start(folder):
            self.values[2] = 1
            return start(folder)

        def record_stop():
            now, end = time.perf_counter_ns(), time.monotonic() + self.LIMIT_S
            while any(0 < at <= now for at in self.values[3:]) and time.monotonic() < end:
                time.sleep(0.01)
            self.values[2] = 0
            return stop()
        app.record_start, app.record_stop = record_start, record_stop

    def hold_the_machine(self, *pids, times=5, for_s=0.1):
        """Stops these processes and the witness `times` times, as a machine that stands still."""
        names = " ".join(map(str, (self.witness.pid, *pids)))
        return subprocess.Popen(["sh", "-c", f"sleep 0.15; kill -STOP {names}; sleep {for_s}; kill -CONT {names}; " * times])

    def close(self):
        self.witness.kill()
        self.witness.wait()
        os.unlink(self.path)


@contextlib.contextmanager
def made_up(factory):
    factory.made_up, real = MadeUp(len(factory.camera_ids)), v4l2_source.perf_counter_ns
    try:
        yield factory.made_up
    finally:
        v4l2_source.perf_counter_ns = real
        factory.made_up.close()


class CorruptFeeder(Feeder):
    """Frames at `fps` with the fault of `faults(image)`. `made_up` and `index`: see `MadeUp`."""

    def __init__(self, system, camera, *, fps, faults, speed=1.0, made_up=None, index=0, **options):
        self.period_ns, self.faults, self.made_up, self.index = round(1e9 / fps / speed), faults, made_up, index
        super().__init__(system, camera, **options)

    @staticmethod
    def image(data, number):
        return data

    def _run(self):
        node, data, made_up = self.system.node(self.camera), synthetic_jpeg(WIDTH, HEIGHT), self.made_up
        on_its_way_ns = self.system.frames(1, start_ns=0)[0].arrival_ns
        while not self.stop.is_set():
            if not node.streaming:
                self.stop.wait(0.002)
                continue
            start, held, image, sequence = time.perf_counter_ns() + self.period_ns + self.phase_ns, 0, 0, 0
            before = 0 if made_up is None else made_up.stopped_ns  # a stop before this start is not in its times
            while node.streaming and not self.stop.is_set():
                in_recording = made_up is not None and made_up.recording
                if not in_recording:
                    start, held = start + held, 0
                due = start + image * self.period_ns
                if made_up is not None:
                    made_up.due(self.index, due)
                    stopped = made_up.stopped_ns
                time.sleep(max(0.0, (due + held + on_its_way_ns - time.perf_counter_ns()) / 1e9))
                late = time.perf_counter_ns() - due - held - on_its_way_ns
                if in_recording and late > self.period_ns:
                    held += max(0, min(late, made_up.stopped_since(before)))
                    before = made_up.stopped_ns
                elif made_up is not None:  # in time: an earlier stop has no part in the next images
                    before = stopped
                buffer = self.system.frames(1, first=sequence, period_ns=self.period_ns, start_ns=due + held)[0]
                buffer.data = self.image(data, image)
                buffers = faulty(buffer, self.faults(image))
                for one in buffers:
                    one.stopped_ns = before  # the stops of the machine that its times have in them
                if not self.paused.is_set():
                    self.system.push(self.camera, *buffers)
                image, sequence = image + 1, sequence + len(buffers)
            if made_up is not None:
                made_up.due(self.index, 0)


class StepFactory(HubFactory):
    """`faults`: camera port -> the faults of its images. `fast`: how many opens of the camera under test give images 20 %
    too fast. It can go to a camera process, which then makes its own fake."""

    FEEDER = CorruptFeeder
    speeds: dict = {}  # port -> how much faster the camera is than its asked rate
    made_up = None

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
        index = self.camera_ids.index(config.camera_id)
        camera = self.hub.cameras[index]
        if self.made_up is not None:  # here, because a camera process has its own modules and its own fake
            self.hub.made_up, v4l2_source.perf_counter_ns = self.made_up, arrival_clock
        old = self.feeders[config.camera_id]
        old.stop.set()
        old.thread.join(5)
        main = camera.card == "DCXIN Camera"
        speed = 1.2 if main and self.fast > 0 else 1.0
        self.fast -= main
        self.rates.append((camera.port, config.framerate))
        self.feeders[config.camera_id] = self.FEEDER(self.hub, camera, fps=config.framerate, speed=speed * self.speeds.get(camera.port, 1.0),
                                                       faults=self.faults.get(camera.port, none), phase_ns=old.phase_ns, made_up=self.made_up, index=index)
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
                                            **{**dict(images=90, rounds=2, gap_s=0.0, limit_s=20.0, free_s=0.5), **options})
    return problems, read(results), factory


def read(path):
    text = Path(path).read_text(encoding="utf-8")
    assert "SECRET" not in text, "a serial in the results"
    return [json.loads(line) for line in text.splitlines() if line]


def test_t_unx_173_only_a_stop_of_the_machine_is_not_in_the_arrival_time():
    """An image waits for the app for more than 0.25 s. The app was slow, or the machine stood still for 0.25 s of it."""
    factory = StepFactory()
    with made_up(factory) as one:
        one.values[2] = 1

        def waited(stop):
            image = factory.hub.frames(1, start_ns=time.perf_counter_ns())[0]
            image.stopped_ns = one.stopped_ns
            if stop:
                assert one.hold_the_machine(times=1, for_s=0.25).wait(10) == 0
            else:
                time.sleep(0.4)
            _taken.image, now = (one, image), time.perf_counter_ns()
            return (now - image.arrival_ns) / 1e9, (arrival_clock() - image.arrival_ns) / 1e9
        real, given = waited(stop=False)
        assert given >= real > 0.3, "the clock hides a slow app"
        real, given = waited(stop=True)
        assert real > 0.35 and 0.2 < real - given < 0.3, (real, given)
        _taken.image = one, None
        assert arrival_clock() >= time.perf_counter_ns() - 50_000_000
    assert not os.path.exists(one.path) and one.witness.returncode is not None


# ----- T-UNX-161: the places of the cameras -----

def place(tmp_path, step, hub, main="DCXIN", boot=TIME_S):
    return hub_corrupt_run.check_step(hub, tmp_path / "r.jsonl", step, main, boot, proc=str(tmp_path / "no_proc"))


def refused(tmp_path, step, hub, **options):
    with pytest.raises(Refused) as reason:
        place(tmp_path, step, hub, **options)
    assert not hub.calls, "a refusal opened a node"
    return str(reason.value)


def test_t_unx_161_a_usb_2_cable_is_named_and_the_step_starts_again(tmp_path):
    """The camera then moves to the USB 2 half of the hub, so its port changes too: the cable is the reason to name."""
    ran(tmp_path, "09-A", place(tmp_path, "09-A", CorruptHub())[1])
    slow = {**{port: model for port, model in HUB_PORTS.items() if port != "4-1.3"}, "3-1.3": DCXIN}
    for _ in range(2):  # two bad cables, one after the other
        text = refused(tmp_path, "10-F", CorruptHub(slow, devnum=8, calls=False))
        assert "this cable runs at USB 2 speed: use a USB 3 cable" in text and "at 3-1.3" in text, text
    assert "was not unplugged" in refused(tmp_path, "10-F", CorruptHub(calls=False))  # the old cable is back
    assert place(tmp_path, "10-F", CorruptHub(devnum=9))[1]["replugged"] is True
    assert "use a USB 3 cable" in refused(tmp_path, "12-J", CorruptHub({"3-1": DCXIN}, devnum=9, calls=False))


def test_t_unx_161_a_refusal_names_the_two_ar0234(tmp_path):
    ran(tmp_path, "09-A", place(tmp_path, "09-A", CorruptHub())[1])
    text = refused(tmp_path, "10-F", CorruptHub(calls=False))
    assert 'AR0234 "DCXIN Camera" at 4-1.3' in text and 'AR0234 "DECXIN Camera" at 4-1.4' in text, text
    assert "the other AR0234 was moved" not in text
    hub = CorruptHub(calls=False)
    hub.files[f"{USB_ROOT}/4-1.4/devnum"] = "8"  # its cable was changed in place of the cable of the test camera
    assert "the other AR0234 was moved" in refused(tmp_path, "10-F", hub)
    # a new plug of the hub changes the other AR0234 too: that is no mistake
    ports = {**{port: model for port, model in HUB_PORTS.items() if port != "4-1.3"}, "4-1.2": DCXIN}
    text = refused(tmp_path, "13-A", CorruptHub(ports, devnum=9, calls=False))
    assert "in the socket of the hub that it had (4-1.3)" in text and "was moved" not in text, text
    text = refused(tmp_path, "12-J", CorruptHub({"4-2": DCXIN}, devnum=9, calls=False))
    assert "must be straight in the port 4-1" in text and "was moved" not in text, text
    wrong = CorruptHub({"4-1": AR0234, "4-2": DCXIN}, devnum=9, calls=False)
    text = refused(tmp_path, "12-J", wrong)
    assert "must be straight in the port 4-1" in text and "the other AR0234 was moved" in text, text


def test_t_unx_161_the_find_command_names_the_camera_and_opens_none():
    for port, answer in (("4-1.3", True), ("4-1.4", False)):
        hub, said = CorruptHub(calls=False), []
        left = CorruptHub({at: model for at, model in HUB_PORTS.items() if at != port}, calls=False)
        now = [hub, hub, left]
        assert hub_corrupt_run.find_camera(lambda: now.pop(0) if len(now) > 1 else left, "DCXIN", said.append,
                                           sleep=lambda seconds: None) is answer
        assert not hub.calls and not left.calls, "the search opened a node"
        assert f"at {port} is unplugged" in said[-1] and ("IS the camera under test" in said[-1]) is answer, said
        assert ("is NOT the camera under test" in said[-1]) is not answer, said
    assert hub_corrupt_run.find_camera(lambda: hub, "DCXIN", said.append, sleep=lambda seconds: None, seconds=1.0) is None


def test_t_unx_161_a_held_camera_setting_refuses_the_step(monkeypatch, tmp_path):
    monkeypatch.setattr("skellycam.core.camera.capture.v4l2.device.V4L2System", lambda: pytest.fail("went on"))
    monkeypatch.setenv("SKELLYCAM_HARDWARE_RESULTS", str(tmp_path / "r.jsonl"))
    monkeypatch.setattr(hub_run, "files_of_the_run", lambda environ: Files(tmp_path / "r.jsonl"))
    monkeypatch.setenv("SKELLYCAM_HARDWARE_HOLD", "c922")
    request = SimpleNamespace(session=SimpleNamespace(items=[]))
    with pytest.raises(pytest.fail.Exception, match="SKELLYCAM_HARDWARE_HOLD is set"):
        test_t_unx_160_the_corrupt_run(monkeypatch, request, "01-A")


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
    assert cameras("10-F", CorruptHub(devnum=8)) == alone
    assert cameras("11-A", CorruptHub(devnum=9)) == alone
    assert cameras("12-J", CorruptHub(STRAIGHT, devnum=10)) == {MAIN: "4-1"}
    assert cameras("13-A", CorruptHub(devnum=11)) == alone
    assert cameras("14-E", CorruptHub(devnum=11)) == alone
    assert not hub.calls, "the check of the places opened a node"


def test_t_unx_161_a_wrong_place_refuses_the_step(tmp_path):
    def without(*ports, **more):
        hub = CorruptHub({**{port: model for port, model in HUB_PORTS.items() if port not in ports}, **more.pop("add", {})},
                         **more)
        hub.calls.clear()
        return hub
    assert "SKELLYCAM_HUB_MAIN is not set" in refused(tmp_path, "01-A", without(), main="")
    assert "2 are plugged in" in refused(tmp_path, "01-A", without(), main="xin")
    assert "0 are plugged in. Found: OV9281 \"DECXIN CAMERA\" at 3-1.1" in refused(tmp_path, "01-A", without("4-1.3"))
    assert "is straight in the port 4-2 of the laptop" in refused(
        tmp_path, "01-A", without("4-1.3", add={"4-2": DCXIN}))
    assert "use a USB 3 cable" in refused(tmp_path, "01-A", without("4-1.3", add={"3-1.3": DCXIN}))
    assert "it has C922" in refused(tmp_path, "02-B", without("3-1.1"))
    assert "it has OV9281 and OV9281" in refused(tmp_path, "02-B", without("3-1.2", add={"3-1.2": OV9281}))
    assert "it has none" in refused(tmp_path, "02-B", without("3-1.1", "3-1.2", add={"3-1.1": GENERIC}))
    assert "1 more USB 3 camera" in refused(tmp_path, "04-C", without("4-1.4", add={"4-1.4": KIYO}))
    assert "run the step 01-A first" in refused(tmp_path, "12-J", CorruptHub(STRAIGHT))
    assert "'11-Z' is no step" in refused(tmp_path, "11-Z", without())
    ran(tmp_path, "01-A", place(tmp_path, "01-A", without())[1])
    assert "in the socket of the hub that it had (4-1.3), and it is at 4-1.2" in refused(
        tmp_path, "03-A", without("4-1.3", add={"4-1.2": DCXIN}))
    assert "must be straight in the port 4-1 of the laptop" in refused(tmp_path, "12-J", without())
    assert "was not unplugged since the step 01-A" in refused(tmp_path, "10-F", without())
    ran(tmp_path, "10-F", place(tmp_path, "10-F", without(devnum=8))[1])
    assert place(tmp_path, "10-F", without(devnum=8))  # the same step again
    assert "was not unplugged since the step 10-F" in refused(tmp_path, "11-A", without(devnum=8))
    assert "replugged" not in place(tmp_path, "11-A", without(devnum=8), boot=TIME_S + 1)[1]  # `devnum` starts again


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
                   [["40", 1]] if flagged else [], [] if pts is None else [pts % (1 << 32)] * 2)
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


def test_t_unx_162_a_packet_with_no_header_is_no_image():
    """[M] ADR-V9AG: the driver reads image bytes as the header of such a packet, here `ff d8` and `d3 fc`."""
    def lost(length, flags):
        block = bytearray(meta_block(3, 0, 77, (88, 0), flags))
        block[10] = length
        return bytes(block)
    whole = meta_block(1, 0, 5, (6, 0), 0x80) + meta_block(2, 0, 6, (7, 0), 0x80)
    assert hub_corrupt_run.headers(whole) == ([["8c", 2]], [5, 6], [5, 6])
    assert hub_corrupt_run.headers(whole + lost(0xFF, 0xD8)) == ([["8c", 2], ["dc", 1]], [5, 6, 77], [5, 6])
    assert hub_corrupt_run.headers(lost(0xD3, 0xF0) + whole) == ([["fc", 1], ["8c", 2]], [77, 5, 6], [5, 6])
    assert hub_corrupt_run.headers(whole + lost(3, 0xF0))[2] == [5, 6]  # shorter than the fields that its flags name
    assert hub_corrupt_run.headers(meta_block(1, 0, 5))[2] == [5]  # a header with a PTS and no SCR
    # the first packet with image data has no header: the packets before it have the PTS of the image before
    first = counted(good(0, 0), good(1, PERIOD), ("image", 2, 0, True, PERIOD, True), ("piece", 2, 2, False, 2 * PERIOD, False),
                    good(3, 3 * PERIOD), good(4, 4 * PERIOD))
    assert [first[key] for key in ("open_cases", "numbers_too_many", "images_with_no_number", "split", "images")] == [
        0, 0, 0, 1, 4], first
    # a later open case of the same image still counts
    assert counted(good(0, 0), ("image", 1, 0, True, 0, True), ("piece", 1, 0, True, PERIOD, False),
                   ("piece", 1, 2, True, 2 * PERIOD, False), good(2, 3 * PERIOD), good(3, 4 * PERIOD))["open_cases"] == 1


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

def steps(share, images=3900, count=7):
    return [(round(share * images), images)] * count


def test_t_unx_164_compare():
    compare = hub_corrupt_run.compare
    a = steps(0.05)
    assert compare(a, steps(0.05, count=2)) == "same" and compare(a, steps(0.0, count=1)) == "near 0"
    assert compare(a, steps(0.075, count=1)) == "more" and compare(a, steps(0.03, count=1)) == "less"
    # near 1 but with few images: a factor of 1.5 is still possible
    assert compare(steps(0.021), [(9, 390)]) == "unclear" and compare(steps(0.021), [(100, 3900)]) == "unclear"
    # the A steps differ much, so a step that differs as much says nothing
    wild = [(images, 3900) for images in (60, 120, 200, 320, 90, 250, 325)]
    assert compare(wild, steps(0.075, count=1)) == "unclear" and compare(wild, steps(0.05, count=1)) == "unclear"
    assert compare(a[:2], steps(0.5, count=1)) == "unclear"  # the spread is not known
    assert compare([(1, 3900)] * 7, steps(0.05)) == "no comparison" and compare(a, []) == "no comparison"


def corrupt_in(draw, share, images, burst, differ, starts=hub_corrupt_run.ROUNDS):
    """The corrupt images of one step. They come in groups: the variance of a start is `burst` times its mean. The share
    of each start differs by `differ` (a part of 1) too."""
    total, more = 0, 2 / (1 + burst)
    for _ in range(starts):
        level = draw.gammavariate(1 / differ ** 2, differ ** 2) if differ else 1.0
        left, chance = math.exp(-share * level * images / starts * more), draw.random()
        while chance > left:  # a group
            total += 1
            while draw.random() > more:
                total += 1
            chance *= draw.random()
    return total


@pytest.mark.parametrize("share, burst, differ, sees, equal", [
    (0.021, 1.8, 0.0, 0.83, 0.52), (0.05, 1.8, 0.0, 0.93, 0.90), (0.021, 1.0, 0.36, 0.62, 0.25), (0.05, 1.0, 0.36, 0.68, 0.40)])
def test_t_unx_164_what_a_session_can_show(share, burst, differ, sees, equal):
    """The chances of `compare` with the length of the session, with corrupt images that come in groups as in the hub test
    (2, 6, 4, 10 and 4 in five starts of about 91 images). ADR-V9AG item 2 gives them. A true factor of 1.5 is nearly never
    "same"."""
    draw, images, count = random.Random(7), hub_corrupt_run.IMAGES, 400

    def arm(factor, number):
        return [(corrupt_in(draw, share * factor, images, burst, differ), images) for _ in range(number)]
    a_steps, b_steps = (sum(step[-1] == name for step in STEPS) for name in "AB")
    high = [hub_corrupt_run.compare(arm(1, a_steps), arm(1.5, b_steps)) for _ in range(count)]
    alike = [hub_corrupt_run.compare(arm(1, a_steps), arm(1, b_steps)) for _ in range(count)]
    assert high.count("same") <= 0.05 * count and high.count("less") == 0, high.count("same")
    assert high.count("more") >= sees * count, high.count("more") / count
    assert alike.count("same") >= equal * count and alike.count("more") <= 0.06 * count, alike.count("same") / count


@pytest.mark.parametrize("share", [0.021, 0.05])
@pytest.mark.parametrize("burst, differ", [(1.8, 0.0), (1.0, 0.36), (1.8, 0.25)])
def test_t_unx_164_a_true_overload_is_not_denied(share, burst, differ):
    """With a true factor of 1.5 in B and C, "does not fit" comes in at most 1 of 100 sessions."""
    draw, images = random.Random(11), hub_corrupt_run.IMAGES

    def verdict():
        def arm(factor, name):
            return [(corrupt_in(draw, share * factor, images, burst, differ), images) for step in STEPS if step[-1] == name]
        base = arm(1, "A")
        answers = {name: hub_corrupt_run.compare(base, arm(factor, name)) for name, factor in dict(B=1.5, C=1.5, F=1, J=0).items()}
        return hub_corrupt_run.predictions(answers, True)["overload"]
    found = [verdict() for _ in range(300)]
    assert found.count("does not fit") <= 3, found.count("does not fit")


GOOD = dict(B="more", C="more", F="same", J="near 0")
CABLE = dict(B="same", C="same", F="less", J="near 0")


@pytest.mark.parametrize("against, overload, cable", [
    (GOOD, "fits", "does not fit"), ({**GOOD, "B": "same"}, "fits", "does not fit"),
    ({**GOOD, "F": "less"}, "not decided", "not decided"),
    ({**GOOD, "F": "unclear"}, "not decided", "not decided"),
    ({**GOOD, "B": "unclear"}, "not decided", "does not fit"), ({**CABLE, "B": "less"}, "does not fit", "not decided"),
    ({**GOOD, "J": "more"}, "does not fit", "does not fit"),
    (dict(B="more", C="more"), "not decided", "not decided"),
    (CABLE, "does not fit", "fits"), ({**CABLE, "F": "same"}, "does not fit", "not decided"),
    ({**CABLE, "F": "unclear"}, "does not fit", "not decided"),
    ({**CABLE, "B": "unclear"}, "not decided", "not decided"),
    ({**CABLE, "E at 120 fps": "more"}, "does not fit", "does not fit"),
    ({**CABLE, "E at 120 fps": "unclear"}, "does not fit", "not decided"),
    (dict(B="unclear", C="unclear", F="unclear", J="near 0"), "not decided", "not decided"),
    (dict(B="no comparison", C="no comparison"), "not decided", "not decided")])
def test_t_unx_164_the_prediction_that_fits(against, overload, cable):
    found = hub_corrupt_run.predictions(against, True)
    assert (found["overload"], found["cable_plug_or_signal"]) == (overload, cable)
    assert "broken" not in found["text"] and "no step A" in hub_corrupt_run.predictions(against, False)["text"]
    assert ("More load gives more corrupt images" in found["text"]) is ("more" in (against["B"], against["C"]))
    unclear = [arm for arm, answer in against.items() if answer == "unclear"]
    assert all(arm in found["text"] for arm in unclear), found["text"]


def session(results, shares, images=3900, down=()):
    """The files of a session: step -> the corrupt images of each start of the camera under test. `down`: the (step, start)
    in which a camera did not run."""
    for step, starts in shares.items():
        fps = 60.0 if step == "14-E" else 30.0
        for start, corrupt in enumerate(starts, 1):
            files, each = Files(results, test=TEST), images // len(starts)
            files.record(part=step, kind="request", run="x", start=start, fps=fps,
                         cameras={MAIN: dict(code=None, usb_alt_mbit_s=655.4)})
            if (step, start) not in down:
                files.record(part=step, kind="look", run="x", start=start, fps=fps, all_ran=True, warning_changes=[])
            counts = dict(ImageCounts().counts, corrupt=corrupt, cut=corrupt, buffers=each, bytes=each * 120_000)
            line = dict(counts, kind="counts", part=step, run="x", start=start, fps=fps, camera=MAIN, numbers_too_many=0,
                        images_with_no_number=0, images_with_a_pts=each, seconds=each / fps, most_buffers_of_an_image=1,
                        longest_open_run=0, longest_ms_with_no_mark=0.0)
            for number in (1, each):  # the last line of an open is right
                Files(hub_corrupt_run.paths_of_step(results, step)[1], test=TEST).record(**{**line, "images": number})


def test_t_unx_164_the_summary_of_a_session(tmp_path):
    results = tmp_path / "r.jsonl"
    session(results, {"01-A": [100, 100], "02-B": [200, 210], "03-A": [100, 110], "04-C": [300, 300], "09-A": [95, 105],
                      "10-F": [100, 105], "12-J": [0, 0]})
    found = hub_corrupt_run.summarize(results)
    assert found["against"] == GOOD and found["overload"] == "fits", found
    row = found["rows"][0]
    assert (row["per_1000"], row["per_gb"], row["sent_mbit_s"], row["reserved_mbit_s"]) == (51.28, 427.35, 28.8, 655.4), row
    assert found["rows"][1]["per_start"] == [102.6, 107.7]
    text = hub_corrupt_run.markdown(found)
    assert "Missing arms: E (A at each higher rate); D (" in text and "| 02-B | main-AR0234 | 30 | 3900 | 410 |" in text, text
    assert "102.6, 107.7" in text, text
    assert "does not say which part is broken" in text and "The overload prediction fits." in text
    empty = hub_corrupt_run.summarize(tmp_path / "none.jsonl")  # no step at all
    assert set(empty["missing"]) == set("ABCFJE") | set("DGHIKL") and hub_corrupt_run.markdown(empty)


def test_t_unx_164_few_images_or_few_a_steps_decide_nothing(tmp_path):
    results = tmp_path / "few.jsonl"
    # the share of B and C is 1.2 times that of A: this can be a factor of 1.5 by chance
    session(results, {"01-A": [41, 41], "02-B": [50, 48], "03-A": [40, 42], "04-C": [49, 49], "05-A": [40, 42]})
    found = hub_corrupt_run.summarize(results)
    assert found["against"] == dict(B="unclear", C="unclear") and found["overload"] == "not decided", found
    results = tmp_path / "two.jsonl"
    session(results, {"01-A": [100, 100], "02-B": [100, 100], "03-A": [100, 100], "04-C": [100, 100]})
    found = hub_corrupt_run.summarize(results)
    assert found["spread"] is None and found["overload"] == "not decided", found
    assert "Spread not known" in hub_corrupt_run.markdown(found)


def test_t_unx_164_a_start_with_a_camera_down_is_not_compared(tmp_path):
    results = tmp_path / "r.jsonl"
    session(results, {"01-A": [100, 100], "02-B": [100, 100, 900], "03-A": [100, 100], "05-A": [100, 100]}, down=[("02-B", 3)])
    found = hub_corrupt_run.summarize(results)
    row = next(row for row in found["rows"] if row["step"] == "02-B")
    assert row["corrupt"] == 200 and row["starts"] == 3 and len(row["per_start"]) == 2, row


# ----- T-UNX-165: the steps through the app -----

@pytest.mark.capture_timing
def test_t_unx_165_the_whole_order(monkeypatch, tmp_path):
    layouts = {"10-F": (HUB_PORTS, 8), "11-A": (HUB_PORTS, 9), "12-J": (STRAIGHT, 10), "13-A": (HUB_PORTS, 11),
               "14-E": (HUB_PORTS, 11)}
    opened, starts = {}, {"01-A": 2, "14-E": 2}  # more than one start is the same code in each other step
    for step in STEPS:
        ports, devnum = layouts.get(step, (HUB_PORTS, 7))
        faults = {} if step == "12-J" else {"4-1.3": some}
        rounds = starts.get(step, 1)
        problems, lines, factory = dry_step(monkeypatch, tmp_path, step, StepFactory(ports, faults, devnum=devnum),
                                            rounds=rounds, images=45 * rounds)
        assert problems == [], (step, problems)
        assert lines[-1]["kind"] == "end" and set(lines[-1]["usb_alt"].values()) == {"0"}
        opened[step] = factory.rates
        assert not any(port == "4-3" for port, _ in factory.rates), "the Razer Kiyo Pro was opened"
    assert all(opened[step] == [("4-1.3", 30.0)] * starts.get(step, 1) for step in STEPS if step[-1] in "AF")
    assert sorted(set(opened["02-B"])) == [("3-1.1", 30.0), ("3-1.2", 30.0), ("4-1.3", 30.0)]
    assert sorted(set(opened["04-C"])) == [("4-1.3", 30.0), ("4-1.4", 30.0)] and opened["12-J"] == [("4-1", 30.0)]
    assert opened["14-E"] == [("4-1.3", 60.0), ("4-1.3", 120.0)] * 2  # not 200 fps, and not 30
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
    assert rows["02-B", OV, 30.0]["corrupt"] == 0 and rows["12-J", MAIN, 30.0]["corrupt"] == 0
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
def test_t_unx_165_no_start_that_runs_gives_the_real_reason(monkeypatch, tmp_path):
    problems, lines, factory = dry_step(monkeypatch, tmp_path, "01-A", StepFactory(fast=99))
    assert problems[-1].startswith(f"step 01-A: {hub_corrupt_run.NO_START}") and "rate-high" in problems[-1], problems
    assert "delivers more frames than its mode rate" in problems[-1], problems
    assert not any(hub_corrupt_run.NO_RECORD in text for text in problems) and not kinds(lines, "look")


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


@pytest.mark.capture_timing
def test_t_unx_165_ctrl_c_with_the_reservation_of_the_same_hub(monkeypatch, tmp_path):
    """The step and the camera see one USB hub, as on the laptop: its reservation goes at the close."""
    def press(run):
        stream = run._stream

        def pressed(fps):
            threading.Timer(0.5, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
            stream(fps)
        run._stream = pressed
    with pytest.raises(EndedByPerson):
        dry_step(monkeypatch, tmp_path, "01-A", on_run=press, images=3900)
    lines = read(tmp_path / "results.jsonl")
    close, = kinds(lines, "close")
    facts = close["cameras"][MAIN]
    assert (facts["usb_alt_before"], facts["usb_alt_after"], facts["restore_ok"]) == (10, 0, True), facts
    assert facts["free_ms"] is not None and not kinds(lines, "stopped"), lines
    assert not [thread for thread in threading.enumerate() if thread.name == "hub watch"]
    assert dry_step(monkeypatch, tmp_path, "03-A")[0] == []


@pytest.mark.capture_timing
@pytest.mark.parametrize("restored, error", [(True, EndedByPerson), (False, Stopped)])
def test_t_unx_165_ctrl_c_in_the_close_keeps_the_result_of_the_restore(monkeypatch, tmp_path, restored, error):
    """The first close ended the group, so the app has none at the second one."""
    def press(run):
        delete, group = run.app.client.delete, []

        def pressed(path):
            group.append(run.app.group_or_none())
            answer = delete(path)
            if len(group) == 1:
                real = group[0].diagnostics
                group[0].diagnostics = lambda camera_id: dict(real(camera_id), restore_ok=restored)
                os.kill(os.getpid(), signal.SIGINT)
                time.sleep(1.0)
            return answer
        monkeypatch.setattr(run.app.client, "delete", pressed)
    with pytest.raises(error, match=None if restored else "the restore of the controls of main-AR0234 failed"):
        dry_step(monkeypatch, tmp_path, "01-A", on_run=press)
    close, = kinds(read(tmp_path / "results.jsonl"), "close")
    assert close["cameras"][MAIN]["restore_ok"] is restored and close["cameras"][MAIN]["t_close_ms"], close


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
    found = hub_corrupt_run.summarize(results)  # the camera did not run to the end of that start: it is not compared
    assert (found["rows"][0]["starts"], found["rows"][0]["images"], found["a_per_1000"]) == (1, 0, []), found
    with results.open("a") as file:
        file.write('\n{"kind": "cleared", "reason": "x"}\n')
    assert dry_step(monkeypatch, tmp_path, "03-A")[0] == []

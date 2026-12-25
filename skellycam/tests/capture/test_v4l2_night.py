r"""T-UNX-170 to 175 (specs/unix-capture.md 6.3): recordings and many starts on the real cameras, in one night, with no
person at the computer.

T-UNX-170 is the run on the real cameras. The other tests run the code of `night_run.py` on the V4L2 fake, and need no camera.

T-UNX-170 has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user. One command
runs one step. `systemd-inhibit` keeps the computer awake:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HARDWARE_RESULTS=<folder>/results.jsonl systemd-inhibit --what=idle:sleep \
        uv run pytest -s "skellycam/tests/capture/test_v4l2_night.py::test_t_unx_170_the_night[N1]"

| Step | What runs | About |
|---|---|---|
| N1 | A recording of 30 s with each camera that starts | 2 min |
| N2 | A recording of 5 min with the AR0234 on the hub (`DCXIN Camera`) and the other AR0234 | 7 min |
| N3 | A recording of 30 s of the C922, with its metadata node hidden: the driver time | 1 min |
| N4 | A recording of 30 min with each camera that starts | 34 min |
| N5 | 40 blocks of 3 starts of the AR0234 on the hub: alone, and with small and large reads of the USB stick in the same hub | 35 min, at most 45 |
| N6 | 5 starts and a recording of 5 min with each processor busy. Run it last: the computer can freeze | 8 min |

Use one results file for all steps, on a disk and outside each git repository. A recording goes into a new folder beside it,
and no step deletes a file. A step does not start when less than 25 GB would stay free. Each step has its log
(`<results>.<step>.log`). This prints the summary:

    uv run python -m skellycam.tests.capture.night_run <results>.jsonl

- The Razer Kiyo Pro, the generic camera and each unknown camera stay closed. `SKELLYCAM_HARDWARE_HOLD` holds more cameras.
- A camera that the USB bus refuses stays out of the recording, and the others go on. The results name it.
- A camera that fails in another way (for example no first frame) is out for the rest of the night: no later step of this
  results file opens it, and a step that needs it does not start. The others go on.
- After a stop (a dead camera, a kept USB reservation, a control that is not back) no later step starts. The docstring of
  `test_v4l2_hub.py` tells how a person clears it. A step with only problems does not stop the night.
- SIGTERM to the pytest process ends the recording, closes the cameras and sets the controls back, as Ctrl-C. A second one does
  nothing. Give it 60 s before a SIGKILL: after a SIGKILL no later step starts.
- N5 needs the stick mounted read-only. It opens the largest file for reading only, and no text has its name.
- N6 ends the load after a failure too, and when the processor is at 97 C, or another thermal zone is within 5 C of its critical
  trip, for 20 s.
"""

import ctypes
import errno
import inspect
import json
import os
import signal
import sys
import threading
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.core.camera.capture.v4l2 import detect
from skellycam.core.camera.capture.v4l2.source import V4L2Source
from skellycam.core.camera_group.camera_group import CameraGroup
from skellycam.tests.capture import capture_hardware, hub_run, night_run, run_linux
from skellycam.tests.capture.camera_guard import KIYO_PRO_SETTING, guard, refuse_the_kiyo_pro
from skellycam.tests.capture.capture_hardware import HardwareApp
from skellycam.tests.capture.capture_session import CaptureApp
from skellycam.tests.capture.hub_corrupt_run import MAIN, paths_of_step
from skellycam.tests.capture.hub_run import EndedByPerson, Files, Refused, Stopped
from skellycam.tests.capture.night_run import SECOND, STEPS, TEST, Load, StepEnds, Stick
from skellycam.tests.capture.test_v4l2_hub import (
    AR0234, C922, DCXIN, GENERIC, KIYO, OTHER, OV9281, kinds, own_children)  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub_corrupt import CorruptHub, StepFactory, made_up, read, some
from skellycam.tests.capture.test_v4l2_shared_loop import v4l2_app
from skellycam.tests.take_recorder import sidecar_check
from skellycam.tests.take_recorder.sidecar_check import Row

COOL = partial(Load, count=1, temperature=lambda: 50.0, zones=lambda: [])
# the run reads sysfs and /proc, the load asks for its parent process, and two threads add lines to one file: on Windows the
# paths, the parent of a virtual environment and such lines are different
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the night runs on Linux only: sysfs, the parent process")


@pytest.mark.camera_hardware
@pytest.mark.parametrize("step", STEPS)
def test_t_unx_170_the_night(monkeypatch, request, step):
    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        hub_run.one_part(request.session.items)
        results = hub_run.files_of_the_run(os.environ).results
        files = Files(results, paths_of_step(results, step)[0], TEST)
        lock = hub_run.only_run(files)
    except Refused as reason:
        pytest.fail(f"the step does not start, and it opened no camera: {reason}")
    with lock:
        run_on_the_cameras(monkeypatch, files, step)


def run_on_the_cameras(monkeypatch, files, step):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    system, stick = V4L2System(), None
    held = [part.strip().lower() for part in os.environ.get("SKELLYCAM_HARDWARE_HOLD", "").split(",") if part.strip()]
    try:
        found, facts = night_run.check_step(system, files.results, step, held)
        if STEPS[step].blocks:
            stick = Stick(night_run.stick_on(found.hub))
    except (Refused, StepEnds) as reason:
        files.record(part=step, kind="refused", reason=str(reason))
        pytest.fail(f"the step does not start, and it opened no camera: {reason}")
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    try:
        app = HardwareApp(monkeypatch)
        guard(monkeypatch, app, system, found.allowed)
        problems = night_run.run_step(app, system, found, facts, files, step, stick)
    except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
        capture_hardware.STOPPED.append(f"{TEST} {step}: {type(error).__name__}: {error}")
        raise
    finally:
        if stick is not None:
            stick.close()
    print(f"\n{night_run.markdown(files.results)}\n\n{step} is done. The log: {files.log_path}")
    assert not problems, problems


# ----- T-UNX-171: what a step opens, and when it does not start -----

PORTS = {"4-1.4": DCXIN, "3-1.2": C922, "3-1.1": OV9281, "4-2": AR0234, "3-3": OV9281, "3-5": OTHER, "3-6": GENERIC, "4-3": KIYO}
MUCH = dict(free=lambda folder: 112e9)


def hub_of(ports=None):
    hub = CorruptHub(ports or PORTS, calls=False)
    return hub


def checked(tmp_path, step, hub=None, held=(), **options):
    hub = hub or hub_of()
    try:
        return night_run.check_step(hub, tmp_path / "r.jsonl", step, held, proc=str(tmp_path / "no_proc"), **{**MUCH, **options})
    finally:
        assert not hub.calls, "the check of a step opened a node"


def test_t_unx_171_the_cameras_of_each_step(monkeypatch, tmp_path):
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)

    def ports(step, **options):
        found, facts = checked(tmp_path, step, **options)
        assert not {"1532:0e05", "4c4a:4a55"} & set(found.allowed.values()), found.allowed
        return {camera.label: camera.port for camera in found.cameras}, facts
    every = {"OV9281-1": "3-1.1", "C922": "3-1.2", "OV9281-2": "3-3", "webcam": "3-5", MAIN: "4-1.4", SECOND: "4-2"}
    for step in ("N1", "N4", "N6"):
        assert ports(step)[0] == every, step
    assert ports("N2")[0] == {MAIN: "4-1.4", SECOND: "4-2"} and ports("N5")[0] == {MAIN: "4-1.4"}
    assert ports("N3")[0] == {"C922": "3-1.2"}
    closed = ports("N1")[1]["closed_cameras"]
    assert closed == {"3-6": "generic: never opened", "4-3": "Kiyo Pro: never opened"}, closed
    assert "webcam" not in ports("N1", held=["laptop"])[0]
    with monkeypatch.context() as patch:
        patch.delitem(night_run.KNOWN, "0bda:5521")
        cameras, facts = ports("N4")
        assert "webcam" not in cameras and facts["closed_cameras"]["3-5"] == "0bda:5521 is not a known model", facts
    assert ports("N4")[1]["most_gb"] == 54.0  # 6 cameras, 30 min, 5 MB/s


def test_t_unx_171_when_a_step_does_not_start(monkeypatch, tmp_path):
    monkeypatch.setattr(run_linux, "package_temperature", lambda: None)
    for step, options, text in (
            ("N7", {}, "'N7' is no step"),
            ("N2", dict(hub=hub_of({**PORTS, "4-2": C922})), f"step N2 needs {SECOND}"),
            ("N3", dict(held=["c922"]), "step N3 needs C922"),
            ("N1", dict(held=["c920"]), "no camera has the held name c920"),
            ("N5", dict(hub=hub_of({"4-1": DCXIN})), "behind a hub, and it is at 4-1"),
            ("N5", dict(hub=hub_of({"3-1.1": DCXIN})), "at USB 3 speed behind a hub"),
            ("N6", {}, "needs the temperature of the processor"),
            ("N4", dict(free=lambda folder: 78e9), "can write 54 GB, and 78 GB are free: 25 GB must stay")):
        with pytest.raises(Refused, match=text):
            checked(tmp_path, step, **options)
    assert checked(tmp_path, "N4", free=lambda folder: 79.1e9)
    hub = hub_of()
    hub.files[hub.alt_path(hub.cameras[-1])] = "8"  # a camera that stays closed streams in another program
    with pytest.raises(Refused, match="has the alternate setting 8"):
        checked(tmp_path, "N1", hub=hub)
    Files(tmp_path / "r.jsonl", test=TEST).record(part="N1", kind="stopped", reason="x")
    with pytest.raises(Refused, match="part N1 stopped"):
        checked(tmp_path, "N3")


def test_t_unx_171_the_stick_must_be_read_only_and_in_the_hub(tmp_path):
    device = tmp_path / "devices" / "usb4" / "4-1" / "4-1.3" / "block" / "sda"
    device.mkdir(parents=True)
    (tmp_path / "block").mkdir()
    try:
        (tmp_path / "block" / "sda").symlink_to(device, target_is_directory=True)
    except OSError:
        pytest.skip("no right to make a link")
    mounts = tmp_path / "mounts"

    def found(options, hub="4-1"):
        mounts.write_text(f"/dev/sdb1 /other vfat ro 0 0\n/dev/sda1 /media/a\\040stick vfat {options} 0 0\n")
        return night_run.stick_on(hub, str(tmp_path / "block"), str(mounts))
    assert found("ro,nosuid") == "/media/a stick"
    with pytest.raises(Refused, match="not mounted read-only"):
        found("rw,errors=remount-ro")
    with pytest.raises(Refused, match="no mounted USB stick is in the hub 4-2"):
        found("ro", "4-2")


def test_t_unx_171_a_cut_line_of_the_results(tmp_path):
    """After a freeze and the line of the person that clears it."""
    results = tmp_path / "r.jsonl"
    files = Files(results, test=TEST)
    files.record(kind="cleared")
    with results.open("a") as file:
        file.write('{"test": "T-UNX-170", "kind": "out for the ni')
    with pytest.raises(Refused, match="is damaged"):
        checked(tmp_path, "N1")
    files.record(kind="cleared")
    files.record(part="N1", kind="out for the night", camera=MAIN, port="4-1.4", code="open-failed", reason="x")
    assert "4-1.4" not in checked(tmp_path, "N1")[0].allowed
    assert f"{MAIN} at 4-1.4 is out for the night" in night_run.markdown(results)


# ----- T-UNX-172: the checks of a recording -----

TICK_NS = 8.0


def lines_and_rows(error_ms=None, drift=1.0, count=300):
    """A corrupt image each 20 images, with the 3 images on each side, and the rows of the recording. The driver time is up
    to 2 ms late. `error_ms`: {image: how wrong its camera time is}."""
    lines, rows, start = [], [], 5_000_000_000
    for number in range(count):
        at = start + number * 33_333_333
        corrupt = number % 20 == 10
        rows.append(Row(number, number, at + 9_000_000 - start, round(number * 33_333_333 * drift) + 1_000_000 + round(
            (error_ms or {}).get(number, 0) * 1e6), 48 if corrupt else 32, 0, 1, "", b"", 0))
        if number % 20 in range(7, 14):
            lines.append(dict(kind="buffer", part_of="image", number=number, flag=corrupt, start_mark=True, end_mark=not corrupt,
                              pts=[round((number * 33_333_333 / TICK_NS + 4_000_000_000) % (1 << 32))],
                              driver_ns=at + 2_000_000 + number * 7 % 5 * 500_000, arrival_ns=at + 9_000_000))
    return lines, rows, start


def test_t_unx_172_a_camera_time_is_compared_with_the_time_of_the_driver():
    good = night_run.camera_time_errors(*lines_and_rows())
    assert good["images"] == 90 and good["wrong"] == 0 and good["error_most_ms"] < 0.2, good
    assert 1.0 <= good["driver_minus_camera_ms"] <= 3.0, good
    bad = night_run.camera_time_errors(*lines_and_rows({31: -62.0, 48: 3.0, 49: 1.0, 100: -90.0}))
    assert (bad["wrong"], bad["error_most_ms"] > 61) == (2, True), bad  # 100 is not near a corrupt image, and 1 ms is right
    assert night_run.camera_time_errors(*lines_and_rows(drift=1.001))["wrong"] > 0  # a clock model that runs away
    lines, rows, start = lines_and_rows()
    rows[31].sample_ns = None
    assert night_run.camera_time_errors(lines, rows, start)["no_time"] == 1
    assert night_run.camera_time_errors([], rows, start) == dict(images=0)


def test_t_unx_172_no_checkout_of_the_format_checks_is_a_problem(monkeypatch, tmp_path):
    """In a real night. The other tests of the steps do not need the checkout."""
    monkeypatch.setattr("skellycam.tests.take_recorder.test_skellyspecs.source", lambda commit: None)
    assert night_run.format_problems(tmp_path, tmp_path) == ["no checkout holds the format checks of skellyspecs"]


def test_t_unx_172_the_memory_of_the_first_and_the_last_minutes():
    samples = [(at, {"main": 200 + (90 if at >= 1500 else 0), "camera": 50 + (30 if at >= 1500 else 0)}) for at in range(0, 1801, 10)]
    found = night_run.memory_change(samples)
    assert (found["first_mb"], found["last_mb"], found["more_mb"]) == (250, 370, 120), found
    assert found["processes"] == dict(main=[200, 290], camera=[50, 80])
    assert night_run.memory_change(samples[:2]) is None


def test_t_unx_172_the_reads_of_the_stick_are_compared_in_blocks(tmp_path):
    results = tmp_path / "r.jsonl"
    files, start = Files(results, test=TEST), 0
    counts = Files(paths_of_step(results, "N5")[1], test="T-UNX-160")
    zero = dict(night_run.merged([]), camera_fps=None)
    for block in range(1, 21):
        for arm in night_run.ARMS:
            start += 1
            corrupt = {"alone": block % 5 * 4, "small reads": 0, "large reads": block % 5 * 4 + (-1) ** block}[arm]
            files.record(part="N5", kind="look", run="x", start=start, all_ran=(block, arm) != (20, "alone"))
            files.record(part="N5", kind="arm", run="x", block=block, start=start, arm=arm, reads=dict(mb_s=2.0))
            counts.record(kind="counts", run="x", start=start, **{**zero, "images": 300, "corrupt": max(corrupt, 0)})
    found = night_run.stick_summary(results)
    assert all(one["starts"] == 19 for one in found.values()), found  # the block 20 is not whole
    assert found["small reads"]["corrupt"] == 0 and found["small reads"]["chance"] < 0.001, found
    assert found["large reads"]["chance"] > 0.1 and found["alone"]["chance"] is None, found
    assert "| small reads | 19 | 5700 | 0 |" in night_run.markdown(results)


# ----- T-UNX-173: the steps through the app -----

class NoStick:
    """The arms with no process: the facts of the reads."""

    def __init__(self):
        self.sizes = []

    def set(self, size):
        before = self.sizes[-1] if self.sizes else 0
        self.sizes.append(size)
        return dict(reads=5 if before else 0, median_ms=0.5, longest_ms=1.0, mb_s=2.0, error=None)


def dry_night(monkeypatch, tmp_path, step, factory=None, on_run=None, workers="thread", formats=False, **options):
    """(the problems, the lines of the results, the factory) of one step on the fake. `formats`: with the checks of
    skellyspecs. Each other test runs with no checkout of it too, as in the shard `capture` of CI."""
    if formats and night_run.format_source()[1] is None:
        pytest.skip("no checkout holds the format checks of skellyspecs (T-REC-37)")
    if not formats:
        monkeypatch.setattr(night_run, "format_problems", lambda folder, place: [])
    if workers == "thread":
        monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)
    monkeypatch.setattr(detect, "_meta_path", detect._meta_path)
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)
    tmp_path.mkdir(exist_ok=True)
    factory, results = factory or StepFactory(PORTS, {"4-1.4": some}), tmp_path / "r.jsonl"
    files = Files(results, paths_of_step(results, step)[0], TEST)
    factory.hub.calls.clear()
    found, facts = checked(tmp_path, step, factory.hub)
    ours = {camera.camera_id for camera in found.cameras}
    factory.infos = [info.model_copy(update=dict(modes_read=info.camera_id in ours)) for info in factory.infos]
    with made_up(factory) as time_of_machine, v4l2_app(monkeypatch, factory, workers=workers) as app:
        time_of_machine.watch(app)

        def close_dict_arrives(loop):  # a camera process flushes its last diagnostics before it ends
            end = time.monotonic() + 2.0
            while app.group.diagnostics(loop.camera_id).get("t_close_ms") is None and time.monotonic() < end:
                time.sleep(0.005)
        if workers == "thread":
            monkeypatch.setattr("skellycam.core.camera.capture.camera_loop.CameraLoop._flush_diagnostics", close_dict_arrives)

        def started(run):
            factory.log = files.log_path
            if on_run is not None:
                on_run(run)
        problems = night_run.run_step(app, factory.hub, found, facts, files, step, on_run=started, kernel=lambda since: [], **{
            **dict(seconds=1.5, look_s=1.0, settle_s=0.5, sample_s=0.3, tick_s=0.1, starts=1, gap_s=0.0, limit_s=20.0,
                   free_s=0.5, **MUCH,
                   load=COOL), **options})
    assert not any(node.streaming for node in factory.hub.nodes.values()) and factory.hub.handles == {}, "a node is open"
    assert {rate for _, rate in factory.rates} <= {30.0} and not {"4-3", "3-6"} & {port for port, _ in factory.rates}
    return problems, read(results), factory


@pytest.mark.capture_timing
def test_t_unx_173_a_recording_of_each_camera_with_a_refusal_of_the_bus(monkeypatch, tmp_path):
    factory = StepFactory(PORTS, {"4-1.4": some})
    factory.hub.budget = 3000  # one of the two USB 2 cameras of the hub has no room
    problems, lines, factory = dry_night(monkeypatch, tmp_path, "N1", factory, seconds=3.0)
    out, = kinds(lines, "left out")
    (refused, why), = out["cameras"].items()
    assert refused in ("OV9281-1", "C922") and why["code"] == "usb-bandwidth" and why["reason"] and out["for_good"] == [refused], out
    take, = kinds(lines, "take")
    assert len(take["cameras"]) == 5 and refused not in take["cameras"], take
    assert problems == [], (problems, take)
    rows = {one["rows"] for one in take["cameras"].values()}
    assert len(rows) == 1 and take["player"]["frameCount"] == rows.pop(), take
    main = take["cameras"][MAIN]
    assert main["corrupt"] == main["corrupt_in_the_answer"] == main["missing"] > 3 and main["marks"]["camera"] >= main["rows"] - 9, main
    log = paths_of_step(tmp_path / "r.jsonl", "N1")[0].read_text()
    assert log.index("record: start") < log.index("recording: 0 s") < log.index("record: stop") < log.rindex("close: part N1"), log


@pytest.mark.capture_timing
@pytest.mark.parametrize("fast, cameras", [(1, 6), (9, 5)])
def test_t_unx_173_a_camera_that_does_not_start_gets_one_more_try(monkeypatch, tmp_path, fast, cameras):
    problems, lines, factory = dry_night(monkeypatch, tmp_path, "N4", StepFactory(PORTS, {}, fast=fast))
    assert len(kinds(lines, "take")[0]["cameras"]) == cameras and len(kinds(lines, "left out")) == 7 - cameras, lines
    assert "rate-high" in problems[0] and any("did not start" in text for text in problems) is (cameras == 5), problems


@pytest.mark.capture_timing
def test_t_unx_173_each_corrupt_image_is_a_black_frame(monkeypatch, tmp_path):
    problems, lines, _ = dry_night(monkeypatch, tmp_path, "N2", seconds=3.0)
    take, = kinds(lines, "take")
    main = take["cameras"][MAIN]
    assert main["corrupt_images_of_the_buffers"] == main["corrupt"] > 3 and main["warning"] and main["camera_time"]["images"] > 20, main
    assert take["cameras"][SECOND]["corrupt"] == 0 and problems == [], problems


@pytest.mark.capture_timing
def test_t_unx_173_a_camera_with_no_metadata_node_gives_the_driver_time(monkeypatch, tmp_path, own_children):  # noqa: F811
    """With a real camera process."""
    problems, lines, _ = dry_night(monkeypatch, tmp_path, "N3", workers="process")
    take, = kinds(lines, "take")
    assert list(take["cameras"]) == ["C922"] and len(take["memory"]["processes"]) >= 2, take
    one = take["cameras"]["C922"]
    assert problems == [] and set(one["marks"]) == {"driver"} and one["ts_kind_reason"] == "no-meta-node", (problems, one)


@pytest.mark.capture_timing
def test_t_unx_173_ctrl_c_in_a_recording_ends_all_of_it(monkeypatch, tmp_path):
    loads = []

    def load(files):
        loads.append(COOL(files))
        return loads[-1]

    def press(run):
        start = run.app.record_start

        def started(folder):
            threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
            return start(folder)
        monkeypatch.setattr(run.app, "record_start", started)
    with pytest.raises(EndedByPerson):
        dry_night(monkeypatch, tmp_path, "N6", on_run=press, seconds=30.0, load=load)
    assert all(process.poll() is not None for process in loads[0].processes), "the load goes on"
    lines = read(tmp_path / "r.jsonl")
    assert all(one["restore_ok"] for one in kinds(lines, "close")[-1]["cameras"].values()) and not kinds(lines, "stopped"), lines
    manifest = json.loads(next(tmp_path.glob("N6-*/take/recording_manifest.json")).read_text())
    assert manifest["state"] == "finished", manifest["state"]
    assert checked(tmp_path, "N1")


@pytest.mark.capture_timing
@pytest.mark.parametrize("step", ["N3", "N4"])
def test_t_unx_173_the_wrong_things_are_problems(monkeypatch, tmp_path, step):
    """The answer of the stop, the memory (only N4 has a limit) and the free disk space."""
    def wrong(run):
        stop, free, used = run.app.record_stop, [112e9] * 6, [100.0]

        def changed():
            answer = stop()
            body = answer.json()
            body[0]["corrupt_images"][0]["count"] = 77
            return SimpleNamespace(status_code=200, text="", json=lambda: body)
        monkeypatch.setattr(run.app, "record_stop", changed)
        run.free = lambda folder: free.pop() if free else 1e9
        monkeypatch.setattr(run_linux, "memory_mb", lambda names, skip=(): dict(main=used.append(used[-1] + 300) or used[-1]))
        run.sample_s = 0.0
    problems, lines, _ = dry_night(monkeypatch, tmp_path, step, on_run=wrong, seconds=30.0)
    assert any("less than 25 GB are free" in text for text in problems), problems
    assert any("the count of the stop answer" in text for text in problems), problems
    assert kinds(lines, "take")[0]["seconds"] < 10 and kinds(lines, "take")[0]["memory"]["more_mb"] > 100
    assert any("more memory" in text for text in problems) is (step == "N4"), problems


@pytest.mark.capture_timing
def test_t_unx_173_a_camera_that_stalls_ends_the_recording_and_the_night(monkeypatch, tmp_path):
    factory = StepFactory(PORTS, {"4-1.4": some})
    loads = []

    def stall(run):
        start = run.app.record_start

        def started(folder):
            answer = start(folder)
            for feeder in factory.feeders.values():
                feeder.paused.set()
            return answer
        monkeypatch.setattr(run.app, "record_start", started)

    def load(files):
        loads.append(COOL(files))
        return loads[-1]
    with pytest.raises(Stopped, match="is dead: stalled"):
        dry_night(monkeypatch, tmp_path, "N6", factory, on_run=stall, seconds=30.0, load=load)
    assert loads[0].processes and all(process.poll() is not None for process in loads[0].processes), "the load goes on"
    lines = read(tmp_path / "r.jsonl")
    assert kinds(lines, "stopped") and not kinds(lines, "take")
    assert "record: the stop gave" in paths_of_step(tmp_path / "r.jsonl", "N6")[0].read_text()
    with pytest.raises(Refused, match="part N6 stopped"):
        checked(tmp_path, "N1")


@pytest.mark.capture_timing
@pytest.mark.parametrize("step", ["N3", "N5"])
def test_t_unx_173_an_error_of_the_checks_is_a_problem_and_no_stop(monkeypatch, tmp_path, step):
    def broken(*_, **__):
        raise KeyError("rows of the file")
    monkeypatch.setattr(night_run, "check_camera", broken)
    monkeypatch.setattr("skellycam.tests.capture.hub_corrupt_run.lines_of", broken)
    problems, lines, _ = dry_night(monkeypatch, tmp_path, step, blocks=1, stick=NoStick())
    assert problems == ["the checks failed: KeyError: 'rows of the file'"], problems
    assert not kinds(lines, "stopped") and kinds(lines, "end")[0]["problems"] == problems and checked(tmp_path, "N4")


def failing(call, number, port="4-1.4", times=99):
    """(the factory, `on_run`) of a camera whose `call` fails. It starts after the detection. "no frames": no call fails."""
    factory = StepFactory(PORTS, {})
    camera = next(camera for camera in factory.hub.cameras if camera.port == port)

    def on_run(run):
        make = factory.__call__

        def paused(config):
            source = make(config)
            if config.camera_id == factory.camera_ids[factory.hub.cameras.index(camera)]:
                factory.feeders[config.camera_id].paused.set()
            return source
        if call == "no frames":
            run.factory = paused
        else:
            detected = run.detect
            run.detect = lambda: (detected(), factory.hub.fail(call, number, camera, times=times))
    return factory, on_run


KINDS = [("STREAMON", errno.EIO, "usb-bandwidth"), ("STREAMON", errno.ENOMEM, "usb-bandwidth"), ("S_FMT", errno.EIO, "open-failed"),
         ("no frames", 0, "first-frame-timeout")]


@pytest.mark.capture_timing
@pytest.mark.parametrize("call, number, code", KINDS)
def test_t_unx_173_a_camera_that_fails_is_out_for_the_night(monkeypatch, tmp_path, call, number, code):
    factory, on_run = failing(call, number)
    problems, lines, _ = dry_night(monkeypatch, tmp_path, "N1", factory, on_run=on_run)
    out, = kinds(lines, "out for the night")
    assert (out["camera"], out["port"], out["code"]) == (MAIN, "4-1.4", code), out
    assert [port for port, _ in factory.rates].count("4-1.4") == 1, "the camera opened again"
    assert len(problems) == 1 and f"{MAIN} is out for the night: {code}" in problems[0], problems
    assert MAIN not in kinds(lines, "take")[0]["cameras"] and len(kinds(lines, "take")[0]["cameras"]) == 5
    found, facts = checked(tmp_path, "N4")  # the later steps
    assert "4-1.4" not in found.allowed and len(found.cameras) == 5, found.allowed
    assert f"{MAIN} is out for the night: {code} in step N1" == facts["closed_cameras"]["4-1.4"]
    for step in ("N2", "N5"):
        with pytest.raises(Refused, match=f"step {step} needs {MAIN}.*out for the night"):
            checked(tmp_path, step)
    assert checked(tmp_path, "N3")
    Files(tmp_path / "r.jsonl", test=TEST).record(kind="cleared")
    assert len(checked(tmp_path, "N4")[0].cameras) == 6


@pytest.mark.capture_timing
@pytest.mark.parametrize("modes_read", [False, True])
def test_t_unx_173_a_camera_whose_modes_were_not_read_is_out_for_the_night(monkeypatch, tmp_path, modes_read):
    """With `modes_read`: the camera has no mode of the test, and only this step leaves it out."""
    def none_of_it(run):
        detect_all = CaptureApp.detect

        def without(app):
            found = detect_all(app)
            for info in found["cameras"]:
                if info["camera_id"] == run.by_label[MAIN].camera_id:
                    info.update(modes_read=modes_read, supported_modes=[])
            return found
        monkeypatch.setattr(CaptureApp, "detect", without)
    problems, lines, factory = dry_night(monkeypatch, tmp_path, "N1", on_run=none_of_it)
    assert "4-1.4" not in dict(factory.rates) and len(kinds(lines, "take")[0]["cameras"]) == 5 and not kinds(lines, "stopped")
    assert ("4-1.4" in checked(tmp_path, "N4")[0].allowed) is modes_read
    text = f"{MAIN} is out for the night: modes-not-read (the detection could not read its modes)"
    assert problems == ([] if modes_read else [text]), problems


def after_the_record_start(act):
    """An `on_run` that calls `act(run)` when the recording runs."""
    def on_run(run):
        start = run.app.record_start

        def record_start(folder):
            answer = start(folder)
            act(run)
            return answer
        run.app.record_start = record_start
    return on_run


@pytest.mark.capture_timing
def test_t_unx_173_a_machine_that_stands_still_costs_no_row(monkeypatch, tmp_path):
    """As a CI runner did on 2026-12-25: the recording then had 39 of 41 rows."""
    held, factory = [], StepFactory(PORTS, {"4-1.4": some})
    act = after_the_record_start(lambda run: held.append(factory.made_up.hold_the_machine(os.getpid())))
    problems, lines, _ = dry_night(monkeypatch, tmp_path, "N1", factory, on_run=act)
    assert held[0].wait(10) == 0
    take, = kinds(lines, "take")
    gaps = sorted(b.arrival_ns - a.arrival_ns for path in tmp_path.rglob("*.csv") for rows in [sidecar_check.read(path).rows]
                  for a, b in zip(rows, rows[1:]))
    assert gaps[-1] > 95e6, "the machine did not stand still"
    assert problems == [], (problems, take)


@pytest.mark.capture_timing
@pytest.mark.parametrize("holds_the_gil", [False, True])
def test_t_unx_173_an_app_that_is_too_slow_still_loses_its_rows(monkeypatch, tmp_path, holds_the_gil):
    """With the GIL, the feeders are late too. But the witness of `MadeUp` is not, so nothing is made up."""
    real, recording, slept = V4L2Source.read_frame, threading.Event(), set()

    def read_frame(source, timeout_s):
        if recording.is_set() and source not in slept:
            slept.add(source)
            if not holds_the_gil:
                time.sleep(1.0)
            elif len(slept) == 1:
                ctypes.PyDLL(None).usleep(999_999)  # `PyDLL` keeps the GIL
        return real(source, timeout_s)
    monkeypatch.setattr(V4L2Source, "read_frame", read_frame)
    problems, lines, _ = dry_night(monkeypatch, tmp_path, "N1", on_run=after_the_record_start(lambda run: recording.set()))
    assert len(slept) == len(kinds(lines, "take")[0]["cameras"]) == 6
    assert sum("rows for 90 % of the time at 30 fps" in text for text in problems) == len(kinds(lines, "take")[0]["cameras"]), problems


@pytest.mark.capture_timing
@pytest.mark.parametrize("step", ["N2", "N3", "N5", "N6"])
def test_t_unx_173_a_step_ends_when_its_camera_is_out(monkeypatch, tmp_path, step):
    port = "3-1.2" if step == "N3" else "4-1.4"
    factory, on_run = failing("STREAMON", errno.EIO, port)
    problems, lines, _ = dry_night(monkeypatch, tmp_path, step, factory, on_run=on_run, blocks=2 if step == "N5" else None, stick=NoStick())
    assert [opened for opened, _ in factory.rates].count(port) == 1 and not kinds(lines, "stopped"), factory.rates
    if step == "N6":
        assert len(kinds(lines, "take")[0]["cameras"]) == 5 and len(kinds(lines, "request")) == 2 and len(problems) == 1, problems
    else:
        assert not kinds(lines, "take") and any(f"step {step} ended: it " in text for text in problems), problems


@pytest.mark.capture_timing
@pytest.mark.parametrize("break_it, text", [
    ("the restore", "the restore of the controls of main-AR0234 failed"), ("no restore", "gave no result of the restore"),
    ("no close", "gave no result of its close"), ("the reservation", "main-AR0234 has the alternate setting"),
    ("cut", "the close ended a camera by force"), ("wedge", "is failed: hung"), ("alive", "is failed: previous-process-alive")])
def test_t_unx_173_a_camera_that_fails_and_is_not_well_closed_is_a_stop(monkeypatch, tmp_path, break_it, text):
    factory, on_run = failing("STREAMON", errno.EIO)

    def broken(run):
        on_run(run)
        real, status = CameraGroup.diagnostics, run.app.status
        ours = run.by_label[MAIN].camera_id
        changes = {"the restore": dict(restore_ok=False), "no restore": dict(restore_ok=None, gain_before_auto=1),
                   "no close": dict(t_close_ms=None)}.get(break_it, {})
        monkeypatch.setattr(CameraGroup, "diagnostics", lambda group, camera_id: {
            **real(group, camera_id), **(changes if camera_id == ours and real(group, camera_id) else {})})
        if break_it == "the reservation":
            read_text, path = factory.hub.read_text, run.by_label[MAIN].alt_path
            monkeypatch.setattr(factory.hub, "read_text", lambda name: "8" if name == path and factory.rates else read_text(name))
        elif break_it == "cut":
            memory = dict(code="camera-close-cut")
            monkeypatch.setattr(run, "_memory", lambda: {MAIN: (0, memory)})
        elif break_it in ("wedge", "alive"):
            code = dict(wedge="hung", alive="previous-process-alive")[break_it]
            monkeypatch.setattr(run.app, "status", lambda camera_id: {**status(camera_id), **(
                dict(failure=dict(code=code, reason="x")) if status(camera_id).get("failure") else {})})
    with pytest.raises(Stopped, match=text):
        dry_night(monkeypatch, tmp_path, "N1", factory, on_run=broken)
    assert [port for port, _ in factory.rates].count("4-1.4") == 1
    with pytest.raises(Refused, match="part N1 stopped"):
        checked(tmp_path, "N3")


@pytest.mark.capture_timing
@pytest.mark.parametrize("which", ["record_start", "record_stop"])
def test_t_unx_173_a_record_request_that_fails_ends_only_the_step(monkeypatch, tmp_path, which):
    def refuse(run):
        real = getattr(run.app, which)
        monkeypatch.setattr(run.app, which, lambda *args: (real(*args) if which == "record_stop" else None,
                                                           SimpleNamespace(status_code=500, text="no"))[1])
    problems, lines, _ = dry_night(monkeypatch, tmp_path, "N3", on_run=refuse)
    assert problems == [f"step N3 ended: the record {which[7:]} gave 500: no"] and not kinds(lines, "stopped"), problems
    assert all(one["restore_ok"] for one in kinds(lines, "close")[-1]["cameras"].values()) and checked(tmp_path, "N4")


@pytest.mark.capture_timing
def test_t_unx_173_sigterm_two_times_in_a_recording(monkeypatch, tmp_path, own_children):  # noqa: F811
    """With a real camera process: the second signal comes in the close after the first one."""
    def press(run):
        start, close = run.app.record_start, run._close

        def started(folder):
            threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGTERM)).start()
            monkeypatch.setattr(run, "_close", lambda: (signal.raise_signal(signal.SIGTERM), close()))
            return start(folder)
        monkeypatch.setattr(run.app, "record_start", started)
    with pytest.raises(EndedByPerson):
        dry_night(monkeypatch, tmp_path, "N3", on_run=press, seconds=30.0, workers="process")
    lines = read(tmp_path / "r.jsonl")
    closed = kinds(lines, "close")[-1]["cameras"]["C922"]
    assert closed["restore_ok"] and closed["usb_alt_left"] == 0 and not kinds(lines, "stopped"), lines
    manifest = json.loads(next(tmp_path.glob("N3-*/take/recording_manifest.json")).read_text())
    assert manifest["state"] == "finished" and checked(tmp_path, "N1")


@pytest.mark.capture_timing
def test_t_unx_173_a_signal_in_the_checks_of_the_files_is_no_stop(monkeypatch, tmp_path):
    monkeypatch.setattr(night_run, "check_camera", lambda *_, **__: signal.raise_signal(signal.SIGTERM))
    with pytest.raises(EndedByPerson):
        dry_night(monkeypatch, tmp_path, "N3")
    assert not kinds(read(tmp_path / "r.jsonl"), "stopped") and checked(tmp_path, "N4")


@pytest.mark.capture_timing
def test_t_unx_173_a_stick_that_hangs_ends_only_n5(monkeypatch, tmp_path):
    """The reader is a real process that a signal stops: it gives no answer, as a read that hangs."""
    mount = tmp_path / "stick"
    mount.mkdir()
    (mount / "large").write_bytes(b"x" * (2 << 20))
    stick = Stick(str(mount), answer_s=1.0)

    def hang(run):
        arm = run._arm
        monkeypatch.setattr(run, "_arm", lambda *args: (os.kill(stick.process.pid, signal.SIGSTOP), arm(*args)))
    try:
        problems, lines, factory = dry_night(monkeypatch, tmp_path, "N5", on_run=hang, blocks=2, stick=stick)
    finally:
        stick.close()
    assert problems == ["step N5 ended: the reader of the USB stick does not answer"] and len(factory.rates) == 1, problems
    assert all(one["restore_ok"] for one in kinds(lines, "close")[0]["cameras"].values()) and checked(tmp_path, "N6")
    with pytest.raises(StepEnds, match="the reader of the USB stick ended"):
        stick.set(0)


@pytest.mark.capture_timing
@pytest.mark.parametrize("step, own, line", [
    ("N1", b"\xff\xe1\x00\x08" + bytes(6), None), ("N3", b"\xff\xe1\x00\x08added!", "0xE0 <= marker <= 0xEF")], ids=["zeros", "added"])
def test_t_unx_173_the_format_checks_and_an_app1_segment(monkeypatch, tmp_path, step, own, line):
    """The checks of skellyspecs. The OV9281 and the AR0234 write an APP1 segment of zeros into each image, and the files of N1
    with corrupt images pass. Each other one is a fault, and its text names the rule."""
    from skellycam.tests.capture import test_v4l2_hub_corrupt as fake

    real = fake.synthetic_jpeg
    monkeypatch.setattr(fake, "synthetic_jpeg", lambda *size: (lambda jpeg: jpeg[:2] + own + jpeg[2:])(real(*size)))
    problems, lines, _ = dry_night(monkeypatch, tmp_path, step, formats=True)
    for path in tmp_path.glob(f"{step}-*/take/synchronized_videos/*.mkv"):
        assert path.read_bytes().count(own) >= 35, "the app did not keep the bytes of the camera"
    if line is None:
        assert problems == [] and kinds(lines, "take")[0]["cameras"][MAIN]["corrupt"] >= 2, problems
    else:
        assert len(problems) == 1 and problems[0].startswith("check_camera_file: AssertionError: line ") and line in problems[0], problems


@pytest.mark.capture_timing
def test_t_unx_173_no_camera_time_near_the_corrupt_images_is_a_problem(monkeypatch, tmp_path):
    monkeypatch.setattr(night_run, "camera_time_errors", lambda *_: dict(images=0))
    problems, _, _ = dry_night(monkeypatch, tmp_path, "N2")
    assert problems == [f"{MAIN} had corrupt images, but too few good images near them to check its camera time"], problems


@pytest.mark.capture_timing
def test_t_unx_173_the_load_and_a_false_too_fast(monkeypatch, tmp_path):
    problems, lines, factory = dry_night(monkeypatch, tmp_path, "N6", StepFactory(PORTS, {}, fast=1), starts=2)
    assert len(kinds(lines, "request")) == 3, "2 starts, and the one of the recording"
    assert inspect.signature(night_run.NightRun.__init__).parameters["starts"].default == 5, "in a real night"
    assert len(problems) == 1 and f"{MAIN} is failed: rate-high" in problems[0], problems
    assert kinds(lines, "take")[0]["hottest_c"] == 50.0 and len(kinds(lines, "take")[0]["cameras"]) == 6
    log = paths_of_step(tmp_path / "r.jsonl", "N6")[0].read_text()
    assert log.index("load: start") < log.index("open: part N6") and log.index("record: stop") < log.index("load: ended"), log


@pytest.mark.capture_timing
def test_t_unx_173_the_starts_with_the_reads_of_the_stick(monkeypatch, tmp_path):
    stick = NoStick()
    problems, lines, factory = dry_night(monkeypatch, tmp_path, "N5", blocks=2, stick=stick)
    assert problems == [] and factory.rates == [("4-1.4", 30.0)] * 6, (problems, factory.rates)
    arms = kinds(lines, "arm")
    assert [arm["start"] for arm in arms] == [1, 2, 3, 4, 5, 6] and stick.sizes[1::2] == [0] * 6
    assert [stick.sizes[2 * at] for at in range(6)] == [night_run.ARMS[arm["arm"]] for arm in arms]
    assert [arm["arm"] for arm in arms[:3]] != [arm["arm"] for arm in arms[3:]] and len({night_run.arms_of_block(number) for number in range(1, 7)}) == 6
    found = night_run.stick_summary(tmp_path / "r.jsonl")
    assert all(one["starts"] == 2 and one["corrupt"] >= 2 for one in found.values()), found
    monkeypatch.setattr(night_run, "STICK_LIMIT_S", 0.0)
    problems, lines, factory = dry_night(monkeypatch, tmp_path / "late", "N5", blocks=2, stick=NoStick())
    assert factory.rates == [] and lines[-1]["kind"] == "end", lines


# ----- T-UNX-174: the load, T-UNX-175: the stick -----

def wait_for_the_end(load, limit_s=20.0):
    """`too_hot` is set just before the load ends its processes, so that the reason is known also when that fails."""
    for process in load.processes:
        process.wait(limit_s)  # `TimeoutExpired` fails the test: `Load` did not end the process


def test_t_unx_174_the_load_stops_when_the_processor_is_hot(tmp_path):
    files = Files(tmp_path / "r.jsonl", test=TEST)
    for heat, stops in (([97.0], True), ([None], True), ([99.0, 99.0, 96.9], False)):
        reads = []

        def temperature(heat=heat, reads=reads):
            reads.append(1)
            return heat[len(reads) % len(heat)]
        with Load(files, temperature, count=2, hot_s=0.5, period_s=0.05, zones=lambda: []) as load:
            assert all(process.poll() is None for process in load.processes)
            end = time.monotonic() + (20 if stops else 1.5)
            while not load.too_hot and time.monotonic() < end:
                time.sleep(0.02)
            assert bool(load.too_hot) is stops, heat
            if stops:
                wait_for_the_end(load)
            assert all((process.poll() is None) is not stops for process in load.processes), heat
        assert all(process.poll() is not None for process in load.processes)
    assert files.log_path.read_text().count("load: stopped, because") == 2


def test_t_unx_174_a_board_sensor_near_its_critical_trip_ends_the_load(tmp_path):
    for number, (name, now, trips) in enumerate((
            ("x86_pkg_temp", 70000, {}), ("SEN2", 89000, dict(critical=95000)), ("TSKN", 90050, dict(passive=60000, critical=95050)),
            ("bad", 50000, dict(critical=-274000)), ("wifi", None, dict(critical=100000)))):
        zone = tmp_path / f"thermal_zone{number}"
        zone.mkdir()
        (zone / "type").write_text(f"{name}\n")
        if now is not None:
            (zone / "temp").write_text(f"{now}\n")
        for index, (kind, limit) in enumerate(trips.items()):
            (zone / f"trip_point_{index}_type").write_text(f"{kind}\n")
            (zone / f"trip_point_{index}_temp").write_text(f"{limit}\n")
    text = "the zone TSKN at 90.05 C (critical at 95.05 C)"
    assert run_linux.zones_near_a_trip(str(tmp_path)) == [text]
    files = Files(tmp_path / "r.jsonl", test=TEST)
    with Load(files, lambda: 70.0, count=1, hot_s=0.2, period_s=0.05,
              zones=partial(run_linux.zones_near_a_trip, str(tmp_path))) as load:
        end = time.monotonic() + 20
        while not load.too_hot and time.monotonic() < end:
            time.sleep(0.02)
        assert load.too_hot == text
        wait_for_the_end(load)
    assert text in files.log_path.read_text()


def test_t_unx_174_the_load_ends_after_an_error(tmp_path):
    with pytest.raises(KeyboardInterrupt), Load(Files(tmp_path / "r.jsonl", test=TEST), lambda: 50.0, count=2) as load:
        raise KeyboardInterrupt
    assert all(process.poll() is not None for process in load.processes) and not load._thread.is_alive()


def test_t_unx_175_the_stick_is_only_read(tmp_path):
    mount = tmp_path / "stick"
    (mount / "folder").mkdir(parents=True)
    (mount / "folder" / "SECRET large").write_bytes(b"x" * (3 << 20))
    (mount / "small").write_bytes(b"y")
    before = {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in mount.rglob("*") if path.is_file()}
    os.chmod(mount / "folder" / "SECRET large", 0o400)
    stick = Stick(str(mount))
    try:
        assert stick.facts == dict(file_mb=3)
        links = [os.readlink(link) for link in Path(f"/proc/{stick.process.pid}/fd").iterdir()]
        handle = next(link for link in Path(f"/proc/{stick.process.pid}/fd").iterdir() if "SECRET" in os.readlink(link))
        flags = int(Path(f"/proc/{stick.process.pid}/fdinfo/{handle.name}").read_text().split("flags:")[1].split()[0], 8)
        assert flags & os.O_ACCMODE == os.O_RDONLY and flags & os.O_DIRECT, (links, oct(flags))
        assert stick.set(4096)["reads"] == 0
        time.sleep(0.5)
        small = stick.set(65536)
        time.sleep(0.5)
        large, none = stick.set(0), None
        time.sleep(0.2)
        none = stick.set(0)
    finally:
        stick.close()
    assert 50 <= small["reads"] <= 260 and small["error"] is None and large["mb_s"] > 2 * small["mb_s"], (small, large)
    assert none["reads"] == 0 and "SECRET" not in json.dumps([small, large, none, stick.facts])
    assert before == {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in mount.rglob("*") if path.is_file()}
    assert stick.process.poll() is not None
    with pytest.raises(Refused, match="no file of 1 MB"):
        Stick(str(tmp_path / "none"))
    with pytest.raises(StepEnds, match="does not answer"):
        stick._answer()

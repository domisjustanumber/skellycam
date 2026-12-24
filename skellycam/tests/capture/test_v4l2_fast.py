r"""T-UNX-221 to 224 (specs/unix-capture.md 6.3): long recordings at 60, 120 and 200 fps with up to four cameras.

T-UNX-221 is the run on the real cameras, and `fast_run.py` states its plan and what "reliable" means. The other tests run the same
code on the V4L2 fake, and need no camera and no checkout of skellyspecs.

T-UNX-221 has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user. One command runs one
step, and each T step comes before its F step:

    SKELLYCAM_HARDWARE=1 SKELLYCAM_HARDWARE_RESULTS=<folder>/results.jsonl systemd-inhibit --what=idle:sleep \
        uv run pytest -s "skellycam/tests/capture/test_v4l2_fast.py::test_t_unx_221_the_fast_run[T1]"

- T5A and T5B (and F5A and F5B) run at the same time, in two terminals. The results file of the B step is `<name>-b.jsonl`.
- SIGTERM to the pytest process ends the recording, closes the cameras and sets the controls back, as Ctrl-C. Give it 60 s before a
  SIGKILL. Such a recording stays, and a person deletes it.
"""

import errno
import json
import os
import signal
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.tests.capture import capture_hardware, fast_run, hub_run, night_run
from skellycam.tests.capture.camera_guard import KIYO_PRO_SETTING, guard, refuse_the_kiyo_pro
from skellycam.tests.capture.capture_hardware import HardwareApp
from skellycam.tests.capture.fake_v4l2 import MJPG, USB_ROOT
from skellycam.tests.capture.fast_run import (
    GLOBAL, OV, STEPS, TEST, check_step, delete_recording, intervals, keep_the_timing, length_of, read_clock,
    reasons_of)
from skellycam.tests.capture.hub_corrupt_run import MAIN, paths_of_step, refuse_held
from skellycam.tests.capture.hub_run import EndedByPerson, Files, Refused, Stopped
from skellycam.tests.capture.night_run import SECOND
from skellycam.tests.capture.test_v4l2_hub import (
    AR0234, C922, DCXIN, GLOBAL_SHUTTER, KIYO, OV9281, HubFactory, kinds, own_children)  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub_corrupt import CorruptHub, StepFactory, read, some
from skellycam.tests.capture.test_v4l2_shared_loop import v4l2_app

# the run reads sysfs, and two processes add lines to files: on Windows such lines and the paths are different
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the run runs on Linux only: sysfs, lines of two processes in one file")


@pytest.mark.camera_hardware
@pytest.mark.parametrize("step", STEPS)
def test_t_unx_221_the_fast_run(monkeypatch, request, step):
    try:
        refuse_the_kiyo_pro(os.environ.get(KIYO_PRO_SETTING, ""))
        refuse_held(os.environ)
        hub_run.one_part(request.session.items)
        results = hub_run.files_of_the_run(os.environ).results
        files = Files(results, paths_of_step(results, step)[0], TEST)
        lock = hub_run.only_run(files)
    except Refused as reason:
        pytest.fail(f"the step does not start, and it opened no camera: {reason}")
    with lock:
        try:
            problems = one_step(monkeypatch, files, step)
        except Refused as reason:
            files.record(part=step, kind="refused", reason=str(reason))
            pytest.fail(f"the step does not start, and it opened no camera: {reason}")
        except BaseException as error:  # the conftest then skips each later hardware test of this pytest call
            capture_hardware.STOPPED.append(f"{TEST} {step}: {type(error).__name__}: {error}")
            raise
        finally:
            print(f"\n{fast_run.markdown(files.results)}\n\nThe log: {files.log_path}")
        assert not problems, problems


def guarded_app(monkeypatch, system, found):
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    app = HardwareApp(monkeypatch)
    guard(monkeypatch, app, system, found.allowed)
    return app


def one_step(monkeypatch, files, step):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    system = V4L2System()
    found, facts = check_step(system, files.results, step)
    return fast_run.run_step(guarded_app(monkeypatch, system, found), system, found, facts, files, step)


# ----- T-UNX-222: what a step opens, and when it does not start -----

PORTS = {"2-3": GLOBAL_SHUTTER, "2-2": DCXIN, "2-4": AR0234, "1-1": OV9281, "1-5": C922}


class FastHub(CorruptHub):
    """The four cameras of the run, each straight in the computer. `room`: how many cameras at USB 3 speed can stream at one time.
    `slow`: the OV9281 has only 30 fps."""

    def __init__(self, ports=None, room=9, slow=False):
        super().__init__(ports or PORTS, calls=False)
        self.room = room
        for camera in self.cameras:
            fast = camera.port.startswith("2-")
            self.files[f"{USB_ROOT}/{camera.port}/speed"] = "5000" if fast else "480"
            rates = [(1, rate) for rate in ((30, 60, 120, 200) if camera.product == "5234" else (30, 60, 120))]
            if slow and camera.product == "2cd1":
                rates = rates[:1]
            large = (1920, 1200 if camera.card == "DECXIN Camera" else 1080, rates[:3])  # one has only 1920x1200
            camera.formats = [(MJPG, [(1280, 720, rates), *([large] if fast else [])])]

    def _streamon(self, node, handle, kind):
        with self.budget_lock:
            usb3 = [camera for camera in self.cameras if camera.port.startswith("2-") and camera is not node.camera]
            running = sum(int(self.files[self.alt_path(camera)]) != 0 for camera in usb3)
            if not node.meta and node.camera.port.startswith("2-") and running >= self.room:
                raise OSError(errno.ENOSPC, "No space left on device")
        super()._streamon(node, handle, kind)


class FastFactory(StepFactory):
    def __init__(self, ports=None, faults=None, **hub):
        self.ports, self.faults, self.fast, self.rates, self.options = ports or PORTS, faults or {}, 0, [], hub
        HubFactory.__init__(self, FastHub(self.ports, **hub))

    def __setstate__(self, state):  # in a camera process
        self.__dict__.update(state)
        self.hub = FastHub(self.ports, **self.options)


@pytest.fixture(autouse=True)
def cool(monkeypatch):
    monkeypatch.setattr(fast_run, "package_temperature", lambda: 50.0)
    monkeypatch.setattr(night_run, "package_temperature", lambda: 50.0)


def checked(tmp_path, step, hub=None, free=112e9, name="r.jsonl"):
    hub = hub or FastHub()
    try:
        return check_step(hub, tmp_path / name, step, proc=str(tmp_path / "no_proc"), free=lambda folder: free)
    finally:
        assert not hub.calls, "the check of a step opened a node"


def write(path, *entries):
    files = Files(path, test=TEST)
    for entry in entries:
        files.record(**entry)


def trial(step="T1", **changes):
    return dict(kind="trial", part=step, **{**dict(mb_s=20.0, cameras=[GLOBAL, MAIN, SECOND, OV], lost=0, clock=True, disk_mb_s=900), **changes})


def test_t_unx_222_the_cameras_of_each_step(tmp_path):
    found, facts = checked(tmp_path, "T1")
    assert found.allowed == {"2-3": "32e4:5234", "2-2": "1bcf:2d50", "2-4": "1bcf:2d50", "1-1": "1bcf:2cd1"}
    assert set(found.neighbours) == {"1-5"} and facts["seconds"] == 60 and facts["left_out"] == []
    write(tmp_path / "r.jsonl", trial(), trial("T2", cameras=[GLOBAL, MAIN], clock=False))
    assert checked(tmp_path, "F1")[1]["seconds"] == 1800
    found, facts = checked(tmp_path, "F2")
    assert [camera.label for camera in found.cameras] == [GLOBAL, MAIN] and facts["clock"] is False
    assert set(found.neighbours) == {"2-4", "1-1", "1-5"} and facts["left_out"] == [SECOND, OV]


@pytest.mark.parametrize("change, text", [
    ({"2-3": None}, "Global-Shutter is not at 2-3. Found there: no camera"), ({"2-2": AR0234, "2-4": DCXIN}, "main-AR0234 is not at 2-2"),
    ({"2-3": KIYO}, "Global-Shutter is not at 2-3. Found there: Razer Kiyo Pro"), ({"1-1": C922, "1-5": OV9281}, "OV9281 is not at 1-1"),
    ({"1-1": None, "1-3": OV9281}, "OV9281 is not at 1-1. Found there: no camera")])
def test_t_unx_222_another_place_is_refused(tmp_path, change, text):
    ports = {port: model for port, model in {**PORTS, **change}.items() if model is not None}
    with pytest.raises(Refused) as reason:
        checked(tmp_path, "T1", FastHub(ports))
    assert text in str(reason.value), reason.value


def test_t_unx_222_when_a_step_does_not_start(monkeypatch, tmp_path):
    results = tmp_path / "r.jsonl"

    def refused(step, text, hub=None, **options):
        with pytest.raises(Refused, match=text):
            checked(tmp_path, step, hub, **options)
    refused("F9", "is no step")
    refused("F1", "needs a good trial T1")
    refused("T1", "a trial can write 15 GB", free=39e9)
    slow = FastHub()
    slow.files[f"{USB_ROOT}/2-4/speed"] = "480"
    refused("T1", "second-AR0234 at 2-4 runs at 480 Mbit/s", slow)
    for port in ("2-2", "1-5"):  # also a camera that stays closed
        hub = FastHub()
        hub.files[hub.alt_path(next(camera for camera in hub.cameras if camera.port == port))] = "8"
        refused("T1", "has the alternate setting 8", hub)
    write(results, trial(mb_s=60.0), trial("T2", mb_s=60.0, disk_mb_s=100))
    assert checked(tmp_path, "F1")[1]["seconds"] == pytest.approx(87e9 / 69e6, abs=1), "the length keeps 25 GB free"
    refused("F1", "only 14 minutes. Ask the user", free=84e9)
    refused("F2", "the disk writes 100 MB/s")
    monkeypatch.setattr(fast_run, "package_temperature", lambda: None)
    refused("T1", "the temperature")
    monkeypatch.setattr(fast_run, "package_temperature", lambda: 50.0)
    write(results, dict(kind="out for the night", part="T1", camera=SECOND, port="2-4", code="open-failed"))
    assert [camera.label for camera in checked(tmp_path, "F1")[0].cameras] == [GLOBAL, MAIN, OV]
    write(results, dict(kind="stopped", part="T2", reason="x"))
    refused("T3", "part T2 stopped")


def test_t_unx_222_the_two_apps_of_f5(tmp_path):
    hub = FastHub()
    for port in ("2-2", "1-1"):  # the other app streams already
        hub.files[hub.alt_path(next(camera for camera in hub.cameras if camera.port == port))] = "8"
    found, _ = checked(tmp_path, "T5B", hub, name="r-b.jsonl")
    assert set(found.allowed) == {"2-3"} and set(found.neighbours) == {"1-5"}
    assert set(checked(tmp_path, "T5A")[0].allowed) == {"2-2", "2-4", "1-1"}
    with pytest.raises(Refused, match="<name>-b.jsonl"):
        checked(tmp_path, "T5B")
    write(tmp_path / "r.jsonl", trial("T5A", mb_s=40.0, cameras=[MAIN, SECOND, OV]))
    with pytest.raises(Refused, match="trial of the other app"):
        checked(tmp_path, "F5A")
    write(tmp_path / "r-b.jsonl", trial("T5B", mb_s=20.0, cameras=[GLOBAL]))
    for step, name in (("F5A", "r.jsonl"), ("F5B", "r-b.jsonl")):  # the disk holds the recordings of both
        assert checked(tmp_path, step, name=name)[1]["seconds"] == pytest.approx(87e9 / 69e6, abs=1)
    assert length_of(1.0, 112.0) == 1800 and length_of(60.0, 20.0) == 0


# ----- T-UNX-223: the checks, the delete and the clock data -----

def rows_at(period_ms, count=200, late=(), lost=(), no_time=()):
    """`late`: {row: ms}. `lost`: numbers that are not there. `no_time`: rows with no stamp."""
    late, found = dict(late), []
    for number in range(count):
        if number in lost:
            continue
        at = round((number * period_ms + late.get(number, 0)) * 1e6)
        found.append(SimpleNamespace(source_frame_number=number, missing=False, sample_ns=None if number in no_time else at, arrival_ns=at + 3_000_000))
    return found


def test_t_unx_223_the_time_between_the_images():
    good = intervals(rows_at(5.0), 200.0)
    assert good["no_time"] == 0 and good["stamp"]["fps"] == 200.0 and good["stamp"]["long"] == good["stamp"]["short"] == 0, good
    late = intervals(rows_at(5.0, late={100: 4.0}), 200.0)
    assert (late["stamp"]["long"], late["stamp"]["short"], late["stamp"]["at"]) == (1, 1, [[0.5, 9.0]]), late
    assert late["arrival"]["most_ms"] == 9.0
    lost = intervals(rows_at(5.0, lost=(50,), no_time=(70,)), 200.0)  # an image that is not there is no long interval
    assert lost["no_time"] == 1 and lost["stamp"]["long"] == 0 and lost["arrival"]["long"] == 0, lost
    assert intervals([], 60.0)["stamp"] is None


def test_t_unx_223_what_reliable_means():
    good = dict(states=["recording"], sequence_lost=0, skipped=0, replaced=5, corrupt=0, restore_ok=True, usb_alt_left=0)
    steps = {"a": dict(no_time=0)}
    assert reasons_of({"a": good}, steps, 60.0, 59.5, dict(more_mb=5)) == []
    for change, text in ((dict(states=["ready", "recording"]), "its states"), (dict(sequence_lost=2), "the driver lost 2"),
                         (dict(sequence_lost=None), "the driver lost None"), (dict(skipped=1), "1 images are missing between"),
                         (dict(corrupt=3), "3 images are corrupt"),
                         (dict(restore_ok=None), "controls"), (dict(usb_alt_left=8), "reservation")):
        reasons = reasons_of({"a": {**good, **change}}, steps, 60.0, 60.0, None)
        assert len(reasons) == 1 and text in reasons[0], (change, reasons)
    assert reasons_of({"a": good}, {"a": dict(no_time=1)}, 60.0, 60.0, None) == ["a: 1 images have no time"]
    assert reasons_of({"a": {**good, "corrupt": 1}}, {"a": dict(no_time=3)}, 60.0, 60.0, None) == ["a: 1 images are corrupt"]
    assert reasons_of({"a": good}, steps, 60.0, 40.0, dict(more_mb=101), ["b"]) == [
        "b did not record", "it recorded 40 s of 60 s", "101 MB more memory at the end"]


def recording(tmp_path, name="T1-1"):
    folder = tmp_path / name
    (folder / "take" / "synchronized_videos").mkdir(parents=True)
    (folder / "take" / "recording_manifest.json").write_text("{}")
    (folder / "take" / "synchronized_videos" / "a.csv").write_text("frame\n0\n")
    (folder / "take" / "synchronized_videos" / "a.mkv").write_bytes(b"v" * 100)
    return folder


def test_t_unx_223_the_delete_takes_only_the_folder_of_the_run(tmp_path):
    other, person = recording(tmp_path, "old"), tmp_path / "person"
    person.mkdir()
    (person / "keep").write_text("x")
    folder = recording(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(folder)
    deep = recording(tmp_path / "deep")
    for path, made in ((other, [folder]), (link, [link]), (deep, [deep]), (tmp_path, [tmp_path]), (tmp_path / "none", [tmp_path / "none"]),
                       (tmp_path / "x" / ".." / "T1-1", [folder])):
        with pytest.raises(ValueError, match="is not a recording of this run"):
            delete_recording(path, tmp_path, made)
    inside = folder / "take" / "to the person"
    inside.symlink_to(person)
    with pytest.raises(ValueError, match="has a link"):
        delete_recording(folder, tmp_path, [folder])
    assert (folder / "take" / "synchronized_videos" / "a.mkv").exists() and (person / "keep").exists()
    inside.unlink()
    assert delete_recording(folder, tmp_path, [folder]) == 110 and not folder.exists()
    assert other.exists() and deep.exists() and (person / "keep").exists()


def test_t_unx_223_the_timing_files_stay(monkeypatch, tmp_path):
    folder = recording(tmp_path)
    names = keep_the_timing(folder, tmp_path / "kept")
    assert names == ["take/recording_manifest.json", "take/synchronized_videos/a.csv"]
    assert (tmp_path / "kept" / names[1]).read_text() == "frame\n0\n" and not list((tmp_path / "kept").rglob("*.mkv"))
    with monkeypatch.context() as broken:
        broken.setattr(fast_run.shutil, "copyfile", lambda path, target: target.write_text("cut"))
        with pytest.raises(OSError, match="is not equal"):
            keep_the_timing(folder, tmp_path / "kept2")
    (folder / "take" / "synchronized_videos" / "a.csv").unlink()
    with pytest.raises(OSError, match="no CSV file"):
        keep_the_timing(folder, tmp_path / "kept3")


def test_t_unx_223_the_speed_of_the_disk_leaves_no_file(tmp_path):
    assert fast_run.disk_speed(tmp_path, 16) > 0 and not list(tmp_path.iterdir())


# ----- T-UNX-224: the steps through the app, on the fake -----

def dry_fast(monkeypatch, tmp_path, step, factory=None, on_run=None, workers="thread", name="r.jsonl", **options):
    """(the problems, the lines of the results, the factory) of one step on the fake."""
    if workers == "thread":
        monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)
    tmp_path.mkdir(exist_ok=True)
    factory, results = factory or FastFactory(), tmp_path / name
    files = Files(results, paths_of_step(results, step)[0], TEST)
    factory.hub.calls.clear()
    found, facts = checked(tmp_path, step, factory.hub, name=name)
    ours = {camera.camera_id for camera in found.cameras}
    factory.infos = [info.model_copy(update=dict(modes_read=info.camera_id in ours)) for info in factory.infos]
    with v4l2_app(monkeypatch, factory, workers=workers) as app:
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
        problems = fast_run.run_step(app, factory.hub, found, facts, files, step, on_run=started, kernel=lambda since: [], **{**dict(
            seconds=2.0, settle_s=0.5, sample_s=0.3, tick_s=0.1, gap_s=0.0, limit_s=20.0, free_s=0.5, free=lambda folder: 112e9,
            temperature=lambda: 50.0, zones=lambda: [], disk=lambda folder: 900), **options})
    assert not any(node.streaming for node in factory.hub.nodes.values()) and factory.hub.handles == {}, "a node is open"
    return problems, read(results), factory


def folders(tmp_path):
    return sorted(path.name for path in tmp_path.iterdir() if path.is_dir() and path.name != "kept")


@pytest.mark.capture_timing
def test_t_unx_224_a_trial_with_camera_processes(monkeypatch, tmp_path, own_children):  # noqa: F811
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", workers="process", seconds=3.0)
    (take,), (fast,), (gone,), (last,) = (kinds(lines, kind) for kind in ("take", "fast take", "deleted", "trial"))
    assert problems == [] and set(take["cameras"]) == {GLOBAL, MAIN, SECOND, OV}, (problems, take)
    assert last["cameras"] == list(take["cameras"]) and last["clock"] is True and last["disk_mb_s"] == 900 and last["mb_s"] > 0, last
    assert fast["reliable"] is (fast["reasons"] == []) and fast["cpu"][2] > 0 and fast["heat_c"] == [50.0] * 3, fast
    for label, one in fast["intervals"].items():
        assert one["asked_ms"] == 16.6667 and 55 < one["stamp"]["fps"] < 65, (label, one)
    assert folders(tmp_path) == [] and gone["gb"] >= 0, "the recording is deleted"
    place = tmp_path / "kept" / fast["folder"]
    assert len(list(place.rglob("*.csv"))) == 4 and not list(place.rglob("*.mkv")), list(place.rglob("*"))
    for label in take["cameras"]:
        rows, facts = read_clock(place / f"clock-1-{label}.bin"), fast["clock"][label]
        assert facts["rows"] == len(rows) > 150 and facts["pairs"] > 100 and facts["refused"] == 0 and facts["cost_us"] > 0, facts
        assert all(b[0] == a[0] + 1 and b[1] > a[1] for a, b in zip(rows, rows[1:])) and sum(row[3] >= 0 for row in rows) > 100
    log = paths_of_step(tmp_path / "r.jsonl", "T1")[0].read_text()
    assert "recording: 0 s, 50.0 C, CPU" in log and f"{GLOBAL} recording" in log and "lost 0" in log, log
    assert checked(tmp_path, "F1")[1]["seconds"] == 1800


@pytest.mark.capture_timing
def test_t_unx_224_lost_images_in_the_trial_give_a_trial_with_no_clock_data(monkeypatch, tmp_path):
    def lose(run):
        real = night_run.check_camera

        def lossy(*files, **facts):
            found, wrong = real(*files, **facts)
            return dict(found, sequence_lost=2 if run.clock else 0, skipped=0), wrong
        monkeypatch.setattr(night_run, "check_camera", lossy)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(room=2), on_run=lose)
    first, second = kinds(lines, "fast take")
    out = [entry["for_good"] for entry in kinds(lines, "left out") if entry["for_good"]]
    assert out == [[SECOND]] and first["cameras"] == second["cameras"] == [GLOBAL, MAIN, OV], "the second trial starts what the first one kept"
    assert first["lost"] == 6 and first["reliable"] is False and f"{GLOBAL}: the driver lost 2 images" in first["reasons"], first
    assert second["clock"] is None and second["lost"] == 0 and kinds(lines, "trial")[0]["clock"] is False, lines
    assert len(kinds(lines, "deleted")) == 2 and folders(tmp_path) == [], problems
    monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.5)
    write(tmp_path / "r.jsonl", dict(part="T5A", kind="recording"))
    _, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", on_run=lose, name="r-b.jsonl")  # F5: no second trial beside the other app
    assert len(factory.rates) == 1 and kinds(lines, "trial")[0]["clock"] is False, (factory.rates, lines)


@pytest.mark.capture_timing
@pytest.mark.parametrize("room, cameras", [(2, [GLOBAL, MAIN, OV]), (1, [GLOBAL, OV])])
def test_t_unx_224_a_refusal_for_bandwidth_takes_the_next_smaller_set(monkeypatch, tmp_path, room, cameras):
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(room=room))
    out = [entry for entry in kinds(lines, "left out") if entry["for_good"]]  # a slow fake camera gets one more start
    assert [entry["for_good"] for entry in out] == [[SECOND], [MAIN]][:3 - room] and out[0]["cameras"], out
    assert all(why["code"] == "usb-bandwidth" for entry in out for why in entry["cameras"].values()), out
    assert kinds(lines, "trial")[0]["cameras"] == cameras and problems == [], (problems, lines)
    assert f"{SECOND} did not record" in kinds(lines, "fast take")[0]["reasons"]
    found, facts = checked(tmp_path, "F1")
    assert [camera.label for camera in found.cameras] == cameras and SECOND in facts["left_out"]


@pytest.mark.capture_timing
def test_t_unx_224_the_modes_of_each_step(monkeypatch, tmp_path):
    seen = {}

    def only_the_modes(run):
        run._recording = lambda part, number: seen.update({part: run.configs})
    write(tmp_path / "r.jsonl", trial("T4"))
    for step in ("T3", "F4", "T5A"):
        dry_fast(monkeypatch, tmp_path, step, on_run=only_the_modes)
    dry_fast(monkeypatch, tmp_path, "T5B", on_run=only_the_modes, name="r-b.jsonl")

    def modes(step):
        return {label: (config.resolution.width, config.resolution.height, config.framerate) for label, config in seen[step].items()}
    assert modes("F4") == {GLOBAL: (1920, 1080, 120), MAIN: (1920, 1080, 120), SECOND: (1920, 1200, 120), OV: (1280, 720, 120)}
    assert set(modes("T3").values()) == {(1920, 1080, 60), (1920, 1200, 60), (1280, 720, 60)}
    assert modes("T5A") == dict.fromkeys((MAIN, SECOND, OV), (1280, 720, 120)) and modes("T5B") == {GLOBAL: (1280, 720, 200)}
    assert {label: config.exposure_mode for label, config in seen["F4"].items()} == {
        GLOBAL: "CAMERA", MAIN: "MANUAL", SECOND: "MANUAL", OV: "MANUAL"}
    _, lines, _ = dry_fast(monkeypatch, tmp_path / "slow", "T1", FastFactory(slow=True), on_run=only_the_modes)
    assert "no mode 1280x720 at 60 fps. It has 1280x720@30" in kinds(lines, "left out")[0]["cameras"][OV]
    assert set(seen["T1"]) == {GLOBAL, MAIN, SECOND}


@pytest.mark.capture_timing
def test_t_unx_224_the_heat_ends_the_recording(monkeypatch, tmp_path):
    write(tmp_path / "r.jsonl", trial())
    for name, options in (("hot", dict(temperature=lambda: 100.0)), ("unknown", dict(temperature=lambda: None)),
                          ("board", dict(zones=lambda: ["the zone SEN2 at 96 C"]))):
        folder = tmp_path / name
        folder.mkdir()
        write(folder / "r.jsonl", trial())
        problems, lines, _ = dry_fast(monkeypatch, folder, "F1", seconds=30.0, hot_s=0.5, **options)
        assert any("it was hot for more than 0.5 s" in text for text in problems), problems
        fast, = kinds(lines, "fast take")
        assert len(kinds(lines, "trial")) == 1, "the line of this test only"
        assert fast["seconds"] < 10 and any("s of 30 s" in text for text in fast["reasons"]) and folders(folder) == [], fast
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "F1", hot_s=0.5, temperature=lambda: 99.9,
                                  zones=lambda: ["the zone x86_pkg_temp at 99.9 C"])
    assert problems == [], "99.9 C ended the run"
    _, lines, _ = dry_fast(monkeypatch, tmp_path / "trial", "T1", seconds=30.0, hot_s=0.5, temperature=lambda: 100.0)
    assert kinds(lines, "fast take") and not kinds(lines, "trial"), "a trial that the heat ended is no good trial"


@pytest.mark.capture_timing
def test_t_unx_224_an_unexpected_fault_keeps_the_recording(monkeypatch, tmp_path):
    monkeypatch.setattr(night_run, "player_reads", lambda folder: dict(error="broken"))
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1")
    folder, = folders(tmp_path)
    assert any("the reader of the player fails" in text for text in problems) and not kinds(lines, "deleted"), problems
    assert len(list((tmp_path / folder).rglob("*.mkv"))) == 4 and "stays, because of" in paths_of_step(tmp_path / "r.jsonl", "T1")[0].read_text()

    def broken(*_, **__):
        raise KeyError("rows of the file")
    monkeypatch.setattr(night_run, "check_camera", broken)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path / "two", "T1")
    assert problems == ["the checks failed, so the recording stays: KeyError: 'rows of the file'"] and len(folders(tmp_path / "two")) == 1
    assert not kinds(lines, "trial") and not kinds(lines, "stopped")


@pytest.mark.capture_timing
def test_t_unx_224_corrupt_images_are_a_result(monkeypatch, tmp_path):
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", FastFactory(faults={"2-2": some}))
    fast, = kinds(lines, "fast take")
    assert any(text.startswith(f"{MAIN}: ") and "images are corrupt" in text for text in fast["reasons"]) and problems == [], (problems, fast)
    assert folders(tmp_path) == []


@pytest.mark.capture_timing
def test_t_unx_224_f5a_goes_on_until_f5b_ends(monkeypatch, tmp_path):
    def other_app(run):
        def ends():
            time.sleep(2.5)
            write(tmp_path / "r-b.jsonl", dict(part="T5B", kind="recorded"))
            time.sleep(1.0)
            write(tmp_path / "r-b.jsonl", dict(part="T5B", kind="cameras closed"))
        real = run.app.record_start

        def start(folder):
            threading.Thread(target=ends).start()
            return real(folder)
        run.app.record_start = start
    write(tmp_path / "r-b.jsonl", dict(part="T5B", kind="end", seconds=1, problems=[]))  # of an earlier run
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T5A", on_run=other_app, seconds=30.0)
    fast, = kinds(lines, "fast take")
    assert problems == [] and 2.4 < fast["seconds"] < 15 and not any("it recorded" in text for text in fast["reasons"]), fast
    times = {line["kind"]: line["utc"] for line in [*lines, *read(tmp_path / "r-b.jsonl")]}
    assert times["recorded"] < times["cameras closed"] < times["close"], "a camera stopped before both recordings ended"
    monkeypatch.setattr(fast_run, "PEER_S", 1.0)  # the other app never starts
    monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.5)
    _, lines, _ = dry_fast(monkeypatch, tmp_path / "alone", "T5A", seconds=30.0)
    assert kinds(lines, "fast take")[0]["seconds"] < 10


@pytest.mark.capture_timing
def test_t_unx_224_f5b_starts_when_f5a_records(monkeypatch, tmp_path):
    monkeypatch.setattr(fast_run, "PEER_S", 1.5)
    monkeypatch.setattr(fast_run, "PEER_CLOSE_S", 0.5)
    write(tmp_path / "r.jsonl", dict(part="T5A", kind="recording"), dict(part="T5A", kind="end", seconds=1, problems=[]))
    problems, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", name="r-b.jsonl")
    assert problems == ["step T5B ended: the other app did not record in 1.5 s"] and factory.rates == [], (problems, factory.rates)
    write(tmp_path / "r.jsonl", dict(part="T5A", kind="recording"))
    _, lines, factory = dry_fast(monkeypatch, tmp_path, "T5B", name="r-b.jsonl")
    assert factory.rates == [("2-3", 200.0)] and kinds(lines, "fast take")[-1]["cameras"] == [GLOBAL]


@pytest.mark.capture_timing
def test_t_unx_224_ctrl_c_keeps_the_recording_and_closes_the_cameras(monkeypatch, tmp_path):
    def press(run):
        real = run.app.record_start

        def start(folder):
            threading.Timer(1.0, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
            return real(folder)
        run.app.record_start = start
    with pytest.raises(EndedByPerson):
        dry_fast(monkeypatch, tmp_path, "T1", on_run=press, seconds=30.0)
    lines = read(tmp_path / "r.jsonl")
    assert all(one["restore_ok"] for one in kinds(lines, "close")[-1]["cameras"].values()) and not kinds(lines, "stopped"), lines
    folder, = folders(tmp_path)
    manifest, = (tmp_path / folder).glob("take/recording_manifest.json")
    assert json.loads(manifest.read_text())["state"] == "finished" and checked(tmp_path, "T2")


@pytest.mark.capture_timing
def test_t_unx_224_a_stall_ends_the_session(monkeypatch, tmp_path):
    factory = FastFactory()

    def stall(run):
        real = run.app.record_start

        def start(folder):
            answer = real(folder)
            for feeder in factory.feeders.values():
                feeder.paused.set()
            return answer
        run.app.record_start = start
    with pytest.raises(Stopped, match="is dead: stalled"):
        dry_fast(monkeypatch, tmp_path, "T1", factory, on_run=stall, seconds=30.0)
    with pytest.raises(Refused, match="part T1 stopped"):
        checked(tmp_path, "T2")
    assert len(folders(tmp_path)) == 1

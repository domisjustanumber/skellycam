"""The parts of the hardware suite that make it run on more than one system and machine (specs/windows-capture.md 16.9).

T-UNX-226: the shared files need no V4L2. T-UNX-227: each part has the whole interface. T-UNX-228: the profile of a machine, with
any number of cameras. T-UNX-229: a value that a system cannot measure, the estimates for it, and the comparison of two results files.
T-UNX-253: the state of the screen, and the session that lets the screen go off.
"""

import json
import platform
import random
import re
import shutil
import subprocess
import sys
from dataclasses import replace
from types import SimpleNamespace

import numpy
import pytest

from skellycam.core.camera_group.camera_group import CameraGroup
from skellycam.tests.capture import fast_run, late_images, run_linux, run_platform, run_windows
from skellycam.tests.capture.camera_guard import KIYO_PRO
from skellycam.tests.capture.fake_source import synthetic_jpeg
from skellycam.tests.capture.hub_corrupt_run import paths_of_step
from skellycam.tests.capture.machine_profile import FULL, HD, LAPTOP_LINUX, SETTING, Place, cameras_of_this_machine, hash_of, places_of, read_profile
from skellycam.tests.capture.night_run import SECOND
from skellycam.tests.capture.run_platform import CAN_BE_MISSING, INTERFACE, LINUX_MEASURES, Refused
from skellycam.tests.capture.test_v4l2_fast import (
    PORTS, FastHub, checked, cool, dry_fast, reasons_of, rows_at, trial, write)  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub import AR0234, GLOBAL_SHUTTER, kinds, own_children  # noqa: F401 - a fixture
from skellycam.tests.take_recorder import sidecar_check

ON_LINUX = pytest.mark.skipif(sys.platform != "linux", reason="it reads a fake sysfs, or it runs the Linux part")
SHARED = ("run_platform", "machine_profile", "hub_run", "hub_corrupt_run", "night_run", "fast_run", "corrupt_cause_run", "restore_run",
          "disk_writer", "fsync_cause", "late_images")
V4L2_ONLY = ("fcntl", "skellycam.tests.capture.run_linux", "skellycam.tests.capture.camera_guard", *(
    f"skellycam.core.camera.capture.v4l2.{name}" for name in ("abi", "clock", "detect", "device", "meta", "source", "stamps")))
UNKNOWN = {key: f"the value {key}" for key in CAN_BE_MISSING}


def test_t_unx_226_the_shared_files_need_no_v4l2():
    # `folder_files.py` of the product takes `fcntl` or `msvcrt` by the system. So the product loads first, and each later import is blocked
    code = (f"import importlib, sys\nimport skellycam.core.take_recorder.folder_files\nsys.modules.update(dict.fromkeys({V4L2_ONLY!r}))\n"
            f"for name in {SHARED!r}:\n    importlib.import_module('skellycam.tests.capture.' + name)\nprint('all')")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.split()[-1:] == ["all"], done.stderr[-2000:]


def test_t_unx_226_the_test_files_of_the_cause_steps_load_with_no_fcntl():
    """The steps C4 to C7 run on Linux only. On Windows and macOS their test files must load, and then skip."""
    code = ("import importlib, sys\nimport cv2_enumerate_cameras, skellycam.core.take_recorder.folder_files\nsys.modules['fcntl'] = None\n"
            "for name in ('test_v4l2_corrupt_cause', 'test_v4l2_fsync_cause'):\n"
            "    print(name, importlib.import_module('skellycam.tests.capture.' + name).pytestmark.name)")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.split()[-4:] == ["test_v4l2_corrupt_cause", "skipif", "test_v4l2_fsync_cause", "skipif"], done.stderr[-2000:]


def test_t_unx_227_each_part_has_the_whole_interface(monkeypatch):
    assert run_platform.MODULES == {"linux": "run_linux", "win32": "run_windows"}, "without its part, a system skips the tests of the suite"
    for part in (run_linux, run_windows):
        assert [name for name in INTERFACE if not callable(getattr(part, name, None))] == [], part.__name__
        assert set(part.NOT_MEASURED) <= set(CAN_BE_MISSING), part.__name__
        assert set(part.MEASURES) == set(LINUX_MEASURES), part.__name__
    assert tuple(re.findall(r"^\| `(\w+)", run_platform.__doc__, re.MULTILINE)) == INTERFACE, "the table does not tell what each one gives"
    assert run_linux.NOT_MEASURED == {}, "Linux measures each value, so a null value stays a fault"
    monkeypatch.setitem(run_platform.MODULES, sys.platform, "run_linux")
    assert run_platform.here() is run_linux
    monkeypatch.delitem(run_platform.MODULES, sys.platform)
    with pytest.raises(Refused, match="have no part for the system"):
        run_platform.here()


# ----- T-UNX-228: the profile of a machine -----

def test_t_unx_228_the_laptop_has_the_steps_that_it_had():
    assert cameras_of_this_machine({}) == LAPTOP_LINUX
    plans = fast_run.plans_of({place.label: place for place in LAPTOP_LINUX})
    assert {number: (plan.text, plan.fps, dict(plan.sizes)) for number, plan in plans.items()} == {
        "1": ("720p at 60 fps, all four", 60.0, {"Global-Shutter": HD, "main-AR0234": HD, "second-AR0234": HD, "OV9281": HD}),
        "2": ("720p at 120 fps, all four", 120.0, {"Global-Shutter": HD, "main-AR0234": HD, "second-AR0234": HD, "OV9281": HD}),
        "3": ("1080p at 60 fps, the OV9281 at 720p", 60.0, {"Global-Shutter": FULL, "main-AR0234": FULL, "second-AR0234": FULL, "OV9281": HD}),
        "4": ("1080p at 120 fps, the OV9281 at 720p", 120.0, {"Global-Shutter": FULL, "main-AR0234": FULL, "second-AR0234": FULL, "OV9281": HD}),
        "5A": ("720p at 120 fps beside F5B", 120.0, {"main-AR0234": HD, "second-AR0234": HD, "OV9281": HD}),
        "5B": ("720p at 200 fps beside F5A", 200.0, {"Global-Shutter": HD})}
    if not fast_run.os.environ.get(SETTING):
        assert fast_run.LEAVE_OUT == ("second-AR0234", "main-AR0234", "Global-Shutter")


def entry(**changes):
    return {**dict(label="a", usb_id="1bcf:2d50", port="1-1", speed=5000), **changes}


def test_t_unx_228_a_profile_file(tmp_path):
    path = tmp_path / "desktop.json"
    cameras = [entry(), entry(label="b", port="1-2", speed=480, large=[1280, 720], product="DECXIN Camera")]
    path.write_text(json.dumps(dict(machine="desktop", cameras=cameras)))
    places = Place("a", "1bcf:2d50", "1-1", 5000), Place("b", "1bcf:2d50", "1-2", 480, "DECXIN Camera", HD)
    assert read_profile(path) == ("desktop", places) and cameras_of_this_machine({SETTING: str(path)}) == places
    assert hash_of(places) == hash_of(places_of(cameras)) != hash_of(places[:1])
    for text, why in (("{", "cannot be read"), ("[1]", "needs"), ('{"machine": "a", "cameras": [1]}', "needs"), ('{"machine": "", "cameras": []}', "a name"),
                      (json.dumps(dict(machine=platform.node() or "a b", cameras=cameras)), "a name")):
        path.write_text(text)
        with pytest.raises(Refused, match=why):
            read_profile(path)


@pytest.mark.parametrize("entries, text", [
    ([entry(usb_id=KIYO_PRO)], "Kiyo Pro, which this suite never opens"), ([entry(large=[640, 480])], "the size (640, 480)"),
    ([entry(second_app_fps=15)], "15 fps"), ([entry(lacks=["1080p"])], "the mode"), ([entry(label="a b")], "a label with other characters"), ([entry(usb_id="1BCF:2D50")], "the USB id"),
    ([entry(), entry(port="1-2")], "its own label and its own port"), ([entry(), entry(label="b")], "its own label and its own port"),
    ([], "at least one camera"), ([entry(colour=1)], "a wrong field"), ([entry(port=None)], "a wrong field"),
    ([entry(second_app_fps=120.0), entry(label="b", port="1-2", second_app_fps=200.0)], "more than one rate for the second app")])
def test_t_unx_228_a_wrong_profile_is_refused(entries, text):
    with pytest.raises(Refused) as reason:
        places_of(entries)
    assert text in str(reason.value), reason.value


def use(monkeypatch, *places):
    by_label = {place.label: place for place in places}
    monkeypatch.setattr(fast_run, "PLACES", by_label)
    monkeypatch.setattr(fast_run, "PLANS", fast_run.plans_of(by_label))
    monkeypatch.setattr(fast_run, "STEPS", fast_run.steps_of(fast_run.PLANS))


@ON_LINUX
def test_t_unx_228_other_numbers_of_cameras(monkeypatch, tmp_path):
    more = (Place("C922", "046d:085c", "1-5", 480, large=HD), Place("third-AR0234", "1bcf:2d50", "2-5", 5000))
    use(monkeypatch, *LAPTOP_LINUX, *more)
    hub = FastHub({**PORTS, "2-5": AR0234, "2-6": GLOBAL_SHUTTER})
    found, facts = checked(tmp_path, "T1", hub)
    assert len(found.cameras) == 6 and set(found.neighbours) == {"2-6"} and facts["left_out"] == [], found
    assert fast_run.PLANS["1"].text == "720p at 60 fps, all 6" and fast_run.PLANS["3"].text == "1080p at 60 fps, the OV9281, C922 at 720p"
    assert list(fast_run.PLANS["5A"].sizes)[-1] == "third-AR0234"
    with pytest.raises(Refused, match="a trial can write 22 GB"):  # 15 GB for four cameras
        checked(tmp_path, "T1", hub, free=46e9)
    use(monkeypatch, Place(SECOND, "1bcf:2d50", "2-4", 5000, "DECXIN Camera"))
    found, _ = checked(tmp_path, "T3")
    assert found.allowed == {"2-4": "1bcf:2d50"} and fast_run.PLANS["3"].text == "1080p at 60 fps", "no camera is at 720p only"
    with pytest.raises(Refused, match="is no step"):  # it needs cameras for two apps
        checked(tmp_path, "T5A")


@ON_LINUX
def test_t_unx_249_the_profile_tells_which_mode_a_camera_does_not_have(monkeypatch, tmp_path):
    lacks = ("1280x720@120", "1280x720@200")
    use(monkeypatch, *(replace(place, lacks=lacks) if place.label == "OV9281" else place for place in LAPTOP_LINUX))
    assert {number: list(plan.without) for number, plan in fast_run.PLANS.items()} == {
        "1": [], "2": ["OV9281"], "3": [], "4": ["OV9281"], "5A": ["OV9281"], "5B": []}
    text = "no mode 1280x720 at 120 fps, by the profile"
    write(tmp_path / "r.jsonl", trial("T4", cameras=["Global-Shutter", "main-AR0234", "second-AR0234"]))
    found, facts = checked(tmp_path, "C4")
    assert [camera.label for camera in found.cameras] == ["Global-Shutter", "main-AR0234", "second-AR0234"] and facts["left_out"] == []
    line = dict(reliable=True, not_measured=[], without=fast_run.PLANS["4"].without)
    assert fast_run.verdict_text(line) == f"RELIABLE, without OV9281 ({text})"
    use(monkeypatch, *(replace(place, lacks=lacks) for place in LAPTOP_LINUX if place.large == HD))
    assert list(fast_run.PLANS) == ["1", "3"] and set(fast_run.STEPS) == {"T1", "T3", "F1", "F3"}, "a step with no camera is no step"


# ----- T-UNX-229: what a system cannot measure -----

def test_t_unx_229_the_images_that_are_missing_by_the_time():
    assert fast_run.lost_by_time(rows_at(5.0)) == 0
    # a source with no sequence number counts only the images that came, so the numbers have no gap
    renumbered = rows_at(5.0, lost=(50, 51, 120))
    for number, row in enumerate(renumbered):
        row.source_frame_number = number
    assert fast_run.lost_by_time(renumbered) == 3
    assert fast_run.lost_by_time(rows_at(5.0, lost=(50, 51, 120))) == 0, "the app skipped an image that came"
    assert fast_run.lost_by_time(rows_at(5.0, late={100: 14.0, 101: 9.2, 102: 4.4})) == 0, "a late stamp is no lost image"
    assert fast_run.lost_by_time(rows_at(5.0, no_time=range(200))) is None and fast_run.lost_by_time([]) is None


@pytest.mark.parametrize("fps, step_ms", [(120.0, 4.0), (60.0, 4.0), (200.0, 4.0), (30.0, 16.0), (120.0, 0.0001)])
def test_t_unx_229_stamps_in_steps_do_not_hide_or_invent_a_loss(fps, step_ms):
    """The stamps of the driver of the laptop under Linux come in steps of 4 ms, so at 120 fps an image comes 8 or 12 ms after the one
    before it. The clock of the camera also drifts. `gone`: how many images are missing."""
    draw = random.Random(1)

    def counted(gone):
        out, period_ms = set(draw.sample(range(40, 19_960), gone)), 1000 / fps * 1.0037
        rows, number = [], 0
        for image in range(20_000):
            if image not in out:
                at_ms = image * period_ms * (1 + image * 2e-9) + draw.uniform(0, 0.3)
                rows.append(SimpleNamespace(sample_ns=round(at_ms / step_ms) * round(step_ms * 1e6), source_frame_number=number))
                number += 1
        return fast_run.lost_by_time(rows)
    assert [counted(gone) for gone in (0, 1, 7, 100)] == [0, 1, 7, 100]


def test_t_unx_229_a_value_that_is_not_measured_is_no_fault(monkeypatch):
    monkeypatch.setitem(run_platform.MODULES, sys.platform, "run_linux")
    one = dict(states=["recording"], lost=None, lost_by_time=0, rate=120.0, asked_fps=120.0, unexplained=0.0, stalls=dict(over=[]), corrupt=0,
               restore_ok=True, usb_alt_left=None)

    def reasons(**changes):
        return reasons_of({"a": {**one, **changes}}, {"a": dict(no_time=0)}, 60.0, 60.0, None)
    assert len(reasons()) == 2 and fast_run.verdict_of(reasons()) is False, "on Linux, a null value is a fault"
    assert fast_run.verdict_of([]) is True
    monkeypatch.setattr(run_linux, "NOT_MEASURED", UNKNOWN)
    assert reasons() == [] and fast_run.verdict_of([]) is None
    assert reasons(lost_by_time=4) == ["a: about 4 images are missing by its time gaps"]
    assert reasons(restore_ok=None) == ["a: its controls are not back"], "a value that the system measures stays a fault"
    assert fast_run.verdict_text(dict(reliable=None, not_measured=["the heat"], reasons=[])) == "NO FAULT FOUND (not measured: the heat)"


def test_t_unx_229_the_warnings_of_the_decoder(tmp_path):
    good = synthetic_jpeg(1280, 720)
    middle = len(good) // 2
    images, rows, at = [good, good[:middle] + good[middle + 2000:], good], [], 0
    for number, data in enumerate(images):
        rows.append((number, SimpleNamespace(byte_offset=at, byte_size=len(data))))
        at += len(data)
    (tmp_path / "video").write_bytes(b"".join(images))
    found = fast_run.decode_warnings(tmp_path / "video", rows)
    assert set(found) == {1} and found[1], found


# ----- T-UNX-254: the images that came late -----

def clock_of(count=7200, late=(), lost=(), seen=False, jitter_ms=0.2, stamps=True, extra_ms=0.0, extra_from=0):
    """Rows of the clock data of a camera at 120 fps. `late`: {image: ms}. `seen`: the number shows a lost image, as on Linux."""
    noise, late, rows = random.Random(3), dict(late), []
    for number in range(count):
        if number in lost:
            continue
        at = round((number * 1000 / 119.97 + noise.uniform(0, jitter_ms) + late.get(number, 0) + (extra_ms if number >= extra_from else 0)) * 1e6)
        rows.append((number if seen else len(rows), at + 5_000_000, at if stamps else -1, -1, -1, -1, 0))
    return rows


@pytest.mark.parametrize("lost", [(), (3000,), (3000, 3001, 3002, 3003, 3004), (900, 905, 4000), tuple(range(500, 6500, 97))])
@pytest.mark.parametrize("seen", [True, False])
@pytest.mark.parametrize("jitter_ms", [0.2, 3.0])
def test_t_unx_254_a_lost_image_makes_no_late_image(lost, seen, jitter_ms):
    late = {2000: 13.0, 2001: 9.0, 5000: 7.0}
    rows = clock_of(late=late, lost=lost, seen=seen, jitter_ms=jitter_ms)
    numbers, stamps = (numpy.array([row[index] for row in rows]) for index in (0, 2))
    assert late_images.true_numbers(numbers, stamps).tolist() == [number for number in range(7200) if number not in lost]
    found = late_images.late_of(rows)
    assert {name: len(times) for name, times in found.items()} == dict(stamp=3, arrival=3), "only the images that came late"
    if lost and not seen:
        assert (late_images.lateness_ms(numbers, stamps) > late_images.LATE_MS).sum() > 9, "without the true numbers, good images look late"


def test_t_unx_254_what_is_not_certain_is_left_out():
    for rows, text in ((clock_of(extra_ms=4.0, extra_from=3000), "no whole number"), (clock_of(count=40), "only 40 images"), ([], "only 0 images"),
                       (clock_of(extra_ms=-8.34, extra_from=3000), "earlier than"),
                       (clock_of(late=dict.fromkeys(range(3000, 3040), 10.0)), "images came late for about 0.3 s in a row, from about 25 s")):
        one = late_images.late_of(rows)
        assert isinstance(one, str) and text in one, one
    for count, places in ((15, 0), (16, 16), (31, 31)):  # as the docstring and 16.9 say
        assert sum(isinstance(late_images.late_of(clock_of(count=1240, late=dict.fromkeys(range(at, at + count), 10.0))), str) for at in range(620, 651)) == places
    found = late_images.late_of(clock_of(late={2000: 9.0}, lost=(4000,), stamps=False))
    assert found["stamp"] is None and len(found["arrival"]) == 1, "with no stamps the arrivals tell it"


def test_t_unx_254_the_time_on_and_off():
    assert late_images.moments(dict(a=[10**9], b=[10**9 + 10**7], c=[10**9 + 3 * 10**7, 5 * 10**9])) == [10**9]
    assert late_images.moments(dict(a=[10**9], b=[10**9 + 10**7])) == [], "two cameras are no moment"
    parts = late_images.parts_of
    assert parts(fast_run.screen_facts([[0.3, True], [100.0, False]]), 160.0) == [("on", 0.0, 100.0), ("off", 100.0, 160.0)]
    assert parts(fast_run.screen_facts([[0.3, False], [9.0, None]]), 60.0) == [("not known", 0.0, 60.0)]


# ----- T-UNX-253: the state of the screen -----

@pytest.mark.parametrize("seen, state, text", [
    ([[0.0, True]], "on", "screen on"), ([[0.0, False]], "off", "screen off"), ([], "not known", "screen not known"),
    ([[0.0, True], [12.5, False]], "changed", "screen on at 0 s, off at 12.5 s"),
    ([[0.0, None]], "not known", "screen not known"), ([[0.0, False], [3.0, None], [4.0, False]], "not known", "screen not known")])
def test_t_unx_253_the_state_of_one_recording(seen, state, text):
    facts = fast_run.screen_facts(seen)
    assert facts == dict(state=state, seen=seen) and fast_run.screen_text(dict(screen=facts)) == text
    assert fast_run.screen_text({}) == "screen not known", "a line of an older run"


def test_t_unx_253_the_screen_on_linux(tmp_path):
    assert run_linux.screen_on(tmp_path) is None, "no connector: not known, and never off"
    for name, value in (("card0-eDP-1", "Off"), ("card0-HDMI-A-1", "Off")):
        (tmp_path / "sys/class/drm" / name).mkdir(parents=True)
        (tmp_path / "sys/class/drm" / name / "dpms").write_text(value + "\n")
    assert run_linux.screen_on(tmp_path) is False
    (tmp_path / "sys/class/drm/card0-eDP-1/dpms").write_text("On\n")
    assert run_linux.screen_on(tmp_path) is True


@ON_LINUX
def test_t_unx_253_what_keeps_linux_awake(monkeypatch):
    calls = []

    class Holder:
        stdin, returncode = SimpleNamespace(close=lambda: None), None

        def __init__(self, command, **options):
            calls.append(command[1])

        def wait(self, limit_s):
            if limit_s < 1:
                raise subprocess.TimeoutExpired("cat", limit_s)
    monkeypatch.setattr(run_linux.subprocess, "Popen", Holder)
    for screen_on in (True, False):
        with run_linux.stay_awake(screen_on):
            pass
    assert calls == ["--what=idle:sleep", "--what=sleep"], "an idle computer may turn its screen off"


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_253_the_screen_goes_off_in_a_recording(monkeypatch, tmp_path):
    looks = []

    def screen():
        looks.append(1)
        return len(looks) <= 15  # the loop looks about 10 times in a second
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", seconds=4.0, screen=screen)
    fast, = kinds(lines, "fast take")
    assert problems == [] and fast["screen"]["state"] == "changed", fast["screen"]
    (first, on), (then, off) = fast["screen"]["seen"]
    assert (on, off) == (True, False) and first < 1 and first < then < 4, fast["screen"]
    text = late_images.table(tmp_path / "r.jsonl")
    assert re.findall(r"^\| (\S+) \| (\w+) \|", text, re.MULTILINE)[1:] == [(fast["folder"], "on"), (fast["folder"], "off")], text
    assert "is not certain: " in text, text
    # a recording with an unexpected fault stays, and nobody copies its rows to `kept`
    shutil.move(tmp_path / "kept" / fast["folder"] / "take", tmp_path / fast["folder"] / "take")
    assert late_images.table(tmp_path / "r.jsonl") == text
    shutil.rmtree(tmp_path / fast["folder"])
    text = late_images.table(tmp_path / "r.jsonl")
    assert f"| {fast['folder']} | not read: " in text and "Left out" in text, text
    log = paths_of_step(tmp_path / "r.jsonl", "T1")[0].read_text()
    assert "GB free, screen on; " in log and "GB free, screen off; " in log, log

    # one file with a part of each kind, and a line of an older run
    def other(name, seen):
        return [{**line, "folder": name, **({"screen": fast_run.screen_facts(seen)} if line["kind"] == "fast take" else {})}
                for line in kinds(lines, "take") + [fast]]
    old = [{key: value for key, value in line.items() if key != "screen"} for line in other("old", [])]
    both = [*lines, *other("dark", [[0.0, False]]), *other("lit", [[0.0, True]]), *old,
            dict(part="F1", kind="long run", text="2 x 8 min", reliable=False, parts=2, of=2, ran_s=[1.0, 1.0], screens=["screen on", "screen off"])]
    results = tmp_path / "both.jsonl"
    results.write_text("".join(json.dumps(line) + "\n" for line in both))
    text = fast_run.markdown(results)
    heads = [line for line in text.splitlines() if line.startswith("## ")]
    assert heads == ["## Screen on", "## Screen off", "## Screen changed in the recording", "## Screen not known"], text
    for part in text.split("## ")[1:]:
        assert part.split("\n- ")[0].count("| T1 |") == 4, part
    for words in ("- T1, screen off: ", "- T1, screen on: ", "- T1, screen not known: ", "- F1, the long run, one part screen on, one part screen off: "):
        assert words in text, (words, text)
    assert re.search(r"- T1, screen on at 0(\.\d)? s, off at \d\.\d s: ", text), text
    assert "| the screen | screen not known | screen on at 0" in fast_run.compare(results, tmp_path / "r.jsonl", "T1")
    results.write_text("".join(json.dumps(line) + "\n" for line in old + kinds(lines, "cameras")))
    assert "creen" not in fast_run.markdown(results), "an older file prints as before"


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_229_a_trial_on_a_system_that_measures_less(monkeypatch, tmp_path):
    """The diagnostics and the rows are as the source of Media Foundation gives them. The images are still those of the fake."""
    real, read = CameraGroup.diagnostics, sidecar_check.read
    missing = ("sequence_gaps", "sequence_lost", "error_flag_frames", "ts_kind", "ts_kind_reason", "usb_alt", "usb_alt_left")

    def driver_times(path, *arguments, **options):
        found = read(path, *arguments, **options)
        for row in found.rows:
            if row.time_kind:
                row.flags = row.flags & ~sidecar_check.CAMERA_TIME | sidecar_check.DRIVER_TIME
        return found
    monkeypatch.setattr(CameraGroup, "diagnostics", lambda *arguments: {**(real(*arguments) or {}), **dict.fromkeys(missing)})
    monkeypatch.setattr(sidecar_check, "read", driver_times)
    monkeypatch.setattr(run_linux, "usb_setting", lambda system, path: None)
    monkeypatch.setattr(run_linux, "package_temperature", lambda: None)
    monkeypatch.setattr(run_linux, "NOT_MEASURED", UNKNOWN)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path, "T1", seconds=3.0, temperature=lambda: None)
    fast, = kinds(lines, "fast take")
    assert problems == [] and fast["reliable"] is fast_run.verdict_of(fast["reasons"]) and fast["heat_c"] is None, (problems, fast)
    assert fast["not_measured"] == list(UNKNOWN.values()) and kinds(lines, "deleted")
    for one in fast["losses"].values():
        assert one["lost"] is None and one["lost_by_time"] is not None and one["images"]["decode_warnings"] == 0, one
    lines[lines.index(fast)] = {**fast, "reliable": None, "reasons": []}  # the pace of this machine can give a reason
    good = tmp_path / "good.jsonl"
    good.write_text("".join(json.dumps(line) + "\n" for line in lines))
    text = fast_run.markdown(good)
    assert "- T1, screen on: NO FAULT FOUND (not measured: the value sequence_lost, " in text and ", by the time gaps |" in text, text
    text = fast_run.compare(tmp_path / "r.jsonl", good, "T1")
    assert text.count("| time between two arrivals, ms: middle, 99 % and most |") == text.count("| arrivals after more than 1.5 periods |") == 4, text
    assert text.count("| rows |") == 4 and "| verdict |" in text and "NO FAULT FOUND" in text, text
    assert text.count("| corrupt, by the error flag of the driver |") == 4 and "not comparable" not in text, text
    lines[lines.index(next(line for line in lines if line["kind"] == "fast take"))]["measures"] = run_windows.MEASURES
    good.write_text("".join(json.dumps(line) + "\n" for line in lines))
    text = fast_run.compare(tmp_path / "r.jsonl", good, "T1")
    for name, count in (("lost by the driver", 4), ("corrupt", 4), ("rate", 4), ("heat, C", 1)):
        assert text.count(f"| {name}: not comparable |") == count, (name, text)
    assert re.search(r"\| corrupt: not comparable \| 0 \(the error flag of the driver\) \| 0 \(the JPEG marks\) \|", text), text
    with pytest.raises(Refused, match="has no recording of the step T2"):
        fast_run.compare(good, good, "T2")

"""T-UNX-245 to 248 (specs/unix-capture.md 6.3): the one command of the hardware suite, `fast_session.py`, with no camera. Small programs
stand in for the step processes, so the start, the stop file, the time limit and the end by force are real, on each system."""

import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from skellycam.core.camera.capture import source as capture_source
from skellycam.core.camera.capture.restore_store import default_folder
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.tests.capture import fast_run, fast_session, hub_run, late_images, night_run, restore_run, run_linux, run_platform
from skellycam.tests.capture.fake_source import FakeScript, FakeSourceFactory, VirtualClock
from skellycam.tests.capture.fast_session import (
    FOUND, PROFILE, SESSION, STOP, Session, end_by_force, finished, gone, interrupt_at, machine_lock, main, p0, places_here, refuse_another_run, refuse_wrong_tree, run_one, start)
from skellycam.tests.capture.hub_run import EndedByPerson, Files
from skellycam.tests.capture.machine_profile import LAPTOP_LINUX
from skellycam.tests.capture.night_run import entries_of
from skellycam.tests.capture.restore_run import STORE, RestoreRun, cameras_not_back
from skellycam.tests.capture.run_platform import Refused
from skellycam.tests.capture.test_restore_store import AUTO_BEFORE, end_server, exposure, file_of, open_all, server, stall_all
from skellycam.tests.capture.test_run_platform import ON_LINUX
from skellycam.tests.capture.test_run_windows import CAMERAS, FakeWindows, on_windows  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_fast import FastHub, trial, write

# a step process: it writes the lines of a step, and it can wait for the file STOP, or for ever
STEP = """
import json, os, pathlib, subprocess, sys, time
folder, part, how = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
results = folder / ("results-b.jsonl" if part.endswith("B") else "results.jsonl")
def line(kind, **more):
    with results.open("a") as file:
        file.write(json.dumps(dict(test="T-UNX-221", part=part, kind=kind, utc="", **more)) + "\\n")
if how in ("for ever", "crashes"):  # with a child of its own, as the camera processes of a step
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    (folder / "processes.json").write_text(json.dumps([os.getpid(), child.pid]))
line("cameras")
if how in ("not read", "stays", "cut"):
    (folder / (part + "-1")).mkdir()
    line("recording", folder=part + "-1")
    if how != "cut":
        line("take", folder=part + "-1", player=dict(error="TimeoutExpired" if how == "not read" else None))
        line("stays", folder=part + "-1", reason="the reason of " + part)
    how = "good"
print("the output of", part, flush=True)
if how == "crashes":  # no end line, and nothing ends its child
    os._exit(9)
while how == "for ever" or how == "until STOP" and not (folder / "STOP").exists():
    time.sleep(0.02)
if part == "restore" and how == "good":
    for path in pathlib.Path(sys.argv[4]).glob("*.json"):
        path.unlink()
if how == "no recording":
    line("long run", parts=0, of=1)
if how in ("no camera", "no recording"):  # it starts, and no camera gives images: a problem, and no stop
    line("end")
    sys.exit(1)
line({"T": "trial", "F": "long run", "C": "cause run", "r": "restored"}[part[0]] if how == "good" else "stopped" if how == "stops" else "ended by a person", reason="x")
line("end")
sys.exit({"good": 0, "stops": 3, "refused": 2}.get(how, 4))
"""


@pytest.fixture
def handlers():
    """Ctrl-C as in a program that a person starts: a worker of `pytest-xdist` can ignore it. Then the handlers of before."""
    old = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    signal.signal(signal.SIGINT, signal.default_int_handler)
    yield
    for number, handler in old.items():
        signal.signal(number, handler)


def when_they_run(folder, count, act, limit_s=30.0):
    """Call `act` when `count` step processes wrote their first line. After a time-out, the file STOP ends the session instead, so the test
    fails in some seconds and does not wait for the time limit of the step. Never `act`: a late Ctrl-C would end pytest in another test."""
    def wait():
        end = time.monotonic() + limit_s
        while len(parts_that_ran(folder)) < count and time.monotonic() < end:
            time.sleep(0.02)
        (act if len(parts_that_ran(folder)) >= count else (folder / STOP).touch)()
    threading.Thread(target=wait, daemon=True).start()


@pytest.fixture
def has_a_part():
    if sys.platform not in run_platform.MODULES:  # a test can take the Windows part on each system
        pytest.skip(f"the hardware suite has no part for the system {sys.platform}")


@pytest.fixture
def session(has_a_part, tmp_path):
    said = []

    def make(how=None, folder=tmp_path, **options):
        how = how or {}

        def command(folder, part):
            return [sys.executable, "-c", STEP, str(folder), part, how.get(part, "good"), str(tmp_path / STORE)]
        made = Session(folder, said.append, command=command, **{**dict(cool_s=0.0, tick_s=0.02, end_s=20.0, store=tmp_path / STORE), **options})
        made.said = said
        return made
    return make


def runs(number):
    try:
        return not gone(psutil.Process(number))
    except psutil.NoSuchProcess:
        return False


def parts_that_ran(folder):
    return [entry["part"] for name in ("results.jsonl", "results-b.jsonl") for entry in entries_of(folder / name) if entry["kind"] == "cameras"]


# ----- T-UNX-245: the session -----

def test_t_unx_245_a_second_start_goes_on(session, tmp_path):
    assert session().run(["T1"]) and parts_that_ran(tmp_path) == ["T1"]
    made = session()
    c4 = [step for step in fast_run.STEPS if step == "C4"]  # not on Windows
    assert made.run(["T1", "T5", "F1", *c4]), made.said
    assert parts_that_ran(tmp_path) == ["T1", "T5A", "F1", *c4, "T5B"] and "T1 is finished in this folder" in made.said
    assert all(finished(tmp_path / "results.jsonl", step) for step in ("T1", "T5", "F1", *c4)) and not finished(tmp_path / "results.jsonl", "F2")
    outs = {path.name.rsplit("-", 1)[0]: path.read_text() for path in tmp_path.glob("*.out")}
    assert set(outs) == {"T1", "T5A", "T5B", "F1", *c4} and "the output of T5B" in outs["T5B"], outs


def test_t_unx_245_the_stop_file_ends_the_step_and_the_session(session, tmp_path):
    made = session(dict(F5A="until STOP", F5B="until STOP"))
    when_they_run(tmp_path, 2, (tmp_path / STOP).touch)
    assert not made.run(["F5", "F1"]) and sorted(parts_that_ran(tmp_path)) == ["F5A", "F5B"], made.said
    assert made.said[-1] == "the session ends in F5: there is a file STOP" and not finished(tmp_path / "results.jsonl", "F5")
    assert not session().run(["F1"]), "it starts no step while the file is there"
    (tmp_path / STOP).unlink()
    assert session().run(["F5", "F1"]) and finished(tmp_path / "results.jsonl", "F5"), "a step that a person ended runs again"


@pytest.mark.parametrize("errors, tries, goes_on", [([None], 1, True), (["x", None], 2, True), (["x", "OSError"], 2, False)])
def test_t_unx_245_a_recording_that_the_reader_does_not_read(monkeypatch, session, tmp_path, errors, tries, goes_on):
    """One error can be an accident. When Node.js does not work any more, each later recording would stay on the disk too."""
    asked = []
    monkeypatch.setattr(night_run, "player_reads", lambda folder, limit_s: asked.append(list(folder.iterdir())) or dict(error=errors[len(asked) - 1]))
    made = session(dict(T5B="not read"), reader_s=0.01)
    assert made.run(["T1", "T5", "F1"]) is goes_on, made.said
    assert asked == [[]] * tries and ("F1" in parts_that_ran(tmp_path)) is goes_on, "it tries an empty folder"
    assert "the recording T5B-1 stays: the reason of T5B" in made.said
    if not goes_on:
        assert "the session ends in T5: Node.js does not read a recording any more (OSError)" in made.said[-1]


def test_t_unx_245_the_log_names_each_recording_that_stays(monkeypatch, session, tmp_path):
    monkeypatch.setattr(night_run, "player_reads", lambda folder, limit_s: pytest.fail("the reader had no error"))
    made = session(dict(T1="stays", T2="cut"))
    assert made.run(["T1", "T2", "T3"]), made.said
    assert [text for text in made.said if "the recording" in text] == [
        "the recording T1-1 stays: the reason of T1", "the recording T2-1 stays: its step ended before its checks"]


@pytest.mark.parametrize("name", ["av", "cv2", "numpy"])
def test_t_unx_246_a_package_that_does_not_load(name):
    """On Windows, OpenCV can need the Visual C++ runtime. The command must tell it, and not end with a traceback."""
    code = f"import runpy, sys\nsys.modules[{name!r}] = None\nrunpy.run_module('skellycam.tests.capture.fast_session', run_name='__main__')"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert done.returncode == 2 and "Visual C++" in done.stdout and name in done.stdout and "Traceback" not in done.stderr, done


@pytest.mark.parametrize("output", ["print('no json')", "print('[1]')", "import os; os.write(1, bytes([255, 254]))"])
def test_t_unx_246_an_output_of_node_that_is_no_json(monkeypatch, tmp_path, output):
    real = subprocess.run
    monkeypatch.setattr(night_run.subprocess, "run", lambda call, **options: real([sys.executable, "-c", output], **options))
    assert "Node.js gave" in night_run.player_reads(tmp_path)["error"]


def test_t_unx_245_the_time_limit(session, tmp_path):
    made = session(dict(T1="until STOP"), limits=dict(T=0.3))
    assert not made.run(["T1", "T2"]) and "the session ends in T1: it is over its limit of 0.3 s" in made.said, made.said
    assert parts_that_ran(tmp_path) == ["T1"] and any("T1 ended by a person" in text for text in made.said)


def test_t_unx_245_a_step_that_does_not_end(session, tmp_path):
    made = session(dict(T1="for ever"), end_s=0.3)
    when_they_run(tmp_path, 1, (tmp_path / STOP).touch)
    assert not made.run(["T1", "T2"]) and "T1 did not end, so it was ended by force" in made.said[-1] and "still run" not in made.said[-1], made.said
    assert parts_that_ran(tmp_path) == ["T1"]
    numbers = json.loads((tmp_path / "processes.json").read_text())
    assert len(numbers) == 2 and not any(runs(number) for number in numbers), "the step or the process that it started still runs"
    (tmp_path / STOP).unlink()
    made = session()
    assert not made.run(["T1"]) and "part T1 has no end line" in made.said[-1], "a person must look at the cameras first"


def test_t_unx_245_a_step_that_starts_too_late_for_its_test(session, tmp_path):
    acted, made = [], session(dict(T1="until STOP"))
    when_they_run(tmp_path, 2, lambda: acted.append(1), limit_s=0.2)
    assert not made.run(["T1"]) and made.said[-1] == "the session ends in T1: there is a file STOP" and not acted, made.said


def test_t_unx_245_a_step_that_sees_the_stop_before_its_session(session, tmp_path):
    """The step looks at the file more often than the session. It can end before the session looks again: that is a stop too."""
    made = session(dict(T1="until STOP"), tick_s=1.0)
    when_they_run(tmp_path, 1, (tmp_path / STOP).touch)
    assert not made.run(["T1"]) and made.said[-1] == "the session ends in T1: there is a file STOP", made.said


def test_t_unx_245_a_step_that_crashes_leaves_no_process(monkeypatch, session, tmp_path):
    """A camera process can hold its camera after a crash of its step. A program that is not of this session stays."""
    monkeypatch.setattr(fast_session, "ALONE_S", 0.3)
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env={**os.environ, SESSION: "1"})
    try:
        made = session(dict(T1="crashes"))
        assert not made.run(["T1", "T2"]) and parts_that_ran(tmp_path) == ["T1"], made.said
        step, child = json.loads((tmp_path / "processes.json").read_text())
        assert not runs(step) and not runs(child), "the process that the step started still runs"
        text = made.said[-1]  # on Windows it names more processes: the launcher and the real Python
        assert "T1 ended, but process" in text and f"process {child}" in text and "still run" not in text, made.said
        assert other.poll() is None and made.not_done == ["T1"]
        assert fast_session.of_this_session()[0] == []
    finally:
        other.kill()
        other.wait(30)


def test_t_unx_245_a_process_that_ends_by_itself_after_its_step(monkeypatch, session, tmp_path):
    """For example a camera process that closes its camera because its app is gone: it is not ended by force."""
    looks = []
    monkeypatch.setattr(fast_session, "of_this_session", lambda: looks.append(1) or (([psutil.Process()] if len(looks) < 3 else []), 2))
    monkeypatch.setattr(psutil.Process, "kill", lambda process: pytest.fail("ended by force"))
    made = session()
    assert made.run(["T1"]) and len(looks) == 3, made.said
    assert "the system does not show 2 Python processes, so a process of T1 can still run among them" in made.said, made.said


def test_t_unx_245_a_process_that_the_system_does_not_show(monkeypatch):
    def denied():
        raise psutil.AccessDenied(1)
    now = psutil.Process().create_time() + 1
    names = [("python.exe", denied, now), ("Python 3.13", denied, now), ("explorer.exe", denied, now), ("python3", dict, now), ("python3", denied, 0.0)]
    monkeypatch.setattr(psutil, "process_iter", lambda: [
        SimpleNamespace(pid=-1, name=lambda name=name: name, environ=environ, create_time=lambda at=at: at) for name, environ, at in names])
    assert fast_session.of_this_session() == ([], 2), "only the Python processes that started after this session count"


def test_t_unx_245_the_output_of_a_process_that_stays(monkeypatch, session, tmp_path):
    """On Windows a process that still runs can hold its .out file. The log must name the process and the file."""
    def held(source, target):
        assert any("process 7 of T1 still runs" in text for text in made.said), "the log names the process first"
        raise PermissionError(13, "another program uses the file")
    monkeypatch.setattr(fast_session, "end_by_force", lambda children: (["T1"], ["process 7"]))
    monkeypatch.setattr(fast_session.shutil, "move", held)
    made = session()
    assert not made.run(["T1"]) and "These still run: process 7." in made.said[-1], made.said
    lines = [text for text in made.said if "the output of T1 stays in" in text]
    assert len(lines) == 1 and "PermissionError" in lines[0], made.said
    Path(lines[0].split(" stays in ")[1].split(": PermissionError")[0]).unlink()


def test_t_unx_245_a_session_that_does_not_let_a_step_look(monkeypatch, tmp_path):
    """The step must still see the file STOP: unknown is not gone."""
    def denied(process):
        raise psutil.AccessDenied(process.pid)
    monkeypatch.setattr(psutil.Process, "status", denied)
    assert not gone(psutil.Process())
    ended = threading.Event()
    monkeypatch.setattr(fast_session._thread, "interrupt_main", ended.set)
    monkeypatch.setattr(signal, "getsignal", lambda number: signal.default_int_handler)
    threading.Thread(target=interrupt_at, args=(tmp_path / STOP, psutil.Process()), daemon=True).start()
    assert not ended.wait(0.8), "nothing asked for the end"
    (tmp_path / STOP).touch()
    assert ended.wait(10)


def test_t_unx_245_a_process_that_stays_after_the_end_by_force(monkeypatch):
    """For example a process whose call into a driver never comes back: the text must name it."""
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        with monkeypatch.context() as broken:
            broken.setattr(psutil.Process, "kill", lambda process: None)
            parts, still = end_by_force({"T1": child}, limit_s=0.3)
        assert parts == ["T1"] and f"process {child.pid}" in still
        assert end_by_force({"T1": child}) == (["T1"], []) and child.poll() is not None
        assert end_by_force({"T1": child}) == ([], []), "it ended before"
    finally:
        child.kill()
        child.wait(30)


def test_t_unx_245_a_stop_of_a_camera_holds_for_each_later_step(session, tmp_path):
    made = session(dict(T1="stops"))
    assert not made.run(["T1", "T2"]) and parts_that_ran(tmp_path) == ["T1"], made.said
    assert "the session ends before T2: part T1 stopped: x" in made.said[-1], made.said


@pytest.mark.skipif(sys.platform == "win32", reason="os.kill gives no Ctrl-C to one process there")
def test_t_unx_245_ctrl_c(session, handlers, tmp_path):
    made = session(dict(T1="until STOP"))
    when_they_run(tmp_path, 1, lambda: os.kill(os.getpid(), signal.SIGINT))
    assert not made.run(["T1", "T2"]) and made.said[-1] == "the session ends in T1: Ctrl-C", made.said
    assert (tmp_path / STOP).exists() and parts_that_ran(tmp_path) == ["T1"], "the step got the end from the file"
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_t_unx_245_the_tree(tmp_path):
    def git(*arguments):
        return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a", "-c", "core.hooksPath=none", *arguments], cwd=tmp_path, check=True,
                              capture_output=True, text=True).stdout.strip()
    git("init")
    (tmp_path / "a").write_text("1")
    git("add", "a")
    git("commit", "-m", "a")
    head = git("rev-parse", "HEAD")
    refuse_wrong_tree(head, tmp_path)
    refuse_wrong_tree(head[:8], tmp_path)
    for commit in ("", head[:4], "0" * 40):
        with pytest.raises(Refused, match="not at the commit"):
            refuse_wrong_tree(commit, tmp_path)
    (tmp_path / "b").write_text("1")
    with pytest.raises(Refused, match=r"is not clean: \?\? b"):
        refuse_wrong_tree(head, tmp_path)


def test_t_unx_245_no_git(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(Refused, match="git does not start.*install Git"):
        refuse_wrong_tree("abcdef0", tmp_path)


# ----- T-UNX-246: P0, the profile and one step process -----

@pytest.fixture
def calm(monkeypatch, has_a_part, tmp_path):
    """The lock and the restore files of the machine go to the folder of the test, and `/tmp` can be a file system in memory."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(restore_run, "machine_store", lambda: tmp_path / STORE)
    monkeypatch.delenv("SKELLYCAM_HARDWARE_CAMERAS", raising=False)
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial", "SKELLYCAM_HARDWARE_HOLD"):
        monkeypatch.delenv(name, raising=False)
    for module in {run_linux, run_platform.here()}:
        monkeypatch.setattr(module, "file_system", lambda place, mounts=None: "a disk")
        monkeypatch.setattr(module, "on_ac_power", lambda: True)
    monkeypatch.setattr(fast_session, "missing_tools", lambda: [])


@pytest.mark.parametrize("read, text", [
    (dict(error="FileNotFoundError"), "Node.js does not read a recording (FileNotFoundError): install Node.js 26.13.1"),
    (dict(state="complete", frameCount=0), None)])
def test_t_unx_246_p0_tries_each_tool(monkeypatch, has_a_part, tmp_path, read, text):
    monkeypatch.setattr(night_run, "player_reads", lambda folder, limit_s: read)
    monkeypatch.setattr(run_platform.here(), "system_lines", lambda since_s: [])
    found = fast_session.missing_tools()
    assert len(found) == (text is not None) and all(text in one for one in found), found
    monkeypatch.setattr(fast_run, "DECODE", "raise SystemExit(3)")
    monkeypatch.setenv("PATH", str(tmp_path))
    found = [one for one in fast_session.missing_tools() if "Node.js" not in one]
    assert len(found) == 2 and all(part in one for part, one in zip(("the decoder", "install Git"), found)), found
    monkeypatch.setattr(run_platform.here(), "STEP_MODULE", "skellycam.no_such_module")
    module, = fast_session.missing_tools()
    assert "skellycam.no_such_module" in module and "uv sync --frozen" in module, module


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_t_unx_246_the_reader_reads_an_empty_folder(tmp_path):
    read = night_run.player_reads(tmp_path)
    assert (read.get("error"), read["frameCount"], read["cameras"]) == (None, 0, []), read


def test_t_unx_246_p0_with_the_real_tools(monkeypatch, has_a_part, handlers, tmp_path, capsys):
    """The command `p0` as a person starts it, on this computer: the real calls of the system, the real tools and the real Node.js. The other tests
    replace a part of them. It opens no camera. The locks go to the folder of the test."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    for name in ("SKELLYCAM_HARDWARE_CAMERAS", "OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(name, raising=False)
    if run_platform.here().file_system(tmp_path) in (None, "tmpfs", "ramfs"):
        monkeypatch.setattr(run_platform.here(), "file_system", lambda place, mounts=None: "a disk")
    code, text = fast_session.main([str(tmp_path / "runs"), "p0"]), capsys.readouterr().out
    assert code in (0, 2) and "No camera is opened" in text and "The cameras that are plugged in:" in text, text
    if shutil.which("node"):
        assert "The tools of the steps work: Node.js, git, the decoder and each package." in text, text
    else:
        assert code == 2 and "Node.js does not read a recording (FileNotFoundError): install Node.js 26.13.1" in text, text


def test_t_unx_246_a_missing_tool_refuses_the_start(monkeypatch, on_windows, calm, tmp_path, capsys):  # noqa: F811
    monkeypatch.setattr(fast_session, "missing_tools", lambda: ["install Node.js"])
    assert "install Node.js" in p0(on_windows, tmp_path, None) and "The tools of the steps work" not in capsys.readouterr().out
    monkeypatch.setattr(fast_session, "missing_tools", lambda: [])
    assert "install Node.js" not in p0(on_windows, tmp_path, None) and "The tools of the steps work" in capsys.readouterr().out


@pytest.mark.parametrize("program", ["p0", "the summary", "the late images"])
def test_t_unx_246_a_camera_name_through_a_pipe(monkeypatch, on_windows, calm, tmp_path, program):  # noqa: F811
    """Python writes to a pipe on Windows in the code page, for example cp1252, which does not have each letter of a camera name."""
    name = "\u30ab\u30e1\u30e9"
    monkeypatch.setattr(run_platform.here(), "real_system", lambda: on_windows)
    if sys.platform != "win32":
        monkeypatch.setattr(run_platform.here(), "lock", run_linux.lock)
    monkeypatch.setattr(fast_session, "places_here", lambda folder: places_here(folder, "win32"))
    monkeypatch.setattr(run_platform.here(), "product_text", lambda camera: name)
    monkeypatch.setattr(fast_run, "markdown", lambda results: name)
    monkeypatch.setattr(late_images, "table", lambda results: name)
    pipe = io.TextIOWrapper(io.BytesIO(), encoding="cp1252", write_through=True)
    monkeypatch.setattr(sys, "stdout", pipe)
    if program == "p0":
        assert main([str(tmp_path / "results"), "p0"]) == 2
    else:
        (fast_run if program == "the summary" else late_images).main(["r.jsonl"])
    assert "\\u30ab\\u30e1\\u30e9" in pipe.buffer.getvalue().decode("cp1252")


def test_t_unx_246_p0_on_windows_and_the_profile(monkeypatch, on_windows, calm, tmp_path, capsys):  # noqa: F811
    monkeypatch.setattr(run_platform.here(), "real_system", lambda: on_windows)
    if sys.platform != "win32":
        monkeypatch.setattr(run_platform.here(), "lock", run_linux.lock)
    monkeypatch.setattr(fast_session, "places_here", lambda folder: places_here(folder, "win32"))
    folder = tmp_path / "results"
    assert main([str(folder), "p0"]) == 2
    text = capsys.readouterr().out
    assert "2-1: 1532:0e05 at 5000 Mbit/s, the Kiyo Pro, which this suite never opens" in text and "are not confirmed" in text, text
    assert "A long run ends when" in text and "This system does not measure: the images that the driver lost" in text, text
    profile = json.loads((folder / FOUND).read_text())
    found = profile["cameras"]
    assert profile["machine"] == "" and [entry["label"] for entry in found] == ["Global-Shutter", "main-AR0234", "second-AR0234", "OV9281"]
    assert places_here(folder, "win32") is None and places_here(folder, "linux") == ("laptop", LAPTOP_LINUX)
    assert main([str(folder), "confirm"]) == 2 and "a name" in capsys.readouterr().out, "a person must name the machine"
    profile["machine"] = "laptop"
    found[0]["usb_id"] = "1532:0e05"
    (folder / FOUND).write_text(json.dumps(profile))
    assert main([str(folder), "confirm"]) == 2 and not (folder / PROFILE).exists(), "the Kiyo Pro is in no profile"
    found[0]["usb_id"] = "32e4:5234"
    (folder / FOUND).write_text(json.dumps(profile))
    assert main([str(folder), "confirm"]) == 0
    machine, places = places_here(folder, "win32")
    assert machine == "laptop"
    assert [place.port for place in places] == ["2-3.4", "1-18", "1-17", "1-2"]
    monkeypatch.setattr(fast_run, "PLACES", {place.label: place for place in places})
    capsys.readouterr()
    assert p0(on_windows, folder, places) == []
    monkeypatch.setattr(run_platform.here(), "on_ac_power", lambda: False)
    monkeypatch.setattr(run_platform.here(), "thermal_zones", lambda: {})
    gone = FakeWindows({port: more for port, more in CAMERAS.items() if port != "1-2"})
    assert p0(gone, folder, places) == ["the computer runs on its battery", "OV9281 is not at 1-2. Found there: no camera"]
    assert "NO LONG RUN CAN START. Windows gives no thermal zone" in capsys.readouterr().out


@pytest.mark.parametrize("arguments", [["T1", "--commit", "abcdef0"], ["p0"], ["confirm"], []])
def test_t_unx_246_a_system_with_no_part_is_refused(monkeypatch, tmp_path, capsys, arguments):
    """On macOS this is the real state. On Linux and Windows the test takes the part away."""
    monkeypatch.delitem(run_platform.MODULES, sys.platform, raising=False)
    assert main([str(tmp_path / "results"), *arguments]) == 2
    text = capsys.readouterr().out
    assert f"it opened no camera: the runs on the real cameras have no part for the system {sys.platform}" in text, text
    assert "Linux and Windows only" in text and "certify" in text and not (tmp_path / "results").exists(), text


@ON_LINUX
def test_t_unx_246_the_command(monkeypatch, calm, handlers, tmp_path, capsys):
    folder, ran = tmp_path / "results", []
    monkeypatch.setattr(run_linux, "real_system", FastHub)
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)
    monkeypatch.setattr(run_linux, "zones_near_a_trip", lambda: [])
    monkeypatch.setattr(run_linux, "stay_awake", contextlib.nullcontext)
    monkeypatch.setattr(fast_session, "refuse_wrong_tree", lambda commit: ran.append(commit) or "abcdef0123")
    monkeypatch.setattr(fast_session.Session, "run", lambda self, steps: ran.append(steps) or True)
    folder.mkdir()
    (folder / STOP).touch()
    assert main([str(folder), "--commit", "abcdef0"]) == 0, capsys.readouterr().out
    assert ran == ["abcdef0", ["T1", "T2", "T3", "T4", "T5", "F1", "F2", "F3", "F4", "F5", "C4", "C5"]] and not (folder / STOP).exists()
    assert "the session starts at the commit abcdef0" in (folder / "session.log").read_text()
    assert main([str(folder), "T9"]) == 2 and "no step T9" in capsys.readouterr().out
    for name, text in (("session", "another session"), ("first", "a step of an earlier session"), ("second", "a step of an earlier session")):
        with machine_lock(name):
            assert main([str(folder), "T1", "--commit", "abcdef0"]) == 2
            out = capsys.readouterr().out
            assert text in out and f"process {os.getpid()}" in out, "a person must know which process hangs"
    monkeypatch.setenv("OneDrive", str(tmp_path))
    assert main([str(folder), "T1", "--commit", "abcdef0"]) == 2 and "OneDrive" in capsys.readouterr().out
    assert [one for one in ran if one != "abcdef0"] == [["T1", "T2", "T3", "T4", "T5", "F1", "F2", "F3", "F4", "F5", "C4", "C5"]], "a refused start runs nothing"


@ON_LINUX
@pytest.mark.parametrize("how, code, kind", [
    (lambda: [], 0, None), (lambda: ["a problem"], 1, None), (Refused("no"), 2, "refused"), (hub_run.Stopped("x"), 3, None), (EndedByPerson("x"), 4, None)])
def test_t_unx_246_one_step_process(monkeypatch, calm, handlers, tmp_path, capsys, how, code, kind):
    asked = []

    def run_step(app, system, found, facts, files, step):
        asked.append((app, sorted(found.allowed), step))
        if isinstance(how, BaseException):
            raise how
        return how()
    monkeypatch.setattr(run_linux, "real_system", FastHub)
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)
    monkeypatch.setattr(run_linux, "guarded_app", lambda monkeypatch, system, allowed: SimpleNamespace(allowed=allowed, manager=SimpleNamespace()))
    monkeypatch.setattr(run_linux, "refuse_when_in_use", lambda system, found, proc: None)
    monkeypatch.setattr(fast_run.shutil, "disk_usage", lambda folder: SimpleNamespace(free=112 * 10**9))
    monkeypatch.setattr(fast_run, "run_step", run_step)
    monkeypatch.setattr(fast_session, "interrupt_at", lambda *_: None)
    monkeypatch.setenv("SKELLYCAM_HARDWARE_RESULTS", str(tmp_path / "results.jsonl"))
    assert run_one(tmp_path, "T1") == code, capsys.readouterr().out
    (app, ports, step), = asked
    assert app.manager.restore_store == tmp_path / STORE, "a dead run must leave the values of before"
    assert app.allowed == {"2-3": "32e4:5234", "2-2": "1bcf:2d50", "2-4": "1bcf:2d50", "1-1": "1bcf:2cd1"} and ports == sorted(app.allowed) and step == "T1"
    assert [entry["kind"] for entry in entries_of(tmp_path / "results.jsonl")] == ([kind] if kind else [])
    assert "The log: " in capsys.readouterr().out
    with machine_lock("first"):  # another step process that still runs
        assert run_one(tmp_path, "T1") == 2 and len(asked) == 1


def test_t_unx_246_a_step_process_can_start_camera_processes(monkeypatch, has_a_part, tmp_path):
    """The real step process, as the session starts it. The conftest of pytest sets "spawn" for each test, and a step has no pytest: with "fork", the
    app refuses each camera. The process ends before it looks for a camera."""
    for name in ("TMPDIR", "TEMP", "TMP"):  # the lock of the step
        monkeypatch.setenv(name, str(tmp_path))
    code = ("import multiprocessing, runpy, sys\nfrom skellycam.tests.capture import hub_corrupt_run\n"
            "def refuse(environ):\n    print('the start method:', multiprocessing.get_start_method())\n    raise hub_corrupt_run.Refused('a test')\n"
            "hub_corrupt_run.refuse_held = refuse\n"
            f"sys.argv = sys.argv[1:]\nrunpy.run_module({fast_session.MODULE!r}, run_name='__main__', alter_sys=True)")
    child = start(tmp_path, tmp_path / "results.jsonl", "T1", tmp_path / "a.out", lambda folder, part: [
        sys.executable, "-c", code, "fast_session", str(folder), "--part", part])
    assert child.wait(120) == 2, (tmp_path / "a.out").read_text(encoding="utf-8")
    assert "the start method: spawn" in (tmp_path / "a.out").read_text(encoding="utf-8")


def test_t_unx_246_the_file_stop_is_one_ctrl_c(tmp_path):
    """In a process of its own: a Ctrl-C of this one would end pytest. While the step ignores a Ctrl-C, it waits."""
    code = ("import pathlib, signal, sys, threading, time\nfrom skellycam.tests.capture.fast_session import interrupt_at\n"
            "stop = pathlib.Path(sys.argv[1])\nsignal.signal(signal.SIGINT, signal.SIG_IGN)\n"
            "threading.Thread(target=interrupt_at, args=(stop,), daemon=True).start()\nstop.touch()\ntime.sleep(1.2)\nprint('not cut')\n"
            "signal.signal(signal.SIGINT, signal.default_int_handler)\ntry:\n    for _ in range(100):\n        time.sleep(0.1)\nexcept KeyboardInterrupt:\n"
            "    print('one')\ntime.sleep(1.2)\nprint('end')")
    done = subprocess.run([sys.executable, "-c", code, str(tmp_path / STOP)], capture_output=True, text=True, timeout=120)
    assert done.stdout.split("\n")[-4:-1] == ["not cut", "one", "end"], (done.stdout, done.stderr[-2000:])


def test_t_unx_246_the_results_folder(tmp_path):
    files = Files(tmp_path / "results.jsonl", tmp_path / "session.log")
    files.log("a")
    assert (tmp_path / "session.log").read_text().endswith(" a\n") and not finished(tmp_path / "results.jsonl", "T1")


def test_t_unx_246_a_step_ends_when_its_session_is_gone(has_a_part, tmp_path):
    """The close of the console, a logoff of the shell or an end by force of the session gives no file STOP. On Linux the dead session here
    is a zombie, because nobody waits for it. The Ctrl-C of `interrupt_main` does not cut a `sleep`: it comes after it. So the step here waits in
    short sleeps, as the loop of a recording does."""
    code = ("import pathlib, signal, subprocess, sys, threading, time\nimport psutil\nfrom skellycam.tests.capture.fast_session import interrupt_at\n"
            "signal.signal(signal.SIGINT, signal.default_int_handler)\nsession = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "threading.Thread(target=interrupt_at, args=(pathlib.Path(sys.argv[1]), psutil.Process(session.pid)), daemon=True).start()\n"
            "time.sleep(1.2)\nprint('runs')\nsession.kill()\ntry:\n    for _ in range(300):\n        time.sleep(0.1)\nexcept KeyboardInterrupt:\n    print('ends')")
    done = subprocess.run([sys.executable, "-c", code, str(tmp_path / STOP)], capture_output=True, text=True, timeout=120)
    assert done.stdout.split()[-2:] == ["runs", "ends"], (done.stdout, done.stderr[-2000:])


# ----- T-UNX-247: a run that died left changed controls -----

def left(folder, name="a"):
    (folder / STORE).mkdir(exist_ok=True)
    (folder / STORE / f"{name}.json").write_text("{}")


def test_t_unx_247_the_restore_comes_before_each_step(session, tmp_path):
    left(tmp_path)
    made = session()
    assert made.run(["T1"]) and parts_that_ran(tmp_path) == ["restore", "T1"], made.said
    assert any("the controls of these cameras are back" in text for text in made.said), made.said
    assert session().run(["T2"]) and parts_that_ran(tmp_path) == ["restore", "T1", "T2"], "with no such file, no camera opens for it"


def test_t_unx_247_the_restore_also_runs_after_a_run_with_no_end(session, tmp_path):
    """The run died, so a person must clear its part. The controls go back before that."""
    Files(tmp_path / "results.jsonl", test=fast_run.TEST).record(part="F1", kind="cameras")
    left(tmp_path)
    made = session()
    assert not made.run(["T1"]) and parts_that_ran(tmp_path) == ["F1", "restore"], made.said
    assert "part F1 has no end line" in made.said[-1] and not list((tmp_path / STORE).glob("*.json")), made.said


def test_t_unx_247_a_new_folder_sees_the_restore_files_of_the_old_one(session, tmp_path):
    """After a new checkout the old folder is refused. The run that died in it left its files in one place for the machine."""
    left(tmp_path)
    other = tmp_path / "the next commit"
    other.mkdir()
    made = session(folder=other)
    assert made.run(["T1"]) and parts_that_ran(other) == ["restore", "T1"] and not list((tmp_path / STORE).glob("*.json")), made.said


def test_t_unx_247_the_place_of_the_restore_files(calm, tmp_path):
    assert Session(tmp_path / "a", print).store == Session(tmp_path / "b", print).store == tmp_path / STORE


def test_t_unx_247_the_place_is_not_that_of_the_app():
    """The files of the app can be of cameras that this suite never opens."""
    place = restore_run.machine_store()
    assert place.name == STORE and place.parent == default_folder().parent and place != default_folder()


def test_t_unx_247_a_camera_whose_controls_are_not_back_blocks_nothing(session, tmp_path):
    left(tmp_path)
    made = session()

    def command(folder, part, real=made.command):
        if part != "restore":
            return real(folder, part)
        code = ("import sys\nfrom pathlib import Path\nfrom skellycam.tests.capture.hub_run import Files\n"
                "Files(Path(sys.argv[1]) / 'results.jsonl', test='T-UNX-221').record(part='restore', kind='restored', cameras=['b'], dropped=['c'], "
                "not_back={'a': ['a.json']}, why={'a': 'open-failed'}, others=0)")
        return [sys.executable, "-c", code, str(folder)]
    made.command = command
    assert made.run(["T1"]) and parts_that_ran(tmp_path) == ["T1"], made.said
    text = "\n".join(made.said)
    assert "the controls of these cameras are back: b" in text and "no step opens these cameras: a (open-failed)" in text, text
    assert "the record of these cameras was not used" in text and "c" in text, text
    results = tmp_path / "results.jsonl"
    assert cameras_not_back(results, tmp_path / STORE) == {"a"} == cameras_not_back(tmp_path / "results-b.jsonl", tmp_path / STORE)
    (tmp_path / STORE / "a.json").unlink()
    assert cameras_not_back(results, tmp_path / STORE) == set()


@pytest.mark.parametrize("how, text", [("refused", "the restore did not do its work"), ("stopped before", "part T1 stopped: a camera hangs")])
def test_t_unx_247_no_step_runs_with_changed_controls(session, tmp_path, how, text):
    left(tmp_path)
    if how == "stopped before":  # a camera that hangs gets no call
        Files(tmp_path / "results.jsonl", test=fast_run.TEST).record(part="T1", kind="stopped", reason="a camera hangs")
    made = session(dict(restore=how))
    assert not made.run(["T1"]) and text in made.said[-1], made.said
    assert "T1" not in parts_that_ran(tmp_path) and list((tmp_path / STORE).glob("*.json"))


@pytest.mark.parametrize("case", ["good", "a small mode only", "it cannot open", "a damaged file", "a file of an equal camera",
                                  "it holds other values"])
def test_t_unx_247_the_restore_run_sets_the_values_of_before(monkeypatch, on_windows, tmp_path, case):  # noqa: F811
    """The product keeps the values of before. After a kill, `RestoreRun` opens the camera and closes it."""
    store = tmp_path / STORE
    factory = FakeSourceFactory([FakeScript(controls=AUTO_BEFORE, keeps_controls=True)] * 2, clock=VirtualClock())
    dead, other = factory.camera_ids[:2]
    first = server(monkeypatch, factory, store)
    try:
        open_all(first)
        stall_all(first)
    finally:
        end_server(first)
    path, second = file_of(store, factory, dead), file_of(store, factory, other)
    second.unlink()  # only one camera has a file
    if case == "a damaged file":
        path.write_text("{not json")
    elif case == "a file of an equal camera":  # its key is that of another port
        second.with_name("c" * 64 + ".json").write_text(json.dumps(dict(version=2, vendor_id=0xFEED, product_id=1)))
    assert exposure(factory, dead) == [False, -7]
    if case == "it holds other values":  # a person or a replug changed them, so the product drops the record at the open
        factory.logs[dead].device_controls["exposure"][1:] = [False, -9]
    monkeypatch.setattr(hub_run, "end_children", lambda: ([], []))
    monkeypatch.setattr(capture_source, "FRAME_LOG_ROWS", capture_source.FRAME_LOG_ROWS)
    app = server(monkeypatch, factory, store)
    if case == "a small mode only":
        monkeypatch.setattr(restore_run, "least_mode", lambda modes: None)
    if case == "it cannot open":
        make = app.manager.source_factory

        def broken(config):
            source = make(config)

            def refuse(request):
                raise CaptureFailure("open", "no such mode")
            source.open = refuse
            return source
        app.manager.source_factory = broken

    def close_dict_arrives(loop):  # a camera process flushes its last diagnostics before it ends; a thread does not
        end = time.monotonic() + 2.0
        while app.group_or_none() and app.group_or_none().diagnostics(loop.camera_id).get("t_close_ms") is None and time.monotonic() < end:
            time.sleep(0.005)
    monkeypatch.setattr("skellycam.core.camera.capture.camera_loop.CameraLoop._flush_diagnostics", close_dict_arrives)
    infos = {info.camera_id: info for info in factory.device_infos()}
    cameras = [hub_run.HubCamera(label=label, camera_id=camera_id, usb_id=f"{infos[camera_id].vendor_id:04x}:{infos[camera_id].product_id:04x}",
                                 port=label, usb3=True, path="", meta_path=None, alt_path=None, reserved={})
               for label, camera_id in (("a", dead), ("b", other))]
    files = Files(tmp_path / "results.jsonl", test=fast_run.TEST)
    problems = hub_run.run_part(app, on_windows, hub_run.HubSet("none", cameras, {}), files, "restore", kernel=lambda since: [],
                                make=lambda *arguments, **options: RestoreRun(*arguments, store=store, gap_s=0.0, limit_s=20.0, **options))
    lines = entries_of(files.results)
    done, = [line for line in lines if line["kind"] == "restored"]
    opened = [list(line["cameras"]) for line in lines if line["kind"] == "request"]
    assert problems == [] and not [line for line in lines if line["kind"] == "stopped"], lines
    if case == "a damaged file":
        assert (done["cameras"], done["dropped"], done["not_back"], opened) == ([], ["a"], {}, []), "a dropped record is no restore"
    elif case == "it holds other values":
        assert (done["cameras"], done["dropped"], done["not_back"], opened) == ([], ["a"], {}, [["a"]]), "nothing was set back"
        assert exposure(factory, dead) == [False, -9] and not path.exists()
    elif case == "it cannot open":
        assert (done["cameras"], done["dropped"], done["not_back"]) == ([], [], {"a": [path.name]}) and done["why"]["a"], done
        assert path.exists(), "the next start tries again"
    else:
        assert exposure(factory, dead) == [True, -6] and not path.exists()
        assert (done["cameras"], done["dropped"], opened) == (["a"], [], [["a"]]), "the other camera did not open"
        assert set(done["not_back"]) == ({"b"} if case == "a file of an equal camera" else set()), done


# ----- T-UNX-248: one folder has one machine, one system and one commit -----

RUN = dict(system="win32", machine="laptop", commit="abcdef0123", profile="0011", mode="usual")


def test_t_unx_248_a_folder_of_another_run_is_refused(tmp_path):
    folder = tmp_path / "results"
    folder.mkdir()
    refuse_another_run(folder, RUN)
    files = Files(folder / "results.jsonl", test=fast_run.TEST)
    files.record(kind="session", **RUN)
    files.record(kind="trial", part="T1")
    refuse_another_run(folder, RUN)
    for key, other in (("system", "linux"), ("machine", "desktop"), ("commit", "9" * 40), ("profile", "0022"), ("mode", "dark")):
        with pytest.raises(Refused) as reason:
            refuse_another_run(folder, {**RUN, key: other})
        assert f"the {key} {RUN[key]}" in str(reason.value) and f"{other[:8]}" in str(reason.value), reason.value
        assert str(tmp_path) in str(reason.value), "it names a folder to use"
    assert "- the session: win32, laptop, commit abcdef0123" in fast_run.markdown(folder / "results.jsonl")


@pytest.mark.parametrize("free_gb, texts", [
    (300.0, ["F1: 30 min", "F2: 30 min", "F5: 30 min"]), (60.0, ["F1: 25 min", "F2: 2 x 8 min", "F5: 2 x 12 min"]),
    (45.0, ["F1: 2 x 14 min", "F2: it does not start: too little free space", "F5: it does not start"])])
def test_t_unx_253_the_length_of_each_long_run(monkeypatch, tmp_path, free_gb, texts):
    monkeypatch.setattr(fast_run, "free_of", lambda folder: int(free_gb * 1e9))
    assert fast_session.lengths(tmp_path) == [], "no trial ran yet"
    write(tmp_path / "results.jsonl", trial("T1", mb_s=20.0), trial("T2", mb_s=60.0), trial("T5A", mb_s=35.0))
    assert [text[:2] for text in fast_session.lengths(tmp_path)] == ["F1", "F2"], "F5 needs the trials of both apps"
    write(tmp_path / "results-b.jsonl", trial("T5B", mb_s=8.0))
    found = fast_session.lengths(tmp_path)
    assert len(found) == 3 and all(text in one for text, one in zip(texts, found)), found


@ON_LINUX
def test_t_unx_253_a_session_with_a_dark_screen(monkeypatch, calm, handlers, tmp_path, capsys):
    ran, asked, after, known = [], [], [300], [True]
    monkeypatch.setattr(run_linux, "real_system", FastHub)
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)
    monkeypatch.setattr(run_linux, "zones_near_a_trip", lambda: [])
    monkeypatch.setattr(run_linux, "stay_awake", lambda screen_on: asked.append(screen_on) or contextlib.nullcontext())
    monkeypatch.setattr(run_linux, "screen_off_after", lambda: after[0])
    monkeypatch.setattr(run_linux, "screen_on", lambda: known[0])
    monkeypatch.setattr(fast_session, "refuse_wrong_tree", lambda commit: "abcdef0123")
    monkeypatch.setattr(fast_session.Session, "run", lambda self, steps: ran.append(steps) or True)
    lit, dark = tmp_path / "lit", tmp_path / "dark"
    assert main([str(lit), "T1", "--commit", "abcdef0"]) == 0 and main([str(dark), "--dark", "--commit", "abcdef0"]) == 0, capsys.readouterr().out
    assert asked == [True, False] and ran == [["T1"], ["T2", "T5", "T4", "F2", "F5", "F4"]]
    assert "The screen may go off: after 5 min with no input" in capsys.readouterr().out
    assert [entries_of(folder / "results.jsonl")[0]["mode"] for folder in (lit, dark)] == ["usual", "dark"]
    assert ", dark, the screen may go off" in fast_run.markdown(dark / "results.jsonl")
    assert main([str(lit), "--dark", "--commit", "abcdef0"]) == 2 and "the mode usual, not dark" in capsys.readouterr().out
    after[0] = 600
    assert main([str(dark), "p0", "--dark"]) == 2 and "off only after 10 min" in capsys.readouterr().out
    after[0] = None  # Linux reads no setting. On Windows, it is a reason
    assert main([str(dark), "p0", "--dark"]) == 0 and "at a time that is not known" in capsys.readouterr().out
    monkeypatch.setattr(run_linux, "TELLS_SCREEN_TIME", True)
    assert main([str(dark), "p0", "--dark"]) == 2 and "does not tell when it turns the screen off" in capsys.readouterr().out
    monkeypatch.setattr(run_linux, "TELLS_SCREEN_TIME", False)
    after[0] = 0
    assert main([str(dark), "p0", "--dark"]) == 2 and "never turns the screen off" in capsys.readouterr().out
    assert main([str(lit), "p0"]) == 0, "the setting has no effect on the usual session"
    after[0], known[0] = 300, None
    assert main([str(dark), "p0", "--dark"]) == 2 and "does not tell if the screen is on" in capsys.readouterr().out
    assert len(ran) == 2, "a refused start runs nothing"


def test_t_unx_248_an_old_folder_stays_readable_and_gets_no_new_step(tmp_path):
    Files(tmp_path / "results-b.jsonl", test=fast_run.TEST).record(kind="end", part="T5B", problems=[], seconds=60.0)
    with pytest.raises(Refused, match="do not tell the system, the machine and the commit"):
        refuse_another_run(tmp_path, RUN)
    assert "- T5B: ended after 60 s" in fast_run.markdown(tmp_path / "results.jsonl")


def test_t_unx_248_a_refused_step_is_not_done(session, tmp_path):
    made = session(dict(T1="refused"))
    good = made.command
    made.command = lambda folder, part: [sys.executable, "-c", "raise SystemExit(2)"] if part == "T1" else good(folder, part)
    assert made.run(["T1", "T2"]) and made.not_done == ["T1"], made.said


def test_t_unx_248_a_step_with_no_recording_is_not_done(session):
    """No camera started. That is a problem of the step, with the code 1, as a recording with a lost image. The session must not say "each step ran"."""
    made = session(dict(T1="no camera", F1="no recording"))
    assert made.run(["T1", "T2", "F1"]) and made.not_done == ["T1", "F1"], made.said


@ON_LINUX
@pytest.mark.parametrize("whole, not_done, code, text", [
    (True, [], 0, "each step ran and ended"), (True, ["T1", "F2"], 1, "these steps did not do their work: T1, F2"), (False, [], 1, "the session ended early")])
def test_t_unx_248_the_exit_code(monkeypatch, calm, handlers, tmp_path, whole, not_done, code, text):
    monkeypatch.setattr(run_linux, "real_system", FastHub)
    monkeypatch.setattr(run_linux, "package_temperature", lambda: 50.0)
    monkeypatch.setattr(run_linux, "zones_near_a_trip", lambda: [])
    monkeypatch.setattr(run_linux, "stay_awake", contextlib.nullcontext)
    monkeypatch.setattr(fast_session, "refuse_wrong_tree", lambda commit: "abcdef0123")

    def run(self, steps):
        self.not_done = not_done
        return whole
    monkeypatch.setattr(fast_session.Session, "run", run)
    folder = tmp_path / "results"
    assert main([str(folder), "--commit", "abcdef0"]) == code and text in (folder / "session.log").read_text()
    line, = entries_of(folder / "results.jsonl")
    assert (line["kind"], line["system"], line["machine"], line["commit"]) == ("session", sys.platform, "laptop", "abcdef0123") and line["profile"]

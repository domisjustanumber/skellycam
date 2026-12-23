"""The dry run of `check_v4l2_record_priority.py` (ADR-YJ9T) on the V4L2 fake. No test opens a camera."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # also for the `spawn` children: they get `sys.path`
import check_v4l2_record_priority as check  # noqa: E402

from skellycam.core.camera.capture.source import ControlValue  # noqa: E402

CAMERA = ["--port", "3-1", "--usb-id", "046d:085c"]


@pytest.fixture
def dry_run(monkeypatch, tmp_path):
    monkeypatch.setattr(check, "_dry", None)

    def run(*more, camera=CAMERA):
        log = tmp_path / "check.log"
        result = check.main([*camera, "--log", str(log), "--dry-run", *more])
        return result, log.read_text(encoding="utf-8") if log.exists() else ""
    return run


def in_order(text, *parts):
    at = 0
    for part in parts:
        at = text.index(part, at) + len(part)  # each one after the one before it


def test_the_parts_a_to_e(dry_run):
    result, text = dry_run()
    assert result == 0, text
    in_order(text, "a: S_FMT of the metadata node under the lock", "got: EBUSY", "a: S_FMT of the metadata node with no lock",
             "b: an own live set", "c: G_PRIORITY", "got: 3", "c: S_EXT_CTRLS", "got: EBUSY", "next: close the source",
             "d: G_PRIORITY", "with no lock", "s in auto", "s in manual", "PASSED part a-e")
    assert "SIGKILL" not in text and not check._dry.handles
    controls = check._dry.cameras[0].controls
    assert {ident: one.value for ident, one in controls.items() if ident in check.AUTO_IDS} == {
        check.abi.CID_EXPOSURE_AUTO: 3, check.abi.CID_AUTOGAIN: 1, check.abi.CID_FOCUS_AUTO: 1,
        check.abi.CID_EXPOSURE_AUTO_PRIORITY: 1}  # the last one: the product does not put it back (4.3.7), the check does
    in_order(text, "next: write down each control", "0x9a0903=1/", "a: open the video node", "pts_frames", "s in manual",
             "e: the lock, the metadata node and the kind of the time stamps", "'ts_kind': 'camera'", "pts_frames",
             "read each control again", "next: set 0x9a0903 to 1", "that are not as before: []", "PASSED")


def test_the_part_f_puts_the_values_back(dry_run):
    result, text = dry_run("--part", "f")
    assert result == 0, text
    in_order(text, "write down each control", "f: SIGKILL", "the alternate setting goes to 0", "after the kill",
             "read each control again", "next: set ", "PASSED part f")
    assert "a: open" not in text and not check._dry.handles
    controls = check._dry.cameras[0].controls
    assert [controls[ident].value for ident in (check.abi.CID_EXPOSURE_AUTO, check.abi.CID_AUTOGAIN, check.abi.CID_GAIN,
                                                check.abi.CID_EXPOSURE_AUTO_PRIORITY)] == [3, 1, 64, 1]


@pytest.mark.parametrize("camera, reason", [
    (["--port", "3-1", "--usb-id", "1532:0E05"], "never opens the Razer Kiyo Pro"),
    (["--port", "3-1", "--usb-id", "046d:0843"], "0 cameras with the USB id 046d:0843 are at the port 3-1"),
    (["--port", "3-2", "--usb-id", "046d:085c"], "0 cameras"), (["--port", "3-1", "--usb-id", "C922"], "is no USB id")])
def test_a_wrong_camera_is_refused(dry_run, capsys, camera, reason):
    result, text = dry_run(camera=camera)
    assert result == 2 and reason in capsys.readouterr().out and text == ""
    assert check._dry is None or check._dry.calls == []


def test_a_camera_that_is_swapped_during_the_run_is_not_opened(dry_run, monkeypatch):
    part_a = check.Check.part_a

    def swapped(self):
        part_a(self)
        check._dry.files["/sys/bus/usb/devices/3-1/idProduct"] = "0e05"
        for name in [name for name in check._dry.files if name.endswith("/idProduct")]:
            check._dry.files[name] = "0e05"
        check._dry.calls.clear()
    monkeypatch.setattr(check.Check, "part_a", swapped)
    result, text = dry_run()
    assert result == 1 and "STOPPED" in text and check._dry.calls == [], text


def test_the_first_wrong_answer_stops_the_run(dry_run, monkeypatch):
    """No lock in b: no other process sets a control, and the source is closed."""
    monkeypatch.setattr(check.V4L2Source, "_take_priority", check.NoLock._take_priority)
    result, text = dry_run()
    assert result == 1 and "STOPPED: Stopped: b: the lock" in text and "c: " not in text and not check._dry.handles, text


def test_a_false_warning_stops_the_run(dry_run, monkeypatch):
    real, reads = check.V4L2Source.set_controls, []

    def moves(self, changes):
        state = real(self, changes)
        reads.append(1)
        return {**state, "gain": ControlValue(present=True, auto=False, value=len(reads))}
    monkeypatch.setattr(check.NoLock, "set_controls", moves, raising=False)
    result, text = dry_run()
    assert result == 1 and "STOPPED: Stopped: e: a false warning" in text and not check._dry.handles, text


def settings(system):
    return {ident: control.value for ident, control in system.cameras[0].controls.items()}


def as_before(system, before):
    camera = system.cameras[0]
    return (settings(system) == before and not system.handles and not any(node.streaming for node in system.nodes.values())
            and system.highest_priority(camera) != check.RECORD)


@pytest.fixture
def quick(monkeypatch):
    """A run of about half a second: too short for the stamps of the camera, which are not the subject here. No line waits
    for the disk."""
    monkeypatch.setattr(os, "fsync", lambda number: None)
    for name, seconds in dict(STREAM_S=1.0, NO_LOCK_S=1.0, NEW_OPEN_S=0.5, CONTROL_READ_INTERVAL_S=0.6).items():
        monkeypatch.setattr(check, name, seconds)
    real = check.V4L2Source.diagnostics
    monkeypatch.setattr(check.V4L2Source, "diagnostics", lambda self: {**real(self), "ts_kind": "camera",
                                                                       "ts_kind_reason": "fit"})


@pytest.mark.parametrize("start", ["auto", "manual"])
@pytest.mark.parametrize("part", ["a-e", "f"])
@pytest.mark.parametrize("kind", ["exception", "signals"])
def test_a_stop_at_each_line_of_the_log_leaves_each_control_as_before(monkeypatch, tmp_path, quick, kind, part, start):
    """`signals`: SIGTERM at that line, and SIGINT or SIGHUP at each later line, also in the restore."""
    real, at, bad = check.Files.log, [0, 0], []
    others = [signal.SIGINT, signal.SIGHUP]

    def log(self, text):
        real(self, text)
        at[0] += 1
        if kind == "exception" and at[0] == at[1]:
            raise check.Stopped("the test")
        if kind == "signals" and at[0] >= at[1] and text[:6] not in ("PASSED", "STOPPE"):  # the run is over at these two
            assert callable(signal.getsignal(signal.SIGTERM)) and signal.getsignal(signal.SIGTERM) is not signal.SIG_DFL
            os.kill(os.getpid(), signal.SIGTERM if at[0] == at[1] else others[at[0] % 2])
    monkeypatch.setattr(check.Files, "log", log)
    while at[0] >= at[1]:  # until a run has fewer lines than the line of the stop
        at[:] = [0, at[1] + 1]
        monkeypatch.setattr(check, "_dry", None)
        system = check.dry_system()
        controls = system.cameras[0].controls
        if start == "manual":
            controls[check.abi.CID_EXPOSURE_AUTO].value = 1
            controls[check.abi.CID_EXPOSURE_ABSOLUTE].flags, controls[check.abi.CID_EXPOSURE_ABSOLUTE].value = 0, 100
            controls[check.abi.CID_AUTOGAIN].value = controls[check.abi.CID_FOCUS_AUTO].value = 0
            controls[check.abi.CID_FOCUS_ABSOLUTE].flags = 0
        before, path = settings(system), tmp_path / f"{at[1]}.log"
        result = check.main([*CAMERA, "--log", str(path), "--dry-run", "--part", part])
        text = path.read_text(encoding="utf-8")
        system.feeder.stop.set()
        if not as_before(system, before) or (result == 0) != ("PASSED" in text):
            bad.append((at[1], result, {f"{ident:#x}": (before[ident], value) for ident, value in settings(system).items()
                                        if before[ident] != value}, text[-900:]))
    assert not bad, f"{len(bad)} of {at[1]} stops: {bad[0]}"
    assert result == 0 and at[1] > 40, (at, text)


@pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGHUP, signal.SIGINT])
def test_a_signal_to_the_program_puts_the_controls_back(tmp_path, number):
    log = tmp_path / "check.log"
    run = subprocess.Popen([sys.executable, "-B", check.__file__, *CAMERA, "--log", str(log), "--dry-run"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        end = time.monotonic() + 60
        while "s in manual" not in (log.read_text(encoding="utf-8") if log.exists() else ""):
            assert time.monotonic() < end and run.poll() is None
            time.sleep(0.05)
        time.sleep(1.0)
        run.send_signal(number)
        out = run.communicate(timeout=30)[0]
    finally:
        run.kill()
    text = log.read_text(encoding="utf-8")
    assert run.returncode == 1 and "STOPPED: see" in out and "Traceback" not in out, out
    in_order(text, f"STOPPED: Stopped: the signal {signal.Signals(number).name}", "close the source after the stop",
             "read each control again", "next: set 0x9a0902 to 250", "next: set 0x9a0901 to 3", "next: set 0x9a0903 to 1",
             "that are not as before: []")


def test_a_set_that_fails_in_the_restore_is_done_again(dry_run, monkeypatch):
    real, seen = check.Raw.set, []

    def fails_once(self, ident, value):
        seen.append(ident)
        if ident == check.abi.CID_EXPOSURE_AUTO_PRIORITY and seen.count(ident) == 1:
            raise OSError(5, "the camera does not answer")
        return real(self, ident, value)
    monkeypatch.setattr(check.Raw, "set", fails_once)
    result, text = dry_run()
    assert result == 0 and settings(check._dry)[check.abi.CID_EXPOSURE_AUTO_PRIORITY] == 1, text
    in_order(text, "that are not as before: ['0x9a0903']", "that are not as before: []", "PASSED")


def test_a_restore_that_cannot_run_is_no_pass(dry_run, monkeypatch):
    """The alternate setting stays: the restore opens no node, and the log has the old values."""
    monkeypatch.setattr(check.Check, "part_e", lambda self, share: setattr(self, "alternate_setting", lambda: "3"))
    real = check.Check.wait_for
    monkeypatch.setattr(check.Check, "wait_for", lambda self, read, wanted, limit_s: real(self, read, wanted, 0.1))
    result, text = dry_run()
    assert result == 1 and "PASSED" not in text and not check._dry.handles
    in_order(text, "the alternate setting is 3, so the restore opens no node", "NOT each control is as before. The old values",
             "0x9a0903=1/", "STOPPED: a control is not as before")


def test_a_value_that_an_auto_mode_moves_is_no_failure(dry_run, monkeypatch):
    """The exposure value of a camera in auto exposure reads another value each time."""
    real, reads = check.Raw.controls, []

    def moves(self, *idents):
        found = real(self, *idents)
        reads.append(1)
        ident = check.abi.CID_EXPOSURE_ABSOLUTE
        if ident in found:
            found[ident] = (300 + len(reads), found[ident][1])
        return found
    monkeypatch.setattr(check.Raw, "controls", moves)
    result, text = dry_run("--part", "f")
    assert result == 0 and "that an auto mode can move: ['0x9a0902']" in text, text


def test_the_children_get_no_stop_signal():
    """A terminal sends Ctrl+C and SIGHUP to the whole group. The restore needs its process."""
    raw = check.RawChild(check.dry_system, "3-1", "046d:085c")
    try:
        for number in check.STOP_SIGNALS:
            os.kill(raw.process.pid, number)
        time.sleep(0.2)
        assert raw.do("open", "video") == "ok"
    finally:
        raw.end()
    assert raw.process.exitcode == 0 and not signal.pthread_sigmask(signal.SIG_BLOCK, []) & set(check.STOP_SIGNALS)


@pytest.mark.parametrize("worse", [
    lambda data: dict(pts_frames=data["pts_frames"] - 3, pts_missing=data["pts_missing"] + 3),
    lambda data: dict(frames=data["frames"] + 40)])  # the first fit comes 40 frames later
def test_worse_stamps_than_with_no_lock_stop_the_run(dry_run, monkeypatch, worse):
    real = check.V4L2Source.diagnostics

    def with_lock(self):
        data = real(self)
        return data if isinstance(self, check.NoLock) else {**data, **worse(data)}
    monkeypatch.setattr(check.V4L2Source, "diagnostics", with_lock)
    result, text = dry_run()
    assert result == 1 and "STOPPED: Stopped: e: the part of the frames with a PTS" in text, text


def test_a_program_that_has_the_node_open_stops_the_run(dry_run, monkeypatch):
    monkeypatch.setattr(check.Check, "programs", lambda self: 1)
    result, text = dry_run()
    assert result == 1 and "a: " not in text and check._dry.calls == [], text


def test_the_two_child_processes(monkeypatch):
    """Each child has its own fake, so only its answers and its end are tested. The camera process ends by SIGKILL."""
    raw = check.RawChild(check.dry_system, "3-1", "046d:085c")
    try:
        assert [raw.do("open", "video"), raw.do("priority"), raw.do("take_record"), raw.do("priority")] == ["ok", 2, "ok", 3]
        assert raw.do("set", 0x1234, 1) == "EINVAL"
    finally:
        raw.end()
    assert raw.process.exitcode == 0
    camera = check.Child(check._camera_child, check.dry_system, "3-1", "046d:085c")
    assert camera.answer(40) == dict(priority_record=True, meta_node=True, fail_code=None)
    camera.process.kill()
    camera.process.join(5)
    assert camera.process.exitcode == -9
    monkeypatch.setattr(check, "ANSWER_LIMIT_S", 20.0)
    camera = check.Child(check._camera_child, check.dry_system, "3-1", "046d:085c")
    camera.answer(40)
    camera.end()  # a check that stops: the process closes its source and ends
    assert camera.process.exitcode == 0

"""The dry run of `check_v4l2_record_priority.py` (ADR-YJ9T) on the V4L2 fake. No test opens a camera."""

import sys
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
        check.abi.CID_EXPOSURE_AUTO_PRIORITY: 0}  # the last one: the product does not put it back (4.3.7)


def test_the_part_f_puts_the_values_back(dry_run):
    result, text = dry_run("--part", "f")
    assert result == 0, text
    in_order(text, "write down each control", "f: SIGKILL", "the alternate setting goes to 0", "after the kill", "f: put ",
             "PASSED part f")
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
    assert result == 1 and "STOPPED: b: the lock" in text and "c: " not in text and not check._dry.handles, text


def test_a_false_warning_stops_the_run(dry_run, monkeypatch):
    real, reads = check.V4L2Source.set_controls, []

    def moves(self, changes):
        state = real(self, changes)
        reads.append(1)
        return {**state, "gain": ControlValue(present=True, auto=False, value=len(reads))}
    monkeypatch.setattr(check.NoLock, "set_controls", moves, raising=False)
    result, text = dry_run()
    assert result == 1 and "STOPPED: e: a false warning" in text and not check._dry.handles, text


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

"""T-CERT-598 and T-CERT-605: the restore record on disk of a certify run (specs/certify.md 9.5, specs/unix-capture.md
4.7.1; Q1686, ADR-3SRH).

Fakes only, no real camera. The runs use the session child and real camera processes. A fake camera keeps its controls
in a file, so it keeps them after the end of its process, as a real camera does.
"""
import dataclasses
import json
import os
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from skellycam.core.camera.capture import restore_store
from skellycam.core.camera.capture.source import CaptureFailure, ControlValue
from skellycam.core.certify import phase_g, run
from skellycam.tests.capture.capture_session import CaptureApp
from skellycam.tests.capture.test_restore_store import AUTO_BEFORE, file_of, open_all
from skellycam.tests.certify.ctrl_c_child import Fakes, RecordingSource
from skellycam.tests.certify.test_certify import good, paths
from skellycam.tests.certify.test_certify_ctrl_c import a_unit

FOUND = [True, -6]  # the exposure of the person: auto on
BEFORE = {"exposure": {"auto": True, "value": -6}}
RECORD = {"names": ["exposure"], "before": {"exposure": [True, True, -6]}, "set": {"exposure": [False, -7]}, "ask": {}}


class _KeepsControls(RecordingSource):
    @property
    def device(self):
        return Path(self.folder) / "device.json"

    def open(self, request):
        if self.device.exists():
            self.script = dataclasses.replace(self.script, controls=tuple(
                (name, *values) for name, values in json.loads(self.device.read_text(encoding="utf-8")).items()))
        return super().open(request)

    def set_controls(self, changes):
        state = super().set_controls(changes)
        if changes:
            self.device.write_text(json.dumps(self._controls), encoding="utf-8")
        return state


def _fakes(tmp_path):
    return Fakes([good(controls=AUTO_BEFORE)], source_class=_KeepsControls, folder=str(tmp_path), warm_up_frames=20)


def _check(tmp_path, factory, progress=None):
    return run.run("quick", progress, devices=factory.device_infos(), source_factory=factory, **paths(tmp_path))


def _exposure(tmp_path):
    return json.loads((tmp_path / "device.json").read_text(encoding="utf-8"))["exposure"][1:]


def _kill_the_camera_process(killed):
    """A progress callback: at the start of the take step, just before the take, it kills each camera process (a child of
    the session child)."""
    def progress(message):
        if (message.get("step") or {}).get("name") == "group:take:finished" and not killed:
            for process in psutil.Process().children(recursive=True):
                if process.ppid() != os.getpid() and "spawn_main" in " ".join(process.cmdline()):
                    process.kill()
                    killed.append(process.pid)
    return progress


def _entry(folder, factory):
    """An entry on disk, as a camera process that was killed leaves it: its path and the pair for phase G."""
    path = file_of(folder, factory, factory.camera_ids[0])
    restore_store.write_entry(folder, dict(key=path.stem, vendor_id=0xFEED, product_id=0), RECORD)
    return path, (str(folder), path.stem)


@pytest.mark.certify_slow
def test_t_cert_598_the_app_restores_a_camera_that_a_check_left_changed(monkeypatch, tmp_path):
    """T-CERT-598: a camera process of a run is killed after a control change and before its close. The camera keeps the
    exposure of the check. The next open by the manager of the app takes the exposure of the person from the file, its
    close restores it, and the file goes. The file names no camera."""
    factory, folder, killed = _fakes(tmp_path), tmp_path / restore_store.FOLDER_NAME, []
    camera_id = factory.camera_ids[0]
    report = _check(tmp_path, factory, _kill_the_camera_process(killed))
    assert len(killed) == 1 and [c["reason"] for c in report["cleanup"]] == ["camera-wedged"], (killed, report["cleanup"])
    assert _exposure(tmp_path)[0] is False, "the check did not change the control, so the test shows nothing"
    entry = file_of(folder, factory, camera_id)
    assert entry.exists(), "no restore record on disk"
    text = entry.read_text(encoding="utf-8")
    assert json.loads(text)["record"]["before"]["exposure"] == [True, *FOUND]
    assert not any(clear in text for clear in (camera_id, factory.device_infos()[0].name, "usb#")), text
    app = CaptureApp(monkeypatch, factory, restore_store=folder)
    try:
        open_all(app)
    finally:
        app.close()
    assert _exposure(tmp_path) == FOUND
    assert [path.name for path in folder.iterdir()] == [restore_store.SALT_NAME]


@pytest.mark.certify_slow
def test_t_cert_598_a_check_restores_a_camera_that_the_app_left_changed(tmp_path):
    """T-CERT-598: the entry is on disk before the check, and the camera holds the exposure of the app. The check takes the
    exposure of the person as its "before" value, its close restores it, and a check that ends well leaves no file."""
    factory, folder = _fakes(tmp_path), tmp_path / restore_store.FOLDER_NAME
    _entry(folder, factory)
    controls = {name: values for name, *values in AUTO_BEFORE} | {"exposure": [True, False, -7]}
    (tmp_path / "device.json").write_text(json.dumps(controls), encoding="utf-8")
    report = _check(tmp_path, factory)
    assert report["cleanup"] == [] and not [c for c in report["checks"] if c["result"] == "fail"]
    assert _exposure(tmp_path) == FOUND
    assert [path.name for path in folder.iterdir()] == [restore_store.SALT_NAME]


@pytest.mark.certify_slow
def test_t_cert_598_a_folder_that_cannot_be_written_does_not_fail_the_check(tmp_path):
    """T-CERT-598: a file is in the place of the folder. The check runs, and the close restores the camera."""
    (tmp_path / restore_store.FOLDER_NAME).write_text("a file", encoding="utf-8")
    factory = _fakes(tmp_path)
    report = _check(tmp_path, factory)
    assert report["cleanup"] == [] and not [c for c in report["checks"] if c["result"] == "fail"]
    assert _exposure(tmp_path) == FOUND


def test_t_cert_605_phase_g_removes_the_record_of_a_camera_that_it_restored(tmp_path):
    """T-CERT-605: a stop with no clean end, a real phase G child. The entry goes: else a later open with exactly the
    value of the check, set by the person in another program, would take it for a leftover of the check."""
    factory = _fakes(tmp_path)
    path, _ = _entry(tmp_path, factory)
    unit = a_unit(factory.device_infos()[0])
    facts, cleanup = dict(touched=[unit.label], before={unit.label: BEFORE}, release={}), []
    context = SimpleNamespace(cameras=[dict(label=unit.label, name="Fake")])
    phase_g._phase_g(context, [unit], facts, "cancelled", {unit.label}, False, factory, None, cleanup, [], str(tmp_path))
    assert cleanup == [] and _exposure(tmp_path) == FOUND
    assert not path.exists()


@pytest.mark.parametrize("now, after, state", [([True, -6], None, "healthy"), ([False, -7], [True, -6], "restored"),
                                               ([False, -7], [False, -7], "not-restored"), (None, None, None)])
def test_t_cert_605_the_record_stays_when_phase_g_did_not_restore(tmp_path, now, after, state):
    """T-CERT-605: the entry goes while the camera is open, and only after a good result. It stays after a restore that
    failed and after an open that failed (`now` None): the next use of the camera repairs it."""
    path, pair = _entry(tmp_path, _fakes(tmp_path))
    at_close = []

    def opens(request):
        if now is None:
            raise CaptureFailure("open", "no camera")
    source = SimpleNamespace(open=opens, close=lambda restore: at_close.append(path.exists()),
                             set_controls=lambda changes: {"exposure": ControlValue(True, *(after if changes else now))})
    if now is None:
        with pytest.raises(CaptureFailure):
            phase_g.recheck(source, None, BEFORE, pair)
        assert path.exists()
        return
    assert phase_g.recheck(source, None, BEFORE, pair) == state
    assert at_close == [state == "not-restored"] and path.exists() == at_close[0]


def test_t_cert_605_the_record_stays_when_a_control_cannot_be_read(tmp_path):
    """T-CERT-605: phase G cannot read the exposure, so it does not know that the camera has the "before" value. The
    result stays `healthy` as before, but the entry stays: it is the only copy of the value of the person."""
    path, pair = _entry(tmp_path, _fakes(tmp_path))
    source = SimpleNamespace(open=lambda request: None, close=lambda restore: None,
                             set_controls=lambda changes: {"exposure": ControlValue(False, False, None)})
    assert phase_g.recheck(source, None, BEFORE, pair) == "healthy" and path.exists()


UNKNOWN = {"auto": False, "value": None}  # what the diagnostics give for a control that the camera did not have
ABSENT = ControlValue(False, False, None)


@pytest.mark.parametrize("before, now, asks, stays", [
    pytest.param(UNKNOWN, ABSENT, None, False, id="no focus on the camera"),
    pytest.param(UNKNOWN, ControlValue(True, True, 30), None, True, id="focus was not readable before"),
    pytest.param({"auto": True, "value": 30}, ABSENT, None, True, id="focus is not readable now"),
    pytest.param({"auto": True, "value": None}, ControlValue(True, False, 30), [True, None], False, id="auto, no value"),
])
def test_t_cert_605_a_control_with_no_known_value_is_never_set(tmp_path, before, now, asks, stays):
    """T-CERT-605: phase G sets the exposure back in each case. It never sets a control whose state before the run is
    not known: a manual ask with no value turns auto focus off. The entry of a camera with no focus goes; it stays
    when the focus is readable only before or only now."""
    path, pair = _entry(tmp_path, _fakes(tmp_path))
    camera, asked = {"exposure": ControlValue(True, False, -7), "focus": now}, {}

    def set_controls(changes):
        for name, setting in changes.items():
            asked[name] = [setting.auto, setting.value]
            value = camera[name].value if setting.value is None else setting.value
            camera[name] = ControlValue(True, setting.auto, value)
        return dict(camera)
    source = SimpleNamespace(open=lambda request: None, close=lambda restore: None, set_controls=set_controls)
    assert phase_g.recheck(source, None, {**BEFORE, "focus": before}, pair) == "restored"
    assert asked == {"exposure": FOUND} | ({"focus": asks} if asks else {})
    assert path.exists() == stays

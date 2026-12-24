"""T-UNX-155 and T-UNX-156 (specs/unix-capture.md): the V4L2 source at a quick close of the app during a camera check
(specs/certify.md 9.3.2 rule 4). On the V4L2 fake: no test opens a real camera.
"""

import contextlib
import json
import multiprocessing
import os
import sys
import time
from multiprocessing import util
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from skellycam.core.camera import camera_worker
from skellycam.core.camera.capture import bounded
from skellycam.core.camera.capture.v4l2 import abi
from skellycam.core.camera.capture.v4l2.source import V4L2Source
from skellycam.core.camera_group.camera_group_ipc import CameraGroupIPC
from skellycam.tests.capture.fake_v4l2 import OtherProgram
from skellycam.tests.capture.test_v4l2_shared_loop import V4L2AppFactory, gray_of
from skellycam.tests.capture_timings.loop_harness import VClock, make_loop
from skellycam.utilities.check_main_processs_heartbeat import HEARTBEAT_INTERVAL_SECONDS, HEARTBEAT_TIMEOUT_SECONDS

STATE_LIMIT_S = 120.0  # the start of three processes on a slow test machine
HOLD_LIMIT_S = 4.0  # under the 5 s of a bounded call (A-13): a hold is no hang
SESSION_END_S = 3.0  # as `QUICK_S` of test_certify_app_close.py
# The last beat came at most one interval before the kill. An end before this time comes from the kill flag
BEFORE_THE_HEARTBEAT_S = HEARTBEAT_TIMEOUT_SECONDS - HEARTBEAT_INTERVAL_SECONDS


class _Ipc(SimpleNamespace):
    """The stop rules of the product on the flags of a test."""
    should_continue = property(CameraGroupIPC.should_continue.fget)
    running = property(CameraGroupIPC.running.fget)


@pytest.mark.parametrize("stop", ["kill flag", "group flag", "camera flag", "no heartbeat"])
def test_t_unx_156_a_stop_in_the_start_opens_no_node(monkeypatch, stop):
    """T-UNX-156 (certify.md 9.3.2 rule 4): the stop comes while the loop makes its source. The source then sends no call
    to a node, also not in its close."""
    factory = V4L2AppFactory()
    system = factory.system()
    source = V4L2Source(system=system)
    loop = make_loop(monkeypatch, VClock(), source)
    flags = dict(shutdown_camera_group_flag=SimpleNamespace(value=False), global_kill_flag=SimpleNamespace(value=False),
                 heartbeat_timestamp=multiprocessing.Value("d", time.perf_counter(), lock=False))
    loop.ipc = _Ipc(**{name: value for name, value in vars(loop.ipc).items() if name not in ("should_continue", "running")},
                    **flags)
    loop.source, loop.started, loop.ring_writer = None, False, None
    loop.camera_id = factory.camera_ids[0]  # the camera of the fake: with no read of the stop, the source finds and opens it

    def stop_in_the_start(config):
        assert loop.ipc.should_continue and loop.status.state == "starting"
        if stop == "no heartbeat":
            flags["heartbeat_timestamp"].value = 0.0
        else:
            {"kill flag": flags["global_kill_flag"], "group flag": flags["shutdown_camera_group_flag"],
             "camera flag": loop.status.should_close}[stop].value = True
        return source
    loop.source_factory = stop_in_the_start
    loop.run()
    assert system.calls == [], "a node was opened after the stop"
    assert loop.source is source
    assert loop.status.closed.value and not loop.status.connected.value
    failure = loop.status.info_dict().get("failure")
    if stop == "no heartbeat":  # the one stop with a reason: the server is gone and set no flag
        assert loop.status.state == "failed" and failure["reason"] == "lost the server's heartbeat", failure
    else:
        assert failure is None


def test_t_cert_597_the_v4l2_source_gets_no_limit_at_the_death_of_its_caller(monkeypatch):
    """T-CERT-597 (certify.md 9.3.2 rule 5): the V4L2 source restores its controls, so no limit ends its process hard."""
    monkeypatch.setattr(bounded, "end_with_caller", lambda *args, **kwargs: pytest.fail("a limit for the V4L2 source"))
    monkeypatch.setattr(camera_worker, "select_capture_source", lambda: "v4l2")
    camera_worker._limit_a_hung_opencv_call(None, SimpleNamespace())


# ----- a real run of a check, whose main process is killed -----

def _write(path: Path, **data) -> None:
    """The whole file at once: another process reads it when it exists."""
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data), encoding="utf-8")
    os.replace(part, path)


def _controls(camera) -> dict:
    return {str(ident): control.value for ident, control in camera.controls.items()}


MENU, EXPOSURE, AUTO_GAIN = (str(ident) for ident in (abi.CID_EXPOSURE_AUTO, abi.CID_EXPOSURE_ABSOLUTE, abi.CID_AUTOGAIN))
BEFORE_NATIVE = 100  # the exposure of a camera that a person set to manual: the app sets another value at each open


def _set_by_a_person(camera) -> None:
    camera.controls[abi.CID_EXPOSURE_AUTO].value = abi.EXPOSURE_MANUAL
    camera.controls[abi.CID_EXPOSURE_ABSOLUTE].value, camera.controls[abi.CID_EXPOSURE_ABSOLUTE].flags = BEFORE_NATIVE, 0


class ClosingFactory(V4L2AppFactory):
    """The camera process writes in `folder`: its pid; the state of the fake after the close of the source; and a line at
    its normal exit. With `hold` it stops at one place of its start until the test writes the file `go`. `manual`: the
    exposure of the camera is manual before the open, else the camera is in its own auto exposure."""

    def __init__(self, folder, hold, manual):
        super().__init__(gray=gray_of)
        self.folder, self.hold, self.manual = folder, hold, manual

    def _wait_for_go(self):
        folder = Path(self.folder)
        _write(folder / "holds.json")
        deadline = time.monotonic() + HOLD_LIMIT_S
        while not (folder / "go").exists():
            if time.monotonic() > deadline:
                raise RuntimeError(f"no `go` in {HOLD_LIMIT_S:g} s")
            time.sleep(0.005)

    def _hold_at(self, system, call, skip):
        """`skip`: how many calls of that name pass before the hold."""
        def before():
            if skip:
                self._hold_at(system, call, skip - 1)
            else:
                self._wait_for_go()
        system.before_call[call] = before

    def __call__(self, config):
        folder = Path(self.folder)
        _write(folder / "camera.json", pid=os.getpid())
        source = super().__call__(config)
        system = self.systems[config.camera_id]
        camera, close = system.cameras[0], source.close
        if self.manual:
            _set_by_a_person(camera)
        before = _controls(camera)
        if self.hold == "before the open":
            self._wait_for_go()
        elif self.hold == "in the open":  # the metadata node streams, the lock and `STREAMON` of the video node come next
            self._hold_at(system, "S_PRIORITY", skip=0)
        elif self.hold == "in the control sets":  # the exposure is manual, the next set has the gain
            self._hold_at(system, "S_EXT_CTRLS", skip=1)

        def recorded_close(restore=True, keep=()):
            at_close = _controls(camera)
            close(restore, keep)
            state = dict(restore=restore, before=before, at_close=at_close, after=_controls(camera), handles=len(system.handles),
                         streams=[name for name, node in system.nodes.items() if node.streaming],
                         priority=system.highest_priority(camera), calls=list(system.calls), closed_at=time.time())
            other = OtherProgram(system, camera)
            _write(folder / "closed.json", **state, lock_of_another_program=other.take_the_lock())
        source.close = recorded_close
        util.Finalize(None, lambda: _write(folder / "exit.json"), exitpriority=0)  # not at a kill or a hard end
        return source


def _check(factory, folder):
    """The main process of a check: one quick run with the V4L2 fake in a real camera process."""
    from skellycam.core.certify import run
    from skellycam.tests.certify.test_certify import paths
    from skellycam.tests.certify.test_certify_focus_stops import _as_the_test_fixtures
    _as_the_test_fixtures()

    def progress(message):
        with open(Path(folder) / "steps.txt", "a", encoding="utf-8") as out:
            out.write(f"{(message.get('step') or {}).get('name')}\n")
    run.run("quick", progress, devices=factory.device_infos(), source_factory=factory, **paths(Path(folder)))


def _lives(process) -> bool:
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def _until(condition, limit_s, what):
    deadline = time.monotonic() + limit_s
    while not condition():
        assert time.monotonic() < deadline, f"no {what} in {limit_s:g} s"
        time.sleep(0.01)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.alone  # Q1584: the camera must close in 9 s of real time, before the heartbeat limit ends its loop too
@pytest.mark.parametrize("where", ["in the take", "before the open", "in the open", "in the control sets"])
def test_t_unx_155_the_camera_process_restores_and_frees_the_camera(tmp_path, where):
    """T-UNX-155 (certify.md 9.3.2 rule 4), real processes: the main process of a check is killed. The session child sets
    the kill flag and ends at once. The camera process then ends by itself. A camera that streams, or that is in its start,
    gets its controls back, and it is free. A camera process that did not open its camera yet opens no node.

    The holds end only after the death of the session child. So the camera process then reads the kill flag from its own map
    of the shared memory."""
    in_start = where != "in the take"
    manual = where == "in the control sets"
    factory = ClosingFactory(str(tmp_path), hold=where if in_start else None, manual=manual)
    main = multiprocessing.get_context("spawn").Process(target=_check, args=(factory, str(tmp_path)))
    main.start()
    steps, own = tmp_path / "steps.txt", []
    reached = ((tmp_path / "holds.json").exists if in_start else
               lambda: steps.exists() and "group:take:finished" in steps.read_text(encoding="utf-8"))
    try:
        _until(reached, STATE_LIMIT_S, f"state {where!r}")
        camera = psutil.Process(_read(tmp_path / "camera.json")["pid"])
        session = psutil.Process(camera.ppid())
        own = [session, camera]
        assert session.ppid() == main.pid
        killed_at, killed = time.time(), time.monotonic()
        main.kill()
        _until(lambda: not _lives(session), SESSION_END_S, "end of the session child")
        if in_start:
            assert _lives(camera) and not (tmp_path / "closed.json").exists()
            if sys.platform == "linux":
                links = [os.readlink(link) for link in Path(f"/proc/{camera.pid}/fd").iterdir() if link.is_symlink()]
                assert [link for link in links if "/pym-" in link], links  # the file of the shared values: its own handle
            (tmp_path / "go").touch()
        _until(lambda: not _lives(camera), BEFORE_THE_HEARTBEAT_S - (time.monotonic() - killed) + 1.0,
               "end of the camera process")
    finally:
        main.kill()
        main.join(10)
        for process in own:
            with contextlib.suppress(psutil.Error):
                process.kill()
    closed = _read(tmp_path / "closed.json")
    assert (tmp_path / "exit.json").exists(), "the camera process ended hard"
    assert closed["closed_at"] - killed_at < BEFORE_THE_HEARTBEAT_S, closed
    if where == "before the open":
        assert closed["calls"] == []
    before, at_close, after = closed["before"], closed["at_close"], closed["after"]
    if where in ("in the take", "in the control sets"):  # the test needs changed controls
        assert at_close[MENU] == abi.EXPOSURE_MANUAL and at_close[AUTO_GAIN] == 0 != before[AUTO_GAIN], closed
        assert at_close[EXPOSURE] != before[EXPOSURE], closed
    if not manual:  # the camera sets the value itself in its own auto exposure
        assert before[MENU] == abi.EXPOSURE_APERTURE_PRIORITY
        del before[EXPOSURE], after[EXPOSURE]
    assert closed["restore"] and after == before, closed
    assert (closed["handles"], closed["streams"], closed["priority"]) == (0, [], 0), closed
    assert closed["lock_of_another_program"] == 0

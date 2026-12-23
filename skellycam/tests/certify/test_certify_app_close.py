"""T-CERT-582 to T-CERT-589: the quick close of the app during a check (specs/certify.md 9.3.2, ADR-DH4A, ADR-T66A).

Fakes only, no real camera. The main process of a check is a real process of `CheckJob`. Its child stands for the
session child: it sees the death of the main process and then needs a moment to restore the cameras.
"""
import asyncio
import contextlib
import json
import multiprocessing
import os
import threading
import time
from multiprocessing.connection import wait
from pathlib import Path
from types import SimpleNamespace

import psutil
import pytest

from skellycam.certify_app.quick_check import CheckJob, CheckManager
from skellycam.certify_app.state import CertificationPair, CertificationRun
from skellycam.core.camera.capture import bounded
from skellycam.core.certify import children, opencv_block, phase_g, session_host
from skellycam.core.ipc.process_management.managed_worker import WorkerMode
from skellycam.core.ipc.process_management.worker_registry import WorkerRegistry
from skellycam.tests.certify.test_certify import labels
from skellycam.tests.certify.test_certify_focus_stops import _caller_that_dies_in_the_step, fakes
from skellycam.tests.certify.test_certify_review import _same

QUICK_S = 3.0  # a close is quick: at most this long with a slow test machine (the product limit is 1 s)
RESTORE_S = 1.5  # the stand-in of the session child needs this long after the death of the main process


def _until(condition, seconds, what):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, f"no {what} in {seconds:g} s"
        time.sleep(0.02)


def _restores_after_the_death(folder):
    """The stand-in of the session child: it restores its cameras after the death of its caller, then it ends."""
    (Path(folder) / "child").write_text(str(os.getpid()), encoding="utf-8")
    wait([multiprocessing.parent_process().sentinel])
    time.sleep(RESTORE_S)
    (Path(folder) / "restored").write_text("", encoding="utf-8")


def _job(progress, cancel, wrap, *, folder, package):
    """The job of the main process: the `certify()` of `package` does not end at a cancel or an abandon."""
    def certify(abandon=None):
        multiprocessing.Process(target=_restores_after_the_death, args=(folder,)).start()
        progress({"package": package, "kind": "full", "state": "running", "step": None, "checks": [], "done": 0,
                  "total": 1, "seconds_left": 0})
        time.sleep(300)
    wrap(certify, package == "skellycam")()


def _manager_with_a_check(folder, package):
    flag = multiprocessing.Value("b", False)
    registry = WorkerRegistry(global_kill_flag=flag, worker_mode=WorkerMode.PROCESS)
    job = CheckJob.create(pair=None, level="full", target=_job, options=dict(folder=str(folder), package=package),
                          worker_registry=registry, global_kill_flag=flag)
    job.start()
    return CheckManager(global_kill_flag=flag, worker_registry=registry, job=job,
                        run=CertificationRun(level="full", seconds_estimate=1))


def _kill(*pids):
    for pid in pids:
        with contextlib.suppress(psutil.Error):
            psutil.Process(pid).kill()


def _child_pid(folder):
    _until(lambda: (Path(folder) / "child").exists() and (Path(folder) / "child").read_text(encoding="utf-8"), 60,
           "child of the main process")
    return int((Path(folder) / "child").read_text(encoding="utf-8"))


@contextlib.contextmanager
def _closed_app(folder, package):
    """A check that runs, and a close of the app in a thread. Gives the seconds of the close (None: longer than
    `QUICK_S`), the pid of the main process and the pid of its child."""
    manager = _manager_with_a_check(folder, package)
    main, child = manager.job.worker.pid, _child_pid(folder)
    closing = threading.Thread(target=manager.shutdown, daemon=True)
    try:
        started = time.monotonic()
        closing.start()
        closing.join(QUICK_S)
        yield None if closing.is_alive() else time.monotonic() - started, main, child
    finally:
        _kill(main, child)
        closing.join(30)


def test_t_cert_582_a_close_kills_only_the_main_process_of_a_camera_check(camapp, tmp_path):
    """T-CERT-582 (rules 1 and 2): the part of skellycam runs. The close waits for nothing: the main process is dead,
    and its child lives, restores the cameras and ends by itself."""
    with _closed_app(tmp_path, "skellycam") as (seconds, main, child):
        assert seconds is not None, f"the close took longer than {QUICK_S:g} s"
        assert not psutil.pid_exists(main)
        _until(lambda: (tmp_path / "restored").exists(), 10, "restore after the close")
        _until(lambda: not psutil.pid_exists(child), 10, "end of the child")


def test_t_cert_583_a_close_kills_the_tree_of_a_check_with_no_camera(camapp, tmp_path):
    """T-CERT-583 (rule 1): the part of another package runs. No process of the check is left, and the close does not
    wait `CANCEL_GRACE_SECONDS`."""
    with _closed_app(tmp_path, "camapp") as (seconds, main, child):
        assert seconds is not None, f"the close took longer than {QUICK_S:g} s"
        _until(lambda: not psutil.pid_exists(main) and not psutil.pid_exists(child), 1, "end of the tree")
        time.sleep(RESTORE_S)
        assert not (tmp_path / "restored").exists()


def _backend_that_dies(folder, pids):
    manager = _manager_with_a_check(folder, "skellycam")
    _child_pid(folder)
    pids.put(manager.job.worker.pid)
    time.sleep(0.5)  # the feeder thread of the queue sends the pid before the exit
    os._exit(9)


def test_t_cert_584_the_main_process_ends_at_once_when_the_backend_dies(camapp, tmp_path):
    """T-CERT-584 (rule 3): the backend dies in the part of skellycam. The main process ends at once and kills no
    child, so the child restores the cameras."""
    pids = multiprocessing.Queue()
    backend = multiprocessing.Process(target=_backend_that_dies, args=(str(tmp_path), pids))
    backend.start()
    main = pids.get(timeout=120)
    child = _child_pid(tmp_path)
    try:
        backend.join(30)
        _until(lambda: not psutil.pid_exists(main), QUICK_S, "end of the main process")
        _until(lambda: (tmp_path / "restored").exists(), 10, "restore after the death of the backend")
    finally:
        _kill(main, child)


def test_t_cert_585_end_check_makes_no_cancel_and_does_not_wait(monkeypatch):
    """T-CERT-585 (rule 2; 22.3 item 7): a check that never ends. `end_check()` calls `shutdown()` one time and makes
    no cancel and no refresh."""
    from skellycam.api import certify_checks
    calls = []
    manager = SimpleNamespace(running=True, **{name: lambda name=name: calls.append(name)
                                               for name in ("cancel", "refresh", "shutdown")})
    monkeypatch.setattr(certify_checks, "_manager", manager)

    async def ended():
        await asyncio.wait_for(certify_checks.end_check(), QUICK_S)
    with contextlib.suppress(TimeoutError):  # the calls tell the fault
        asyncio.run(ended())
    assert calls == ["shutdown"]


def test_t_cert_586_no_host_waits_for_the_cameras_of_a_check():
    """T-CERT-586 (rule 2): `camera_close_seconds` is None in each part, also in the part of skellycam: FreeMoCap then
    shows no box and does not wait longer at its close."""
    for pair, package in ((None, None), (None, "skellycam"), (None, "camapp"), (CertificationPair("ep", "gpu"), None)):
        manager = object.__new__(CheckManager)
        manager.job = object.__new__(CheckJob)
        manager.job.__dict__.update(pair=pair, package=package)
        assert manager.camera_close_seconds is None, package


def _sleeps(folder, sender):
    (Path(folder) / "child").write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(120)


def _calls_in_child(folder):
    bounded.in_child("test", "the test process", _sleeps, (folder,), limit_s=120.0, name="test child")


def test_t_cert_587_a_bounded_child_ends_at_the_death_of_its_caller(tmp_path):
    """T-CERT-587 (rule 4): the caller of `bounded.in_child` is killed. Its child, which sends no message and so never
    sees the closed pipe, ends too."""
    caller = multiprocessing.Process(target=_calls_in_child, args=(str(tmp_path),))
    caller.start()
    child = _child_pid(tmp_path)
    try:
        caller.kill()
        caller.join(10)
        _until(lambda: not psutil.pid_exists(child), QUICK_S, "end of the child")
    finally:
        _kill(child)


def _ends_with_its_caller(folder):
    (Path(folder) / "child").write_text(str(os.getpid()), encoding="utf-8")
    bounded.end_with_caller(1.0)
    time.sleep(120)


def _starts_a_child(folder):
    multiprocessing.Process(target=_ends_with_its_caller, args=(folder,)).start()
    time.sleep(120)


def test_t_cert_588_a_child_with_a_camera_gets_a_limit_at_the_death_of_its_caller(monkeypatch, tmp_path):
    """T-CERT-588 (rule 4): a child that hangs ends the given time after the death of its caller, and not before. The
    phase G child and the OpenCV probe child set that limit before they load their work."""
    caller = multiprocessing.Process(target=_starts_a_child, args=(str(tmp_path),))
    caller.start()
    child = _child_pid(tmp_path)
    try:
        caller.kill()
        killed = time.monotonic()
        _until(lambda: not psutil.pid_exists(child), 1.0 + QUICK_S, "end of the child")
        assert time.monotonic() - killed >= 0.9
    finally:
        _kill(child, caller.pid)

    calls = []
    monkeypatch.setattr(children, "_ignore_ctrl_c", lambda: None)  # it would change the handlers of the test process
    monkeypatch.setattr(bounded, "end_with_caller", lambda after_s: calls.append(after_s))
    monkeypatch.setattr(phase_g, "recheck_in_child", lambda *args: calls.append("work") or (lambda: "healthy"))
    monkeypatch.setattr(opencv_block, "opencv_in_child", lambda *args: calls.append("work"))
    children._recheck_child(None, "camera", 0, (640, 480, 30), {}, SimpleNamespace(send=lambda message: None))
    children._opencv_child(None, "camera", 0, (640, 480, 30), "msmf", None, None, None)
    assert calls == [phase_g.RECHECK_CRASH_LIMIT_S, "work", session_host.GRACE_S, "work"]


@pytest.mark.alone  # Q1584: the close limit plus 2 s of real time
@pytest.mark.parametrize("where", ["opens", "take"])
def test_t_cert_589_the_cameras_and_the_work_folder_go_after_the_kill(tmp_path, where):
    """T-CERT-589 (rules 1 and 5): a full run with one fake camera, and the main process dies 1 s into the open of the
    camera or in the take. The session child and the camera process end within `CALLER_GONE_CLOSE_S` + 2 s, and the
    session child deletes the work folder, which holds camera images."""
    factory, _ = fakes(tmp_path, 1, **(dict(open_delay_s=2.0) if where == "opens" else {}))
    (label,) = labels(factory.device_infos())
    trigger = ("begin", f"{label}:opens" if where == "opens" else "group:take:finished")
    info_path = tmp_path / "caller.json"
    caller = multiprocessing.get_context("spawn").Process(
        target=_caller_that_dies_in_the_step, args=(factory, str(tmp_path), str(info_path), trigger, 0.5))
    caller.start()
    _until(lambda: info_path.exists() or not caller.is_alive(), 180, "death of the caller")
    caller.join(30)
    info = json.loads(info_path.read_text(encoding="utf-8"))
    try:
        _until(lambda: not any(_same(k) for k in info["kids"]), session_host.CALLER_GONE_CLOSE_S + 2.0,
               "end of the processes of the check")
        assert list((tmp_path / "recordings").glob("skellycam-certify-*")) == []
    finally:
        _kill(*(k["pid"] for k in info["kids"] if _same(k)))

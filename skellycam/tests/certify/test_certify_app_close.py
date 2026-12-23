"""T-CERT-582 to T-CERT-594: the quick close of the app during a check (specs/certify.md 9.3.2, ADR-DH4A, ADR-T66A).

Fakes only, no real camera. The main process of a check is a real process of `CheckJob`. Its child stands for the
session child: it sees the death of the main process and then needs a moment to restore the cameras.
"""
import asyncio
import contextlib
import inspect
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
from fastapi import FastAPI

from skellycam.certify_app.quick_check import CheckJob, CheckManager
from skellycam.certify_app.state import CertificationPair, CertificationRun
from skellycam.core.camera.capture import bounded
from skellycam.core.certify import children, opencv_block, opencv_rate, phase_g, run, session_host
from skellycam.core.ipc.process_management.managed_worker import WorkerMode
from skellycam.core.ipc.process_management.worker_registry import WorkerRegistry
from skellycam.tests.certify.ctrl_c_child import Fakes, RecordingSource
from skellycam.tests.certify.test_certify import good, paths
from skellycam.tests.certify.test_certify_app_screens import installed, make_manager, stand_in_cameras, values_env
from skellycam.tests.certify.test_certify_focus_stops import _as_the_test_fixtures
from skellycam.tests.certify.test_certify_opencv_rate import c922_like, one_source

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
    sees the closed pipe, ends too. It keeps some seconds first, so that a mode read can end."""
    caller = multiprocessing.Process(target=_calls_in_child, args=(str(tmp_path),))
    caller.start()
    child = _child_pid(tmp_path)
    try:
        caller.kill()
        caller.join(10)
        time.sleep(2.0)
        assert psutil.pid_exists(child), "the child had no time to end its read"
        _until(lambda: not psutil.pid_exists(child), bounded.CHILD_GRACE_S - 2.0 + QUICK_S, "end of the child")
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


def test_t_cert_588_end_with_caller_does_nothing_with_no_parent(monkeypatch):
    """T-CERT-588 (rule 5): the main process of a program has no parent process: no thread starts."""
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: None)
    before = threading.enumerate()
    bounded.end_with_caller(0.0)
    assert threading.enumerate() == before


class _Opening(RecordingSource):
    """The fake says that its open started, before it waits."""

    def open(self, asked):
        self.write("opening.flag")
        return super().open(asked)


def _camera_check(factory, folder):
    """The main process of a check: one quick run with a fake camera in a real camera process."""
    _as_the_test_fixtures()

    def progress(message):
        with open(Path(folder) / "steps.txt", "a", encoding="utf-8") as out:
            out.write(f"{(message.get('step') or {}).get('name')}\n")
    run.run("quick", progress, devices=factory.device_infos(), source_factory=factory, **paths(Path(folder)))


def _tree(pid):
    with contextlib.suppress(psutil.Error):
        return psutil.Process(pid).children(recursive=True)
    return []


def _lives(process):
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


@pytest.mark.alone  # Q1584: an open of 9 s of real time, and the end of the session child within 3 s
@pytest.mark.parametrize("where", ["opens", "take", "starts"])
def test_t_cert_589_each_camera_process_restores_and_ends_after_the_kill(tmp_path, where):
    """T-CERT-589 (rules 1, 4 and 6): the main process of a real run is killed. The session child ends at once. An open
    of 9 s is longer than the 6 s after which a close of the session child kills a camera process: the camera still
    gets its restore. A camera process that just started opens no camera, or it restores it."""
    factory = Fakes([good(open_delay_s=9.0 if where == "opens" else 0.0)], source_class=_Opening,
                    folder=str(tmp_path), warm_up_frames=20)
    main = multiprocessing.get_context("spawn").Process(target=_camera_check, args=(factory, str(tmp_path)))
    main.start()
    steps, tree = tmp_path / "steps.txt", []
    reached = {"opens": lambda: (tmp_path / "opening.flag").exists(),
               "take": lambda: steps.exists() and "group:take:finished" in steps.read_text(encoding="utf-8"),
               # a grandchild of the main process that is no helper of the interpreter: the camera process
               "starts": lambda: any(p.ppid() != main.pid and "spawn_main" in " ".join(p.cmdline())
                                     for p in _tree(main.pid) if _lives(p))}[where]
    try:
        with contextlib.suppress(psutil.Error):  # a process that ends during the look: the next look finds it
            _until(reached, 120, f"state {where!r}")
        tree = _tree(main.pid)
        sessions = [p for p in tree if p.ppid() == main.pid]
        opened_before = (tmp_path / "opening.flag").exists()
        main.kill()
        deadline = time.monotonic() + QUICK_S
        while any(_lives(p) for p in sessions) and time.monotonic() < deadline:
            time.sleep(0.02)
        late = [p.pid for p in sessions if _lives(p)]  # asserted last: a lost restore is the worse fault
        _until(lambda: not any(_lives(p) for p in tree), 25, "end of the camera process")
        closes = [json.loads(path.read_text(encoding="utf-8")) for path in tmp_path.glob("close-*.json")]
        if where == "starts" and not opened_before:
            assert not (tmp_path / "opening.flag").exists(), "the camera was opened after the close of the app"
        else:
            assert [c["restored"] for c in closes] == [True], closes
        assert late == [], f"no end of the session child in {QUICK_S} s"
    finally:
        main.kill()
        _kill(*(p.pid for p in tree if _lives(p)))


def test_t_cert_590_the_session_child_only_sets_the_flag_and_ends(monkeypatch):
    """T-CERT-590 (rule 4): the caller is dead. `_watch_caller` sets the kill flag, then it ends the process. It makes
    no call of the manager: a close would kill a camera process that is still in its open."""
    calls = []

    class Ended(BaseException):
        pass

    def end(code):
        calls.append(("exit", code, kill.value))
        raise Ended

    async def close_all():
        calls.append("close")
    kill = SimpleNamespace(value=False)
    monkeypatch.setattr(session_host.os, "_exit", end)
    reader, writer = multiprocessing.Pipe(duplex=False)
    writer.close()  # `wait` gives a closed pipe at once, as the sentinel of a dead process
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    try:
        with pytest.raises(Ended):
            arguments = (SimpleNamespace(sentinel=reader), kill, SimpleNamespace(close_all_camera_groups=close_all),
                         {"loop": loop})
            watch = session_host._watch_caller  # rule 4 needs only the first two
            watch(*arguments[:len(inspect.signature(watch).parameters)])
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(5)
        loop.close()
    assert calls == [("exit", 3, True)]


def _work_folder(recordings, name, *, marked=True, age_s=3600.0):
    folder = recordings / f"skellycam-certify-{name}"
    (folder / "take").mkdir(parents=True)
    (folder / "take" / "video.mp4").write_bytes(b"0")
    if marked:
        (folder / run.MARKER).write_text("", encoding="utf-8")
    then = time.time() - age_s
    for path in [*folder.rglob("*"), folder]:
        os.utime(path, (then, then))
    return folder


def test_t_cert_591_old_work_folders_go_after_the_start_of_the_server(monkeypatch, tmp_path):
    """T-CERT-591 (rule 7; 9.5): only an old marked folder goes. The folder of a run (it holds the lock), a folder that
    a camera process still writes and a folder of the person stay."""
    recordings, checks = tmp_path / "certify", tmp_path / "camera_checks.json"
    old, mine = _work_folder(recordings, "old"), _work_folder(recordings, "mine", marked=False)
    fresh = _work_folder(recordings, "fresh")
    os.utime(fresh / "take" / "video.mp4")  # a camera process wrote now
    with contextlib.ExitStack() as stack:
        assert run._run_lock(checks, stack) is None
        run.delete_old_work_folders(recordings, checks)
        assert old.exists(), "a folder went while a run holds the lock"
    run.delete_old_work_folders(recordings, checks)
    assert (old.exists(), fresh.exists(), mine.exists()) == (False, True, True)

    # a file that does not go: the marker stays, so the next pass finds the folder again
    stuck = _work_folder(recordings, "stuck")
    with monkeypatch.context() as patch:
        patch.setattr(run.shutil, "rmtree", lambda path, ignore_errors=False, **options: None)
        run.delete_old_work_folders(recordings, checks)
    assert (stuck / run.MARKER).exists()
    then = time.time() - 3600.0
    os.utime(stuck, (then, then))
    run.delete_old_work_folders(recordings, checks)
    assert not stuck.exists()


def test_t_cert_591_the_start_of_the_server_makes_one_pass(monkeypatch, tmp_path, logging_runtime):
    """T-CERT-591 (rule 7): `certify_checks.start()` starts the pass on the recording folder of the app."""
    from skellycam.api import certify_checks
    values_env(monkeypatch, tmp_path)
    passes = []
    monkeypatch.setattr(run, "WORK_QUIET_S", 0.0)
    monkeypatch.setattr(run, "delete_old_work_folders", lambda folder: passes.append(Path(folder)))
    monkeypatch.setattr(certify_checks, "get_or_create_camera_group_manager", lambda app: stand_in_cameras())
    flag = multiprocessing.Value("b", False, lock=False)
    app = FastAPI()
    app.state.global_kill_flag = flag
    app.state.worker_registry = WorkerRegistry(global_kill_flag=flag, worker_mode=WorkerMode.THREAD)
    try:
        certify_checks.start(app)
        _until(lambda: passes, 10, "pass over the work folders")
        assert passes == [tmp_path / "certify"]
    finally:
        certify_checks.set_check_manager(None)


@pytest.mark.parametrize("broken_from", [("row", "opencv-rate:sweep"), ("row", "opencv-rate:chosen"), ("alive", None)])
def test_t_cert_592_a_broken_pipe_does_not_skip_the_restore_of_the_probe(monkeypatch, broken_from):
    """T-CERT-592 (rule 5; 10.8): the main process is dead, so each send of the probe child raises. The probe still
    restores the exposure, then closes the source one time."""
    source, factory = one_source(c922_like())
    log = factory.logs[factory.camera_ids[0]]
    at_close, sent, close = [], [], source.close

    def spy_close(*args, **kwargs):
        at_close.append(source._controls["exposure"][1])
        return close(*args, **kwargs)
    source.close = spy_close

    def send(message):
        sent.append(message)
        in_sweep = ("stage", "sweep") in sent  # the exposure is manual from the sweep on
        if in_sweep and any(m[:2] == broken_from for m in sent):
            raise BrokenPipeError
    measure = opencv_rate.measure  # the clock of the fake: no real time
    monkeypatch.setattr(opencv_rate, "measure", lambda *args, **options: measure(
        *args, clock=source.clock.now_ns, **options))
    halt = SimpleNamespace(poll=lambda: False)  # the send breaks before the probe looks at its halt
    opencv_block.opencv_in_child(lambda config: source, factory.camera_ids[0], 0, (1280, 720, 30.0), "rate",
                                 "media-foundation", SimpleNamespace(send=send), halt)
    assert at_close == [True] and log.closes.value == 1


def test_t_cert_593_the_exit_does_not_wait_for_a_refresh(monkeypatch):
    """T-CERT-593 (rule 2; 22.3 item 5): the app closes while a `refresh()` runs the device list after a crash of the
    check (up to 20 s). The event loop ends at once."""
    from skellycam.api import certify_checks
    started, release = threading.Event(), threading.Event()
    manager = make_manager(stand_in_cameras())
    monkeypatch.setattr(manager, "refresh", lambda: (started.set(), release.wait(20)))

    async def app():
        task = asyncio.create_task(certify_checks.refresh_loop(manager.global_kill_flag))
        while not started.is_set():
            await asyncio.sleep(0.01)
        await certify_checks.stop(task)

    def closes():
        asyncio.run(app())
    closing = threading.Thread(target=closes, daemon=True)
    try:
        with installed(manager):
            closing.start()
            assert started.wait(10)
            closing.join(QUICK_S)
            assert not closing.is_alive(), "the exit waits for the refresh"
    finally:
        release.set()
        closing.join(30)


@pytest.mark.parametrize("stop", ["kill-flag", "no-heartbeat"])
def test_t_cert_594_a_camera_process_opens_no_camera_after_the_stop(monkeypatch, stop):
    """T-CERT-594 (rule 4; cap 9.1): the app closed while the camera process loaded its code. The kill flag is set, or
    the process got an empty memory block, where the flag is false and the heartbeat is 0."""
    from skellycam.core.camera_group.camera_group_ipc import CameraGroupIPC
    from skellycam.tests.capture_timings.loop_harness import ScriptSource, VClock, make_loop
    clock, opens = VClock(), []
    source = ScriptSource(clock)
    monkeypatch.setattr(source, "open", lambda asked: opens.append(asked), raising=False)
    monkeypatch.setattr(source, "close", lambda restore=True, keep=(): None, raising=False)
    loop = make_loop(monkeypatch, clock, source)
    values = SimpleNamespace(shutdown_camera_group_flag=SimpleNamespace(value=False),
                             global_kill_flag=SimpleNamespace(value=stop == "kill-flag"),
                             heartbeat_timestamp=multiprocessing.Value(
                                 "d", 0.0 if stop == "no-heartbeat" else time.perf_counter(), lock=False))
    loop.ipc.should_continue = CameraGroupIPC.should_continue.fget(values)
    loop.ipc.running = CameraGroupIPC.running.fget(values)
    assert loop.ipc.should_continue is False
    loop.source, loop.started, loop.ring_writer = None, False, None
    loop.run()
    assert opens == []

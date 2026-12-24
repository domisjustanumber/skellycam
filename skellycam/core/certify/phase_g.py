"""Phase G of a certify run: after a stop, a time-out or a crash, each touched camera is opened again and its
controls are set back (specs/certify.md 8.3, 9.3.1 rule 7)."""

import multiprocessing
import threading
import time

from skellycam.core.camera.capture import restore_store
from skellycam.core.camera.capture.source import CaptureRequest, ControlSetting
from skellycam.core.certify import check_rows, children, processes
from skellycam.core.certify.session import Unit


RECHECK_START_LIMIT_S = 15.0  # 9.3.1 rule 7.4: all the children of a camera together, until a `ready`
RECHECK_LIMIT_S = 5.0  # 8.3: after a cancel, at most 5 s for each touched camera, from `ready`
RECHECK_CRASH_LIMIT_S = 20.0  # 8.3: after a crash or a time-out, at most 20 s for each camera, from `ready`
ANSWER_END_S = 1.0  # 9.3.1 rule 7.4: after its answer a phase G child gets this long to end, then the kill


def _config_and_request(camera_id, index, base, **extra) -> tuple:
    """The `CameraConfig` and the `CaptureRequest` of one camera at `base` (width, height, rate)."""
    from skellycam.core.camera.config.camera_config import CameraConfig
    from skellycam.core.camera.config.image_resolution import ImageResolution

    width, height, rate = base
    return (CameraConfig(camera_id=camera_id, camera_index=index, resolution=ImageResolution(width=width, height=height),
                         framerate=rate, **extra),
            CaptureRequest(camera_id=camera_id, width=width, height=height, framerate=rate, **extra))


def recheck(source, request, before, entry=None) -> str:
    """A plain open; a control that differs from its first "before" value is set back. Returns `healthy`,
    `restored` or `not-restored`; an open that fails raises. `entry`: the folder and the key of the restore file of the
    camera, which goes after a good result [ADR-WZB7]."""
    source.open(request)
    try:
        now = source.set_controls({})
        # A manual control with no value was absent at the first read. It is never set: a manual ask with no value turns
        # auto off.
        known = {name: b["auto"] or b["value"] is not None for name, b in before.items()}
        changes = {name: ControlSetting(auto=b["auto"], value=b["value"]) for name, b in before.items()
                   if known[name] and name in now and now[name].present
                   and (now[name].auto != b["auto"] or (not b["auto"] and now[name].value != b["value"]))}
        got = source.set_controls(changes) if changes else {}
        if not all(got[name].auto == s.auto and (s.auto or got[name].value == s.value) for name, s in changes.items()):
            return "not-restored"
        # Before the close: while the camera is open here, no other program writes its file. A control that is
        # readable only before or only now keeps the file: it can be the only copy of the value of the person.
        if entry is not None and all((name in now and now[name].present) == known[name] for name in before):
            restore_store.remove_entry(*entry)
        return "restored" if changes else "healthy"
    finally:
        source.close(restore=False)


def recheck_in_child(source_factory, camera_id, index, base, before, entry=None):
    """Load all that the phase G child (`children._recheck_child`) needs, and return its work, which the child calls
    after its `ready` (9.3.1 rule 7.2). The work gives the state; an open that fails raises."""
    from skellycam.core.camera.camera_worker import media_foundation_process

    config, request = _config_and_request(camera_id, index, base)
    if source_factory is None:
        from skellycam.core.camera.capture.media_foundation.source import MediaFoundationSource

    def work() -> str:
        with media_foundation_process(source_factory is None):
            source = MediaFoundationSource() if source_factory is None else source_factory(config)
            return recheck(source, request, before, entry)
    return work


class _RecheckChild:
    """One phase G child: its pipe and its sentinel (9.3.1 rule 7)."""

    def __init__(self, source_factory, unit: Unit, before: dict, entry=None):
        context = multiprocessing.get_context("spawn")
        self.receiver, sender = context.Pipe(duplex=False)
        self.process = context.Process(target=children._recheck_child, name="skellycam certify recheck",
                                       args=(source_factory, unit.camera_id, unit.index, tuple(unit.base), before,
                                             sender, entry))
        self.eof = False
        try:
            self.process.start()
        finally:
            sender.close()

    def wait(self, timeout):
        """Until a message, the end of the child or `timeout`."""
        processes._sentinels([self.process.sentinel] if self.eof else [self.receiver, self.process.sentinel],
                             max(0.0, timeout))

    def message(self):
        """The next message, or None."""
        if self.eof:
            return None
        try:
            return self.receiver.recv() if self.receiver.poll(0) else None
        except (EOFError, OSError):
            self.eof = True
            return None

    def ended(self) -> bool:
        return bool(processes._sentinels([self.process.sentinel], 0))

    def wait_end(self, timeout):
        from multiprocessing.connection import wait
        wait([self.process.sentinel], max(0.0, timeout))

    def kill(self):
        processes.kill_tree(self.process.pid)

    def close(self):
        self.receiver.close()
        if self.ended():
            processes._reap(self.process)


def _recheck_loop(start, limit_s: float, clock=time.monotonic) -> str:
    """9.3.1 rule 7: `start()` gives a new child. `RECHECK_START_LIMIT_S` holds for all the children of the camera
    together until a `ready`; then the child gets `limit_s`. A child that ended with no `ready` (its sentinel shows the
    end) is started again within the start limit. At a limit with no answer: `not-restored` with no `ready`, else
    `replug`. Rule 9.2: at a `BaseException` the child gets the rest of its limits to end by itself, and only then the
    kill. After an answer the child gets `ANSWER_END_S` to end, and then the kill."""
    deadline = clock() + RECHECK_START_LIMIT_S
    child, ready = start(), False
    try:
        while True:
            if clock() >= deadline:
                child.kill()
                state = "replug" if ready else "not-restored"
                while (message := child.message()) is not None:  # sent between the last read and the kill
                    state = "replug" if message == "ready" else message
                return state
            child.wait(deadline - clock())
            ended = child.ended()  # before the pipe is read: else a `ready` between the two reads starts a second child
            message = child.message()
            if message == "ready":
                deadline = clock() + limit_s  # before `ready`: an interrupt between the two never shortens the wait
                ready = True
            elif message is not None:
                child.wait_end(ANSWER_END_S)  # not a daemon: the exit of the caller would wait for it with no limit
                if not child.ended():
                    child.kill()
                return message
            elif ended and ready:
                return "replug"  # it touched the camera and gave no answer
            elif ended and clock() < deadline:
                child.close()
                child = start()
    except BaseException:
        # before `ready` the child can still open the camera. A second Ctrl-C ends this wait: the child ignores it and
        # ends by itself
        child.wait_end(deadline - clock() + (0.0 if ready else limit_s))
        if not child.ended():
            child.kill()
        raise
    finally:
        child.close()


def _recheck(unit: Unit, before: dict, source_factory, manager, limit_s: float, entry=None) -> str:
    """One camera in its children, at most `limit_s` from `ready` (`_recheck_loop`), or in a thread with the source
    factory of the test manager."""
    if manager is not None:
        config, request = _config_and_request(unit.camera_id, unit.index, unit.base)
        box = []

        def target():
            try:
                box.append(recheck(manager.source_factory(config), request, before))
            except BaseException:
                box.append("replug")
        thread = threading.Thread(target=target, name="certify recheck", daemon=True)
        thread.start()
        thread.join(limit_s)
        return box[0] if box else "replug"
    return _recheck_loop(lambda: _RecheckChild(source_factory, unit, before, entry), limit_s)


def _phase_g(context, units, facts, stop, judged, clean, source_factory, manager, cleanup, notices, restore_folder=None):
    """8.3: a cleanup row and a notice for each camera that is not healthy after the run.

    When the session closed its group itself (`clean`), the close facts decide, as in quick with no stop. Else,
    after a stop, a time-out or a crash, each touched camera that is not wedged is judged again:
    - a camera whose `opens` has no result was in the middle of its open, and a camera with a step running at the
      stop can be in a hang that is not yet declared: it is never opened again, and it is `camera-not-restored`;
    - a camera in use by another program, or one with no known "before" values (no control was set), needs nothing;
    - else a plain open of at most 5 s (20 s after a crash or a time-out), after the start of its child, sets each
      control back.
    Returns the labels of the first kind (2.4 `wedged_out`).
    """
    states = {label: "replug" if code == "camera-wedged" else "not-restored"
              for label, code in facts["release"].items()}
    never = set()
    if stop is not None and not clean:
        limit = RECHECK_CRASH_LIMIT_S if stop in ("crashed", "timed-out", "bad-output") else RECHECK_LIMIT_S
        for unit in units:
            if unit.label not in facts["touched"] or unit.label in states or unit.base is None:
                continue
            before = facts["before"].get(unit.label)
            if unit.label not in judged:
                states[unit.label] = "not-restored"
                never.add(unit.label)
            elif before:
                ident = restore_store.identity(unit.device, restore_folder)
                state = _recheck(unit, before, source_factory, manager, limit,
                                 (restore_folder, ident["key"]) if ident else None)
                if state in ("replug", "not-restored"):
                    states[unit.label] = state
    names = {c["label"]: c["name"] for c in context.cameras}
    for unit in units:
        state = states.get(unit.label)
        if state is None:
            continue
        code = "camera-wedged" if state == "replug" else "camera-not-restored"
        cleanup.append(check_rows._row(f"release:{unit.label}", "fail", code, unit.module))
        notices.append({"code": code, "values": {"camera": names[unit.label]}})
    return never

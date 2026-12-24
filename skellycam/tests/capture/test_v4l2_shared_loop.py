"""T-UNX-18, T-UNX-23 (the search), T-UNX-25, T-UNX-29, T-UNX-140, T-UNX-141, T-UNX-146, T-UNX-151,
T-UNX-152, T-UNX-177 and T-UNX-208 (specs/unix-capture.md): the V4L2 source in the shared camera loop, through the app, on the V4L2 fake.

The V4L2 source reads the clock of the host, so these tests run in real time: a thread of the camera process gives each
frame to the fake at its time.
"""

import errno
import re
import threading
import time
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.v4l2 import abi
from skellycam.core.camera_group import camera_group_manager as manager_module
from skellycam.core.device_detection.usb_connection import UsbPlace
from skellycam.tests.capture.capture_session import (
    CaptureApp, RingWatcher, Spies, StateWatcher, capture_logs, digest, product, ready_app_steps, ring_exists, sfn_gaps,
    stop_line_count, take_files, take_rows, wait_exit)
from skellycam.tests.capture.fake_source import FakeScript, synthetic_jpeg, with_comment
from skellycam.tests.capture.fake_v4l2 import MJPG, FakeCamera, FakeV4L2System, OtherProgram, split
from skellycam.tests.capture.test_corrupt_hub_text import item as hub_item
from skellycam.tests.pace import bound, one_run

pytestmark = pytest.mark.capture_timing
WIDTH, HEIGHT = 1280, 720
PERIOD_NS = 33_333_333
WARM_UP = 20  # `warm_up_frames` of the tests that start cameras in real time [ADR-J0T5]
FRAME_S = 1 / 30
EXPOSURE_KEYS = (abi.CID_EXPOSURE_AUTO, abi.CID_EXPOSURE_ABSOLUTE)


class Feeder:
    """Gives frames to one camera of the fake at 30 fps on the clock of the host, while its node streams."""

    def __init__(self, system, camera, *, phase_ns=0, gray=None, payloads=None):
        self.system, self.camera, self.phase_ns, self.gray = system, camera, phase_ns, gray
        self.payloads = payloads if payloads is not None else {}  # the frame number of the driver -> the hash
        self.paused, self.stop, self.last_ns = threading.Event(), threading.Event(), 0
        self.thread = threading.Thread(target=self._run, name=f"feeder-{camera.number}", daemon=True)
        self.thread.start()

    @staticmethod
    def _wait_for(buffer):
        # not `stop.wait`: on Windows it ends at the next timer tick (15.6 ms). Two images at 120 fps then come together,
        # and the 14 periods of a start check at 30 fps can take 29 ticks: 30.9 fps, the limit
        time.sleep(max(0.0, (buffer.arrival_ns - time.perf_counter_ns()) / 1e9))

    def _run(self):
        node = self.system.node(self.camera)
        while not self.stop.is_set():
            if not node.streaming:
                self.stop.wait(0.002)
                continue
            start, number = time.perf_counter_ns() + PERIOD_NS + self.phase_ns, 0
            node.pending.clear()
            if self.camera.has_meta:
                self.system.node(self.camera, meta=True).pending.clear()
            while node.streaming and not self.stop.is_set():
                buffer = self.system.frames(1, first=number, start_ns=start + number * PERIOD_NS)[0]
                self._wait_for(buffer)
                if self.paused.is_set():
                    self.stop.wait(0.01)
                    continue
                gray = None if self.gray is None else self.gray(self.camera)
                buffer.data = with_comment(synthetic_jpeg(WIDTH, HEIGHT, gray), number)
                self.payloads[number] = digest(buffer.data)
                self.last_ns = time.perf_counter_ns()
                self.system.push(self.camera, buffer)
                number += 1


class V4L2AppFactory:
    """A `source_factory` (ADR-HP7D) that gives the product `V4L2Source` on the V4L2 fake. Each camera process makes its
    own fake with its feeder, so the factory can go to a camera process. `prepare(system, camera, opens)` changes the fake
    of one open; `opens` counts the earlier opens of that camera in this process. It is a function of a module."""

    clock = on_read = None
    warm_up_frames = WARM_UP

    def __init__(self, count=1, hang_after_s=None, gray=None, prepare=None):
        self.count, self.hang_after_s, self.gray, self.prepare = count, hang_after_s, gray, prepare
        self.scripts = [FakeScript(modes=((WIDTH, HEIGHT, 30, 1, "MJPG"),)) for _ in range(count)]
        detect = product("skellycam.core.camera.capture.v4l2.detect")
        self.infos = [detect.device_info(index, camera)
                      for index, camera in enumerate(detect.scan(self.system(), probe=True).cameras)]
        self.camera_ids = [info.camera_id for info in self.infos]
        self.systems, self.feeders = {}, {}  # of the cameras that this process opened: the newest open
        self.opened = {camera_id: [] for camera_id in self.camera_ids}  # the fake of each open

    def system(self):
        return FakeV4L2System(*(FakeCamera(2 * index, serial=f"S{index}", port=f"3-{index + 1}").with_controls()
                                for index in range(self.count)))

    def device_infos(self):
        return self.infos

    def __call__(self, config):
        source_module = product("skellycam.core.camera.capture.v4l2.source")
        rate_check = product("skellycam.core.camera.capture.rate_check")
        rate_check.WARM_UP_FRAMES = self.warm_up_frames
        index = self.camera_ids.index(config.camera_id)
        system = self.system()
        if self.prepare is not None:
            self.prepare(system, system.cameras[index], len(self.opened[config.camera_id]))
        self.opened[config.camera_id].append(system)
        feeder = Feeder(system, system.cameras[index], phase_ns=index * 7_000_000, gray=self.gray)
        self.systems[config.camera_id], self.feeders[config.camera_id] = system, feeder
        if self.hang_after_s is not None and index == 0:
            hang = threading.Timer(self.hang_after_s, lambda: system.hang("G_EXT_CTRLS", system.cameras[0]))
            hang.daemon = True
            hang.start()
        return source_module.V4L2Source(system=system)


class v4l2_app:  # noqa: N801 - a context manager, as `capture_app`
    def __init__(self, monkeypatch, factory, workers="thread"):
        rate_check = product("skellycam.core.camera.capture.rate_check")
        product("skellycam.core.certify.opencv_rate")  # it copies WARM_UP_FRAMES at import
        monkeypatch.setattr(rate_check, "WARM_UP_FRAMES", WARM_UP)
        # the fake cameras have the paths of real devices, and this machine can have a camera there, also behind a hub
        monkeypatch.setattr(product("skellycam.core.camera.capture.camera_loop"), "usb_place", lambda path: UsbPlace())
        self.app = CaptureApp(monkeypatch, factory, workers=workers)

    def __enter__(self):
        return self.app

    def __exit__(self, *_):
        self.app.close()
        for feeder in self.app.factory.feeders.values():
            feeder.stop.set()


def test_t_unx_18_no_frame_for_2_s(monkeypatch):
    """T-UNX-18 [W 9.5]: `poll` gives no more frames after the camera was `ready`: `dead` 2.0 to 2.25 s after the last
    arrival, with the code `stalled`."""
    with v4l2_app(monkeypatch, V4L2AppFactory()) as app:
        ready_app_steps(app)
        camera_id = app.factory.camera_ids[0]
        watcher = StateWatcher(app, camera_id)
        try:
            feeder = app.factory.feeders[camera_id]
            feeder.paused.set()
            app.wait_state(camera_id, "dead", timeout=10)
            app.wait(lambda: "dead" in watcher.first, "the watcher sees the state")
        finally:
            watcher.stop()
        after_s = (watcher.first["dead"] - feeder.last_ns) / 1e9
        assert app.status(camera_id)["failure"]["code"] == "stalled", app.status(camera_id)["failure"]
        assert 2.0 <= after_s <= bound(2.0, 2.25), f"dead {after_s:.3f} s after the last frame"


def gray_of(camera):
    """The brightness model: the gray value doubles with each exposure step; 100 at the native value 78 (-7)."""
    exposure = camera.controls[EXPOSURE_KEYS[1]].value
    return int(max(2, min(250, round(100 * exposure / 78))))


def test_t_unx_23_the_search_through_the_loop(monkeypatch):
    """T-UNX-23 [req 1.3]: a camera in Auto. Each value of the search is one `S_EXT_CTRLS` with the menu MANUAL first; the
    menu is never set to 0 or 3 during the open; the restore at the close sets 3 again."""
    menu, exposure = EXPOSURE_KEYS
    with v4l2_app(monkeypatch, V4L2AppFactory(gray=gray_of)) as app:
        app.detect()
        camera_id = app.factory.camera_ids[0]
        response = app.apply([app.config(camera_id, exposure_mode="AUTO")])
        assert response.status_code == 200, response.text
        app.wait_state(camera_id, "ready", "failed", timeout=40)
        status, system = app.status(camera_id), app.factory.systems[camera_id]
        assert status["state"] == "ready", status
        searched = [pairs for pairs in system.sets if any(ident == exposure for ident, _ in pairs)]
        assert len(searched) >= 2 and all(pairs[0] == (menu, 1) and pairs[1][0] == exposure for pairs in searched), searched
        assert not [pairs for pairs in system.sets if (menu, 0) in pairs or (menu, 3) in pairs], system.sets
        count = len(system.sets)
        app.client.delete("/skellycam/camera/group/close/all")
        assert (menu, 3) in [pair for pairs in system.sets[count:] for pair in pairs]
        assert system.cameras[0].controls[menu].value == 3


def _t_unx_25_run():
    """The run of T-UNX-25 in real camera processes: the facts of the two tests, with no live object."""
    with pytest.MonkeyPatch.context() as monkeypatch, v4l2_app(
            monkeypatch, V4L2AppFactory(count=2, hang_after_s=8.0), workers="process") as app:
        ready_app_steps(app)
        hung, other = app.factory.camera_ids
        hung_ring, other_ring, other_pid = app.ring_name(hung), app.ring_name(other), app.worker(other).worker.pid
        ring, watcher = RingWatcher(other_ring), StateWatcher(app, hung)
        from_ns = time.perf_counter_ns()
        try:
            worker = app.worker(hung)
            app.wait(lambda: watcher.failure is not None, "the failure arrives", timeout=30)
            wait_exit(worker)
            time.sleep(1.0)
            facts = dict(failure={key: watcher.failure[key] for key in ("stage", "code")}, exitcode=worker.worker.exitcode,
                         hung_ring=ring_exists(hung_ring), other=(app.worker(other).is_alive(), app.state(other)),
                         same_other=(app.ring_name(other), app.worker(other).worker.pid) == (other_ring, other_pid))
        finally:
            watcher.stop()
            ring.stop()
        facts["gap_s"] = ring.largest_gap_s(from_ns)
    return facts


def test_t_unx_25_a_hung_control_call():
    """T-UNX-25, as T-CAP-82: a control ioctl hangs while two cameras are `ready`: stage `streaming`, code `hung`, a hard
    end; the other camera streams on in its process, with no gap above 1 s."""
    facts = one_run("T-UNX-25", _t_unx_25_run)
    assert facts["failure"] == dict(stage="streaming", code="hung"), facts
    assert facts["exitcode"] not in (0, None) and not facts["hung_ring"], facts
    assert facts["same_other"] and facts["other"] == (True, "ready"), facts
    assert facts["gap_s"] <= 1.0, facts


@pytest.mark.pace  # Q669: U16, no gap above 100 ms: strict on a real machine; on CI it warns, it does not block
def test_t_unx_25_the_other_camera_has_no_gap_above_100_ms():
    facts = one_run("T-UNX-25", _t_unx_25_run)
    assert facts["gap_s"] <= bound(FRAME_S, 0.1), f"the other camera had a gap of {facts['gap_s'] * 1000:.0f} ms"


def test_t_unx_29_three_cameras_in_one_group(monkeypatch):
    """T-UNX-29: three cameras at 30 fps in one group for 30 s, with their frames 7 ms apart. The rules of T-CAP-05: the
    counts of the rings differ by at most one; the gaps of `source_frame_number` are the count of the replaced frames; one
    log line for each camera. Each payload in a ring is the payload that the fake gave."""
    with capture_logs() as logs, v4l2_app(monkeypatch, V4L2AppFactory(count=3)) as app:
        spies = Spies(monkeypatch, app)
        ready_app_steps(app)
        ids = app.factory.camera_ids
        app.wait(lambda: min(len(spies.of("jpeg", cid)) for cid in ids) >= 900, "30 s of frames", timeout=45)
        app.client.delete("/skellycam/camera/group/close/all")
        counts = {cid: len(spies.of("jpeg", cid)) for cid in ids}
        assert max(counts.values()) - min(counts.values()) <= 1, counts
        for cid in ids:
            events, given = spies.of("jpeg", cid), app.factory.feeders[cid].payloads
            assert stop_line_count(logs.messages(), cid) == sfn_gaps([event["sfn"] for event in events]), cid
            # the source drops the first buffer of a start, so its frame 0 is the frame 1 of the driver
            assert [event["hash"] for event in events] == [given[event["sfn"] + 1] for event in events], cid


# ----- the RECORD priority (4.13.1) -----

def no_priority_on_the_second(system, camera, opens):
    if camera.number == 2:
        system.fail("S_PRIORITY", errno.ENOTTY, camera)


def test_t_unx_146_another_program_and_the_app(monkeypatch):
    """T-UNX-146: another program sets the gain of two cameras that stream. The lock refuses it on the first. The second
    has no lock, and its row gets one warning. The control thread still sets the exposure of each."""
    with v4l2_app(monkeypatch, V4L2AppFactory(count=2, prepare=no_priority_on_the_second)) as app:
        ids = app.factory.camera_ids
        ready_app_steps(app, [app.config(cid, exposure_mode="MANUAL", exposure=-7) for cid in ids])
        refused = []
        for index, cid in enumerate(ids):
            camera = app.factory.systems[cid].cameras[index]
            other = OtherProgram(app.factory.systems[cid], camera)
            before = camera.controls[abi.CID_GAIN].value
            refused.append((other.set_control(abi.CID_GAIN, 99), camera.controls[abi.CID_GAIN].value == before))
        assert refused == [(errno.EBUSY, True), (0, False)]

        def changed(cid):
            return [item["control"] for item in app.status(cid)["warnings"] if item["kind"] == "control_changed_by_other"]
        app.wait(lambda: changed(ids[1]), "the warning")
        assert app.apply([app.config(cid, exposure_mode="MANUAL", exposure=-8) for cid in ids]).status_code == 200
        for cid in ids:
            app.wait(lambda cid=cid: app.status(cid)["controls"]["exposure"]["value"] == -8, "the live change")
            app.wait_state(cid, "ready")
        time.sleep(1.2)  # one more regular read
        assert [changed(cid) for cid in ids] == [[], ["gain"]]


# ----- focus -----

def with_auto_focus(system, camera, opens):
    camera.with_controls(focus=True)


def test_t_unx_153_manual_focus_through_the_app(monkeypatch):
    """T-UNX-153: auto focus is on. A focus value of the config at the open, "auto" live, and a value live."""
    with v4l2_app(monkeypatch, V4L2AppFactory(prepare=with_auto_focus)) as app:
        cid = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(cid, exposure_mode="MANUAL", exposure=-7, focus=60)])
        controls = app.factory.systems[cid].cameras[0].controls

        def state():
            return controls[abi.CID_FOCUS_AUTO].value, controls[abi.CID_FOCUS_ABSOLUTE].value
        assert state() == (0, 60) and app.status(cid)["controls"]["focus"]["value"] == 60
        for focus, wanted in (("auto", (1, 60)), (120, (0, 120))):
            assert app.apply([app.config(cid, exposure_mode="MANUAL", exposure=-7, focus=focus)]).status_code == 200
            app.wait(lambda wanted=wanted: state() == wanted, "the live change")
        app.wait(lambda: app.status(cid)["controls"]["focus"]["value"] == 120, "the read-back")
        assert app.status(cid)["warnings"] == [] and app.state(cid) == "ready"


def refused_focus(back):
    def prepare(system, camera, opens):
        camera.with_controls(focus=True)
        # the exposure, auto focus off; then the value fails, and also the way back when `back` is false
        system.fail("S_EXT_CTRLS", errno.EACCES, camera, skip=2, times=1 if back else 2)
    return prepare


@pytest.mark.parametrize("back, end", [(True, "focus: EACCES. Auto focus can still be on."),
                                       (False, "focus: EACCES; auto focus is off now.")])
def test_t_unx_153_the_text_of_a_failed_focus_at_the_open(monkeypatch, back, end):
    """The text says one thing about auto focus, and it is true."""
    with v4l2_app(monkeypatch, V4L2AppFactory(prepare=refused_focus(back))) as app:
        cid = app.factory.camera_ids[0]
        ready_app_steps(app, [app.config(cid, exposure_mode="MANUAL", exposure=-7, focus=60)])
        texts = [item["text"] for item in app.status(cid)["warnings"] if item["kind"] == "control_change_failed"]
        assert texts == [f"Camera {cid}: the focus could not be fixed: {end}"]
        assert app.factory.systems[cid].cameras[0].controls[abi.CID_FOCUS_AUTO].value == int(back)


# ----- USB bandwidth (4.3.10) -----

def keep_the_reservation(system, camera, opens):
    camera.alt_after_off = [11] * 20


def test_t_unx_140_a_kept_reservation_does_not_cut_the_close(monkeypatch):
    """T-UNX-140: a healthy camera keeps its USB reservation after each stop of its stream. Its camera process makes each
    try of 4.3.10 and ends on its own, before the main process ends it by force."""
    from skellycam.core.ipc.process_management.managed_worker import ManagedProcess

    terminated, terminate = [], ManagedProcess.terminate
    monkeypatch.setattr(ManagedProcess, "terminate", lambda worker: (terminated.append(worker.name), terminate(worker)))
    with v4l2_app(monkeypatch, V4L2AppFactory(prepare=keep_the_reservation), workers="process") as app:
        ready_app_steps(app)
        camera_id = app.factory.camera_ids[0]
        worker = app.worker(camera_id).worker
        start = time.monotonic()
        response = app.client.delete("/skellycam/camera/group/close/all")
        close_s = time.monotonic() - start
        assert response.status_code == 200, response.text
        data = app.manager.diagnostics()[camera_id]
        facts = dict(close_s=round(close_s, 2), t_close_ms=data.get("t_close_ms"), usb_alt_left=data.get("usb_alt_left"),
                     terminated=terminated, exitcode=worker.exitcode, memory=app.manager.closed_failures)
        print(facts)
        assert not terminated and app.manager.closed_failures == {} and worker.exitcode == 0, facts
        assert data["usb_alt_left"] == 11, facts


def refuse_the_first_stream(system, camera, opens):
    if camera.number == 4 and not opens:
        system.fail("STREAMON", errno.ENOSPC, camera)


def test_t_unx_141_the_bus_refuses_one_camera_of_a_group(monkeypatch):
    """T-UNX-141: `STREAMON` of one of three cameras gives `ENOSPC`. The two others run, there is no second start of the
    refused camera, and a retry that names it starts it."""
    with v4l2_app(monkeypatch, V4L2AppFactory(count=3, prepare=refuse_the_first_stream)) as app:
        app.detect()
        *good, refused = app.factory.camera_ids
        configs = [app.config(camera_id) for camera_id in app.factory.camera_ids]
        assert app.apply(configs).status_code == 200
        for camera_id in good:
            app.wait_state(camera_id, "ready")
        status = app.status(refused)
        assert (status["state"], status["failure"]["code"], status["failure"]["stage"]) == (
            "failed", "usb-bandwidth", "start stream"), status
        workers = {camera_id: app.worker(camera_id) for camera_id in good}
        time.sleep(1.0)  # no start of its own
        starts = [system.names(system.cameras[2], only=("STREAMON",)) for system in app.factory.opened[refused]]
        assert starts == [["STREAMON"]], starts
        response = app.apply(configs, retry=[refused])
        assert response.status_code == 200, response.text
        app.wait_state(refused, "ready", "failed", "dead")
        assert app.state(refused) == "ready", app.status(refused)
        assert [len(app.factory.opened[camera_id]) for camera_id in (*good, refused)] == [1, 1, 2]
        assert all(app.worker(camera_id) is worker and app.state(camera_id) == "ready"
                   for camera_id, worker in workers.items()), "the retry did not touch the running cameras"


def test_t_unx_177_the_app_says_that_the_usb_port_is_full(monkeypatch):
    """T-UNX-177: the answer of the apply and the status of the refused camera say that the USB connection has no room, and
    nothing about another program. The next apply of the user ends the text. The list of cameras for that text knows the
    memory of equal cameras (T-UNX-238), so its IDs are those of the group."""
    with v4l2_app(monkeypatch, V4L2AppFactory(count=3, prepare=refuse_the_first_stream)) as app:
        app.detect()
        *good, refused = app.factory.camera_ids
        configs = [app.config(camera_id) for camera_id in app.factory.camera_ids]

        def start_texts(warnings):
            return [(item["camera_ids"], item["text"]) for item in warnings if item["kind"] == "start_failure"]
        lists, listing = [], manager_module.detect_available_cameras
        monkeypatch.setattr(manager_module, "detect_available_cameras", lambda **options: lists.append(options) or listing(**options))
        app.manager.identity_memory.add(["a" * 64])
        response = app.apply(configs)
        assert lists and all(options["shared"] == {"a" * 64} for options in lists)
        assert response.status_code == 200, response.text
        [(named, text)] = start_texts(response.json()["warnings"])
        assert named == [refused] and f"The USB connection has no room for camera {refused}." in text, text
        assert "Plug it into another USB port of the computer" in text and "another program" not in text, text
        assert start_texts(app.status(refused)["warnings"]) == [([refused], text)]
        assert [start_texts(app.status(camera_id)["warnings"]) for camera_id in good] == [[], []]
        response = app.apply(configs, retry=[refused])
        assert response.status_code == 200 and start_texts(response.json()["warnings"]) == [], response.text
        app.wait_state(refused, "ready", "failed", "dead")
        assert app.state(refused) == "ready" and start_texts(app.status(refused)["warnings"]) == []


# ----- corrupt images (4.3.3 step 6) -----

class FaultFeeder(Feeder):
    """Image `i` is complete at `i * period_ns + phase_ns` on the clock of the host, so the images of two cameras keep
    their distance. `faults`: what happens to the next images, None for no fault. `every`: each image with this number
    is split. `split`: three buffers, the first half a period before the image is complete. `cut`: half an image with the
    error flag. `lost`: the driver dropped the image (`nodrop=0`)."""

    def __init__(self, system, camera, *, period_ns, every=None, **arguments):
        self.period_ns, self.every, self.faults = period_ns, every, []
        super().__init__(system, camera, **arguments)

    def _push(self, buffer):
        self._wait_for(buffer)
        self.system.push(self.camera, buffer)

    def _run(self):
        node, period = self.system.node(self.camera), self.period_ns
        while not self.stop.is_set():
            if not node.streaming:
                self.stop.wait(0.002)
                continue
            node.pending.clear()
            self.system.node(self.camera, meta=True).pending.clear()
            image, sequence = (time.perf_counter_ns() - self.phase_ns) // period + 2, 0
            while node.streaming and not self.stop.is_set():
                fault = self.faults.pop(0) if self.faults else None
                if self.every is not None and image % self.every == 0:
                    fault = "split"
                buffer = self.system.frames(1, first=sequence,
                                            start_ns=image * period + self.phase_ns - 4_000_000)[0]
                gray = None if self.gray is None else self.gray(self.camera)
                buffer.data = with_comment(synthetic_jpeg(WIDTH, HEIGHT, gray), image)
                half, image = len(buffer.data) // 2, image + 1
                if fault == "split":
                    pieces = split(buffer, half, half + 40, step_ns=0)
                    for piece, early_ns in zip(pieces, (period // 2, period * 9 // 20, 0)):
                        piece.arrival_ns -= early_ns
                        self._push(piece)
                    sequence += 3
                    continue
                if fault == "cut":
                    buffer.data, buffer.flags = buffer.data[:half], buffer.flags | abi.BUF_FLAG_ERROR
                if fault != "lost":
                    self._push(buffer)
                sequence += 1


class FaultFactory(V4L2AppFactory):
    """Cameras at `fps` with a `FaultFeeder`. `phases`: the part of a period that each camera is late. `speeds`: how much
    faster than its mode each camera is."""

    def __init__(self, fps, phases, speeds=(1.0, 1.0), every=None, warm_up_frames=WARM_UP, **arguments):
        self.fps, self.phases, self.speeds, self.every = fps, phases, speeds, every
        super().__init__(count=len(phases), **arguments)
        self.warm_up_frames = warm_up_frames
        self.scripts = [FakeScript(modes=((WIDTH, HEIGHT, fps, 1, "MJPG"),)) for _ in phases]

    def system(self):
        system = super().system()
        for camera in system.cameras:
            camera.formats = [(MJPG, [(WIDTH, HEIGHT, [(1, self.fps)])])]
        return system

    def period_ns(self, index):
        return round(1e9 / self.fps / self.speeds[index])

    def __call__(self, config):
        source = super().__call__(config)
        index, system = self.camera_ids.index(config.camera_id), self.systems[config.camera_id]
        self.feeders[config.camera_id].stop.set()
        self.feeders[config.camera_id] = FaultFeeder(
            system, system.cameras[index], period_ns=self.period_ns(index), every=self.every, gray=self.gray,
            phase_ns=round(self.phases[index] * self.period_ns(index)))
        return source


def rows_of_a_take(monkeypatch, tmp_path, factory, faults, images):
    """The rows of two cameras in a take of about `images` images, and for each camera the image of each good row, which
    the recorded JPEG names. `faults`: the faults of each camera, given after the first 15 images of the take."""
    with v4l2_app(monkeypatch, factory) as app:
        ready_app_steps(app)
        assert app.record_start(tmp_path).status_code == 200
        time.sleep(15 / factory.fps + 0.5)
        for camera_id, of_camera in zip(factory.camera_ids, faults):
            factory.feeders[camera_id].faults = list(of_camera)
        time.sleep(images / factory.fps)
        assert app.record_stop().status_code == 200
        rows = [take_rows(tmp_path, camera_id) for camera_id in factory.camera_ids]
    assert len(rows[0]) == len(rows[1]) > images
    shown = []
    for camera_id, camera_rows in zip(factory.camera_ids, rows):
        data = take_files(tmp_path)[camera_id][0].read_bytes()
        missing = missing_rows(camera_rows)
        shown.append({row.frame: int(re.search(rb"fake frame (\d+)", data[row.byte_offset:row.byte_offset + 64])[1])
                      for row in camera_rows if row not in missing})
    return rows, shown


def missing_rows(rows):
    from skellycam.core.take_recorder.sidecar import MISSING

    return [row for row in rows if row.flags & MISSING]


def replaced_images(rows):
    """The images that a newer one replaced in the waiting place: their numbers are in no row."""
    return rows[-1].source_frame_number - rows[0].source_frame_number + 1 - len(rows)


def distances(rows, shown, late):
    """For each row with a good image of each camera: how many images the first camera is ahead of the second. `late`: a
    busy machine can be a period late (8.3 ms at 120 fps), and then an image is replaced. Its number tells it, so it does
    not count here. The first 10 rows do not count: at the start of a take a camera can still catch up."""
    return [shown[0][a.frame] - shown[1][b.frame] - (a.source_frame_number - b.source_frame_number if late else 0)
            for a, b in list(zip(*rows))[10:] if a.frame in shown[0] and b.frame in shown[1]]


WAIT = [None] * 12
TAKES = 3


def take_on_time(monkeypatch, tmp_path, make, faults, images):
    """`rows_of_a_take` with a new factory of `make`. At 30 fps no image may be late. When the second camera, which has no
    fault, lost an image after the first 10 rows, the machine was late: the take is not judged, and a new one comes, at
    most `TAKES` in all. A take with no such loss is the last one, so a test judges it with no second chance."""
    lost = []
    for number in range(TAKES):
        factory, folder = make(), tmp_path / str(number)
        folder.mkdir()
        rows, shown = rows_of_a_take(monkeypatch, folder, factory, faults, images)
        lost.append(replaced_images(rows[1][10:]))
        if factory.fps != 30 or lost[-1] == 0:
            return rows, shown
    pytest.fail(f"no take was judged: the camera with no fault lost {lost} images in {TAKES} takes. The machine was late "
                f"each time, or the other camera delays it")


@pytest.mark.alone  # Q1584: at 30 fps no image may be 33 ms late in real time
@pytest.mark.parametrize("phase", [0.3, 0.72])
@pytest.mark.parametrize("fps", [30, 120])
def test_t_unx_151_a_corrupt_image_is_one_missing_row(monkeypatch, tmp_path, fps, phase):
    """A split image, a cut one, two split ones, and a split and a cut one: six corrupt images, and the good rows of
    the two cameras keep their distance."""
    faults = ["split", *WAIT, "cut", *WAIT, "split", "split", *WAIT, "split", "cut"]
    rows, shown = take_on_time(monkeypatch, tmp_path, lambda: FaultFactory(fps, (0, phase)), (faults, ()), 75)
    found, missing = distances(rows, shown, late=fps == 120), len(missing_rows(rows[0]))
    replaced = replaced_images(rows[0]) if fps == 120 else 0
    assert 6 - replaced <= missing <= 6 and not missing_rows(rows[1]), (missing, replaced, found)
    assert len(set(found)) == 1, found


class LateFactory(FaultFactory):
    """The loop of the second camera stands still for 50 ms one time, from 5 ms after an image came, when the faults of the
    first camera begin. The next image then replaces the one that waits."""

    late = True

    def __call__(self, config):
        source = super().__call__(config)
        if config.camera_id == self.camera_ids[1]:
            read, period = source.read_frame, self.period_ns(1)

            def read_frame(timeout_s):
                first = self.feeders.get(self.camera_ids[0])
                if self.late and first is not None and getattr(first, "faults", None):
                    self.late = False
                    to_the_image = (round(self.phases[1] * period) - time.perf_counter_ns()) % period
                    time.sleep(to_the_image / 1e9 + 0.055)
                return read(timeout_s)
            source.read_frame = read_frame
        return source


@pytest.mark.alone  # Q1584: as above
def test_t_unx_151_a_take_with_a_late_machine_is_not_judged(monkeypatch, tmp_path):
    factories = [FaultFactory(30, (0, 0.3)), LateFactory(30, (0, 0.3))]  # the late one is the first take
    late = factories[1]
    rows, shown = take_on_time(monkeypatch, tmp_path, factories.pop, (["split", *WAIT, "cut"], ()), 30)
    assert not late.late and factories == [], "the late take was judged"
    assert len(missing_rows(rows[0])) == 2 and len(set(distances(rows, shown, late=False))) == 1


@pytest.mark.parametrize("lost, takes", [([0], 1), ([1, 0], 2), ([2, 1, 0], 3), ([1, 1, 1], None)])
def test_t_unx_151_at_most_three_takes(monkeypatch, tmp_path, lost, takes):
    """Pure. `lost`: the images that the camera with no fault lost in each take."""
    made = []

    def rows_of(monkeypatch, folder, factory, faults, images):
        numbers = [*range(5), *range(7, 27)]  # a loss in the first 10 rows does not count
        numbers[-1] += lost[len(made) - 1]
        return [None, [SimpleNamespace(source_frame_number=number) for number in numbers]], len(made)
    monkeypatch.setitem(globals(), "rows_of_a_take", rows_of)
    arguments = (monkeypatch, tmp_path, lambda: made.append(1) or SimpleNamespace(fps=30), (), 0)
    if takes is None:
        with pytest.raises(pytest.fail.Exception, match=r"no take was judged: .* lost \[1, 1, 1\] images in 3 takes"):
            take_on_time(*arguments)
    else:
        assert take_on_time(*arguments)[1] == takes
    assert len(made) == (takes or 3)


@pytest.mark.alone  # Q1584: as above
@pytest.mark.parametrize("fps", [30, 120])
def test_t_unx_151_a_split_image_of_a_camera_that_is_behind(monkeypatch, tmp_path, fps):
    """The driver dropped an image of the second camera, so the images of the first one wait. Then the first camera has a
    split image: its first piece can replace one good image that waits (strict at 30 fps)."""
    rows, shown = take_on_time(monkeypatch, tmp_path, lambda: FaultFactory(fps, (0, 0.72)), ([*WAIT, "split"], ["lost"]), 45)
    found, lost = distances(rows, shown, late=fps == 120), replaced_images(rows[0])
    behind = found[0] - 1  # the second camera is one image further since its dropped image
    assert set(found) == {found[0], behind}, found
    assert len(missing_rows(rows[0])) <= 1 and (lost <= 1 or fps == 120), (lost, found)


@pytest.mark.alone  # Q1584: as above
@pytest.mark.parametrize("fps", [30, 120])
def test_t_unx_151_an_image_that_the_driver_dropped(monkeypatch, tmp_path, fps):
    """The known behaviour with `nodrop=0`, not a wish: no row tells the dropped image, and the camera is one row further."""
    take = take_on_time(monkeypatch, tmp_path, lambda: FaultFactory(fps, (0, 0.3)), (["lost"], ()), 30)
    found = distances(*take, late=fps == 120)
    at = found.index(found[-1])
    assert found == [found[0]] * at + [found[0] + 1] * (len(found) - at) and 0 < at, found


@pytest.mark.alone  # Q1584: as above
@pytest.mark.parametrize("fps", [30, 120])
def test_t_unx_151_a_camera_that_is_1_percent_fast(monkeypatch, tmp_path, fps):
    """With no fault, two images of one row can be almost two periods apart (windows-capture.md 5.3). The second camera
    has the right rate, so it loses an image only when the machine is late. The row after that does not count."""
    factory = FaultFactory(fps, (0, 0.3), speeds=(1.01, 1.0))
    rows, _ = rows_of_a_take(monkeypatch, tmp_path, factory, ((), ()), 270)
    late = {row.frame for before, row in zip(rows[1], rows[1][1:])
            if row.source_frame_number > before.source_frame_number + 1}
    apart = [abs(a.arrival_ns - b.arrival_ns) / factory.period_ns(1) for a, b in zip(*rows) if b.frame not in late]
    assert 1.0 < max(apart) < 2.1, max(apart)


def test_t_rec_61_the_warning_and_the_count_of_a_camera_with_split_images(monkeypatch, tmp_path):
    """T-REC-61, T-CAP-352: two split images 1.2 s apart give the warning. The start is not refused and names it. The
    stop answer has the count of the rows: one row for each split image, with a number and times."""
    factory = FaultFactory(30, (0, 0.3))
    first, second = factory.camera_ids
    with v4l2_app(monkeypatch, factory) as app:
        ready_app_steps(app)
        assert app.status(first)["warnings"] == []
        factory.feeders[first].faults = ["split", *WAIT, *WAIT, *WAIT, "split"]
        app.wait(lambda: app.status(first)["warnings"], "the warning comes")
        started = app.record_start(tmp_path)
        assert started.status_code == 200, started.text
        found = [item for item in started.json()["warnings"] if item["kind"] == "corrupt_images"]
        assert [item["camera_ids"] for item in found] == [[first]], started.text
        time.sleep(0.5)
        factory.feeders[first].faults = ["split", *WAIT, "split", *WAIT, "split"]
        time.sleep(1.5)
        summary = app.record_stop().json()[0]
        missing = missing_rows(take_rows(tmp_path, first))
    assert summary["corrupt_images"] == [{"camera_id": first, "count": len(missing), "behind_hub": False,
                                          "all_cameras": 0, "hub_cameras": 0},
                                         {"camera_id": second, "count": 0, "behind_hub": False, "all_cameras": 0, "hub_cameras": 0}]
    assert 1 <= len(missing) <= 3 and all(None not in (row.source_frame_number, row.arrival_ns) for row in missing)


def test_t_unx_208_each_camera_gets_the_text_of_its_own_place(monkeypatch, tmp_path):
    """T-UNX-208: two cameras with corrupt images, only the second one behind a hub. The live state, the answer of the record
    start and the stop answer keep them apart. The start is not refused."""
    factory = FaultFactory(30, (0, 0.3))
    first, second = factory.camera_ids
    with v4l2_app(monkeypatch, factory) as app:
        monkeypatch.setattr(product("skellycam.core.camera.capture.camera_loop"), "usb_place",
                            lambda path: UsbPlace(None, *{"/dev/video0": (0, 0), "/dev/video2": (1, 7)}[path]))
        group_take, of_take = product("skellycam.core.camera_group.group_take"), []
        monkeypatch.setattr(group_take, "start_take", lambda folder, name, cameras, start=group_take.start_take, **kwargs: (
            of_take.extend(cameras), start(folder, name, cameras, **kwargs))[1])
        ready_app_steps(app)
        # 6 images apart: at the same moment, both cameras would get the text of the computer (camera-requests.md 1.5)
        factory.feeders[first].faults = ["split", *WAIT, *WAIT, *WAIT, "split"]
        factory.feeders[second].faults = [*[None] * 6, "split", *WAIT, *WAIT, *WAIT, "split"]
        app.wait(lambda: app.status(first)["warnings"] and app.status(second)["warnings"], "the two warnings come")
        live = {camera_id: app.status(camera_id)["warnings"] for camera_id in (first, second)}
        started = app.record_start(tmp_path)
        time.sleep(0.5)
        summary = app.record_stop().json()[0]
    assert live == {first: [hub_item(False, first)], second: [hub_item(True, second)]}
    assert started.status_code == 200 and started.json()["warnings"] == [hub_item(False, first), hub_item(True, second)]
    assert [(item["camera_id"], item["behind_hub"]) for item in summary["corrupt_images"]] == [(first, False), (second, True)]
    assert [camera.hub for camera in of_take] == [0, 7], "the stop answer compares the cameras of one hub (recorder.md 8.2)"


@pytest.mark.parametrize("mode", ["MANUAL", "AUTO"])
def test_t_unx_152_split_images_do_not_make_a_camera_too_fast(monkeypatch, mode):
    """One image of ten is split, with the warm-up of the product: the start-up check and the opening check pass."""
    factory = FaultFactory(30, (0,), every=10, warm_up_frames=90, gray=gray_of)
    with v4l2_app(monkeypatch, factory) as app:
        app.detect()
        camera_id = factory.camera_ids[0]
        assert app.apply([app.config(camera_id, exposure_mode=mode, exposure=-7)]).status_code == 200
        app.wait_state(camera_id, "ready", "failed", timeout=40)
        time.sleep(2.5)  # the opening check: 60 frames
        status = app.status(camera_id)
        assert status["state"] == "ready", status["failure"]

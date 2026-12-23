"""T-UNX-142 (specs/unix-capture.md 6.3): the hub test, with the cameras that run at USB 2 speed behind one USB hub.

The dry part runs the code of `hub_run.py` on the V4L2 fake, through the app. It needs no camera.

The hardware part has the marker `camera_hardware`: it runs only with `SKELLYCAM_HARDWARE=1`, on the word of the user, at
1280x720 and 30 fps only. Run one part at a time (`-k "hub_run and B1"`):

| Part | What it does | About (an estimate from earlier runs, for 3 cameras) |
|---|---|---|
| A1 to A6 | One camera alone, 3 times. A1 is the camera a, and so on; a part with no camera is skipped | 45 s each |
| B1, B2 | All cameras at once, 5 times | 65 s each |
| C1 to C6 | One order of the cameras by joins, 2 times | 75 s each |
| D1, D2 | After a refusal: unselect a running camera and retry the refused one, in one request (D1) or two (D2), 2 times | 50 s each |
| E | All cameras at once, then the close, 3 times | 45 s |

C and D need three cameras; with two, they are skipped with the reason, and A, B and E run.

- `SKELLYCAM_HARDWARE_RESULTS`: the file of the results, one JSON object in each line.
- `SKELLYCAM_HARDWARE_LOG`: the log (default: the results file with `.log` added). It gets a line before each open.
- `SKELLYCAM_HUB_PORT`: the hub, for example `1-2`. The default is the hub with the most cameras at USB 2 speed.
- `SKELLYCAM_HUB_USB3=1`: B1 and B2 also start the cameras behind the USB 3 half of the same hub. They must run and must
  not lose a frame.
- `SKELLYCAM_HARDWARE_HOLD`: parts of camera names, with commas: these cameras are not in the test.

Each camera that is not in the test, and always the Razer Kiyo Pro, is held closed. The test does not start when the hub
has fewer than two cameras of the test, when a camera behind the hub streams, or when another program has a camera of the
test open. It takes no frame out of the app.
"""

import errno
import json
import multiprocessing
import os
import signal
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from skellycam.tests.capture import capture_hardware, hub_run
from skellycam.tests.capture.capture_hardware import HardwareApp, hold_in_each_detection
from skellycam.tests.capture.fake_v4l2 import USB_ROOT, FakeCamera, FakeV4L2System
from skellycam.tests.capture.hub_run import Files, HubRun, Refused, Stopped
from skellycam.tests.capture.test_v4l2_shared_loop import V4L2AppFactory, v4l2_app

HELD_NAMES = [part.strip().lower() for part in os.environ.get("SKELLYCAM_HARDWARE_HOLD", "").split(",") if part.strip()]


@pytest.mark.camera_hardware
@pytest.mark.skipif(sys.platform != "linux", reason="the V4L2 source runs on Linux")
@pytest.mark.parametrize("part", hub_run.PARTS)
def test_t_unx_142_the_hub_run(monkeypatch, part):
    from skellycam.core.camera.capture.v4l2.device import V4L2System

    files = Files(capture_hardware.RESULTS, os.environ.get("SKELLYCAM_HARDWARE_LOG"))
    system = V4L2System()
    try:
        found = hub_run.find_set(system, os.environ.get("SKELLYCAM_HUB_PORT") or None,
                                 part[0] == "B" and os.environ.get("SKELLYCAM_HUB_USB3") == "1", HELD_NAMES)
        reason = hub_run.not_for(part, found.count)
        if reason is not None:
            files.record(part=part, kind="skipped", reason=reason)
            pytest.skip(reason)
        hub_run.refuse_when_in_use(system, found)
    except Refused as reason:
        files.record(part=part, kind="refused", reason=str(reason))
        pytest.fail(f"the hub test does not start, and it opened no camera: {reason}")
    monkeypatch.setenv("SKELLYCAM_LINUX_CAPTURE", "v4l2")
    hold_in_each_detection(monkeypatch, found.others)
    try:
        with hub_run.closed_at_the_end(HardwareApp(monkeypatch), files) as app:
            run = HubRun(app, system, found.cameras, files)
            run.detect(found.others)
            problems = run.run(part)
    except BaseException as error:  # the conftest then skips each later part of this pytest run
        capture_hardware.STOPPED.append(f"T-UNX-142 {part}: {type(error).__name__}: {error}")
        raise
    print(f"T-UNX-142 {part}: results in {files.results}, log in {files.log_path}")
    assert not problems, problems


# ----- the dry part -----

SETTINGS = {8: 1280, 9: 1984, 10: 2880}  # alternate setting -> bytes in each microframe


def descriptors(settings=SETTINGS) -> bytes:
    """A VideoControl interface, then a VideoStreaming interface (number 1) with one isochronous endpoint in each setting."""
    def interface(number, setting, endpoints):
        return bytes((9, 4, number, setting, endpoints, 0x0E, number + 1, 0, 0))

    def endpoint(size):
        more = -(-size // 1024) - 1
        return bytes((7, 5, 0x81, 5, *(size // (more + 1) | more << 11).to_bytes(2, "little"), 1))
    out = bytes(18 * [0]).replace(b"\0", b"\x12", 1) + interface(0, 0, 0) + interface(1, 0, 0)
    for setting, size in settings.items():
        out += interface(1, setting, 1) + endpoint(size)
    return out


AR0234, OV9281, C922, KIYO = (1, "1bcf", "2d50"), (2, "1bcf", "2cd1"), (3, "046d", "085c"), (4, "1532", "0e05")
CARDS = {AR0234: "DECXIN Camera", OV9281: "DECXIN CAMERA", C922: "C922 Pro Stream Webcam", KIYO: "Razer Kiyo Pro"}
ALTS = {AR0234: 10, OV9281: 10, C922: 9, KIYO: 10}
# the hub of the user: `3-1` is its USB 2 half, and `4-1` its USB 3 half. The two OV9281 have one serial text
USUAL = {"3-1.1": OV9281, "3-1.2": OV9281, "3-1.3": C922, "4-1.4": AR0234, "3-5": C922, "4-3": KIYO}


class FakeHub(FakeV4L2System):
    """The cameras of `ports`. The USB 2 half of the hub `3-1` has `budget` bytes in each microframe: a `STREAMON` past it
    gives `ENOSPC`. A camera on the bus 4 is at USB 3 speed."""

    def __init__(self, budget=6000, ports=USUAL, kept=()):
        self.budget, self.budget_lock = budget, threading.Lock()
        super().__init__(*(FakeCamera(2 * index, card=CARDS[model], port=port, vendor=model[1], product=model[2],
                                      serial=f"SECRET{model[0]}", alt=ALTS[model],
                                      alt_after_off=[ALTS[model]] * 20 if port in kept else []).with_controls()
                           for index, (port, model) in enumerate(ports.items())))
        for port in ports:
            self.files[f"{USB_ROOT}/{port}/speed"] = "5000" if port.startswith("4") else "480"
        self.links["/sys/bus/usb/devices/3-1/port/peer/device"] = "/sys/devices/pci0000:00/0000:00:14.0/usb4/4-1"

    def read_bytes(self, path):
        assert path.endswith("/descriptors")
        return descriptors()

    def _streamon(self, node, handle, kind):
        with self.budget_lock:
            on_the_hub = [camera for camera in self.cameras if camera.port.startswith("3-1.")]
            if not node.meta and node.camera in on_the_hub:
                others = [int(self.files[self.alt_path(camera)]) for camera in on_the_hub if camera is not node.camera]
                if sum(SETTINGS.get(alt, 0) for alt in others) + SETTINGS[node.camera.alt] > self.budget:
                    raise OSError(errno.ENOSPC, "No space left on device")
            super()._streamon(node, handle, kind)


class HubFactory(V4L2AppFactory):
    """The cameras of one `FakeHub` for each camera thread, so that they share the budget of the hub."""

    def __init__(self, hub):
        self.hub = hub
        super().__init__(count=len(hub.cameras))
        self.log, self.opened_after = None, []  # the last line of the log at each open

    def system(self):
        return self.hub

    def __call__(self, config):
        old = self.feeders.get(config.camera_id)
        if old is not None:  # the fake lives on after a close: its old feeder and its old frames do not
            old.stop.set()
            old.thread.join(5)
        camera = self.hub.cameras[self.camera_ids.index(config.camera_id)]
        for meta in (False, True):
            self.hub.node(camera, meta).pending.clear()
        if self.log is not None:
            self.opened_after.append((camera, self.log.read_text(encoding="utf-8").splitlines()[-1]))
        return super().__call__(config)


def dry_run(monkeypatch, tmp_path, hub, part, rounds=1, usb3=False, break_run=None):
    """(the problems, the lines of the results, the factory) of one part on the fake."""
    monkeypatch.setattr(hub_run, "end_children", lambda: [])  # THREAD workers: no child is of this run
    files = Files(tmp_path / "results.jsonl")
    factory = HubFactory(hub)  # it opens each fake node for the mode lists of the fake detection
    hub.calls.clear()
    found = hub_run.find_set(hub, usb3=usb3)
    assert hub_run.not_for(part, found.count) is None
    hub_run.refuse_when_in_use(hub, found, proc=str(tmp_path / "no_proc"))
    factory.infos = [info.model_copy(update=dict(modes_read=False)) if info.camera_id in found.others else info
                     for info in factory.infos]
    with v4l2_app(monkeypatch, factory) as app, hub_run.closed_at_the_end(app, files):
        def close_dict_arrives(loop):  # a camera process flushes its last diagnostics before it ends; a thread does not
            end = time.monotonic() + 2.0
            while app.group.diagnostics(loop.camera_id).get("t_close_ms") is None and time.monotonic() < end:
                time.sleep(0.005)
        monkeypatch.setattr("skellycam.core.camera.capture.camera_loop.CameraLoop._flush_diagnostics", close_dict_arrives)
        run = HubRun(app, hub, found.cameras, files, rounds=rounds, look_s=1.2, gap_s=0.0, limit_s=20.0, kernel=lambda since: [])
        run.detect(found.others)
        factory.log = files.log_path
        if break_run is not None:
            break_run(run, factory)
        problems = run.run(part)
    return problems, lines_of(files), factory


def lines_of(files):
    text = files.results.read_text(encoding="utf-8")
    assert "SECRET" not in text + files.log_path.read_text(encoding="utf-8"), "a serial in the results"
    return [json.loads(line) for line in text.splitlines()]


def kinds(lines, kind):
    return [line for line in lines if line["kind"] == kind]


OV1, OV2, C9, AR = "a-OV9281", "b-OV9281", "c-C922", "d-AR0234"


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_camera_alone(monkeypatch, tmp_path):
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "A2")
    assert problems == []
    header, request, look, close, end = lines
    assert list(header["cameras"]) == [OV1, OV2, C9]
    assert header["cameras"][OV2] == dict(usb_id="1bcf:2cd1", port="3-1.2", usb3=False,
                                          reserved_bytes={"0": 0, "8": 1280, "9": 1984, "10": 2880})
    facts = request["cameras"][OV2]
    assert (facts["state"], facts["code"], facts["usb_alt"], facts["usb_alt_bytes"]) == ("ready", None, 10, 2880), facts
    assert 0 < facts["grant_ms"] < facts["end_state_ms"] and facts["t_first_frame_ms"] > 0, facts
    counters = look["counters"][OV2]
    assert counters["reserved_mbit_s"] == 184.3 and counters["sent_mbit_s"] > 0, counters
    assert (counters["error_flag_frames"], counters["sequence_gaps"]) == (0, 0) and counters["frames"] > 0, counters
    done = close["cameras"][OV2]
    assert (done["usb_alt_before"], done["usb_alt_after"], done["usb_alt_left"], done["tries"]) == (10, 0, 0, 0), done
    assert done["free_ms"] is not None and close["cut"] == {} and end["problems"] == []
    # the open comes after its line in the log, and no call went to a node of another camera
    (camera, line), = factory.opened_after
    assert camera.port == "3-1.2" and " open: part A2 round 1" in line and OV2 in line, line
    assert {call.split(":")[0] for call in factory.hub.calls if call.startswith("video")} == {"video2", "video3"}


@pytest.mark.capture_timing
def test_t_unx_142_dry_all_at_once_with_a_refusal(monkeypatch, tmp_path):
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "B1", rounds=2)
    assert problems == [] and len(kinds(lines, "close")) == 2
    for request in kinds(lines, "request"):
        refused = [label for label, facts in request["cameras"].items() if facts["state"] == "failed"]
        assert len(refused) == 1, request
        facts = request["cameras"][refused[0]]
        assert (facts["code"], facts["errno"], facts["grant_ms"]) == ("usb-bandwidth", errno.ENOSPC, None), facts
        assert sorted([*request["grant_order"], *refused]) == [OV1, OV2, C9], request


@pytest.mark.capture_timing
def test_t_unx_142_dry_the_usb_3_camera_of_the_hub(monkeypatch, tmp_path):
    """`SKELLYCAM_HUB_USB3=1`: it runs beside the refusal, and a frame that it loses is a problem."""
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), "B2", usb3=True)
    assert problems == [] and kinds(lines, "cameras")[0]["cameras"][AR]["usb3"] is True
    states = {label: facts["state"] for label, facts in kinds(lines, "request")[0]["cameras"].items()}
    assert states[AR] == "ready" and sorted(states.values()) == ["failed", "ready", "ready", "ready"], states

    def lose_a_frame(run, factory):
        real = run._diagnostics
        run._diagnostics = lambda label: {**real(label), **(dict(sequence_gaps=1, sequence_lost=2) if label == AR else {})}
    problems, _, _ = dry_run(monkeypatch, tmp_path / "lost", FakeHub(), "B2", usb3=True, break_run=lose_a_frame)
    assert len(problems) == 1 and f"the USB 3 camera {AR} is ready with" in problems[0] and "(1, 2)" in problems[0]


@pytest.mark.capture_timing
def test_t_unx_142_dry_an_order_by_joins(monkeypatch, tmp_path):
    problems, lines, factory = dry_run(monkeypatch, tmp_path, FakeHub(), "C6")
    joins = kinds(lines, "request")
    assert problems == [] and [list(join["cameras"]) for join in joins] == [[C9], [OV2], [OV1]]
    assert [join["cameras"][label]["state"] for join, label in zip(joins, (C9, OV2, OV1))] == ["ready", "ready", "failed"]
    assert sorted(joins[2]["counters_before"]) == [OV2, C9]  # the running cameras before the refused join, and after it
    assert sorted(kinds(lines, "look")[2]["counters"]) == [OV2, C9]
    assert [camera.port for camera, _ in factory.opened_after] == ["3-1.3", "3-1.2", "3-1.1"]


@pytest.mark.capture_timing
@pytest.mark.parametrize("part", ["D1", "D2"])
def test_t_unx_142_dry_a_retry_after_a_refusal(monkeypatch, tmp_path, part):
    # each pair fits, so the retry passes after any unselect
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(), part)
    first, *later = kinds(lines, "request")
    refused, = [label for label, facts in first["cameras"].items() if facts["state"] == "failed"]
    assert problems == [] and len(later) == (1 if part == "D1" else 2)
    assert later[-1]["cameras"][refused]["state"] == "ready", later
    (stopped, free_ms), = later[0]["unselected_free_ms"].items()
    assert stopped != refused and free_ms is not None
    assert sorted(kinds(lines, "look")[-1]["counters"]) == sorted({OV1, OV2, C9} - {stopped})


@pytest.mark.capture_timing
def test_t_unx_142_dry_no_refusal_and_a_kept_reservation(monkeypatch, tmp_path):
    problems, lines, _ = dry_run(monkeypatch, tmp_path, FakeHub(budget=9000), "D1")
    assert problems == [] and "refused no camera" in kinds(lines, "note")[0]["text"]
    problems, lines, _ = dry_run(monkeypatch, tmp_path / "kept", FakeHub(budget=9000, kept=("3-1.2",)), "E")
    facts = kinds(lines, "close")[0]["cameras"]
    assert (facts[OV2]["tries"], facts[OV2]["usb_alt_left"], facts[OV2]["free_ms"]) == (2, 10, None), facts
    assert facts[OV1]["tries"] == 0 and facts[OV1]["free_ms"] is not None
    assert len(problems) == 1 and OV2 in problems[0] and kinds(lines, "end")[0]["problems"] == problems


@pytest.mark.capture_timing
def test_t_unx_142_dry_a_dead_camera_ends_the_run(monkeypatch, tmp_path):
    def stop_the_frames(run, factory):
        look = run._look

        def paused(name):
            factory.feeders[run.by_label[OV2].camera_id].paused.set()
            time.sleep(2.5)
            look(name)
        run._look = paused
    hub = FakeHub()
    with pytest.raises(Stopped, match=f"{OV2} is dead: stalled"):
        dry_run(monkeypatch, tmp_path, hub, "A2", rounds=3, break_run=stop_the_frames)
    lines = lines_of(Files(tmp_path / "results.jsonl"))
    assert len(kinds(lines, "request")) == 1 and "stalled" in kinds(lines, "end")[0]["problems"][-1]
    assert not any(node.streaming for node in hub.nodes.values()) and hub.handles == {}, "a node is open"


@pytest.mark.capture_timing
def test_t_unx_142_dry_no_camera_process_stays_after_a_failure(monkeypatch, tmp_path):
    """With real camera processes: the run fails while they stream."""
    before = set(multiprocessing.active_children())
    files = Files(tmp_path / "results.jsonl")
    with pytest.raises(RuntimeError, match="the test breaks"):
        with v4l2_app(monkeypatch, V4L2AppFactory(count=2), workers="process") as app:
            with hub_run.closed_at_the_end(app, files):
                app.detect()
                assert app.apply_all().status_code == 200
                running = set(multiprocessing.active_children()) - before
                assert len(running) >= 2
                raise RuntimeError("the test breaks")
    assert set(multiprocessing.active_children()) <= before and not any(child.is_alive() for child in running)
    assert "ended by force: none" in files.log_path.read_text(encoding="utf-8")


def test_t_unx_142_sigterm_closes_the_app(tmp_path, monkeypatch):
    closed, old = [], signal.getsignal(signal.SIGTERM)
    monkeypatch.setattr(hub_run, "end_children", lambda: [])
    with pytest.raises(KeyboardInterrupt, match="SIGTERM"):
        with hub_run.closed_at_the_end(SimpleNamespace(close=lambda: closed.append(True)), Files(tmp_path / "r.jsonl")):
            signal.raise_signal(signal.SIGTERM)
    assert closed == [True] and signal.getsignal(signal.SIGTERM) is old


def _sleep_long():
    time.sleep(60)


def test_t_unx_142_a_child_that_does_not_end_is_ended_by_force():
    child = multiprocessing.get_context("spawn").Process(target=_sleep_long, name="stuck")
    child.start()
    assert "stuck" in hub_run.end_children() and not child.is_alive()


def ports_of(found):
    return [(camera.label, camera.port) for camera in found.cameras]


def test_t_unx_142_the_set_comes_from_the_hub():
    """Two cameras with one USB id and one serial text differ by their port. The other cameras are held."""
    hub = FakeHub()
    found = hub_run.find_set(hub)
    assert (found.hub, found.count, ports_of(found)) == ("3-1", 3, [(OV1, "3-1.1"), (OV2, "3-1.2"), (C9, "3-1.3")])
    assert len({camera.camera_id for camera in found.cameras}) == 3 and len(found.others) == 3
    assert ports_of(hub_run.find_set(hub, usb3=True))[3:] == [(AR, "4-1.4")]
    # the hub with the most cameras, or the one that is named, also a hub behind a hub
    two = {"3-1.1": OV9281, "3-1.2": C922, "3-2.1": AR0234, "3-2.3.10": OV9281, "3-2.3.2": C922}
    assert ports_of(hub_run.find_set(FakeHub(ports=two))) == [
        ("a-AR0234", "3-2.1"), ("b-C922", "3-2.3.2"), ("c-OV9281", "3-2.3.10")]
    assert [port for _, port in ports_of(hub_run.find_set(FakeHub(ports=two), "3-1"))] == ["3-1.1", "3-1.2"]
    assert [port for _, port in ports_of(hub_run.find_set(FakeHub(ports=two), "3-2.3"))] == ["3-2.3.2", "3-2.3.10"]
    # the Kiyo Pro and a camera of SKELLYCAM_HARDWARE_HOLD are never in the set, also behind the hub
    ports = {"3-1.1": KIYO, "3-1.2": OV9281, "3-1.3": C922, "3-1.4": AR0234}
    found = hub_run.find_set(FakeHub(ports=ports), held_names=["c922"])
    assert ports_of(found) == [("a-OV9281", "3-1.2"), ("b-AR0234", "3-1.4")] and list(found.neighbours) == ["3-1.1", "3-1.3"]
    assert len(found.others) == 2


def test_t_unx_142_the_run_refuses_a_hub_with_too_few_cameras():
    # the cameras of the other half do not count
    hub = FakeHub(ports={"3-1.2": C922, "3-3": OV9281, "4-1.1": AR0234, "4-1.3": AR0234, "4-3": KIYO})
    hub.calls.clear()
    with pytest.raises(Refused, match=r"the hub 3-1 has 1\. Found: C922 at 3-1\.2 \(USB 2\), OV9281 at 3-3 \(USB 2\), AR0234 at "
                                      r"4-1\.1 \(USB 3\), .*2.*0e05 at 4-3 \(USB 3, held\)"):
        hub_run.find_set(hub)
    with pytest.raises(Refused, match="the hub 3-7 has 0"):
        hub_run.find_set(FakeHub(), "3-7")
    with pytest.raises(Refused, match=r"the hub \(none\) has 0. Found: no camera"):
        hub_run.find_set(FakeHub(ports={}))
    with pytest.raises(Refused, match="no camera of the test is behind the USB 3 half 4-1"):
        hub_run.find_set(FakeHub(ports={"3-1.1": OV9281, "3-1.2": C922}), usb3=True)
    lost = FakeHub()
    lost.links.pop("/sys/bus/usb/devices/3-1/port/peer/device")
    with pytest.raises(Refused, match="does not tell the USB 3 half"):
        hub_run.find_set(lost, usb3=True)
    assert hub.calls == [], "no call goes to a node"


def test_t_unx_142_the_parts_for_a_count_of_cameras():
    def run(count):
        return [part for part in hub_run.PARTS if hub_run.not_for(part, count) is None]
    assert run(2) == ["A1", "A2", "B1", "B2", "E"]
    assert "only A, B and E run" in hub_run.not_for("C1", 2)
    assert run(3) == ["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "C4", "C5", "C6", "D1", "D2", "E"]
    assert len(set(hub_run.orders(3))) == 6
    for count in (4, 5, 6):
        found = hub_run.orders(count)
        assert len(set(found)) == 6 and all(sorted(order) == list(range(count)) for order in found)
        assert {order[0] for order in found} == {order[-1] for order in found} == set(range(count))


def test_t_unx_142_a_camera_in_use_refuses_the_run(tmp_path):
    hub = FakeHub(ports={**USUAL, "3-1.4": KIYO})
    found = hub_run.find_set(hub)
    folder = tmp_path / "123" / "fd"
    folder.mkdir(parents=True)
    (tmp_path / "123" / "comm").write_text("other-app\n")
    hub_run.refuse_when_in_use(hub, found, proc=str(tmp_path))
    os.symlink("/dev/video3", folder / "7")  # the metadata node of the second OV9281
    with pytest.raises(Refused, match="other-app has b-OV9281 at 3-1.2 open"):
        hub_run.refuse_when_in_use(hub, found, proc=str(tmp_path))
    hub.set_alt(hub.cameras[6], 10)
    with pytest.raises(Refused, match="the held camera at 3-1.4 has the alternate setting 10"):
        hub_run.refuse_when_in_use(hub, found, proc=str(tmp_path / "none"))
    hub.set_alt(hub.cameras[2], 9)
    with pytest.raises(Refused, match="c-C922 at 3-1.3 has the alternate setting 9"):
        hub_run.refuse_when_in_use(hub, found, proc=str(tmp_path / "none"))


def test_t_unx_142_the_bytes_and_the_kernel_lines():
    assert hub_run.reserved_bytes(descriptors({1: 192, 7: 1024, 11: 3060}), 1) == {0: 0, 1: 192, 7: 1024, 11: 3060}
    assert hub_run.reserved_bytes(b"\x00\x04", 1) == {}
    # USB 3: the endpoint has packets of 1024 bytes, and its companion has the bytes of an interval of 2 microframes
    fast = bytes((9, 4, 1, 1, 1, 0x0E, 2, 0, 0, 7, 5, 0x81, 5, 0, 4, 2, 6, 0x30, 3, 0, 0, 16))
    assert hub_run.reserved_bytes(fast, 1) == {1: 2048}
    entry = dict(__REALTIME_TIMESTAMP="1000000", _HOSTNAME="secret-host")
    text = "\n".join(json.dumps({**entry, "MESSAGE": message}) for message in (
        "usb 1-4.2: Not enough bandwidth for altsetting 9", "usb 1-4.2: SerialNumber: 123", [1, 2]))
    assert hub_run.parse_kernel_lines(text) == [
        ["1970-01-01T00:00:01.000+00:00", "usb 1-4.2: Not enough bandwidth for altsetting 9"]]
    # 60 frames of 100 kB in 2 s
    assert hub_run.sent_mbit_s([[i, i, 0, i * 33_333_333, 100_000] for i in range(61)]) == 24.0
    assert hub_run.sent_mbit_s([]) is None

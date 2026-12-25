"""The Windows part of the hardware suite (specs/windows-capture.md 16.9), with no camera.

T-UNX-242: with fakes, on each system. T-UNX-243: the calls of Windows, on a Windows computer with no camera, for example the CI.
T-UNX-244: the heat rule: no long run without a heat stop. T-UNX-253: what keeps Windows awake, and when it turns the screen off.
"""

import ctypes
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.corrupt import CorruptImages
from skellycam.core.camera.capture.media_foundation import detect
from skellycam.core.camera.capture.source import CapturedFrame, FrameLog
from skellycam.core.device_detection.usb_tree import Device
from skellycam.tests.capture import fast_run, run_linux, run_platform, run_windows
from skellycam.tests.capture.camera_guard import KIYO_PRO
from skellycam.tests.capture.corrupt_cause_run import COLUMNS, USB_LINE, disk_facts
from skellycam.tests.capture.fake_source import synthetic_jpeg
from skellycam.tests.capture.fast_session import propose, start
from skellycam.tests.capture.machine_profile import FULL, HD, places_of
from skellycam.tests.capture.run_platform import FLAGGED, Refused
from skellycam.tests.capture.test_run_platform import ON_LINUX, use
from skellycam.tests.capture.test_v4l2_fast import checked, cool, dry_fast, trial, write  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub import kinds, own_children  # noqa: F401 - a fixture

ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="it calls Windows")
GLOBAL, MAIN, SECOND, OV = "32e4:5234", "1bcf:2d50", "1bcf:2d50", "1bcf:2cd1"


# ----- T-UNX-242: with fakes -----

class FakeWindows:
    """Cameras as {port: (USB id, the name that the camera gives, the class of its speed)}. A port `1-4.2` is behind a hub."""

    def __init__(self, cameras: dict, virtual: bool = True):
        self.places = {port: (f"USB\\VID_{usb_id[:4]}&PID_{usb_id[5:]}\\serial-{number}".lower(), *more)
                       for number, (port, (usb_id, *more)) in enumerate(cameras.items())}
        self.virtual = virtual

    def _path(self, port):
        return "\\\\?\\" + self.places[port][0].replace("\\", "#") + "#{e5323777-f976-4f5b-9b55-b94699c46e44}\\global"

    def cameras(self):
        found = [detect.MediaFoundationDeviceInfo(
            index=number, name="USB Camera", path=self._path(port), vendor_id=int(instance[8:12], 16), product_id=int(instance[17:21], 16))
            for number, (port, (instance, *_)) in enumerate(self.places.items())]
        return found + [detect.MediaFoundationDeviceInfo(index=9, name="OBS Virtual Camera", path="\\\\?\\root#x", virtual=True)] * self.virtual

    def controllers(self):
        roots = [Device(instance=f"root-{number}", name="root", port=0, ports=[]) for number in (1, 2)]
        for port, (instance, *_) in self.places.items():
            number, *chain = [int(one) for one in re.split(r"[-.]", port)]
            above = roots[number - 1]
            for hub in chain[:-1]:
                below = next((child for child in above.children if child.port == hub), None)
                if below is None:
                    below = Device(instance=f"hub-{number}-{hub}", name="hub", port=hub, ports=[])
                    above.children.append(below)
                above = below
            above.children.append(Device(instance=instance, name="camera", port=chain[-1], ports=None, camera=True, instances=[instance]))
        return [Device(instance=f"pci-{number}", name="xHCI", port=0, ports=None, children=[root]) for number, root in enumerate(roots, 1)]

    def _of(self, path):
        return next(more for port, (_, *more) in self.places.items() if self._path(port) == path)

    def product(self, path):
        return self._of(path)[0]

    def link(self, path):
        return self._of(path)[1]


CAMERAS = {"1-2": (OV, "OV9281 Camera", "USB 2"), "1-17": (SECOND, "DECXIN Camera", "USB 3"), "1-18": (MAIN, "DCXIN Camera", "USB 3"),
           "2-3.4": (GLOBAL, "Global Shutter", "USB 3"), "2-1": (KIYO_PRO, "Razer Kiyo Pro", "USB 3")}


@pytest.fixture
def on_windows(monkeypatch):
    """The shared files take the Windows part. No call of Windows runs."""
    monkeypatch.setitem(run_platform.MODULES, sys.platform, "run_windows")
    monkeypatch.setattr(run_windows, "thermal_zones", lambda: {"TZ00": (45.0, 100.0)})
    monkeypatch.setattr(run_windows, "processor_limit", lambda: (2800, 2800))
    monkeypatch.setattr(run_windows, "graphics_heat", lambda: [])
    monkeypatch.setattr(run_windows, "_screen", lambda: SimpleNamespace(on=True))
    return FakeWindows(CAMERAS)


def test_t_unx_242_the_profile_that_windows_shows(monkeypatch, on_windows, tmp_path):
    more = FakeWindows({**CAMERAS, "2-7": (MAIN, "DCXIN Camera", "USB 3"), "2-8": ("046d:085c", "C922", "USB 2")})
    places = places_of(json.loads(json.dumps(propose(more))))
    assert [(place.label, place.port, place.speed, place.large, place.second_app_fps, place.auto_exposure) for place in places] == [
        ("Global-Shutter", "2-3.4", 5000, FULL, 200.0, True), ("main-AR0234", "1-18", 5000, FULL, None, False),
        ("second-AR0234", "1-17", 5000, FULL, None, False), ("OV9281", "1-2", 480, HD, None, False),
        ("AR0234-2-7", "2-7", 5000, FULL, None, False), ("C922-2-8", "2-8", 480, HD, None, False)], "the Kiyo Pro is in no profile"
    use(monkeypatch, *places)
    found, facts = fast_run.check_step(more, tmp_path / "r.jsonl", "T1", free=lambda folder: 112e9)
    assert found.allowed == {place.port: place.usb_id for place in places} and set(found.neighbours) == {"2-1"} and facts["left_out"] == []
    with pytest.raises(Refused, match="AR0234-2-7 is not at 2-7. Found there: no camera"):
        fast_run.check_step(on_windows, tmp_path / "r.jsonl", "T1", free=lambda folder: 112e9)
    slow = FakeWindows({**more_of(more), "2-7": (MAIN, "DCXIN Camera", "USB 2")})
    with pytest.raises(Refused, match="AR0234-2-7 at 2-7 runs at 480 Mbit/s, not at 5000"):
        fast_run.check_step(slow, tmp_path / "r.jsonl", "T1", free=lambda folder: 112e9)


def more_of(system):
    return {port: (f"{instance[8:12]}:{instance[17:21]}", *more) for port, (instance, *more) in system.places.items()}


def test_t_unx_242_only_the_cameras_of_the_run_open(monkeypatch, on_windows):
    ids = {run_windows.port_and_id(camera)[0]: camera.camera_id for camera in run_windows.scan(on_windows)}
    assert set(ids) == set(CAMERAS), "a virtual camera is no camera of the scan"
    allowed = {"1-2": OV, "1-17": SECOND, "2-1": KIYO_PRO, "1-18": GLOBAL}  # also a wrong USB id, and the Kiyo Pro by an error
    ours, others = run_windows.ids_of(on_windows, allowed)
    assert ours == {ids["1-2"], ids["1-17"]} and others == {ids["1-18"], ids["2-3.4"], ids["2-1"]}
    calls, manager = [], SimpleNamespace(source_factory=None)
    monkeypatch.setattr(detect, "detect_media_foundation_cameras", lambda **options: calls.append(options) or [])
    monkeypatch.setattr("skellycam.tests.capture.capture_hardware.HardwareApp", lambda monkeypatch, source: SimpleNamespace(manager=manager))
    run_windows.guarded_app(monkeypatch, on_windows, allowed)
    detect.detect_media_foundation_cameras(modes=True, known=None, hold=frozenset({"abcd"}))
    detect.detect_media_foundation_cameras(modes=False)
    assert calls == [dict(modes=True, known=None, hold=others | {"abcd"}), dict(modes=False)], calls
    assert manager.source_factory.args == (ours,)


def test_t_unx_242_the_small_answers(on_windows):
    refused = run_windows.refused_for_bandwidth
    assert refused("usb-bandwidth", 0x800718CF, False) and refused("usb-bandwidth", 0x800718CF - (1 << 32), False)
    assert not refused(None, None, True) and not refused("open-failed", 0x80070005, True)
    # MF_E_HW_MFT_FAILED_START_STREAMING: another program has the camera, or the bus has no room
    assert refused("camera-in-use", 0xC00D3704, True) and not refused("camera-in-use", 0xC00D3704, False)
    assert not refused("camera-in-use", 0xC00D3EA3, True), "this one is a camera in use only"
    row = run_windows.SystemLook(Path(".")).row(45.0) if sys.platform == "win32" else [1, 5.0, 2.0, 3, None, None, None, None, None, 45.0, True, None, None, None, None]
    assert len(row) == len(COLUMNS)
    facts = disk_facts([row, [row[0] + 1, row[1] + 7, *row[2:]]])
    assert (facts["written_mb"], facts["most_waiting_mb"], facts["flushes"], facts["screen_on"]) == (7.0, None, None, 1.0), facts
    assert disk_facts([[*row[:10], None, *row[11:]]] * 2)["screen_on"] is None and facts["cores"] is None


def event(provider, number, data, at="2026-12-24T20:00:00.1234567Z"):
    return (f'<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System><Provider Name="{provider}"/><EventID>{number}</EventID>'
            f'<TimeCreated SystemTime="{at}"/><Computer>the-name-of-the-computer</Computer></System><EventData>{data}</EventData></Event>')


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-16-le"])
def test_t_unx_242_the_events_of_windows(encoding):
    text = "<Events>" + event("Microsoft-Windows-Kernel-PnP", 219, "<Data Name='a'>USB\\VID_1BCF&amp;PID_2D50\\SN-0001</Data><Data>5</Data>") + event(
        "Service Control Manager", 7036, "<Data>Windows Update</Data>") + event("Microsoft-Windows-Kernel-Power", 42, "") + "</Events>"
    found = run_windows.parse_events(text.encode(encoding))
    assert found == [["2026-12-24T20:00:00.1234567Z", "Microsoft-Windows-Kernel-PnP event 219: USB\\VID_1BCF&PID_2D50 5"],
                     ["2026-12-24T20:00:00.1234567Z", "Microsoft-Windows-Kernel-Power event 42: "]], "no serial and no name of the computer"
    assert len(run_windows.parse_events(text.encode(encoding), USB_LINE)) == 1, "C4 ends only for a line about USB"
    assert run_windows.parse_events(b"") == [] and "no XML" in run_windows.parse_events(b"<Events>")


class FakeSource:
    """The parts of `MediaFoundationSource` that `ClockData` uses. T-UNX-243 checks them on the real one."""

    def __init__(self, images):
        self.images, self.number, self.corrupt_images, self._frame_log = images, 0, CorruptImages(), FrameLog()

    def _frame(self, arrival_ns, sample):
        payload, stamp_ns, gap = self.images[self.number]
        self._frame_log.add(self.number, None, stamp_ns, arrival_ns, len(payload))
        self.corrupt_images.add_frame(arrival_ns, payload)
        self.number += 1
        return CapturedFrame(payload=payload, format="MJPG", arrival_ns=arrival_ns, sample_ns=stamp_ns or 0, delivered_len=len(payload), driver_error=False,
                             source_frame_number=self.number - 1, discontinuity=gap, sample_source="driver")


def test_t_unx_242_the_clock_data(tmp_path):
    good = synthetic_jpeg(1280, 720)
    source = FakeSource([(good, 1000, False), (good[:-2], 2000, False), (good, None, True), (good, 4000, False)])
    data = run_windows.ClockData(source, tmp_path / "clock-1-a.bin")
    frames = [source._frame(at, None) for at in (1500, 2500, 3500, 4500)]
    data.close(time.monotonic() + 5)
    assert [frame.source_frame_number for frame in frames] == [0, 1, 2, 3]
    assert fast_run.read_clock(tmp_path / "clock-1-a.bin") == [
        (0, 1500, 1000, -1, -1, -1, 0), (1, 2500, 2000, -1, -1, -1, FLAGGED), (2, 3500, -1, -1, -1, -1, 0), (3, 4500, 4000, -1, -1, -1, 0)]
    facts = fast_run.clock_facts(tmp_path / "clock-1-a.bin")
    assert (facts["rows"], facts["discontinuities"], facts["pairs"]) == (4, 1, 0), facts


# ----- T-UNX-243: the calls of Windows -----

@ON_WINDOWS
def test_t_unx_243_the_lock_and_the_files(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text("one\n")
    code = ("import sys\nfrom skellycam.tests.capture import run_windows\n"
            "try:\n    run_windows.lock(open(sys.argv[1], 'ab'))\nexcept BlockingIOError:\n    print('held')\nelse:\n    print('free')")

    def other():
        return subprocess.run([sys.executable, "-c", code, str(path)], capture_output=True, text=True, timeout=120).stdout.split()[-1:]
    with path.open("ab") as file:
        run_windows.lock(file)
        assert other() == ["held"]
        with path.open("ab+") as second:  # the run adds its lines through another handle
            second.write(b"two\n")
        assert path.read_text().split() == ["one", "two"]
    assert other() == ["free"]
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "b.csv").write_text("x")
    run_windows.sync_all(tmp_path)
    assert run_windows.file_system(tmp_path) and Path(run_windows.memory_folder()).is_dir()


@ON_WINDOWS
def test_t_unx_243_a_step_has_its_own_console(tmp_path):
    """So the close of the console of the session does not reach it."""
    code = ("import ctypes\nfound = (ctypes.c_uint32 * 64)()\ncount = ctypes.windll.kernel32.GetConsoleProcessList(found, 64)\n"
            "print(list(found[:count]))")
    child = start(tmp_path, tmp_path / "results.jsonl", "T1", tmp_path / "a.out", lambda folder, part: [sys.executable, "-c", code])
    assert child.wait(60) == 0
    seen = json.loads((tmp_path / "a.out").read_text())
    assert seen and os.getpid() not in seen, "the step is in the console of the session"


class FakeCall:
    def __init__(self, act):
        self.act = act  # `argtypes` and `restype` can be set

    def __call__(self, *arguments):
        return self.act(*arguments)


@pytest.mark.parametrize("screen_on, flags", [(True, 0x80000003), (False, 0x80000001)])
def test_t_unx_253_what_keeps_windows_awake(monkeypatch, screen_on, flags):
    """0x80000000: until the next call; 0x1: the system stays awake; 0x2: the screen stays on."""
    calls = []
    kernel32 = SimpleNamespace(SetThreadExecutionState=FakeCall(lambda state: calls.append(state) or 0x80000000))
    monkeypatch.setattr(ctypes, "WinDLL", lambda name: kernel32, raising=False)
    with run_windows.stay_awake(screen_on):
        assert calls == [flags]
    assert calls == [flags, 0x80000000], "after it, the thread asks for nothing"


@pytest.mark.parametrize("no_scheme, code, seconds, answer", [(0, 0, 600, 600), (0, 0, 0, 0), (0, 2, 600, None), (2, 0, 600, None)])
def test_t_unx_253_when_windows_turns_the_screen_off(monkeypatch, no_scheme, code, seconds, answer):
    freed = []

    def read(root, scheme, group, setting, value):
        assert bytes(group._obj.bytes) == uuid.UUID("7516b95f-f776-4464-8c53-06167f40cc99").bytes_le
        assert bytes(setting._obj.bytes) == uuid.UUID("3c0bc021-c8a8-4e07-a973-6b14cbcb2b7e").bytes_le
        value._obj.value = seconds
        return code
    libraries = dict(powrprof=SimpleNamespace(PowerGetActiveScheme=FakeCall(lambda root, scheme: no_scheme), PowerReadACValueIndex=FakeCall(read)),
                     kernel32=SimpleNamespace(LocalFree=FakeCall(freed.append)))
    monkeypatch.setattr(ctypes, "WinDLL", libraries.get, raising=False)
    assert run_windows.screen_off_after() == answer and len(freed) == (0 if no_scheme else 1)


def test_t_unx_253_the_screen_on_windows(monkeypatch, on_windows):
    for state in (True, False, None):
        monkeypatch.setattr(run_windows, "_screen", lambda: SimpleNamespace(on=state))
        assert run_windows.screen_on() is state


@ON_WINDOWS
def test_t_unx_243_the_state_of_the_computer(tmp_path):
    assert run_windows.memory_mb({})["main"] > 1
    assert run_windows.on_ac_power() in (True, False, None)
    zones, graphics = run_windows.thermal_zones(), run_windows.graphics_heat()
    assert all(0 <= limit <= 100 for _, limit in zones.values()) and all(celsius is None or 0 < celsius < 120 for celsius in graphics)
    assert (run_windows.no_heat_stop() is None) == (None not in graphics and bool(graphics or any(
        celsius is not None for celsius, _ in zones.values())))
    limit = run_windows.processor_limit()
    assert limit is None or 0 < limit[0] and 0 < limit[1]
    assert isinstance(run_windows.zones_near_a_trip(), list)
    assert isinstance(run_windows.system_lines(time.time() - 3600), list), "the system log cannot be read"
    look = run_windows.SystemLook(tmp_path)
    assert look.screen.code == 0 and len(look.row(None)) == len(COLUMNS)
    assert run_windows.system_version(None).startswith("Windows 10.")
    assert abs(time.monotonic_ns() - time.perf_counter_ns()) < 1e9, "the runs compare the two clocks"
    for screen_on in (True, False):
        with run_windows.stay_awake(screen_on):
            pass
    assert run_windows.screen_on() in (True, False, None)
    assert (after := run_windows.screen_off_after()) is None or after >= 0


@ON_WINDOWS
def test_t_unx_243_performance_counters_give_values():
    """A counter that each Windows computer has. The thermal zones can be missing."""
    values, = run_windows.Counters(r"\LogicalDisk(*)\% Free Space").read()
    assert values and all(value >= 0 for value in values.values()), values
    with pytest.raises(OSError, match="performance counter"):
        run_windows.Counters(r"\No Such Object(*)\No Such Counter")


@ON_WINDOWS
def test_t_unx_243_the_hooks_fit_the_source(tmp_path):
    from skellycam.core.camera.capture.media_foundation.source import MediaFoundationSource

    source = MediaFoundationSource()
    data = run_windows.ClockData(source, tmp_path / "clock.bin")
    assert source._frame == data.frame and source.corrupt_images.count == 0 and len(source._frame_log.rows) == 0
    row = FrameLog()
    row.add(0, None, 5, 6, 7)
    assert row.rows[-1][2] == 5


@ON_WINDOWS
def test_t_unx_243_the_device_list_opens_no_camera():
    cameras = run_windows.scan(run_windows.real_system())
    assert all(run_windows.port_and_id(camera) == ("", "") or re.fullmatch(r"\d+-[\d.]+", camera.port) for camera in cameras)


# ----- T-UNX-244: the heat rule -----

def take_line(step, heat):
    return dict(kind="fast take", part=step, heat_c=heat)


def test_t_unx_244_no_long_run_without_a_heat_stop(monkeypatch, on_windows, tmp_path):
    results = tmp_path / "r.jsonl"
    write(results, take_line("T1", [45.0, 60.2, 71.0]), take_line("T2", [27.8, 27.8, 27.8]), take_line("T3", None), take_line("T4", [45.0, 50.0, 52.0]))
    for step in ("T1", "T2", "F1", "C4", "C5"):
        fast_run.refuse_with_no_heat_stop(results, step)
    for step in ("F2", "F3"):
        with pytest.raises(Refused, match="can be a fixed number: only the trials of 60 s can run"):
            fast_run.refuse_with_no_heat_stop(results, step)
    monkeypatch.setattr(run_windows, "thermal_zones", lambda: {})
    for step in ("T1", "T2", "T3"):
        fast_run.refuse_with_no_heat_stop(results, step)
    for step in ("F1", "C4", "F5A"):
        with pytest.raises(Refused, match="gives no thermal zone .*: only the trials of 60 s can run"):
            fast_run.refuse_with_no_heat_stop(results, step)


def test_t_unx_225_no_step_c4_to_c7_on_windows(monkeypatch, on_windows, tmp_path):
    """The steps count corrupt images, and Windows shows too few of them. The verdict of each other step says so."""
    steps = fast_run.steps_of(fast_run.PLANS)
    assert not set(fast_run.CAUSE_STEPS) & set(steps) and "F4" in steps and len(fast_run.CAUSE_STEPS) == 4
    monkeypatch.setattr(fast_run, "STEPS", steps)
    for step in fast_run.CAUSE_STEPS:
        with pytest.raises(Refused, match=f"step {step} runs on Linux only: .* error flag of the Linux driver"):
            fast_run.check_step(None, tmp_path / "r.jsonl", step)
    text = fast_run.verdict_text(dict(reliable=None, not_measured=list(run_windows.NOT_MEASURED.values()), reasons=[]))
    assert text.startswith("NO FAULT FOUND") and "most corrupt images are not seen" in text


def test_t_unx_244_the_signs_of_a_throttled_processor(monkeypatch, on_windows):
    assert run_windows.zones_near_a_trip() == [] and run_windows.package_temperature() == 45.0
    monkeypatch.setattr(run_windows, "thermal_zones", lambda: {"TZ00": (96.0, 70.0), "TZ01": (None, 100.0)})
    monkeypatch.setattr(run_windows, "processor_limit", lambda: (1400, 2800))
    assert run_windows.zones_near_a_trip() == ["the thermal zone TZ00 lets the processor run at 70 %", "Windows limits the processor to 1400 of 2800 MHz"]
    assert run_windows.package_temperature() == 96.0


@ON_LINUX
@pytest.mark.capture_timing
def test_t_unx_244_a_throttled_processor_ends_a_recording(monkeypatch, tmp_path):
    """The heat is not measured. One sign of a throttle that stays ends the recording, and short ones do not."""
    monkeypatch.setattr(run_linux, "NOT_MEASURED", {"heat": "the heat"})
    options = dict(seconds=4.0, hot_s=0.5, temperature=lambda: None)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path / "hot", "T1", zones=lambda: ["throttled"], **options)
    assert any("it was hot for more than 0.5 s: throttled" in text for text in problems) and not kinds(lines, "trial"), problems
    seen = []

    def one_time():
        seen.append(1)
        return ["throttled"] if len(seen) == 3 else []
    monkeypatch.setattr(fast_run, "COOL_S", 0.2)
    problems, lines, _ = dry_fast(monkeypatch, tmp_path / "short", "T1", zones=one_time, **options)
    assert not any("hot" in text for text in problems) and kinds(lines, "trial"), problems


def test_t_unx_244_counters_that_fail_give_no_heat_stop(monkeypatch):
    """A counter that fails in a run is no cool processor."""
    def fails():
        raise OSError("a performance counter gave 0x800007D5")
    monkeypatch.setattr(run_windows, "graphics_heat", lambda: [])
    monkeypatch.setattr(run_windows, "_thermal_counters", lambda: SimpleNamespace(read=fails))
    assert run_windows.thermal_zones() == {} and run_windows.package_temperature() is None
    assert "Windows gives no thermal zone" in run_windows.no_heat_stop()
    # the limits are there, and the temperatures are not
    monkeypatch.setattr(run_windows, "_thermal_counters", lambda: SimpleNamespace(read=lambda: [{}, {"TZ00": 100.0}]))
    monkeypatch.setattr(run_windows, "processor_limit", lambda: None)
    assert run_windows.thermal_zones() == {"TZ00": (None, 100.0)} and run_windows.package_temperature() is None, "never 0 C"
    assert run_windows.zones_near_a_trip() == [] and "temperature" in run_windows.no_heat_stop()


def test_t_unx_244_the_graphics_chip_beside_a_fixed_zone(monkeypatch, on_windows, tmp_path):
    """The zone of the laptop of the user gives 24.9 C at each load."""
    monkeypatch.setattr(run_windows, "thermal_zones", lambda: {"THM": (24.9, 100.0)})
    limit = fast_run.HeatLimit(60.0)
    for celsius, near in ((49.0, False), (84.0, False), (85.0, True), (97.0, True)):
        monkeypatch.setattr(run_windows, "graphics_heat", lambda celsius=celsius: [celsius])
        assert run_windows.package_temperature() == celsius and run_windows.no_heat_stop() is None
        assert bool(run_windows.zones_near_a_trip()) == near, celsius
    assert [limit.over(now, 85.0, run_windows.zones_near_a_trip()) for now in (0.0, 60.0, 61.0)] == [False, False, True]
    # a chip that gives nothing: the fixed zone does not take its place, and a long run is refused, also after a good trial
    monkeypatch.setattr(run_windows, "graphics_heat", lambda: [None])
    assert run_windows.package_temperature() is None and "graphics chip gives no temperature" in run_windows.no_heat_stop()
    write(tmp_path / "r.jsonl", take_line("T1", [49.0, 52.0, 55.0]))
    fast_run.refuse_with_no_heat_stop(tmp_path / "r.jsonl", "T1")
    with pytest.raises(Refused, match="graphics chip gives no temperature"):
        fast_run.refuse_with_no_heat_stop(tmp_path / "r.jsonl", "F1")


def test_t_unx_244_each_read_of_the_graphics_chip_is_a_new_one(monkeypatch):
    """An NVML that stays open can give one old number. One that fails is no cool chip."""
    def nvml(calls, start=0, count=1, code=0):
        def chips(out):
            out._obj.value = count
            return 0

        def temperature(handle, sensor, out):
            out._obj.value = 50 + len(calls)
            return code
        return SimpleNamespace(nvmlInit_v2=lambda: calls.append("start") or start, nvmlDeviceGetCount_v2=chips, nvmlDeviceGetHandleByIndex_v2=lambda *_: 0,
                               nvmlDeviceGetTemperature=temperature, nvmlShutdown=lambda: calls.append("end"))

    def use_nvml(**options):
        calls = []
        monkeypatch.setattr(run_windows.ctypes, "WinDLL", lambda name: nvml(calls, **options), raising=False)
        monkeypatch.setattr(run_windows, "_GRAPHICS", SimpleNamespace(at=None, heat=[]))
        return calls
    calls = use_nvml()
    assert run_windows.graphics_heat() == run_windows.graphics_heat() == [51.0] and calls == ["start", "end"], "a read of less than 10 s ago"
    run_windows._GRAPHICS.at -= run_windows.GRAPHICS_S
    assert run_windows.graphics_heat() == [53.0] and calls == ["start", "end"] * 2
    for options in (dict(start=9), dict(count=0), dict(code=15)):
        use_nvml(**options)
        assert run_windows.graphics_heat() == [None], options

    def missing(name):
        raise OSError(name)
    monkeypatch.setattr(run_windows.ctypes, "WinDLL", missing, raising=False)
    assert run_windows._read_graphics() == []


def test_t_unx_244_a_heat_that_is_not_known_is_no_cool_processor():
    limit = fast_run.HeatLimit(60.0)
    assert [limit.over(float(now), None, []) for now in (0, 60, 61)] == [False, False, True]
    trial_ = fast_run.HeatLimit(60.0)  # a trial where the system cannot measure the heat
    assert not any(trial_.over(float(now), None, [], unknown_is_hot=False) for now in range(100))
    assert trial_.over(200.0, None, ["throttled"], unknown_is_hot=False) is False and trial_.over(261.0, None, ["throttled"], unknown_is_hot=False)


@ON_LINUX
@pytest.mark.capture_timing
@pytest.mark.parametrize("not_measured", [{}, {"heat": "the heat"}])
def test_t_unx_244_heat_that_cannot_be_read_ends_a_long_run(monkeypatch, tmp_path, not_measured):
    """The sensors work at the start, and they fail in the recording. On each system, a long run then ends, and a trial goes on."""
    monkeypatch.setattr(run_linux, "NOT_MEASURED", not_measured)

    def fail(run):
        monkeypatch.setattr(run_linux, "no_heat_stop", lambda: "the counters fail")
    for step, ends in (("F1", True), ("T1", False)):
        folder = tmp_path / step
        folder.mkdir()
        monkeypatch.setattr(run_linux, "no_heat_stop", lambda: None)
        write(folder / "r.jsonl", take_line("T1", [45.0, 50.0, 60.0]), trial())
        temperature = (lambda: None) if not_measured else (lambda: 50.0)
        problems, lines, _ = dry_fast(monkeypatch, folder, step, on_run=fail, seconds=6.0 if ends else 3.0, hot_s=0.5, temperature=temperature)
        assert any("it was hot for more than 0.5 s" in text and "the counters fail" in text for text in problems) == ends, problems
        assert (kinds(lines, "fast take")[-1]["seconds"] < 5) and len(kinds(lines, "trial")) == (1 if ends else 2), lines


def test_t_unx_244_linux_refuses_each_step_as_before(monkeypatch, tmp_path):
    if sys.platform != "linux":
        pytest.skip("it reads a fake sysfs")
    write(tmp_path / "r.jsonl", trial())
    monkeypatch.setattr(run_linux, "package_temperature", lambda: None)
    for step in ("T1", "F1"):
        with pytest.raises(Refused, match="^sysfs does not give the temperature of the processor$"):
            checked(tmp_path, step)

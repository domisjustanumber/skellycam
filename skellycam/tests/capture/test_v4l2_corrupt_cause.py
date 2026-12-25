"""T-UNX-225, T-UNX-250 and T-UNX-251 (specs/unix-capture.md 6.3): the steps C4, C5 and C6 of T-UNX-221, parts with a recording and with none in
turn, on the V4L2 fake, the writer of C5 and the recording in memory of C6.

The run on the real cameras is `test_t_unx_221_the_fast_run[C4]` (or `[C5]`, `[C6]`) of `test_v4l2_fast.py`, after its trial T4. `corrupt_cause_run.py` states the
plan and what each result can show. The tests through the app use the modes of T1, because four fake cameras keep that rate.
"""

import json
import os
import signal
import subprocess
import sys
import threading
import time
import zlib
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.take_recorder.sidecar import MISSING, Row
from skellycam.tests.capture import corrupt_cause_run, disk_writer, fast_run
from skellycam.tests.capture.corrupt_cause_run import (
    COLUMNS, USB_LINE, CauseRun, against_the_driver, chance_of_parts, chance_of_split, disk_facts, moments_of, ms_after, verdict,
    verdict_of, why_not_all)
from skellycam.tests.capture.disk_writer import DiskWriter, MemoryFreer, delete_folder, delete_own, files_of
from skellycam.tests.capture.fast_run import GLOBAL, OV, PAIR, clock_facts, read_clock
from skellycam.tests.capture.hub_corrupt_run import MAIN, paths_of_step
from skellycam.tests.capture.hub_run import EndedByPerson, Refused, Stopped
from skellycam.tests.capture.night_run import SECOND
from skellycam.tests.capture.run_linux import SystemLook, parse_kernel_lines
from skellycam.tests.capture.run_platform import FLAGGED
from skellycam.tests.capture.test_v4l2_fast import (
    PORTS, FastFactory, FastHub, checked, cool, dry_fast, folders, pytestmark, trial, write)  # noqa: F401 - a fixture and the mark
from skellycam.tests.capture.test_v4l2_hub import kinds, own_children  # noqa: F401 - a fixture
from skellycam.tests.capture.test_v4l2_hub_corrupt import read, some
from skellycam.tests.take_recorder import sidecar_check

MS = 1_000_000


# ----- the check before the step, the measurements and the result -----

def test_t_unx_225_the_step_needs_its_trial_all_cameras_and_room(tmp_path):
    results = tmp_path / "r.jsonl"

    def refused(text, **options):
        with pytest.raises(Refused, match=text):
            checked(tmp_path, "C4", **options)
    refused("needs a good trial T4")
    write(results, trial("T4", mb_s=114.0, cameras=[GLOBAL, MAIN, OV]))
    refused("needs all its cameras")
    write(results, trial("T4", mb_s=114.0))
    found, facts = checked(tmp_path, "C4", free=118e9)
    assert {camera.label for camera in found.cameras} == {GLOBAL, MAIN, SECOND, OV} and set(found.neighbours) == {"1-5"}
    assert facts["parts"] == 8 and facts["seconds"] == pytest.approx(93e9 / 131.1e6, abs=1) and facts["clock"], facts
    assert checked(tmp_path, "C4", free=500e9)[1]["seconds"] == 720
    refused("Ask the user", free=80e9)
    refused("second-AR0234 is not at 2-4", hub=FastHub({port: model for port, model in PORTS.items() if port != "2-4"}))
    write(results, dict(kind="out for the night", part="T4", camera=OV, port="1-1", code="open-failed"))
    refused("OV9281 failed before")


def test_t_unx_225_the_moments():
    flags = [["a", 1, 100 * MS], ["b", 2, 119 * MS], ["c", 3, 121 * MS],  # c is over 20 ms after a: the first image counts, not the last
             ["a", 9, 500 * MS], ["a", 10, 508 * MS], ["b", 20, 900 * MS], ["c", 20, 901 * MS]]
    moments, alone = moments_of(list(reversed(flags)))
    assert [[label for label, *_ in group] for group in moments] == [["a", "b"], ["b", "c"]] and alone == dict(c=1, a=1)
    assert moments_of([]) == ([], {})
    assert ms_after(105 * MS, [1 * MS, 100 * MS, 200 * MS]) == 5.0 and ms_after(5, [6]) is None


def test_t_unx_225_the_chances_and_the_rule_of_the_docstring():
    assert chance_of_split(7, 0, 0.5) == pytest.approx(1 / 128) and chance_of_split(0, 7, 0.5) == pytest.approx(1)
    assert chance_of_parts(4, 4, 0, 4) == pytest.approx(1 / 70) and chance_of_parts(3, 4, 0, 4) == pytest.approx(1 / 14)
    assert chance_of_parts(2, 4, 2, 4) > 0.5
    assert verdict(5, 0, 3).startswith("saving to the disk has a part")
    for few in ((0, 0, 0), (4, 0, 4), (9, 0, 2)):
        assert verdict(*few).startswith("no answer"), few
    assert verdict(7, 1, 4).startswith("saving is not needed") and verdict(0, 1, 0).startswith("saving is not needed")


def test_t_unx_225_the_summary(tmp_path):
    def part(number, *at_ms):
        flags = [[label, 5, at * MS + index * MS] for at in at_ms for index, label in enumerate((GLOBAL, OV))]
        return dict(kind="cause part", part="C4", arm=corrupt_cause_run.arm_of("C4", number), number=number, seconds=720.0, begin_ns=1000 * MS, whole=True,
                    ended_by=None, flags=flags, cameras={GLOBAL: dict(lost=0)}, disk=dict(written_mb=80000.0, flushes=9), heat_c=[50, 55, 60], folder=f"C4-{number}",
                    moments=[dict(at_ns=at * MS, after_loop_ms=3.0, after_watch_ms=4.0) for at in at_ms])
    results = tmp_path / "r.jsonl"
    assert "No part" in corrupt_cause_run.markdown(results)
    write(results, part(1, 3250, 9000))
    assert "only one arm ran" in corrupt_cause_run.markdown(results) and "not complete" in corrupt_cause_run.markdown(results)
    write(results, part(2), part(3, 2000, 4000), part(4), part(5, 2000), part(6), part(7), part(8))
    text = corrupt_cause_run.markdown(results)
    assert "| 1 A | 2.250 | 0.250 | 0.250 | 3.0 | 4.0 | Global-Shutter n5 +0.0, OV9281 n5 +1.0 |" in text, text
    assert "5 moments in 48.0 minutes, in 3 of 4 parts" in text and "0 moments in 48.0 minutes, in 0 of 4 parts" in text, text
    assert "0.031 by the moments, 0.071 by the parts" in text and "saving to the disk has a part" in text and "not complete" not in text, text


def test_t_unx_225_the_look_at_the_system(tmp_path):
    device = os.stat(tmp_path).st_dev
    disk = tmp_path / "sys/devices/nvme0n1/nvme0n1p6"
    disk.mkdir(parents=True)
    (disk / "partition").write_text("6\n")
    block, screen = tmp_path / "sys/dev/block", tmp_path / "sys/class/drm/card0-eDP-1"
    for folder in (block, screen, tmp_path / "proc"):
        folder.mkdir(parents=True)
    (block / f"{os.major(device)}:{os.minor(device)}").symlink_to(disk)
    (screen / "dpms").write_text("Off\n")

    def values(sectors, flushes):
        (tmp_path / "proc/diskstats").write_text(
            f" 259 0 nvme0n1 10 1 2000 3 20 4 {sectors} 5 2 6 7 0 0 0 0 {flushes} 8\n 259 6 nvme0n1p6 1 1 1 1 1 1 1 1 1 1 1 0 0 0 0 0 0\n")
        (tmp_path / "proc/stat").write_text(f"cpu  {sectors // 1000} 0 6 999 888 0 0 0 0 0\ncpu0 1 1 1 1 1 1 1 1 0 0\n")
        (tmp_path / "proc/vmstat").write_text(f"pgsteal_kswapd {flushes}\npgsteal_direct 1\npgsteal_anon 77\npswpin 5\npswpout {flushes}\n")
    (tmp_path / "proc/meminfo").write_text("MemTotal: 1 kB\nDirty:   3000 kB\nWriteback:   500 kB\nWritebackTmp: 9 kB\n")
    (tmp_path / "proc/interrupts").write_text("      CPU0   CPU1\n 126:   5   7  IR-PCI-MSI-0000:00:14.0  0-edge  xhci_hcd\n 127: 9 9 IR-PCI-MSI 0-edge nvme0q0\nERR: 0\n")
    look = SystemLook(tmp_path, root=str(tmp_path))
    values(4000, 30)
    first = look.row(55.0)
    tick, page = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE")
    assert dict(zip(COLUMNS, first), monotonic_ns=0) == dict(
        cpu_busy_s=10 / tick, reclaimed_mb=31 * page / 1e6, swapped_out_mb=30 * page / 1e6, swapped_in_mb=5 * page / 1e6,  # not idle and not iowait
        monotonic_ns=0, written_mb=2.048, read_mb=1.024, writes=20, flushes=30, in_flight=2, usb_interrupts=12, dirty_mb=3.0, writeback_mb=0.5,
        celsius=55.0, screen_on=False)
    values(2_004_000, 41)
    second = look.row(None)
    second[0] = first[0] + 10_000_000_000
    assert disk_facts([first, second]) == dict(written_mb=1024.0, read_mb=0.0, flushes=11, most_waiting_mb=4, screen_on=0, writes=0,
                                               reclaimed_mb=round(11 * page / 1e6, 1), swapped_out_mb=round(11 * page / 1e6, 1), swapped_in_mb=0.0, cores=round(2000 / tick / 10, 2))
    assert disk_facts([first]) == {}


def test_t_unx_225_which_lines_of_the_kernel_end_the_step():
    texts = ("uvcvideo 2-2:1.0: Failed to query (GET_CUR) UVC error code control 17 on unit 1: -32 (exp. 1).", "EXT4-fs: mounted",
             "uvcvideo 2-2:1.1: Failed to resubmit video URB (-1).", "uvcvideo 2-2:1.1: Failed to resubmit video URB (-19).",
             "usb 2-2: USB disconnect, device number 26", "xhci_hcd 0000:00:14.0: WARN Event TRB")
    lines = "".join(json.dumps(dict(MESSAGE=text, __REALTIME_TIMESTAMP="1")) + "\n" for text in texts)
    assert [text for _, text in parse_kernel_lines(lines, USB_LINE)] == list(texts[3:])
    assert parse_kernel_lines(lines) == [], "the rule of the other runs is as before"


def damaged(jpeg, where):
    middle = len(jpeg) // 2
    return dict(good=jpeg, cut=jpeg[:middle], lost=jpeg[:middle] + jpeg[middle + 2000:], tail=jpeg[middle:], none=b"")[where]


def test_t_unx_225_what_each_check_finds_in_damaged_images():
    import cv2
    import numpy
    noise = numpy.random.default_rng(1).integers(0, 255, (90, 160, 3), numpy.uint8)
    jpeg = cv2.imencode(".jpg", cv2.resize(noise, (1280, 720)))[1].tobytes()
    found = {where: corrupt_cause_run.checks_of(damaged(jpeg, where)) for where in ("good", "cut", "lost", "tail", "none")}
    assert found["good"] == dict(product=False, decode_fails=False, libjpeg=""), found
    assert found["cut"]["product"] and found["tail"]["product"] and found["tail"]["decode_fails"] and found["none"]["decode_fails"], found
    assert not found["lost"]["product"] and not found["lost"]["decode_fails"], "bytes lost in the middle: only libjpeg can tell it"
    assert "Corrupt JPEG data" in found["lost"]["libjpeg"], found


def test_t_unx_225_the_bytes_are_kept_by_reference_and_written_at_the_close(tmp_path):
    given, closed, answers = [], [], []
    source = SimpleNamespace(_join=None, _on_buffer=lambda *one: answers.append(source._join.add(*one)), close=lambda: closed.append(1))
    assert corrupt_cause_run.with_copies(lambda config: source, tmp_path, 3, {"id": "cam"}, SimpleNamespace(camera_id="id")) is source
    buffers = [(b"first", 1, False), (b"good", 2, False), (b"bad", 3, True), (b"bad too", 4, True)] + [
        (b"x", number, True) for number in range(5, 100)]
    source._join = SimpleNamespace(add=lambda *arguments: given.append(arguments) or "answer")  # new at the open
    for one in buffers:
        source._on_buffer(*one)
    assert answers == ["answer"] * len(buffers) and given == buffers, "the product gets another value"
    assert given[1][0] is buffers[1][0] and not list(tmp_path.iterdir()), "a write while the camera streams"
    source.close()
    source.close()
    names = {path.name: path.read_bytes() for path in (tmp_path / "flagged").iterdir()}
    assert closed == [1, 1] and len(names) == corrupt_cause_run.MOST_COPIES + 1, names
    assert (names["3-cam-2-good.jpg"], names["3-cam-3-flagged.jpg"], names["3-cam-4-flagged.jpg"]) == (b"good", b"bad", b"bad too")


# ----- through the app, on the fake -----

class Look:
    def row(self, celsius):
        return [corrupt_cause_run.time.monotonic_ns(), 1.0, 1.0, 1, 1, 0, 1, 1.0, 1.0, celsius, True, 1.0, 1.0, 1.0, 1.0]


def dry_writer(folder, sizes, rate, seconds, keep):
    """The writer of the run with a small pool. The disk of the tests can have less than the 25 GB that the run keeps free."""
    assert keep == 25e9, "the writer of the run has another space rule"
    return DiskWriter(folder, sizes, rate, seconds, 0, pool=2_000_000)


def dry_freer(name, seconds, **limits):
    """The helper of the run, for small recordings. It frees all but the first 256 kB and the last 512 kB of a file."""
    return MemoryFreer(name, seconds, **{**dict(least=0, head=256 << 10, tail=512 << 10), **limits})


OWN = f"skellycam-test-{os.getpid()}"  # another worker of pytest-xdist runs such tests at the same time


def in_memory(name="skellycam-C6-"):
    return sorted(path.name for path in Path("/dev/shm").glob(f"{name}*"))


def dry_cause(monkeypatch, tmp_path, factory=None, parts=4, seconds=2.0, step="C4", **options):
    """`dry_fast` for C4, C5 or C6. The memory folder is in the folder of the test."""
    tmp_path.mkdir(exist_ok=True)
    memory = tmp_path.parent / f"{tmp_path.name}-memory"
    memory.mkdir()
    monkeypatch.setitem(fast_run.PLANS, "4", fast_run.PLANS["1"])
    monkeypatch.setattr(fast_run, "PARTS", parts)
    write(tmp_path / "r.jsonl", trial("T4"))
    return dry_fast(monkeypatch, tmp_path, step, factory, seconds=seconds, **{**dict(
        make_writer=dry_writer, make_freer=dry_freer, look=Look(), usb_lines=lambda since: [], memory_folder=memory), **options}), memory


def at_part(number, act):
    """An `on_run` that calls `act(run)` in the recording loop of this part, after its first pass."""
    def on_run(run):
        real, seen = run._look_at_the_system, []

        def look(celsius):
            why = real(celsius)
            if run.number == number and not seen:
                seen.append(1)
                act(run)
            return why
        run._look_at_the_system = look
    return on_run


@pytest.mark.capture_timing
def test_t_unx_225_the_arms_take_turns_and_only_the_recordings_of_the_run_go(monkeypatch, tmp_path):
    started, deleted, delete = [], [], fast_run.delete_recording
    monkeypatch.setattr(fast_run, "delete_recording", lambda folder, inside, made: deleted.append(folder.name) or delete(folder, inside, made))

    def on_run(run):
        assert isinstance(run, CauseRun)
        real = run.app.record_start
        run.app.record_start = lambda folder: started.append((run.number, folder.name)) or real(folder)
        stop = run.app.record_stop  # late, as on a slow machine: the recording then has rows of after the time of the part
        run.app.record_stop = lambda: time.sleep(0.3) or stop()
    for name in ("C4-1-20260101T000000", "of-a-person"):  # also one with the name of an earlier run
        (tmp_path / name).mkdir()
        (tmp_path / name / "keep.mkv").write_bytes(b"x")
    (problems, lines, _), memory = dry_cause(monkeypatch, tmp_path, FastFactory(faults={"2-2": some, "2-4": some}), on_run=on_run)
    parts = kinds(lines, "cause part")
    assert [(one["number"], one["arm"], one["whole"]) for one in parts] == [(1, "A", True), (2, "B", True), (3, "A", True), (4, "B", True)], problems
    assert problems == [] and kinds(lines, "cause run")[0]["whole"] == 4, problems
    order = [(line["kind"], line.get("number")) for line in lines if line["kind"] in ("recording", "no recording", "deleted")]
    assert order == [("recording", 1), ("deleted", None), ("no recording", 2), ("recording", 3), ("deleted", None), ("no recording", 4)], order
    assert [number for number, _ in started] == [1, 3], "arm B started a recording"
    assert deleted == [name for _, name in started] == [parts[0]["folder"], parts[2]["folder"]], "arm B deleted something"
    assert folders(tmp_path) == ["C4-1-20260101T000000", "of-a-person"] and all((tmp_path / name / "keep.mkv").exists() for name in folders(tmp_path))
    takes = {line["folder"]: line["cameras"] for line in kinds(lines, "take")}
    for one in parts:
        place = tmp_path / "kept" / one["folder"]
        assert len(list(place.glob("clock-*.bin"))) == 4 and len(list(place.rglob("*.csv"))) == (4 if one["arm"] == "A" else 0), one
        images = [path for path in place.rglob("*") if path.suffix in (".mkv", ".jpg")]
        assert images and {path.parent for path in images} == {place / "flagged"}, "another image of a camera stays"
        recorded = [{row.arrival_ns + int(csv.header["take_start_host_ns"]): row.missing for row in csv.rows}
                    for csv in map(sidecar_check.read, place.rglob("*.csv"))]
        for label, facts in one["cameras"].items():
            rows = [row for path in place.glob(f"clock-*-{label}.bin") for row in read_clock(path)]
            own = [flag for flag in one["flags"] if flag[0] == label]
            assert bool(facts["flagged"]) == (label in (MAIN, SECOND)) and len(own) == facts["flagged"], (one["arm"], facts)
            of_all = {(row[0], row[1]) for row in rows if row[6] & FLAGGED}
            assert of_all >= {(number, at) for _, number, at in own}
            copies = {int(path.stem.split("-")[-2]) for path in images if label in path.name and path.stem.endswith("flagged")}
            assert copies == set(sorted(at for _, at in of_all)[:corrupt_cause_run.MOST_COPIES]), "not each flagged buffer has its bytes"
            assert facts["buffers"] >= 90 and facts["lost"] == 0, facts
            if one["arm"] == "A":
                its, = [csv for csv in recorded if csv.keys() <= {row[1] for row in rows}]  # each row is a buffer of this camera
                black = {at for at, missing in its.items() if missing}
                assert black == {at for _, at in of_all} & its.keys(), "a flagged buffer is not a black frame, or a black frame has no flag"
                assert takes[one["folder"]][label]["corrupt"] == len(black), (facts, takes)
                assert bool(black) == (label in (MAIN, SECOND)), (label, black)
                assert max(its) > one["begin_ns"] + (one["seconds"] + 0.1) * 1e9, "the recording did not run on after the part"
            # the part counts each flagged buffer in its time, and no other. `seconds` is rounded to 0.1 s
            counted, begin, end = {at for _, _, at in own}, one["begin_ns"], one["begin_ns"] + one["seconds"] * 1e9
            assert all(begin <= at < end + 50 * MS for at in counted), (begin, end, own)
            assert all(at < begin or at >= end - 50 * MS for _, at in of_all if at not in counted), (begin, end, of_all)
        system = json.loads((place / "system.json").read_text())
        assert len(system["rows"]) > 5 and system["watch_ns"] and system["columns"] == list(COLUMNS)
    assert list(memory.iterdir()) == [], "data stays in the memory"
    log = paths_of_step(tmp_path / "r.jsonl", "C4")[0].read_text()
    assert log.count("recording: 0 s, 50.0 C") >= 4 and log.count(" no recording: start") == 2, "the state lines of each part"
    text = corrupt_cause_run.markdown(tmp_path / "r.jsonl")
    assert "- B, with no recording: " in text and "- good buffers: " in text and "The product calls 0 corrupt" in text, text


@pytest.mark.capture_timing
@pytest.mark.parametrize("number", [1, 2])
@pytest.mark.parametrize("why", ["heat", "space"])
def test_t_unx_225_a_limit_ends_the_step_in_each_arm(monkeypatch, tmp_path, number, why):
    now = {}
    limits = dict(heat=dict(temperature=lambda: 100.0 if now else 50.0), space=dict(free=lambda folder: 24e9 if now else 112e9))
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, seconds=6.0 if number == 1 else 4.0, hot_s=0.5,
                                        on_run=at_part(number, lambda run: now.update(on=1)), **limits[why])
    parts = kinds(lines, "cause part")
    assert [one["whole"] for one in parts] == [True] * (number - 1) + [False] and parts[-1]["ended_by"], parts
    assert f"part {number + 1} did not start, because part {number} did not end well" in problems, problems
    assert sum("did not start" in text for text in problems) == 1 and folders(tmp_path) == [], problems


@pytest.mark.capture_timing
@pytest.mark.parametrize("number", [1, 2])
def test_t_unx_225_ctrl_c_in_each_arm(monkeypatch, tmp_path, number):
    press = at_part(number, lambda run: threading.Timer(0.5, lambda: os.kill(os.getpid(), signal.SIGINT)).start())
    with pytest.raises(EndedByPerson):
        dry_cause(monkeypatch, tmp_path, seconds=3.0, on_run=press)
    lines = read(tmp_path / "r.jsonl")
    assert all(one["restore_ok"] for one in kinds(lines, "close")[-1]["cameras"].values()) and not kinds(lines, "stopped"), lines
    assert len(folders(tmp_path)) == (1 if number == 1 else 0), "a recording that Ctrl-C ended stays. Arm B has none"
    assert len(kinds(lines, "deleted")) == number - 1 and len(kinds(lines, "cause part")) == number - 1
    last, = (tmp_path / "kept").glob(f"C4-{number}-*")
    assert (last / "system.json").exists() and len(list(last.glob("clock-*.bin"))) == 4, "the data of the part is lost"
    assert not list((tmp_path.parent / f"{tmp_path.name}-memory").iterdir())


@pytest.mark.capture_timing
@pytest.mark.parametrize("number", [1, 2])
def test_t_unx_225_a_lost_camera_stops_the_session_in_each_arm(monkeypatch, tmp_path, number):
    factory = FastFactory()
    stall = at_part(number, lambda run: [feeder.paused.set() for feeder in factory.feeders.values()])
    with pytest.raises(Stopped, match="is dead: stalled"):
        dry_cause(monkeypatch, tmp_path, factory, seconds=6.0, on_run=stall, workers="thread")
    lines = read(tmp_path / "r.jsonl")
    with pytest.raises(Refused, match="part C4 stopped"):
        checked(tmp_path, "C4")
    assert len(folders(tmp_path)) == (1 if number == 1 else 0) and len(kinds(lines, "cause part")) == number - 1
    left, = (tmp_path.parent / f"{tmp_path.name}-memory").iterdir()
    assert str(left) in paths_of_step(tmp_path / "r.jsonl", "C4")[0].read_text(), "no text tells where the last rows are"
    assert list((tmp_path / "kept").glob(f"C4-{number}-*/system.json"))


@pytest.mark.capture_timing
@pytest.mark.parametrize("answer", [[["utc", "usb 2-2: USB disconnect, device number 26"]], "the journal cannot be read: exit code 1"])
def test_t_unx_225_a_usb_line_of_the_kernel_ends_the_step(monkeypatch, tmp_path, answer):
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, usb_lines=lambda since: answer)
    assert len(kinds(lines, "cause part")) == 1 and any("part 2 did not start, because of the kernel log" in text for text in problems), problems
    assert folders(tmp_path) == []


@pytest.mark.capture_timing
def test_t_unx_225_a_part_with_fewer_cameras_does_not_run(monkeypatch, tmp_path):
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, FastFactory(room=2), workers="thread")
    assert any("each part needs the same cameras" in text for text in problems) and not kinds(lines, "recording"), problems
    assert not kinds(lines, "cause part") and not list((tmp_path.parent / f"{tmp_path.name}-memory").iterdir())


@pytest.mark.capture_timing
def test_t_unx_225_an_unexpected_fault_keeps_the_recording_and_ends_the_step(monkeypatch, tmp_path):
    monkeypatch.setattr(fast_run.NightRun, "_check_the_take", lambda run: 1 / 0)
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path)
    assert len(folders(tmp_path)) == 1 and not kinds(lines, "deleted") and "part 2 did not start, because part 1 did not end well" in problems, problems
    assert len(kinds(lines, "cause part")) == 1, "the flags of the part are lost"


def test_t_unx_225_the_flag_does_not_change_the_other_counts(tmp_path):
    path = Path(tmp_path / "clock-1-a.bin")
    path.write_bytes(b"".join(fast_run.CLOCK_ROW.pack(number, 1, 1, 1, 1, 1, bits) for number, bits in enumerate((PAIR, PAIR | FLAGGED, FLAGGED, 0))))
    assert clock_facts(path) == dict(rows=4, pairs=2, refused=0, restarts=0)


# ----- T-UNX-250: the writer of C5, and the step C5 -----

def writer_of(folder, seconds=60.0, keep=0, **options):
    return DiskWriter(folder, {"a": 50_000, "b": 100_000}, 100.0, seconds, keep, **{**dict(pool=1_000_000), **options})


def until(condition, limit_s=10.0):
    end = time.monotonic() + limit_s
    while not (found := condition()) and time.monotonic() < end:
        time.sleep(0.02)
    return found


@pytest.mark.capture_timing
def test_t_unx_250_the_writer_keeps_its_rate_and_its_folder_and_its_files_grow(tmp_path):
    (tmp_path / "of-a-person").write_text("x")
    folder, sizes, contents = tmp_path / "w", [], b""
    writer = writer_of(folder)
    assert not folder.exists(), "it writes before the word of the run"
    writer.go()
    end = time.monotonic() + 5.0
    while time.monotonic() < end:
        time.sleep(0.05)
        if folder.exists():
            sizes.append(sum(path.stat().st_size for path in folder.iterdir()))
            assert {path.name for path in folder.iterdir()} <= {"writer-a.images", "writer-a.rows", "writer-b.images", "writer-b.rows"}
            contents = max(contents, files_of(folder, "b")[0].read_bytes()[:900_000], key=len) if files_of(folder, "b")[0].exists() else contents
    assert {path.name for path in tmp_path.iterdir()} == {"w", "of-a-person"}
    facts = writer.stop()
    assert facts["mb_s"] == pytest.approx(15.0, rel=0.1) and facts["error"] is None and facts["why"] == "the parent stopped it", facts
    assert sizes == sorted(sizes) and sizes[-1] > 50_000_000, "the files do not grow the whole time"
    assert 16 <= facts["fsyncs"] <= 24, "two cameras with two files, each second and at the end"
    assert len(contents) > 500_000 and len(zlib.compress(contents)) > 0.99 * len(contents), "the bytes compress"
    time.sleep(0.5)
    left = {path.name: path.stat().st_size for path in folder.iterdir()}
    assert len(left) == 4 and sum(left.values()) / 1e6 == pytest.approx(facts["written_mb"], abs=0.1), "the files change or go after the stop"
    assert writer.stop() == facts and writer.process.poll() is None and folder.exists()
    assert writer.delete() and writer.delete() and writer.process.returncode == 0
    assert [path.name for path in tmp_path.iterdir()] == ["of-a-person"]


@pytest.mark.parametrize("how, why", [("pipe", "the parent ended it"), ("SIGTERM", "it got SIGTERM"), ("space", "GB are free"),
                                      ("time", "its longest time is over"), ("error", "FileNotFoundError"), ("SIGKILL", "it ended with no word"), ("delete", "the parent ended it")])
def test_t_unx_250_each_end_of_the_writer_leaves_no_file(tmp_path, how, why):
    folder = tmp_path / "w"
    writer = writer_of(folder, seconds=0.5 if how == "time" else 60.0, keep=10**18 if how == "space" else 0)
    writer.go()
    if how in ("pipe", "SIGTERM", "SIGKILL", "delete"):
        assert until(lambda: folder.exists() and len(list(folder.iterdir())) == 4) and writer.why_ended() is None
    if how == "pipe":
        writer.process.stdin.close()
    elif how == "delete":  # with no stop before
        writer._say("delete")
    elif how == "error":  # the folder is there, and a file cannot be made: the plan of a label with a folder in it
        assert writer.delete()
        writer = DiskWriter(folder, {"a": 50_000, "no/folder": 50_000}, 100.0, 60.0, 0, pool=1_000_000)
        writer.go()
    elif how.startswith("SIG"):
        writer.process.send_signal(getattr(signal, how))
    assert why in (until(writer.why_ended) or ""), (writer.facts, how)
    if how != "SIGKILL":
        assert until(lambda: not folder.exists()), "it does not delete its files on its own"
    began = time.monotonic()
    assert writer.delete() and not folder.exists() and writer.process.returncode is not None and time.monotonic() - began < 6, writer.facts


@pytest.mark.parametrize("how", ["SIGTERM", "SIGKILL"])
def test_t_unx_250_a_writer_that_dies_after_its_stop_leaves_no_file(tmp_path, how):
    folder = tmp_path / "w"
    writer = writer_of(folder)
    writer.go()
    assert until(lambda: folder.exists() and len(list(folder.iterdir())) == 4)
    writer.stop()
    assert folder.exists()
    writer.process.send_signal(getattr(signal, how))
    assert writer.delete() and not folder.exists()


def test_t_unx_250_an_end_that_comes_with_the_start(tmp_path):
    for words in (("go",), ()):
        writer, began = writer_of(tmp_path / "w"), time.monotonic()
        for word in words:
            writer._say(word)
        writer.stop()
        assert writer.delete()
        assert time.monotonic() - began < 5 and writer.process.returncode == 0 and not list(tmp_path.iterdir()), words


@pytest.mark.parametrize("last", ["", "writer.stop()\n"])
def test_t_unx_250_the_writer_ends_when_its_parent_dies(tmp_path, last):
    code = ("import os, signal, sys, time\nfrom pathlib import Path\nfrom skellycam.tests.capture.disk_writer import DiskWriter\n"
            "folder = Path(sys.argv[1])\nwriter = DiskWriter(folder, {'a': 50000}, 100.0, 60.0, 0, pool=1000000)\n"
            "keep = os.dup(writer.process.stdin.fileno()); os.set_inheritable(keep, True)\n"
            "import subprocess; subprocess.Popen(['sleep', '15'], close_fds=False, stdout=subprocess.DEVNULL)\n"  # the pipe stays open after the parent
            "writer.go()\nwhile not (folder / 'writer-a.rows').exists(): time.sleep(0.01)\n" + last +
            "print(writer.process.pid, flush=True)\nos.kill(os.getpid(), signal.SIGKILL)")
    done = subprocess.run([sys.executable, "-c", code, str(tmp_path / "w")], stdout=subprocess.PIPE, text=True, timeout=60)
    assert done.returncode == -signal.SIGKILL and int(done.stdout)
    assert until(lambda: not list(tmp_path.iterdir())), "the files stay after the death of the parent"


def test_t_unx_250_the_delete_takes_only_the_files_of_the_writer(tmp_path):
    folder, other = tmp_path / "w", tmp_path / "other"
    for place in (folder, other):
        place.mkdir()
        for path in files_of(place, "a"):
            path.write_bytes(b"x")
    (folder / "of-a-person").write_text("x")
    delete_own(folder, ["a"])
    assert [path.name for path in folder.iterdir()] == ["of-a-person"] and len(list(other.iterdir())) == 2
    (tmp_path / "link").symlink_to(other)
    delete_own(tmp_path / "link", ["a"])
    delete_own(tmp_path / "none", ["a"])
    assert len(list(other.iterdir())) == 2, "it followed a link"
    for options in (dict(folder=other), dict(sizes={}), dict(sizes={"a": 0}), dict(rate=0.0), dict(pool=60_000)):
        with pytest.raises(ValueError, match="cannot start"):
            DiskWriter(**{**dict(folder=tmp_path / "new", sizes={"a": 50_000}, rate=100.0, seconds=1.0, keep=0, pool=1_000_000), **options})
    assert not (tmp_path / "new").exists()


def test_t_unx_250_the_rule_of_c5():
    for with_d in (3, 4):
        assert verdict_of("C5", 0, 0, with_d, 4).startswith("the writes are enough for the moments on this laptop")
    for with_d in (1, 2):
        assert verdict_of("C5", 7, 4, with_d, 4).startswith("a sign")
    assert verdict_of("C5", 5, 3, 0, 3).startswith("these writes are not enough")
    for few in ((0, 0, 0, 4), (4, 4, 0, 4), (9, 2, 0, 4), (9, 4, 0, 2)):
        assert verdict_of("C5", *few).startswith("no answer"), few


def test_t_unx_250_the_summary_of_c5(tmp_path):
    def part(step, number, moments, **changes):
        flags = [[label, 5, at * 1000 * MS + index * MS] for at in range(2, 2 + moments) for index, label in enumerate((GLOBAL, OV))]
        return {**dict(kind="cause part", part=step, arm=corrupt_cause_run.arm_of(step, number), number=number, seconds=720.0, begin_ns=1000 * MS,
                       whole=True, ended_by=None, flags=flags, cameras={}, disk={}, heat_c=[50, 55, 60], folder=f"{step}-{number}", no_copy=None,
                       moments=[dict(at_ns=0, after_loop_ms=3.0, after_watch_ms=4.0)] * moments), **changes}
    results, before = tmp_path / "r.jsonl", tmp_path / "before.jsonl"
    write(results, *(part("C5", number, 1) for number in range(1, 8)), part("C5", 8, 3, no_copy="the writer gave 80 MB/s, and the recording before it 115"))
    write(before, *(part("C4", number, number % 2) for number in range(1, 9)))
    text = corrupt_cause_run.markdown(results, before)
    assert "- D, with no recording, and with the writes of another process: 3 moments in 36.0 minutes, in 3 of 3 parts" in text, text
    assert "- part 8 D does not count: the writer gave 80 MB/s" in text and text.count("| 8 D |") == 4, "its row and its moments are not there"
    assert "the writes are enough for the moments on this laptop" in text, text
    assert "(B of C4): 0 moments in 48.0 minutes, in 0 of 4 parts" in text and f"{(36 / 84) ** 3:.3f} by the moments, {1 / 35:.3f} by the parts" in text, text
    assert "as the second argument" in corrupt_cause_run.markdown(results)
    write(tmp_path / "bad.jsonl", part("C5", 1, 5), part("C5", 2, 2, no_copy="x"))
    text = corrupt_cause_run.markdown(tmp_path / "bad.jsonl", before)
    assert "only one has a part that counts" in text and "the rule of the docstring" not in text, text


@pytest.mark.capture_timing
def test_t_unx_250_the_writer_runs_in_each_second_part_only(monkeypatch, tmp_path):
    seen = {}

    def on_run(run):
        real = run._look_at_the_system

        def look(celsius):
            seen.setdefault(run.number, set()).update(path.name for path in tmp_path.iterdir() if path.name.endswith("-writer"))
            return real(celsius)
        run._look_at_the_system = look
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C5", seconds=3.0, on_run=on_run)
    parts, takes = kinds(lines, "cause part"), kinds(lines, "fast take")
    assert [(one["number"], one["arm"], one["whole"]) for one in parts] == [(1, "A", True), (2, "D", True), (3, "A", True), (4, "D", True)], problems
    assert problems == [] and len(takes) == len(kinds(lines, "deleted")) == 2, problems
    assert {number: len(names) for number, names in seen.items()} == {1: 0, 2: 1, 3: 0, 4: 1}, seen
    for one, take in zip(parts[1::2], takes):
        assert one["writer"]["mb_s"] == pytest.approx(take["mb_s"], rel=0.05) and one["writer"]["why"] == "the parent stopped it", one["writer"]
    order = [line["kind"] for line in lines if line["kind"] in ("cause part", "deleted", "writes deleted")]
    assert order == ["cause part", "deleted", "cause part", "writes deleted"] * 2 and all(one["gone"] for one in kinds(lines, "writes deleted")), order
    assert parts[0]["writer"] is None and folders(tmp_path) == []
    text = corrupt_cause_run.markdown(tmp_path / "r.jsonl")
    assert "**C5**" in text and "**C4**" not in text and "- D, with no recording, and with the writes of another process: " in text, text
    assert "the writer of part 4: " in text


@pytest.mark.capture_timing
@pytest.mark.parametrize("number", [2, 3])
def test_t_unx_250_a_part_that_would_leave_too_little_room_does_not_start(monkeypatch, tmp_path, number):
    now = {}

    def on_run(run):
        at_part(number - 1, lambda run: now.update(on=1))(run)
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C5", seconds=3.0, on_run=on_run,
                                        free=lambda folder: 25.01e9 if now else 112e9)  # a part takes 0.06 GB
    assert [one["whole"] for one in kinds(lines, "cause part")] == [True] * (number - 1), problems
    assert any(f"part {number} did not start: it would leave 2" in text for text in problems) and folders(tmp_path) == [], problems


@pytest.mark.capture_timing
def test_t_unx_250_a_writer_that_is_too_slow_does_not_count(monkeypatch, tmp_path):
    def slow(folder, sizes, rate, *others):
        return dry_writer(folder, sizes, 0.8 * rate, *others)
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C5", parts=2, seconds=3.0, make_writer=slow)
    first, second = kinds(lines, "cause part")
    assert first["no_copy"] is None and "the writer gave" in second["no_copy"] and second["whole"], second
    assert any("part 2 does not count: the writer gave" in text for text in problems) and folders(tmp_path) == [], problems
    assert "- part 2 D does not count: the writer gave" in corrupt_cause_run.markdown(tmp_path / "r.jsonl")


@pytest.mark.capture_timing
@pytest.mark.parametrize("step, how", [*((step, how) for step in ("C5", "C6") for how in ("killed", "Ctrl-C", "stalled")), ("C6", "hangs"), ("C6", "crashes")])
def test_t_unx_250_and_251_the_helper_process_ends_with_the_step(monkeypatch, tmp_path, step, how):
    factory, writers, open_nodes = FastFactory(faults={"2-2": some, "2-4": some} if how == "killed" else {}), [], []
    last_word = "no sign of life for 3 s" if how == "hangs" else "it ended with no word"

    def act(run):
        writer, delete = run.helper, run.helper.delete
        writers.append(writer)
        writer.delete = lambda *arguments: open_nodes.append(len(factory.hub.handles)) or delete(*arguments)
        if how == "killed":
            threading.Timer(1.0, writer.process.kill).start()
        elif how == "hangs":
            writer.process.send_signal(signal.SIGSTOP)
        elif how == "crashes":  # it deletes its folder before it ends
            delete_folder(writer.folder)
        elif how == "Ctrl-C":
            threading.Timer(0.5, lambda: os.kill(os.getpid(), signal.SIGINT)).start()
        else:
            for feeder in factory.feeders.values():
                feeder.paused.set()

    def run():
        return dry_cause(monkeypatch, tmp_path, factory, step=step, seconds=9.0 if how == "hangs" else 6.0, on_run=at_part(2, act), workers="thread" if how == "stalled" else "process")
    if how in ("killed", "hangs", "crashes"):
        (problems, _, _), _ = run()
        assert any(f"{writers[0].ENDS}: {last_word}" in text for text in problems), problems
        assert "part 3 did not start, because part 2 did not end well" in problems, problems
    else:
        with pytest.raises(EndedByPerson if how == "Ctrl-C" else Stopped):
            run()
    writer, = writers
    assert writer.process.returncode is not None and folders(tmp_path) == [] and not writer.folder.exists(), "the process or its files stay"
    assert open_nodes == [0], "the files went before the cameras closed"  # with camera processes, the hub of this process has no handle
    lines = read(tmp_path / "r.jsonl")
    parts = kinds(lines, "cause part")
    assert len(parts) == (2 if how in ("killed", "hangs", "crashes") else 1), "a later part started, or a part has no row"
    if how in ("killed", "hangs", "crashes"):
        last = parts[-1]
        assert not last["whole"] and last_word in last["no_copy"] and last_word in last["ended_by"], last
        assert how != "hangs" or 2.5 <= last["seconds"] < 6.0, "the recording did not end within seconds"
        assert how != "killed" or last["flags"]
        assert all(one["buffers"] for one in last["cameras"].values()), "the images of the part are lost"
    if how == "stalled":
        order = [line["kind"] for line in lines if line["kind"] in ("stopped", "writes deleted", "end")]
        assert order[-3:] == ["stopped", "writes deleted", "end"], order


# ----- T-UNX-251: the recording in memory of C6 -----

MIB = 1 << 20


@pytest.fixture
def freer():
    """A maker of helpers with a folder in /dev/shm. Each one is gone after the test."""
    made = []

    def make(**options):
        made.append(MemoryFreer(OWN, **{**dict(seconds=60.0, least=0, head=MIB, tail=2 * MIB), **options}))
        return made[-1]
    yield make
    for one in made:
        one.delete()
        assert not one.folder.exists() and one.process.returncode is not None


def grow(path, mib):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab", buffering=0) as file:
        for number in range(mib):
            file.write(bytes([number % 251 + 1]) * MIB)
            time.sleep(0.005)


def held(path):
    return path.stat().st_blocks * 512


def test_t_unx_251_the_memory_goes_behind_the_write_position_and_nothing_else_changes(freer, tmp_path):
    assert any(line.split()[1:3] == ["/dev/shm", "tmpfs"] for line in Path("/proc/mounts").read_text().splitlines()), "this folder is not in memory"
    one, other = freer(), freer()
    assert one.folder.parent == Path("/dev/shm") and one.folder != other.folder
    other.stop()  # its folder is one of someone else for the first helper
    grow(other.folder / "other.mkv", 8)
    video, rows = one.folder / "take" / "a.mkv", one.folder / "take" / "a.csv"
    grow(rows, 8)
    (one.folder / "link.mkv").symlink_to(other.folder / "other.mkv")
    (one.folder / "linked").symlink_to(other.folder)
    grow(video, 40)
    assert until(lambda: held(video) <= 3 * MIB), held(video)
    assert video.stat().st_size == 40 * MIB and held(rows) == 8 * MIB and held(other.folder / "other.mkv") == 8 * MIB
    with video.open("rb") as file:
        data = file.read()
    assert data[:MIB] == bytes([1]) * MIB and data[-2 * MIB:] == bytes([39]) * MIB + bytes([40]) * MIB, "the first or the last bytes changed"
    assert not any(data[MIB:-2 * MIB]), "the middle still has its data"
    grow(video, 10)
    assert until(lambda: held(video) <= 3 * MIB) and video.stat().st_size == 50 * MIB, "it stops with the first free"
    assert one.why_ended() is None
    facts = one.stop()
    assert facts["why"] == disk_writer.STOPPED and facts["error"] is None and facts["freed_mb"] == pytest.approx(47 * MIB / 1e6, abs=0.1), facts
    grow(video, 5)
    time.sleep(0.5)
    assert held(video) >= 8 * MIB, "it frees memory after its stop"
    assert one.delete() and (other.folder / "other.mkv").stat().st_size == 8 * MIB, "the delete followed a link"


@pytest.mark.parametrize("how, why", [("most", "holds more than 0.004 GB"), ("least", "of memory are available"), ("time", "its longest time is over"),
                                      ("SIGTERM", "it got SIGTERM")])
def test_t_unx_251_each_limit_is_reported_and_the_memory_is_still_freed(monkeypatch, freer, how, why):
    if how == "least":
        with pytest.raises(ValueError, match="of memory are available"):
            freer(least=10**17)
        assert in_memory(f"{OWN}-") == [], "a helper that did not start left its folder"
        monkeypatch.setattr(disk_writer, "available_memory", lambda: 10**18)  # only on this side: the process sees the real value
    one = freer(**dict(most=dict(most=4_000_000), least=dict(least=10**17), time=dict(seconds=0.5), SIGTERM={})[how])
    if how == "most":
        assert one.why_ended() is None
        grow(one.folder / "a.csv", 8)  # not freed
    elif how == "SIGTERM":
        one.process.send_signal(signal.SIGTERM)
    assert why in (until(one.why_ended) or ""), one.facts
    grow(one.folder / "a.mkv", 20)  # the app still writes until the run ends the part
    assert until(lambda: held(one.folder / "a.mkv") <= 3 * MIB) and one.process.poll() is None
    assert one.stop() == one.facts and one.delete()


def test_t_unx_251_a_helper_that_hangs_is_ended_by_force(monkeypatch, freer):
    one, began = freer(), time.monotonic()
    one.process.send_signal(signal.SIGSTOP)
    assert until(one.why_ended) == "no sign of life for 3 s" and time.monotonic() - began < 5
    grow(one.folder / "a.mkv", 4)
    assert one.stop() == dict(why="no sign of life for 3 s") and one.delete() and not one.folder.exists() and time.monotonic() - began < 7
    for limit, why in ((dict(most=1_000_000), "holds more than 0.001 GB"), (dict(least=10**10), "less than 10 GB of memory are available")):
        monkeypatch.setattr(disk_writer, "available_memory", lambda: 10**11)
        other = freer(**limit)
        other.process.send_signal(signal.SIGSTOP)
        time.sleep(0.3)
        if "least" in limit:
            monkeypatch.setattr(disk_writer, "available_memory", lambda: 10**9)
        else:
            grow(other.folder / "a.csv", 4)
        assert why in other.why_ended(), "the run does not look at the limits itself"
        other.process.send_signal(signal.SIGCONT)


@pytest.mark.parametrize("how", ["pipe", "SIGKILL", "delete", "stop, SIGTERM", "stop, SIGKILL"])
def test_t_unx_251_each_end_deletes_the_folder(freer, how):
    one = freer()
    grow(one.folder / "take" / "a.mkv", 4)
    if how.startswith("stop"):
        one.stop()
        assert (one.folder / "take" / "a.mkv").exists()
    if "SIG" in how:
        one.process.send_signal(getattr(signal, how.split()[-1]))
        one.process.wait(10)
    elif how == "pipe":
        one.process.stdin.close()
    if "SIGKILL" not in how and how != "delete":
        assert until(lambda: not one.folder.exists()), "it does not delete its folder on its own"
    if how == "SIGKILL":
        assert until(one.why_ended) == "it ended with no word"
    assert one.delete() and not one.folder.exists()


def test_t_unx_251_the_folder_goes_when_the_parent_dies():
    code = ("import os, signal\nfrom skellycam.tests.capture.disk_writer import MemoryFreer\n"
            "one = MemoryFreer('skellycam-test', 60.0, least=0)\n(one.folder / 'a.mkv').write_bytes(b'x' * 1000000)\n"
            "print(one.folder, flush=True)\nos.kill(os.getpid(), signal.SIGKILL)")
    done = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, timeout=60)
    folder = Path(done.stdout.strip())
    assert done.returncode == -signal.SIGKILL and folder.name.startswith("skellycam-test-")
    assert until(lambda: not folder.exists()), "the folder stays after the death of the parent"


def test_t_unx_251_the_rows_of_the_recorder_against_the_driver():
    """Camera `a` has 100 images a second and `b` 101. The recorder keeps one row of each camera for each image of `a`."""
    def made(change=lambda rows, buffers: None, flagged=()):
        buffers = {label: [[number, 5_000 * MS + round(number * 1e9 / rate), 0, 0, 0, 0, FLAGGED * ((label, number) in flagged)] for number in range(rate * 10)]
                   for label, rate in (("a", 100), ("b", 101))}
        rows = {label: [Row(number, one[0] + 7, one[1] - 1_000 * MS, None, MISSING * bool(one[6]), 0, 1) for number, one in enumerate(own)]
                for label, own in buffers.items()}
        rows["b"] = [row for number, row in enumerate(rows["b"]) if number % 101 != 50]
        change(rows, buffers)
        found = against_the_driver(rows, 1_000 * MS, buffers)
        return found, why_not_all(found, 5_000 * MS, 14_900 * MS, len(flagged))

    def drop(label, first, count):
        def change(rows, buffers):
            del rows[label][first:first + count]
        return change

    def no_image(rows, buffers):
        rows["a"][300] = rows["a"][300]._replace(flags=MISSING)

    def no_time(rows, buffers):
        rows["a"][300] = rows["a"][300]._replace(arrival_ns=None, flags=MISSING)

    def no_buffer(rows, buffers):
        del buffers["b"][300]
    found, why = made()
    assert why is None and found["b"]["given"] - found["b"]["rows"] == 10 and abs(found["b"]["unexplained"]) < 1.5, found
    assert made(flagged=[("a", 300)])[1] is None, "a corrupt image must not take the part out of the result"
    assert "skipped" in made(drop("a", 300, 4))[1] and made(drop("a", 300, 4), flagged=[("a", 100)])[1] is None
    assert "1 rows have no image, and their buffers have no error flag" in made(no_image)[1]
    assert "1 rows are no buffer of the driver" in made(no_time)[1] and "1 rows are no buffer of the driver" in made(no_buffer)[1]
    assert "do not cover the part" in made(drop("a", 0, 100))[1] and "do not cover the part" in made(drop("b", 900, 200))[1]
    assert against_the_driver({"a": []}, 0, {"a": []})["a"]["rows"] == 0


def test_t_unx_251_the_rule_of_c6():
    for with_r in (3, 4):
        assert verdict_of("C6", 0, 0, with_r, 4).startswith("the recorder without the disk is enough for the moments on this laptop")
    for with_r in (1, 2):
        assert verdict_of("C6", 7, 4, with_r, 4).startswith("a sign that the recorder")
    assert verdict_of("C6", 5, 3, 0, 3).startswith("the recorder without the disk is not enough for the frequent moments")
    for few in ((0, 0, 0, 4), (4, 4, 0, 4), (9, 2, 0, 4), (9, 4, 0, 2)):
        assert verdict_of("C6", *few).startswith("no answer"), few


@pytest.mark.capture_timing
def test_t_unx_251_each_second_part_records_only_to_memory(monkeypatch, tmp_path):
    seen = {}

    def on_run(run):
        real = run._look_at_the_system

        def look(celsius):
            seen.setdefault(run.number, []).append((folders(tmp_path), in_memory()))
            return real(celsius)
        run._look_at_the_system = look
    (problems, lines, _), memory = dry_cause(monkeypatch, tmp_path, FastFactory(faults={"2-2": some, "2-4": some}), step="C6", seconds=4.0, on_run=on_run)
    parts = kinds(lines, "cause part")
    assert [(one["number"], one["arm"], one["whole"]) for one in parts] == [(1, "A", True), (2, "R", True), (3, "A", True), (4, "R", True)], problems
    assert problems == [] and len(kinds(lines, "fast take")) == len(kinds(lines, "deleted")) == 2, problems
    for number, looks in seen.items():
        for on_disk, held_now in looks:
            assert (len(on_disk), len(held_now)) == ((1, 0) if number % 2 else (0, 1)), (number, on_disk, held_now)
    for one in parts[1::2]:
        recorded, helper = one["recorded"], one["freer"]
        assert one["no_copy"] is None and "error flags only" in one["checked"] and recorded["closed"], one
        assert {camera["rows"] for camera in recorded["cameras"].values()} == {recorded["images"]} and recorded["images"] >= 4.0 * 20, recorded
        assert helper["why"] == disk_writer.STOPPED and helper["freed_mb"] > 0 and helper["most_held_mb"] < recorded["mb"], (helper, recorded)
        assert sum(facts["flagged"] for facts in one["cameras"].values()) > 0, "the error flags of the part are lost"
        place = tmp_path / "kept" / one["folder"]
        assert len(list(place.rglob("*.csv"))) == 4 and not list(place.rglob("*.mkv")), "its rows are not kept, or an image file is"
    assert parts[0]["writer"] is None and "recorded" not in parts[0]
    assert folders(tmp_path) == [] and in_memory() == [] and list(memory.iterdir()) == []
    text = corrupt_cause_run.markdown(tmp_path / "r.jsonl")
    assert "**C6**" in text and "- R, with a recording in memory, and nothing of it on the disk: " in text and "- part 4 R was judged by the clock data" in text, text


@pytest.mark.capture_timing
@pytest.mark.parametrize("how, why", [("held", "holds more than 0.001 GB"), ("available", "of memory are available")])
def test_t_unx_251_too_much_memory_ends_the_part(monkeypatch, tmp_path, how, why):
    limits = dict(most=1_000_000) if how == "held" else dict(least=10**17)
    monkeypatch.setattr(disk_writer, "available_memory", lambda: 10**18)
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C6", seconds=6.0, make_freer=partial(dry_freer, **limits))
    first, second = kinds(lines, "cause part")
    assert not second["whole"] and why in second["ended_by"] and why in second["no_copy"] and second["cameras"], second
    assert "part 3 did not start, because part 2 did not end well" in problems and in_memory() == [] and folders(tmp_path) == [], problems


@pytest.mark.capture_timing
def test_t_unx_251_no_room_in_memory_starts_no_camera(monkeypatch, tmp_path):
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C6", make_freer=partial(dry_freer, least=10**17))
    assert len(kinds(lines, "cause part")) == 1 and any("the helper that frees the memory did not start: only" in text for text in problems), problems
    assert in_memory() == []


@pytest.mark.capture_timing
@pytest.mark.parametrize("how, why", [("skipped", "skipped 50 images"), ("missing", "3 rows have no image"), ("rows", "did not end well"),
                                      ("cut", "did not end well"), ("disk", "MB, which is more than 0.5 %")])
def test_t_unx_251_a_part_that_is_no_copy_does_not_count(monkeypatch, tmp_path, how, why):
    real, facts_of, parts = CauseRun._recorded, corrupt_cause_run.disk_facts, []

    def recorded(run, take, buffers):
        found = real(run, take, buffers)
        if how in ("skipped", "missing", "rows"):
            found["cameras"][OV][dict(skipped="unexplained", missing="missing", rows="rows")[how]] = dict(skipped=50, missing=3, rows=1)[how]
        return dict(found, closed=False) if how == "cut" else found
    monkeypatch.setattr(CauseRun, "_recorded", recorded)
    if how == "disk":
        monkeypatch.setattr(corrupt_cause_run, "disk_facts", lambda rows: parts.append(1) or dict(facts_of(rows), written_mb=[80_000, 401][len(parts) - 1]))
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C6", parts=2, seconds=3.0)
    second = kinds(lines, "cause part")[1]
    assert why in second["no_copy"] and any(f"part 2 does not count: {second['no_copy']}" in text for text in problems), second
    assert "- part 2 R does not count: " in corrupt_cause_run.markdown(tmp_path / "r.jsonl") and in_memory() == []

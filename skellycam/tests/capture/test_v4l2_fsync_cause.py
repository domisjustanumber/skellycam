"""T-UNX-252 (specs/unix-capture.md 6.3): the step C7 of T-UNX-221, recordings as now, with an early write of each image, and with no `fsync` each second.

The run on the real cameras is `test_t_unx_221_the_fast_run[C7]` of `test_v4l2_fast.py`, after its trial T4. `fsync_cause.py` states the plan and what each
result means.
"""

import ctypes
import errno
import json
from itertools import count
from types import SimpleNamespace

import numpy
import pytest

from skellycam.tests.capture import corrupt_cause_run, fast_run, fsync_cause
from skellycam.tests.capture.corrupt_cause_run import arm_of
from skellycam.tests.capture.fsync_cause import (
    LATE_MS, WriterData, against_fsyncs, clock_of, facts_of, kind_of, last_fsync, lone_late_stamps, pauses_of, proof_of, verdict_of_c7, why_not_the_arm)
from skellycam.tests.capture.test_v4l2_corrupt_cause import dry_cause
from skellycam.tests.capture.test_v4l2_fast import cool, folders, pytestmark  # noqa: F401 - a fixture and the mark
from skellycam.tests.capture.test_v4l2_hub import kinds, own_children  # noqa: F401 - a fixture

SECOND, MS = 1_000_000_000, 1_000_000
CAMERAS = ("a", "b", "c", "d")


# ----- the change of the writer -----

@pytest.mark.parametrize("arm", "AWN")
def test_t_unx_252_the_writer_does_what_the_arm_asks(monkeypatch, tmp_path, arm):
    from skellycam.core.take_recorder import CameraTakeWriter, start_take
    from skellycam.tests.capture.fake_source import synthetic_jpeg
    from skellycam.tests.take_recorder import ebml
    from skellycam.tests.take_recorder.rec_api import recorder_frame, take_camera

    take = start_take(tmp_path / "take", "take", [take_camera("0a1b", layout=None)], writer="skellycam 2.0.0")
    ticks, ranges, real = count(0, SECOND // 10), [], fsync_cause.start_of_a_write()  # each look at the clock is 0.1 s later: an fsync at each 10th row
    monkeypatch.setattr(fsync_cause, "start_of_a_write", lambda: lambda handle, *what: ranges.append(what) or real(handle, *what))
    sink = SimpleNamespace(writer=None)

    def start(spec, gate_count):
        sink.writer = CameraTakeWriter.start(spec, clock=lambda: next(ticks))
        return True
    sink.start = start
    data = WriterData(SimpleNamespace(take=sink), tmp_path / "fsync-1-cam.json", arm)
    assert sink.start(take.camera_spec("0a1b"), 0)
    jpeg = synthetic_jpeg(640, 480)
    for k in range(40):
        sink.writer.give(recorder_frame(jpeg, k, arrival_ns=take.take_start_host_ns + k * 33 * MS))
    result = sink.writer.end(40)
    assert result.error is None and ebml.payloads(sink.writer.spec.mkv_path) == [jpeg] * 40, "the change damaged the recording"
    data.save()
    proof = proof_of(fsync_cause.read_writers(tmp_path, 1, ["cam", "none"]))
    assert set(proof) == {"cam"} and proof["cam"]["at_the_end"] == 2 and proof["cam"]["arm"] == arm
    assert (proof["cam"]["each_second"], proof["cam"]["left_out"]) == ((0, 3) if arm == "N" else (3, 0)), proof
    assert all(began <= between <= end for began, between, end, _ in data.fsyncs)
    if arm != "W":
        assert ranges == [] and proof["cam"]["sends"] == 0
        return
    assert proof["cam"]["sends"] == len(ranges) >= 38 and proof["cam"]["errors"] == 0, proof
    ends = [start + length for start, length, _ in ranges]
    assert [start for start, *_ in ranges] == [0, *ends[:-1]] and all(end % fsync_cause.PAGE == 0 for end in ends), "a hole or half a page"
    assert {how for *_, how in ranges} == {fsync_cause.SYNC_FILE_RANGE_WRITE} and ends[-1] > 0.9 * sink.writer.spec.mkv_path.stat().st_size


def test_t_unx_252_an_error_of_the_early_write_is_counted_and_the_images_go_on(monkeypatch, tmp_path):
    class Mkv:
        muxed, raw = 0, SimpleNamespace(fileno=lambda: -1)  # no open file: the real call gives an error

        def mux(self, block, k):
            self.muxed += 1

        def tell(self):
            return self.muxed * 10_000

        def fsync(self):
            pass
    sink = SimpleNamespace(writer=SimpleNamespace(_mkv=Mkv(), _fsync_files=None, _fsync_both=None, _finish_files=None), start=lambda: True)
    data = WriterData(SimpleNamespace(take=sink), tmp_path / "fsync-1-cam.json", "W")
    sink.start()
    for k in range(5):
        sink.writer._mkv.mux(b"", k)
    assert sink.writer._mkv.muxed == data.sends == data.errors == 5 and f"OSError({errno.EBADF}" in data.error, data.error

    def broken(*what):
        raise ctypes.ArgumentError("no number")
    data.start_write = broken
    sink.writer._mkv.mux(b"", 5)
    data.save()
    proof = proof_of(fsync_cause.read_writers(tmp_path, 1, ["cam"]))["cam"]
    assert (proof["sends"], proof["errors"]) == (6, 6) and "no number" in proof["error"], proof


def test_t_unx_252_a_part_whose_writer_did_not_work_as_its_arm_does_not_count():
    good = {"A": dict(each_second=700, left_out=0, sends=0), "W": dict(each_second=700, left_out=0, sends=86_000), "N": dict(each_second=0, left_out=700, sends=0)}

    def why(asked, **change):
        proof = {"cam": {**dict(arm=asked, at_the_end=1, errors=0), **good[asked], **change}}
        return why_not_the_arm(asked, proof, ["cam"], 720.0, {"cam": 86_400})
    assert [why(arm) for arm in "AWN"] == [None] * 3 and why("W", errors=860) is None
    for arm, change in (("A", dict(sends=1)), ("A", dict(each_second=600)), ("A", dict(left_out=1)), ("A", dict(at_the_end=0)), ("A", dict(arm="N")),
                        ("W", dict(sends=70_000)), ("W", dict(errors=861)), ("W", dict(each_second=0)), ("N", dict(each_second=1)), ("N", dict(left_out=0)), ("N", dict(sends=5))):
        assert "did not work as in" in why(arm, **change), (arm, change)
    assert "no log" in why_not_the_arm("A", {}, ["cam"], 720.0, {"cam": 1})


# ----- the analysis, on made-up data -----

def made_up(late_at=(), seconds=240, pause_at=()):
    """{camera: rows of the clock data} at 120 fps: the stamps lie on a grid of 4 ms with a small noise and a slow drift. `late_at`: the times in s at which
    the next stamp of one camera is 0.8 ms late. `pause_at`: the times at which each camera waits 25 ms for its last packet."""
    random, found = numpy.random.default_rng(1), {}
    for index, label in enumerate(CAMERAS):
        ideal = numpy.arange(120 * seconds) / 120 * 1000
        ms = numpy.ceil((ideal + index) / 4) * 4 + 0.3 * index + 1e-5 * ideal + random.normal(0, 0.03, len(ideal))
        for number, at in enumerate(late_at):
            if number % len(CAMERAS) == index:
                ms[numpy.searchsorted(ms, at * 1000)] += 0.8
        waits = numpy.full(len(ms), 7.0)
        for at in pause_at:
            waits[numpy.searchsorted(ms, at * 1000)] = 25.0
        found[label] = [(number, round((one + wait) * MS), round(one * MS), 0, 0, 0, 0) for number, (one, wait) in enumerate(zip(ms, waits))]
    return found


def test_t_unx_252_the_clock_of_the_late_stamps():
    beats = numpy.arange(0.4, 238, 1.0037)
    late = lone_late_stamps(made_up(beats))
    assert len(late) > 0.95 * len(beats) and numpy.max(numpy.min(numpy.abs(late[:, None] / 1e9 - beats[None]), axis=1)) < 0.02, "a stamp was found that is not late"
    on, off = round(beats[50] * SECOND) + 10 * MS, round(beats[50] * SECOND) + 500 * MS  # a moment at a beat, and one between two beats
    found = clock_of(late, [on, off])
    assert found["is_clock"] and found["period"] == pytest.approx(1.0037, abs=2e-4) and found["share"] > 0.9 and found["in_window"] == 1, found
    slow = clock_of(lone_late_stamps(made_up(numpy.arange(1, 1190, 5.05), seconds=1200)), [], "5 s")
    assert slow["is_clock"] and slow["period"] == pytest.approx(5.05, abs=5e-3), slow
    random = lone_late_stamps(made_up(numpy.sort(numpy.random.default_rng(5).uniform(1, 238, 90))))
    assert len(random) > 50 and not clock_of(random, [])["is_clock"], clock_of(random, [])
    assert len(lone_late_stamps(made_up())) == 0 and clock_of(lone_late_stamps(made_up()), []) is None
    burst = lone_late_stamps(made_up(numpy.arange(100, 101, 0.05)))
    assert len(burst) == 0, "a burst counts as lone late stamps"
    assert LATE_MS < 0.8


def test_t_unx_252_the_kinds_of_corrupt_images_and_the_fsyncs():
    buffers = made_up(pause_at=[50.0, 90.0])
    pauses = pauses_of(buffers)
    assert [round(at / SECOND) for at in pauses] == [50, 90]
    groups = [[[label, 5, 10 * SECOND + index] for index, label in enumerate(CAMERAS)], [["a", 7, 50 * SECOND + 20 * MS], ["b", 7, 50 * SECOND + 21 * MS]],
              [["a", 9, 90 * SECOND + 20 * MS]], [["c", 3, 120 * SECOND]], [["c", 3, 130 * SECOND], ["d", 3, 130 * SECOND]]]
    groups.append([[label, 6, 90 * SECOND + 30 * MS + index] for index, label in enumerate(CAMERAS)])
    assert [kind_of(group, pauses) for group in groups] == [
        "all_cameras", "several_beside_a_pause", "one_beside_a_pause", "one", "several", "all_cameras_beside_a_pause"]
    writers = {"a": dict(fsyncs=[(at * SECOND, at * SECOND + 50 * MS, at * SECOND + 95 * MS, False) for at in range(1, 200)])}
    assert against_fsyncs([10 * SECOND, 10 * SECOND + 99 * MS, 10 * SECOND + 500 * MS], writers, 0, 200 * SECOND) == (0.67, 0.1)
    assert against_fsyncs([], writers, 0, SECOND) is None and against_fsyncs([1], {}, 0, SECOND) is None
    assert last_fsync(10 * SECOND + 40 * MS, writers) == "a, 40 ms after its start, still running"
    assert last_fsync(10 * SECOND + 200 * MS, writers) == "a, 200 ms after its start, 105 ms after its end" and last_fsync(5, writers) == "none"
    found = facts_of(buffers, groups, writers, 0, 240 * SECOND)
    assert found["kinds"] == dict.fromkeys(fsync_cause.KINDS, 1) and found["moments"] == ["10.000 s: a, 997 ms after its start, 902 ms after its end"], found
    json.dumps(found)


def test_t_unx_252_the_rule_of_the_docstring():
    def part(moments=0, clock=False, slow=False):
        return dict(kinds=dict(all_cameras=moments), clock=dict(is_clock=clock), slow_clock=dict(is_clock=slow))
    dirty, clean = [part(2), part(), part(0, True)], [part()] * 3

    def rule(a, w, n):
        return verdict_of_c7(dict(A=a, W=w, N=n))
    assert rule(dirty, clean, clean).startswith("the wave of data at the fsync, not each large wave")
    assert rule(dirty, dirty, clean).startswith("the flush or the journal")
    assert rule(dirty, clean, dirty) == "not the fsync alone: N is not clean"
    assert "2 parts of N have a clock near 5 s" in rule(dirty, clean, [part(1, False, True), part(0, False, True), part(0, True, True)])
    assert rule([part(0, True)] * 2 + [part()], clean, clean).startswith("the wave"), "a clock in 2 parts is enough for A"
    assert "nothing to compare" in rule(clean, clean, clean) and "nothing to compare" in rule([part(0, True), part(), part()], clean, clean)
    assert "fewer than 3 whole parts that count in W" in rule(dirty, clean[:2], clean)
    assert rule(dirty, [part(0, True), part(), part()], clean) == "no answer: N is clean and W is between"
    assert "".join(arm_of("C7", number) for number in range(1, 10)) == "AWNAWNAWN" and fast_run.PARTS_OF["C7"] == 9


# ----- through the app, on the fake -----

@pytest.mark.capture_timing
def test_t_unx_252_three_arms_with_a_recording(monkeypatch, tmp_path):
    monkeypatch.setitem(fast_run.PARTS_OF, "C7", 3)
    (problems, lines, _), memory = dry_cause(monkeypatch, tmp_path, step="C7", seconds=5.0)
    parts = kinds(lines, "cause part")
    assert [(one["number"], one["arm"], one["whole"], one["no_copy"]) for one in parts] == [(1, "A", True, None), (2, "W", True, None), (3, "N", True, None)], problems
    assert problems == [] and len(kinds(lines, "fast take")) == len(kinds(lines, "deleted")) == 3, "a recording was not checked or not deleted"
    for one in parts:
        assert len(one["proof"]) == 4 and len(list((tmp_path / "kept" / one["folder"]).glob("fsync-*.json"))) == 4, one
        for proof in one["proof"].values():
            assert proof["at_the_end"] in (1, 2) and (proof["each_second"] >= 4) == (one["arm"] != "N") and (proof["sends"] > 0) == (one["arm"] == "W"), one
    assert folders(tmp_path) == [] and list(memory.iterdir()) == []
    text = corrupt_cause_run.markdown(tmp_path / "r.jsonl")
    assert "**C7**" in text and "| 2 W | " in text and "- the rule of the docstring: no answer: fewer than 3 whole parts that count in A, W, N" in text, text


@pytest.mark.capture_timing
def test_t_unx_252_a_writer_that_was_not_changed_is_named(monkeypatch, tmp_path):
    monkeypatch.setitem(fast_run.PARTS_OF, "C7", 1)
    monkeypatch.setattr(corrupt_cause_run, "read_writers", lambda *arguments: {})
    (problems, lines, _), _ = dry_cause(monkeypatch, tmp_path, step="C7", seconds=3.0)
    part, = kinds(lines, "cause part")
    assert "no log of its writer" in part["no_copy"] and any("part 1 does not count" in text for text in problems), problems
    assert "- part 1 A does not count: " in corrupt_cause_run.markdown(tmp_path / "r.jsonl") and folders(tmp_path) == []

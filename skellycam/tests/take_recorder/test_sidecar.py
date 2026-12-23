"""T-REC-07 to T-REC-09, T-REC-11 to T-REC-13 and T-REC-60: the timing sidecar (CSV).

specs/recorder.md, sections 6.5, 7.1, 7.2 and 7.8. The sidecars are read with the test's own strict
reader (`sidecar_check.py`), not with the product.
"""

import datetime
import re
import sys
import time

import pytest

from skellycam.tests.take_recorder import ebml, jpeg_tools, sidecar_check
from skellycam.tests.take_recorder.fake_disk import _REAL_OPEN
from skellycam.tests.take_recorder.rec_api import (
    DAMAGED_BYTES, T0, UTC0, WRITER, Run, camera_key, camera_label, damaged_take, ring_flags, simple_take,
    take_camera)

CLOCKS = {"win32": "windows_qpc", "linux": "linux_monotonic", "darwin": "macos_uptime_raw"}


def local_offset_min():
    return int(datetime.datetime.now().astimezone().utcoffset().total_seconds() // 60)


def test_t_rec_07_header_keys_and_values(tmp_path, runs):
    """T-REC-07 [SFF-700, SFF-707, SFF-710, SFF-742, SFF-743, SFF-749, SFF-772, SFF-774]: each key of
    6.5 in its order with its value; the take keys are equal in each CSV; `clock` is the value of the
    OS; `audio_count` 0; UTF-8 with no byte order mark and LF line ends; the column line."""
    run = simple_take(tmp_path / "take", runs, frames=3)
    sidecars = [sidecar_check.read(run.csv(camera_id)) for camera_id in ("0a1b", "ff00")]
    offset = local_offset_min()
    for position, (camera_id, sidecar) in enumerate(zip(("0a1b", "ff00"), sidecars)):
        data = run.csv(camera_id).read_bytes()
        assert not data.startswith(b"\xef\xbb\xbf") and b"\r" not in data and data.endswith(b"\n")
        data.decode("utf-8")
        assert sidecar.header_order == list(sidecar_check.HEADER_KEYS)
        assert sidecar.columns == list(sidecar_check.COLUMNS)
        header = sidecar.header
        assert data.split(b"\n")[len(sidecar_check.HEADER_KEYS)] == b"frame,source_frame_number,arrival_ns,sample_ns,flags,byte_offset,byte_size,crc32"
        assert header["skellyspecs"] == "video_timing"
        assert (header["format_version"], header["format_prerelease"], header["writer"]) == ("2.0", "1", WRITER)
        assert re.fullmatch(r"[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}", header["take_uuid"])  # uuid4 hex
        assert (header["take_start_host_ns"], header["take_start_utc_ns"]) == (str(T0), str(UTC0))
        assert header["utc_offset_min"] == str(offset)
        assert header["clock"] == CLOCKS[sys.platform] and header["clock_hz"] == ""
        assert (header["group_size"], header["audio_count"], header["group_position"]) == ("2", "0", str(position))
        assert (header["camera_key"], header["camera_label"]) == (camera_key(camera_id), camera_label(camera_id))
        assert (header["nominal_rate"], header["display_rotation"]) == ("30/1", "0")
    take_keys = [[s.header[k] for k in sidecar_check.TAKE_KEYS] for s in sidecars]
    assert take_keys[0] == take_keys[1]
    assert run.manifest()["take_uuid"] == sidecars[0].header["take_uuid"]


def test_t_rec_08_row_fields(tmp_path, runs):
    """T-REC-08 [SFF-701, SFF-704, SFF-741, SFF-744, SFF-754, SFF-755, M3]: `frame` is 0, 1, 2 …; the
    times are relative to `take_start_host_ns`; `sample_ns` is empty for `NO_SAMPLE_NS`; a
    `give_missing` row has empty times and source number; each integer has the form of SFF-701; no
    quote; each CRC is correct."""
    run = Run(tmp_path / "take", [take_camera("0a1b"), take_camera("ff00", os_index=1)])
    runs.append(run)
    plan = [  # (kind, arrival offset, sample offset or None for NO_SAMPLE_NS)
        ("frame", 1_203_311, 1_180_002), ("frame", 1_303_311, None), ("missing", None, None),
        ("frame", 1_400_000, -5), ("frame", 0, 0), ("missing", None, None), ("frame", 2**40, 2**40 - 1),
    ]
    for k, (kind, arrival, sample) in enumerate(plan):
        for camera_id in ("0a1b", "ff00"):
            if kind == "missing":
                run.give_missing(camera_id)
            else:
                run.give(camera_id, k, arrival_ns=T0 + arrival, sample_ns=None if sample is None else T0 + sample)
    run.finish(len(plan))
    for camera_id in ("0a1b", "ff00"):
        data = run.csv(camera_id).read_bytes()
        assert b'"' not in data and b" " not in data.split(b"frame,source_frame_number")[1].split(b"\n# ")[0]
        sidecar = sidecar_check.read(run.csv(camera_id))
        assert sidecar.bad_row is None and len(sidecar.rows) == len(plan)
        for k, ((kind, arrival, sample), row) in enumerate(zip(plan, sidecar.rows)):
            assert row.frame == k
            if kind == "missing":
                assert (row.source_frame_number, row.arrival_ns, row.sample_ns) == (None, None, None)
                assert row.flags == sidecar_check.MISSING and row.byte_offset is not None and row.byte_size
            else:
                assert row.source_frame_number == 1000 + k
                assert row.arrival_ns == arrival and row.sample_ns == sample
            assert row.crc32 == sidecar_check.row_crc(row.raw)


SEQUENCE_09 = [  # (source frame number or None for give_missing, ring flag name or None)
    (1000, None), (1001, None), (1004, None), (1004, None), (1005, "DISCONTINUITY"), (1006, "DHT_INSERTED"),
    (None, None), (1009, None), (1010, None), (1010, "DISCONTINUITY"), (1013, "DHT_INSERTED"),
]


def test_t_rec_09_gap_and_repeat_flags(tmp_path, runs):
    """T-REC-09 [SFF-756]: `gap` and `repeat` as 7.1 gives them; 0 in the first row and after a row
    with no source frame number; `filled` and `encode_skip` are 0; the ring flags `DISCONTINUITY` and
    `DHT_INSERTED` change no flag. Each row with a frame also has the bit `driver_time` (7.8)."""
    frame_flag, _ = ring_flags()
    run = Run(tmp_path / "take", [take_camera("0a1b"), take_camera("ff00", os_index=1)])
    runs.append(run)
    for k, (sfn, flag) in enumerate(SEQUENCE_09):
        for camera_id in ("0a1b", "ff00"):
            if sfn is None:
                run.give_missing(camera_id)
            else:
                run.give(camera_id, k, sfn=sfn, flags=getattr(frame_flag, flag) if flag else 0)
    run.finish(len(SEQUENCE_09))
    expected, previous = [], None
    for sfn, _ in SEQUENCE_09:
        expected.append(sidecar_check.expected_flags(previous, sfn, sfn is None, None if sfn is None else "driver"))
        previous = sfn
    assert expected[:4] == [64, 64, 64 | 1, 64 | 8]
    for camera_id in ("0a1b", "ff00"):
        rows = sidecar_check.read(run.csv(camera_id)).rows
        assert [r.flags for r in rows] == expected
        assert not any(r.flags & (sidecar_check.FILLED | sidecar_check.ENCODE_SKIP) for r in rows)


def test_t_rec_11_end_line_and_no_fit_lines(tmp_path, runs):
    """T-REC-11 [SFF-745, SFF-758, F-1, R1, M3]: a take with one gap (camera A), two damaged frames
    (camera B) and a dead camera (C, from row 30 of 50). Each CSV ends with
    `# end rows= gaps= filled= missing= encode_skips=` in this order with the right counts; no `# fit`
    line; the manifest summary has the `missing` count of each camera."""
    frame_flag, _ = ring_flags()
    ids = ("0a1b", "ff00", "c3d4")
    run = Run(tmp_path / "take", [take_camera(c, os_index=i) for i, c in enumerate(ids)])
    runs.append(run)
    for k in range(50):
        run.give("0a1b", k, sfn=1000 + k + (2 if k >= 10 else 0))  # one gap at row 10
        if k in (5, 6):
            run.give("ff00", k, payload=DAMAGED_BYTES, flags=frame_flag.CAPTURE_ERROR)
        else:
            run.give("ff00", k)
        if k < 30:
            run.give("c3d4", k)
        elif k < 40:
            run.give_missing("c3d4")
    run.finish(50, dead_cameras={"c3d4": "device removed"})
    expected = {"0a1b": (1, 0), "ff00": (0, 2), "c3d4": (0, 20)}  # (gaps, missing)
    summary = run.manifest()["summary"]["cameras"]
    for position, camera_id in enumerate(ids):
        data = run.csv(camera_id).read_bytes()
        last = data.rstrip(b"\n").split(b"\n")[-1].decode()
        gaps, missing = expected[camera_id]
        assert last == f"# end rows=50 gaps={gaps} filled=0 missing={missing} encode_skips=0"
        sidecar = sidecar_check.read(run.csv(camera_id))
        assert sidecar.footer_words() == ["end"]
        assert b"# fit" not in data
        assert summary[position]["missing"] == missing and summary[position]["gaps"] == gaps
        assert list(summary[position]).index("missing") == list(summary[position]).index("filled") + 1


ERROR_BITS = {"OVERSIZE": 0x01, "CAPTURE_ERROR": 0x02, "NO_SOI_EOI": 0x04, "DECODE_ERROR": 0x08}


@pytest.mark.parametrize("case", ["spec_mix", *ERROR_BITS], ids=lambda c: c.lower())
def test_t_rec_12_damaged_frames_are_placeholder_rows(tmp_path, runs, case):
    """T-REC-12 [R3, M1, M3]: frames 0 to 99; frames 20 and 21 have `CAPTURE_ERROR`, frame 50
    `NO_SOI_EOI`; then the same with each bit of the error mask 0x0F. Rows 20, 21 and 50 are
    `missing` rows with the times of the frame and the byte fields of a placeholder block; 100
    blocks; the damaged bytes are not in the MKV; `missing=3`."""
    flags = None if case == "spec_mix" else {k: ERROR_BITS[case] for k in (20, 21, 50)}
    run, used = damaged_take(tmp_path / "take", runs, flags=flags)
    sidecar = sidecar_check.read(run.csv("0a1b"))
    data = run.mkv("0a1b").read_bytes()
    mkv = ebml.walk(data)
    assert len(sidecar.rows) == 100 and len(mkv.blocks) == 100
    reference = jpeg_tools.parse_sof(run.frames(0))
    placeholders = set()
    for row in sidecar.rows:
        if row.frame in used:
            assert row.flags & sidecar_check.MISSING
            assert row.source_frame_number == 1000 + row.frame and row.arrival_ns is not None and row.sample_ns is not None
            payload = data[row.byte_offset:row.byte_offset + row.byte_size]
            sof = jpeg_tools.parse_sof(payload)
            assert (sof.width, sof.height, sof.factors) == (reference.width, reference.height, reference.factors)
            assert int(jpeg_tools.decode_pyav(payload)[1].max()) == 0
            placeholders.add(payload)
        else:
            assert not row.flags & sidecar_check.MISSING
            assert data[row.byte_offset:row.byte_offset + row.byte_size] == run.frames(row.frame)
    assert len(placeholders) == 1, "one placeholder for each camera file (M2)"
    assert DAMAGED_BYTES[:40] not in data
    assert sidecar.end["missing"] == 3
    assert sidecar_check.read(run.csv("ff00")).end["missing"] == 0


@pytest.mark.parametrize("case", list(ERROR_BITS), ids=str.lower)
def test_a_flagged_frame_with_a_readable_jpeg_is_a_missing_row(tmp_path, runs, case):
    """7.2: the error bit alone makes the row `missing`, also when the frame has a readable SOF. The spec has
    no layout and frame 0 is flagged with another size: the placeholder takes its layout from the first good
    frame (6.4)."""
    run = Run(tmp_path / "take", [take_camera("0a1b", layout=None)])
    runs.append(run)
    other = jpeg_tools.synthetic_jpeg(0, 320, 240)
    run.give("0a1b", 0, payload=other, flags=ERROR_BITS[case])
    for k in range(1, 10):
        run.give("0a1b", k, flags=ERROR_BITS[case] if k == 5 else 0)
    run.finish(10)
    sidecar = sidecar_check.read(run.csv("0a1b"))
    data = run.mkv("0a1b").read_bytes()
    assert [row.frame for row in sidecar.rows if row.flags & sidecar_check.MISSING] == [0, 5]
    assert other not in data and run.frames(5) not in data
    reference = jpeg_tools.parse_sof(run.frames(1))
    for row in sidecar.rows[0], sidecar.rows[5]:
        sof = jpeg_tools.parse_sof(data[row.byte_offset:row.byte_offset + row.byte_size])
        assert (sof.width, sof.height, sof.factors) == (reference.width, reference.height, reference.factors)


def test_t_rec_13_one_write_for_each_row(tmp_path, runs, disk):
    """T-REC-13 [SFF-744, SFF-787]: a spy on the writes of the CSV file object. One `write` call for
    each row, with its LF; the file on disk holds only complete lines after each call."""
    faults = []

    def after_write(handle, data):
        if handle.kind != ".csv":
            return
        if not data.endswith(b"\n") or data.count(b"\n") != 1:
            faults.append(("not one line", data[:60]))
        with _REAL_OPEN(handle.path, "rb") as reader:
            content = reader.read()
        if not content.endswith(b"\n"):
            faults.append(("incomplete line on disk", content[-60:]))

    disk.after_write = after_write
    run = simple_take(tmp_path / "take", runs, frames=30)
    assert faults == []
    for camera_id in ("0a1b", "ff00"):
        path = run.csv(camera_id).resolve()
        rows = [e for e in disk.events_of("write") if e[3] == path.relative_to(disk.root).as_posix()]
        sidecar = sidecar_check.read(path)
        lines = len(sidecar.header) + 1 + len(sidecar.rows) + len(sidecar.footer)
        assert len(rows) == lines, "one write call for each line"


C, D, N, U = ("camera", True), ("driver", True), (None, False), (None, True)  # U: a time with no kind
CAM, DRV, MISS = sidecar_check.CAMERA_TIME, sidecar_check.DRIVER_TIME, sidecar_check.MISSING
KINDS_60 = {  # name -> (the kind and "has a sample time" of each frame, the bits of each row, the count of warnings)
    "camera": ([N, N, C, C, C], [0, 0, CAM, CAM, CAM], 0),  # no time before the first fit
    "a camera frame with no time": ([C, ("camera", False), C], [CAM, 0, CAM], 0),
    "driver": ([D, D, D], [DRV, DRV, DRV], 0),
    "no sample time": ([N, N, N], [0, 0, 0], 0),
    "driver with no time": ([("driver", False)] * 3, [0, 0, 0], 0),
    "two kinds": ([N, C, D, C, D], [0, CAM, DRV, CAM, DRV], 0),
    "a time with no kind": ([D, U, D, U], [DRV, 0, DRV, 0], 1),
    "no known kind": ([U, U, U], [0, 0, 0], 1),
    "a wrong kind": ([("other", True), ("none", True)], [0, 0], 1),
}


def kind_warnings(caplog):
    return [record for record in caplog.records if "kind of the sample time" in record.getMessage()]


@pytest.mark.parametrize("held", [False, True], ids=["layout", "held rows"])
@pytest.mark.parametrize("name", KINDS_60)
def test_t_rec_60_the_kind_of_the_sample_time(tmp_path, runs, caplog, name, held):
    """T-REC-60 [D4FK], 7.8: each row with a `sample_ns` has the bit of its kind and not the other bit. No time is
    emptied: also not a time of a second kind, and not a time whose kind is not known. Such a time has no bit, and it
    gives one warning for the file. An empty `sample_ns` has no bit. No footer line gives the kind.
    `held rows`: the camera gave no JPEG layout, so the first row, a damaged frame, waits for a good frame."""
    frames, bits, warnings = KINDS_60[name]
    run = Run(tmp_path / "take", [take_camera("0a1b", **(dict(layout=None) if held else {}))])
    runs.append(run)
    given = []
    for k, (kind, timed) in enumerate(frames):
        damaged = dict(payload=DAMAGED_BYTES, flags=ring_flags()[0].CAPTURE_ERROR) if held and k < 1 else {}
        given.append(run.give("0a1b", k, sample_source=kind, **damaged, **({} if timed else dict(sample_ns=None))))
    run.finish(len(frames) + 1)  # one `missing` row: it has no time and no kind
    sidecar = sidecar_check.read(run.csv("0a1b"))
    assert [row.sample_ns for row in sidecar.rows] == [
        *(frame.sample_ns - T0 if timed else None for frame, (_, timed) in zip(given, frames)), None]
    assert [row.arrival_ns for row in sidecar.rows] == [*(frame.arrival_ns - T0 for frame in given), None]
    assert [row.flags for row in sidecar.rows] == [bits[0] | (MISS if held else 0), *bits[1:], MISS]
    assert len(kind_warnings(caplog)) == warnings
    assert sidecar.footer_words() == ["end"] and b"# sample_time" not in sidecar.data


@pytest.mark.parametrize("sample", [0, -5], ids=["zero", "before the take start"])
def test_t_rec_60_a_relative_time_of_zero_or_less(tmp_path, runs, sample):
    """T-REC-60, 7.8: a `sample_ns` of 0 or less in the row is a time, and it has its bit."""
    run = Run(tmp_path / "take", [take_camera("0a1b")])
    runs.append(run)
    run.give("0a1b", 0, sample_ns=T0 + sample, sample_source="camera")
    run.finish(1)
    row, = sidecar_check.read(run.csv("0a1b")).rows
    assert (row.sample_ns, row.flags) == (sample, CAM)


def test_t_rec_60_the_kind_goes_with_the_other_flags(tmp_path, runs):
    """T-REC-60, 7.8: the bit of the kind stands beside `gap`, `repeat` and `missing`. A damaged frame that keeps its
    time has it: a frame with an error flag, and a frame with no readable SOF. A damaged frame with no time, and a
    `missing` row with no frame, have none. The ring flag `DHT_INSERTED` (0x20) does not become `camera_time`. The CRC
    of the row covers the bits. The counts of `# end` and of the manifest count `gap` and `missing` only."""
    flag = ring_flags()[0]
    assert flag.DHT_INSERTED == CAM, "the ring flag has the value of `camera_time`"
    plan = [  # (the arguments of `give`, or None for `give_missing`; the flags of the row)
        (dict(sfn=10, sample_source="camera"), 32),
        (dict(sfn=13, sample_source="camera"), 32 | 1),
        (dict(sfn=13, sample_source="driver"), 64 | 8),
        (dict(sfn=16, sample_source="driver", payload=DAMAGED_BYTES, flags=flag.CAPTURE_ERROR), 64 | 16 | 1),
        (dict(sfn=17, sample_source="camera", payload=DAMAGED_BYTES), 32 | 16),
        (dict(sfn=18, sample_source="camera", sample_ns=None, payload=DAMAGED_BYTES, flags=flag.CAPTURE_ERROR), 16),
        (None, 16),
        (dict(sfn=20, sample_source="driver", flags=flag.DHT_INSERTED), 64),
        (dict(sfn=21, sample_source=None, sample_ns=None, flags=flag.DHT_INSERTED), 0),
    ]
    run = Run(tmp_path / "take", [take_camera("0a1b")])
    runs.append(run)
    for k, (frame, _) in enumerate(plan):
        if frame is None:
            run.give_missing("0a1b")
        else:
            run.give("0a1b", k, **frame)
    run.finish(len(plan))
    sidecar = sidecar_check.read(run.csv("0a1b"))
    assert [row.flags for row in sidecar.rows] == [flags for _, flags in plan]
    for row in sidecar.rows:
        fields = row.raw.split(b",")
        fields[4] = str(row.flags & ~row.time_kind).encode()
        assert (sidecar_check.row_crc(b",".join(fields)) == row.crc32) == (row.time_kind == 0), "the CRC covers the bits"
    assert sidecar.footer[-1][2] == b"# end rows=9 gaps=2 filled=0 missing=4 encode_skips=0"
    camera = run.manifest()["summary"]["cameras"][0]
    assert (camera["gaps"], camera["filled"], camera["missing"]) == (2, 0, 4)


def marks(sidecar):
    return [(row.sample_ns is not None, row.time_kind) for row in sidecar.rows]


TWO_KINDS = [(True, DRV if k % 3 == 2 else CAM) for k in range(9)]


def test_t_rec_60_the_marks_after_a_cut_and_a_repair(tmp_path, runs):
    """T-REC-60, 7.4 and 7.8: a pair with no normal end keeps the marks of each kept row. Camera `ff00` ends with
    `abandon`. The file of `0a1b` ends in the middle of row 6. The completion changes no byte of a kept row, and each
    row that it adds has only the flag `missing`."""
    run = Run(tmp_path / "take", [take_camera("0a1b"), take_camera("ff00", os_index=1)])
    runs.append(run)
    for k, (_, mark) in enumerate(TWO_KINDS):
        for camera_id in ("0a1b", "ff00"):
            run.give(camera_id, k, sample_source="driver" if mark == DRV else "camera")
    run.end(9, ["0a1b"])
    assert run.writers["ff00"].abandon() is None
    before = {camera_id: sidecar_check.read(run.csv(camera_id)) for camera_id in ("0a1b", "ff00")}
    assert before["ff00"].footer == [] and marks(before["ff00"]) == TWO_KINDS
    run.csv("0a1b").write_bytes(before["0a1b"].data[:before["0a1b"].rows[6].offset + 9])
    run.take.finish([run.results["0a1b"], None], frame_count=12)
    for camera_id, kept in (("0a1b", 6), ("ff00", 9)):
        after = sidecar_check.read(run.csv(camera_id))
        assert after.footer_words() == ["repair", "end"]
        assert [row.raw for row in after.rows[:kept]] == [row.raw for row in before[camera_id].rows[:kept]]
        assert marks(after)[:kept] == TWO_KINDS[:kept]
        assert [row.flags for row in after.rows[kept:]] == [MISS] * (12 - kept)
        assert after.end == {"rows": 12, "gaps": 0, "filled": 0, "missing": 12 - kept, "encode_skips": 0}


@pytest.mark.parametrize("case", ["torn last row", "kill"])
def test_t_rec_60_the_marks_after_the_end_of_the_writer_process(tmp_path, runs, children, case):
    """T-REC-60, 7.4 and 7.8: the process of the writer ends during a take. `torn last row`: `os._exit` in the middle
    of the write of row 6. `kill`: a kill while it waits for a frame. Each complete row on the disk has its mark before
    the completion, and each kept row has it after the completion."""
    run = Run(tmp_path / "take", [take_camera("0a1b")], start_writers=False)
    runs.append(run)
    camera, torn = run.cameras[0], case == "torn last row"
    rules = [{"kind": ".csv", "action": "exit", "partial": True, "after": 6, "row_only": True}] if torn else []
    child = children({"mode": "writer", "spec": run.take.camera_spec("0a1b"), "width": camera.width,
                      "height": camera.height, "layout": "422", "root": str(run.folder), "rules": rules})
    child.expect("started")
    child.send("give", k_from=0, k_to=4, sample_source="camera")
    child.send("give", k_from=4, k_to=9, sample_source="driver")
    rows = 6 if torn else 8  # row 8 waits for the block after it (6.3)
    if torn:
        assert child.wait(60) == 9
    else:
        deadline = time.monotonic() + 30
        while len(sidecar_check.read(run.csv("0a1b")).rows) < rows and time.monotonic() < deadline:
            time.sleep(0.02)
        assert child.kill() != 0
    before = sidecar_check.read(run.csv("0a1b"))
    assert (before.torn_bytes > 0) == torn and before.footer == []
    expected = [(True, CAM if k < 4 else DRV) for k in range(rows)]
    assert marks(before) == expected, "the marks before the completion"
    run.take.finish([None], frame_count=12, dead_cameras={"0a1b": "exit code 9"})
    after = sidecar_check.read(run.csv("0a1b"))
    assert [row.raw for row in after.rows[:rows]] == [row.raw for row in before.rows] and marks(after)[:rows] == expected
    assert [row.flags for row in after.rows[rows:]] == [MISS] * (12 - rows)
    assert after.footer_words() == ["repair", "end"]


@pytest.mark.parametrize("close", ["end", "abandon"])
def test_t_rec_60_a_camera_with_only_damaged_frames(tmp_path, runs, close):
    """T-REC-60, 6.4 and 7.8: no layout and no good frame, so each row waits until the files close. The rows then get
    the bit of their kind: at `end`, which adds a `missing` row, and at `abandon`, which adds none."""
    run = Run(tmp_path / "take", [take_camera("0a1b", layout=None)])
    runs.append(run)
    given = [run.give("0a1b", k, payload=DAMAGED_BYTES, flags=ring_flags()[0].CAPTURE_ERROR, sample_source="camera")
             for k in range(3)]
    if close == "end":
        run.finish(4)
    else:
        assert run.writers["0a1b"].abandon() is None
    sidecar = sidecar_check.read(run.csv("0a1b"))
    assert [row.flags for row in sidecar.rows] == [CAM | MISS] * 3 + ([MISS] if close == "end" else [])
    assert [row.sample_ns for row in sidecar.rows[:3]] == [frame.sample_ns - T0 for frame in given]


@pytest.mark.parametrize("ended", [False, True], ids=["no end line", "end line"])
def test_t_rec_60_a_file_with_the_old_sample_time_line(tmp_path, runs, ended):
    """T-REC-60, 7.4 and 7.8: a file of 2026-12-23 has the footer line `# sample_time` and no kind in its rows. With no
    `# end` line, the completion cuts the old line and changes no row. With one, it changes nothing."""
    run = Run(tmp_path / "take", [take_camera("0a1b")])
    runs.append(run)
    for k in range(5):
        run.give("0a1b", k, sample_source=None)
    run.end(5)
    path = run.csv("0a1b")
    new = sidecar_check.read(path)
    assert marks(new) == [(True, 0)] * 5
    end = new.data[new.data.rindex(b"# end"):]
    old = new.data[:-len(end)] + b"# sample_time source=camera\n" + (end if ended else b"")
    path.write_bytes(old)
    run.take.finish([None], frame_count=5 if ended else 7)
    after = sidecar_check.read(path)
    if ended:
        assert after.data == old and after.footer_words() == ["sample_time", "end"]
    else:
        assert after.footer_words() == ["repair", "end"]
        assert [row.raw for row in after.rows[:5]] == [row.raw for row in new.rows]
        assert [row.flags for row in after.rows[5:]] == [MISS] * 2

# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""The recorder, L-RATE, L-SOAK and run_laptop.py (no camera)."""
import io
import json
import os
import types

import pytest

import camclock
import camworker
import exposure
import run_laptop
import run_suite

JPEG = b"\xff\xd8" + bytes(96) + b"\xff\xd9"


# ------------------------------------------------------------------------------------------- the writer
def test_writer_deletes_only_its_own_oldest_segments(tmp_path):
    other = tmp_path / "seg_000999.mjpeg"       # not written by this writer
    other.write_bytes(b"keep")
    size = 1000

    def free(folder):    # a disk of 5 segments above the reserve
        return 10_000 + 5 * size - sum(p.stat().st_size for p in folder.glob("seg_*") if p != other)

    w = camworker.SegmentWriter(tmp_path, size, 10_000, disk_free=free)
    w.start()
    for _ in range(100):
        assert w.put(JPEG)
    out = w.finish()
    assert out["error"] is None and out["frames_not_written"] == 0 and out["finished"]
    assert out["bytes_written"] == 100 * len(JPEG) and out["segments_deleted"] == 5
    assert free(tmp_path) >= 10_000 - len(JPEG)
    assert other.read_bytes() == b"keep"
    kept = sorted(p.name for p in tmp_path.glob("seg_0000*.mjpeg") if p != other)
    assert kept == [f"seg_{i:06d}.mjpeg" for i in range(5, 10)]


def test_writer_stops_when_something_else_fills_the_disk(tmp_path):
    w = camworker.SegmentWriter(tmp_path, 1000, 10_000, disk_free=lambda folder: 100)
    w.start()
    w.put(JPEG)
    out = w.finish()
    assert "OSError" in out["error"] and not list(tmp_path.glob("seg_*"))
    assert w.put(JPEG) is False and w.dropped == 1


def test_writer_backlog_limit_counts_frames(tmp_path):
    w = camworker.SegmentWriter(tmp_path, 1000, 0, max_backlog=250)    # not started: the disk takes nothing
    assert [w.put(JPEG) for _ in range(4)] == [True, True, False, False]
    assert w.dropped == 2 and w.take_backlog_max() == 200


# ------------------------------------------------------------------------------------------- the frame loop
class Queue:
    """30 fps on the buffer clock; the first timestamp is 1.6 s too early (as on the Global Shutter camera); frame 5
    is missing; the camera leaves the bus after ``last`` frames."""

    def __init__(self, last):
        self.last, self.n, self.maps, self.given = last, 0, [JPEG], False

    def dqbuf(self):
        if self.given:           # one frame for each poll, like a camera
            self.given = False
            return None
        if self.n == self.last:
            raise camworker.V4L2Error("dqbuf", 19, "sim")
        self.n, self.given = self.n + 1, True
        seq = self.n if self.n >= 5 else self.n - 1
        us = 2_000_000 + seq * 33_333 - (1_600_000 if self.n == 1 else 0)
        return types.SimpleNamespace(index=0, bytesused=len(JPEG), sequence=seq, flags=0, timestamp=types.SimpleNamespace(
            tv_sec=us // 10**6, tv_usec=us % 10**6))

    def qbuf(self, index):
        pass


@pytest.mark.linux_only
def test_record_stream_keeps_the_totals_when_the_camera_leaves(fake_root, tmp_path):
    r, w = os.pipe()
    os.write(w, b"x")      # always ready
    import sysfs
    node = sysfs.discover_cameras()[0]["node"]
    cap = types.SimpleNamespace(
        a=types.SimpleNamespace(op_timeout_s=15, device=node), mode=(None, 0, 0, 30.0), t={}, t_streamon=0,
        dev=types.SimpleNamespace(fd=r), vq=Queue(20), wd=types.SimpleNamespace(stage=lambda *a: None))
    windows = io.StringIO()
    writer = camworker.SegmentWriter(tmp_path, 10**6, 0)
    writer.start()
    out = camworker.record_stream(cap, 60, 1000, 1000, writer, windows, tmp_path)
    assert writer.finish()["bytes_written"] == 20 * len(JPEG)
    assert out["stop_reason"].startswith("dqbuf") and out["counts"]["frames"] == 20
    assert out["counts"]["seq_missing"] == 1 and out["counts"]["bad_markers"] == 0
    assert out["gap_events"][0]["missing"] == 1 and len(out["gap_events"]) == 1
    assert out["first_ts_gap_ms"] == 1633.33 and 28 < out["fps_buffer_ts"] < 30      # 18 frame times, 1 frame missing
    rows = [json.loads(x) for x in windows.getvalue().splitlines()]
    assert rows[0]["max_gap_ms"] < 67 and rows[0]["fps"] > 28
    assert sum(x["frames"] for x in rows) == 20 and (tmp_path / "t000000.jpg").read_bytes() == JPEG


@pytest.mark.parametrize("works_at, released", [(3, True), (None, False)])
def test_a_stuck_alt_is_released_by_a_start_and_stop(monkeypatch, works_at, released):
    """The controller refuses alt 0 until the camera with the large reservation stops (here: at the third try)."""
    state = {"alt": 11, "tries": 0}

    class Stub:
        def __init__(self, *a): pass
        def streamon(self): state["tries"] += 1
        def close(self, streamoff): state["alt"] = 0 if state["tries"] == works_at else 11

    monkeypatch.setattr(camworker.v4l2, "MmapQueue", Stub)
    monkeypatch.setattr(camworker, "usb_dir_for_node", lambda node: None)
    monkeypatch.setattr(camworker, "granted_alts", lambda ud: [{"interface": "x", "alt": state["alt"]}])
    monkeypatch.setattr(camworker.time, "sleep", lambda s: None)
    cap = camworker.Capture(types.SimpleNamespace(device="/dev/video0", op_timeout_s=15, buffers=4),
                            types.SimpleNamespace(stage=lambda *a: None), ("MJPG", 1, 1, 30.0))
    cap.dev = types.SimpleNamespace(fd=0)
    out = cap.release_alt(0.05)
    assert out["alt"] == [11] and out["released"] is released and (out["tries"] == 3 if released else out["tries"] > 1)
    state["alt"] = 0
    assert cap.release_alt(1) is None


def test_the_largest_reservation_starts_last(tmp_path):
    soak = run_suite.load_module("L-SOAK")
    seen = []
    ctx = types.SimpleNamespace(
        args=types.SimpleNamespace(soak_reserve_gb=1), slug=str, test_dir=lambda *a: tmp_path, raw_test_dir=lambda *a: tmp_path,
        worker_cmd=lambda *a: list(a), camcmd_parallel=lambda jobs: seen.extend(j["argv"][2] for j in jobs) or [{}] * len(jobs))
    mode = {"w": 1280, "h": 720, "fps": 30.0, "fourcc": "MJPG"}
    picks = {k: {"mode": mode, "bandwidth": b} for k, b in (("G", {"reserved_bytes_s": 393}), ("W", {"reserved_bytes_s": 24}), ("N", None))}
    got = soak.record_all(ctx, picks, {k: {"vid": "046d", "pid": "085c", "node": k} for k in picks}, {k: {} for k in picks}, 1, "x")
    assert seen == ["N", "W", "G"] and set(got) == set(picks)


# ------------------------------------------------------------------------------------------- small rules
def test_exposure_fits_in_the_frame_time():
    c = {exposure.AUTO_EXPOSURE: {"min": 0, "max": 3}, exposure.EXPOSURE: {"min": 3, "max": 2047, "step": 1}}
    assert exposure.sets_for({"vid": "046d", "pid": "085c"}, c, 30).endswith("=78") and exposure.sets_for({"vid": "046d", "pid": "085c"}, c, 120).endswith("=66")
    c[exposure.EXPOSURE]["step"] = 10
    assert exposure.sets_for({"vid": "046d", "pid": "085c"}, c, 30).endswith("=73")       # min + n x step
    assert exposure.sets_for({"vid": "046d", "pid": "085c"}, {}, 30) == ""


def test_next_mode_always_takes_load_off():
    soak = run_suite.load_module("L-SOAK")
    rows = [{"mode": {"fps": f, "w": w, "h": 1}, "bytes_s": b} for f, w, b in ((120, 10, 50), (60, 20, 90), (30, 20, 40))]
    first = soak.fastest_first(rows)[0]
    assert first["mode"]["fps"] == 120
    assert soak.next_mode(rows, first)["mode"]["fps"] == 30 and soak.next_mode(rows, rows[2]) is None


def test_bandwidth_finds_the_smallest_setting_that_fits():
    rate = run_suite.load_module("L-RATE")
    cam = {"speed": "HS", "descriptors": {"streams": [{"alt_table": [
        {"alt": 1, "bytes_per_interval": 1000, "bInterval": 1}, {"alt": 2, "bytes_per_interval": 3072, "bInterval": 1}]}]}}
    b = rate.bandwidth(cam, 2, 200_000, 30.0)
    assert b["reserved_bytes_s"] == 24_576_000 and b["needed_bytes_s"] == 6_300_000 and b["smallest_alt_that_fits"] == 1
    assert b["reserved_over_needed"] == 3.9


def test_setup_check_counts_two_cameras_of_one_model():
    cams = [{"vid": "1bcf", "pid": "2cd1"}, {"vid": "046d", "pid": "085c"}, {"vid": "0bda", "pid": "0001"}]
    assert run_laptop.missing(run_laptop.SETUPS["1"], cams) == ["DECXIN 2cd1", "Global Shutter"]
    assert run_laptop.extra(run_laptop.SETUPS["1"], cams) == ["C922"]        # the built-in camera is no extra


# ------------------------------------------------------------------------------------------- end to end
@pytest.mark.linux_only
def test_long_run_to_summary(fake_root, tmp_path, monkeypatch):
    pytest.importorskip("PIL")
    pytest.importorskip("numpy")
    import simcam
    import suitectx
    sim = simcam.SimCam()
    for name in ("run_child", "camcmd"):
        monkeypatch.setattr(suitectx.LinuxCtx, name, lambda self, argv, timeout_s, env=None: sim(argv, timeout_s))
    monkeypatch.setattr(suitectx.LinuxCtx, "camcmd_parallel", lambda self, jobs: [sim(j["argv"], 0) for j in jobs])
    out, raw = tmp_path / "results" / "setup3_long_x", tmp_path / "raw"
    assert run_suite.main(["--only", "ID,RATE,SOAK", "--max-height", "0", "--out-dir", str(out), "--raw-dir", str(raw),
                           "--no-camlock", "--soak-hours", "0.05", "--soak-reserve-gb", "0"]) == 0      # /tmp can be a small RAM disk
    rate = json.loads((out / "L-RATE.json").read_text())["measurements"]["cameras"]
    assert list(rate)[-1].startswith("1532:0e05")          # the Kiyo Pro is last
    assert (out / "l_rate").is_dir() and not list((out / "l_rate").rglob("frames.jsonl"))
    soak = json.loads((out / "L-SOAK.json").read_text())
    m = soak["measurements"]
    assert any(k.startswith("4c4a:4a55") for k in m["left_out"])
    assert len(m["trials"]) >= 2                          # the C922 was refused, then took a slower mode
    c922 = next(v for k, v in m["cameras"].items() if k.startswith("046d:085c"))
    assert "@30" in c922["mode"] and c922["ok"] and c922["minutes"]["n"] == 2
    assert soak["verdicts"]["SOAK"]["rating"] == "yes"
    assert {len(list(d.glob("seg_*"))) for d in (raw / "l_soak" / "long").iterdir()} == {1}
    assert list((raw / "l_soak").glob("trial_*/*")) and not list((raw / "l_soak").glob("trial_*/*/seg_*"))

    # finish: serials out of the texts and the folder names, the summary readable
    monkeypatch.setenv("SKELLYCAM_RAW_ROOT", str(raw))
    serials = [c["serial"] for c in json.loads((out / "run.json").read_text())["cameras_found"] if c["serial"]]
    assert serials
    (out / "kernel.txt").write_text("usb 1-2: SerialNumber: AB12CD34\nusb 1-3: SerialNumber: 01.00.00\n")
    run_laptop.remove_private(out.parent)
    everything = "".join(p.read_text() for p in out.rglob("*") if p.is_file()) + "".join(str(p) for p in out.rglob("*"))
    assert not [s for s in serials if s in everything] and "AB12CD34" not in everything
    text = run_laptop.summary(out.parent)
    assert "## setup3_long_x" in text and "| C922" in text and "L-SOAK" in text


def test_firmware_version_is_no_serial(tmp_path):
    (tmp_path / "run.json").write_text(json.dumps({"cameras_found": [
        {"pid": "2cd1", "serial": "01.00.00"}, {"pid": "5234", "serial": "2605160001"}, {"pid": "0843", "serial": None}]}))
    assert run_laptop.serial_names(tmp_path) == {"2605160001": "SN-5234-1"}


# ------------------------------------------------------------------------------------------- the time stamps
def packets(pts, stc, ns):
    usb = {"dev_sof": 7, "host_sof": 8}
    return [{"pts": pts - 1, "stc": stc, "ns": ns, **usb}, {"pts": None, "stc": None, "ns": ns + 5, **usb},
            {"pts": pts, "stc": stc + 9, "ns": ns + 9, **usb}]


def test_frame_log_joins_the_two_nodes_by_the_frame_number(tmp_path):
    log = camclock.FrameLog(tmp_path)
    log.start()
    log.camera(0, packets(10, 100, 1000))
    log.frame(0, 1, 2, 50, False)
    log.frame(1, 3, 4, 60, True)              # its camera part comes later
    log.camera(1, packets(20, 200, 2000))
    log.camera(2, packets(30, 300, 3000))     # frame 2 is lost
    log.frame(3, 5, 6, 70, False)             # no camera part
    out = log.finish()
    rows = (tmp_path / "timestamps.csv").read_text().splitlines()
    assert rows[0].split(",") == list(camclock.COLUMNS)
    assert rows[1:] == ["0,10,9,100,1000,7,8,109,1009,7,8,1,2,50,0", "1,20,19,200,2000,7,8,209,2009,7,8,3,4,60,1",
                        "3,,,,,,,,,,,5,6,70,0"]
    assert out["rows"] == 3 and out["with_camera_stamp"] == 2 and out["error"] is None
    about = json.loads((tmp_path / "timestamps.json").read_text())
    assert about["end"]["monotonic_ns"] >= about["start"]["monotonic_ns"] and about["columns"]


def test_clock_report_finds_the_speed_through_a_wrap_and_a_lost_frame(tmp_path):
    lines = [",".join(camclock.COLUMNS)]
    for i in range(3000):                     # 100 s at 30 fps, a 48 MHz clock that is 20 ppm fast; the counter wraps at 89 s
        if i == 500:
            continue
        t = i / 30
        pts = 0 if i == 0 else int(4_000_000_000 + t * 48_000_000 * 1.00002) % 2**32
        lines.append(f"{i},{pts},,,,,,,,,,{int(t * 1e9) + (i % 2) * 1_000_000},0,1,0")
    (tmp_path / "timestamps.csv").write_text("\n".join(lines))
    r = camclock.report(tmp_path / "timestamps.csv", block_s=20)
    assert r["frames"] == 2999 and r["without_stamp"] == 0 and r["stamp_not_rising"] == 0
    assert abs(r["ticks_per_s"] / 48_000_960 - 1) < 2e-6 and abs(r["interval_ms"] - 33.3333) < 0.001
    assert r["stamp_jitter_ms"] < 0.0001 and 0.9 < r["driver_jitter_ms"] < 1.1 and len(r["block_offset_ms"]) == 5
    assert camclock.report(tmp_path / "none.csv") == {"frames": 0}


def test_state_log_writes_only_changes(tmp_path, monkeypatch):
    soak = run_suite.load_module("L-SOAK")
    states = [{"dpms": "On", "locked": "no"}] * 2 + [{"dpms": "Off", "locked": "no"}]
    log = soak.StateLog(tmp_path / "state.jsonl", every_s=0)
    monkeypatch.setattr(log, "session", lambda: None)
    monkeypatch.setattr(log, "state", lambda session, ask: states.pop(0) if len(states) > 1 else log.over.set() or states[0])
    log.run()
    rows = [json.loads(x) for x in (tmp_path / "state.jsonl").read_text().splitlines()]
    assert [{k: v for k, v in r.items() if not k.endswith("_ns")} for r in rows] == [{"dpms": "On", "locked": "no"}, {"dpms": "Off"}]


def test_global_shutter_records_in_auto_exposure():
    c = {exposure.AUTO_EXPOSURE: {"value": 1}, exposure.EXPOSURE: {"min": 1, "max": 10000, "step": 1}, exposure.DYNAMIC_RATE: {}}
    assert exposure.sets_for({"vid": "32e4", "pid": "5234"}, c, 200.0) == "0x009a0903=0,0x009a0901=3"
    assert exposure.sets_for({"vid": "1bcf", "pid": "2cd1"}, c, 200.0) == "0x009a0903=0,0x009a0901=1,0x009a0902=40"


def test_the_camera_list_warns_about_a_usb2_cable(capsys):
    cam = {"vid": "32e4", "pid": "5234", "name": "x", "node": "/dev/video0", "usb_name": "3-1", "speed": "HS"}
    run_laptop.show([cam])
    assert "USB 2 speed" not in capsys.readouterr().out
    run_laptop.show([dict(cam, speed_downgraded=True)])
    assert "USB 2 speed" in capsys.readouterr().out

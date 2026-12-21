# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""L-SOAK: one long recording of all cameras together, at the fastest modes that they hold together.

1. Short trials: each camera starts with its fastest mode of L-RATE. A camera that is refused, slow or loses frames
   takes its next mode with a lower data rate, until a trial is good for all.
2. The long recording (--soak-hours, 2): each camera has its own process, which writes the camera's JPEGs to disk and
   deletes its own oldest files, so that --soak-reserve-gb (20) stays free.

Each camera gives one line for each minute (windows.jsonl), and the runner gives one line for each minute of the
machine: CPU, temperature, memory, disk (system.jsonl), and one for each change of the screen, the lock and the
graphics (state.jsonl). timestamps.csv in the raw folder has the camera's and the laptop's times of each frame
(linuxlib/camclock.py). The last file of each camera and one JPEG for each minute stay
in the raw folder. --soak-exclude (default: the generic camera 4c4a:4a55, which reaches only 25 fps) leaves models out.
"""
from __future__ import annotations

import glob
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from common import jpegcheck, rating, results
import camclock
import exposure
from suitectx import combine
from tutil import gate, mode_args, mode_text, worker_error

TEST = "L-SOAK"
INFO = {"goal": "performance", "summary": "long recording of all cameras at the fastest modes they hold together",
        "opens_cameras": True}
RATE_OK, TRIAL_LOST_OK, SOAK_LOST_OK = 0.98, 0.005, 0.001
MAX_TRIALS = 12


def fastest_first(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda r: (r["mode"]["fps"], r["mode"]["w"] * r["mode"]["h"]), reverse=True)


def next_mode(rows: list[dict[str, Any]], current: dict[str, Any]) -> dict[str, Any] | None:
    """The fastest passed mode with a lower data rate than the current one: each step takes load off the bus."""
    return next((r for r in fastest_first(rows) if r["bytes_s"] < current["bytes_s"]), None)


def judge(r: dict[str, Any], fps: float, lost_ok: float) -> dict[str, Any]:
    """What one camera did in one recording."""
    j = r.get("json") or {}
    st, wr = j.get("stream") or {}, j.get("writer") or {}
    counts = st.get("counts") or {}
    frames, rate = counts.get("frames") or 0, st.get("fps_buffer_ts") or 0
    lost = (counts.get("seq_missing") or 0) + (counts.get("error_flag") or 0)
    disk = bool(wr.get("frames_not_written") or wr.get("error"))
    err = worker_error(r)
    camera_ok = err is None and frames > 0 and rate >= RATE_OK * fps and lost <= lost_ok * frames
    return {"ok": camera_ok and not disk, "camera_ok": camera_ok, "disk_ok": not disk, "error": err, "fps": rate,
            "frames": frames, "lost": lost, "bad_markers": counts.get("bad_markers"), "late_gaps": counts.get("late_gaps"),
            "seconds": st.get("stream_seconds"), "bytes_s": st.get("bytes_per_s"), "stop_reason": st.get("stop_reason"),
            "timestamps": j.get("timestamps"), "granted": st.get("granted"), "cpu_pct_one_core": st.get("cpu_pct_one_core"), "writer": wr}


def record_all(ctx, picks: dict[str, dict], cams: dict[str, dict], controls: dict[str, dict], seconds: float,
               label: str) -> dict[str, dict]:
    # The camera with the largest USB reservation starts last: while it streams, the controller can refuse all others.
    jobs, keys = [], sorted(picks, key=lambda k: (picks[k].get("bandwidth") or {}).get("reserved_bytes_s") or 0)
    for i, key in enumerate(keys):
        cam, mode = cams[key], picks[key]["mode"]
        sets = exposure.sets_for(cam, controls[key], float(mode["fps"]))
        jobs.append({"delay_s": 0.5 * i, "timeout_s": seconds + 180, "argv": ctx.worker_cmd(
            "record", "--device", cam["node"], *mode_args(mode), "--seconds", seconds, "--timeout-ms", 10000,
            "--first-frame-timeout-ms", 10000, "--reserve-gb", ctx.args.soak_reserve_gb,
            "--out-dir", ctx.test_dir(TEST, label, ctx.slug(key)),
            "--raw-dir", ctx.raw_test_dir(TEST, label, ctx.slug(key)),
            *(["--meta-node", cam["meta_node"]] if cam.get("meta_node") else []),
            *(["--controls-before", sets] if sets else []))})
    return dict(zip(keys, ctx.camcmd_parallel(jobs)))


def clear_segments(ctx, label: str, keep: int = 0) -> None:
    """Delete the recorded files of this run (all but the last ``keep`` of each camera), so the next run has space."""
    for folder in ctx.raw_test_dir(TEST, label).iterdir():
        segments = sorted(folder.glob("seg_*.mjpeg"))
        for path in segments[:len(segments) - keep]:
            path.unlink()


class SystemLog(threading.Thread):
    """One line for each minute of the machine."""

    def __init__(self, path: Path, disk: Path, every_s: float = 60.0):
        super().__init__(daemon=True)
        self.path, self.disk, self.every_s, self.over = path, disk, every_s, threading.Event()

    @staticmethod
    def cpu_times() -> tuple[int, int]:
        v = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:9]]
        return sum(v), v[3] + v[4]

    @staticmethod
    def read(pattern: str) -> list[int]:
        out = []
        for name in glob.glob(pattern):
            try:
                out.append(int(Path(name).read_text()))
            except (OSError, ValueError):   # a sensor that is off
                continue
        return out

    def run(self) -> None:
        t0, before = time.monotonic(), self.cpu_times()
        while not self.over.wait(self.every_s):
            now = self.cpu_times()
            busy = 1 - (now[1] - before[1]) / max(1, now[0] - before[0])
            before = now
            mem = dict(x.split(":") for x in Path("/proc/meminfo").read_text().strip().split("\n"))
            freq = self.read("/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq")
            results.append_jsonl(self.path, {
                "t_s": round(time.monotonic() - t0), "cpu_pct": round(100 * busy, 1),
                "temp_c": max(self.read("/sys/class/thermal/thermal_zone*/temp"), default=0) / 1000,
                "cpu_mhz": round(sum(freq) / len(freq) / 1000) if freq else None,
                "mem_available_mb": int(mem["MemAvailable"].split()[0]) // 1024,
                "disk_free_gb": round(shutil.disk_usage(self.disk).free / 1e9, 1),
                "on_mains": max(self.read("/sys/class/power_supply/A*/online"), default=None)})


class StateLog(threading.Thread):
    """One line for each change of the screen, the lock and the graphics: they can disturb a recording."""

    def __init__(self, path: Path, every_s: float = 1.0):
        super().__init__(daemon=True)
        self.path, self.every_s, self.over, self.lock = path, every_s, threading.Event(), None

    @staticmethod
    def session() -> str | None:
        try:
            rows = json.loads(subprocess.run(["loginctl", "list-sessions", "--json=short"], capture_output=True,
                                             text=True, timeout=5).stdout)
            return next((r["session"] for r in rows if r.get("seat") and r.get("uid") == os.getuid()), None)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None

    def state(self, session: str | None, ask: bool) -> dict[str, str]:
        out = {}
        for pattern in ("/sys/class/drm/card*-*/dpms", "/sys/class/drm/card[0-9]/device/power/runtime_status",
                        "/sys/class/backlight/*/brightness"):
            for name in glob.glob(pattern):
                try:
                    out[name.removeprefix("/sys/class/")] = Path(name).read_text().strip()
                except OSError:
                    continue
        if ask and session:
            try:
                self.lock = subprocess.run(["loginctl", "show-session", session, "-p", "LockedHint", "--value"],
                                           capture_output=True, text=True, timeout=5).stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                self.lock = None
        out["locked"] = self.lock or "not known"
        return out

    def run(self) -> None:
        session, before, n = self.session(), {}, 0
        while True:
            now = self.state(session, n % 5 == 0)
            if now != before:
                results.append_jsonl(self.path, {**camclock.clocks(), **{k: v for k, v in now.items() if before.get(k) != v}})
            before, n = now, n + 1
            if self.over.wait(self.every_s):
                return


def minutes(path: Path) -> dict[str, Any]:
    """The worst and the first and last minutes of windows.jsonl: a drop over time shows here."""
    rows = [r for r in results.read_jsonl(path) if r.get("fps") and r["span_s"] > 30]
    if not rows:
        return {"n": 0}
    return {"n": len(rows), "fps_first": rows[0]["fps"], "fps_last": rows[-1]["fps"],
            "fps_min": min(r["fps"] for r in rows), "minutes_with_lost_frames": sum(r["seq_missing"] > 0 for r in rows),
            "max_gap_ms": max(r["max_gap_ms"] for r in rows), "max_backlog_mb": max(r["write_backlog_mb"] for r in rows)}


def sample_check(folder: Path) -> dict[str, Any]:
    checks = [jpegcheck.check_jpeg(p.read_bytes()) for p in sorted((folder / "samples").glob("*.jpg"))]
    return {k: v for k, v in jpegcheck.summarize_checks(checks).items() if k in ("n", "strict_ok_fraction", "lenient_ok_fraction")}


def pick_modes(ctx, cams, controls, rates, errors) -> tuple[dict[str, dict], list[dict]]:
    """Step 1. Returns the mode of each camera (a camera with no mode left is out) and the trials."""
    picks, trials = {k: fastest_first(rates[k])[0] for k in cams}, []
    while picks and len(trials) < MAX_TRIALS:
        label = f"trial_{len(trials) + 1:02d}"
        ctx.log(f"{label}: " + "; ".join(f"{cams[k]['name']} {r['text']}" for k, r in picks.items()))
        got = {k: judge(r, picks[k]["mode"]["fps"], TRIAL_LOST_OK) for k, r in
               record_all(ctx, picks, cams, controls, ctx.args.soak_trial_s, label).items()}
        clear_segments(ctx, label)
        trials.append({"modes": {k: r["text"] for k, r in picks.items()}, "cameras": got})
        if all(g["ok"] for g in got.values()):
            return picks, trials
        # shortcut: a refused camera steps down, not the one that takes the most of a shared link; each camera has its
        # own port in the laptop runs. Choose by link (common/topology_model.py) when cameras share a hub.
        down = [k for k, g in got.items() if not g["camera_ok"]] or [max(got, key=lambda k: got[k]["bytes_s"] or 0)]
        for k in down:
            slower = next_mode(rates[k], picks[k])
            if slower is None or k in ctx.dead:
                errors.append({"camera": k, "stage": label, "message": "no slower mode is left; the camera is out"})
                del picks[k]
            else:
                picks[k] = slower
    return {}, trials


def run(ctx) -> dict[str, Any]:
    res = ctx.new_result(TEST)
    errors: list[dict] = []
    rates = ctx.shared.get("rates") or {}
    out = {x.strip().lower() for x in ctx.args.soak_exclude.split(",") if x.strip()}
    cams, left_out = {}, {}
    for cam in ctx.cameras:
        skip = gate(ctx, cam, TEST)
        if f"{cam['vid']}:{cam['pid']}" in out:
            left_out[cam["key"]] = "excluded (--soak-exclude)"
        elif skip:
            left_out[cam["key"]] = skip["reason"]
        elif not rates.get(cam["key"]):
            left_out[cam["key"]] = "no mode passed L-RATE in this run"
        else:
            cams[cam["key"]] = cam
    meas: dict[str, Any] = {"left_out": left_out}

    def finish(verdict: dict[str, Any]) -> dict[str, Any]:
        results.finish_result(res, measurements=meas, verdicts={"SOAK": verdict}, errors=errors)
        return res

    if not cams:
        return finish(rating.untested("no camera to record (run --only RATE,SOAK)"))
    free = shutil.disk_usage(ctx.raw_dir).free
    want = ctx.args.soak_reserve_gb * 1e9 + 3 * (256 << 20) * len(cams)
    meas["disk_free_gb_at_start"] = round(free / 1e9, 1)
    if free < want:
        return finish(rating.untested(f"{free / 1e9:.0f} GB free, {want / 1e9:.0f} GB needed: free some space"))
    controls = {k: exposure.read(ctx, c) for k, c in cams.items()}
    try:
        picks, meas["trials"] = pick_modes(ctx, cams, controls, rates, errors)
        if not picks:
            return finish(rating.untested("no set of modes was good for all cameras"))
        seconds = ctx.args.soak_hours * 3600
        ctx.log(f"recording {ctx.args.soak_hours:g} h: " + "; ".join(f"{cams[k]['name']} {r['text']}" for k, r in picks.items()))
        system = SystemLog(ctx.test_dir(TEST) / "system.jsonl", ctx.raw_dir)
        system.start()
        state = StateLog(ctx.test_dir(TEST) / "state.jsonl")
        state.start()
        got = record_all(ctx, picks, cams, controls, seconds, "long")
        system.over.set()
        state.over.set()
    finally:
        meas["exposure_restore"] = {k: exposure.restore(ctx, c, controls[k]) for k, c in cams.items()}
    clear_segments(ctx, "long", keep=1)
    verdicts = {}
    meas["cameras"] = {}
    for k, r in got.items():
        g = judge(r, picks[k]["mode"]["fps"], SOAK_LOST_OK)
        g.update(name=cams[k]["name"], mode=picks[k]["text"], minutes=minutes(ctx.test_dir(TEST, "long", ctx.slug(k)) / "windows.jsonl"),
                 camera_clock=camclock.report(ctx.raw_test_dir(TEST, "long", ctx.slug(k)) / "timestamps.csv"),
                 samples=sample_check(ctx.raw_test_dir(TEST, "long", ctx.slug(k))))
        steady = (g["minutes"].get("fps_min") or 0) >= RATE_OK * picks[k]["mode"]["fps"]
        complete = (g["seconds"] or 0) >= 0.999 * seconds
        meas["cameras"][k] = g
        verdicts[k] = {"rating": "yes" if g["ok"] and steady and complete else "partial" if complete else "no", "criteria": [
            {"criterion": "recorded to the end", "met": complete, "detail": g["stop_reason"]},
            {"criterion": "every minute at the rate", "met": steady, "detail": g["minutes"].get("fps_min")},
            {"criterion": "at most 0.1 % lost, all written", "met": g["ok"], "detail": g["lost"]}], "evidence": None}
    return finish(combine(verdicts, "long recording"))

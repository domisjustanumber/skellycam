# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""L-CTRL-LIVE: do the controls of a streaming camera do what SkellyCam needs from them? The limits are SkellyCam's own
(specs/camera-requests.md 1.3, specs/unix-capture.md 4.3 and 4.7), as its Media Foundation source meets them on Windows.

One capture for each camera alone, then the same capture on all cameras at once. The camera starts as it is found, and
each set comes while it streams, as in the product:

0. the setting that lets the camera lower its rate in dim light: off, still in auto exposure;
1. exposure: manual, gain at its default, each step 2^v s for v = -12 .. -5 that the camera has;
2. gain: five values over the range, at 2^-7 s;
3. focus: three values with auto focus off, where the camera lists focus. A camera can list a focus that it does not
   have, take each value and read it back. Only the image tells: no change over the whole range = a focus that does
   nothing, which SkellyCam must not offer. The cameras of NO_FOCUS are known to have none, so they test this check;
4. burst: 20 quick exposure changes, 200 ms apart;
5. restore: focus, gain, exposure value, the auto exposure flag, and the setting of 0 last. A new process then reads the values.

After that, without a stream: the auto flag and the exposure in one call, in both orders; an exposure alone in auto; and
what the camera keeps after a close (at once, and after it slept). Last, a short stream: an exposure set before the stream
can read back well and not be in the image.

Opt-in: --only CTRL-LIVE. --live-fast takes the fastest mode of each camera in place of 720p30. There, an exposure can be
longer than a frame: its rate is reported and not judged (SkellyCam's search does not take such a value).
"""
from __future__ import annotations

import statistics
import time
from typing import Any

from common import imgmetrics, rating, results
import analysis
import apis
import scope
import v4l2
from suitectx import combine
from tutil import gate, mode_args, mode_text, worker_error

TEST = "L-CTRL-LIVE"
INFO = {"goal": "controls", "summary": "exposure, gain, focus, bursts and restore on a running stream, alone and all "
                                       "cameras at once, against SkellyCam's limits", "opens_cameras": True}
C = v4l2.CID
AE, EXP, GAIN = C["auto_exposure"], C["exposure_time_absolute"], C["gain"]
AF, FOCUS, DYN = C["focus_automatic_continuous"], C["focus_absolute"], C["exposure_dynamic_framerate"]
MANUAL = 1
STEPS = range(-12, -4)      # SkellyCam's exposure steps, log2 of seconds
RATE_OK = 0.97              # camera-requests.md 1.3: not more than 3 % below the rate of the mode
SETTLE_FRAMES = 10          # camera-requests.md 1.3: the search measures the 10th frame after a set
BURST = 20
BUFFERS = 16                # the worker reads no frame during a set: 4 sets take 44 ms, 4 buffers hold 33 ms at 120 fps
NO_FOCUS = {"32e4:5234", "1bcf:2d50"}   # Global Shutter and DECXIN AR0234: list focus, have a manual lens (their owner, 2026-12-21)
SELF_GAIN = {"046d:0843"}   # C930e: in auto exposure its gain reads the camera's own value (255), and manual starts at 0
FOCUS_SPREAD = 1.25         # sharpest / softest over the focus range of a lens that moves
FOCUS_LUMA = (40, 235)      # a darker or brighter image does not show the focus


def guarded(cam, argv: list) -> list:
    return [*argv, "--stop-on-stall"] if cam["is_kiyo"] else argv


def leave_alone(ctx, cam, r: dict[str, Any]) -> None:
    """If the Kiyo Pro stops, nothing opens, probes or resets it (the user): here the first failure is enough."""
    j = r.get("json") if isinstance(r.get("json"), dict) else None
    err = (j or {}).get("error")
    if not cam["is_kiyo"] or cam["key"] in ctx.dead or (err or {}).get("errno_name") == "ENOSPC":
        return
    if r.get("timed_out") or err or (j is None and not r.get("spawn_error")):
        ctx.dead[cam["key"]] = {"key": cam["key"], "since_test": TEST, "utc": results.utc_now_iso(),
                                "failures": [{"error": err, "timed_out": r.get("timed_out")}]}
        ctx.log(f"{cam['name']}: a command failed ({(err or {}).get('message')}); no later command reaches it")


def ask(ctx, cam, argv: list, timeout_s: float) -> dict[str, Any]:
    r = ctx.camcmd(guarded(cam, argv), timeout_s=timeout_s)
    leave_alone(ctx, cam, r)
    return r


def native(v: int, c: dict[str, Any]) -> int:
    """unix-capture.md A-18: 100 us units, in the range and on the step grid."""
    step = max(1, int(c.get("step") or 1))
    x = min(max(int(2.0 ** v * 10000 + 0.5), c["min"]), c["max"])
    return c["min"] + (x - c["min"]) // step * step


def spread(c: dict[str, Any], n: int) -> list[int]:
    step = max(1, int(c.get("step") or 1))
    return sorted({c["min"] + round(i * (c["max"] - c["min"]) / (n - 1) / step) * step for i in range(n)})


def pick_mode(ctx, cam) -> dict[str, Any] | None:
    pk = scope.picks(ctx, cam)
    if ctx.args.live_fast and pk["modes"]:
        return max(pk["modes"], key=lambda m: (m["fps"], m["w"] * m["h"]))
    return pk["ctrl_mode"]


def script(walk: dict[int, dict], fps: float = 30.0) -> list[dict[str, Any]]:
    """[{at_ms, part, value, sets}] for one camera."""
    fits = max(v for v in STEPS if 2.0 ** v <= 1 / fps)      # the longest exposure that fits in a frame
    out: list[dict[str, Any]] = []
    t = 2000                                  # the first two seconds show the camera as it was found

    def add(part: str, value: Any, sets: list[tuple[int, int]], hold_ms: int) -> None:
        nonlocal t
        out.append({"at_ms": t, "part": part, "value": value, "sets": sets})
        t += hold_ms

    ex, gain, focus = walk.get(EXP), walk.get(GAIN), walk.get(FOCUS)
    if DYN in walk:         # SkellyCam never lets a camera lower its rate in dim light (the user, 2026-12-21)
        add("constant_rate", 0, [(DYN, 0)], 1500)
    if ex and AE in walk:
        values = sorted({native(v, ex) for v in STEPS})
        for i, x in enumerate(values):
            add("exposure", x, ([(AE, MANUAL)] + ([(GAIN, gain["default"])] if gain else []) if i == 0 else []) + [(EXP, x)], 1500)
        mid = native(min(-7, fits), ex)
        add("mid", mid, [(EXP, mid)], 1000)
    if gain and gain["max"] > gain["min"]:
        for x in spread(gain, 5):
            add("gain", x, [(GAIN, x)], 1200)
        add("mid", gain["default"], [(GAIN, gain["default"])], 1000)
    if focus and focus["max"] > focus["min"]:
        if ex and AE in walk:
            add("light", None, [(EXP, native(-5, ex))], 1000)
        for i, x in enumerate(spread(focus, 3)):
            add("focus", x, ([(AF, 0)] if i == 0 and AF in walk else []) + [(FOCUS, x)], 2000)
    if ex and AE in walk:
        low, high = native(min(-6, fits) - 3, ex), native(min(-6, fits), ex)
        for i in range(BURST):
            add("burst", (low, high)[i % 2], [(EXP, (low, high)[i % 2])], 200)
        t += 800
    back = [(i, walk[i]["value"]) for i in (FOCUS, AF, GAIN, EXP, AE, DYN) if i in walk and walk[i].get("value") is not None]
    add("restore", None, back, 3000)
    return out


def start_check(ctx, cam, mode, walk) -> tuple[dict[str, Any], dict[str, Any]]:
    """Is an exposure that was set before the stream in the image, or only in the read-back? The same value is written
    again while the camera streams: the brightness must not change. (DECXIN 2cd1: it does.)"""
    value = native(-9, walk[EXP])
    steps = [{"at_ms": 1500, "part": "again", "value": value, "sets": [(EXP, value)]}]
    cmd = capture_cmd(ctx, cam, mode, steps, "start", 3.0) + ["--controls-before", f"{AE:#010x}={MANUAL},{EXP:#010x}={value}"]
    got = read_capture(ctx, cam, mode, steps, ask(ctx, cam, cmd, timeout_s=40), "start")
    y = [got["luma_found"], got["steps"][0]["luma"]]
    return {"exposure": value, "luma_before_the_stream": y[0], "luma_set_again": y[1], "error": got["error"]}, {
        "criterion": "an exposure set before the stream is in the image (10 %)",
        "met": None if None in y or max(y) < 5 else abs(y[0] - y[1]) <= max(3, 0.1 * max(y)), "detail": y}


def focus_again(ctx, cam, mode, walk, run: dict[str, Any]) -> None:
    """The image of the focus steps was too dark or too bright: repeat them at the exposure of the ladder nearest to 127.5."""
    ladder = [s for s in run["steps"] if s["part"] == "exposure" and s["luma"] is not None]
    if focus_works(run) is not None or not ladder or not any(s["part"] == "focus" for s in run["steps"]):
        return
    light = min(ladder, key=lambda s: abs(s["luma"] - 127.5))["value"]
    first = [(AE, MANUAL)] + ([(GAIN, walk[GAIN]["default"])] if GAIN in walk else []) + [(EXP, light)] + ([(AF, 0)] if AF in walk else [])
    steps = [{"at_ms": 1000 + 2000 * i, "part": "focus", "value": x, "sets": (first if i == 0 else []) + [(FOCUS, x)]}
             for i, x in enumerate(spread(walk[FOCUS], 3))]
    got = read_capture(ctx, cam, mode, steps, ask(ctx, cam, capture_cmd(ctx, cam, mode, steps, "focus"), timeout_s=50), "focus")
    if got["error"] is None:
        run["steps"] = [s for s in run["steps"] if s["part"] != "focus" and s["part"] != "restore"] + got["steps"] + run["steps"][-1:]


def capture_cmd(ctx, cam, mode, steps, label, seconds: float | None = None) -> list[str]:
    text = ";".join(f"{s['at_ms']}:" + ",".join(f"{i:#010x}={v}" for i, v in s["sets"]) for s in steps)
    return ctx.worker_cmd("capture", "--device", cam["node"], *mode_args(mode), "--seconds",
                          seconds or (steps[-1]["at_ms"] + 3000) / 1000, "--save", "all", "--schedule", text,
                          "--buffers", BUFFERS,
                          "--timeout-ms", 5000, "--first-frame-timeout-ms", 10000,
                          "--out-dir", ctx.test_dir(TEST, label, ctx.slug(cam)),
                          "--raw-dir", ctx.raw_test_dir(TEST, label, ctx.slug(cam)))


def settle_frames(before: float, luma: list[float]) -> int | None:
    """Frames from the set to the first one that shows most of the change; None: the change is too small to see.
    The last 12 frames give a range and not one value: at a short exposure, the lamps flicker in the image."""
    low, high = min(luma[-12:]), max(luma[-12:])
    if low - 5 < before < high + 5:
        return None
    near = max(2.0, 0.15 * abs(statistics.median(luma[-8:]) - before))
    return next(i for i, x in enumerate(luma) if low - near <= x <= high + near)


def rate(t: list[int]) -> float | None:
    """Rate after the frames in which the change settles, as SkellyCam measures it (camera-requests.md 1.3)."""
    t = t[SETTLE_FRAMES:]
    return round((len(t) - 1) / ((t[-1] - t[0]) / 1e9), 2) if len(t) > 10 else None


def read_capture(ctx, cam, mode, steps, r, label) -> dict[str, Any]:
    od, rd = ctx.test_dir(TEST, label, ctx.slug(cam)), ctx.raw_test_dir(TEST, label, ctx.slug(cam))
    rows = analysis.read_rows(od / "frames.jsonl")
    st = (r.get("json") or {}).get("stream") or {}
    counts, events = st.get("counts") or {}, {e["step"]: e for e in st.get("schedule_events") or []}
    luma: list[float | None] = []
    for _, data in analysis.iter_frames(rows, rd / "frames.mjpeg"):
        try:
            luma.append(imgmetrics.luma_mean(data, (0.2, 0.2, 0.8, 0.8)))
        except Exception:       # a damaged frame: it is in the counts
            luma.append(None)
    by_step: dict[int, list[int]] = {}
    for i, row in enumerate(rows):
        by_step.setdefault(int(row["step"]), []).append(i)
    found = [x for i in by_step.get(0, [])[-10:] if (x := luma[i]) is not None]
    out = {"error": worker_error(r), "frames": len(rows), "missing": counts.get("seq_missing"),
           "damaged": counts.get("error_flag"), "luma_found": round(statistics.mean(found), 1) if found else None, "steps": []}
    before = out["luma_found"]
    for n, s in enumerate(steps, 1):
        ev, idx = events.get(n) or {}, by_step.get(n, [])
        y = [x for i in idx if (x := luma[i]) is not None]
        sets = ev.get("sets") or []
        t = [rows[i]["host_ns"] for i in idx]
        row = {"part": s["part"], "value": s["value"], "set_ms": round(sum(x.get("set_ms") or 0 for x in sets), 1) if sets else None,
               "ok": len(sets) == len(s["sets"]) and all(x["errno"] is None and x["readback"] == x["value"] for x in sets),
               "failed": [x for x in sets if x["errno"] or x["readback"] != x["value"]],
               "fps": rate(t), "fps_with_change": round((len(t) - 1) / ((t[-1] - t[0]) / 1e9), 2) if len(t) > 20 else None,
               "luma": round(statistics.median(y[-8:]), 1) if y else None}
        if s["part"] in ("exposure", "gain") and y and before is not None:
            row["settle_frames"] = settle_frames(before, y)
        if s["part"] == "focus" and idx:
            sharp = [imgmetrics.sharpness(d, (0.2, 0.2, 0.8, 0.8)) for _, d in
                     analysis.iter_frames([rows[i] for i in idx[-5:]], rd / "frames.mjpeg")]
            row["sharpness"] = round(statistics.mean(sharp), 5)
        before = row["luma"] if row["luma"] is not None else before
        out["steps"].append(row)
    apis.prune_raw(rd, od / "frames.jsonl")
    return out


def focus_works(run: dict[str, Any]) -> bool | None:
    """Does the listed focus move the lens? None: not listed, or not measured."""
    rows = [s for s in run["steps"] if s["part"] == "focus"]
    y = [s.get("sharpness") for s in rows]
    lit = all(FOCUS_LUMA[0] <= (s["luma"] or 0) <= FOCUS_LUMA[1] for s in rows)
    return None if len(y) < 2 or None in y or not lit else max(y) > FOCUS_SPREAD * max(min(y), 1e-9)


def judge(run: dict[str, Any], fps: float, model: str = "") -> list[dict[str, Any]]:
    def part(name):
        return [s for s in run["steps"] if s["part"] == name]

    def rises(rows):
        y = [r["luma"] for r in rows]
        return None if len(y) < 2 or None in y else all(b >= a - 2 for a, b in zip(y, y[1:])) and y[-1] > y[0] + 10

    crit = [{"criterion": "the capture ran to the end", "met": run["error"] is None and bool(run["steps"]), "detail": run["error"]},
            {"criterion": "each set was taken and read back", "met": all(s["ok"] for s in run["steps"]),
             "detail": [s for s in run["steps"] if not s["ok"]][:4]},
            {"criterion": "no frame lost or damaged", "met": run["missing"] == 0 and run["damaged"] == 0,
             "detail": f"{run['missing']} missing, {run['damaged']} damaged of {run['frames']}"}]
    if rows := part("constant_rate"):
        crit.append({"criterion": "auto exposure with the slow-down in dim light off: the camera keeps its rate",
                     "met": None if rows[0]["fps"] is None else rows[0]["fps"] >= RATE_OK * fps, "detail": rows[0]["fps"]})
    for name in ("exposure", "gain"):
        if rows := part(name):
            late = [r["settle_frames"] for r in rows if r.get("settle_frames") is not None]
            crit += [{"criterion": f"{name}: the image gets brighter with each step", "met": rises(rows), "detail": [r["luma"] for r in rows]},
                     {"criterion": f"{name}: the camera keeps its rate (each exposure that fits in a frame)",
                      "met": all((r["fps"] or 0) >= RATE_OK * fps for r in rows if name == "gain" or (r.get("value") or 0) <= 10000 / fps),
                      "detail": [(r.get("value"), r["fps"]) for r in rows]},
                     {"criterion": f"{name}: the change shows within {SETTLE_FRAMES} frames",
                      "met": max(late) < SETTLE_FRAMES if late else None, "detail": late}]
    # the "mid" steps: the exposure of the ladder's 2^-7 step and the gain found, set again after other values
    same = [r["luma"] for r in run["steps"] if r["part"] == "mid"]
    same += [r["luma"] for r in part("exposure") if r.get("value") == next((m["value"] for m in part("mid")), -1)]
    if len(same) > 1:
        crit.append({"criterion": "the same values give the same brightness again (10 %)",
                     "met": None if None in same else max(same) - min(same) <= max(3, 0.1 * max(same)), "detail": same})
    if rows := part("focus"):
        works, y = focus_works(run), [r.get("sharpness") for r in rows]
        crit.append({"criterion": "focus: listed, and the image shows that it does nothing (the camera has no focus)",
                     "met": None if works is None else not works, "detail": y} if model in NO_FOCUS else
                    {"criterion": "focus: the listed control moves the lens", "met": works, "detail": y})
    end = run["steps"][-1]["luma"] if run["steps"] else None
    found = run["luma_found"]
    crit.append({"criterion": "restore: the image is as found (20 %)",
                 "met": None if end is None or found is None else abs(end - found) <= max(5, 0.2 * found), "detail": [found, end]})
    return crit


def read_values(ctx, cam) -> dict[int, dict[str, Any]]:
    r = ask(ctx, cam, ctx.worker_cmd("controls", "--device", cam["node"], "--no-menus", "--total-timeout-s", 50), timeout_s=60)
    return {c["id"]: c for c in (r.get("json") or {}).get("controls") or [] if c.get("id")}


def put(ctx, cam, pairs: list[tuple[int, int]], together: bool = False) -> list[dict[str, Any]]:
    r = ask(ctx, cam, ctx.worker_cmd("controls", "--device", cam["node"], "--no-walk", "--total-timeout-s", 30, "--set",
                                  ",".join(f"{i:#010x}={v}" for i, v in pairs), *(["--together"] if together else [])), timeout_s=40)
    return (r.get("json") or {}).get("sets") or []


def without_stream(ctx, cam, walk) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """One call for flag and value; a value in auto; what stays after a close."""
    auto = walk[AE]["value"]
    if auto == MANUAL:
        auto = walk[AE]["default"]
    a, b = native(-8, walk[EXP]), native(-6, walk[EXP])
    good = lambda sets: bool(sets) and all(s["errno"] is None and s["readback"] == s["value"] for s in sets)  # noqa: E731
    out: dict[str, Any] = {}
    put(ctx, cam, [(AE, auto)])
    out["flag_then_value_in_one_call"] = put(ctx, cam, [(AE, MANUAL), (EXP, a)], together=True)
    put(ctx, cam, [(AE, auto)] + ([(DYN, 0)] if DYN in walk else []))
    out["value_then_flag_in_one_call"] = put(ctx, cam, [(EXP, b), (AE, MANUAL)], together=True)
    kept_at_once = read_values(ctx, cam)
    time.sleep(4)               # longer than the autosuspend delay of 2 s
    kept_after_sleep = read_values(ctx, cam)
    out["kept"] = {name: {"auto_exposure": w.get(AE, {}).get("value"), "exposure": w.get(EXP, {}).get("value"),
                          **({"dynamic_framerate": w.get(DYN, {}).get("value")} if DYN in walk else {})}
                   for name, w in (("at_once", kept_at_once), ("after_sleep", kept_after_sleep))}
    put(ctx, cam, [(AE, auto)])
    alone = put(ctx, cam, [(EXP, a)])
    out["value_alone_in_auto"] = alone
    want = {"auto_exposure": MANUAL, "exposure": b, **({"dynamic_framerate": 0} if DYN in walk else {})}
    return out, [
        {"criterion": "flag and value in one call, both orders", "met": good(out["flag_then_value_in_one_call"])
            and good(out["value_then_flag_in_one_call"]), "detail": None},
        {"criterion": "the camera keeps its settings after a close and a sleep", "met": all(v == want for v in out["kept"].values()),
         "detail": out["kept"]},
        {"criterion": "a value alone in auto is refused, not ignored", "met": bool(alone) and alone[0]["errno"] == "EACCES",
         "detail": alone[0]["errno"] if alone else None}]


def run(ctx) -> dict[str, Any]:
    res = ctx.new_result(TEST)
    per_cam: dict[str, Any] = {}
    crits: dict[str, list] = {}
    errors: list[dict] = []
    ready = []
    for cam in sorted(ctx.cameras, key=lambda c: c["is_kiyo"]):
        key = cam["key"]
        mode = pick_mode(ctx, cam)
        skip = gate(ctx, cam, TEST) or (None if mode else {"skipped": True, "reason": "no MJPEG mode in scope"})
        walk = {} if skip else read_values(ctx, cam)
        if not skip and not (AE in walk and EXP in walk):
            skip = {"skipped": True, "reason": "no exposure control"}
        if skip:
            per_cam[key] = skip
            continue
        steps = script(walk, float(mode["fps"]))
        ctx.log(f"{cam['name']} {mode_text(mode)}: {len(steps)} steps, {steps[-1]['at_ms'] / 1000 + 3:.0f} s")
        try:
            r = ask(ctx, cam, capture_cmd(ctx, cam, mode, steps, "alone"), timeout_s=steps[-1]["at_ms"] / 1000 + 45)
            alone = read_capture(ctx, cam, mode, steps, r, "alone")
            if key in ctx.dead:
                per_cam[key] = {"name": cam["name"], "mode": mode_text(mode), "alone": alone, "left_alone": ctx.dead[key]}
                crits[key] = judge(alone, float(mode["fps"]), f"{cam['vid']}:{cam['pid']}")
                continue
            left = read_values(ctx, cam)
            focus_again(ctx, cam, mode, walk, alone)
            ids = [i for i, _ in steps[-1]["sets"] if not (i in (EXP, FOCUS) and walk.get(AE if i == EXP else AF, {}).get("value") not in (0, MANUAL))]
            if walk.get(AE, {}).get("value") != MANUAL and f"{cam['vid']}:{cam['pid']}" in SELF_GAIN:
                ids = [i for i in ids if i != GAIN]
            differ = {f"{i:#010x}": [walk[i]["value"], left.get(i, {}).get("value")] for i in ids if left.get(i, {}).get("value") != walk[i]["value"]}
            model = f"{cam['vid']}:{cam['pid']}"
            crits[key] = judge(alone, float(mode["fps"]), model) + [
                {"criterion": "restore: a new process reads the values as found", "met": not differ, "detail": differ}]
            still, more = without_stream(ctx, cam, walk)
            still["start"], first = start_check(ctx, cam, mode, walk)
            crits[key] += [*more, first]
            per_cam[key] = {"name": cam["name"], "mode": mode_text(mode), "found": {f"{i:#010x}": walk[i]["value"] for i in (AE, EXP, GAIN, AF, FOCUS, DYN) if i in walk},
                            "focus_works": focus_works(alone), "alone": alone, "without_stream": still}
            if key not in ctx.dead:
                ready.append((cam, mode, steps))
        finally:
            back = put(ctx, cam, steps[-1]["sets"])
            for s in back:
                if s["errno"] and s["errno"] != "EACCES":
                    errors.append({"camera": key, "stage": "restore", "detail": s})
    if len(ready) > 1:
        ctx.log(f"all {len(ready)} cameras at once")
        # The camera that reserves the most USB bandwidth starts last and stops first: while it streams, the controller can
        # refuse to give back the bandwidth of the others (L-SOAK).
        ready.sort(key=lambda x: (str(x[0]["speed"]).startswith("SS"), float(x[1]["fps"])))
        end = max(s[-1]["at_ms"] for _, _, s in ready) / 1000 + 3 + 0.5 * len(ready)
        jobs = [{"argv": guarded(c, capture_cmd(ctx, c, m, s, "together", end + 0.5 * (len(ready) - 2 * i))), "timeout_s": end + 90,
                 "delay_s": 0.5 * i} for i, (c, m, s) in enumerate(ready)]
        for (cam, mode, steps), r in zip(ready, ctx.camcmd_parallel(jobs)):
            leave_alone(ctx, cam, r)
            got = read_capture(ctx, cam, mode, steps, r, "together")
            per_cam[cam["key"]]["together"] = got
            crits[cam["key"]] += [{**c, "criterion": f"all at once: {c['criterion']}"} 
                                  for c in judge(got, float(mode["fps"]), f"{cam['vid']}:{cam['pid']}")]
            put(ctx, cam, steps[-1]["sets"])
    verdicts = {}
    for key, cam in per_cam.items():
        c = crits.get(key)
        verdicts[key] = rating.untested(cam["reason"]) if not c else {
            "rating": "yes" if all(x["met"] is not False for x in c) else "partial", "criteria": c, "evidence": None}
    results.finish_result(res, measurements={"cameras": per_cam}, errors=errors,
                          verdicts={"CTRL-LIVE": combine(verdicts, "controls") if verdicts else rating.untested("no camera")})
    return res

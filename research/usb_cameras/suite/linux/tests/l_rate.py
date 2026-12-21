# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""L-RATE: how fast each camera really runs in every MJPEG mode, alone, and how much USB bandwidth it reserves
compared with what it uses. Manual exposure, so the light of the room does not set the rate.

Reserved: the alternate setting that uvcvideo picked for the camera's request (sysfs), in bytes per second. Needed: the
largest frame times the rate, plus 5 % for headers. That is a lower limit: a camera that sends a frame faster than in
one frame time needs more. A dark or flat scene gives small frames, so use a lit scene with texture.

L-SOAK takes the modes that pass here. Opt-in: --only RATE (or RATE,SOAK), with --max-height 0 for modes above 720 lines.
"""
from __future__ import annotations

from typing import Any

from common import rating, results
import analysis
import apis
import exposure
import scope
from suitectx import combine
from tutil import gate, mode_text

TEST = "L-RATE"
INFO = {"goal": "performance", "summary": "real rate of every MJPEG mode alone; reserved against needed USB bandwidth",
        "opens_cameras": True}
RATE_OK = 0.98        # of the advertised rate
LOST_OK = 0.005       # lost or damaged frames
MAX_FAILURES = 3      # failed captures in a row that end a camera's sweep


def modes_of(ctx, cam: dict[str, Any]) -> list[dict[str, Any]]:
    return scope.filter_modes(ctx.shared.get("v4l2_modes", {}).get(cam["key"]) or cam["modes"]["all_mjpeg"], ctx.args)


def plan(ctx) -> dict[str, Any]:
    n = sum(len(modes_of(ctx, c)) for c in ctx.cameras)
    return {"child_runs": n, "est_seconds": round(n * (ctx.args.rate_seconds + 3)), "steps": [f"{n} modes"]}


def alt_rates(cam: dict[str, Any]) -> dict[int, int]:
    """{alternate setting: bytes per second it reserves} of the camera's video interface."""
    out = {}
    per_s = 1000 if cam.get("speed") in ("FS", "LS") else 8000
    for s in ((cam.get("descriptors") or {}).get("streams") or [])[:1]:
        for a in s.get("alt_table") or []:
            size = a.get("bytes_per_interval") or (a.get("max_packet") or 0) * (a.get("mult") or 1)
            out[a["alt"]] = int(size * per_s / 2 ** (max(1, a.get("bInterval") or 1) - 1))
    return out


def bandwidth(cam: dict[str, Any], alt: int | None, max_frame: int, fps: float) -> dict[str, Any]:
    rates = alt_rates(cam)
    needed = int(max_frame * fps * 1.05)
    reserved = rates.get(alt) if alt else None
    fits = sorted((r, a) for a, r in rates.items() if r >= needed)
    return {"alt": alt, "reserved_bytes_s": reserved, "needed_bytes_s": needed,
            "reserved_over_needed": round(reserved / needed, 2) if reserved and needed else None,
            "smallest_alt_that_fits": fits[0][1] if fits else None,
            "note": None if rates else "bulk transfer: the camera reserves nothing"}


def measure(ctx, cam: dict[str, Any], mode: dict[str, Any], controls: dict) -> dict[str, Any]:
    slug = mode_text(mode).replace(" ", "_").replace("@", "_")
    od, rd = ctx.test_dir(TEST, ctx.slug(cam), slug), ctx.raw_test_dir(TEST, ctx.slug(cam), slug)
    sets = exposure.sets_for(cam, controls, float(mode["fps"]))
    r = apis.capture(ctx, "v4l2", cam, mode, ctx.args.rate_seconds, od, rd, save="first:30",
                     extra=["--controls-before", sets] if sets else None)
    rows = analysis.read_rows(od / "frames.jsonl")
    apis.prune_raw(rd, od / "frames.jsonl")
    (od / "frames.jsonl").unlink(missing_ok=True)   # up to 2000 lines for each mode; the figures below stay
    counts, check = r.get("counts") or {}, r.get("check") or {}
    frames, fps = r.get("frames") or 0, r.get("fps_buffer_ts") or r.get("fps_host") or 0
    sizes = [x["bytes"] for x in rows]
    lost = (counts.get("seq_missing") or 0) + (counts.get("error_flag") or 0)
    ok = bool(r.get("ok") and r.get("size_ok") is not False and fps >= RATE_OK * mode["fps"]
              and lost <= LOST_OK * frames and check.get("lenient_ok_fraction") in (None, 1.0))
    return {"mode": mode, "text": mode_text(mode), "ok": ok, "error": r.get("error"),
            "classification": apis.classify(r.get("error")), "frames": frames, "fps": fps, "lost": lost,
            "bytes_s": int(sum(sizes) / len(sizes) * fps) if sizes else None, "max_frame_bytes": max(sizes, default=0),
            "strict_ok_fraction": check.get("strict_ok_fraction"), "first_frame_ms": r.get("first_frame_ms"),
            "cpu_pct_one_core": r.get("cpu_pct_one_core"),
            "bandwidth": bandwidth(cam, r.get("granted_alt"), max(sizes, default=0), fps) if sizes else None}


def run(ctx) -> dict[str, Any]:
    res = ctx.new_result(TEST)
    per_cam, verdicts, errors = {}, {}, []
    passed: dict[str, list] = ctx.shared.setdefault("rates", {})
    for cam in sorted(ctx.cameras, key=lambda c: c["is_kiyo"]):    # the Kiyo Pro last: a wedge costs the least there
        key = cam["key"]
        skip = gate(ctx, cam, TEST)
        modes = [] if skip else modes_of(ctx, cam)
        if not modes:
            per_cam[key] = skip or {"skipped": True, "reason": "no MJPEG mode in scope"}
            verdicts[key] = rating.untested(per_cam[key]["reason"])
            continue
        controls = exposure.read(ctx, cam)
        rows, failures = [], 0
        for mode in modes:
            ctx.log(f"{cam['name']} {mode_text(mode)}")
            row = measure(ctx, cam, mode, controls)
            rows.append(row)
            failures = 0 if row["frames"] else failures + 1
            if failures == MAX_FAILURES:
                errors.append({"camera": key, "stage": "mode sweep", "message": f"stopped after {failures} modes with no frame"})
                break
        per_cam[key] = {"name": cam["name"], "speed": cam["speed"], "modes": rows,
                        "exposure_restore": exposure.restore(ctx, cam, controls)}
        passed[key] = [r for r in rows if r["ok"]]
        n = len(passed[key])
        verdicts[key] = {"rating": "yes" if n == len(modes) else "partial" if n else "no", "criteria": [
            {"criterion": "each mode runs at its rate", "met": n == len(modes), "detail": f"{n} of {len(modes)} modes"}],
            "evidence": None}
    results.finish_result(res, measurements={"cameras": per_cam, "seconds_per_mode": ctx.args.rate_seconds},
                          verdicts={"RATE": combine(verdicts, "rate") if verdicts else rating.untested("no camera")},
                          errors=errors)
    return res

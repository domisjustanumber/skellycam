# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""Short manual exposure for the rate tests: auto exposure lowers the rate of most webcams in normal room light.
Reads the camera's own settings first and puts them back afterwards."""
from __future__ import annotations

from typing import Any

from tutil import worker_error

AUTO_EXPOSURE, EXPOSURE, DYNAMIC_RATE = 0x009A0901, 0x009A0902, 0x009A0903   # videodev2.h ids; exposure in 100 us
MANUAL, AUTO = 1, 3
# Keeps 200 fps in auto exposure (long_trial_3). Its manual image is almost black in room light: small JPEGs, a weak test.
KEEPS_RATE_IN_AUTO = {"32e4:5234"}


def read(ctx, cam: dict[str, Any]) -> dict[int, dict[str, Any]]:
    """{control id: record} of the three exposure controls that the camera has."""
    r = ctx.camcmd(ctx.worker_cmd("controls", "--device", cam["node"], "--no-menus", "--ids",
                                  ",".join(hex(i) for i in (AUTO_EXPOSURE, EXPOSURE, DYNAMIC_RATE))), timeout_s=130)
    return {c["id"]: c for c in (r.get("json") or {}).get("controls") or [] if c.get("id")}


def sets_for(cam: dict[str, Any], controls: dict[int, dict[str, Any]], fps: float) -> str:
    """'id=value,...' for a manual exposure of at most 80 % of the frame time (at most 7.8 ms, the -7 of SkellyCam).
    Auto exposure for a camera that keeps its rate in it."""
    out = []
    if DYNAMIC_RATE in controls:
        out.append((DYNAMIC_RATE, 0))
    if f"{cam['vid']}:{cam['pid']}" in KEEPS_RATE_IN_AUTO and AUTO_EXPOSURE in controls:
        out.append((AUTO_EXPOSURE, AUTO))
    elif AUTO_EXPOSURE in controls and EXPOSURE in controls:
        c = controls[EXPOSURE]
        step, low = max(1, int(c.get("step") or 1)), int(c["min"])
        value = max(low, min(int(c["max"]), 78, int(8000 / fps)))
        out += [(AUTO_EXPOSURE, MANUAL), (EXPOSURE, low + (value - low) // step * step)]
    return ",".join(f"{i:#010x}={v}" for i, v in out)


def restore(ctx, cam: dict[str, Any], controls: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    """Put the settings back: the exposure value first (the camera takes it only in manual mode), the auto mode last."""
    values = [(i, c["value"] if c.get("value") is not None else c.get("default"))
              for i in (EXPOSURE, DYNAMIC_RATE, AUTO_EXPOSURE) if (c := controls.get(i))]
    text = ",".join(f"{i:#010x}={v}" for i, v in values if v is not None)
    if not text:
        return None
    r = ctx.camcmd(ctx.worker_cmd("controls", "--device", cam["node"], "--no-walk", "--set", text), timeout_s=60)
    sets = (r.get("json") or {}).get("sets") or []
    return {"wanted": text, "error": worker_error(r), "failed": [s for s in sets if s.get("errno")]}

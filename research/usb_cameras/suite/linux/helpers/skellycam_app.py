# script-purpose: local-study (SkellyCam itself on the Ubuntu laptop: a short baseline beside the direct V4L2 tests)
"""Start the SkellyCam server, open the connected cameras at 720p30, record for a minute, and write the figures.

    uv run python research/usb_cameras/suite/linux/helpers/skellycam_app.py RESULT.json [--seconds 60]

SkellyCam on Linux reads the cameras through OpenCV and leaves the exposure in auto (specs/unix-capture.md). The take
goes to a temporary folder, which this script deletes.
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import psutil

URL = "http://localhost:53117"      # skellycam/api/server_constants.py
SIZE, RATE = (1280, 720), 30.0


def take_figures(path: Path) -> dict | None:
    """Frames, rate and lost frames of one camera, from the timestamps CSV of the take."""
    lines = path.read_text(encoding="utf-8").splitlines()
    head = dict(x[2:].split("=", 1) for x in lines if x.startswith("# ") and "=" in x)
    if "camera_label" not in head:
        return None
    rows = [x.split(",") for x in lines if not x.startswith("#")][1:]
    numbers, times = [int(r[1]) for r in rows if r[1]], [int(r[2]) for r in rows if r[2]]
    if len(times) < 2:
        return {"camera": head["camera_label"], "rows": len(rows)}
    return {"camera": head["camera_label"], "rows": len(rows), "lost": numbers[-1] - numbers[0] + 1 - len(numbers),
            "fps": round((len(times) - 1) / (times[-1] - times[0]) * 1e9, 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--seconds", type=float, default=60)
    a = ap.parse_args()
    result = {"test": "skellycam_app", "seconds": a.seconds, "mode": f"{SIZE[0]}x{SIZE[1]}@{RATE:g}"}
    http = httpx.Client(base_url=URL, timeout=120)
    try:
        http.get("/health")
        sys.exit("Port 53117 answers: SkellyCam or FreeMoCap runs already. Close it first.")
    except httpx.ConnectError:
        pass
    server = subprocess.Popen([sys.executable, "-m", "skellycam"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                http.get("/health").raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(1)
        else:
            raise RuntimeError("the server did not start in 60 s")
        found = [c for c in http.post("/skellycam/camera/detect").raise_for_status().json()["cameras"] if not c.get("virtual")]
        result["detected"] = [{k: c.get(k) for k in ("name", "vendor_id", "product_id", "usb_link")} for c in found]
        configs = {c["camera_id"]: {
            "camera_id": c["camera_id"], "camera_index": c["index"], "camera_name": c["name"], "framerate": RATE,
            "resolution": {"width": SIZE[0], "height": SIZE[1]}, "exposure_mode": "AUTO"} for c in found}
        start = time.monotonic()
        # "unchecked": certify opens no camera on Linux, so no camera is checked here
        answer = http.post("/skellycam/camera/group/apply", json={
            "camera_configs": configs, "unchecked": "not-now", "not_now_models": [
                {"device": f"{c['vendor_id']:04x}:{c['product_id']:04x}"} for c in found if c.get("vendor_id")]})
        result["apply"] = {"status": answer.status_code, "s": round(time.monotonic() - start, 1),
                           "failures": answer.json().get("camera_failures") if answer.is_success else answer.text[:1500]}
        answer.raise_for_status()
        time.sleep(5)
        with tempfile.TemporaryDirectory(prefix="skellycam_app_") as folder:
            http.post("/skellycam/camera/group/all/record/start",
                      json={"recording_name": "take", "recording_directory": folder}).raise_for_status()
            psutil.cpu_percent()
            time.sleep(a.seconds)
            result["cpu_percent"] = psutil.cpu_percent()
            stopped = http.post("/skellycam/camera/group/all/record/stop").raise_for_status().json()
            result["take"] = [{k: s.get(k) for k in ("number_of_cameras", "number_of_frames", "total_duration_sec",
                                                     "mean_framerate", "mean_inter_camera_sync_ms")} for s in stopped]
            result["files"] = [x for f in sorted(Path(folder).rglob("*.csv")) if (x := take_figures(f))]
            result["take_mb"] = round(sum(f.stat().st_size for f in Path(folder).rglob("*") if f.is_file()) / 1e6, 1)
    except (httpx.HTTPError, RuntimeError) as error:
        result["error"] = f"{type(error).__name__}: {error}"
    finally:
        try:
            http.delete("/skellycam/camera/group/close/all")
        except httpx.HTTPError as error:
            result["close_error"] = str(error)
        server.terminate()
        try:
            server.wait(30)
        except subprocess.TimeoutExpired:
            server.kill()
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps(result, indent=1))
    return 1 if "error" in result else 0


if __name__ == "__main__":
    sys.exit(main())

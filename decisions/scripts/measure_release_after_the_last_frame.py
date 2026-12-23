# script-purpose: local-study (when a stopped camera gives its USB bandwidth back, on one Linux laptop)
"""ADR-GS8Q: the time from the last frame of the camera with the large reservation to the release of each camera that
kept its reservation after its own stop. It reads the results of the run `bandwidth_stops_1`; it opens no camera.

usage: measure_release_after_the_last_frame.py <folder bandwidth_stops_1>
"""
import json
import sys
from pathlib import Path

LARGE = "GlobalShutter"


def last_line(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8").strip().splitlines()[-1])


for case in ("last", "first"):
    # `first_round`: a trial round with the same script, before the 8 rounds of `runs`
    rounds = [folder for part in ("first_round", "runs") for folder in sorted(Path(sys.argv[1], part).glob(f"*_{case}"))]
    stops, releases = [], []
    for folder in rounds:
        large_s = last_line(folder / LARGE / "frames.jsonl")["host_ns"] / 1e9
        for camera in folder.iterdir():
            kept = (last_line(camera / "out.json").get("info") or {}).get("released_after_stop")
            if camera.name != LARGE and kept:
                stop_s = last_line(camera / "frames.jsonl")["host_ns"] / 1e9 - large_s
                stops.append(stop_s)
                releases.append(stop_s + kept["ms"] / 1000)
    print(f"{LARGE} stops {case}: {len(rounds)} rounds, {len(releases)} kept reservations; their last frame {min(stops):.2f} "
          f"to {max(stops):.2f} s, and their release {min(releases):.2f} to {max(releases):.2f} s, after its last frame")

# script-purpose: local-study (the limits of T-UNX-221 for the rate and for the skipped images, from saved runs)
"""ADR-Y9XC: how far the cameras are from their asked rate, how many skipped images the rates do not explain, and the longest time
between two images.

    uv run python decisions/scripts/rates_of_the_fast_run_cameras.py <timing files of the night run> <results of the Linux rate runs>

The first folder has one folder for each recording (`N4-<time>/take/synchronized_videos/*.csv`), all at 30 fps. The second one has the
folders of the camera study with `L-RATE.json` and `L-SOAK.json`. It reads files only.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from skellycam.tests.capture.fast_run import losses, stalls
from skellycam.tests.take_recorder import sidecar_check

NAMES = {"32e4:5234": "Global Shutter", "1bcf:2cd1": "OV9281"}


def modes_of(measured):
    """(the camera, width, height, asked fps, measured fps) of each mode of L-RATE and each stream of L-SOAK."""
    for key, camera in (measured.get("cameras") or {}).items():
        for one in camera.get("modes") or []:
            yield key, one["mode"]["w"], one["mode"]["h"], one["mode"]["fps"], one.get("fps")
    for trial in measured.get("trials") or []:
        for key, one in trial["cameras"].items():
            size, _, fps = trial["modes"][key].split()[-1].partition("@")
            width, height = size.split("x")
            yield key, int(width), int(height), float(fps), one.get("fps")


def main(night: Path, study: Path) -> None:
    for folder in sorted(night.glob("N*/take/synchronized_videos")):
        rows = {path.stem: sidecar_check.read(path).rows for path in sorted(folder.glob("*.csv"))}
        found = losses(rows, dict.fromkeys(rows, 0)).values()
        print(f"{folder.parts[-3].split('-')[0]}: rates {sorted(one['rate'] for one in found)}, skipped "
              f"{sorted(one['not_in_a_row'] for one in found)}, not explained {sorted(one['unexplained'] for one in found)}, "
              f"longest time {max(ms for one in rows.values() for _, ms in stalls(one, 30.0, 0.0)) * 30 / 1000:.2f} periods")
    ratios = defaultdict(list)
    for path in [*study.glob("*/L-RATE.json"), *study.glob("*/L-SOAK.json")]:
        for key, width, height, asked, fps in modes_of(json.loads(path.read_text())["measurements"]):
            if key[:9] in NAMES and fps and width >= 1280 and height >= 720 and asked > 59:
                ratios[NAMES[key[:9]]].append((fps / asked, f"{width}x{height}@{asked:g}"))
    for name, found in ratios.items():
        print(f"{name}: {len(found)} runs at 60 fps and more, {min(found)[0]:.4f} ({min(found)[1]}) to {max(found)[0]:.4f} ({max(found)[1]})")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

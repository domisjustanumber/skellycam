# script-purpose: local-study (the limits of T-UNX-221 for the rate and for the skipped images, from saved runs)
"""ADR-Y9XC: how far the cameras are from their asked rate, how many skipped images the rates do not explain, and the longest time
between two images.

    uv run python decisions/scripts/rates_of_the_fast_run_cameras.py <timing files of the night run> <results of the Linux rate runs> \
        <folder `kept` of the fast runs>

The first folder has one folder for each recording (`N4-<time>/take/synchronized_videos/*.csv`), all at 30 fps. The second one has the
folders of the camera study with `L-RATE.json` and `L-SOAK.json`. The third one has the CSV files of the trials: how many times between
two arrivals are within 0.25 ms of a multiple of 4 ms. Its clock data gives the late images of T5: [s of the clock of the computer, ms
after the image before, ms to the next image]. The last line is the cost of the timers of `PassData`. It opens no camera.
"""
import json
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

from skellycam.tests.capture.fast_run import PLANS, PassData, losses, read_clock, stalls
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


def arrivals(path: Path, fps: float) -> str:
    rows = [row for row in sidecar_check.read(path).rows if row.source_frame_number is not None]
    times = [(b.arrival_ns - a.arrival_ns) / 1e6 for a, b in zip(rows, rows[1:])
             if b.source_frame_number == a.source_frame_number + 1]
    near = sum(abs(ms - 4 * round(ms / 4)) < 0.25 for ms in times) / len(times)
    return f"{near:.0%} of {len(times)} arrivals on 4 ms, longest {max(times):.1f} ms, by the stamps {stalls(rows, fps)['longest'][1]} ms"


def cost_us(period_ns: float | None, count: int) -> float:
    """One pass of an empty loop. `period_ns`: None with no timers, 0 for a row each time."""
    loop = SimpleNamespace(gate_total_ns=0, read_total_ns=0, ring_writer=SimpleNamespace(write=lambda: None),
                           take=SimpleNamespace(give=lambda: None), _log_drops=lambda: None,
                           _publish_diagnostics=lambda: None, _check_updates=lambda: None)
    loop._process = lambda frame: (loop.take.give(), loop.ring_writer.write(), loop._log_drops())
    with tempfile.TemporaryDirectory() as folder:
        data = PassData(loop, Path(folder) / "passes", period_ns) if period_ns is not None else None
        frame, began = SimpleNamespace(source_frame_number=1), time.perf_counter_ns()
        for _ in range(count):
            loop._check_updates()
            loop.read_total_ns += 1
            loop._process(frame)
        spent = time.perf_counter_ns() - began
        if data is not None:
            data.file.close(time.monotonic() + 10)
    return spent / count / 1000


def main(night: Path, study: Path, trials: Path) -> None:
    for folder in sorted(night.glob("N*/take/synchronized_videos")):
        rows = {path.stem: sidecar_check.read(path).rows for path in sorted(folder.glob("*.csv"))}
        found = losses(rows, dict.fromkeys(rows, 0)).values()
        print(f"{folder.parts[-3].split('-')[0]}: rates {sorted(one['rate'] for one in found)}, skipped "
              f"{sorted(one['not_in_a_row'] for one in found)}, not explained {sorted(one['unexplained'] for one in found)}, "
              f"longest time {max(stalls(one, 30.0)['longest'][1] for one in rows.values()):.1f} ms")
    ratios = defaultdict(list)
    for path in [*study.glob("*/L-RATE.json"), *study.glob("*/L-SOAK.json")]:
        for key, width, height, asked, fps in modes_of(json.loads(path.read_text())["measurements"]):
            if key[:9] in NAMES and fps and width >= 1280 and height >= 720 and asked > 59:
                ratios[NAMES[key[:9]]].append((fps / asked, f"{width}x{height}@{asked:g}"))
    for name, found in ratios.items():
        print(f"{name}: {len(found)} runs at 60 fps and more, {min(found)[0]:.4f} ({min(found)[1]}) to {max(found)[0]:.4f} ({max(found)[1]})")

    for path in sorted(trials.rglob("*.csv")):
        step = path.relative_to(trials).parts[0].split("-")[0]
        print(f"{step} {path.stem}: {arrivals(path, PLANS[step[1:]].fps)}")
    for path in sorted(trials.glob("T5*/clock-*.bin")):
        times, limit = [row[1] for row in read_clock(path)], 1e9 / PLANS[path.parent.name.split("-")[0][1:]].fps + 6e6
        print(f"{path.parent.name[:3]} {path.stem}: late", [
            (round(b / 1e9, 2), round((b - a) / 1e6, 1), round((c - b) / 1e6, 2)) for a, b, c in zip(times, times[1:], times[2:])
            if b - a > limit])
    for _ in range(3):
        plain = cost_us(None, 100_000)
        print(f"timers {cost_us(1e12, 100_000) - plain:.1f} us, with a row {cost_us(0.0, 20_000) - plain:.1f} us")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]))

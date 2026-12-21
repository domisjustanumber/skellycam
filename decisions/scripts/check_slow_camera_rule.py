# script-purpose: local-study (which rule stops a slow camera of a recording and no healthy one, on recorded arrivals)
"""Feeds recorded arrival times to the rule of windows-capture.md 10.3 (`rate_check.RecordingRate`) and to a rule of one
window of 2 s. It counts the runs in which each rule stops the camera, from 10 start points of each run.

Run from a skellycam worktree: uv run --no-sync python <this file> <folder or arrivals.json> [...]
A folder gives each timing sidecar below it; an arrivals.json comes from replay_gate_arrivals.py. It prints no name."""
import json
import statistics
import sys
from pathlib import Path

from skellycam.core.camera.capture import rate_check


def runs(path):
    """(mode rate, [(source frame number, arrival)]) of each camera of each recording."""
    if path.is_file():
        for run in json.loads(path.read_text(encoding="utf-8")):
            for log in run["logs"]:
                yield float(run["fps"]), [(k, frame[1]) for k, frame in enumerate(log)]
        return
    for file in path.rglob("*.csv"):
        lines = file.read_text(encoding="utf-8", errors="replace").splitlines()
        rate = next((line.split("=")[1] for line in lines[:30] if line.startswith("# nominal_rate=")), None)
        head = next((line.split(",") for line in lines[:40] if line.startswith("frame,")), None)
        if not rate or not head or "arrival_ns" not in head:
            continue
        s, t = head.index("source_frame_number"), head.index("arrival_ns")
        rows = [line.split(",") for line in lines if line[:1].isdigit()]
        up, down = rate.split("/")
        yield int(up) / int(down), [(int(r[s]), int(r[t])) for r in rows if r[s] and r[t]]


def two_windows(rate, log):
    watch = rate_check.RecordingRate(rate)
    for sfn, arrival in log:
        watch.feed(sfn, arrival)
        if watch.slow_windows >= rate_check.SLOW_WINDOWS:
            return arrival
    return None


def one_window(rate, log):
    first = 0
    for sfn, arrival in log:
        while arrival - log[first + 1][1] >= 2 * 10**9:
            first += 1
        if arrival - log[first][1] >= 2 * 10**9 and rate_check.is_slow(rate_check.measured_rate(*log[first], sfn, arrival), rate):
            return arrival
    return None


def main(paths):
    cameras = [(rate, log) for path in paths for rate, log in runs(Path(path)) if len(log) > 1 and log[-1][1] - log[0][1] > 4e9]
    healthy, slow = [], []
    for rate, log in cameras:
        whole = rate_check.measured_rate(*log[0], *log[-1])
        (slow if rate_check.is_slow(whole, rate) else healthy).append((rate, log, whole))
    hours = sum(log[-1][1] - log[0][1] for _, log, _ in healthy) / 3.6e12
    late = sum(b[1] - a[1] - (b[0] - a[0]) * 1e9 / rate > 4e7 for rate, log, _ in healthy for a, b in zip(log, log[1:]))
    print(f"{len(healthy)} healthy runs, {hours * 60:.0f} minutes, {late} frames more than 40 ms late; {len(slow)} slow runs")
    for fps in sorted({round(rate) for rate, _, _ in healthy}):
        windows = seconds = 0
        for rate, log, _ in healthy:
            if round(rate) == fps:
                watch = rate_check.RecordingRate(rate)
                found = [watch.feed(*frame) for frame in log]
                windows += sum(m is not None and rate_check.is_slow(m, rate) for m in found)
                seconds += (log[-1][1] - log[0][1]) / 1e9
        print(f"healthy at {fps} fps: {windows} slow windows of 1 s in {seconds / 60:.0f} minutes")
    for name, rule in (("two windows of 1 s", two_windows), ("one window of 2 s", one_window)):
        stopped = sum(any(rule(rate, log[k:]) for k in range(0, 10 * (len(log) // 40), max(len(log) // 40, 1)))
                      for rate, log, _ in healthy)
        found = [(rule(rate, log) or 0) - log[0][1] for rate, log, _ in slow]
        # each healthy run, then half its rate: only each second frame, with the numbers that a slow camera gives
        times = []
        for rate, log, _ in healthy:
            half = len(log) // 2
            made = log[:half] + [(log[half][0] + i, log[half + 2 * i][1]) for i in range((len(log) - half) // 2)]
            end = rule(rate, made)
            if end and end > log[half][1] and made[-1][1] - log[half][1] > 3e9:
                times.append((end - log[half][1]) / 1e9)
        print(f"{name}: stops {stopped} healthy runs; stops {sum(f > 0 for f in found)} of {len(slow)} slow runs; half the rate in the "
              f"middle: stopped after {min(times):.1f} to {max(times):.1f} s, median {statistics.median(times):.1f} s ({len(times)} runs)")


if __name__ == "__main__":
    main(sys.argv[1:])

# script-purpose: local-study (skipped, late and corrupt images of the long runs of T-UNX-221, before and after a moment)
"""ADR-Y9XC: the images of long recordings before and after a moment, for example when the screen came on.

    uv run python decisions/scripts/long_runs_and_the_screen.py <folder `kept`> <recording>[,<recording>] [<UTC, as 2026-12-24T19:59:03>]

Two recordings with a comma ran at the same time. For each part it gives, for each camera: its rows, the skipped images, those that the
rates do not explain, and the images whose time of the driver is over 3 ms later than the regular clock of the camera. Then the moments
at which at least three cameras were late, and the times of the corrupt images. It opens no camera.
"""
import datetime
import sys
from pathlib import Path

import numpy

from skellycam.tests.capture.fast_run import losses, read_clock
from skellycam.tests.take_recorder import sidecar_check

LATE_MS, TOGETHER_S = 3.0, 0.03


def lateness_ms(clock: list[tuple]) -> tuple:
    """(the arrival times in ns, how late the driver got each image in ms): the time of the driver against a line through the numbers,
    and against the middle of each 101 images of the rest."""
    numbers, arrivals, driver = (numpy.array([row[index] for row in clock], dtype=numpy.int64) for index in range(3))
    x, y = numbers - numbers[0], (driver - driver[0]).astype(float)
    rest = y - numpy.polyval(numpy.polyfit(x, y, 1), x)
    blocks = len(rest) // 101
    middle = numpy.median(rest[:blocks * 101].reshape(blocks, 101), axis=1)
    return arrivals, (rest - numpy.interp(numpy.arange(len(rest)), numpy.arange(blocks) * 101 + 50, middle)) / 1e6


def moments(events: list[tuple]) -> list[list]:
    """The events (s, camera) that are within `TOGETHER_S` of the event before."""
    found = []
    for event in sorted(events):
        if found and event[0] - found[-1][-1][0] < TOGETHER_S:
            found[-1].append(event)
        else:
            found.append([event])
    return found


def main(kept: Path, names: list[str], at_s: float) -> None:
    parts, late, corrupt = {"before": [], "after": []}, [], []
    for name in names:
        rows, headers = {}, {}
        for path in sorted((kept / name).glob("take/synchronized_videos/*.csv")):
            read = sidecar_check.read(path)
            rows[read.header["camera_label"]], headers[read.header["camera_label"]] = read.rows, read.header
        header = next(iter(headers.values()))
        start_s, to_utc_s = int(header["take_start_utc_ns"]) / 1e9, (int(header["take_start_utc_ns"]) - int(header["take_start_host_ns"])) / 1e9
        for part, inside in (("before", lambda s: s < at_s), ("after", lambda s: s >= at_s)):
            own = {label: [row for row in some if inside(start_s + row.arrival_ns / 1e9)] for label, some in rows.items()}
            if any(own.values()):
                for label, one in losses(own, dict.fromkeys(own, 0)).items():
                    parts[part].append(f"{label}: {len(own[label])} rows, {one['not_in_a_row']} skipped, {one['unexplained']} not explained")
        corrupt += [(start_s + row.arrival_ns / 1e9, label) for label, some in rows.items() for row in some if row.missing]
        first_s, last_s = start_s, start_s + max(some[-1].arrival_ns for some in rows.values()) / 1e9
        for path in sorted((kept / name).glob("clock-*.bin")):
            arrivals, ms = lateness_ms(read_clock(path))
            times = arrivals[ms > LATE_MS] / 1e9 + to_utc_s
            times = times[(times >= first_s) & (times <= last_s)]
            late += [(float(time), path.stem.split("-", 2)[2]) for time in times]
            for part, count in (("before", (times < at_s).sum()), ("after", (times >= at_s).sum())):
                parts[part].append(f"{path.stem.split('-', 2)[2]}: {count} images late")
    three = [group[0][0] for group in moments(late) if len({camera for _, camera in group}) >= 3]
    for part, lines in parts.items():
        print(part, *lines, f"{sum((s < at_s) == (part == 'before') for s in three)} moments with three cameras late", sep="\n  ")
    for group in moments(corrupt):
        print("corrupt", datetime.datetime.fromtimestamp(group[0][0], datetime.UTC).time().isoformat("milliseconds"),
              f"{len({camera for _, camera in group})} cameras within {(group[-1][0] - group[0][0]) * 1000:.1f} ms")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2].split(","),
         datetime.datetime.fromisoformat(sys.argv[3] + "+00:00").timestamp() if len(sys.argv) > 3 else float("inf"))

"""How many images of the recordings of `fast_run.py` came late, apart for the time with the screen on and with the screen off.

    uv run python -m skellycam.tests.capture.late_images <results>.jsonl

It is the measure of `decisions/scripts/long_runs_and_the_screen.py` [ADR-Y9XC]: an image is late when its time is over 3 ms behind the regular
clock of its camera, and a "moment" has late images of at least three cameras within 30 ms. That script fits a line through the numbers of the
images. Windows gives each image that came the next number, so a lost image makes no gap there, and the fit then calls good images late. Here each
number first gets the images that are missing before it (`true_numbers`). When that is not certain, the camera is left out of the whole recording,
and the table names it with the reason. One reason is important: images in a row that all came late by more than half a period look like a lost
image that comes back. 31 or more of them always do it, and 16 to 30 do it at 16 to 30 of 31 places, because the middle is that of 31 images.

It gives the measure two times: by the stamp of the image and by its arrival in the app. A stamp of the clock of the camera does not show that an
image came late to the computer. [NV] If the stamp of Windows shows it. It opens no camera and changes no file.
"""

import sys
from pathlib import Path

import numpy

from skellycam.tests.capture.fast_run import entries_of_both, read_clock, screen_facts
from skellycam.tests.capture.run_platform import safe_output
from skellycam.tests.take_recorder import sidecar_check

LATE_MS, TOGETHER_S, CAMERAS = 3.0, 0.03, 3  # of the script
BLOCK, HALF = 101, 15  # images. A loss in the first or the last 15 images does not show, so no late image of them counts
SMALL, WIDE = 31, 5  # images of one block of `lost_by_time`, and blocks on each side of a shift
SHIFT = 0.3  # periods: a larger shift that stays is no whole number of lost images


class NotCertain(Exception):
    """Why nobody can tell the number of the lost images of a camera."""


def places_of(behind, new: int) -> list[int]:
    """Where `new` images are missing in `behind`, the periods by which each image is behind its number. The number of the missing images can
    only go up from 0 to `new`; of all these ways it takes the one with the least sum of the distances. One late image changes nothing."""
    cost = numpy.abs(behind[:, None] - numpy.arange(new + 1))
    best, came = cost[0] + numpy.where(numpy.arange(new + 1) == 0, 0, numpy.inf), []
    for one in cost[1:]:
        least = numpy.minimum.accumulate(best)
        came.append([int(numpy.argmin(best[:number + 1])) for number in range(new + 1)])
        best = least + one
    places, number = [], new
    for at in range(len(came), 0, -1):
        before = came[at - 1][number]
        places += [at] * (number - before)
        number = before
    return places


def true_numbers(numbers, times):
    """The numbers with the missing images. Raises `NotCertain`. `times`: in ns. The blocks and the slow `level` are those of
    `lost_by_time` of `fast_run.py`. A shift that stays and that is not a whole number of periods is not certain."""
    if len(numbers) < 12 * SMALL:
        raise NotCertain(f"it has only {len(numbers)} images")
    starts = [*range(0, len(numbers) - SMALL, SMALL), len(numbers) - SMALL]
    x, y = (numpy.array([values[at:at + SMALL] - values[at] for at in starts], dtype=float) for values in (numbers, times))
    x, y = x - x.mean(axis=1, keepdims=True), y - y.mean(axis=1, keepdims=True)
    period = float(numpy.median((x * y).sum(axis=1) / (x * x).sum(axis=1)))
    if period <= 0:
        raise NotCertain("its times do not grow")
    behind = (times - times[0]) / period - (numbers - numbers[0])
    middles = [float(numpy.median(behind[at:at + SMALL])) for at in starts]
    missing, lost, level, since = numpy.zeros(len(numbers), dtype=numpy.int64), 0, middles[0], None
    for number, middle in enumerate(middles):
        new = round(middle - lost - level)
        if new < 0:
            now_s = (times[starts[number]] - times[0]) / 1e9
            raise NotCertain(f"at about {now_s:.0f} s its images came earlier than they can" if since is None else
                             f"its images came late for about {now_s - since:.1f} s in a row, from about {since:.0f} s")
        if new > 1000:
            raise NotCertain("over 1000 images are missing at one place")
        if new:
            since = (times[starts[number]] - times[0]) / 1e9
            first = starts[number - 1]
            for at in places_of(behind[first:starts[number] + SMALL] - lost - level, new):
                missing[first + at:] += 1
        lost += new
        level += (middle - lost - level) / 4
    left = numpy.array([numpy.median((behind - missing)[at:at + SMALL]) for at in starts])
    around = [abs(numpy.median(left[at:at + WIDE]) - numpy.median(left[at - WIDE:at])) for at in range(WIDE, len(left) - WIDE + 1)]
    if max(around) > SHIFT:
        raise NotCertain("a time gap is no whole number of images")
    return numbers + missing


def lateness_ms(numbers, times):
    """How late each image is: its time against a line through the numbers, and against the middle of each 101 images of the rest."""
    x, y = numbers - numbers[0], (times - times[0]).astype(float)
    rest = y - numpy.polyval(numpy.polyfit(x, y, 1), x)
    blocks = max(1, len(rest) // BLOCK)
    middle = numpy.median(rest[:blocks * BLOCK].reshape(blocks, -1), axis=1)
    return (rest - numpy.interp(numpy.arange(len(rest)), numpy.arange(blocks) * BLOCK + BLOCK // 2, middle)) / 1e6


def late_of(clock: list[tuple], start_ns: int = 0, end_ns: int = 1 << 62) -> dict | str:
    """Of the images of one camera from `start_ns` to `end_ns` (it is not regular before a recording): {"stamp" and "arrival": the arrival times
    in ns of the late images}, or why its numbers are not certain."""
    numbers, arrivals, stamps = (numpy.array([row[index] for row in clock], dtype=numpy.int64) for index in range(3))
    inside = (arrivals >= start_ns) & (arrivals <= end_ns)
    numbers, arrivals, stamps = numbers[inside], arrivals[inside], stamps[inside]
    good = stamps >= 0
    if not len(good):
        return "it has only 0 images"
    if good.mean() < 0.9:  # no stamps: then the arrivals tell the missing images, and there is no value by the stamp
        good, stamps = numpy.ones(len(numbers), dtype=bool), None
    numbers, arrivals = numbers[good], arrivals[good]
    stamps = None if stamps is None else stamps[good]
    try:
        true = true_numbers(numbers, arrivals if stamps is None else stamps)
    except NotCertain as reason:
        return str(reason)
    middle = slice(HALF, len(true) - HALF)
    return {name: None if times is None else arrivals[middle][lateness_ms(true, times)[middle] > LATE_MS]
            for name, times in (("stamp", stamps), ("arrival", arrivals))}


def moments(late: dict) -> list[int]:
    """`late`: {camera: times in ns}. The start of each moment in ns."""
    groups = []
    for at, camera in sorted((int(at), camera) for camera, times in late.items() for at in times):
        if groups and at - groups[-1][-1][0] < TOGETHER_S * 1e9:
            groups[-1].append((at, camera))
        else:
            groups.append([(at, camera)])
    return [group[0][0] for group in groups if len({camera for _, camera in group}) >= CAMERAS]


def parts_of(screen: dict, end_s: float) -> list[tuple]:
    """[(the state of the screen, its start and its end in s)] of one recording."""
    if screen["state"] == "not known":
        return [("not known", 0.0, end_s)]
    starts = [seconds for seconds, _ in screen["seen"]]
    return [("on" if on else "off", 0.0 if not number else starts[number], next_s)
            for number, ((_, on), next_s) in enumerate(zip(screen["seen"], [*starts[1:], end_s]))]


def rows_of(folder: Path, screen: dict) -> tuple[list[dict], list[str]]:
    """(one row for each time with one state of the screen, the cameras that are left out and why). `folder`: of the recording in `kept`. The rows
    of a recording that stays, because of an unexpected fault, are only in its own folder."""
    rows = "take/synchronized_videos/*.csv"
    reads = [sidecar_check.read(path) for path in sorted(folder.glob(rows)) or sorted((folder.parent.parent / folder.name).glob(rows))]
    if not reads:
        raise FileNotFoundError("no file with its rows")
    start_ns, end_ns = int(reads[0].header["take_start_host_ns"]), max(read.rows[-1].arrival_ns for read in reads)
    found = {path.stem.split("-", 2)[2]: late_of(read_clock(path), start_ns, start_ns + end_ns) for path in sorted(folder.glob("clock-*.bin"))}
    known, out = {label: late for label, late in found.items() if isinstance(late, dict)}, []
    for state, from_s, to_s in parts_of(screen, end_ns / 1e9):
        row = dict(screen=state, minutes=round((to_s - from_s) / 60, 1), cameras=len(known))
        for name in ("stamp", "arrival"):
            if any(late[name] is None for late in known.values()) or not known:
                row[name] = None
                continue
            own = {label: late[name][(late[name] >= start_ns + from_s * 1e9) & (late[name] < start_ns + to_s * 1e9)] for label, late in known.items()}
            row[name] = sum(map(len, own.values())), len(moments(own)) if len(known) >= CAMERAS else None
        out.append(row)
    return out, [f"{label} ({why})" for label, why in found.items() if label not in known]


def table(results: Path) -> str:
    out, left_out = ["| Recording | Screen | Minutes | Cameras | By the stamp: late images, moments | By the arrival: late images, moments |", "|" + "---|" * 6], []
    for entry in entries_of_both(results):
        if entry.get("kind") != "fast take":
            continue
        folder = Path(results).parent / "kept" / entry["folder"]
        try:
            rows, cameras = rows_of(folder, entry.get("screen") or screen_facts([]))
        except Exception as error:  # noqa: BLE001 - one recording must not cost the table of the others
            out.append(f"| {entry['folder']} | not read: {type(error).__name__}: {error} | | | | |")
            continue
        left_out += [f"{entry['folder']} {label}" for label in cameras]
        out += ["| " + " | ".join(map(str, (entry["folder"], row["screen"], row["minutes"], row["cameras"], *(
            "not known" if row[name] is None else f"{row[name][0]}, {'-' if row[name][1] is None else row[name][1]}" for name in ("stamp", "arrival"))))) + " |"
            for row in rows]
    return "\n".join([*out, "", f"Left out, because the number of lost images is not certain: {len(left_out)}{''.join(f'; {name}' for name in left_out)}",
                      f"-: a moment needs {CAMERAS} cameras."])


def main(arguments: list[str]) -> None:
    safe_output()
    print(table(Path(arguments[0])))


if __name__ == "__main__":
    main(sys.argv[1:])

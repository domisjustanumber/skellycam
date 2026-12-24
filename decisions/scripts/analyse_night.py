# script-purpose: local-study (the results of T-UNX-170 on the laptop of ADR-4WZX; it opens no camera)
"""The numbers of decisions/evidence/HW6T-the-night-on-the-real-cameras.md that the summary of the run does not give. It reads
the results, the lines of the buffers and the CSV files of T-UNX-170. Python 3.13.18.

    uv run python decisions/scripts/analyse_night.py <results>.jsonl
"""
import statistics
import sys
from collections import Counter
from pathlib import Path

from skellycam.tests.capture.hub_corrupt_run import MAIN, lines_of, paths_of_step
from skellycam.tests.capture.night_run import ARMS, entries_of
from skellycam.tests.take_recorder import sidecar_check


def counts_of(results: Path, step: str) -> dict:
    """{start: the last counts} of the AR0234 on the hub."""
    return {line["start"]: line for line in lines_of(paths_of_step(results, step)[1])
            if line["kind"] == "counts" and line["camera"] == MAIN}


def is_corrupt(line) -> bool:
    return line["part_of"] in ("image", "piece") and (line["flag"] or line["start_mark"] is False or line["end_mark"] is False)


def the_recordings(results: Path) -> None:
    for entry in entries_of(results):
        if entry.get("kind") == "take":
            for path in sorted((results.parent / entry["folder"]).glob("take/synchronized_videos/*.csv")):
                lost = [round(row.arrival_ns / 1e9) for row in sidecar_check.read(path).rows if row.missing]
                if lost:
                    print(f"{entry['part']}: a camera with {len(lost)} corrupt images, at the seconds {lost}")


def the_starts(results: Path) -> None:
    print("N2, (images, corrupt) of each start:", [(one["images"], one["corrupt"]) for _, one in sorted(counts_of(results, "N2").items())])
    counts = counts_of(results, "N5")
    arms = {entry["start"]: entry["arm"] for entry in entries_of(results) if entry.get("kind") == "arm"}
    for arm in ARMS:
        shares = [1000 * counts[start]["corrupt"] / counts[start]["images"] for start in sorted(arms) if arms[start] == arm]
        print(f"N5, {arm}: for 1000 images, least {min(shares):.1f}, middle {statistics.median(shares):.1f}, most {max(shares):.1f}; "
              f"the mean of each 10 blocks {[round(statistics.mean(shares[at:at + 10]), 1) for at in range(0, 40, 10)]}")
    corrupt = [one["corrupt"] for one in counts.values()]
    print(f"N5: {len(corrupt)} starts, {sum(corrupt)} corrupt images, least in a start {min(corrupt)}, "
          f"variance / mean {statistics.variance(corrupt) / statistics.mean(corrupt):.1f}")
    print("N5, by the place in the block:", [sum(counts[start]["corrupt"] for start in sorted(arms)[place::3]) for place in range(3)])
    print("N5, the kinds:", {key: sum(one[key] for one in counts.values()) for key in ("split", "cut", "flag_only", "no_start")})
    bad = {(line["start"], line["number"]) for line in lines_of(paths_of_step(results, "N5")[1])
           if line["kind"] == "buffer" and is_corrupt(line)}
    print("N5, by the time in the start (each 60 images; the last part is not whole):",
          [count for _, count in sorted(Counter(number // 60 for _, number in bad).items())])


def the_marks(results: Path) -> None:
    found = Counter()
    for step in ("N2", "N5"):
        images = {}
        for line in lines_of(paths_of_step(results, step)[1]):
            if line["kind"] == "buffer" and line["camera"] == MAIN and line["part_of"] in ("image", "piece"):
                images.setdefault((line["start"], line["number"]), []).append(line)
        for parts in images.values():
            if len(parts) > 1:
                found["split images"] += 1
                found["a later piece with a start mark"] += any(part["start_mark"] for part in parts[1:])
                found["a piece before the last with an end mark"] += any(part["end_mark"] for part in parts[:-1])
    print("N2 and N5, the marks:", dict(found))


if __name__ == "__main__":
    file = Path(sys.argv[1])
    the_recordings(file)
    the_starts(file)
    the_marks(file)

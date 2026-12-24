# script-purpose: local-study (the clock pairs of saved runs of UVC cameras on a Linux system, ADR-56DX)
"""Evidence of ADR-56DX. It reads saved text files only: no camera and no image.

Run: `uv run python -B decisions/scripts/measure_corrupt_clock_pairs.py <folder>`. It looks for two kinds of file:

- `frames.jsonl`: one line for each image, with `v4l2_seq` and `ts_ns`, the laptop time at which the driver got the first
  packet. The files have no SCR, so the frame count is the clock of the camera. For each 10 s it draws the line of the
  frame count (the median rate, and the 5 % earliest images) and prints how late the latest image is.
- `*.buffers.jsonl`: the buffers near each corrupt image behind a USB hub, with the flag byte of each packet header. A
  flag byte that is not 8c, 8d, 8e or 8f is image data. It prints how many buffers of each kind have a wrong clock pair
  (approximate: the last SCR of the first 32 blocks) and a wrong last PTS.
"""

import collections
import json
import statistics
import sys
from pathlib import Path

GOOD, PTS, SCR = {0x8C, 0x8D, 0x8E, 0x8F}, 0x04, 0x08


def late_ms(images: list[tuple[int, int]]) -> list[float]:
    """How late each image is over the line of its 10 s."""
    out, at = [], 0
    while at < len(images):
        part = [image for image in images[at:] if image[1] - images[at][1] < 10e9]
        at += len(part)
        if len(part) < 60:
            break
        xs, ys = [n - part[0][0] for n, _ in part], [ns - part[0][1] for _, ns in part]
        half = len(part) // 2
        rate = statistics.median((ys[i + half] - ys[i]) / (xs[i + half] - xs[i]) for i in range(len(part) - half))
        rest = [y - rate * x for x, y in zip(xs, ys)]
        first = statistics.quantiles(rest, n=20)[0]
        out += [(value - first) / 1e6 for value in rest]
    return out


def lines(path: Path):
    with open(path) as file:
        yield from map(json.loads, file)


def main() -> None:
    worst, images = [], 0
    for path in sorted(Path(sys.argv[1]).rglob("frames.jsonl")):
        rows = [(row["v4l2_seq"], row["ts_ns"]) for row in lines(path) if row.get("ts_type") == "MONOTONIC"][5:]
        found = late_ms(rows) if len(rows) >= 100 else []
        if found:
            images += len(found)
            worst.append(max(found))
    if worst:
        print(f"{len(worst)} files, {images} images: the latest is {max(worst):.2f} ms late")
    counts, total = collections.Counter(), collections.Counter()
    for path in sorted(Path(sys.argv[1]).rglob("*.buffers.jsonl")):
        for row in lines(path):
            if row["kind"] == "counts" and row.get("final"):
                total["images"] += row["images"]
                total["corrupt"] += row["corrupt"]
            if row["kind"] != "buffer" or row["part_of"] == "first":
                continue
            flags = [int(flag, 16) for flag, count in row["headers"] for _ in range(count)]
            pair = [flag for flag in flags[:32] if flag & SCR][-1:]
            stamp = [flag for flag in flags if flag & PTS][-1:]
            whole = row["part_of"] == "image" and row["start_mark"] and row["end_mark"] and not row["flag"]
            kind = "a good image" if whole else f"a corrupt {row['part_of']}, flag {bool(row['flag'])}"
            counts[kind, "saved"] += 1
            counts[kind, "wrong clock pair"] += bool(pair) and pair[0] not in GOOD
            counts[kind, "wrong last PTS"] += bool(stamp) and stamp[0] not in GOOD
    print(dict(total))
    for (kind, what), count in sorted(counts.items()):
        print(f"{kind}: {what} {count}")


if __name__ == "__main__":
    main()

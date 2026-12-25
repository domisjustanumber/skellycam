# script-purpose: local-study (the corrupt images of the steps C4, C5 and C7 of T-UNX-221 together, for the entry 8G0Z)
"""Reads the parts of one or more results files of `corrupt_cause_run.py` and the data beside them. It opens no camera.

    uv run python decisions/scripts/corrupt_images_of_the_night.py <results>.jsonl ...

It prints: the kinds of the corrupt images in each arm; what each check of the image data finds of each kind; the `fsync` calls around each moment of
all cameras; and the chance that 3 parts W with no such moment are luck.
"""

import json
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

from skellycam.tests.capture.corrupt_cause_run import checks_of, groups_of
from skellycam.tests.capture.fast_run import read_clock
from skellycam.tests.capture.fsync_cause import kind_of, pauses_of
from skellycam.tests.capture.night_run import entries_of

parts, minutes, with_one, kinds, checks, waiting = Counter(), Counter(), Counter(), defaultdict(Counter), defaultdict(Counter), defaultdict(list)
for results in map(Path, sys.argv[1:]):
    for part in (entry for entry in entries_of(results) if entry.get("kind") == "cause part"):
        folder, arm, begin = results.parent / "kept" / part["folder"], part["arm"], part["begin_ns"]
        end = begin + round(part["seconds"] * 1e9)
        pauses = pauses_of({path.stem: [row for row in read_clock(path) if begin <= row[1] < end] for path in folder.glob("clock-*.bin")})
        kind_at = {}
        for group in groups_of(part["flags"]):
            kind = kind_of(group, pauses)
            kinds[arm][kind] += 1
            kind_at |= {(label, at): kind for label, _, at in group}
            if kind != "all_cameras":
                continue
            for path in folder.glob("fsync-*.json"):
                for began, _, ended, _ in json.loads(path.read_text())["fsyncs"]:
                    if began <= group[0][2] <= ended:
                        print(f"{part['folder']}: the first buffer of a moment came {(group[0][2] - began) / 1e6:.1f} ms after the start of an fsync of "
                              f"{path.stem.split('-', 2)[2]}, which took {(ended - began) / 1e6:.1f} ms")
        parts[arm] += 1
        minutes[arm] += part["seconds"] / 60
        with_one[arm] += "all_cameras" in kind_at.values()
        waiting[arm].append(part["disk"].get("most_waiting_mb"))
        for path in (folder / "flagged").glob("*-flagged.jpg"):
            name, at, _ = path.stem.rsplit("-", 2)
            found = checks_of(path.read_bytes())
            checks[kind_at.get((name.split("-", 1)[1], int(at)), "outside the time of the part")].update(
                images=1, product=found["product"], only_libjpeg=bool(found["libjpeg"]) and not found["product"], none=not any(found.values()))
for arm in sorted(parts):
    print(f"{arm}: {parts[arm]} parts, {minutes[arm]:.1f} minutes, {with_one[arm]} parts with a moment of all cameras, {dict(kinds[arm])}, "
          f"most MB that waited for the disk: {min(waiting[arm])} to {max(waiting[arm])}")
for kind, found in checks.items():
    print(f"{kind}: {dict(found)}")
print(f"together: {dict(sum(checks.values(), Counter()))}")
clean = parts["A"] - with_one["A"]
if parts["W"] and not with_one["W"]:
    print(f"{clean} of {parts['A']} parts A have no moment. {parts['W']} parts W with none are luck in {(clean / parts['A']) ** parts['W']:.1%}, when the share of A is "
          f"exact, and in {comb(parts['A'], with_one['A']) / comb(parts['A'] + parts['W'], with_one['A']):.1%} by the parts of both")
if parts["D"] and not with_one["D"]:
    print(f"{parts['D']} parts D with none are luck in {comb(parts['A'], with_one['A']) / comb(parts['A'] + parts['D'], with_one['A']):.1%} by the parts of both")

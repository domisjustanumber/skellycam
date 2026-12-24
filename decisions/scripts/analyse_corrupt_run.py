# script-purpose: local-study (the lines of the buffers of T-UNX-160 on the laptop of ADR-4WZX; it opens no camera)
"""The numbers of decisions/evidence/V9AG-corrupt-images-on-the-usb-hub.md that the summary of the run does not give. It reads
`<results>.<step>.buffers.jsonl` of T-UNX-160. Python 3.13.18.

    uv run python decisions/scripts/analyse_corrupt_run.py <results>.jsonl
"""
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

from skellycam.core.camera.capture.v4l2.clock import _signed
from skellycam.tests.capture.hub_corrupt_run import MAIN, STEPS, paths_of_step

WHOLE = ("8c", "8d", "8e", "8f")  # the flags of the whole headers of this camera
PERIOD, TICK_NS = 4_163_733.5, 8.0057  # the PTS of one image at 30 fps, and one tick of the clock of the camera
WINDOW_NS, WRONG_MS = 200_000_000, 5.0


def starts_of(results):
    """(step, fps, start) -> (the lines of the buffers, the last counts) of the camera under test."""
    found = {}
    for step in STEPS:
        for text in paths_of_step(results, step)[1].read_text().splitlines():
            line = json.loads(text)
            if line["camera"] == MAIN:
                buffers, counts = found.setdefault((step, line["fps"], line["start"]), ([], {}))
                if line["kind"] == "counts":
                    counts.update(line)
                elif line["part_of"] != "first":
                    buffers.append(line)
    return found


def wrong_headers(line) -> list:
    """(the packet, the flags) of each header that is image data."""
    found, at = [], 0
    for flags, count in line["headers"]:
        found += [(at, flags)] if flags not in WHOLE else []
        at += count
    return found


def is_good(line) -> bool:
    return bool(line["part_of"] == "image" and not line["flag"] and line["start_mark"] and line["end_mark"] and line["pts"])


def differ(numbers, fps) -> tuple[int, int]:
    """(numbers too many, images with no number) from (number, PTS) of the images."""
    many = few = 0
    for (n0, p0), (n1, p1) in zip(numbers, numbers[1:]):
        made = round(_signed(p1 - p0) / (PERIOD * 30 / fps))
        many, few = many + max(n1 - n0 - made, 0), few + max(made - (n1 - n0), 0)
    return many, few


def the_count(starts) -> None:
    print("step, fps: too many and no number as recorded; without a wrong PTS; the images with a wrong PTS; recorded open cases")
    total = {}
    for (step, fps, _), (lines, counts) in starts.items():
        kept, wrong, last = [], 0, None
        for line in lines:
            blocks = sum(count for flags, count in line["headers"] if int(flags, 16) & 4)
            if line["part_of"] == "image" and line["pts"] and blocks >= 2:
                pts = line["pts"][-1]
                if last is not None:
                    away = _signed(pts - last[0]) - (line["driver_ns"] - last[1]) / TICK_NS
                    if abs(_signed(round(away))) * TICK_NS > 50e6:
                        wrong += 1
                        continue
                    if pts == last[0] and not line["start_mark"]:
                        continue  # the packets before the image data: they have the PTS of the image before
                last = pts, line["driver_ns"]
                kept.append((line["number"], pts))
        row = total.setdefault((step, fps), Counter())
        many, few = differ(kept, fps)
        row.update(many0=counts["numbers_too_many"], few0=counts["images_with_no_number"], many=many, few=few, wrong=wrong,
                   open=counts["open_cases"])
    for (step, fps), row in total.items():
        print(f"  {step} {fps:g}: {row['many0']} {row['few0']}; {row['many']} {row['few']}; {row['wrong']}; {row['open']}")


def the_headers(starts) -> None:
    places, after, seen, packets = Counter(), Counter(), Counter(), {}
    for (_, fps, _), (lines, _) in starts.items():
        images = {}
        for line in lines:
            images.setdefault(line["number"], []).append(line)
            for _, flags in wrong_headers(line):
                seen["the start of a JPEG (ff d8)" if flags == "d8" else flags if flags in ("ff", "fc") else "other"] += 1
            if line["headers"] and line["headers"][-1][0] == "ff" and line["pts"]:
                first, second = line["pts"][-1].to_bytes(4, "little")[:2]
                after[0xD0 <= first <= 0xD7 and second == 0xFC] += 1
        for parts in images.values():
            count = sum(count for line in parts for _, count in line["headers"])
            if len(parts) == 1 and is_good(parts[0]):
                packets.setdefault(fps, Counter())[count] += 1
            at = 0
            for line in parts:
                if wrong_headers(line) and fps == 30:
                    places[(at + wrong_headers(line)[0][0]) // 20 * 20] += 1
                    break
                at += sum(count for _, count in line["headers"])
    print("the second byte of a wrong header:", dict(seen))
    print("after a wrong header with the second byte ff comes a restart marker of the JPEG:", dict(after))
    print("the packets of a good image:", {fps: counts.most_common(3) for fps, counts in packets.items()})
    print("the packet with the wrong header at 30 fps, in groups of 20:", dict(sorted(places.items())))


def the_time(starts) -> None:
    corrupt = follows = chance = 0
    spreads, shares = [], []
    for (_, fps, _), (lines, counts) in starts.items():
        bad = {line["number"] for line in lines if line["flag"] or line["start_mark"] is False or line["end_mark"] is False}
        images = counts["images"]
        if fps == 30:
            shares.append(1000 * len(bad) / images)
        if len(bad) < 8:
            continue
        corrupt, follows = corrupt + len(bad), follows + sum(number + 1 in bad for number in bad)
        chance += len(bad) ** 2 / images
        bins = [sum(at <= number < at + int(fps) for number in bad) for at in range(0, images - int(fps), int(fps))]
        spreads.append(statistics.variance(bins) / statistics.mean(bins))
    print(f"a corrupt image directly after a corrupt one: {follows} of {corrupt}, and {chance:.0f} by chance; the variance of the "
          f"count in 1 s is {statistics.mean(spreads):.2f} times the mean (1 is chance); for 1000 images of one start: "
          f"{min(shares):.1f} to {max(shares):.1f}")


def the_camera_time(starts) -> None:
    """The time that the clock model of the product gave for each good image in the lines, against a line through the times
    of the driver (0 to 4 ms late)."""
    rows = wrong = delivered = 0
    errors = []
    for (_, fps, _), (lines, _) in starts.items():
        good = [line for line in lines if is_good(line)]
        if len(good) < 15:
            continue
        pts0, ns0 = good[0]["pts"][-1], good[0]["driver_ns"]
        points = []
        for line in good:
            guess = round((line["driver_ns"] - ns0) / TICK_NS)
            points.append((guess + _signed(line["pts"][-1] - pts0 - guess), line["driver_ns"] - ns0))
        slope, _ = statistics.linear_regression(*zip(*points))
        base = min(ns - slope * ticks for ticks, ns in points)
        usual = 1.9 if fps == 30 else 0.9  # how much later the model is with no fault: its pairs are a USB transfer late
        for line, (ticks, _) in zip(good, points):
            if line["camera_ns"] is None:
                continue
            error = (line["camera_ns"] - ns0 - slope * ticks - base) / 1e6
            rows += 1
            if abs(error - usual) > WRONG_MS:
                wrong += 1
                if line["arrival_ns"] - WINDOW_NS <= line["camera_ns"] <= line["arrival_ns"]:
                    delivered += 1
                    errors.append(error)
    errors.sort()
    print(f"good images near a corrupt one: {rows}; a camera time that is more than {WRONG_MS:g} ms wrong: {wrong}; of them inside "
          f"the window of 200 ms: {delivered}; their error in ms, 10 %, 50 %, 90 %: "
          f"{[round(errors[int(len(errors) * part)]) for part in (0.1, 0.5, 0.9)]}")


if __name__ == "__main__":
    all_starts = starts_of(Path(sys.argv[1]))
    for show in (the_count, the_headers, the_time, the_camera_time):
        show(all_starts)

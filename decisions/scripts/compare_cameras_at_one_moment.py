# script-purpose: local-study (the corrupt and the skipped images of several cameras at the same moment, on kept runs of T-UNX-221)
"""ADR-V8VS: the rules of `corrupt.py` and `skipped.py` on made-up faults and on the files of long recordings.

    uv run python decisions/scripts/compare_cameras_at_one_moment.py chance
    uv run python decisions/scripts/compare_cameras_at_one_moment.py bad-cable
    uv run python decisions/scripts/compare_cameras_at_one_moment.py look-time
    uv run python decisions/scripts/compare_cameras_at_one_moment.py corrupt <folder of a recording> ...
    uv run python decisions/scripts/compare_cameras_at_one_moment.py skipped <folder of a recording> ...

`chance`: two cameras with bad cables that have nothing to do with each other, 10 minutes, 5 seeds. How often do they match, and
does a text blame the computer? `bad-cable`: one camera with many own faults beside 1 to 3 cameras that are corrupt now and then,
with no moment of all cameras, and with one each 10 s. How long do the others have the text of the computer? `look-time`: the time of one look of four cameras. `corrupt`: the live text of each camera, in seconds, and the counts of the report, for the real
place of the cameras (straight) and for made-up places. `skipped`: the moments at which all cameras skipped images, by the number of
cameras with a late image, the live texts and the report. Each look goes through the shared cells, one each second. It opens no camera.
"""
import math
import random
import sys
import time
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path

from skellycam.core.camera.capture import corrupt, skipped
from skellycam.core.camera.capture.corrupt import CorruptText
from skellycam.tests.capture.fast_run import read_clock
from skellycam.tests.take_recorder import sidecar_check

S = 1_000_000_000
PLACES = ((0, 0, 0, 0), (1, 1, 1, 1), (1, 1, 2, 2), (0, 0, 0, None))


def live(times: list[list[int]], period_ns: int, end_ns: int, hubs) -> list[dict]:
    """The seconds of each text of each camera."""
    cells = [[0] * corrupt.LOOK_CELLS for _ in times]
    was, seconds = [CorruptText.NONE] * len(times), [Counter() for _ in times]
    for tick in range(end_ns // S * len(times)):
        me, now = tick % len(times), tick * S // len(times)
        mine = times[me][bisect_right(times[me], now - corrupt.SPAN_NS):bisect_right(times[me], now)]
        corrupt.write_look(cells[me], now, mine, period_ns, hubs[me], 1)
        was[me] = corrupt.corrupt_text([corrupt.read_look(each, True) for each in cells], me, now, was[me])
        seconds[me][was[me].value] += 1
    return [dict(of_camera) for of_camera in seconds]


def report(times, period_ns: int, ends_ns, hubs) -> dict:
    looks = [corrupt.Look(of_camera, end_ns, period_ns, hub, 1) for of_camera, end_ns, hub in zip(times, ends_ns, hubs)]
    return {text.value: [len(shared) for shared in of_text] for text, of_text in corrupt.shared_in_take(looks).items()}


def chance() -> None:
    for fps, *shares in ((30, 0.03, 0.03), (30, 0.30, 0.01), (120, 0.05, 0.002), (30, 0.001, 0.001), (30, 0.0003, 0.0003)):
        print(f"{fps} fps, corrupt images {shares[0]:.2%} and {shares[1]:.2%}")
        for seed in range(5):
            rng = random.Random(seed)
            offset = rng.randrange(S // fps)
            times = [[k * S // fps + i * offset + 1 for k in range(600 * fps) if rng.random() < share] for i, share in enumerate(shares)]
            looks = [corrupt.Look(of_camera, 600 * S, S // fps, 0, 1) for of_camera in times]
            matches = len(corrupt.shared_images(looks, CorruptText.COMPUTER)[1])
            print(f"  {matches} matches by chance, live {live(times, S // fps, 600 * S, (0, 0))}, report {report(times, S // fps, (600 * S,) * 2, (0, 0))}")


def bad_cable() -> None:
    minutes = 10
    for each_s, good, takes, cases in ((0, 0.03, 20, [(fps, bad, others) for fps in (30, 120) for bad in (0.2, 1, 3) for others in (1, 2, 3)]),
                                       (0.1, 0.003, 8, [(fps, bad, others) for fps in (30, 120) for bad in (0.3, 1, 3) for others in (1, 2, 3)])):
        print(f"moments of all cameras: {each_s} a second. Own faults of each other camera: {good} a second")
        for fps, bad, others in cases:
            on, reports = 0, 0
            for seed in range(takes):
                rng = random.Random(seed)
                moments = [s + 0.5 for s in range(minutes * 60) if rng.random() < each_s]
                times = []
                for rate in (bad, *[good] * others):
                    offset, at_s = rng.random(), 0.0
                    found = {math.ceil((at + rng.random() * 0.007) * fps - offset) for at in moments}  # the first image after it
                    while (at_s := at_s + rng.expovariate(rate)) < minutes * 60:
                        found.add(int(at_s * fps))
                    times.append([round((k + offset) * S / fps) + 1 for k in sorted(found)])
                hubs = (0,) * len(times)
                on += sum(of_camera.get("computer", 0) for of_camera in live(times, S // fps, minutes * 60 * S, hubs)[1:])
                reports += any(report(times, S // fps, (minutes * 60 * S,) * len(times), hubs)["computer"][1:])
            print(f"  {fps} fps, a bad cable with {bad} own faults a second, {others} other cameras: the text of the computer for "
                  f"{100 * on / (takes * minutes * 60 * others):.2f} % of their time, and in {reports} of {takes} reports", flush=True)


def look_time() -> None:
    """The work of `CameraLoop._watch_images` with no status and no warning. Each camera has 12 s of images; the looks of the last 2 s count."""
    for name, bad, moments, every in (("good cameras", (0,) * 4, 0, 0), ("30 % corrupt, 10 skips a second", (0.3,) * 4, 0, 0.1),
                                      ("a skip at each second image", (0,) * 4, 0, 0.01),
                                      ("one bad cable, moments of all cameras, 10 skips a second", (0.03, 0, 0, 0), 0.01, 0.1),
                                      ("one very bad cable, moments of all cameras", (0.5, 0, 0, 0), 0.05, 0)):
        for fps in (120, 200):
            rng, period_ns = random.Random(1), S // fps
            of_all = {n for n in range(12 * fps) if rng.random() < moments}
            images = [[(1000 * S + n * period_ns + me * S // 1000, n in of_all or rng.random() < share, True) for n in range(12 * fps)]
                      for me, share in enumerate(bad)]
            skips, sources, taken = [skipped.SkippedImages() for _ in bad], [corrupt.CorruptImages() for _ in bad], [0] * 4
            cells, skip_cells = [[0] * corrupt.LOOK_CELLS for _ in bad], [[0] * skipped.SKIP_CELLS for _ in bad]
            was, costs, step = [CorruptText.NONE] * 4, [], max(2, round(every * fps))
            for tick in range(4 * 8, 4 * 12):
                me, now = tick % 4, 1000 * S + tick * S // 4 - 1
                while taken[me] < len(images[me]) and images[me][taken[me]][0] <= now:
                    if not every or taken[me] % step != step - 1:
                        skips[me].add(taken[me], images[me][taken[me]][0], True)
                    sources[me].add_image(*images[me][taken[me]])
                    taken[me] += 1
                start = time.perf_counter()
                times, arrivals = sources[me].counted(now), sources[me].arrivals()
                corrupt.write_look(cells[me], now, times, period_ns, 0, 1)
                skipped.write_skips(skip_cells[me], *skips[me].look(arrivals), 0)
                looks = [corrupt.read_look(each, True, now - corrupt.KEEP_NS) for each in cells]
                was[me] = corrupt.corrupt_text(looks, me, now, was[me])
                if not corrupt.many_times(looks):
                    skipped.moments([skipped.read_skips(each) for each in skip_cells])
                if tick >= 4 * 10:
                    costs.append((time.perf_counter() - start) * 1000)
            print(f"{fps} fps, {name}: {min(costs):.2f} to {max(costs):.2f} ms, a period is {1000 / fps:.1f} ms")


def rows_of(folder: Path) -> list[tuple]:
    """(the start of the take, the rows, the nominal period) of each camera."""
    found = []
    for path in sorted(folder.glob("take/synchronized_videos/*.csv")):
        read = sidecar_check.read(path)
        num, den = map(int, read.header["nominal_rate"].split("/"))
        found.append((int(read.header["take_start_host_ns"]), read.rows, S * den // num))
    return found


def corrupt_images(folder: Path) -> None:
    cameras = rows_of(folder)
    times = [[row.arrival_ns for row in rows if row.missing and row.source_frame_number is not None] for _, rows, _ in cameras]
    ends, period_ns = [max(row.arrival_ns or 0 for row in rows) for _, rows, _ in cameras], max(each[2] for each in cameras)
    for hubs in PLACES:
        hubs = hubs[:len(cameras)]
        print(folder.name, "hubs", hubs, "live", live(times, period_ns, max(ends), hubs), "report", report(times, period_ns, ends, hubs))


def skipped_images(folder: Path) -> None:
    clocks = [[row[1] for row in read_clock(path)] for path in sorted(folder.glob("clock-*.bin"))]
    cameras = []
    for start_ns, rows, _ in rows_of(folder):
        taken = [(row.source_frame_number, start_ns + row.arrival_ns) for row in rows if row.arrival_ns is not None]
        # the clock file of the camera has the arrival of each image, also of a replaced one
        arrivals = next((clock for clock in clocks if {at_ns for _, at_ns in taken[:20]} <= set(clock)), None)
        if arrivals is not None:
            cameras.append((taken, arrivals))
    if len(cameras) < 2:
        print(folder.name, "has fewer than two cameras with a clock file")
        return
    begin, end = min(taken[0][1] for taken, _ in cameras), max(taken[-1][1] for taken, _ in cameras)
    states, places = [skipped.SkippedImages() for _ in cameras], [0] * len(cameras)
    cells, of_take = [[0] * skipped.SKIP_CELLS for _ in cameras], skipped.TakeMoments(begin)
    on, texts, seen = False, 0, {}
    for tick in range(((end - begin) // S + 4) * len(cameras)):
        me, now = tick % len(cameras), begin + tick * S // len(cameras)
        taken, arrivals = cameras[me]
        while places[me] < len(taken) and taken[places[me]][1] <= now:
            states[me].add(*taken[places[me]], True)
            places[me] += 1
        found = states[me].look(arrivals[bisect_left(arrivals, now - corrupt.SPAN_NS):bisect_right(arrivals, now)])
        skipped.write_skips(cells[me], *found, 0)
        looks = [skipped.read_skips(each) for each in cells]
        moments = skipped.moments(looks)
        of_take.add(moments)
        was, on = on, skipped.skips_text(moments, now, on)
        texts += on and not was
        width = max(look.period_ns for look in looks) + corrupt.SPREAD_NS
        for at_ns in moments:
            seen[at_ns] = sum(any(late for skip_ns, late in look.skips if at_ns <= skip_ns <= at_ns + width) for look in looks)
    print(folder.name, f"{len(cameras)} cameras, {(end - begin) / 60 / S:.1f} min,",
          "moments (s, cameras with a late image)", [(round((at_ns - begin) / S, 1), late) for at_ns, late in seen.items()],
          f"live texts {texts}, moments of the take {of_take.count}")


if __name__ == "__main__":
    if sys.argv[1] == "chance":
        chance()
    if sys.argv[1] == "bad-cable":
        bad_cable()
    if sys.argv[1] == "look-time":
        look_time()
    for name in sys.argv[2:]:
        {"corrupt": corrupt_images, "skipped": skipped_images}[sys.argv[1]](Path(name))

# script-purpose: local-study (the clock line of saved runs of UVC cameras on the laptop of ADR-4WZX, ADR-Y81B)
"""Evidence of ADR-Y81B: the steps and the errors of the camera clock line, for the product and each candidate. It reads
saved text files only: no camera and no image. Python 3.13.18.

    uv run python -B decisions/scripts/measure_camera_clock_line.py <what> --takes <folder> --night <folder> --hub <folder>

`--takes`: the folder with `timestamps_*/l_ts/<camera>/main/meta.jsonl` (the SCR pairs of takes of 15 s).
`--night`: the folder of T-UNX-170 (`timing_files/N*/take/synchronized_videos/*.csv` and `*.buffers.jsonl`).
`--hub`: the folder of T-UNX-160 (`*.buffers.jsonl`).

`<what>`, and the folders that it needs:
- `r15` (takes): real SCR pairs. The reference is the highest line under all saved pairs of the take.
- `n30` (night): the real lines of the product in the 30 minutes of N4. The reference is a parabola through the 2 % earliest
  arrivals of each 60 s. (a) is put on those lines.
- `s30` (night): the same 30 minutes with made pairs: the image count is the clock, and the lateness of a pair is the real
  lateness of the arrival over the 4 ms grid of the USB transfers, times 0.35. The truth is exact.
- `jump` (takes): real lateness, and a jump of the camera clock each 20 s.
- `first` (takes): wrong pairs before the first line.
- `hub` (night, hub): the real corrupt images and their real wrong values, with good pairs as in `s30`.
- `lines` (night, hub): the lines that (b) builds from refused pairs that are wrong.
- `cost` (night): the time of one frame. `backward` (night): the stamps that go backward.
- `kept` (night): the stamps of the real night with corrupt images: did the product lose its line or give a wrong time?
Times are in us when no unit is given. It needs numpy for `n30`.
"""

import argparse
import collections
import json
import random
import statistics
import time
from pathlib import Path

from camera_clock_candidates import CANDIDATES, Refit

from skellycam.core.camera.capture.v4l2 import clock
from skellycam.core.camera.capture.v4l2.clock import _signed
from skellycam.core.camera.capture.v4l2.meta import GROUP_GAP_NS

MS, S, BASE = 1_000_000, 1_000_000_000, 10**12
TICKS = 0.12469  # for each ns: the clock of the camera that had the corrupt images
WINDOW_NS, WRONG_NS, GRID_NS, SCALE = 200 * MS, MS, 4 * MS, 0.35
ONE_LINE = ("today", "a", "b", "b2", "b3", "c", "c2")


def at(values, part):
    values = sorted(values)
    return values[min(len(values) - 1, int(part * len(values)))]


def shown(values, parts=(0.5, 0.99, 0.999, 1)):
    return " / ".join(f"{at(values, part) / 1e3:.1f}" for part in parts)


# ----- the saved files -----

def takes(folder):
    """(name, [(SCR clock, its ns, PTS, arrival, first SCR counted past its wrap)], all pairs) of each take."""
    for path in sorted(Path(folder).glob("timestamps_*/l_ts/*/main/meta.jsonl")):
        rows = [json.loads(line) for line in path.read_text().splitlines()][1:]
        if max(len(row.get("scr_pairs") or []) for row in rows) < 2:
            continue  # no SCR, or one block for each image: the open has the kind `driver`
        frames, every, ticks = [], [], None
        for row in rows:
            pairs = row["scr_pairs"]
            best = pairs[0]
            for pair in pairs[1:]:
                if pair[3] - best[3] >= GROUP_GAP_NS:
                    break
                best = pair
            counted = []
            for pair in pairs:
                ticks = pair[0] if ticks is None else ticks + _signed(pair[0] - ticks)
                counted.append((ticks, pair[3]))
            every += counted
            frames.append((best[0], best[3], row["uvc_eof_pts"], row["dq_host_ns"], counted[0][0], pairs[0][0]))
        if rows[0]["uvc_pts"] is not None and not milliseconds(frames):
            yield f"{path.parts[-5]}/{path.parts[-3][:9]}", frames, every


def milliseconds(frames) -> bool:
    """The PTS has another scale than the SCR: the open has the kind `driver`."""
    moved = [_signed(b[2] - a[2]) / (_signed(b[0] - a[0]) or 1) for a, b in zip(frames, frames[1:])]
    return not 0.8 < statistics.median(moved) < 1.2


def under(pairs):
    """The highest line that is under each pair, at the mean time: the edge of the lower hull."""
    pairs = sorted(pairs)
    x0, y0 = pairs[0]
    hull = []
    for x, y in ((x - x0, y - y0) for x, y in pairs):
        while len(hull) > 1 and ((hull[-1][0] - hull[-2][0]) * (y - hull[-2][1])
                                 <= (hull[-1][1] - hull[-2][1]) * (x - hull[-2][0])):
            hull.pop()
        hull.append((x, y))
    middle = sum(x - x0 for x, _ in pairs) / len(pairs)
    a, b = next((a, b) for a, b in zip(hull, hull[1:]) if b[0] >= middle)
    slope = (b[1] - a[1]) / (b[0] - a[0])
    return lambda ticks: y0 + a[1] + slope * (ticks - x0 - a[0])


def stamps(path):
    """(image number, arrival, stamp) of each row with a stamp."""
    rows = [line.split(",") for line in path.read_text().splitlines() if line[0].isdigit()]
    return [(int(row[1]), int(row[2]), int(row[3])) for row in rows if row[3] and int(row[3]) > 0]


def csv_files(night, step):
    return sorted(Path(night).glob(f"timing_files/{step}-*/take/synchronized_videos/*.csv"))


def long_takes(night):
    """(stamps, period, how far each interval is off) of the cameras of N4 whose interval is regular to 1 us."""
    for path in csv_files(night, "N4"):
        rows = stamps(path)
        period = statistics.median((b[2] - a[2]) / (b[0] - a[0]) for a, b in zip(rows, rows[1:]))
        off = [0] + [b[2] - a[2] - period * (b[0] - a[0]) for a, b in zip(rows, rows[1:])]
        if statistics.median(map(abs, off)) < 1000:
            yield rows, period, off


def lateness(rows, group=300):
    """How late each arrival is over the grid of the USB transfers. The grid drifts, so each 10 s follow it."""
    arrivals, out, phase = [row[1] for row in rows], [], None
    for index in range(0, len(arrivals), group):
        part = [arrival % GRID_NS for arrival in arrivals[index:index + group]]
        if phase is None:
            phase = max(range(0, GRID_NS, 50_000), key=lambda c: sum((x - c) % GRID_NS < 200_000 for x in part))
        else:
            phase = max(range(phase - 100_000, phase + 100_001, 10_000),
                        key=lambda c: sum((x - c) % GRID_NS < 100_000 for x in part))
        near = sorted((x - phase + GRID_NS // 4) % GRID_NS - GRID_NS // 4 for x in part)
        phase += near[len(near) // 50]
        out += [((x - phase + 200_000) % GRID_NS - 200_000) * SCALE for x in part]
    return out


def corrupt_starts(night, hub):
    """((step, run, camera, start, fps), how many images, {number: its saved buffers}) of each start with a corrupt image."""
    for path in sorted(Path(hub).glob("*.buffers.jsonl")) + sorted(Path(night).glob("*.buffers.jsonl")):
        saved, total = collections.defaultdict(lambda: collections.defaultdict(list)), collections.Counter()
        for line in path.read_text().splitlines():
            row = json.loads(line)
            key = row["part"], row["run"], row["camera"], row["start"], row["fps"]
            if row["kind"] == "counts":
                total[key] = max(total[key], row["images"])
            elif row["part_of"] in ("image", "piece"):
                saved[key][row["number"]].append(row)
        yield from ((key, total[key], images) for key, images in saved.items() if total[key] > 100)


def is_corrupt(buffers) -> bool:
    return any(b["flag"] or b["part_of"] == "piece" or not (b["start_mark"] and b["end_mark"]) for b in buffers)


def image_data(buffer):
    """The PTS values of a buffer that are image data: far from each other value of the buffer."""
    values = buffer["pts"]
    if buffer["part_of"] != "image" or len(values) < 3:
        return []
    return [v for i, v in enumerate(values)
            if not any(abs(_signed(v - other)) < 0.2 * S * TICKS for j, other in enumerate(values) if j != i)]


# ----- the runs -----

def replay(make, frames):
    """`frames`: (clock of the pair, ns, stamp of the camera, truth). Returns the errors, and the steps at the fits."""
    model, errors, steps, last, fits = make(), [], [], None, 0
    for stc, ns, pts, truth in frames:
        model.add(stc, ns)
        value = model.to_ns(pts)
        if value is None:
            last = None
            continue
        error = value - truth
        errors.append((ns, abs(error)))
        if last is not None and model.fits != fits:
            steps.append(abs(error - last))
        last, fits = error, model.fits
    return errors, steps


def r15(folders):
    data = []
    for _, frames, every in takes(folders.takes):
        line = under(every)
        data.append([(stc, ns, pts, line(ticks + _signed(pts - first))) for stc, ns, pts, _, ticks, first in frames])
    print(len(data), "takes. 50 % / 99 % / 99.9 % / largest")
    for name, make in CANDIDATES.items():
        found = [replay(make, frames) for frames in data]
        young = [e for (errors, _), frames in zip(found, data) for ns, e in errors if ns - frames[0][1] < 10 * S]
        print(f"{name:9} error {shown([e for errors, _ in found for _, e in errors])} | first 10 s {shown(young)}"
              f" | step {shown([s for _, steps in found for s in steps])}")


def n30(folders):
    import numpy as np
    found, group = collections.defaultdict(list), 1800
    for rows, period, off in long_takes(folders.night):
        x = [row[0] - rows[0][0] for row in rows]
        y = [row[2] - rows[0][2] - period * n for row, n in zip(rows, x)]
        arrival = [row[1] - rows[0][2] - period * n for row, n in zip(rows, x)]
        cuts, index = [0], 2
        while index < len(off):  # a new fit is one time in each 30 or 31 images
            cut = abs(off[index] - off[index - 1]) > 60
            cuts += [index] if cut else []
            index += 25 if cut else 1
        begins = range(0, len(rows) - group + 1, group)
        floor = np.polyfit([(x[i] + group / 2) / 1e4 for i in begins], [at(arrival[i:i + group], 0.02) for i in begins], 2)
        truth = np.polyval(floor, np.array(x) / 1e4)
        truth = truth + float(np.median(np.array(y) - truth))  # the arrivals give no absolute offset
        blended, old = list(y), None
        for a, b in zip(cuts, [*cuts[1:], len(rows)]):
            if old is not None:
                for i in range(a, b):
                    weight = min(1.0, (x[i] - old[0]) * period / 1e9)
                    blended[i] = (old[1] + old[2] * (x[i] - old[0])) * (1 - weight) + y[i] * weight
            slope = np.polyfit(x[a:b], y[a:b], 1)[0] if b - a > 3 else 0.0
            old = x[b - 1], blended[b - 1], slope
        for name, line in (("today", y), ("a", blended)):
            found[name, "error"] += np.abs(np.array(line) - truth).tolist()
            moved = np.diff(line)
            found[name, "step"] += [float(np.abs(moved[i - 1:i + 30] - moved[i - 2]).max() if name == "a"
                                          else abs(moved[i - 1] - moved[i - 2])) for i in cuts[1:]]
    for name in ("today", "a"):
        print(f"{name:9} {len(found[name, 'error'])} stamps, error {shown(found[name, 'error'])}"
              f" | {len(found[name, 'step'])} fits, step {shown(found[name, 'step'])}")


def s30(folders):
    data = []
    for rows, period, _ in long_takes(folders.night):
        truths = [(row[0] - rows[0][0]) * period for row in rows]
        data.append([(int(t * TICKS) % clock.WRAP, BASE + int(t + late), int(t * TICKS) % clock.WRAP, BASE + t)
                     for t, late in zip(truths, lateness(rows))])
    for name in ("today", "a", "a2", "b", "b2", "c", "c2", "window60"):
        found = [replay(CANDIDATES[name], frames) for frames in data]
        print(f"{name:9} error {shown([e for errors, _ in found for _, e in errors])}"
              f" | step {shown([s for _, steps in found for s in steps])}")


def jump(folders):
    late = []
    for _, frames, every in takes(folders.takes):
        line = under(every)
        late.append([ns - line(ticks + _signed(stc - first)) for stc, ns, _, _, ticks, first in frames])
    sizes = {"random": None, "3 s": 3 * S, "60 ms": 60 * MS, "5 ms": 5 * MS}
    for fps, (what, size), name in ((f, w, n) for f in (30, 120) for w in sizes.items() for n in ONE_LINE):
        rng, gone, wrong = random.Random(7), [], []
        for delays in late:
            model, shift, since, bad = CANDIDATES[name](), 0.0, None, 0
            for i in range(60 * fps):
                t = i * 1e9 / fps
                if i and i % (20 * fps) == 0:
                    shift += rng.uniform(1e9, 33e9) if size is None else size * (1 if (i // (20 * fps)) % 2 == 0 else -1)
                    since, bad = t, 0
                stc, ns = int((t + shift) * TICKS) % clock.WRAP, BASE + int(t + delays[i % len(delays)])
                model.add(stc, ns)
                value = model.to_ns(stc)
                if value is None or not ns - WINDOW_NS <= value <= ns + 33 * MS:
                    continue
                if abs(value - BASE - t) > WRONG_NS:
                    bad += 1
                elif since is not None:
                    gone.append((t - since) / 1e6)
                    wrong.append(bad)
                    since = None
        print(f"{fps} fps, jump {what:6} {name:5} ms with no right stamp: median {at(gone, .5):.0f}, longest {max(gone):.0f}"
              f" | wrong stamps for each jump: median {at(wrong, .5)}, most {max(wrong)}")


def first(folders):
    data = [(frames, under(every)) for _, frames, every in takes(folders.takes)]
    for near, count, name in ((x, k, n) for x in (False, True) for k in (0, 1, 3, 8) for n in ("today", "c", "c2")):
        right = wrong = none = 0
        for (frames, line), seed in ((d, s) for d in data for s in range(4)):
            rate = (frames[-1][4] - frames[0][4]) / (frames[-1][1] - frames[0][1])
            rng, model = random.Random(seed), CANDIDATES[name]()
            places = set(rng.sample(range(2, 29), count))
            for i, (stc, ns, pts, arrival, ticks, begin) in enumerate(frames):
                if i in places:
                    value = stc + int(rng.uniform(-0.5e9, 0.5e9) * rate) if near else rng.getrandbits(32)
                    model.add(value % clock.WRAP, ns)
                    continue
                model.add(stc, ns)
                value = model.to_ns(pts)
                if value is None or not arrival - WINDOW_NS <= value <= arrival:
                    none += 1
                elif abs(value - line(ticks + _signed(pts - begin))) > WRONG_NS:
                    wrong += 1
                else:
                    right += 1
        print(f"{count} wrong pairs {'0.5 s or less off' if near else 'random':17} {name:5} right {right}, wrong {wrong}, none {none}")


def hub_frames(folders, mode):
    """(corrupt, clock of the pair, ns, truth) of each image of each start. No gate: a corrupt image gives its wrong value."""
    late = lateness(list(long_takes(folders.night))[1][0])
    starts = list(corrupt_starts(folders.night, folders.hub))
    pool = [v for _, _, images in starts for buffers in images.values() for b in buffers for v in image_data(b)]
    rng, at_ = random.Random(3), 0
    for key, count, images in starts:
        out = []
        for i in range(count):
            at_ += 1
            t, buffers = i * 1e9 / key[4], images.get(i, [])
            bad = is_corrupt(buffers) or (mode == "bursts of 60" and i % 250 >= 125 and i % 250 < 185)
            value = int(t * TICKS) % clock.WRAP
            if bad:
                value = ([v for b in buffers for v in image_data(b)] or [pool[rng.randrange(len(pool))]])[0]
            out.append((bad, value, BASE + int(t + late[at_ % len(late)]), BASE + t))
        yield out


def hub(folders):
    for mode in ("gate", "no gate", "bursts of 60"):
        data = list(hub_frames(folders, mode))
        print(f"{mode}: {len(data)} starts, {sum(map(len, data))} images")
        for name in ONE_LINE:
            right = wrong = none = 0
            for frames in data:
                model = CANDIDATES[name]()
                for bad, stc, ns, truth in frames:
                    if not bad or mode != "gate":
                        model.add(stc, ns)
                    if bad:
                        continue
                    value = model.to_ns(stc)
                    if value is None or not ns - WINDOW_NS <= value <= ns + 33 * MS:
                        none += 1
                    elif abs(value - truth) > WRONG_NS:
                        wrong += 1
                    else:
                        right += 1
            print(f"  {name:5} right {right}, wrong {wrong}, none {none}")


class Watched(Refit):
    """(b), which counts its lines from refused pairs of which more than a tenth are wrong."""

    def __init__(self):
        self.wrong, self.from_wrong, self.from_right = set(), 0, 0
        super().__init__()

    def _try(self, ns):
        before, times = self.refits, [n for _, n in self.refused]
        super()._try(ns)
        if self.refits != before:
            bad = sum(n in self.wrong for n in times) > len(times) / 10
            self.from_wrong += bad
            self.from_right += not bad


def lines(folders):
    pool = [v for _, _, images in corrupt_starts(folders.night, folders.hub)
            for buffers in images.values() for b in buffers for v in image_data(b)]
    print(len(pool), "real wrong values,", len(set(pool)), "different")
    forms = {"random": lambda rng, c, i, g: rng.getrandbits(32), "real": lambda rng, c, i, g: rng.choice(pool),
             "constant": lambda rng, c, i, g: c, "a slow even counter": lambda rng, c, i, g: c + 7 * i,
             "the rate of the camera, 1 % off": lambda rng, c, i, g: c + int(1.01 * g)}
    for what, form in forms.items():
        built = 0
        for seed in range(60):
            rng, model = random.Random(seed), Watched()
            begin = rng.getrandbits(32)
            for i in range(900):
                t = i * 33.4e6
                ns, good = BASE + int(t + rng.random() * 3e5), int(t * TICKS)
                if i >= 150:
                    model.wrong.add(ns)
                model.add((good if i < 150 else form(rng, begin, i, good)) % clock.WRAP, ns)
            built += model.from_wrong
        print(f"{what}: 60 runs of 750 wrong pairs, {built} lines from wrong pairs")
    for mode in ("no gate", "bursts of 60"):
        bad = good = 0
        for frames in hub_frames(folders, mode):
            model = Watched()
            for corrupt, stc, ns, _ in frames:
                if corrupt:
                    model.wrong.add(ns)
                model.add(stc, ns)
            bad, good = bad + model.from_wrong, good + model.from_right
        print(f"the corrupt runs, {mode}: {bad} lines from wrong pairs, {good} from right ones")


def cost(folders):
    late = lateness(list(long_takes(folders.night))[1][0])
    for fps, name in ((f, n) for f in (30, 120, 240) for n in CANDIDATES):
        runs = []
        for _ in range(3):
            model, times = CANDIDATES[name](), []
            for i in range(min(len(late), (70 if name == "window60" else 20) * fps)):
                t = i * 1e9 / fps
                stc, ns = int(t * TICKS) % clock.WRAP, BASE + int(t + late[i])
                begin = time.perf_counter_ns()
                model.add(stc, ns)
                model.to_ns(stc)
                times.append(time.perf_counter_ns() - begin)
            runs.append((statistics.mean(times), max(times)))
        print(f"{fps} fps {name:9} mean {min(r[0] for r in runs) / 1e3:.1f}, longest {min(r[1] for r in runs) / 1e3:.0f}")


def backward(folders):
    count = back = 0
    least = []
    for path in (path for step in ("N1", "N2", "N3", "N4", "N6") for path in csv_files(folders.night, step)):
        rows = stamps(path)
        moved = [b[2] - a[2] for a, b in zip(rows, rows[1:])]
        count, back = count + len(rows), back + sum(m <= 0 for m in moved)
        least.append(min(moved))
    print(f"{count} stamps, {back} not later than the one before, least interval {min(least) / 1e6:.2f} ms")


def kept(folders):
    missing = sum(line[0].isdigit() for path in csv_files(folders.night, "N4") for line in path.read_text().splitlines())
    missing -= sum(len(stamps(path)) for path in csv_files(folders.night, "N4"))
    starts, lost, images, outside = set(), set(), 0, 0
    for path in sorted(Path(folders.night).glob("*.buffers.jsonl")):
        seen = set()
        for row in map(json.loads, path.read_text().splitlines()):
            if row["kind"] != "buffer" or not row["pts"] or is_corrupt([row]):
                continue
            key = row["part"], row["run"], row["camera"], row["start"]
            starts.add(key)
            if row["camera_ns"] is None:
                lost |= {key} & seen
                continue
            seen.add(key)
            images += 1
            outside += not row["arrival_ns"] - WINDOW_NS <= row["camera_ns"] <= row["arrival_ns"]
    print(f"N4: {missing} images with no stamp. Corrupt runs: {len(starts)} starts, {len(lost)} lost the line;"
          f" {images} good images with a line, {outside} outside the window")


def main():
    runs = {f.__name__: f for f in (r15, n30, s30, jump, first, hub, lines, cost, backward, kept)}
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=runs)
    for folder in ("--takes", "--night", "--hub"):
        parser.add_argument(folder)
    folders = parser.parse_args()
    runs[folders.what](folders)


if __name__ == "__main__":
    main()

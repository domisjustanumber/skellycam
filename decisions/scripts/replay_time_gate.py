# script-purpose: local-study (a gate that keeps the count and skips late frames: replay of recorded arrivals)
"""Replays arrivals of replay_gate_arrivals.py, and made-up cameras, through the gate of today and the time gate.

Run: python replay_time_gate.py <arrivals.json> [...]. The frame times of a real run come from `line`. The time gate uses
`Clock` only: it knows only the frames that came before. A clock reads the sample time or the arrival time of Windows.
The first 3 s of each run do not count in the results."""
import json
import math
import random
import statistics
import sys
from collections import deque
from concurrent.futures import ProcessPoolExecutor

MS = 1_000_000
DELIVERY = 16 * MS  # Windows gives USB frames on this grid


def line(log, column):
    """The steady time of each frame: a line through the times of the frames within 1 s, on the earliest of them."""
    out, n = [], len(log)
    near = max(10, int(1e9 / ((log[-1][1] - log[0][1]) / n)))
    for middle in range(0, n, 10):
        a, b = max(0, middle - near), min(n, middle + near)
        ks, ys = range(a, b), [f[column] - log[a][column] for f in log[a:b]]
        mk, my = sum(ks) / (b - a), sum(ys) / (b - a)
        slope = sum((k - mk) * (y - my) for k, y in zip(ks, ys)) / sum((k - mk) ** 2 for k in ks)
        low = min(y - my - slope * (k - mk) for k, y in zip(ks, ys))
        out += [log[a][column] + my + slope * (k - mk) + low for k in range(middle, min(n, middle + 10))]
    return out


class Clock:
    """The live clock: the period from the last 4 s of arrivals, the offset from the earliest arrival of the last 2 s."""

    def __init__(self, period):
        self.period, self.log, self.since, self.fed = period, deque(), None, 0
        self.nominal, self.recent = period, deque()

    def feed(self, k, t):
        self.recent.append(t)
        while t - self.recent[0] > 2000 * MS:
            self.recent.popleft()
        if self.log and t - self.log[-1][1] > 2 * DELIVERY + self.period:  # a stall: start again
            self.log.clear()
            self.since = None
        self.since = self.since or t
        self.log.append((k, t))
        while t - self.log[0][1] > 4000 * MS:
            self.log.popleft()
        self.fed += 1
        if self.fed % 30 == 0 and t - self.log[0][1] > 1500 * MS:
            k0, t0 = self.log[0]
            mx = sum(x - k0 for x, _ in self.log) / len(self.log)
            my = sum(y - t0 for _, y in self.log) / len(self.log)
            self.period = (sum((x - k0 - mx) * (y - t0 - my) for x, y in self.log)
                           / sum((x - k0 - mx) ** 2 for x, _ in self.log))
        if self.fed % 10 == 0 and t - self.since > 1000 * MS:
            new = self._low(k, t, 0, 500)
            if abs(new - self._low(k, t, 500, 2000, new)) > 0.6 * self.period:  # the USB lost a frame: start again
                while t - self.log[0][1] > 400 * MS:
                    self.log.popleft()
                self.since = self.log[0][1]
        self.offset, self.k = self._low(k, t, 0, 2000), k

    def _low(self, k, t, newest, oldest, default=None):
        return min((y - self.period * (x - k) for x, y in self.log if newest * MS <= t - y < oldest * MS), default=default)

    def time(self, k):
        return self.offset + (k - self.k) * self.period

    @property
    def ready(self):
        return bool(self.log) and self.log[-1][1] - self.since > 500 * MS and self.rate_good

    @property
    def rate_good(self):
        """The frames of the last 2 s come within 3 % of the rate of the group."""
        if len(self.recent) < 2:
            return False
        span = self.recent[-1] - self.recent[0]
        return span > 1500 * MS and abs(span / (len(self.recent) - 1) / self.nominal - 1) < 0.03


def run(job):
    _, logs, fps, times, pause, size_ms, by_time, feed = job
    cameras = range(len(logs))
    size = math.ceil(fps * size_ms / 1000) + 1
    start, end = max(log[0][1] for log in logs), min(log[-1][1] for log in logs)
    settled, stop, go = start + 3000 * MS, start + 10_000 * MS, start + 10_096 * MS
    arrived = [next(i for i, f in enumerate(log) if f[1] >= start) for log in logs]
    clocks, place, given = [Clock(1e9 / fps) for _ in logs], [[] for _ in logs], [[] for _ in logs]
    lost, skipped, free, skip_round, waits, pace, now = [0] * len(logs), [0] * len(logs), [start] * len(logs), {}, [], 0, start
    while now < end:
        for i in cameras:
            while arrived[i] < len(logs[i]) and logs[i][arrived[i]][1] <= now:
                place[i].append(arrived[i])
                clocks[i].feed(arrived[i], logs[i][arrived[i]][feed])
                arrived[i] += 1
                room = size if not by_time or all(c.rate_good for c in clocks) else 1
                lost[i] += (now > settled) * max(0, len(place[i]) - room)
                place[i] = place[i][-room:]
        if pause and stop < now < go:
            now += MS // 10
            continue
        if pause and go <= now < go + MS // 10:
            place = [waiting[-1:] for waiting in place]
        counts = [len(g) for g in given]
        for i in cameras:
            if free[i] > now:
                continue
            if counts[i] > min(counts):
                free[i] = now + MS
                continue
            if not place[i]:
                continue
            k = place[i].pop(0)
            if by_time and min(counts) and all(c.ready for c in clocks) and skip_round.get(i) != counts[i]:
                slowest = max(cameras, key=lambda j: clocks[j].period)
                if clocks[slowest].period > clocks[pace].period * 1.0002:
                    pace = slowest
                period, last = clocks[pace].period, min(counts[i], counts[pace]) - 1
                at = [clocks[j].time(given[j][last]) for j in cameras]
                late = at[pace] - at[i] > period / 2 + MS / 2 if i != pace else max(at) - at[pace] > period + MS / 2
                if late:
                    skip_round[i] = counts[i]  # one skip in a round
                    skipped[i] += now > settled
                    if not place[i]:
                        continue
                    k = place[i].pop(0)
            if now > settled:
                waits.append((now - logs[i][k][1]) / MS)
            given[i].append(k)
            free[i] = now + 7 * MS // 10
        now += MS // 10
    apart = []
    for at in [times] if times else [[line(log, 0) for log in logs], [line(log, 1) for log in logs]]:
        groups = [[at[i][k] for i, k in enumerate(group)] for group in zip(*given)]
        gaps = sorted((max(g) - min(g)) / MS for g in groups if min(g) > settled)
        apart.append(f"{statistics.mean(gaps):.1f} (p99 {gaps[int(len(gaps) * .99)]:.1f})")
    return lost, skipped, len(gaps), " / ".join(apart), statistics.mean(waits)


def made_up(fps, kind):
    """Three cameras with chosen periods and phases, delivered on the grid of Windows. `kind` adds one fault."""
    random.seed(fps)
    logs, times = [], []
    for i, rate in enumerate((fps * .9995, fps * 1.0002, fps * 1.0007)):
        period, phase, arrival, log, true = 1e9 / rate, random.random() * 1e9 / rate, 0, [], []
        for k in range(int(40 * rate)):
            t = phase + k * period
            arrival = max(arrival + MS // 50, (int(t // DELIVERY) + 1) * DELIVERY + random.randint(0, 9 * MS // 10))
            gone = i == 1 and (kind == "lost frames" and k % 157 == 0 or kind == "stall 1 s" and 15e9 < t < 16e9)
            if not gone:
                log.append((t + 1e10, arrival + 10 ** 10))
                true.append(t + 1e10)
        logs.append(log)
        times.append(true)
    return f"made up, {fps} fps, 3 cameras, {kind}", logs, fps, times, kind == "pause 96 ms"


def real(path):
    for r in json.load(open(path)):
        logs, fps = r["logs"], r["fps"]
        rates = [(len(log) - 1) * 1e9 / (log[-1][1] - log[0][1]) for log in logs]
        good = [log for log, rate in zip(logs, rates) if abs(rate / fps - 1) < .03]
        yield f"real, {fps} fps, {len(logs)} cameras", logs, fps, None, False
        if len(good) < len(logs):
            yield f"real, {fps} fps, the {len(good)} at the rate", good, fps, None, False


if __name__ == "__main__":
    runs = [job for path in sys.argv[1:] for job in real(path)]
    runs += [made_up(fps, kind) for fps in (30, 60, 120, 200) for kind in ("no fault", "lost frames", "stall 1 s", "pause 96 ms")]
    with ProcessPoolExecutor(8) as pool:
        for label, size_ms, by_time, feed in (("today", 0, False, 1), ("a longer place only", 16, False, 1),
                                              ("time gate, arrival clock", 16, True, 1), ("time gate, sample clock", 16, True, 0)):
            print(f"== {label}   (apart: by sample time / by arrival)")
            for job, (lost, skipped, n, apart, wait) in zip(runs, pool.map(run, [(*r, size_ms, by_time, feed) for r in runs])):
                print(f"  {job[0]:38} lost {lost} skipped {skipped} of {n}; apart {apart} ms; wait {wait:.1f} ms")

# script-purpose: local-study (a gate that keeps the count and skips late frames: replay of recorded arrivals)
"""Replays arrivals of replay_gate_arrivals.py, and made-up cameras, through the gate of today and the time gate.

Run: python replay_time_gate.py <arrivals.json> [...]. The frame times of a real run come from a line through the sample
times of the whole run (`line`). The time gate uses `Clock` only: it knows only the frames that came before.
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


def line(log):
    n, first = len(log), log[0][0]
    ys = [f[0] - first for f in log]
    mx, my = (n - 1) / 2, sum(ys) / n
    slope = sum((x - mx) * (y - my) for x, y in enumerate(ys)) / sum((x - mx) ** 2 for x in range(n))
    low = min(y - (my + slope * (x - mx)) for x, y in enumerate(ys))
    return [first + my + slope * (x - mx) + low for x in range(n)]


class Clock:
    """The live clock: the period from the last 4 s of arrivals, the offset from the earliest arrival of the last 2 s."""

    def __init__(self, period):
        self.period, self.log, self.since, self.fed = period, deque(), None, 0

    def feed(self, k, t):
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
        return bool(self.log) and self.log[-1][1] - self.since > 500 * MS


def run(job):
    _, logs, fps, times, pause, size_ms, by_time = job
    cameras = range(len(logs))
    size = math.ceil(fps * size_ms / 1000) + 1
    times = times or [line(log) for log in logs]
    start, end = max(log[0][1] for log in logs), min(log[-1][1] for log in logs)
    settled, stop, go = start + 3000 * MS, start + 10_000 * MS, start + 10_096 * MS
    arrived = [next(i for i, f in enumerate(log) if f[1] >= start) for log in logs]
    clocks, place, given = [Clock(1e9 / fps) for _ in logs], [[] for _ in logs], [[] for _ in logs]
    lost, skipped, free, skip_round, waits, pace, now = [0] * len(logs), [0] * len(logs), [start] * len(logs), {}, [], 0, start
    while now < end:
        for i in cameras:
            while arrived[i] < len(logs[i]) and logs[i][arrived[i]][1] <= now:
                place[i].append(arrived[i])
                clocks[i].feed(arrived[i], logs[i][arrived[i]][1])
                arrived[i] += 1
                if len(place[i]) > size:
                    place[i].pop(0)
                    lost[i] += now > settled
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
    groups = [[times[i][k] for i, k in enumerate(group)] for group in zip(*given)]
    apart = sorted((max(g) - min(g)) / MS for g in groups if min(g) > settled)
    return lost, skipped, len(apart), statistics.mean(apart), apart[int(len(apart) * .99)], statistics.mean(waits)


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


if __name__ == "__main__":
    runs = [(f"real, {r['fps']} fps, {len(r['logs'])} cameras", r["logs"], r["fps"], None, False)
            for path in sys.argv[1:] for r in json.load(open(path)) if r["fps"] != 200]  # 200: one camera only
    runs += [made_up(fps, kind) for fps in (30, 60, 120, 200) for kind in ("no fault", "lost frames", "stall 1 s", "pause 96 ms")]
    with ProcessPoolExecutor(6) as pool:
        for label, size_ms, by_time in (("today", 0, False), ("a longer place only", 16, False), ("time gate", 16, True)):
            print(f"== {label}")
            for job, (lost, skipped, n, mean, p99, wait) in zip(runs, pool.map(run, [(*r, size_ms, by_time) for r in runs])):
                print(f"  {job[0]:42} lost {lost} skipped {skipped} of {n}; apart {mean:.1f} ms, p99 {p99:.1f}; wait {wait:.1f} ms")

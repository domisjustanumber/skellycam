# script-purpose: local-study (who pauses under a load of the main process: the camera loop or the thread that watches it)
"""The pause of the loop passes of `test_stall_watch.py`, measured from three places in the same run (ADR-ETS3).

One call makes one run. It does the steps of `_under_load_run` of `skellycam/tests/capture/test_stall_watch.py`: two
fake cameras stream for 12 s on the real clock while four threads of the main process run Python with no pause. No
real camera opens. Three clocks watch each camera. On Linux `perf_counter` is one clock for all processes.

- `loop`: the camera loop itself notes the time at the start and at the end of each pass (`CameraLoop._pass`), in its
  own process. This is the truth.
- `outside`: a process with no load polls `alive_count` each 2 ms.
- `inside`: the `AliveWatcher` of the test file, a thread of the loaded main process, polls `alive_count` each 2 ms. The
  test measured this way before ADR-ETS3.

Each value is the longest time with no new pass, in s, in the 12 s of the load. `inside_poll` and `outside_poll` are
the longest times between two polls of the watcher. `in_gap` is for the longest pause that `inside` saw: the passes
that the loop made in that time, by its own notes.

Controls: `--load 0` runs no load threads. `--switch-ms M` sets the time after which a thread of the main process
must give the GIL to a waiting thread (`sys.setswitchinterval`, 5 ms when not given). `--suspend S` stops the process of the first camera for S seconds (SIGSTOP,
then SIGCONT) in the middle of the run, so that a real pause is in the run.

Run from the repository root, one line of JSON for each run:

    uv run python decisions/scripts/measure_pause_under_load.py --workers process --out <folder outside git>
"""

import argparse
import dataclasses
import json
import multiprocessing
import os
import signal
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pytest

from skellycam.tests.capture.capture_session import CaptureApp, StateWatcher, ready_app_steps
from skellycam.tests.capture.fake_source import FakeScript, FakeSource, FakeSourceFactory
from skellycam.tests.capture.test_stall_watch import WARM_UP, AliveWatcher, busy, no_camera_ended, status_of

RUN_S = 12.0


def note_passes(folder):
    """Patch the camera loop of this process: it notes each pass, and writes the notes when its source closes."""
    from skellycam.core.camera.capture.camera_loop import CameraLoop

    if getattr(CameraLoop, "noted", False):
        return
    CameraLoop.noted = True
    one_pass, close, notes = CameraLoop._pass, FakeSource.close, {}

    def noted_pass(loop):
        start = time.perf_counter_ns()
        try:
            one_pass(loop)
        finally:
            notes.setdefault(loop.camera_id, []).append((start, time.perf_counter_ns()))

    def noted_close(source, *args, **kwargs):
        np.save(Path(folder) / f"passes_{source.camera_id}.npy", np.array(notes.get(source.camera_id, []), dtype=np.int64))
        return close(source, *args, **kwargs)

    CameraLoop._pass, FakeSource.close = noted_pass, noted_close


@dataclasses.dataclass
class NotingFactory(FakeSourceFactory):
    folder: str = ""

    def __call__(self, config):
        note_passes(self.folder)
        return super().__call__(config)


class NotingWatcher(AliveWatcher):
    """The loop of `AliveWatcher`, which also keeps each poll: (time before the read, count, time after the read)."""

    def _run(self):
        self.polls = []
        while not self._stop.is_set():
            before = time.perf_counter()
            count = self.status.alive_count.value
            now = time.perf_counter()
            if count != self.count:
                self.max_gap = max(self.max_gap, now - self.last_change)
                self.count, self.last_change = count, now
            self.polls.append((before, count, now))
            time.sleep(0.002)


def observe(counters, ready, stop, folder):
    """The process with no load: one thread polls the counters of all cameras each 2 ms."""
    polls = []
    ready.set()
    while not stop.value:
        polls.append((time.perf_counter(), *(counter.value for counter in counters.values())))
        time.sleep(0.002)
    np.save(Path(folder) / "outside.npy", np.array(polls))


def longest(times, start, end):
    """(longest time between two of `times`, the two times), from `start` to `end`; the two ends count as times."""
    times = np.asarray(times)
    inner = np.concatenate([[start], times[(times > start) & (times < end)], [end]])
    index = int(np.argmax(np.diff(inner)))
    return float(inner[index + 1] - inner[index]), float(inner[index]), float(inner[index + 1])


def changes(times, counts):
    """The times at which a poll saw a new count."""
    return np.asarray(times)[1:][np.diff(np.asarray(counts)) != 0]


def one_run(args, folder):
    with pytest.MonkeyPatch.context() as monkeypatch:
        factory = NotingFactory([FakeScript(), FakeScript()], warm_up_frames=WARM_UP, folder=str(folder))
        if args.workers == "thread":
            from skellycam.core.camera.capture import rate_check
            monkeypatch.setattr(rate_check, "WARM_UP_FRAMES", WARM_UP)
        app = CaptureApp(monkeypatch, factory, workers=args.workers)
        try:
            ready_app_steps(app)
            ids = factory.camera_ids
            counters = {cid: status_of(app, cid).alive_count for cid in ids}
            ready, done = multiprocessing.Event(), multiprocessing.Value("b", False, lock=False)
            observer = multiprocessing.Process(target=observe, args=(counters, ready, done, str(folder)), daemon=True)
            observer.start()
            assert ready.wait(30)
            states = {cid: StateWatcher(app, cid) for cid in ids}
            inside = {cid: NotingWatcher(status_of(app, cid)) for cid in ids}
            stop = threading.Event()
            load = [threading.Thread(target=busy, args=(stop,), daemon=True) for _ in range(args.load)]
            start = time.perf_counter()
            for thread in load:
                thread.start()
            if args.suspend:
                pid = app.worker(ids[0]).worker.pid
                # its own process sends the signals, so the load of this process does not stretch the pause
                multiprocessing.Process(target=suspend, args=(pid, RUN_S / 2, args.suspend), daemon=True).start()
            time.sleep(RUN_S)
            end = time.perf_counter()
            stop.set()
            for thread in load:
                thread.join(5)
            for watcher in [*states.values(), *inside.values()]:
                watcher.stop()
            done.value = True
            observer.join(10)
            ended, last = no_camera_ended(states), {cid: app.state(cid) for cid in ids}
        finally:
            app.close()
    outside = np.load(folder / "outside.npy")
    cameras = {}
    for column, cid in enumerate(ids, start=1):
        passes = np.load(folder / f"passes_{cid}.npy") / 1e9
        polls = np.array(inside[cid].polls)
        gap, gap_from, gap_to = longest(changes(polls[:, 2], polls[:, 1]), start, end)
        in_window = (passes[:, 0] > start) & (passes[:, 0] < end)
        cameras[cid] = dict(
            loop=round(longest(passes[:, 0], start, end)[0], 3),
            outside=round(longest(changes(outside[:, 0], outside[:, column]), start, end)[0], 3),
            inside=round(gap, 3), test_gap=round(inside[cid].max_gap, 3),
            longest_pass=round(float((passes[in_window, 1] - passes[in_window, 0]).max()), 3),
            passes=int(in_window.sum()),
            in_gap=int(((passes[:, 0] > gap_from) & (passes[:, 0] < gap_to)).sum()),
            inside_poll=round(longest(polls[:, 0], start, end)[0], 3),
            inside_polls=int(((polls[:, 0] > start) & (polls[:, 0] < end)).sum()))
    return dict(cameras=cameras, outside_poll=round(longest(outside[:, 0], start, end)[0], 3), ended=ended, states=last)


def suspend(pid, after_s, seconds):
    time.sleep(after_s)
    os.kill(pid, signal.SIGSTOP)
    try:
        time.sleep(seconds)
    finally:
        os.kill(pid, signal.SIGCONT)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workers", choices=["thread", "process"], default="process")
    parser.add_argument("--load", type=int, default=4, help="the threads of the main process that run Python")
    parser.add_argument("--suspend", type=float, default=0.0, help="stop the first camera process for this time in s")
    parser.add_argument("--switch-ms", type=float, default=0.0, help="the switch interval of the GIL of the main process")
    parser.add_argument("--out", type=Path, required=True, help="a folder outside git for the raw notes")
    args = parser.parse_args()
    if args.suspend and args.workers == "thread":
        parser.error("--suspend needs --workers process: a THREAD worker has no process of its own")
    if args.switch_ms:
        sys.setswitchinterval(args.switch_ms / 1000)
    folder = args.out / time.strftime("%H%M%S")
    folder.mkdir(parents=True)
    load_before = os.getloadavg()
    result = one_run(args, folder)
    print("RESULT " + json.dumps(dict(at=folder.name, workers=args.workers, load=args.load, suspend=args.suspend,
                                      switch_ms=args.switch_ms,
                                      loadavg=[round(v, 2) for v in load_before], **result)))


if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    main()

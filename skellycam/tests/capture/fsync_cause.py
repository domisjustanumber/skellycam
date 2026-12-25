"""The step C7 of T-UNX-221 (specs/unix-capture.md 6.3, ADR-8G0Z): is the `fsync` of the recorder the cause of the corrupt images that hit all four
cameras at the same moment? `corrupt_cause_run.py` runs the parts. This module changes the writer in the camera processes, and it finds the result.

**Why this question.** In C4 and C5, 21 moments hit all four cameras, all in the 12 parts with a recording. 19 of them lie in one window of 40 ms of a
clock with a period of 1.0037 s. Only a recording has this clock. The recorder calls `fsync` once a second for each camera. No run logged these calls.

**The parts.** 9 parts in turn, A W N A W N A W N, each up to 12 minutes with the modes of F4. Each part records to the disk, and each recording has all
checks of its images and then goes.

- A: as now. Each second an `fsync` of the image file, then one of the row file.
- W: as A, and after each image the writer calls `sync_file_range` with `SYNC_FILE_RANGE_WRITE` on the whole pages that are new in the file. The kernel then
  starts to write them at once, and the `fsync` finds little left. The pages stay in the file memory, as in A. `posix_fadvise` with `POSIX_FADV_DONTNEED` is not
  used: on pages that the kernel writes just then, it makes all processors do extra work.
- N: no `fsync` each second, only the one at the end. **The kernel still writes in waves:** each 5 s it writes the data that is older than 30 s, and it writes
  earlier when 10 % of the memory waits. So N has fewer and larger waves, and not none.

**The proof of each arm.** For each camera the row of the part has the number of `fsync` calls each second, those that were left out, and the
`sync_file_range` calls and their errors. A part with other numbers than its arm asks for does not count, also with errors in more than 1 % of the calls. An
error of such a call does not end the recording. The start and the end of each `fsync` (monotonic ns) stay in
memory in the part, and then go to `fsync-<start>-<camera>.json` of the part.

**What the result has.**

- Moments of all four cameras with no pause beside them. All other corrupt images are counted apart: beside a pause of the cameras (3 or more of them wait 15 ms
  or more for the rest of an image), also when all four are corrupt, and with no pause. These are another fault, which also comes with no recording.
- Lone late stamps. The driver gives a buffer its time when its first packet comes, on a grid of 4 ms. A stamp that is 0.35 to 2 ms late shows
  that the computer or the USB controller was late. More than 4 of them within 0.7 s before and after are left out. There are about 60 for each moment.
- The clock of these stamps near 1 s, and near 5 s for the waves of the kernel. The share is the part of the stamps in the best window of 4 % of the best
  period. The moments are left out of the fit. "A clock": the share is 1.5 times or more the share that random times give, and there are 30 stamps or more. The parts D of C5 had a weak clock with 14 to 28 stamps, and no moment of four cameras.
  A clock near 1 s also gives a weak one near 5 s, so the second one tells something only without the first.
- The moments and the late stamps against the `fsync` times.

**What each result means, written before the run.** An arm is clean when none of its 3 parts has a moment of four cameras or a clock near 1 s. It is not
clean when it has such a moment, or the clock in 2 or more parts.

- N clean and W clean: the wave of data at the `fsync` is the cause, and not each large wave, because N has larger waves of the kernel.
- N clean and W not clean: the flush or the journal of the `fsync` itself, and not the amount of data.
- N not clean: not the `fsync` alone. With a clock near 5 s in N, the waves of the kernel can be the cause: look there first.
- A not clean is needed for each answer. If A is clean, or if an arm has fewer than 3 whole parts that count, or if it is between the two, there is no answer.

**The limits.** Three parts for each arm are few. In C4 and C5, 3 of 12 parts with a recording had no moment. So a change that does nothing gives an arm
with no moment in about 1 of 60 runs, and more often if the evening gets quieter. The clock was there in 10 of 12 parts, so it is the stronger sign. A
clean arm shows that the fault is rare there, not that it is gone. It is one laptop, one SSD and one kernel.
"""

import ctypes
import json
import os
import time
from pathlib import Path

import numpy

from skellycam.tests.capture.fast_run import loop_of_this_call, read_clock

ARMS_OF_C7, PAGE = "AWN", os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
GRID_MS, LATE_MS, BURST_NS, MOST_IN_BURST, LONE_NS = 4.0, 0.35, 0.7e9, 4, 50e6
PAUSE_NS, NEAR_A_PAUSE_NS, BEFORE_A_FLAG_NS = 15e6, 80e6, 3e6  # the loss comes some ms before the end of the first flagged buffer
CLOCKS = {"1 s": (0.995, 1.0085, 0.00002), "5 s": (4.95, 5.15, 0.0002)}  # the first and the last period, and the step, in s
CLOCK_FACTOR, LEAST_STAMPS, LEAST_PARTS = 1.5, 30, 3
SYNC_FILE_RANGE_WRITE, MOST_ERRORS = 2, 0.01  # linux/fs.h; the share of the calls
KINDS = ("all_cameras", "all_cameras_beside_a_pause", "several_beside_a_pause", "one_beside_a_pause", "several", "one")


# ----- in the camera process: the change of the writer -----

def start_of_a_write():
    """The function `sync_file_range` of the C library. It lets other threads of Python run."""
    call = ctypes.CDLL(None, use_errno=True).sync_file_range
    call.argtypes, call.restype = (ctypes.c_int, ctypes.c_int64, ctypes.c_int64, ctypes.c_uint), ctypes.c_int
    return call


class WriterData:
    """Changes the writer of each recording of one camera loop to the arm, and logs its `fsync` calls in memory. No file of the product changes: only
    the methods of this one writer object. The queue of the writer is still empty when `start` returns, so the change comes before the first image."""

    def __init__(self, loop, path: Path, arm: str):
        self.path, self.arm = Path(path), arm
        self.fsyncs, self.left_out, self.sends, self.send_ns, self.longest_send_ns, self.errors, self.error = [], 0, 0, 0, 0, 0, None
        self.start_write = start_of_a_write() if arm == "W" else None
        start = loop.take.start

        def started(*arguments, **options):
            done = start(*arguments, **options)
            if done:
                self.change(loop.take.writer)
            return done
        loop.take.start = started

    def change(self, writer) -> None:
        clock, mkv, ending, images_done, sent = time.monotonic_ns, writer._mkv, False, 0, 0
        fsync_mkv, fsync_files, fsync_both, finish_files, mux = mkv.fsync, writer._fsync_files, writer._fsync_both, writer._finish_files, mkv.mux

        def timed_mkv():
            nonlocal images_done
            fsync_mkv()
            images_done = clock()

        def timed_files():
            began = clock()
            fsync_files()
            self.fsyncs.append((began, images_done, clock(), ending))

        def only_at_the_end():
            if ending:
                fsync_both()
            else:
                self.left_out += 1

        def finish(*arguments):
            nonlocal ending
            ending = True
            finish_files(*arguments)

        def mux_and_send(*arguments):
            nonlocal sent
            mux(*arguments)
            end = mkv.tell() // PAGE * PAGE  # whole pages only: the next image still writes to the last one
            if end > sent:
                began = clock()
                try:
                    if self.start_write(mkv.raw.fileno(), sent, end - sent, SYNC_FILE_RANGE_WRITE):
                        raise OSError(ctypes.get_errno(), "sync_file_range")
                except Exception as error:  # it must not end the recording
                    self.errors, self.error = self.errors + 1, repr(error)
                took = clock() - began
                sent, self.sends, self.send_ns = end, self.sends + 1, self.send_ns + took
                self.longest_send_ns = max(self.longest_send_ns, took)
        mkv.fsync, writer._fsync_files, writer._finish_files = timed_mkv, timed_files, finish
        if self.arm == "N":
            writer._fsync_both = only_at_the_end
        if self.arm == "W":
            mkv.mux = mux_and_send

    def save(self) -> None:
        self.path.write_text(json.dumps(dict(arm=self.arm, fsyncs=self.fsyncs, left_out=self.left_out, sends=self.sends, errors=self.errors, error=self.error,
                                             send_ms=round(self.send_ns / 1e6, 1), longest_send_ms=round(self.longest_send_ns / 1e6, 2))))


def with_arm(make, folder: Path, start: int, labels: dict, arm: str, config):
    """A `source_factory`: the source of `make`. It also changes the writer of the camera loop that calls it. `folder` is in memory."""
    source, loop = make(config), loop_of_this_call()
    if loop is None:
        return source
    data = getattr(loop, "writer_data", None)  # a reopen gives a new source to the same loop
    if data is None:
        data = loop.writer_data = WriterData(loop, Path(folder) / f"fsync-{start}-{labels[config.camera_id]}.json", arm)
    close = source.close

    def close_all(*arguments, **options):
        try:
            close(*arguments, **options)
        finally:
            data.save()
    source.close = close_all
    return source


# ----- the proof of the arm -----

def read_writers(folder: Path, start: int, labels) -> dict:
    """{label: the data of `WriterData.save`}, for the cameras that have it."""
    paths = {label: Path(folder) / f"fsync-{start}-{label}.json" for label in labels}
    return {label: json.loads(path.read_text()) for label, path in paths.items() if path.exists()}


def proof_of(writers: dict) -> dict:
    """{label: the counts for the row of the part}"""
    found = {}
    for label, one in writers.items():
        ms = [(end - began) / 1e6 for began, _, end, ending in one["fsyncs"] if not ending]
        found[label] = dict(arm=one["arm"], each_second=len(ms), at_the_end=len(one["fsyncs"]) - len(ms), left_out=one["left_out"],
                            fsync_ms=[round(float(numpy.median(ms)), 1), round(max(ms), 1)] if ms else None,
                            **{key: one[key] for key in ("sends", "errors", "error", "send_ms", "longest_send_ms")})
    return found


def why_not_the_arm(arm: str, proof: dict, labels, seconds: float, images: dict) -> str | None:
    """Why the writers did not do what the arm asks. `images`: {label: buffers of the camera in the part}. The last row of the writer, which it writes at
    the end, can bring one more `fsync` there."""
    turns = 0.9 * seconds - 2
    for label in labels:
        one = proof.get(label)
        if one is None:
            return f"{label} has no log of its writer"
        each_second, left_out = (0, turns) if arm == "N" else (turns, 0)
        if (one["arm"] != arm or one["at_the_end"] not in (1, 2) or one["each_second"] < each_second or one["left_out"] < left_out
                or (arm == "N" and one["each_second"]) or (arm != "N" and one["left_out"])
                or (one["sends"] < 0.95 * images[label] - 60 or one["errors"] > MOST_ERRORS * one["sends"] if arm == "W" else one["sends"])):
            return f"the writer of {label} did not work as in {arm}: {one}"
    return None


# ----- the analysis -----

def lateness(times) -> numpy.ndarray:
    """How many ms each driver stamp is after the grid of 4 ms of its camera, from -2 to 2. The grid may drift: its place is a mean of 241 stamps."""
    ms = (numpy.asarray(times, float) - times[0]) / 1e6
    turns = numpy.exp(2j * numpy.pi * numpy.mod(ms, GRID_MS) / GRID_MS)
    place = numpy.unwrap(numpy.angle(numpy.convolve(turns, numpy.ones(241), "same"))) * GRID_MS / 2 / numpy.pi
    left = numpy.mod(ms - place + GRID_MS / 2, GRID_MS) - GRID_MS / 2
    left -= numpy.median(left)
    around = numpy.lib.stride_tricks.sliding_window_view(numpy.pad(left, 10, mode="edge"), 21)
    return left - numpy.median(around, axis=1)


def lone_late_stamps(buffers: dict) -> numpy.ndarray:
    """The times (ns) at which a stamp of one or more cameras was late, with no burst of late stamps around it. `buffers`: {label: the clock data}."""
    times = []
    for rows in buffers.values():
        if len(rows) > 241:
            stamps = numpy.array([row[2] for row in rows], float)
            times.append(stamps[lateness(stamps) > LATE_MS])
    times = numpy.sort(numpy.concatenate(times)) if times else numpy.array([])
    lone = numpy.array([one for one in times if numpy.sum(numpy.abs(times - one) < BURST_NS) <= MOST_IN_BURST])
    return lone[numpy.concatenate([[True], numpy.diff(lone) > LONE_NS])] if len(lone) else lone


def best_window(times, low: float, high: float, step: float) -> tuple[float, float, float]:
    """(the share of the times in the best window of 4 % of a period, this period in s, the place of the window in the period from 0 to 1)"""
    best, seconds = (0, low, 0.0), (times - times[0]) / 1e9
    for period in numpy.arange(low, high, step):
        counts = numpy.histogram(numpy.mod(seconds, period) / period, bins=numpy.linspace(0, 1, 201))[0]
        sums = numpy.convolve(numpy.concatenate([counts, counts[:7]]), numpy.ones(8), "valid")
        if sums.max() > best[0]:
            best = sums.max(), float(period), sums.argmax() * 0.005
    return best[0] / len(times), best[1], best[2]


def clock_of(times, moments_ns, name: str = "1 s") -> dict | None:
    """The clock of the late stamps near 1 s or 5 s. The moments are left out of the fit. None: too few stamps. `in_window`: the moments in its window."""
    moments = numpy.asarray(moments_ns, float) - BEFORE_A_FLAG_NS
    if len(moments):
        times = times[numpy.min(numpy.abs(times[:, None] - moments[None]), axis=1) > 25e6]
    if len(times) < LEAST_STAMPS:
        return None
    low, high, step = CLOCKS[name]
    share, period, opens = best_window(times, low, high, step)
    random = numpy.random.default_rng(3)
    chance = max(best_window(numpy.sort(random.uniform(times[0], times[-1], len(times))), low, high, 5 * step)[0] for _ in range(6))
    after = numpy.mod(numpy.mod((moments - times[0]) / 1e9, period) / period - opens, 1)
    return dict(stamps=len(times), period=round(period, 5), share=round(share, 2), by_chance=round(chance, 2), is_clock=bool(share >= CLOCK_FACTOR * chance),
                in_window=int(numpy.sum(after <= 0.04)))


def pauses_of(buffers: dict) -> list:
    """The times (ns) at which 3 or more cameras waited 15 ms or more from the first to the last packet of an image."""
    found = []
    for at, label in sorted((row[1], label) for label, rows in buffers.items() for row in rows if row[1] - row[2] >= PAUSE_NS):
        if found and at - found[-1][0] < 60e6:
            found[-1][1].add(label)
        else:
            found.append((at, {label}))
    return [at for at, labels in found if len(labels) >= 3]


def kind_of(group: list, pauses: list, cameras: int = 4) -> str:
    """The kind of a group of corrupt images `[[label, sequence, ns], ...]`: of all cameras, of several or of one, and if a pause is beside it."""
    count = len({label for label, *_ in group})
    pause = "_beside_a_pause" if any(abs(group[0][2] - at) < NEAR_A_PAUSE_NS for at in pauses) else ""
    return ("all_cameras" if count == cameras else "several" if count > 1 else "one") + pause


def against_fsyncs(times, writers: dict, begin_ns: int, end_ns: int) -> tuple[float, float] | None:
    """(the share of the times from the start of an `fsync` of any camera to 5 ms after its end, the share of the part that this is). None: nothing to compare."""
    spans = sorted((max(began, begin_ns), min(end + 5e6, end_ns)) for one in writers.values() for began, _, end, _ in one["fsyncs"]
                   if end > begin_ns and began < end_ns)
    if not spans or not len(times):
        return None
    joined = [list(spans[0])]
    for began, end in spans[1:]:
        if began <= joined[-1][1]:
            joined[-1][1] = max(joined[-1][1], end)
        else:
            joined.append([began, end])
    inside = sum(any(began <= one <= end for began, end in joined) for one in times)
    return round(inside / len(times), 2), round(sum(end - began for began, end in joined) / (end_ns - begin_ns), 2)


def last_fsync(at_ns: int | float, writers: dict) -> str:
    """The last `fsync` that started before this time."""
    found = max(((began, end, label) for label, one in writers.items() for began, _, end, _ in one["fsyncs"] if began <= at_ns), default=None)
    if found is None:
        return "none"
    began, end, label = found
    return f"{label}, {(at_ns - began) / 1e6:.0f} ms after its start, {'still running' if end >= at_ns else f'{(at_ns - end) / 1e6:.0f} ms after its end'}"


def facts_of(buffers: dict, groups: list, writers: dict, begin_ns: int, end_ns: int) -> dict:
    """The analysis of one part. `groups`: its corrupt images, as `groups_of` gives them."""
    buffers = {label: [row for row in rows if begin_ns <= row[1] < end_ns] for label, rows in buffers.items()}
    pauses = pauses_of(buffers)
    of = [kind_of(group, pauses, len(buffers)) for group in groups]
    late, all_ns = lone_late_stamps(buffers), [group[0][2] for group, kind in zip(groups, of) if kind == "all_cameras"]
    before = [at - BEFORE_A_FLAG_NS for at in all_ns]
    return dict(kinds={kind: of.count(kind) for kind in KINDS}, late=len(late), clock=clock_of(late, all_ns), slow_clock=clock_of(late, all_ns, "5 s"),
                late_in_fsync=against_fsyncs(late, writers, begin_ns, end_ns), moments_in_fsync=against_fsyncs(before, writers, begin_ns, end_ns),
                moments=[f"{(at - begin_ns) / 1e9:.3f} s: {last_fsync(at - BEFORE_A_FLAG_NS, writers)}" for at in all_ns])


# ----- the result -----

def state_of(parts: list[dict]) -> str:
    """`parts`: the facts of the whole parts of an arm that count."""
    moments, clocks = sum(one["kinds"]["all_cameras"] for one in parts), sum(bool(one["clock"] and one["clock"]["is_clock"]) for one in parts)
    if moments or clocks >= 2:
        return "not clean"
    return "too few parts" if len(parts) < LEAST_PARTS else "between" if clocks else "clean"


def verdict_of_c7(parts: dict) -> str:
    """The rule of the docstring. `parts`: {arm: the facts of its whole parts that count}"""
    states = {arm: state_of(parts[arm]) for arm in ARMS_OF_C7}
    few = [arm for arm in ARMS_OF_C7 if len(parts[arm]) < LEAST_PARTS]
    if few:
        return f"no answer: fewer than {LEAST_PARTS} whole parts that count in {', '.join(few)}"
    if states["A"] != "not clean":
        return f"no answer: A is {states['A']}, so there is nothing to compare with"
    if states["N"] == "not clean":
        # a clock near 1 s also gives a weak one near 5 s, so only the parts without it count
        waves = sum(bool(one["slow_clock"] and one["slow_clock"]["is_clock"] and not one["clock"]["is_clock"]) for one in parts["N"])
        return "not the fsync alone: N is not clean" + (f". {waves} parts of N have a clock near 5 s, so the waves of the kernel can be the cause" if waves else "")
    if states["N"] == "clean" and states["W"] == "clean":
        return "the wave of data at the fsync, not each large wave: N and W are clean, and N has larger waves of the kernel"
    if states["N"] == "clean" and states["W"] == "not clean":
        return "the flush or the journal of the fsync itself, not the amount of data: N is clean and W is not"
    return f"no answer: N is {states['N']} and W is {states['W']}"


def text_of(clock: dict | None) -> str:
    return "too few stamps" if clock is None else (f"{'yes' if clock['is_clock'] else 'no'}: {clock['period']} s, {clock['share']} against {clock['by_chance']} by chance, "
                                                   f"{clock['in_window']} moments in it")


def result_of_c7(kept: Path, parts: list[dict], groups_of) -> str:
    """`parts`: the rows of the parts. `kept`: the folder with the data of each one."""
    out = ["**C7**", "", "| Part | Minutes | Moments of all cameras | Other corrupt images: beside a pause all cameras, several and one, with no pause several and one | Lone late stamps | "
           "Clock near 1 s | Clock near 5 s | Share of the late stamps in an fsync, share of the time | The same for the moments | Written MB, flushes | Ended early by |",
           "|" + "---|" * 11]
    counted, more = {arm: [] for arm in ARMS_OF_C7}, []
    for one in parts:
        folder, name, end_ns = Path(kept) / one["folder"], f"{one['number']} {one['arm']}", one["begin_ns"] + round(one["seconds"] * 1e9)
        buffers = {path.stem.split("-", 2)[2]: read_clock(path) for path in sorted(folder.glob("clock-*.bin"))}
        writers = {path.stem.split("-", 2)[2]: json.loads(path.read_text()) for path in sorted(folder.glob("fsync-*.json"))}
        found = facts_of(buffers, groups_of(one["flags"]), writers, one["begin_ns"], end_ns)
        kinds = list(found["kinds"].values())
        out.append(f"| {name} | {one['seconds'] / 60:.1f} | {kinds[0]} | {', '.join(map(str, kinds[1:]))} | {found['late']} | {text_of(found['clock'])} | "
                   f"{text_of(found['slow_clock'])} | {found['late_in_fsync']} | {found['moments_in_fsync']} | {one['disk'].get('written_mb')}, {one['disk'].get('flushes')} | "
                   f"{one['ended_by'] or ''} |")
        more += [f"- part {name}, a moment of all cameras at {text}" for text in found["moments"]]
        more += [f"- part {name}, the writer of {label}: {proof}" for label, proof in (one.get("proof") or {}).items()]
        if one.get("no_copy") or not one["whole"]:
            more.append(f"- part {name} does not count: {one.get('no_copy') or 'it is not whole'}")
        else:
            counted[one["arm"]].append(found)
    for arm, facts in counted.items():
        out.append(("\n" if arm == "A" else "") + f"- {arm}: {state_of(facts)}. {sum(one['kinds']['all_cameras'] for one in facts)} moments of all cameras in {len(facts)} parts "
                   f"that count, {sum(one['late'] for one in facts)} lone late stamps, a clock near 1 s in {sum(bool(one['clock'] and one['clock']['is_clock']) for one in facts)} parts")
    return "\n".join([*out, f"- the rule of the docstring: {verdict_of_c7(counted)}", *more])

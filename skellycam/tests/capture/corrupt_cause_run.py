"""The steps C4 to C7 of T-UNX-221 (specs/unix-capture.md 6.3, ADR-8G0Z): does saving to disk cause the corrupt images that hit several
cameras at the same moment at 1080p and 120 fps? And if so, is it the writes, or the work of the recorder?

`fast_run.py` starts, watches, closes and checks the cameras. This module adds the parts with no recording, the measurements beside
the images and the result.

**The parts of C4.** 8 parts in turn, A B A B A B A B, each up to 12 minutes, with the modes and the control reads of F4. No arm has a preview.

- A: the app records to the disk, about 115 MB/s. After the part come the checks of a long run and the delete of the recording.
- B: the same streams for the same time. The app does not record: no recording folder, no file and no delete.

**What is measured, in the same way in both arms.** The clock data of `fast_run.py` has a row for each buffer that the driver gives: the
sequence number, the monotonic time of its arrival and the error flag. In B this is the only source, because a CSV exists only for
a recording. Each pass of the loop of the test, about once a second, also reads the disk counters, the interrupts of the USB
controllers, the memory that waits for the disk, the temperature and the screen. The times of the passes and of the reads of `Watch` are
kept too: the test itself has two loops of about one second, and the gaps between some moments were near 1.004 s.

**No writes in a part.** The clock data goes to a folder in memory, and the other rows and the state lines stay in memory. They go to the
disk after the close of each part. A freeze of the computer loses the data of its part.

**What a result of C4 can show, written before the run.** A moment: buffers with the error flag of two or more cameras within 20 ms.

- Before this run there were 7 moments in 48.8 minutes, in 4 parts: 2, 3, 2 and 0. So arm A expects about 7 in 47 minutes. With a fixed
  rate, no moment in B then has a chance of about 1 in 1000 (e^-7). But the rate itself comes from only 7 moments. The result thus
  uses the moments of this run only: if saving changes nothing, each moment is in A or B with an equal chance. The chance of 7 in A and
  0 in B is then 1 in 128.
- The moments come in groups, so this chance is too small too. The part is the safe unit: the result also gives the chance of the
  split of the parts that have a moment. With all 4 parts of A and none of B it is 1 in 70, and with 3 and none 1 in 14.
- "Saving has a part in it": no moment in B, and 5 or more in A in 3 or more parts. Before, 3 of 4 parts had a moment. So the
  run gives this answer in at most about 3 of 4 cases, also when saving is the only cause. This answer does not separate the writes to the disk from the work of the
  recorder: its processor time, its memory traffic and the writeback of the kernel.
- "Saving is not needed for it": one or more moments in B. Saving can still make them more frequent: see the chance.
- "No answer": no moment in B, and fewer than 5 in A or in fewer than 3 parts. This includes no moment at all.
- One evening on one laptop. The arms alternate, so a slow change of the room or of the heat hits both. B always follows the checks and
  the delete of A, and A follows B with nearly no pause. The disk counters show if writes of A go on in B.

**The parts of C5.** 8 parts in turn, A D A D A D A D. A is as in C4. In D the app does not record, and the small process of `disk_writer.py`
writes to the same file system what the recording of the part before wrote: the same MB/s, the same number of files, the same pieces and
the same `fsync` calls. In C4 a recording gave 115 MB/s, 923 writes and 8 flushes a second. The files of D are new in each part and
grow as a recording, to about 80 GB. They go after the close of the cameras and the row of the part, as the recording of A goes after its checks.
So each part after the first follows such a delete. D differs from A in the work of the recorder: its thread in each camera process, the MKV and the
rows. The docstring of `disk_writer.py` has the full list. The rows of the system count the processor time and the old file memory that the kernel
frees (`reclaimed_mb`). The second one must be about equal in A and D.

**What a result of C5 can show, written before the run.** The same moments. With a recording, 5 of the 8 parts until now had a moment. With
no recording, 0 of the 4 parts of C4 had one.

- "The writes are enough on this laptop": moments in 3 or more parts of D. The recorder is then not needed for them. If the writes are the
  whole cause, this answer comes in about half of the runs.
- "A sign that the writes are enough": moments in 1 or 2 parts of D. This is no proof: moments with no writes can exist, and 4 parts are few.
- "These writes are not enough": no moment in D, with 3 or more whole parts of D, and 5 or more in A in 3 or more parts. What is left is the
  work of the recorder in the camera processes, alone or together with the writes. Even if D never has a moment, this answer comes in
  about half of the runs or less.
- "No answer": each other result. The chance beside the result compares A with D. A high chance says only that no difference shows.
- With the results of C4 as a second file, the result also compares D with the parts that had no recording and no writes (B). 3 of 4 parts
  against 0 of 4 has a chance of 1 in 14. The parts B ran before and not in turn with D, so this comparison is weaker.
- A part of D counts only when its writer ran to the end and gave 95 % or more of the MB/s of the recording before. The result names each
  part that does not count, and shows its moments.

**The parts of C6.** 8 parts in turn, A R A R A R A R. A is as in C4. In R the app records as always, but into a folder in memory (/dev/shm). The small
process `MemoryFreer` of `disk_writer.py` frees the memory of the images behind the write position. So the recorder does its full work, and
nothing of the recording reaches the disk. R differs from A in these points:

- No write to the disk, no interrupt of the disk, and no work of the kernel to bring the data there.
- An `fsync` returns at once, so the recorder never waits for the disk.
- The kernel does not free old file memory on its own (`reclaimed_mb`). The process frees it, about 5 times a second. The recording has about 0.4 GB of
  memory at a time, and a recording on the disk fills all free memory.
- After R there is no delete of 80 GB, so A follows R with nearly no pause.

The image files of R have holes. So R has no check of its images: its row uses only the clock data and the error flags, as B, and says so in `checked`. The
row also has what the recorder reports: the number of images, the rows of each camera and the size of the files.

**What a result of C6 can show, written before the run.** The same moments. Until now 9 of 12 parts with a recording had a moment, 0 of 8 parts with no
recording and no writes, and 1 of 4 parts D.

- "The recorder without the disk is enough on this laptop": moments in 3 or more parts of R. If this is the whole cause, the answer comes in about
  3 of 4 runs. The table and the chance tell if R has them about as often as A.
- "A sign that the recorder without the disk is enough": moments in 1 or 2 parts of R. This is no proof: 4 parts are few.
- Each moment in R also includes the work of the helper process: it frees the memory of 115 MB each second. So "the recorder" in these answers
  is the recorder together with the helper.
- "The recorder without the disk is not enough for the frequent moments": no moment in R, with 3 or more whole parts of R, and 5 or more in A in 3 or more parts. With the
  1 of 4 parts of D, this tells that the frequent moments need both: the recorder, and the writes or the work of the kernel for them. It tells nothing of
  rare moments: at the rate of D, 0 of 4 parts comes in about 32 % of the runs. Even if R never has a moment, this answer comes in at most about 3 of 4 runs.
- "No answer": each other result.
- R is also compared with the parts B of C4, as D in C5. 3 of 4 parts against 0 of 8 has a chance of 1 in 55.
- A part of R counts only when the helper ran to the end, and when the rows of the recorder agree with the clock data. Each row must be a buffer of the
  driver, by its arrival time. A row can be `missing` only for a buffer with the error flag. The images that the recorder skipped must come from the
  different rates of the cameras, up to 2 images and 2 more for each time with corrupt images: in C5 a moment gave up to 1.5 of them. The rows must
  cover the part. The whole disk must get less than 0.5 % of the MB of the part A before it. In C4 a part with no recording gave 13 to 27 MB.
- The table has the MB that went to the swap file and came from it. The swap file is on the same disk.

**The parts of C7.** 9 parts in turn, A W N A W N A W N, all with a recording on the disk. It asks if the `fsync` of the recorder is the cause.
`fsync_cause.py` has its plan, what each result means, and its analysis.

**Stops.** The rules of `fast_run.py` hold: a lost camera, heat, less than 25 GB free, a part that did not end well or a recording that
must stay end the step, and no later part starts. A part that writes does not start when it would leave less than 25 GB free. The step also
ends when a part has a USB line in the kernel log. The four cameras must run in each part. A helper process that ends too early ends its part. In R,
more than 3 GB in the folder in memory, less than 6 GB of available memory and a helper with no sign of life for 3 s also end the part. The run looks
at all three itself, about once a second. The part keeps its row, and no later part starts.
After a lost camera the app closes the cameras first. Then the files of the helper process go.

**The bytes of the corrupt images.** Windows has no error flag. So the step also keeps the bytes of each buffer with the error flag and of
the good buffer before it, at most `MOST_COPIES` pairs for each camera and part. The product makes one `bytes` object of each buffer. The
step only holds a reference to it, so nothing is copied while the cameras stream. The files go to `kept/<part>/flagged/` of the results,
outside the repository. No other camera image is kept. For each buffer the result tells: the check of the product for a source
with no error flag, a full decode, and the warnings of libjpeg.

    uv run python -m skellycam.tests.capture.corrupt_cause_run <results>.jsonl [<results of C4>.jsonl ...]

prints the result.
"""

import json
import math
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from functools import partial
from itertools import pairwise
from pathlib import Path

from skellycam.core.camera.capture.corrupt import CorruptImages
from skellycam.core.take_recorder.sidecar import MISSING, read_strict
from skellycam.tests.capture.disk_writer import STOPPED, DiskWriter, MemoryFreer
from skellycam.tests.capture.fast_run import FLAGGED, MOST_UNEXPLAINED, PLANS, FastRun, keep_the_timing, read_clock, spread, sync_all
from skellycam.tests.capture.fsync_cause import proof_of, read_writers, result_of_c7, why_not_the_arm, with_arm
from skellycam.tests.capture.hub_run import EndedByPerson, _utc, kernel_lines
from skellycam.tests.capture.night_run import GB, KEEP_GB, MB, StepEnds, entries_of

TOGETHER_NS, LEAST_MOMENTS, LEAST_PARTS, MOST_COPIES = 20_000_000, 5, 3, 40
# a line of the kernel about USB. "Failed to query" comes when a camera is opened, and "resubmit ... (-1)" when a stream stops
USB_LINE = re.compile(r"^(?!.*(?:Failed to query|Failed to resubmit video URB \(-1\))).*(?:usb|uvc|xhci)", re.IGNORECASE)
COLUMNS = ("monotonic_ns", "written_mb", "read_mb", "writes", "flushes", "in_flight", "usb_interrupts", "dirty_mb", "writeback_mb",
           "celsius", "screen_on", "cpu_busy_s", "reclaimed_mb", "swapped_out_mb", "swapped_in_mb")
ARMS = {"C4": "AB", "C5": "AD", "C6": "AR", "C7": "AWN"}  # the arms of a step, in turn
ON_DISK = "AWN"  # the arms with a recording on the disk
TEXTS = {"A": "with a recording", "B": "with no recording", "D": "with no recording, and with the writes of another process",
         "R": "with a recording in memory, and nothing of it on the disk"}
CHECKED_R = "the clock data and the error flags only, because the image files have holes"


def arm_of(step: str, number: int) -> str:
    return ARMS[step][(number - 1) % len(ARMS[step])]


# ----- the system beside the images -----

class SystemLook:
    """The values of `COLUMNS`, from files of the kernel only. The counters count from the start of the computer."""

    def __init__(self, folder: Path, root: str = "/"):
        self.root = Path(root)
        device = os.stat(folder).st_dev
        place = Path(os.path.realpath(self.root / f"sys/dev/block/{os.major(device)}:{os.minor(device)}"))
        self.disk = place.parent.name if (place / "partition").exists() else place.name  # only a whole disk counts its flushes
        self.screens = list(self.root.glob("sys/class/drm/*/dpms"))

    def _lines(self, name: str) -> list[list[str]]:
        return [line.split() for line in (self.root / "proc" / name).read_text().splitlines()]

    def row(self, celsius) -> list:
        now = time.monotonic_ns()
        disk = next(([int(value) for value in line[3:]] for line in self._lines("diskstats") if line[2] == self.disk), None)
        memory = {line[0]: int(line[1]) / 1000 for line in self._lines("meminfo") if line[0] in ("Dirty:", "Writeback:")}
        interrupts = sum(int(value) for line in self._lines("interrupts") if line and line[-1].startswith("xhci") for value in line[1:] if value.isdigit())
        screen = any(path.read_text().strip() == "On" for path in self.screens)
        busy = next(line for line in self._lines("stat") if line[0] == "cpu")[1:9]  # user, nice, system, idle, iowait, irq, softirq, steal
        busy_s = sum(int(value) for index, value in enumerate(busy) if index not in (3, 4)) / os.sysconf("SC_CLK_TCK")
        freed_and_swapped = (sum(int(line[1]) for line in self._lines("vmstat") if line[0] in names) * os.sysconf("SC_PAGE_SIZE") / 1e6
                              for names in (("pgsteal_kswapd", "pgsteal_direct"), ("pswpout",), ("pswpin",)))
        counts = [None] * 5 if disk is None else [disk[6] * 512 / 1e6, disk[2] * 512 / 1e6, disk[4], disk[15] if len(disk) > 15 else None, disk[8]]
        return [now, *counts, interrupts, memory.get("Dirty:"), memory.get("Writeback:"), celsius, screen, busy_s, *freed_and_swapped]


def disk_facts(rows: list) -> dict:
    """What the whole disk and the processor did between the first and the last row, and the most memory that waited for the disk.
    `cores`: how many cores were busy, as a mean."""
    if len(rows) < 2 or rows[0][1] is None:
        return {}
    first, last = (dict(zip(COLUMNS, row)) for row in (rows[0], rows[-1]))
    return dict(written_mb=round(last["written_mb"] - first["written_mb"], 1), read_mb=round(last["read_mb"] - first["read_mb"], 1),
                flushes=None if last["flushes"] is None else last["flushes"] - first["flushes"],
                writes=last["writes"] - first["writes"], reclaimed_mb=round(last["reclaimed_mb"] - first["reclaimed_mb"], 1),
                swapped_out_mb=round(last["swapped_out_mb"] - first["swapped_out_mb"], 1),
                swapped_in_mb=round(last["swapped_in_mb"] - first["swapped_in_mb"], 1),
                cores=round((last["cpu_busy_s"] - first["cpu_busy_s"]) / (last["monotonic_ns"] - first["monotonic_ns"]) * 1e9, 2),
                most_waiting_mb=round(max(row[7] + row[8] for row in rows)), screen_on=sum(row[10] for row in rows) / len(rows))


# ----- the moments -----

def groups_of(flags: list) -> list[list]:
    """The buffers `[label, sequence, monotonic ns]` in groups: each one at most `TOGETHER_NS` after the first of its group."""
    found = []
    for one in sorted(flags, key=lambda one: one[2]):
        if found and one[2] - found[-1][0][2] <= TOGETHER_NS:
            found[-1].append(one)
        else:
            found.append([one])
    return found


def moments_of(flags: list) -> tuple[list[list], dict]:
    """(the groups with two or more cameras, {label: the groups of this camera alone})"""
    groups = groups_of(flags)
    return ([group for group in groups if len({label for label, *_ in group}) > 1],
            dict(Counter(group[0][0] for group in groups if len({label for label, *_ in group}) == 1)))


def ms_after(at_ns: int, times: list[int]) -> float | None:
    """The ms since the last of `times`."""
    before = [one for one in times if one <= at_ns]
    return round((at_ns - max(before)) / 1e6, 1) if before else None


def chance_of_split(in_a: int, in_b: int, share_a: float) -> float:
    """How often chance alone puts `in_a` or more of the moments into A, when A has `share_a` of the time."""
    count = in_a + in_b
    return sum(math.comb(count, k) * share_a ** k * (1 - share_a) ** (count - k) for k in range(in_a, count + 1))


def chance_of_parts(with_a: int, parts_a: int, with_b: int, parts_b: int) -> float:
    """How often chance alone puts `with_a` or more of the parts with a moment into A (Fisher, one side)."""
    count = with_a + with_b
    return sum(math.comb(parts_a, k) * math.comb(parts_b, count - k) for k in range(with_a, min(count, parts_a) + 1)
               ) / math.comb(parts_a + parts_b, count)


def verdict(in_a: int, in_b: int, with_a: int) -> str:
    if in_b:
        return "saving is not needed for the moments: they also came with no recording. It can still make them more frequent: see the chances"
    if in_a >= LEAST_MOMENTS and with_a >= LEAST_PARTS:
        return "saving to the disk has a part in the moments: the writes, or the other work of the recorder"
    return f"no answer: this needs {LEAST_MOMENTS} moments in A, in {LEAST_PARTS} parts"


def verdict_of(step: str, in_a: int, with_a: int, with_it: int, whole: int) -> str:
    """The rule of C5 and C6. `with_a`, `with_it`: the parts of A and of the other arm with a moment. `whole`: the whole parts of the other arm. Only
    parts that count."""
    arm = ARMS[step][1]
    what, less = dict(
        D=("the writes are enough", "these writes are not enough: the work of the recorder is left, alone or together with the writes"),
        R=("the recorder without the disk is enough", "the recorder without the disk is not enough for the frequent moments: the writes, or the work of the kernel for them, are needed too"))[arm]
    if with_it >= LEAST_PARTS:
        return f"{what} for the moments on this laptop: they came in {with_it} parts {arm}"
    if with_it:
        return f"a sign that {what}, and no proof: moments in only {with_it} of the parts {arm}"
    if in_a >= LEAST_MOMENTS and with_a >= LEAST_PARTS and whole >= LEAST_PARTS:
        return less
    return (f"no answer: this needs a moment in {arm}, or {LEAST_MOMENTS} moments in A, in {LEAST_PARTS} parts, and {LEAST_PARTS} whole parts of {arm} "
            "that count")


# ----- the rows of the recorder against the buffers of the driver -----

def against_the_driver(rows: dict, start_ns: int, buffers: dict) -> dict:
    """{label: the rows of the recorder against the clock data}. `rows`: of each camera of one recording. `start_ns`: their time 0. `buffers`: the
    clock data. A row and its buffer have the same arrival time.

    - `not_given`: rows that are no buffer of the driver, or that have no time.
    - `missing`: rows with no image, for a buffer with no error flag.
    - `unexplained`: images that the recorder skipped, less those of the different rates, as in `losses`."""
    found = {}
    for label, own in rows.items():
        at = {row.arrival_ns + start_ns: row for row in own if row.arrival_ns is not None}
        first, last = min(at, default=0), max(at, default=0)
        given = {one[1]: one[6] for one in buffers[label] if first <= one[1] <= last}
        found[label] = dict(rows=len(own), given=len(given), first_ns=first, last_ns=last, not_given=len(own) - len(at.keys() & given.keys()),
                            missing=sum(bool(row.flags & MISSING) and not given.get(when, 0) & FLAGGED for when, row in at.items()),
                            rate=(len(given) - 1) / (last - first) * 1e9 if last > first else 0.0)
    slowest = min((one["rate"] for one in found.values()), default=0.0)
    for one in found.values():
        explained = (one["rate"] - slowest) * (one["last_ns"] - one["first_ns"]) / 1e9
        one["unexplained"] = round(one["given"] - (one["rows"] - one["not_given"]) - explained, 1)
        one["rate"] = round(one["rate"], 4)
    return found


def why_not_all(found: dict, begin_ns: int, end_ns: int, groups: int) -> str | None:
    """Why the rows are not those of a full recording. `groups`: how many times the part had corrupt images. Each one can cost some images."""
    room = MOST_UNEXPLAINED + 2 * groups
    for label, one in found.items():
        for why, wrong in ((f"{one['not_given']} rows are no buffer of the driver", one["not_given"]),
                           (f"{one['missing']} rows have no image, and their buffers have no error flag", one["missing"]),
                           (f"it skipped {one['unexplained']} images that the rates do not explain, and {room:g} are allowed", one["unexplained"] > room),
                           ("its rows do not cover the part", one["first_ns"] > begin_ns + 5e8 or one["last_ns"] < end_ns - 5e8)):
            if wrong:
                return f"{label}: {why}"
    return None


# ----- the bytes of the corrupt images -----

def with_copies(make, folder: Path, start: int, labels: dict, config):
    """A `source_factory`: the source of `make`, and at its close the bytes of the buffers with the error flag, each with the last good one
    before it. `folder` is in memory. The product gives each buffer as a new `bytes` object, so a reference is enough."""
    source, label = make(config), labels[config.camera_id]
    on_buffer, close, good, pairs, hooked = source._on_buffer, source.close, None, [], None

    def hook(*arguments):
        nonlocal hooked
        if source._join is not hooked:  # new at each open
            hooked = source._join
            hooked.add = partial(seen, hooked.add)
        on_buffer(*arguments)

    def seen(add, payload, arrival_ns, flagged):
        nonlocal good
        if not flagged:
            good = arrival_ns, payload
        elif len(pairs) < MOST_COPIES:
            pairs.append((good, (arrival_ns, payload)))
            good = None  # one file for each buffer
        return add(payload, arrival_ns, flagged)

    def close_all(*arguments, **options):
        try:
            close(*arguments, **options)
        finally:
            for pair in pairs:
                for kind, one in zip(("good", "flagged"), pair):
                    if one is not None:
                        (Path(folder) / "flagged").mkdir(exist_ok=True)
                        (Path(folder) / "flagged" / f"{start}-{label}-{one[0]}-{kind}.jpg").write_bytes(one[1])
            pairs.clear()
    source._on_buffer, source.close = hook, close_all
    return source


def libjpeg_of(data: bytes) -> tuple[bool, str]:
    """(a full decode gives an image, the warnings). OpenCV writes the warnings of libjpeg to the error output of the process only."""
    import cv2
    import numpy

    with tempfile.TemporaryFile() as file:
        old = os.dup(2)
        os.dup2(file.fileno(), 2)
        try:
            image = cv2.imdecode(numpy.frombuffer(data, numpy.uint8), cv2.IMREAD_COLOR) if data else None
        finally:
            os.dup2(old, 2)
            os.close(old)
        file.seek(0)
        return image is not None, " ".join(file.read().decode(errors="replace").split())


def checks_of(data: bytes) -> dict:
    """What a source with no error flag can tell of one image. `product`: the rule of `CorruptImages` for such a source."""
    images = CorruptImages()
    images.add_frame(0, data)
    decoded, warnings = libjpeg_of(data)
    return dict(product=bool(images.count), decode_fails=not decoded, libjpeg=warnings)


def copies_text(kept: Path, parts: list[dict]) -> list[str]:
    """A row for each kept buffer, and the counts."""
    out, counts = [], {kind: Counter() for kind in ("flagged", "good")}
    for part in parts:
        for path in sorted((Path(kept) / part["folder"] / "flagged").glob("*.jpg"), key=lambda path: int(path.stem.rsplit("-", 2)[1])):
            name, at_ns, kind = path.stem.rsplit("-", 2)
            found = checks_of(path.read_bytes())
            counts[kind].update(buffers=1, product=found["product"], decode_fails=found["decode_fails"], libjpeg=bool(found["libjpeg"]),
                                none=not any(found.values()))
            out.append(f"| {part['number']} {part['arm']} | {name.split('-', 1)[1]} | {(int(at_ns) - part['begin_ns']) / 1e9:.3f} | {kind} | "
                       f"{path.stat().st_size} | {found['product']} | {found['decode_fails']} | {found['libjpeg'] or 'none'} |")
    if not out:
        return ["", "No buffer with the error flag was kept."]
    return ["", "| Part | Camera | s in the part | Buffer | Bytes | The product calls it corrupt | The decode fails | Warning of libjpeg |",
            "|" + "---|" * 8, *out, "",
            *(f"- {kind} buffers: {count['buffers']}. The product calls {count['product']} corrupt, the decode fails for {count['decode_fails']}, "
              f"libjpeg warns for {count['libjpeg']}, and no check finds {count['none']}" for kind, count in counts.items())]


# ----- the run -----

class CauseRun(FastRun):
    """`FastRun`, with a recording in each odd part and none in each even part. In C5, `DiskWriter` runs in each
    even part. In C6 each even part records into the folder of `MemoryFreer`. In C7 each part has a recording, and `with_arm` changes its writer."""
    kept_images = 0  # only `with_copies` keeps images

    def __init__(self, *arguments, look=None, usb_lines=partial(kernel_lines, about=USB_LINE), memory_folder="/dev/shm",
                 make_writer=DiskWriter, make_freer=MemoryFreer, **options):
        super().__init__(*arguments, **options)
        self.look, self.usb_lines = look or SystemLook(self.files.results.parent), usb_lines
        self.make_writer, self.make_freer, self.helper, self.helper_facts = make_writer, make_freer, None, None
        self.memory = Path(tempfile.mkdtemp(prefix=f"skellycam-{self.part}-", dir=memory_folder))
        self.rows, self.watch_ns, self.lines, self.done, self.part_since = [], [], [], [], time.time()

    @property
    def arm(self) -> str:
        return arm_of(self.part, self.number)

    @property
    def saves(self) -> bool:
        return self.arm in ON_DISK + "R"

    def _new_folder(self) -> None:
        if self.arm in ON_DISK:
            super()._new_folder()

    @property
    def record_folder(self) -> Path:
        return self.helper.folder if self.arm == "R" else self.folder

    def _data_place(self) -> Path:
        return self.memory / self.folder.name

    def _make(self):
        make = super()._make()
        labels = {camera.camera_id: camera.label for camera in self.cameras}
        make = partial(with_copies, make, self._data_place(), self.start, labels)
        return partial(with_arm, make, self._data_place(), self.start, labels, self.arm) if self.part == "C7" else make

    def _look_at_the_system(self, celsius) -> str | None:
        self.rows.append(self.look.row(celsius))
        why = self.helper.why_ended() if self.helper is not None else None
        return f"{self.helper.ENDS}: {why}" if why else None

    def _note(self, line: str) -> None:
        self.lines.append(f"{_utc()} {line}")

    def run(self) -> None:
        try:
            super().run()
        except EndedByPerson:  # the cameras are closed
            self._keep_the_data()
            self.memory.rmdir()
            raise
        except BaseException:  # the app closes the cameras after this, and each one still writes its last rows at its close
            self._keep_the_data(closed=False)
            self.files.log(f"the last rows of the clock data are only in {self.memory}: copy them before a restart, then delete it")
            raise
        self._keep_the_data()  # of a part that ended before its time began
        self.memory.rmdir()

    def after_the_close(self) -> None:
        self._delete_the_writes()  # of a part that did not come to its checks

    def _next_part(self, number: int) -> bool:
        if not super()._next_part(number):
            return False
        if lines := self.usb_lines(self.part_since):  # also a text that tells why it cannot be read
            raise StepEnds(f"part {number} did not start, because of the kernel log: {lines if isinstance(lines, str) else lines[:3]}")
        if arm_of(self.part, number) in ON_DISK + "D" and (left := self.free(self.folder.parent) / GB - self.facts["mb_s"] * self.seconds * MB / GB) < KEEP_GB:
            raise StepEnds(f"part {number} did not start: it would leave {left:.1f} GB free, and {KEEP_GB:g} GB must stay")
        self.part_since = time.time()
        return True

    def _recording(self, part, number) -> None:
        try:
            super()._recording(part, number)
        finally:  # also when the cameras did not start
            self._time_ends()

    def _new_writer(self) -> DiskWriter:
        """The writer of a part D: the sizes of the images and the MB/s of the last recording of this run."""
        last = next(entry for entry in reversed(entries_of(self.files.results)) if entry.get("kind") == "fast take" and entry["part"] == self.part)
        sizes = {label: kb * 1000 for label, kb in last["image_kb"].items()}
        try:
            return self.make_writer(self.folder.with_name(f"{self.folder.name}-writer"), sizes, last["mb_s"] * MB / sum(sizes.values()),
                                    self.seconds + 120, round(KEEP_GB * GB))
        except (OSError, ValueError) as error:
            raise StepEnds(f"the writer did not start: {error}") from error

    def _new_freer(self) -> MemoryFreer:
        try:
            return self.make_freer(f"skellycam-{self.folder.name}", self.seconds + 120)
        except (OSError, ValueError) as error:
            raise StepEnds(f"the helper that frees the memory did not start: {error}") from error

    def _time_begins(self) -> None:
        if self.arm == "D":
            self.helper.go()

    def _time_ends(self) -> None:
        if self.helper is None or self.helper_facts is not None:
            return
        if sys.exception() is None:
            self.helper_facts = self.helper.stop()
            self.files.log(f"the helper process: {self.helper_facts}")
        elif self.arm == "D":
            self.helper.stop(0.0)  # no wait for its last fsync: the cameras must close
        # in R the app can still write after an error, so the process goes on to free memory until the delete

    def _delete_the_writes(self) -> bool:
        """End the helper process and delete its files. False: something of them stays."""
        helper, self.helper = self.helper, None
        if helper is None:
            return True
        gone = helper.delete()
        self.files.record(part=self.part, kind="writes deleted", folder=helper.folder.name, gone=gone)
        if not gone:
            self.problems.append(f"the helper process or its folder {helper.folder.name} is still there")
        return gone

    def _start_together(self) -> list[str]:
        self.helper_facts = None
        if self.arm == "D":
            self.helper = self._new_writer()  # its bytes are ready before a camera streams
        elif self.arm == "R":
            self.helper = self._new_freer()
        names = super()._start_together()
        if set(names) != set(self.plan.sizes):
            raise StepEnds(f"each part needs the same cameras, and only {', '.join(names)} run")
        return names

    def _record(self, names) -> None:
        self.rows, self.watch_ns, self.lines, read = [], [], [], self.watch._read

        def timed_read():
            self.watch_ns.append(time.monotonic_ns())
            read()
        self.watch._read = timed_read
        try:
            super()._record(names)
        finally:
            self.watch._read = read
            (self._data_place() / "system.json").write_text(json.dumps(dict(columns=COLUMNS, rows=self.rows, watch_ns=self.watch_ns)))

    def _keep_the_data(self, closed: bool = True) -> None:
        """Take the files of the last part from the memory to the disk. `closed`: no camera writes to them now."""
        if self.lines:
            lines, self.lines = self.lines, []
            self.files._append(self.files.log_path, "\n".join(lines))
        for place in sorted(self.memory.iterdir()):
            shutil.copytree(place, self.kept / place.name, dirs_exist_ok=True)
            if closed:
                shutil.rmtree(place)

    def _after(self) -> None:
        self._check_or_note()
        self.files.record(part=self.part, kind="cause run", parts=len(self.done), of=self.parts, whole=self.done.count(True))
        if isinstance(lines := self.usb_lines(self.part_since), str) or lines:
            self.problems.append(f"the kernel log of the last part: {lines}")

    def _check_the_take(self) -> None:
        """The line of the part comes first: an error in the checks of a recording must not lose it."""
        take = self.take
        self._keep_the_data()
        whole = not take["ended_by"] and take["seconds"] >= take["asked"] - 2
        self._write_the_part(take, whole)
        self.done.append(whole)
        if self.no_copy:
            self.problems.append(f"part {self.number} does not count: {self.no_copy}")
        if self.arm in ON_DISK:
            super()._check_the_take()  # it sets `whole`, and deletes the recording
            return
        expected = {"recording"} if self.arm == "R" else {"ready"}
        self.problems += [f"{label}: its states were {sorted(map(str, states))} in a part {self.arm}"
                          for label, states in take["states"].items() if states != expected]
        if self.arm == "R":
            try:
                keep_the_timing(self.record_folder, self._place())
            except OSError as error:  # a helper that crashed took the folder with it
                self.problems.append(f"the rows of the recorder of part {self.number} are not kept: {error}")
            sync_all(self._place())
        self.whole = self._delete_the_writes() and whole

    def _last(self, kind: str, arm: str | None = None) -> dict:
        """The last line of this kind of the step. Only a part A writes the lines `fast take`."""
        return next(entry for entry in reversed(entries_of(self.files.results))
                    if entry.get("kind") == kind and entry["part"] == self.part and arm in (None, entry.get("arm")))

    def _recorded(self, take, buffers: dict) -> dict:
        """What the recorder reports of a part R, against the clock data `buffers`. Nothing reads its image files."""
        from skellycam.tests.capture.capture_session import take_files

        try:
            files = take_files(self.record_folder)
            pairs = {label: files[self.by_label[label].camera_id] for label in take["names"]}
            read = {label: read_strict(timing) for label, (_, timing) in pairs.items()}
            starts = {int(re.search(rb"^# take_start_host_ns=(\d+)$", one.data, re.MULTILINE)[1]) for one in read.values()}
            start_ns, = starts
            return dict(images=take["answer"]["number_of_frames"], closed=all(one.has_end for one in read.values()),
                        mb=round(sum(video.stat().st_size for video, _ in pairs.values()) / MB, 1),
                        cameras=against_the_driver({label: one.rows for label, one in read.items()}, start_ns, buffers))
        except Exception as error:  # noqa: BLE001 - the row of the part must stay
            return dict(error=self.files.named(f"{type(error).__name__}: {error}"))

    def _why_no_copy(self, recorded: dict | None, disk: dict, begin_ns: int, end_ns: int, groups: int) -> str | None:
        """Why a part D or R is no copy of the recording before it. Such a part does not count in the result."""
        if self.arm not in "DR":
            return None
        facts = self.helper_facts or dict(why="it gave no facts")
        if facts["why"] != STOPPED or facts.get("error"):
            return f"{'the writer' if self.arm == 'D' else 'the helper'} did not run to the end of the part: {facts.get('error') or facts['why']}"
        if self.arm == "D":
            asked = self._last("fast take")["mb_s"]
            return f"the writer gave {facts['mb_s']} MB/s, and the recording before it {asked}" if facts["mb_s"] < 0.95 * asked else None
        if "error" in recorded or not recorded["closed"] or {one["rows"] for one in recorded["cameras"].values()} != {recorded["images"]}:
            return f"the recorder did not end well: {recorded}"
        if why := why_not_all(recorded["cameras"], begin_ns, end_ns, groups):
            return f"the recorder does not agree with the driver: {why}"
        before = self._last("cause part", "A")["disk"]
        if disk.get("written_mb", 0) > 0.005 * before.get("written_mb", 0):
            return f"the disk got {disk['written_mb']} MB, which is more than 0.5 % of the {before.get('written_mb')} MB of the part before"
        return None

    def _write_the_part(self, take: dict, whole: bool) -> None:
        begin_ns, end_ns = (round(at * 1e9) for at in (take["began"], take["began"] + take["seconds"]))
        flags, cameras = [], {}
        buffers = {label: read_clock(self._place() / f"clock-{take['start']}-{label}.bin") for label in take["names"]}
        for label in take["names"]:
            rows = [row for row in buffers[label] if begin_ns <= row[1] < end_ns]
            own = [[label, row[0], row[1]] for row in rows if row[6] & FLAGGED]
            cameras[label] = dict(buffers=len(rows), flagged=len(own), lost=take["lost"][label],
                                  rate=round((rows[-1][0] - rows[0][0]) / (rows[-1][1] - rows[0][1]) * 1e9, 3) if len(rows) > 1 else None)
            flags += own
        moments, _ = moments_of(flags)
        loop_ns, disk = [row[0] for row in self.rows], disk_facts(self.rows)
        recorded = self._recorded(take, buffers) if self.arm == "R" else None
        self.no_copy = self._why_no_copy(recorded, disk, begin_ns, end_ns, len(groups_of(flags)))
        if self.part == "C7":
            more = dict(proof=proof_of(read_writers(self._place(), take["start"], take["names"])))
            self.no_copy = why_not_the_arm(self.arm, more["proof"], take["names"], take["seconds"], {label: one["buffers"] for label, one in cameras.items()})
        else:
            more = dict(freer=self.helper_facts, recorded=recorded, checked=CHECKED_R) if self.arm == "R" else dict(writer=self.helper_facts)
        self.files.record(
            part=self.part, kind="cause part", arm=self.arm, number=self.number, folder=self.folder.name, whole=whole,
            ended_by=take["ended_by"], seconds=round(take["seconds"], 1), begin_ns=begin_ns, cameras=cameras, flags=flags,
            moments=[dict(at_ns=group[0][2], after_loop_ms=ms_after(group[0][2], loop_ns), after_watch_ms=ms_after(group[0][2], self.watch_ns))
                     for group in moments], heat_c=spread(take["heat"]), disk=disk, no_copy=self.no_copy, **more,
            # the longest pass of each loop: a pass that waits is a sign too
            longest_s={name: round(max((b - a for a, b in pairwise(times)), default=0) / 1e9, 3)
                       for name, times in (("loop", loop_ns), ("watch", self.watch_ns))})


# ----- the result -----

def parts_of(results: Path, step: str) -> list[dict]:
    return [entry for entry in entries_of(results) if entry.get("kind") == "cause part" and entry["part"] == step]


def markdown(results: Path, *before: Path) -> str:
    """The result of each step. `before`: results files of C4. Their parts B are compared with D and R."""
    steps = {step: parts_of(Path(results), step) for step in ARMS}
    quiet = [one for path in before for one in parts_of(Path(path), "C4") if one["arm"] == "B"]
    kept, c7 = Path(results).parent / "kept", steps.pop("C7")
    texts = [result_of(Path(results), step, parts, quiet) for step, parts in steps.items() if parts]
    if c7:
        texts.append("\n".join([result_of_c7(kept, c7, groups_of), *copies_text(kept, c7)]))
    return "\n\n".join(texts) or "No part of the steps C4 to C7 is done."


def total_of(parts: list[dict]) -> dict:
    """The sums of the parts that count."""
    parts = [one for one in parts if not one.get("no_copy")]
    moments = [len(moments_of(one["flags"])[0]) for one in parts]
    return dict(minutes=sum(one["seconds"] for one in parts) / 60, moments=sum(moments), parts=len(parts), with_one=sum(map(bool, moments)),
                whole=sum(one["whole"] for one in parts))


def chances(a: dict, b: dict) -> str:
    """How often chance alone gives `a` so many or more, when `a` and `b` are equal."""
    split = chance_of_split(a["moments"], b["moments"], a["minutes"] / (a["minutes"] + b["minutes"]))
    in_parts = chance_of_parts(a["with_one"], a["parts"], b["with_one"], b["parts"])
    return f"{split:.3f} by the moments, {in_parts:.3f} by the parts (the moments come in groups, so use the second one)"


def against_quiet(name: str, arm: dict, b: dict) -> str:
    """D of C5 or R of C6 against B of C4."""
    if not arm["minutes"] or not b["minutes"]:
        return f"- {name} is not compared with parts that have no recording and no writes: give a results file with parts B of C4 as the second argument"
    return (f"- {name} against the parts with no recording and no writes (B of C4): {b['moments']} moments in {b['minutes']:.1f} minutes, in {b['with_one']} of "
            f"{b['parts']} parts. The chance that so many or more are in {name} when the two are equal: {chances(arm, b)}. B did not run in turn with {name}")


def result_of(results: Path, step: str, parts: list[dict], quiet: list[dict]) -> str:
    first_arm, other_arm = ARMS[step]
    labels = list(PLANS["4"].sizes)
    out = [f"**{step}**", "", f"| Part | Minutes | Moments | Corrupt alone: {', '.join(labels)} | Lost by the driver | Written MB, writes, flushes | Busy cores | Freed file memory, swapped out, swapped in MB | Heat C | Ended early by |",
           "|" + "---|" * 10]
    total = {arm: total_of([one for one in parts if one["arm"] == arm]) for arm in ARMS[step]}
    times = []
    for one in parts:
        moments, alone = moments_of(one["flags"])
        out.append(f"| {one['number']} {one['arm']} | {one['seconds'] / 60:.1f} | {len(moments)} | {', '.join(str(alone.get(label, 0)) for label in labels)} | "
                   f"{', '.join(str(one['cameras'].get(label, {}).get('lost')) for label in labels)} | "
                   f"{', '.join(str(one['disk'].get(key)) for key in ('written_mb', 'writes', 'flushes'))} | {one['disk'].get('cores')} | "
                   f"{', '.join(str(one['disk'].get(key)) for key in ('reclaimed_mb', 'swapped_out_mb', 'swapped_in_mb'))} | {one['heat_c']} | {one['ended_by'] or ''} |")
        for group, facts in zip(moments, one["moments"]):
            at_ns, first = group[0][2], (group[0][2] - one["begin_ns"]) / 1e9
            times.append(f"| {one['number']} {one['arm']} | {first:.3f} | {first % 1:.3f} | {at_ns / 1e9 % 1:.3f} | {facts['after_loop_ms']} | "
                         f"{facts['after_watch_ms']} | {', '.join(f'{label} n{number} +{(ns - at_ns) / 1e6:.1f}' for label, number, ns in group)} |")
    out += ["", "| Part | Moment, s in the part | that modulo 1 s | the monotonic time modulo 1 s | ms after a pass of the loop | "
                "ms after a read of the watch | Cameras, sequence number, ms after the first |", "|" + "---|" * 7, *times, ""]
    a, b = total[first_arm], total[other_arm]
    for name, arm in total.items():
        out.append(f"- {name}, {TEXTS[name]}: {arm['moments']} moments in {arm['minutes']:.1f} minutes, in {arm['with_one']} of {arm['parts']} parts")
    out += [f"- part {one['number']} {one['arm']} does not count: {one['no_copy']}" for one in parts if one.get("no_copy")]
    if a["minutes"] and b["minutes"]:
        if a["moments"] + b["moments"]:
            out.append(f"- the chance that so many or more are in A when the two arms are equal: {chances(a, b)}")
        out.append("- the rule of the docstring: " + (
            verdict(a["moments"], b["moments"], a["with_one"]) if step == "C4"
            else verdict_of(step, a["moments"], a["with_one"], b["with_one"], b["whole"])))
    else:
        out.append("- no result: only one arm ran, or only one has a part that counts")
    if step != "C4":
        out.append(against_quiet(other_arm, b, total_of(quiet)))
    out += [f"- the writer of part {one['number']}: {one['writer']}" for one in parts if one.get("writer")]
    for one in parts:
        if one["arm"] == "R":
            out += [f"- part {one['number']} R was judged by {one['checked']}. The recorder reports {one['recorded']}. The helper: {one['freer']}"]
    whole = sum(one["whole"] for one in parts)
    if whole < len(parts) or len(parts) % 2:
        out.append(f"- the run is not complete: {len(parts)} parts, {whole} of them whole")
    return "\n".join(out + copies_text(results.parent / "kept", parts))


if __name__ == "__main__":
    print(markdown(*map(Path, sys.argv[1:])))

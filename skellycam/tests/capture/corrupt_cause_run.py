"""The steps C4 and C5 of T-UNX-221 (specs/unix-capture.md 6.3, ADR-8G0Z): does saving to disk cause the corrupt images that hit several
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

**Stops.** The rules of `fast_run.py` hold: a lost camera, heat, less than 25 GB free, a part that did not end well or a recording that
must stay end the step, and no later part starts. A part that writes does not start when it would leave less than 25 GB free. The step also
ends when a part has a USB line in the kernel log. The four cameras must run in each part. A writer that ends too early ends its part. The part
keeps its row, and no later part starts. After a lost camera the app closes the cameras first. Then the files of the writer go.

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
from skellycam.tests.capture.disk_writer import STOPPED, DiskWriter
from skellycam.tests.capture.fast_run import FLAGGED, PLANS, FastRun, read_clock, spread
from skellycam.tests.capture.hub_run import EndedByPerson, _utc, kernel_lines
from skellycam.tests.capture.night_run import GB, KEEP_GB, MB, StepEnds, entries_of

TOGETHER_NS, LEAST_MOMENTS, LEAST_PARTS, MOST_COPIES = 20_000_000, 5, 3, 40
# a line of the kernel about USB. "Failed to query" comes when a camera is opened, and "resubmit ... (-1)" when a stream stops
USB_LINE = re.compile(r"^(?!.*(?:Failed to query|Failed to resubmit video URB \(-1\))).*(?:usb|uvc|xhci)", re.IGNORECASE)
COLUMNS = ("monotonic_ns", "written_mb", "read_mb", "writes", "flushes", "in_flight", "usb_interrupts", "dirty_mb", "writeback_mb",
           "celsius", "screen_on", "cpu_busy_s", "reclaimed_mb")
ARMS = {"C4": "AB", "C5": "AD"}  # the arms of a step, in turn
TEXTS = {"A": "with a recording", "B": "with no recording", "D": "with no recording, and with the writes of another process"}


def arm_of(step: str, number: int) -> str:
    return ARMS[step][(number - 1) % 2]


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
        reclaimed = sum(int(line[1]) for line in self._lines("vmstat") if line[0] in ("pgsteal_kswapd", "pgsteal_direct")) * os.sysconf("SC_PAGE_SIZE") / 1e6
        counts = [None] * 5 if disk is None else [disk[6] * 512 / 1e6, disk[2] * 512 / 1e6, disk[4], disk[15] if len(disk) > 15 else None, disk[8]]
        return [now, *counts, interrupts, memory.get("Dirty:"), memory.get("Writeback:"), celsius, screen, busy_s, reclaimed]


def disk_facts(rows: list) -> dict:
    """What the whole disk and the processor did between the first and the last row, and the most memory that waited for the disk.
    `cores`: how many cores were busy, as a mean."""
    if len(rows) < 2 or rows[0][1] is None:
        return {}
    first, last = (dict(zip(COLUMNS, row)) for row in (rows[0], rows[-1]))
    return dict(written_mb=round(last["written_mb"] - first["written_mb"], 1), read_mb=round(last["read_mb"] - first["read_mb"], 1),
                flushes=None if last["flushes"] is None else last["flushes"] - first["flushes"],
                writes=last["writes"] - first["writes"], reclaimed_mb=round(last["reclaimed_mb"] - first["reclaimed_mb"], 1),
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


def verdict_of_the_writes(in_a: int, with_a: int, with_d: int, whole_d: int) -> str:
    """The rule of C5. `with_a`, `with_d`: the parts with a moment. `whole_d`: the whole parts of D. Only parts that count."""
    if with_d >= LEAST_PARTS:
        return f"the writes are enough for the moments on this laptop: they came in {with_d} parts with no recorder"
    if with_d:
        return f"a sign that the writes are enough, and no proof: moments in only {with_d} of the parts with no recorder"
    if in_a >= LEAST_MOMENTS and with_a >= LEAST_PARTS and whole_d >= LEAST_PARTS:
        return "these writes are not enough: the work of the recorder is left, alone or together with the writes"
    return (f"no answer: this needs a moment in D, or {LEAST_MOMENTS} moments in A, in {LEAST_PARTS} parts, and {LEAST_PARTS} whole parts of D "
            "that count")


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
    """`FastRun`, with a recording in each odd part and none in each even part. In C5, `DiskWriter` runs in each even part."""
    kept_images = 0  # only `with_copies` keeps images

    def __init__(self, *arguments, look=None, usb_lines=partial(kernel_lines, about=USB_LINE), memory_folder="/dev/shm",
                 make_writer=DiskWriter, **options):
        super().__init__(*arguments, **options)
        self.look, self.usb_lines = look or SystemLook(self.files.results.parent), usb_lines
        self.make_writer, self.writer, self.writer_facts = make_writer, None, None
        self.memory = Path(tempfile.mkdtemp(prefix=f"skellycam-{self.part}-", dir=memory_folder))
        self.rows, self.watch_ns, self.lines, self.done, self.part_since = [], [], [], [], time.time()

    @property
    def saves(self) -> bool:
        return arm_of(self.part, self.number) == "A"

    def _data_place(self) -> Path:
        return self.memory / self.folder.name

    def _make(self):
        make = super()._make()
        labels = {camera.camera_id: camera.label for camera in self.cameras}
        return partial(with_copies, make, self._data_place(), self.start, labels)

    def _look_at_the_system(self, celsius) -> str | None:
        self.rows.append(self.look.row(celsius))
        why = self.writer.why_ended() if self.writer is not None else None
        return f"the writer ended before the part: {why}" if why else None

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
        if arm_of(self.part, number) != "B" and (left := self.free(self.folder.parent) / GB - self.facts["mb_s"] * self.seconds * MB / GB) < KEEP_GB:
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

    def _time_begins(self) -> None:
        if self.writer is not None:
            self.writer.go()

    def _time_ends(self) -> None:
        if self.writer is None or self.writer_facts is not None:
            return
        if sys.exception() is not None:
            self.writer.stop(0.0)  # no wait for its last fsync: the cameras must close
        else:
            self.writer_facts = self.writer.stop()
            self.files.log(f"the writer: {self.writer_facts}")

    def _delete_the_writes(self) -> bool:
        """End the writer and delete its files. False: something of them stays."""
        writer, self.writer = self.writer, None
        if writer is None:
            return True
        gone = writer.delete()
        self.files.record(part=self.part, kind="writes deleted", folder=writer.folder.name, gone=gone)
        if not gone:
            self.problems.append(f"the writer or its folder {writer.folder.name} is still there")
        return gone

    def _start_together(self) -> list[str]:
        self.writer_facts = None
        if arm_of(self.part, self.number) == "D":
            self.writer = self._new_writer()  # its bytes are ready before a camera streams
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
        if self.saves:
            super()._check_the_take()  # it sets `whole`, and deletes the recording
        else:
            self.problems += [f"{label}: its states were {sorted(map(str, states))} with no recording"
                              for label, states in take["states"].items() if states != {"ready"}]
            if why := self._no_copy():
                self.problems.append(f"part {self.number} does not count: {why}")
            self.whole = self._delete_the_writes() and whole

    def _no_copy(self) -> str | None:
        """Why a part D is no copy of the recording before it. Such a part does not count in the result."""
        if arm_of(self.part, self.number) != "D":
            return None
        facts = self.writer_facts or dict(why="it gave no facts")
        if facts["why"] != STOPPED or facts.get("error"):
            return f"the writer did not run to the end of the part: {facts.get('error') or facts['why']}"
        asked = next(entry["mb_s"] for entry in reversed(entries_of(self.files.results)) if entry.get("kind") == "fast take" and entry["part"] == self.part)
        return f"the writer gave {facts['mb_s']} MB/s, and the recording before it {asked}" if facts["mb_s"] < 0.95 * asked else None

    def _write_the_part(self, take: dict, whole: bool) -> None:
        begin_ns, end_ns = (round(at * 1e9) for at in (take["began"], take["began"] + take["seconds"]))
        flags, cameras = [], {}
        for label in take["names"]:
            rows = [row for row in read_clock(self._place() / f"clock-{take['start']}-{label}.bin") if begin_ns <= row[1] < end_ns]
            own = [[label, row[0], row[1]] for row in rows if row[6] & FLAGGED]
            cameras[label] = dict(buffers=len(rows), flagged=len(own), lost=take["lost"][label],
                                  rate=round((rows[-1][0] - rows[0][0]) / (rows[-1][1] - rows[0][1]) * 1e9, 3) if len(rows) > 1 else None)
            flags += own
        moments, _ = moments_of(flags)
        loop_ns = [row[0] for row in self.rows]
        self.files.record(
            part=self.part, kind="cause part", arm=arm_of(self.part, self.number), number=self.number, folder=self.folder.name, whole=whole,
            ended_by=take["ended_by"], seconds=round(take["seconds"], 1), begin_ns=begin_ns, cameras=cameras, flags=flags,
            moments=[dict(at_ns=group[0][2], after_loop_ms=ms_after(group[0][2], loop_ns), after_watch_ms=ms_after(group[0][2], self.watch_ns))
                     for group in moments], heat_c=spread(take["heat"]), disk=disk_facts(self.rows), writer=self.writer_facts, no_copy=self._no_copy(),
            # the longest pass of each loop: a pass that waits is a sign too
            longest_s={name: round(max((b - a for a, b in pairwise(times)), default=0) / 1e9, 3)
                       for name, times in (("loop", loop_ns), ("watch", self.watch_ns))})


# ----- the result -----

def parts_of(results: Path, step: str) -> list[dict]:
    return [entry for entry in entries_of(results) if entry.get("kind") == "cause part" and entry["part"] == step]


def markdown(results: Path, *before: Path) -> str:
    """The result of each step. `before`: results files of C4. Their parts B are compared with D."""
    steps = {step: parts_of(Path(results), step) for step in ARMS}
    quiet = [one for path in before for one in parts_of(Path(path), "C4") if one["arm"] == "B"]
    return "\n\n".join(result_of(Path(results), step, parts, quiet) for step, parts in steps.items() if parts) or "No part of C4 or C5 is done."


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


def against_quiet(d: dict, b: dict) -> str:
    """D of C5 against B of C4."""
    if not d["minutes"] or not b["minutes"]:
        return "- D is not compared with parts that have no recording and no writes: give a results file with parts B of C4 as the second argument"
    return (f"- D against the parts with no recording and no writes (B of C4): {b['moments']} moments in {b['minutes']:.1f} minutes, in {b['with_one']} of "
            f"{b['parts']} parts. The chance that so many or more are in D when the two are equal: {chances(d, b)}. B did not run in turn with D")


def result_of(results: Path, step: str, parts: list[dict], quiet: list[dict]) -> str:
    first_arm, other_arm = ARMS[step]
    labels = list(PLANS["4"].sizes)
    out = [f"**{step}**", "", f"| Part | Minutes | Moments | Corrupt alone: {', '.join(labels)} | Lost by the driver | Written MB, writes, flushes | Busy cores | Freed file memory MB | Heat C | Ended early by |",
           "|" + "---|" * 10]
    total = {arm: total_of([one for one in parts if one["arm"] == arm]) for arm in ARMS[step]}
    times = []
    for one in parts:
        moments, alone = moments_of(one["flags"])
        out.append(f"| {one['number']} {one['arm']} | {one['seconds'] / 60:.1f} | {len(moments)} | {', '.join(str(alone.get(label, 0)) for label in labels)} | "
                   f"{', '.join(str(one['cameras'].get(label, {}).get('lost')) for label in labels)} | "
                   f"{', '.join(str(one['disk'].get(key)) for key in ('written_mb', 'writes', 'flushes'))} | {one['disk'].get('cores')} | "
                   f"{one['disk'].get('reclaimed_mb')} | {one['heat_c']} | {one['ended_by'] or ''} |")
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
            else verdict_of_the_writes(a["moments"], a["with_one"], b["with_one"], b["whole"])))
    else:
        out.append("- no result: only one arm ran, or only one has a part that counts")
    if step == "C5":
        out.append(against_quiet(b, total_of(quiet)))
    out += [f"- the writer of part {one['number']}: {one['writer']}" for one in parts if one.get("writer")]
    whole = sum(one["whole"] for one in parts)
    if whole < len(parts) or len(parts) % 2:
        out.append(f"- the run is not complete: {len(parts)} parts, {whole} of them whole")
    return "\n".join(out + copies_text(results.parent / "kept", parts))


if __name__ == "__main__":
    print(markdown(*map(Path, sys.argv[1:])))

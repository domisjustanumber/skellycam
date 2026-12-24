"""The steps of the run T-UNX-160 (specs/unix-capture.md 6.3): why are images of a camera behind a USB hub corrupt?

`test_v4l2_hub_corrupt.py` tells how to run it. One step is one arm of the test and one command. A person moves the plugs
between two steps, while no camera streams. `HubRun` of `hub_run.py` starts, watches and closes the cameras, and this
module adds the places of the cameras, the record of the buffers and the summary.

Each camera process writes its own lines, with `Recorder`: a line for each buffer that has the error flag or lacks a mark,
and for the 3 buffers on each side, and each 10 s the counts of all buffers. A line has the first and the last 16 bytes of a
buffer, and no other byte of an image.

    uv run python -m skellycam.tests.capture.hub_corrupt_run <results>.jsonl

prints the summary of a session as Markdown.
"""

import json
import math
import os
import queue
import signal
import statistics
import sys
import threading
import time
from collections import deque
from functools import partial
from itertools import groupby
from pathlib import Path
from typing import NamedTuple, NoReturn

from skellycam.core.camera.capture.corrupt import Part
from skellycam.core.camera.capture.v4l2 import abi, detect, meta
from skellycam.core.camera.capture.v4l2.clock import _signed
from skellycam.tests.capture.camera_guard import EXCLUDED, MODELS, Refused, port_and_id
from skellycam.tests.capture.hub_run import (
    AROUND, RATE, EndedByPerson, HubCamera, HubRun, HubSet, Stopped, _alt_paths, _hubs_of, _other_half, _reserved_mbit_s,
    _utc, refuse_after_a_stop, refuse_when_in_use, run_part)

TEST = "T-UNX-160"
STEPS = ("01-A", "02-B", "03-A", "04-C", "05-A", "06-F", "07-A", "08-J", "09-A", "10-E")
ARMS = {"A": "the camera alone on the hub", "B": "A and the USB 2 cameras of the hub",
        "C": "A and a second USB 3 camera on the hub", "F": "A with another cable between the camera and the hub",
        "J": "the camera in the port of the laptop where the hub was", "E": "A at each higher rate"}
MAIN = "main-AR0234"
# 2.1 % is the least share of a run of this camera. 80 corrupt images show a factor of 1.5 in 4 of 5 runs (5 % error): 3900
IMAGES, ROUNDS = 3900, 2  # of each camera setting; two starts, because "too fast" is a fault of a start
MOST_RATE = 120.0
COUNTS_EACH_S = 10.0
NO_RECORD = "the record of the buffers is not complete. Start this step again"


# ----- the places of the cameras: sysfs only -----

def arm_of(step: str) -> str:
    return step[-1]


def place_of(results: Path) -> dict | None:
    """The place of the cameras in the first arm A of the session, with the `devnum` of the camera in its last step."""
    place = None
    for entry in lines_of(results):
        if entry.get("kind") == "place":
            if place is None and arm_of(entry["part"]) != "J":
                place = dict(entry)
            if place is not None:
                place.update(devnum=entry["devnum"], boot=entry["boot"], last=entry["part"])
    return place


def lines_of(path: Path) -> list[dict]:
    """The lines of this test. A line that a freeze cut is left out."""
    found = []
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("test") == TEST:
                found.append(entry)
    return found


def set_of_step(system, step: str, main_name: str, before: dict | None, boot: int | None) -> tuple[HubSet, dict]:
    """(the cameras that the step opens, the facts of their places). `main_name`: a part of the name of the camera under
    test. `before`: `place_of` the session. Raises `Refused` with what a person must move. It opens no node."""
    arm, cameras = arm_of(step), []
    for camera in detect.scan(system, probe=False).cameras:
        port, usb_id = port_and_id(camera)
        if port:
            speed = float(system.read_text(f"{camera.usb_dir}/speed") or 0)
            cameras.append((port, usb_id, speed, camera))
    cameras.sort(key=lambda item: item[0])
    seen = "; ".join(f"{EXCLUDED.get(usb_id) or MODELS.get(usb_id, usb_id)} at {port}" for port, usb_id, _, _ in cameras)

    def refuse(text) -> NoReturn:
        raise Refused(f"step {step} ({ARMS[arm]}): {text}. Found: {seen or 'no camera'}")
    if not main_name:
        refuse("SKELLYCAM_HUB_MAIN is not set: give a part of the name of the AR0234 under test")
    mains = [item for item in cameras if MODELS.get(item[1]) == "AR0234" and main_name.lower() in item[3].name.lower()]
    if len(mains) != 1:
        refuse(f"1 AR0234 with {main_name!r} in its name is needed, and {len(mains)} are plugged in")
    main = mains[0]
    port, speed = main[0], main[2]
    if arm == "J":
        if before is None:
            refuse("the port of the hub is not known: run the step 01-A first, with the same results file")
        if port != before["hub"]:
            refuse(f"the camera must be straight in the port {before['hub']} of the laptop, where the hub was, and it is "
                   f"at {port}")
        half, slow, fast = port, [], []
    else:
        if not _hubs_of(port):
            refuse(f"the camera must be in the hub, and it is straight in the port {port} of the laptop")
        if before is not None and port != before["port"]:
            refuse(f"the camera must be in the socket of the hub that it had ({before['port']}), and it is at {port}")
        half = _hubs_of(port)[0]  # of a hub in a hub: the hub at the laptop
        usable = [item for item in cameras if item is not main and item[1] in MODELS and item[1] not in EXCLUDED]
        other = _other_half(system, half)
        slow = [item for item in usable if item[2] == 480 and other in _hubs_of(item[0])]
        fast = [item for item in usable if item[2] >= 5000 and half in _hubs_of(item[0])]
    if speed < 5000:
        refuse(f"the camera at {port} runs at USB 2 speed: push the plug in fully")
    if arm == "B" and (len(slow) != 2 or len({item[1] for item in slow}) != 2):  # the bus refuses two OV9281 beside each other
        refuse(f"2 USB 2 cameras of different models in the same hub are needed, and it has "
               f"{' and '.join(MODELS[item[1]] for item in slow) or 'none'}")
    if arm == "C" and len(fast) != 1:
        refuse(f"1 more USB 3 camera in the same hub is needed, and it has {len(fast)}")
    facts = dict(port=port, hub=half, devnum=system.read_text(f"{main[3].usb_dir}/devnum"), boot=boot,
                 behind_the_hub=[f"{EXCLUDED.get(usb_id) or MODELS.get(usb_id, usb_id)} at {at}" for at, usb_id, _, _ in cameras
                                 if arm != "J" and {half, _other_half(system, half)} & set(_hubs_of(at))])
    if before is not None and boot == before["boot"]:
        facts["replugged"] = facts["devnum"] != before["devnum"]
        if (arm == "F") != (arm_of(before["last"]) == "F") and not facts["replugged"]:  # only F has the other cable
            refuse(f"the camera was not unplugged since the step {before['last']}, so its cable is the same")
    chosen = [(MAIN, main)]
    chosen += [(f"{letter}-{MODELS[item[1]]}", item) for letter, item in zip("ab", slow if arm == "B" else ())]
    chosen += [("second-AR0234" if MODELS[item[1]] == "AR0234" else f"second-{MODELS[item[1]]}", item)
               for item in (fast if arm == "C" else ())]
    ours = []
    for label, (at, usb_id, fps, camera) in chosen:
        paths = _alt_paths(system, camera)
        if len(paths) != 1:
            refuse(f"{label} at {at} has {len(paths)} VideoStreaming interfaces")
        ours.append(HubCamera(label=label, camera_id=camera.camera_id, usb_id=usb_id, port=at, usb3=fps >= 5000,
                              path=camera.path, meta_path=camera.meta_path, alt_path=paths[0],
                              reserved=_reserved_mbit_s(system, camera.usb_dir, paths[0], f"{label} at {at}")))
    allowed = {camera.port for camera in ours}
    neighbours = {at: _alt_paths(system, camera) for at, _, _, camera in cameras if at not in allowed}
    return HubSet(half, ours, neighbours), facts


def boot_time() -> int | None:
    """When the laptop started: after a new start, `devnum` counts from 1 again."""
    for line in Path("/proc/stat").read_text().splitlines():
        if line.startswith("btime "):
            return int(line.split()[1])
    return None


# ----- the record of the buffers, in the camera process -----

class Buffer(NamedTuple):
    part: str  # of `Part`, or "first" for the buffer that each start drops
    number: int | None  # the number of its image
    sequence: int
    size: int
    flagged: bool
    marks: int | None  # 1 for the start mark plus 2 for the end mark
    head: bytes
    tail: bytes
    driver_ns: int
    arrival_ns: int
    meta: bytes | None
    meta_flagged: bool
    corrupt: bool  # only for the first buffer of an image


def headers(data: bytes) -> tuple[list, list, int]:
    """([flags in hex, how many follow each other], each PTS in order, the blocks with a PTS) of a metadata buffer."""
    found = meta.blocks(data)
    runs = [[f"{flags:02x}", len(list(same))] for flags, same in groupby(block.flags for block in found)]
    stamps = [block.pts for block in found if block.pts is not None]
    return runs, [pts for pts, _ in groupby(stamps)], len(stamps)


def _image_of(buffer: Buffer, corrupt: bool) -> dict:
    return dict(buffers=1, start=buffer.marks & 1, end=buffer.marks & 2, corrupt=corrupt)


class ImageCounts:
    """The counts of one camera since its open. Pure: `add` gets each buffer in its order. An image is one by the join of
    the product. The one difference: the PTS shows the open case (no end, then no start), and here it is two images."""

    def __init__(self):
        self.counts = dict.fromkeys(
            ("buffers", "bytes", "images", "corrupt", "split", "cut", "flag_only", "no_start", "no_end", "early", "pieces",
             "flagged", "flagged_with_error_bit", "open_cases", "pieces_with_no_pts", "sequence_gaps"), 0)
        self.most_pieces = self.longest_open_run = 0
        self.longest_ms_with_no_mark = 0.0
        self._image = None  # of the image that is not counted yet: its buffers and marks
        self._pts = None  # the certain PTS of the last image
        self._open_run = 0
        self._numbers = []  # (number, PTS, driver time) of each image with a certain PTS
        self._sequence = self._mark_ns = None
        self.first_ns = self.last_ns = None

    def add(self, buffer: Buffer, flags: list, pts: list, pts_blocks: int) -> None:
        if buffer.part == "first":
            return
        c = self.counts
        if self._sequence is not None and buffer.sequence != self._sequence + 1:
            c["sequence_gaps"] += 1
        self._sequence = buffer.sequence
        if buffer.marks or self._mark_ns is None:
            self._mark_ns = buffer.arrival_ns
        self.longest_ms_with_no_mark = max(self.longest_ms_with_no_mark, (buffer.arrival_ns - self._mark_ns) / 1e6)
        c["buffers"] += 1
        c["bytes"] += buffer.size
        c["flagged"] += buffer.flagged
        c["flagged_with_error_bit"] += buffer.flagged and any(int(value, 16) & abi.UVC_STREAM_ERR for value, _ in flags)
        self.first_ns = buffer.arrival_ns if self.first_ns is None else self.first_ns
        self.last_ns = buffer.arrival_ns
        if buffer.part == Part.EARLY.value:
            c["early"] += 1
            return
        # the first block can hold the PTS of the image before (unix-capture.md 4.3.9 item 2)
        certain = pts[-1] if pts_blocks >= 2 else None
        if buffer.part == Part.IMAGE.value:
            self._count_image()
            self._image = _image_of(buffer, buffer.corrupt)
            self._pts, self._open_run = certain, 0
            if certain is not None:
                self._numbers.append((buffer.number, certain, buffer.driver_ns))
            return
        c["pieces"] += 1
        if certain is None or self._pts is None:
            c["pieces_with_no_pts"] += 1
        elif certain != self._pts:  # the open case of 10.1: another image, and the app gives it no number
            self._count_image()
            self._image = _image_of(buffer, True)
            c["open_cases"] += 1
            self._pts, self._open_run = certain, self._open_run + 1
            self.longest_open_run = max(self.longest_open_run, self._open_run)
            return
        if self._image is not None:
            self._image["buffers"] += 1
            self._image["end"] |= buffer.marks & 2

    def _count_image(self) -> None:
        image, c = self._image, self.counts
        if image is None:
            return
        c["images"] += 1
        c["corrupt"] += image["corrupt"]
        c["no_start"] += not image["start"]
        c["no_end"] += not image["end"]
        self.most_pieces = max(self.most_pieces, image["buffers"])
        if image["corrupt"]:
            kind = "split" if image["buffers"] > 1 else "flag_only" if image["start"] and image["end"] else "cut"
            c[kind] += 1

    def facts(self) -> dict:
        """The last image is not in the counts: its later pieces can still come."""
        too_many = too_few = 0
        steps = [_signed(b[1] - a[1]) for a, b in zip(self._numbers, self._numbers[1:]) if b[0] == a[0] + 1]
        period = statistics.median(steps) if steps else 0
        images = 0
        if period > 0:
            for a, b in zip(self._numbers, self._numbers[1:]):
                made = round(_signed(b[1] - a[1]) / period)  # images that the camera made, by its own clock
                images += made
                too_few += max(made - (b[0] - a[0]), 0)
                too_many += max(b[0] - a[0] - made, 0)
        span_ns = self._numbers[-1][2] - self._numbers[0][2] if self._numbers else 0
        return dict(**self.counts, most_buffers_of_an_image=self.most_pieces, longest_open_run=self.longest_open_run,
                    longest_ms_with_no_mark=round(self.longest_ms_with_no_mark, 1), images_with_a_pts=len(self._numbers),
                    numbers_too_many=too_many, images_with_no_number=too_few,
                    camera_fps=round(images * 1e9 / span_ns, 3) if span_ns > 0 else None,
                    seconds=round((self.last_ns - self.first_ns) / 1e9, 3) if self.first_ns is not None else 0.0)


class Recorder:
    """The lines of one open of one camera. The capture thread only puts a tuple in a queue, after the buffer is back at the
    driver. A thread of its own reads the metadata, counts and writes; each line is on the disk some milliseconds later."""

    def __init__(self, source, path: Path, tag: dict):
        self.source, self.path, self.tag = source, Path(path), tag
        self.queue, self.metas, self.seen = queue.SimpleQueue(), {}, None
        self.counts, self.before, self.after = ImageCounts(), deque(maxlen=AROUND), 0
        self.thread, self.lock = None, threading.Lock()
        self._on_buffer, self._read_meta, self._close = source._on_buffer, source._read_meta, source.close
        source._on_buffer, source._read_meta, source.close = self.on_buffer, self.read_meta, self.close
        self.hooked = None

    # the capture thread

    def _hook(self) -> None:
        """The join and the stamps are new at each open."""
        join, stamps = self.source._join, self.source._stamps
        if self.hooked is not None and self.hooked[0] is join and self.hooked[1] is stamps:
            return
        self.hooked = join, stamps
        add, add_meta = join.add, stamps.add_meta

        def seen(payload, arrival_ns, flagged):
            answer = add(payload, arrival_ns, flagged)
            self.seen = answer, payload[:16], payload[-16:]
            return answer

        def meta_seen(sequence, data, flagged=False):
            self.metas[sequence] = data, flagged
            while len(self.metas) > 64:
                del self.metas[next(iter(self.metas))]
            return add_meta(sequence, data, flagged)
        join.add, stamps.add_meta = seen, meta_seen

    def read_meta(self, meta_handle) -> None:  # it can come before the first `on_buffer`
        self._hook()
        self._read_meta(meta_handle)

    def on_buffer(self, video, meta_handle, buffer, arrival_ns: int) -> None:
        self._hook()
        self.seen = None
        self._on_buffer(video, meta_handle, buffer, arrival_ns)
        (part, corrupt, marks), head, tail = self.seen or ((None, False, None), b"", b"")
        data, meta_flagged = self.metas.pop(buffer.sequence, (None, False))
        number = self.source._count - 1 if part in (Part.IMAGE, Part.PIECE) else None
        self.queue.put(Buffer(part.value if part else "first", number, buffer.sequence, buffer.bytesused,
                               bool(buffer.flags & abi.BUF_FLAG_ERROR), marks, head, tail,
                               buffer.timestamp.tv_sec * 1_000_000_000 + buffer.timestamp.tv_usec * 1000, arrival_ns, data,
                               meta_flagged, corrupt))
        if self.thread is None:
            self.thread = threading.Thread(target=self._write, name="buffer record", daemon=True)
            self.thread.start()

    def close(self, *arguments, **options) -> None:
        try:
            self._close(*arguments, **options)
        finally:
            with self.lock:
                thread, self.thread = self.thread, None
            if thread is not None:
                self.queue.put(None)
                thread.join(1.0)  # the main process waits 3 s for the camera process

    # the thread of the record

    def _write(self) -> None:
        with self.path.open("ab") as file:
            def sync(lines):
                if lines:
                    file.write("".join(json.dumps(dict(test=TEST, **self.tag, **line)) + "\n" for line in lines).encode())
                    file.flush()
                    os.fsync(file.fileno())
            next_counts, end = time.monotonic() + COUNTS_EACH_S, False
            while not end:
                lines = []
                item = self.queue.get()
                while True:
                    if item is None:
                        end = True
                        break
                    lines += self._lines(item)
                    if self.queue.empty():
                        break
                    item = self.queue.get()
                if end or time.monotonic() >= next_counts:
                    next_counts = time.monotonic() + COUNTS_EACH_S
                    lines.append(dict(kind="counts", utc=_utc(), final=end, **self.counts.facts()))
                sync(lines)

    def _lines(self, buffer) -> list[dict]:
        flags, pts, pts_blocks = headers(buffer.meta) if buffer.meta else ([], [], 0)
        self.counts.add(buffer, flags, pts, pts_blocks)
        line = dict(kind="buffer", part_of=buffer.part, number=buffer.number, sequence=buffer.sequence, size=buffer.size,
                    flag=buffer.flagged, start_mark=None if buffer.marks is None else bool(buffer.marks & 1),
                    end_mark=None if buffer.marks is None else bool(buffer.marks & 2), head=buffer.head.hex(),
                    tail=buffer.tail.hex(), driver_ns=buffer.driver_ns, camera_ns=self._camera_ns(pts),
                    arrival_ns=buffer.arrival_ns, pts=pts, headers=flags, meta_flag=buffer.meta_flagged)
        if buffer.flagged or buffer.marks not in (3, None):
            found, self.after = [*self.before, line], AROUND
            self.before.clear()
            return found
        if self.after:
            self.after -= 1
            return [line]
        self.before.append(line)
        return []

    def _camera_ns(self, pts: list) -> int | None:
        try:
            return self.source._stamps.model.to_ns(pts[-1]) if pts else None
        except IndexError:  # the model started again in this moment
            return None


def recorded_source(make, path, labels: dict, tag: dict, config):
    """A `source_factory`: the source of `make` with a `Recorder`. `labels`: {`camera_id`: label}."""
    source = make(config)
    Recorder(source, path, dict(tag, camera=labels[config.camera_id]))
    return source


# ----- one step -----

def within_limits(configs) -> None:
    """The limits of the run (6.3): `Stopped` before the request when a camera would go past them."""
    for config in configs:
        size = config.resolution.width, config.resolution.height
        if size[0] < 1280 or size[1] < 720 or not RATE <= config.framerate <= MOST_RATE:
            raise Stopped(f"the mode {size[0]}x{size[1]} at {config.framerate:g} fps is outside the limits of this run")
        if config.framerate > RATE and len(configs) > 1:
            raise Stopped("a camera above 30 fps runs alone in this run")


class CorruptRun(HubRun):
    """One step. Each camera setting starts `rounds` times, and streams for `images` images in all. A start that a camera
    fails (for example a false "too fast") is a result, and one more start replaces it."""
    SAMPLE_S, MORE_STARTS = 0.1, 1

    def __init__(self, app, system, cameras, files, part, *, buffers, images=IMAGES, rounds=ROUNDS, **options):
        super().__init__(app, system, cameras, files, part, rounds=rounds, look_s=1.0, **options)
        self.buffers, self.images, self.start, self.streamed = buffers, images, 0, []
        self.factory, self.utc = app.manager.source_factory, _utc()

    def _steps(self):
        return self._part_e if arm_of(self.part) == "E" else self._arm

    def run(self) -> None:
        try:
            super().run()
        except KeyboardInterrupt:
            # Ctrl-C or SIGTERM: a normal close that checks the controls. A second Ctrl-C must not cut it
            old = signal.signal(signal.SIGINT, signal.SIG_IGN)
            try:
                self._close()
            finally:
                signal.signal(signal.SIGINT, old)
            raise EndedByPerson("a person ended the step") from None
        ended = {(line["start"], line["camera"]) for line in lines_of(self.buffers)
                 if line["run"] == self.utc and line.get("final")}
        lost = {(start, label) for start in self.streamed for label in self.by_label} - ended
        if lost or not self.streamed:
            self.problems.append(f"step {self.part}: {NO_RECORD}")

    def _arm(self, part, number, fps=RATE):
        for left in range(self.MORE_STARTS, -1, -1):
            if self.used:
                self._close()
                self.used = set()
                time.sleep(self.gap_s)
            self.start += 1
            self.configs[MAIN] = self.configs[MAIN].model_copy(update=dict(framerate=fps))
            labels = {camera.camera_id: camera.label for camera in self.cameras}
            tag = dict(part=part, run=self.utc, start=self.start, fps=fps)
            self.app.manager.source_factory = partial(recorded_source, self.factory, self.buffers, labels, tag)
            facts = self._request(f"{fps:g} fps", list(self.by_label), start=self.start, fps=fps)
            down = [label for label in facts if self._state(label) not in ("ready", "too_slow")]
            if not down:
                self.streamed.append(self.start)
                self._stream(fps)
                return
            self.problems.append(f"step {part} start {self.start}: no images, because {', '.join(down)} did not run")

    def _part_e(self, part, number):
        rates = [rate for rate in self.rates[MAIN] if RATE < rate <= MOST_RATE]
        if not rates:
            raise Stopped(f"{MAIN} lists no rate above {RATE:g} fps at 1280x720")
        for fps in rates:
            self._arm(part, number, fps)

    def _request(self, name, labels, **more):
        within_limits([self.configs[label] for label in labels])
        return super()._request(name, labels, **more)

    def _stream(self, fps) -> None:
        """Let the cameras run, and note each change of the warning. A look at a status sends nothing to a camera."""
        seconds = self.images / self.rounds / fps
        began, warned, changes = time.monotonic(), dict.fromkeys(self.by_label, False), []
        while (now := time.monotonic() - began) < seconds:
            for label in self.by_label:
                on = any(item["kind"] == "corrupt_images"
                         for item in self.app.status(self.by_label[label].camera_id)["warnings"] or [])
                if on != warned[label]:
                    warned[label] = on
                    changes.append([round(now, 1), label, "on" if on else "off"])
            if any(self._state(label) not in ("ready", "too_slow") for label in self.by_label):
                break
            time.sleep(min(self.SAMPLE_S, max(seconds - now, 0)))
        self.files.record(part=self.part, round=self.round, kind="look", start=self.start, fps=fps,
                          seconds=round(time.monotonic() - began, 1), warning_changes=changes,
                          counters=self._counters(sorted(self.used)))
        self._check(sorted(self.used))


def paths_of_step(results: Path, step: str) -> tuple[Path, Path]:
    """(the log, the lines of the buffers) of one step."""
    return Path(f"{results}.{step}.log"), Path(f"{results}.{step}.buffers.jsonl")


def check_step(system, results: Path, step: str, main_name: str, boot: int | None, proc: str = "/proc") -> tuple:
    """`set_of_step`, after the checks that need no camera. `Refused` when the step cannot start. It opens no node."""
    if step not in STEPS:
        raise Refused(f"{step!r} is no step; the steps are {', '.join(STEPS)}")
    refuse_after_a_stop(results, TEST)
    found, facts = set_of_step(system, step, main_name, place_of(results), boot)
    refuse_when_in_use(system, found, proc)
    return found, facts


def run_step(app, system, found: HubSet, facts: dict, files, step: str, **options) -> list[str]:
    """Run one step and close the app. Gives its problems."""
    _, buffers = paths_of_step(files.results, step)
    files.record(part=step, kind="place", **facts)
    return run_part(app, system, found, files, step, make=partial(CorruptRun, buffers=buffers), **options)


# ----- the summary -----

NOT_IN_THIS_RUN = {"D": "a larger image at 30 fps", "G": "another cable between the hub and the laptop",
                   "H": "another socket of the hub", "I": "the hub in another port of the laptop",
                   "K": "the other AR0234 with the same cable", "L": "another USB 3 hub"}
LEAST_CORRUPT = 10  # fewer corrupt images in all the A steps: no comparison
FACTOR = 1.5
MOST_OF = ("most_buffers_of_an_image", "longest_open_run", "longest_ms_with_no_mark")


def merged(counts: list[dict]) -> dict:
    """The sum of the counts of some starts, with the shares and the bandwidth."""
    keys = [*ImageCounts().counts, "numbers_too_many", "images_with_no_number", "images_with_a_pts", "seconds"]
    total = {key: sum(item[key] for item in counts) for key in keys}
    total |= {key: max((item[key] for item in counts), default=0) for key in MOST_OF}
    speeds = [item["camera_fps"] for item in counts if item.get("camera_fps")]
    total["camera_fps"] = round(sum(speeds) / len(speeds), 2) if speeds else None
    total["per_1000"] = round(1000 * total["corrupt"] / total["images"], 2) if total["images"] else None
    total["per_gb"] = round(1e9 * total["corrupt"] / total["bytes"], 2) if total["bytes"] else None
    total["sent_mbit_s"] = round(total["bytes"] * 8 / total["seconds"] / 1e6, 1) if total["seconds"] else None
    return total


def compare(base: tuple, other: tuple, spread: float) -> str:
    """How the share of `other` stands to that of `base`; each is (corrupt images, exposure). `spread`: how much more the
    A steps differ than chance gives (1 or more)."""
    (k0, n0), (k1, n1) = base, other
    if not n0 or not n1 or k0 < LEAST_CORRUPT:
        return "no comparison"
    ratio = (k1 / n1) / (k0 / n0)
    z = math.log(((k1 + 0.5) / n1) / ((k0 + 0.5) / n0)) / math.sqrt(spread * (1 / (k0 + 0.5) + 1 / (k1 + 0.5)))
    if ratio <= 0.1 and z < -1.96:
        return "near 0"
    if ratio >= FACTOR:
        return "more" if z > 1.96 else "unclear"
    if ratio <= 1 / FACTOR:
        return "less" if z < -1.96 else "unclear"
    return "same"


def summarize(results: Path) -> dict:
    """The results of a session. It reads the counts in the lines of the buffers, so a step that a freeze cut counts too."""
    entries, opens = lines_of(results), {}
    for step in STEPS:
        for line in lines_of(paths_of_step(results, step)[1]):
            if line["kind"] == "counts":  # the counts since the open: the last line of an open is right
                opens[step, line["run"], line["start"], line["camera"]] = line
    rows, main = [], {}
    for step in STEPS:
        starts = [entry for entry in entries if entry.get("kind") == "request" and entry["part"] == step]
        looks = [entry for entry in entries if entry.get("kind") == "look" and entry["part"] == step]
        for fps, camera in sorted({(line["fps"], line["camera"]) for key, line in opens.items() if key[0] == step}):
            total = merged([line for line in opens.values()
                            if (line["part"], line["fps"], line["camera"]) == (step, fps, camera)])
            facts = [start["cameras"][camera] for start in starts if start["fps"] == fps and camera in start["cameras"]]
            changes = [change for look in looks if look["fps"] == fps for change in look["warning_changes"]
                       if change[1] == camera]
            rows.append(dict(step=step, camera=camera, fps=fps, **total, starts=len(facts),
                             too_fast=sum(fact["code"] == "rate-high" for fact in facts),
                             reserved_mbit_s=next((fact["usb_alt_mbit_s"] for fact in facts if fact["usb_alt_mbit_s"]), None),
                             warning_on=sum(change[2] == "on" for change in changes),
                             warning_off=sum(change[2] == "off" for change in changes)))
            if camera == MAIN and total["images"]:
                main[step, fps] = total
    base = [total for (step, _), total in main.items() if arm_of(step) == "A"]
    corrupt, images, sent = (sum(total[key] for total in base) for key in ("corrupt", "images", "bytes"))
    spread = 1.0
    if len(base) > 1 and corrupt:
        expected = [corrupt * total["images"] / images for total in base]
        chance = sum((total["corrupt"] - want) ** 2 / want for total, want in zip(base, expected))
        spread = max(1.0, chance / (len(base) - 1))
    against = {}
    for (step, fps), total in main.items():
        arm = arm_of(step)
        if arm in "BCFJ":
            against[arm] = compare((corrupt, images), (total["corrupt"], total["images"]), spread)
        elif arm == "E":
            against[f"E at {fps:g} fps"] = compare((corrupt, sent), (total["corrupt"], total["bytes"]), spread)
    missing = {arm: text for arm, text in ARMS.items() if not any(arm_of(step) == arm for step, _ in main)}
    return dict(rows=rows, against=against, spread=round(spread, 2), missing=missing | NOT_IN_THIS_RUN,
                a_per_1000=[total["per_1000"] for total in base], **predictions(against, bool(base)))


def predictions(against: dict, has_a: bool) -> dict:
    """What the arms say about the two predictions: "fits", "does not fit" or "open"."""
    rates = [answer for name, answer in against.items() if name.startswith("E ")]
    more = [arm for arm in "BC" if against.get(arm) == "more"]
    both_same = against.get("B") == against.get("C") == "same"
    overload = cable = "open"
    if more:
        cable = "does not fit"
        if against.get("F") == "same" and against.get("J") == "near 0":
            overload = "fits"
        elif against.get("F") in ("more", "less", "near 0") or against.get("J") in ("same", "more"):
            overload = "does not fit"
    elif both_same:
        overload = "does not fit"
        if "more" not in rates and against.get("J") not in ("same", "more"):
            cable = "fits" if against.get("F") in ("more", "less", "near 0") else "open"
    text = {("fits", "does not fit"): "The overload prediction fits.",
            ("does not fit", "fits"): "The prediction for a cable, a plug or the signal fits."}.get(
        (overload, cable), "No prediction fits fully.")
    if not has_a:
        text = "There is no step A, so nothing can be compared."
    if against.get("F") == "same" and both_same:
        text += " Another cable changed nothing: the arms G, H, I and K are needed to tell more."
    if against.get("J") in ("same", "more"):
        text += " The camera has corrupt images with no hub too."
    if more and "more" not in rates and rates:
        text += " The rates of E show no more corrupt images for each GB, and overload predicts more."
    return dict(overload=overload, cable_plug_or_signal=cable, text=text)


def markdown(found: dict) -> str:
    def table(head, rows):
        return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
                *("| " + " | ".join("-" if cell is None else str(cell) for cell in row) + " |" for row in rows), ""]
    rows, out = found["rows"], ["## The corrupt images", ""]
    out += table(("Step", "Camera", "fps", "Images", "Corrupt", "for 1000 images", "for each GB", "Split", "Cut",
                  "Only the flag", "Sent Mbit/s", "Reserved Mbit/s"),
                 [(row["step"], row["camera"], f"{row['fps']:g}", row["images"], row["corrupt"], row["per_1000"], row["per_gb"],
                   row["split"], row["cut"], row["flag_only"], row["sent_mbit_s"], row["reserved_mbit_s"]) for row in rows])
    out += ["## The count of the images", ""]
    out += table(("Step", "Camera", "fps", "Numbers too many", "Images with no number", "Starts", "False \"too fast\"",
                  "Warning on / off", "No start mark", "Open case", "Longest run of it", "Longest ms with no mark",
                  "Most buffers", "Flagged", "with bit 0x40"),
                 [(row["step"], row["camera"], f"{row['fps']:g}", row["numbers_too_many"], row["images_with_no_number"],
                   row["starts"], row["too_fast"], f"{row['warning_on']} / {row['warning_off']}", row["no_start"],
                   row["open_cases"], row["longest_open_run"], row["longest_ms_with_no_mark"],
                   row["most_buffers_of_an_image"], row["flagged"], row["flagged_with_error_bit"]) for row in rows])
    out += ["## The predictions", ""]
    out += table(("Arm", "Against A", "Overload predicts", "Cable, plug or signal predicts"),
                 [(arm, found["against"].get(arm, "missing"), over, cable) for arm, over, cable in (
                     ("B", "more", "same"), ("C", "more", "same"), ("F", "same", "more or less"), ("J", "near 0", "near 0"))]
                 + [(name, answer, "more for each GB", "same for each GB")
                    for name, answer in found["against"].items() if name.startswith("E ")])
    out += [f"The A steps: {', '.join(map(str, found['a_per_1000'])) or 'none'} corrupt for 1000 images; they differ "
            f"{found['spread']} times as much as chance gives (1 is chance).", "",
            f"Overload: {found['overload']}. Cable, plug or signal: {found['cable_plug_or_signal']}. {found['text']}", "",
            f"Missing arms: {'; '.join(f'{arm} ({text})' for arm, text in found['missing'].items())}.", "",
            "This summary does not say which part is broken. The bits of the buffers alone are no proof."]
    return "\n".join(out)


if __name__ == "__main__":
    print(markdown(summarize(Path(sys.argv[1]))))

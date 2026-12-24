"""The steps of the run T-UNX-160 (specs/unix-capture.md 6.3): why are images of a camera behind a USB hub corrupt?

`test_v4l2_hub_corrupt.py` tells how to run it. One step is one arm of the test and one command. A person moves the plugs
between two steps, while no camera streams. `HubRun` of `hub_run.py` starts, watches and closes the cameras, and this
module adds the places of the cameras, the record of the buffers and the summary.

Each camera process writes its own lines, with `Recorder`: a line for each buffer that has the error flag or lacks a mark,
and for the 3 buffers on each side, and each 10 s the counts of all buffers. A line has the first and the last 16 bytes of a
buffer, and no other byte of an image.

    uv run python -m skellycam.tests.capture.hub_corrupt_run <results>.jsonl

prints the summary of a session as Markdown.

    uv run python -m skellycam.tests.capture.hub_corrupt_run --find <name>

tells if the AR0234 that a person then unplugs is the one with `<name>` in its name. It reads sysfs and opens no camera.
"""

import json
import logging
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
    Watch, _utc, refuse_after_a_stop, refuse_when_in_use, run_part)

TEST = "T-UNX-160"
STEPS = ("01-A", "02-B", "03-A", "04-C", "05-A", "06-B", "07-A", "08-C", "09-A", "10-F", "11-A", "12-J", "13-A", "14-E")
ARMS = {"A": "the camera alone on the hub", "B": "A and the USB 2 cameras of the hub",
        "C": "A and a second USB 3 camera on the hub", "F": "A with another cable between the camera and the hub",
        "J": "the camera in the port of the laptop where the hub was", "E": "A at each higher rate"}
MAIN = "main-AR0234"
# each camera setting in one step. ADR-V9AG item 2 gives what a session of this length can show: the corrupt images come in
# groups, so more steps and more starts help more than longer ones
IMAGES, ROUNDS = 3900, 6
MOST_RATE = 120.0
COUNTS_EACH_S = 10.0
NO_START = "no start gave images"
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
                place.update({key: entry[key] for key in ("devnum", "boot", "others")}, at=entry["port"], last=entry["part"])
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
    seen = "; ".join(f'{EXCLUDED.get(usb_id) or MODELS.get(usb_id, usb_id)} "{name_of(camera)}" at {port}'
                     for port, usb_id, _, camera in cameras)
    others = {name_of(camera): [port, system.read_text(f"{camera.usb_dir}/devnum")] for port, usb_id, _, camera in cameras
              if MODELS.get(usb_id) == "AR0234" and (not main_name or main_name.lower() not in camera.name.lower())}

    def refuse(text) -> NoReturn:
        if before is not None and moved_the_other():
            text += "; the other AR0234 was moved"
        raise Refused(f"step {step} ({ARMS[arm]}): {text}. Found: {seen or 'no camera'}")
    def moved_the_other() -> bool:
        """The other AR0234 is in the place of the camera under test, or it changed and the camera under test did not. A new plug
        of the hub changes both."""
        place = before["hub"] if arm == "J" else before["port"]
        if any(port == place for port, _ in others.values()):
            return True
        same = [[item[0], system.read_text(f"{item[3].usb_dir}/devnum")] for item in mains] == [[before["at"], before["devnum"]]]
        return boot == before["boot"] and same and others != before["others"]
    mains = []
    if not main_name:
        refuse("SKELLYCAM_HUB_MAIN is not set: give a part of the name of the AR0234 under test")
    mains = [item for item in cameras if MODELS.get(item[1]) == "AR0234" and main_name.lower() in item[3].name.lower()]
    if len(mains) != 1:
        refuse(f"1 AR0234 with {main_name!r} in its name is needed, and {len(mains)} are plugged in")
    main = mains[0]
    port, speed = main[0], main[2]
    if speed < 5000:  # first: at USB 2 speed, the camera is in the other half of the hub, so its port is another one too
        refuse(f"the camera at {port}: this cable runs at USB 2 speed: use a USB 3 cable, and push each plug in fully. "
               "Then start this step again")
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
    if arm == "B" and (len(slow) != 2 or len({item[1] for item in slow}) != 2):  # the bus refuses two OV9281 beside each other
        refuse(f"2 USB 2 cameras of different models in the same hub are needed, and it has "
               f"{' and '.join(MODELS[item[1]] for item in slow) or 'none'}")
    if arm == "C" and len(fast) != 1:
        refuse(f"1 more USB 3 camera in the same hub is needed, and it has {len(fast)}")
    facts = dict(name=name_of(main[3]), others=others, port=port, hub=half, devnum=system.read_text(f"{main[3].usb_dir}/devnum"), boot=boot,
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


def name_of(camera) -> str:
    """The name in sysfs. The driver can give a name two times: `DCXIN Camera: DCXIN Camera`."""
    return camera.name.split(":")[0].strip()


def refuse_held(environ) -> None:
    """Each arm needs its own cameras, so no camera can be held out of this run."""
    if environ.get("SKELLYCAM_HARDWARE_HOLD", "").strip():
        raise Refused("SKELLYCAM_HARDWARE_HOLD is set, and this run cannot leave a camera out. Unset it")


def find_camera(system_now, main_name: str, say, sleep=time.sleep, seconds: float = 120.0) -> bool | None:
    """Tell which AR0234 a person unplugs: True when it is the camera under test, None when nobody does it in time.
    `system_now()` gives the system of each look. It reads sysfs and opens no node."""
    def look():
        system = system_now()
        return {port: name_of(camera) for camera in detect.scan(system, probe=False).cameras
                for port, usb_id in [port_and_id(camera)] if MODELS.get(usb_id) == "AR0234"}
    before = look()
    say(f"The AR0234 cameras: {'; '.join(f'{name} at {port}' for port, name in sorted(before.items())) or 'none'}. "
        "Unplug one of them now.")
    for _ in range(round(seconds / 0.5)):
        sleep(0.5)
        now = look()
        for port in sorted(before.keys() - now.keys()):
            found = main_name.lower() in before[port].lower()
            say(f"The {before[port]} at {port} is unplugged. It {'IS' if found else 'is NOT'} the camera under test.")
            return found
        before = now
    say("No AR0234 was unplugged.")
    return None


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


def headers(data: bytes) -> tuple[list, list, list]:
    """([flags in hex, how many follow each other], each PTS in order, the PTS of each whole header) of a metadata buffer.
    A packet can come with no UVC header: the driver then reads image bytes as the header, and its PTS is wrong
    ([M] ADR-V9AG). The length in a whole header is that of the fields that its flags name, and at most 12."""
    found, whole, offset = meta.blocks(data), [], 0
    for block in found:
        fields = (4 if block.pts is not None else 0) + (6 if block.stc is not None else 0)
        if block.pts is not None and 2 + fields <= data[offset + 10] <= 12:
            whole.append(block.pts)
        offset += 12 + fields
    runs = [[f"{flags:02x}", len(list(same))] for flags, same in groupby(block.flags for block in found)]
    return runs, [pts for pts, _ in groupby(block.pts for block in found if block.pts is not None)], whole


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
        self._pts = self._last_pts = None  # the certain PTS of the last image, and the last one of all
        self._open_run = 0
        self._numbers = []  # (number, PTS, driver time) of each image with a certain PTS
        self._sequence = self._mark_ns = None
        self.first_ns = self.last_ns = None

    def add(self, buffer: Buffer, flags: list, pts: list) -> None:
        """`pts`: the PTS of each whole header."""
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
        certain = pts[-1] if len(pts) >= 2 else None
        if buffer.part == Part.IMAGE.value:
            self._count_image()
            self._image = _image_of(buffer, buffer.corrupt)
            if certain == self._last_pts and not buffer.marks & 1:
                certain = None  # the packets before the first image data have the PTS of the image before
            self._pts, self._open_run = None, 0
            self._certain(buffer, certain)
            return
        c["pieces"] += 1
        if certain is None:
            c["pieces_with_no_pts"] += 1
        elif self._pts is None:  # the first piece of this image that shows its PTS
            self._certain(buffer, certain)
        elif certain != self._pts:  # the open case of 10.1: another image, and the app gives it no number
            self._count_image()
            self._image = _image_of(buffer, True)
            c["open_cases"] += 1
            self._pts = self._last_pts = certain
            self._open_run += 1
            self.longest_open_run = max(self.longest_open_run, self._open_run)
            return
        if self._image is not None:
            self._image["buffers"] += 1
            self._image["end"] |= buffer.marks & 2

    def _certain(self, buffer: Buffer, pts: int | None) -> None:
        if pts is not None:
            self._pts = self._last_pts = pts
            self._numbers.append((buffer.number, pts, buffer.driver_ns))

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
                    seconds=round((self.last_ns - self.first_ns) / 1e9, 3) if self.first_ns is not None else 0.0,
                    first_arrival_ns=self.first_ns, last_arrival_ns=self.last_ns)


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
        flags, pts, whole = headers(buffer.meta) if buffer.meta else ([], [], [])
        self.counts.add(buffer, flags, whole)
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
    fails (for example a false "too fast") is a result, and one more start replaces it. The summary does not compare it."""
    SAMPLE_S, MORE_STARTS = 0.1, 1

    def __init__(self, app, system, cameras, files, part, *, buffers, images=IMAGES, rounds=ROUNDS, **options):
        super().__init__(app, system, cameras, files, part, rounds=rounds, look_s=1.0, **options)
        self.buffers, self.images, self.start, self.streamed, self.reasons = buffers, images, 0, [], set()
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
                self.watch = Watch(self.app, self.system, self.cameras)  # `super().run()` stopped its own
                self._close()
            finally:
                self.watch.stop()
                signal.signal(signal.SIGINT, old)
            raise EndedByPerson("a person ended the step") from None
        self._after()

    def _after(self) -> None:
        """After the last close: is the record of the buffers complete?"""
        ended = {(line["start"], line["camera"]) for line in lines_of(self.buffers)
                 if line["run"] == self.utc and line.get("final")}
        lost = set(self.streamed) - ended
        if not self.streamed:
            self.problems.append(f"step {self.part}: {NO_START}: {'; '.join(sorted(self.reasons))}")
        elif lost:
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
            facts = self._request(f"{fps:g} fps", list(self.by_label), run=self.utc, start=self.start, fps=fps)
            down = {label: f"{label} is {self._state(label)}: {fact['code']} ({fact['reason']})"
                    for label, fact in facts.items() if self._state(label) not in ("ready", "too_slow")}
            if not down:
                self.streamed += [(self.start, label) for label in self.by_label]
                self._stream(fps)
                return
            self.reasons |= set(down.values())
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
        began, warned, changes, all_ran = time.monotonic(), dict.fromkeys(self.used, False), [], True
        while (now := time.monotonic() - began) < seconds:
            for label in sorted(self.used):
                on = any(item["kind"] == "corrupt_images"
                         for item in self.app.status(self.by_label[label].camera_id)["warnings"] or [])
                if on != warned[label]:
                    warned[label] = on
                    changes.append([round(now, 1), label, "on" if on else "off"])
            if any(self._state(label) not in ("ready", "too_slow") for label in self.used):
                all_ran = False
                break
            time.sleep(min(self.SAMPLE_S, max(seconds - now, 0)))
        self.files.record(part=self.part, round=self.round, kind="look", run=self.utc, start=self.start, fps=fps,
                          all_ran=all_ran, seconds=round(time.monotonic() - began, 1), warning_changes=changes,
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
LEAST_A = 3  # with fewer A steps, their spread is not known
FACTOR = 1.5
# the 97.5 % point of the t distribution for the number of A steps less 1
T_975 = {2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447}
MOST_OF = ("most_buffers_of_an_image", "longest_open_run", "longest_ms_with_no_mark")
CLEAR = ("more", "same", "less", "near 0")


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


def spread_of(base: list[tuple]) -> float | None:
    """How much more the A steps differ than chance gives: 1 for chance, never less. None: too few steps to know it. The
    corrupt images come in groups, and the share of a start and of a step can change: all of it is in this number."""
    corrupt, exposure = map(sum, zip(*base)) if base else (0, 0)
    if len(base) < LEAST_A or not corrupt:
        return None
    expected = [corrupt * part / exposure for _, part in base]
    return max(1.0, sum((count - want) ** 2 / want for (count, _), want in zip(base, expected)) / (len(base) - 1))


def compare(base: list[tuple], other: list[tuple]) -> str:
    """How the share of the steps of an arm stands to that of the A steps. Each step is (corrupt images, exposure), and the
    exposure is the images or the bytes. The answer comes from the 95 % interval of the ratio, widened by `spread_of`:
    "same" when a factor of 1.5 is outside it on both sides, "more" or "less" when 1 is outside it, else "unclear".
    "near 0": at most a tenth of the share of A, and less than half of it at the 97.5 % limit of the count (3.7 for none)."""
    (k0, n0), (k1, n1) = (map(sum, zip(*steps)) if steps else (0, 0) for steps in (base, other))
    if not n0 or not n1 or k0 < LEAST_CORRUPT:
        return "no comparison"
    spread = spread_of(base)
    if spread is None:
        return "unclear"
    if k1 / n1 <= 0.1 * k0 / n0 and (k1 + 2 * math.sqrt(k1 * spread) + 3.7 * spread) / n1 < 0.5 * k0 / n0:
        return "near 0"
    middle = math.log(((k1 + 0.5) / n1) / ((k0 + 0.5) / n0))
    half = T_975[min(len(base) - 1, max(T_975))] * math.sqrt(spread * (1 / (k0 + 0.5) + 1 / (k1 + 0.5)))
    if -math.log(FACTOR) < middle - half and middle + half < math.log(FACTOR):
        return "same"
    if middle + half < 0:
        return "less"
    return "more" if middle - half > 0 else "unclear"


def summarize(results: Path) -> dict:
    """The results of a session. It reads the counts in the lines of the buffers, so a step that a freeze cut counts too."""
    entries, opens = lines_of(results), {}
    whole = {(entry["part"], entry["run"], entry["start"]) for entry in entries
             if entry.get("kind") == "look" and entry["all_ran"]}  # in each other start, a camera was down, or it was cut
    for step in STEPS:
        for line in lines_of(paths_of_step(results, step)[1]):
            if line["kind"] == "counts":  # the counts since the open: the last line of an open is right
                opens[step, line["run"], line["start"], line["camera"]] = line
    rows, main = [], {}
    for step in STEPS:
        starts = [entry for entry in entries if entry.get("kind") == "request" and entry["part"] == step]
        looks = [entry for entry in entries if entry.get("kind") == "look" and entry["part"] == step]
        for fps, camera in sorted({(line["fps"], line["camera"]) for key, line in opens.items() if key[0] == step}):
            counted = [line for key, line in sorted(opens.items(), key=lambda item: item[0]) if key[:3] in whole
                       and (line["part"], line["fps"], line["camera"]) == (step, fps, camera)]
            total = merged(counted)
            facts = [start["cameras"][camera] for start in starts if start["fps"] == fps and camera in start["cameras"]]
            changes = [change for look in looks if look["fps"] == fps for change in look["warning_changes"]
                       if change[1] == camera]
            rows.append(dict(step=step, camera=camera, fps=fps, **total, starts=len(facts),
                             per_start=[round(1000 * line["corrupt"] / line["images"], 1) for line in counted if line["images"]],
                             too_fast=sum(fact["code"] == "rate-high" for fact in facts),
                             reserved_mbit_s=next((fact["usb_alt_mbit_s"] for fact in facts if fact["usb_alt_mbit_s"]), None),
                             warning_on=sum(change[2] == "on" for change in changes),
                             warning_off=sum(change[2] == "off" for change in changes)))
            if camera == MAIN and total["images"]:
                main[step, fps] = total
    def steps_of(arm, exposure, rate=None):
        return [(total["corrupt"], total[exposure]) for (step, fps), total in main.items()
                if arm_of(step) == arm and rate in (None, fps)]
    base = steps_of("A", "images")
    against = {arm: compare(base, steps_of(arm, "images")) for arm in "BCFJ" if steps_of(arm, "images")}
    against |= {f"E at {fps:g} fps": compare(steps_of("A", "bytes"), steps_of("E", "bytes", fps))
                for step, fps in main if arm_of(step) == "E"}
    missing = {arm: text for arm, text in ARMS.items() if not steps_of(arm, "images")}
    return dict(rows=rows, against=against, spread=spread_of(base), missing=missing | NOT_IN_THIS_RUN,
                a_per_1000=[round(1000 * corrupt / images, 2) for corrupt, images in base], **predictions(against, bool(base)))


def predictions(against: dict, has_a: bool) -> dict:
    """What the arms say about the two predictions: "fits", "does not fit" or "not decided". An arm that is missing or not
    clear never speaks against a prediction. When more load and another cable both change the share, nothing is decided: a
    change in F alone does not deny overload."""
    rates = {name: answer for name, answer in against.items() if name.startswith("E ")}
    b, c, f, j = (against.get(arm) if against.get(arm) in CLEAR else None for arm in "BCFJ")
    more, changed = "more" in (b, c), f in ("more", "less", "near 0")
    overload = cable = "not decided"
    if (b and c and not more) or j in ("same", "more"):
        overload = "does not fit"
    elif more and b and c and f == "same" and j == "near 0":
        overload = "fits"
    if (more and f == "same") or "more" in rates.values():
        cable = "does not fit"
    elif b == c == "same" and changed and j == "near 0" and all(answer in CLEAR for answer in rates.values()):
        cable = "fits"
    text = {("fits", "does not fit"): "The overload prediction fits.",
            ("does not fit", "fits"): "The prediction for a cable, a plug or the signal fits."}.get(
        (overload, cable), "No prediction fits fully.")
    if "not decided" in (overload, cable):
        text = "The session does not decide between the predictions." if overload == cable else text
    if more:
        text += f" More load gives more corrupt images ({' and '.join(arm for arm in 'BC' if against.get(arm) == 'more')} against A)."
    if more and changed:
        text += " Another cable changes the share too."
    if not has_a:
        text = "There is no step A, so nothing can be compared."
    unclear = [name for name, answer in against.items() if answer not in CLEAR]
    if unclear:
        text += f" Not clear: {', '.join(unclear)}. Not clear does not mean that there is no difference."
    if f == "same" and b == c == "same":
        text += " Another cable changed nothing: the arms G, H, I and K are needed to tell more."
    if j in ("same", "more"):
        text += " The camera has corrupt images with no hub too."
    if more and rates and all(answer in ("same", "less", "near 0") for answer in rates.values()):
        text += " The rates of E show no more corrupt images for each GB, and overload predicts more."
    return dict(overload=overload, cable_plug_or_signal=cable, text=text)


def markdown(found: dict) -> str:
    def table(head, rows):
        return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
                *("| " + " | ".join("-" if cell is None else str(cell) for cell in row) + " |" for row in rows), ""]
    rows, out = found["rows"], ["## The corrupt images", ""]
    out += table(("Step", "Camera", "fps", "Images", "Corrupt", "for 1000 images", "in each start", "for each GB", "Split", "Cut",
                  "Only the flag", "Sent Mbit/s", "Reserved Mbit/s"),
                 [(row["step"], row["camera"], f"{row['fps']:g}", row["images"], row["corrupt"], row["per_1000"],
                   ", ".join(map(str, row["per_start"])), row["per_gb"],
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
    spread = (f"Spread not known: it needs {LEAST_A} steps A or more" if found["spread"] is None else
              f"They differ {found['spread']:.1f} times as much as independent images would (1 is chance)")
    out += [f"The A steps: {', '.join(map(str, found['a_per_1000'])) or 'none'} corrupt for 1000 images. {spread}.", "",
            f'"Same" means that a factor of {FACTOR} is excluded. "Unclear" means that the session cannot tell. Only starts in '
            "which each camera of the step ran are counted.", "",
            f"Overload: {found['overload']}. Cable, plug or signal: {found['cable_plug_or_signal']}. {found['text']}", "",
            f"Missing arms: {'; '.join(f'{arm} ({text})' for arm, text in found['missing'].items())}.", "",
            "This summary does not say which part is broken. The bits of the buffers alone are no proof."]
    return "\n".join(out)


if __name__ == "__main__":
    if sys.argv[1] == "--find":
        from skellycam.core.camera.capture.v4l2.device import V4L2System

        logging.disable(logging.WARNING)  # each look would warn about the equal serial numbers
        find_camera(V4L2System, sys.argv[2], print)
    else:
        print(markdown(summarize(Path(sys.argv[1]))))

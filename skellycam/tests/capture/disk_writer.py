"""The two helper processes of T-UNX-221 (`corrupt_cause_run.py`): `DiskWriter` of the step C5 and `MemoryFreer` of the step C6.

**`DiskWriter`** writes to the disk what a recording writes, with no recording. It starts this file as a small process of its own. The process imports the standard library only. It copies the pattern of
`take_recorder/camera_writer.py` and `mkv.py`:

- For each camera one thread, one file for the images and one for the rows. Each file is new, is open with no buffer and grows until the end,
  to about 80 GB for all files of a part. So the kernel must free old file memory as in a recording.
- For each image the pieces of 32 KB that PyAV gives, then one row of 66 bytes. The sizes and the rate come from the recording before it.
- Each second an `fsync` of the image file, then one of the row file. One more of both at the end.

What it does not copy:

- The processes. A recording writes from the process of each camera. Here one process with four threads writes all files.
- The sizes. In a recording each image has its own size. Here each image of a camera has the mean size of the recording before.
- The MKV headers. The image file has no headers: it is not an MKV.
- The processor work of the recorder. In a recording, a thread in the process of each camera takes each image from a queue, reads its JPEG header, puts it
  into the MKV with PyAV and makes a row with a CRC. It shares the Python lock with the thread that takes the buffers of the camera.
- The memory of the images. The recorder writes each image from the memory where the camera process put it. Here the images come from 256 MB of
  random bytes, which are ready before the cameras start. The bytes come again after some seconds, at another place in the file.
- The SHA-256 of the first 30 images of a recording, and the small files of a recording at its start and its end.

The frame ring in shared memory, with its copy and its CRC of each image, is the same with and without a recording. So it is no difference.

**Limits.** The process makes its own new folder and writes nowhere else. It stops writing when the parent says so or closes the pipe, when the
parent is gone, when less than `keep` bytes are free, after its longest time, at SIGTERM and at an error. After the word `stop` of the parent its
files stay until the word `delete`, or until the parent is gone. After each other end it deletes them at once. When it ends by force, the
parent deletes the same files. They stay only when both processes end by force. No call deletes a file with another name.

**`MemoryFreer`** lets the app record with no write to the disk. It makes a new folder in /dev/shm, which is a file system in memory, and the app
records into it. The process frees the memory of each MKV file behind the write position, with `fallocate` and a punched hole. The size of the file
and the place of each later byte do not change, so the recorder does its full work. The first `HEAD_BYTES` and the last `TAIL_BYTES` of each file stay: the
recorder writes the first ones again at its close, and it reads the first and the last image. The files of the rows stay whole.
Each other way changes the recorder or needs more rights: a device that drops its data, a pipe in place of a file, or a file system of our own.

The process touches only files in its folder and follows no link. It reports when the folder holds more than `most` bytes, when less than `least`
bytes of memory are available, after its longest time, at SIGTERM and at an error. The run then ends the part. Until the word `stop` it goes on to free
memory, because the app still writes. The whole folder goes at the word `delete`, when the pipe closes and when the parent is gone. When the
process ends by force, the parent deletes the folder. It stays only when both processes end by force.

The run does not trust the process: at each `why_ended` it reads both limits itself. The process sets the time of the file `alive` in its folder at each
pass. When that time is older than `SILENT_S`, the run ends the process by force.
"""

import ctypes
import json
import os
import select
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path

POOL_BYTES, PIECE_BYTES, ROW_BYTES, FSYNC_S = 256_000_000, 32768, 66, 1.0
STOPPED = "the parent stopped it"
KINDS = ("images", "rows")
MOST_HELD, LEAST_AVAILABLE, HEAD_BYTES, TAIL_BYTES, STEP_BYTES = 3_000_000_000, 6_000_000_000, 16 << 20, 64 << 20, 65536
ALIVE, SILENT_S = "alive", 3.0
PUNCH_AND_KEEP_SIZE = 0x02 | 0x01  # FALLOC_FL_PUNCH_HOLE, FALLOC_FL_KEEP_SIZE of linux/falloc.h


def files_of(folder: Path, label: str) -> list[Path]:
    return [Path(folder) / f"writer-{label}.{kind}" for kind in KINDS]


def delete_own(folder: Path, labels) -> None:
    """Delete the files of the writer, and the folder when nothing else is in it."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return
    for path in [path for label in labels for path in files_of(folder, label)]:
        path.unlink(missing_ok=True)
    with suppress(OSError):  # a file of someone else is in it: it stays, and the folder too
        folder.rmdir()


class CameraFiles(threading.Thread):
    """The two files of one camera. `size`: the bytes of an image. `phase`: 0 to 1 of a period."""

    def __init__(self, folder: Path, label: str, size: int, rate: float, pool: bytes, phase: float, stop: threading.Event):
        super().__init__(name=f"writer {label}", daemon=True)
        self.paths, self.size, self.rate = files_of(folder, label), size, rate
        self.pool, self.phase, self.stop = memoryview(pool), phase, stop
        self.place = round(phase * (len(pool) - size))
        self.written, self.fsyncs, self.most_late_s, self.error = 0, 0, 0.0, None

    def run(self) -> None:
        try:
            with self.paths[0].open("xb", buffering=0) as images, self.paths[1].open("xb", buffering=0) as rows:
                self._write(images, rows)
                self._sync(images, rows)
        except Exception as error:  # noqa: BLE001 - the main thread tells it
            self.error = f"{type(error).__name__}: {error}"
            self.stop.set()

    def _write(self, images, rows) -> None:
        began = synced = time.monotonic()
        number = 0
        while not self.stop.is_set():
            wait = began + (number + self.phase) / self.rate - time.monotonic()
            if wait > 0 and self.stop.wait(wait):
                return
            self.most_late_s = max(self.most_late_s, -wait)
            if self.place + self.size > len(self.pool):
                self.place = (self.place * 31 + 4099) % 65536  # another start in each pass
            for start in range(self.place, self.place + self.size, PIECE_BYTES):
                self._all(images, self.pool[start:min(start + PIECE_BYTES, self.place + self.size)])
            self._all(rows, self.pool[self.place:self.place + ROW_BYTES])
            self.place += self.size
            self.written += self.size + ROW_BYTES
            number += 1
            now = time.monotonic()
            if now - synced >= FSYNC_S:
                self._sync(images, rows)
                synced = now

    def _sync(self, *files) -> None:
        for file in files:
            os.fsync(file.fileno())
            self.fsyncs += 1

    @staticmethod
    def _all(file, data) -> None:
        while data:
            data = data[file.write(data):]


# ----- the free of the memory -----

def available_memory() -> int:
    """The bytes that programs can still get, as the kernel estimates them."""
    return next(int(line.split()[1]) * 1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))


def held_by(folder: Path) -> int:
    """The bytes of memory that the files of the folder hold."""
    held = 0
    for path in Path(folder).rglob("*"):
        with suppress(FileNotFoundError):
            held += path.lstat().st_blocks * 512
    return held


def why_too_much(folder: Path, most: int, least: int) -> tuple[str | None, int, int]:
    """(why the part must end, or None; the bytes that the folder holds; the bytes that programs can still get)"""
    held, available = held_by(folder), available_memory()
    return (f"the folder in memory holds more than {most / 1e9:g} GB" if held > most else
            f"less than {least / 1e9:g} GB of memory are available" if available < least else None), held, available


def sign_of_life(folder: Path) -> None:
    """The time of the file is the monotonic time, which no setting of the clock moves."""
    now = time.monotonic_ns()
    os.utime(folder / ALIVE, ns=(now, now))


def delete_folder(folder: Path, limit_s: float = 20.0) -> None:
    """Delete the folder and all in it. A camera process can still write for a moment, so there is more than one try."""
    folder, end = Path(folder), time.monotonic() + limit_s
    while folder.is_dir() and not folder.is_symlink():
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists() or time.monotonic() > end:
            return
        time.sleep(0.1)


class Holes:
    """Frees the MKV files of one folder behind their write position. `most_ms`: the longest free."""

    def __init__(self, folder: Path, head: int, tail: int):
        self.folder, self.head, self.tail, self.device = Path(folder), head, tail, os.stat(folder).st_dev
        self.done, self.freed, self.most_ms = {}, 0, 0.0
        self.call = ctypes.CDLL(None, use_errno=True).fallocate
        self.call.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_long, ctypes.c_long)

    def free(self) -> None:
        for path in self.folder.rglob("*.mkv"):
            if path.is_symlink():
                continue
            try:
                handle = os.open(path, os.O_RDWR | os.O_NOFOLLOW)
            except FileNotFoundError:
                continue
            try:
                self._free(handle)
            finally:
                os.close(handle)

    def _free(self, handle: int) -> None:
        facts = os.fstat(handle)
        if not stat.S_ISREG(facts.st_mode) or facts.st_dev != self.device or facts.st_nlink != 1:
            return
        begin, end = self.done.get(facts.st_ino, self.head), (facts.st_size - self.tail) // STEP_BYTES * STEP_BYTES
        if end <= begin:
            return
        at = time.monotonic()
        if self.call(handle, PUNCH_AND_KEEP_SIZE, begin, end - begin):
            raise OSError(ctypes.get_errno(), "fallocate failed")
        self.most_ms = max(self.most_ms, (time.monotonic() - at) * 1000)
        self.freed += end - begin
        self.done[facts.st_ino] = end


def free_all(plan: dict, folder: Path, signals: list) -> str:
    """Free the memory until a word of the parent or its end. Tell the facts one time: at the first report, or at the end."""
    began, cpu, holes, told = time.monotonic(), time.process_time(), Holes(folder, plan["head"], plan["tail"]), False
    most_held, least_available = 0, available_memory()

    def tell(why: str, error: str | None = None) -> None:
        with suppress(OSError):  # the parent is gone
            print(json.dumps(dict(why=why, error=error, seconds=round(time.monotonic() - began, 1), freed_mb=round(holes.freed / 1e6, 1),
                                  most_held_mb=round(most_held / 1e6, 1), least_available_mb=round(least_available / 1e6), most_ms=round(holes.most_ms, 1),
                                  cpu_s=round(time.process_time() - cpu, 1))), flush=True)
    while True:
        if select.select([0], [], [], 0.2)[0]:
            end = STOPPED if os.read(0, 64) == b"stop\n" else "the parent ended it"
            break
        if os.getppid() != plan["parent"]:
            end = "the parent is gone"
            break
        error = None
        try:
            holes.free()
        except OSError as found:
            error = f"{type(found).__name__}: {found}"
        sign_of_life(folder)
        too_much, held, available = why_too_much(folder, plan["most"], plan["least"])
        most_held, least_available = max(most_held, held), min(least_available, available)
        why = ("an error" if error else "it got SIGTERM" if signals else too_much if too_much else
               "its longest time is over" if time.monotonic() - began > plan["seconds"] else None)
        if why and not told:
            tell(why, error)
            told = True
    if not told:
        tell(end)
    return end


# ----- the process -----

def why_it_ends(plan: dict, began: float, stop: threading.Event, signals: list) -> str | None:
    """One look. It waits at most 0.2 s for a word of the parent."""
    if select.select([0], [], [], 0.2)[0]:
        return STOPPED if os.read(0, 64) == b"stop\n" else "the parent ended it"  # "delete", or the pipe is closed
    if os.getppid() != plan["parent"]:
        return "the parent is gone"
    if signals:
        return "it got SIGTERM"
    if stop.is_set():
        return "an error"
    disk = os.statvfs(plan["folder"])
    if disk.f_bavail * disk.f_frsize < plan["keep"]:
        return f"less than {plan['keep'] / 1e9:g} GB are free"
    if time.monotonic() - began > plan["seconds"]:
        return "its longest time is over"
    return None


def main(plan: dict) -> None:
    """The process. Its lines: `ready` when the bytes are there, then after the line `go` of the parent and the end of the writes, the facts."""
    signals, stop, folder = [], threading.Event(), Path(plan["folder"])
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl-C goes to the parent, which then ends this process
    signal.signal(signal.SIGTERM, lambda *_: signals.append(1))
    writes = plan["job"] == "write"
    pool = os.urandom(plan["pool"]) if writes else b""
    print(json.dumps(dict(ready=True)), flush=True)

    def no_word() -> bool:
        """Wait at most 0.2 s. False: the parent said something or closed the pipe, or it is gone, or SIGTERM came."""
        return not select.select([0], [], [], 0.2)[0] and not signals and os.getppid() == plan["parent"]
    while no_word():
        pass
    if not select.select([0], [], [], 0)[0] or os.read(0, 64) != b"go\n":  # with no buffer of Python: "go" and "stop" can come together
        if not writes:
            delete_folder(folder)
        return
    if writes:
        folder.mkdir()  # an error when it exists: the folder is never one of someone else
    try:
        why = write_all(plan, folder, pool, stop, signals) if writes else free_all(plan, folder, signals)
        while why == STOPPED and no_word():  # the files stay as long as those of a recording
            pass
    finally:
        if writes:
            delete_own(folder, plan["sizes"])
        else:
            delete_folder(folder)


def write_all(plan: dict, folder: Path, pool: bytes, stop: threading.Event, signals: list) -> str:
    """Write until an end, tell the facts to the parent and give the reason of the end. No thread writes after it."""
    began, cpu, sizes = time.monotonic(), time.process_time(), plan["sizes"]
    streams = [CameraFiles(folder, label, size, plan["rate"], pool, index / len(sizes), stop) for index, (label, size) in enumerate(sizes.items())]
    try:
        for stream in streams:
            stream.start()
        while (why := why_it_ends(plan, began, stop, signals)) is None:
            pass
        seconds = time.monotonic() - began
    finally:
        stop.set()
        for stream in streams:
            if stream.ident is not None:
                stream.join()
    written = sum(stream.written for stream in streams)
    with suppress(OSError):  # the parent is gone
        print(json.dumps(dict(
            why=why, error=next((stream.error for stream in streams if stream.error), None), seconds=round(seconds, 1), written_mb=round(written / 1e6, 1),
            mb_s=round(written / 1e6 / seconds, 2), fsyncs=sum(stream.fsyncs for stream in streams), cpu_s=round(time.process_time() - cpu, 1),
            most_late_ms=round(max(stream.most_late_s for stream in streams) * 1000, 1))), flush=True)
    return why


# ----- the side of the run -----

class Helper:
    """A helper process, from the side of the run. `ENDS`: the text for a process that ended or reported before the end of its part."""
    ENDS = ""

    def _begin(self, folder: Path, **plan) -> None:
        self.folder, self.facts = Path(folder), None
        plan = dict(plan, folder=str(folder), parent=os.getpid())
        self.process = subprocess.Popen([sys.executable, "-I", __file__, json.dumps(plan)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True)
        if not (self._line(30.0) or {}).get("ready"):
            self.delete(5.0)
            raise ValueError("the helper process did not get ready")

    def _delete_files(self) -> None:
        raise NotImplementedError

    def _line(self, limit_s: float) -> dict | None:
        """The next line of the process, or None: it did not come in time, or the process ended with none."""
        if not select.select([self.process.stdout], [], [], limit_s)[0]:
            return None
        line = self.process.stdout.readline()
        return json.loads(line) if line.strip() else None

    def _say(self, word: str) -> None:
        with suppress(OSError, ValueError):  # it ended, or the pipe is closed
            self.process.stdin.write(f"{word}\n")
            self.process.stdin.flush()

    def go(self) -> None:
        self._say("go")

    def why_ended(self) -> str | None:
        """Why the process ended on its own, or what it reported. None: it runs, and all is good."""
        if self.facts is None and select.select([self.process.stdout], [], [], 0)[0]:  # a line, or the end of the process
            self.facts = self._line(0.0) or dict(why="it ended with no word")
        return None if self.facts is None else self.facts.get("error") or self.facts["why"]

    def stop(self, limit_s: float = 30.0) -> dict:
        """End the work of the process, and give the facts. The files stay until `delete`. A second call does nothing more."""
        if self.facts is None:
            self._say("stop")
            self.facts = self._line(limit_s) or dict(why="it gave no facts")
        return self.facts

    def delete(self, limit_s: float = 60.0) -> bool:
        """Delete the files and end the process, also when it still writes. False: the process still runs after SIGKILL, or its folder stays."""
        if self.process.returncode is None:
            self._say("delete")
            try:
                self.process.wait(limit_s)
            except subprocess.TimeoutExpired:
                self.process.kill()
                try:
                    self.process.wait(5.0)
                except subprocess.TimeoutExpired:  # a write that hangs in the kernel: its files must stay
                    return False
            for pipe in (self.process.stdin, self.process.stdout):
                with suppress(OSError):
                    pipe.close()
        self._delete_files()  # nothing is there after a normal end
        return not self.folder.exists()


class DiskWriter(Helper):
    """The writer of C5. `sizes`: {label: the bytes of an image}. `rate`: images a second of each camera."""
    ENDS = "the writer ended before the part"

    def __init__(self, folder: Path, sizes: dict, rate: float, seconds: float, keep: int, pool: int = POOL_BYTES):
        folder, self.sizes = Path(folder), {label: round(size) for label, size in sizes.items()}
        if folder.exists() or not self.sizes or max(self.sizes.values()) > pool // 2 or min(self.sizes.values()) <= 0 or rate <= 0:
            raise ValueError(f"the writer cannot start with the folder {folder.name}, the sizes {self.sizes} and the rate {rate}")
        self._begin(folder, job="write", sizes=self.sizes, rate=rate, seconds=seconds, keep=keep, pool=pool)

    def _delete_files(self) -> None:
        delete_own(self.folder, self.sizes)


class MemoryFreer(Helper):
    """The helper of C6. `folder` is new, and the app can record into it at once. `name`: the begin of its name."""
    ENDS = "the helper that frees the memory ended the part"

    def __init__(self, name: str, seconds: float, place: Path = Path("/dev/shm"), most: int = MOST_HELD, least: int = LEAST_AVAILABLE,
                 head: int = HEAD_BYTES, tail: int = TAIL_BYTES):
        if (available := available_memory()) < least:
            raise ValueError(f"only {available / 1e9:.1f} GB of memory are available, and {least / 1e9:g} GB must be")
        self.most, self.least, folder = most, least, Path(tempfile.mkdtemp(prefix=f"{name}-", dir=place))
        try:
            (folder / ALIVE).touch()
            sign_of_life(folder)
            self._begin(folder, job="free", seconds=seconds, most=most, least=least, head=head, tail=tail)
        except BaseException:
            delete_folder(folder)
            raise
        self.go()

    def why_ended(self) -> str | None:
        """Also what this side finds: a limit, or a process that gives no sign of life. It then ends the process by force."""
        if why := super().why_ended():
            return why
        try:
            why, *_ = why_too_much(self.folder, self.most, self.least)
            silent = time.monotonic_ns() - (self.folder / ALIVE).stat().st_mtime_ns > SILENT_S * 1e9
        except FileNotFoundError:  # a process that crashes deletes its folder before it ends
            self.facts = self._line(2.0) or dict(why="it ended with no word, and its folder is gone")
            self.process.kill()
            return super().why_ended()
        if why is None and silent:
            self.process.kill()
            why = f"no sign of life for {SILENT_S:g} s"
        if why:
            self.facts = dict(why=why)
        return why

    def _delete_files(self) -> None:
        delete_folder(self.folder)


if __name__ == "__main__":
    main(json.loads(sys.argv[1]))

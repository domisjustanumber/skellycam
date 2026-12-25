"""What the runs on the real cameras need from the operating system (specs/windows-capture.md 16.9).

`fast_run.py`, `corrupt_cause_run.py` and their base classes in `night_run.py`, `hub_corrupt_run.py` and `hub_run.py` are the same on each
system. The parts that differ are the functions of `INTERFACE`, in one module for each system: `run_linux.py` and `run_windows.py`.
`here()` imports the module of this system at its first call. So each shared file can be imported with no V4L2 and no `fcntl`. A
function of a shared file that only a Linux run calls, for example the hub test, imports its Linux parts itself.

`system` is what `real_system()` gave, or its fake: on Linux `V4L2System`, on Windows `WindowsSystem`.

| Name | What it gives |
|---|---|
| `real_system()` | the `system` of the other functions |
| `scan(system)` | the cameras that are plugged in now. It opens none |
| `port_and_id(camera)` | (the USB port, the USB id) of one of them; empty texts for a camera that is no USB device |
| `product_text(camera)` | the name that the camera itself gives |
| `speed_of(system, camera)` | the speed of its USB link in Mbit/s; 0 when it is not known |
| `alt_paths(system, camera)` | where the system tells if it streams, one for each streaming interface |
| `usb_facts(system, camera, name)` | the fields `alt_path` and `reserved` of its `HubCamera`. `Refused` when they cannot be read |
| `usb_setting(system, alt_path)` | the text of its USB setting now: "0" when it reserves nothing. None: not known |
| `refuse_when_in_use(system, found, proc)` | nothing. `Refused` when a program uses a camera of the run |
| `refused_for_bandwidth(code, native_code, others_stream)` | if a failure is a refusal for bandwidth, or can be one. `others_stream`: another camera of the run streams |
| `close_tries(t_close_ms)` | how many tries to free the bandwidth a close of this length had |
| `system_version(system)` | the version of the system, for the results |
| `system_lines(since_s, about)` | the lines of the system log about USB since a time, or a text that tells why they cannot be read |
| `package_temperature()` | the heat of the processor in C, or None. Windows: of the hottest of the thermal zones of the firmware and the NVIDIA graphics chips |
| `zones_near_a_trip()` | a text for each other sensor that is near its limit. Windows: for each sign that the processor is throttled, and for a hot graphics chip |
| `no_heat_stop()` | why nothing here can end a run that is too hot, or None |
| `on_ac_power()` | False when the computer runs on its battery. None: not known, or it has no battery |
| `memory_mb(names, skip)` | {the name of a process: its memory in MB} of this process and its children |
| `file_system(place, mounts)` | the type of the file system of a path, or None |
| `memory_folder()` | a folder whose files are in the memory and not on a disk |
| `lock(file)` | nothing. `BlockingIOError` when another process holds the lock of this file |
| `sync_all(folder)` | nothing. Each file and each folder below `folder` is then on the disk |
| `SystemLook(folder)` | an object whose `row(celsius)` gives the values of `COLUMNS` of `corrupt_cause_run.py`, also if the screen is on |
| `ClockData(source, path)` | the hook in the capture source that writes one `CLOCK_ROW` for each buffer. It has `close(until)` |
| `guarded_app(monkeypatch, system, allowed)` | the app of the product with the real cameras. It opens only the cameras of `allowed`, {port: USB id} |
| `stay_awake(screen_on)` | nothing (`with stay_awake(True):`). The computer does not sleep in it. True: Windows keeps the screen on too. False: nothing of the suite keeps it on |
| `screen_on()` | if the screen is on, or None when the system does not tell it. A dimmed screen is on |
| `screen_off_after()` | the seconds with no input after which the system turns the screen off on mains power, by the setting of the user. 0: never. None: not known. `TELLS_SCREEN_TIME`: if the part reads this setting |

`NOT_MEASURED` of each module names what this system cannot measure: a key of `CAN_BE_MISSING`, and a text for the summary. Such a value is
null in the results and is never a fault. A null value with a key that is not in it stays a fault. `MEASURES` tells how each system
measures the values that it measures in its own way. `compare` of `fast_run.py` compares only values of one kind.
"""

import importlib
import json
import queue
import struct
import sys
import threading
import time
from pathlib import Path
from types import ModuleType

MODULES = {"linux": "run_linux", "win32": "run_windows"}
INTERFACE = ("real_system", "scan", "port_and_id", "product_text", "speed_of", "alt_paths", "usb_facts", "usb_setting", "refuse_when_in_use",
             "refused_for_bandwidth", "close_tries", "system_version", "system_lines", "package_temperature", "zones_near_a_trip", "no_heat_stop",
             "on_ac_power", "memory_mb", "file_system", "memory_folder", "lock", "sync_all", "SystemLook", "ClockData", "guarded_app", "stay_awake",
             "screen_on", "screen_off_after")

# the images that the driver lost; its mark of a corrupt image; the USB setting after the close; the kind of a time; the heat of the processor
CAN_BE_MISSING = ("sequence_lost", "error_flag_frames", "usb_alt", "ts_kind", "heat")

# `still`: the longest time between two images. An old results file with no `measures` is from Linux
LINUX_MEASURES = {"lost": "the sequence numbers of the driver", "corrupt": "the error flag of the driver", "rate": "the images with the lost ones",
                  "still": "with no time for a lost image", "heat": "the sensor of the processor"}

KIYO_PRO = "1532:0e05"  # [37MS 7]: it stays closed, but for one planned open
MODELS = {"1bcf:2cd1": "OV9281", "1bcf:2d50": "AR0234", "32e4:5234": "AR0234", "046d:085c": "C922", "046d:0843": "C930e"}
EXCLUDED = {KIYO_PRO: "Kiyo Pro", "4c4a:4a55": "generic"}  # [37MS 7, 8]: the hub test never opens them


class Refused(Exception):
    """The run does not start: the cameras or the settings are not as the test needs them. No camera was opened."""


def here() -> ModuleType:
    """The module of this system. A test can change `MODULES`."""
    if sys.platform not in MODULES:
        raise Refused(f"the runs on the real cameras have no part for the system {sys.platform}. They run on Linux and Windows only. "
                      "Each other computer uses the certify run")
    return importlib.import_module(f"{__package__}.{MODULES[sys.platform]}")


def safe_output() -> None:
    """Windows writes to a pipe or a file in its code page. A letter of a camera name that the code page does not have must not end the program."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")


# ----- the clock data: each system writes the same rows -----

CLOCK_ROW = struct.Struct("<IqqqqqB")  # sequence, arrival, driver time, PTS, clock value of the SCR, its time in ns, bits. -1: none
# the model got a pair; it did not use it; the model started again with it; the driver marked the buffer as corrupt
PAIR, REFUSED, RESTARTED, FLAGGED = 1, 2, 4, 8


class RowFile:
    """Adds bytes to a file. A thread of its own writes, so that the thread that measures does not wait for the disk."""

    def __init__(self, path: Path):
        self.path, self.queue, self.thread = Path(path), queue.SimpleQueue(), None

    def add(self, rows: bytes) -> None:
        self.queue.put(rows)
        if self.thread is None:
            self.thread = threading.Thread(target=self._write, name=self.path.stem, daemon=True)
            self.thread.start()

    def _write(self) -> None:
        with self.path.open("ab") as file:
            while (rows := self.queue.get()) is not None:
                file.write(rows)
                file.flush()

    def close(self, until: float) -> None:
        """Wait for the last rows, at most until this time of `time.monotonic`."""
        if self.thread is not None:
            self.queue.put(None)
            self.thread.join(max(0.0, until - time.monotonic()))
            self.thread = None


class ClockRows:
    """The rows of one `ClockData`. The capture thread packs each row, and a `RowFile` writes. Beside the file, a file `.json` tells what
    this cost."""

    def __init__(self, path: Path):
        self.file, self.rows = RowFile(path), bytearray()
        self.count = self.cost_ns = self.most_ns = 0

    def add(self, began_ns: int, *row) -> None:
        """`began_ns`: of `time.perf_counter_ns`, when the work for this row began."""
        self.rows += CLOCK_ROW.pack(*row)
        self.count += 1
        if self.count % 500 == 0:
            self._hand_over()
        cost = time.perf_counter_ns() - began_ns
        self.cost_ns, self.most_ns = self.cost_ns + cost, max(self.most_ns, cost)

    def _hand_over(self) -> None:
        self.file.add(bytes(self.rows))
        self.rows.clear()

    def close(self, until: float, **facts) -> None:
        if self.count:
            self._hand_over()
            self.file.close(until)
            facts |= dict(rows=self.count, cost_us=round(self.cost_ns / self.count / 1000, 1), most_us=round(self.most_ns / 1000, 1))
            self.file.path.with_suffix(".json").write_text(json.dumps(facts))
            self.count = 0

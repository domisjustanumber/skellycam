"""The name of the program that uses a camera, for the screen only (specs/unix-capture.md 4.13.1 item 4, Q53).

`programs_of` runs only when the screen asks, after an open or a stream that the kernel refused with EBUSY. It opens no camera
node and sends nothing to a camera. A name is private: nothing here writes one to a log or keeps one, and only the route
`GET /camera/holders` calls this module (T-UNX-216).
"""

import logging
import os
import stat
import sys
import threading
import time

from skellycam.core.camera.capture import bounded
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.core.camera.capture.v4l2.desktop_names import proper_name
from skellycam.core.camera.capture.v4l2.errors import IN_USE_REASON

logger = logging.getLogger(__name__)
PROC = "/proc"
DEV = "/dev/"  # the folder of the camera nodes, also in a container
SCAN_LIMIT_S = 1.0  # a pass takes about 10 ms for 300 processes; the screen shows the text with no name meanwhile
LOOK_LIMIT_S = 3.0  # the wait for the look before, the pass and the read of sysfs; only a read that hangs takes so long
COMM_CUT = 15  # the kernel keeps this many bytes of a name
NAME_LIMIT = 40
SERVICES = ("pipewire", "wireplumber")  # they give a camera to other programs, and a person does not close them
# the whole name of a program, or of the module or script that Python runs
OUR_APPS = {"skellycam": "SkellyCam", "skellycam_server": "SkellyCam", "freemocap": "FreeMoCap"}
CLOSING = object()  # in place of a name: an older camera process of this server
PARENTS = 6  # a camera process is a few steps below its app
_look = threading.Lock()  # one look at a time; a look that hangs keeps it, so that no second look hangs too


def refused_as_busy(failure: dict | None) -> bool:
    """True for a failure of an EBUSY: another program owns the stream. The other `camera-in-use` failures have another reason."""
    return bool(failure) and failure.get("code") == "camera-in-use" and failure.get("reason") == IN_USE_REASON


def programs_of(camera_ids: list, closing: frozenset = frozenset()) -> dict:
    """`camera_id` -> the name of the program that uses the camera, or None for a process of `closing` (the older camera processes
    of this server). No entry: not known. It never raises."""
    if not camera_ids or sys.platform != "linux":
        return {}
    try:
        return bounded.call("camera in use", "the look for the program", lambda: _guarded(camera_ids, closing),
                            limit_s=LOOK_LIMIT_S, counted=False)
    except CaptureFailure:
        return {}


def _guarded(camera_ids: list, closing: frozenset) -> dict:
    if not _look.acquire(timeout=SCAN_LIMIT_S):  # the look before this one hangs
        return {}
    try:
        return _look_up(camera_ids, closing)
    except Exception as error:  # the text of an error can hold a name: only its type goes to the log
        logger.warning(f"The look for the program that uses a camera failed: {type(error).__name__}")
        return {}
    finally:
        _look.release()


def _look_up(camera_ids: list, closing: frozenset) -> dict:
    return program_names(_nodes(camera_ids), closing, proc=PROC, dev=DEV, limit_s=SCAN_LIMIT_S)


def _nodes(camera_ids: list) -> dict:
    """`camera_id` -> the path of its node, from sysfs only."""
    from skellycam.core.camera.capture.v4l2 import detect

    system = detect.real_system()
    found = {camera_id: detect.find(system, camera_id) for camera_id in camera_ids}
    return {camera_id: camera.path for camera_id, camera in found.items() if camera is not None}


def program_names(paths: dict, closing: frozenset = frozenset(), *, proc: str = PROC, dev: str = DEV, limit_s: float = SCAN_LIMIT_S,
                  clock=time.monotonic) -> dict:
    """The name for each `camera_id` of `paths` (`camera_id` -> node). A program has a name here only when it holds the node open
    AND maps it: a stream maps its buffers, and a program that only holds the node open does not use the camera. At `limit_s` the
    pass ends with what it found: a node has one stream, so a program that was found is the right one. None: `closing`."""
    wanted = {}
    for camera_id, path in paths.items():
        try:
            wanted[_identity(os.stat(path))] = camera_id
        except OSError:  # unplugged
            continue
    found = {camera_id: {} for camera_id in wanted.values()}  # the name of a program -> its file name
    end = clock() + limit_s

    def is_late() -> bool:
        return clock() > end

    for pid in filter(str.isdigit, os.listdir(proc)) if wanted else ():
        if is_late():
            break
        try:
            for camera_id in _streams(f"{proc}/{pid}", dev, wanted, is_late):
                name, file = (CLOSING, None) if int(pid) in closing else _program(proc, pid)
                if name is not None and name not in SERVICES:
                    found[camera_id][name] = file
        except OSError:  # it ended, or it is of another user
            continue
    shown = {}
    for camera_id, names in found.items():
        if len(names) == 1:
            name, file = names.popitem()
            shown[camera_id] = None if name is CLOSING else _shown(name, file, is_late)
    return {camera_id: name for camera_id, name in shown.items() if name != ""}


def _identity(at) -> tuple:
    """A device by its number, because a container has nodes of its own; a file (a test) by its inode."""
    return ("device", at.st_rdev) if stat.S_ISCHR(at.st_mode) else ("file", at.st_dev, at.st_ino)


def _streams(process: str, dev: str, wanted: dict, is_late) -> set:
    """The cameras of `wanted` that this process holds open and maps."""
    held = {}  # (device, inode) of a node -> its camera
    for number in os.listdir(f"{process}/fd"):
        if is_late():
            return set()
        try:
            # `stat` waits on a file of a network folder that does not answer, so the text of the link comes first
            if not os.readlink(f"{process}/fd/{number}").startswith(dev):
                continue
            at = os.stat(f"{process}/fd/{number}")  # it follows the link and opens nothing
        except OSError:
            continue
        camera_id = wanted.get(_identity(at))
        if camera_id is not None:
            held[f"{os.major(at.st_dev):02x}:{os.minor(at.st_dev):02x}", str(at.st_ino)] = camera_id
    if not held:
        return set()
    streams = set()
    with open(f"{process}/maps", encoding="utf-8", errors="replace") as maps:
        for line in maps:  # address, access, offset, device, inode, path
            if is_late():
                break
            streams.add(held.get(tuple(line.split(None, 5)[3:5])))
    return streams - {None}


def _read(path: str) -> str:
    with open(path, encoding="utf-8", errors="ignore") as file:
        return file.read()


def _program(proc: str, pid: str) -> tuple:
    """The name that the system gives a program, and the name of its file. No file for one of our apps. A process of this server
    gives (None, None): "close SkellyCam" does not help inside SkellyCam."""
    line = list(_app_line(proc, pid))
    if any(number == os.getpid() for number, _ in line):
        return None, None
    app = next((app for _, app in line if app), None)
    if app:
        return app, None
    name = _read(f"{proc}/{pid}/comm").removesuffix("\n")
    try:
        file = os.path.basename(os.readlink(f"{proc}/{pid}/exe").removesuffix(" (deleted)"))
    except OSError:
        file = ""
    # a cut name is whole in the name of the file; a script has the interpreter there
    return (file if len(name.encode()) >= COMM_CUT and file.startswith(name) else name), file


def _shown(name: str, file: str | None, is_late) -> str:
    """The name for the screen: of the desktop entry, else of the system. The file finds a helper process with a name of its own."""
    proper = proper_name((name, file), is_late) if file is not None else None
    return _clean(proper or "") or _clean(name)


def _clean(name: str) -> str:
    """Plain text on one line, because the name is data of another program: the screen shows each character."""
    name = " ".join("".join(c if c.isprintable() else " " if c.isspace() else "" for c in name).split())
    return name if len(name) <= NAME_LIMIT else f"{name[:NAME_LIMIT - 1]}…"


def _app_line(proc: str, pid: str):
    """This process and its parents, each as (pid, the name of our app or None), while they are Python or one of our apps. A camera
    process is a Python process below its app. This reads the program of a command line, never its other arguments."""
    for _ in range(PARENTS):
        try:
            args = _read(f"{proc}/{pid}/cmdline").split("\0")
            parent = _read(f"{proc}/{pid}/stat").rpartition(")")[2].split()[1]
        except OSError:  # a parent that ended or that is of another user
            return
        program = os.path.basename(args[0]).lower()
        python = program.startswith("python")
        app = OUR_APPS.get(_script(args) if python else program)
        if not python and app is None:
            return
        yield int(pid), app
        if parent in ("0", "1"):
            return
        pid = parent


def _script(args: list) -> str:
    """The package or the script file that a Python command line runs, or ""."""
    rest = iter(args[1:])
    for arg in rest:
        if arg == "-m":
            return next(rest, "").partition(".")[0].lower()
        if arg in ("-X", "-W"):
            next(rest, None)
        elif arg == "-c":
            return ""
        elif not arg.startswith("-"):
            return os.path.basename(arg).lower()
    return ""

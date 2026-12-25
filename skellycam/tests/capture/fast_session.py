"""One command for the runs of `fast_run.py` on the real cameras, on Linux and on Windows (specs/windows-capture.md 16.9).

    uv run python -m skellycam.tests.capture.fast_session <folder> --commit <SHA> [--dark] [step ...]

`<folder>` is on a disk, outside the repository, and holds the results. The steps are T1 to T5 (trials of 60 s), F1 to F5 (long runs)
and C4 to C7 (on Linux only); `fast_run.py` tells what each one is. T5 and F5 start two apps at the same time. With no step, all of them run in this order,
but C6 and C7 run only when a person names them.
Each start does this:

1. It checks that the worktree is clean and at the commit `--commit`, and that no other session and no step of a dead session runs on this
   computer. It also checks that `<folder>` has no results of another system, machine, commit or camera profile.
2. P0: it lists the cameras with their places and speeds, the disk, the power, the heat stop, and the length of each long run whose trial is
   in the folder. It tries each tool that a step uses (`missing_tools`), for example Node.js, and refuses the start when one does not work. P0
   opens no camera.
3. It sets the controls back that a dead run left changed (`restore_run.py`), and a line in the log tells it. No step runs before that.
4. It runs each step that is not finished in `<folder>`. So a second start goes on after the last finished step. For a new run of a
   finished step, use a new folder. The computer does not sleep in this time.

**The cameras.** `<folder>/cameras.json` is the profile of `machine_profile.py`. When it is not there, P0 writes what it found to
`<folder>/cameras-found.json`. Read it, give the machine a name that is not its host name, correct the labels and the sizes, and confirm it one time:

    uv run python -m skellycam.tests.capture.fast_session <folder> confirm

**`--dark`** is for a run with the screen off: images came late on this laptop under Linux while its screen was off. The suite then keeps the
computer awake and does not keep the screen on. It changes no setting: the screen goes off by the setting of the user, after some minutes with no
mouse and no keyboard. With no step, the steps are `DARK_STEPS`. The session does not start when that setting is "never" or over 5 minutes, when
Windows does not tell the setting, or when the system does not tell if the screen is on. It needs a folder of its own. The results tell for each
recording if the screen was on. With no `--dark`, Windows
keeps the screen on. The Linux part has never promised that.

The laptop of the user under Linux needs no such file. A camera of `EXCLUDED`, for example the Razer Kiyo Pro, is never in a profile.

**Stop.** Ctrl-C, SIGTERM (Linux) or a file `<folder>/STOP` ends the recording, closes the cameras and sets the controls back. Then the
session ends. A step that is over its time limit ends in the same way, and the session with it. A step process that still runs `END_S` later is
ended by force: then look at the cameras. So is a process that a step started, for example a camera process, when it still runs `ALONE_S` after
its step ended or crashed. The next start deletes the file `STOP`.

**When the session dies**, for example because a person closes its console, each step ends in the same way: it looks if the session still runs.
On Windows a step has a console of its own with no window, so the 5 s that Windows gives at the close of a console do not count for it
(https://learn.microsoft.com/en-us/windows/console/handlerroutine). When the step process itself is ended by force, or at a logoff, a
restart or a loss of power, nothing can set the controls back at that time. The next start does it, with each results folder and commit. A
camera that cannot open stays closed in each step until its controls are back. The suite ends no step of a dead session: when such a step
hangs, the text of the refused start names its process, and a person decides.

**The rules of each step** are in `fast_run.py`: after a stop of a camera or of the app, each later step is refused until a person clears it.
A step that is refused for another reason does not end the session. The output of a step is in `<folder>/<step>-<time>.out`; while the step
runs, it is in `memory_folder()`, so on Linux it makes no write to the disk.

**A recording that stays.** A recording with an unexpected fault is not deleted, and `session.log` names it and the reason. After an error of the
reader of the player, the session tries the reader on an empty folder, two times. When it does not work, the session ends: else the recordings
of a night fill the disk, and the later long runs do not start.

The exit code: 0 when each step ran and ended, 1 when the session ended early or a step did not do its work, 2 when it did not start.
"""

import _thread
import argparse
import contextlib
import importlib
import json
import multiprocessing
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from functools import partial
from pathlib import Path
from types import SimpleNamespace

if __name__ == "__main__":  # as `skellycam/__main__.py`: with "fork", the default of Linux before Python 3.14, the app refuses each camera
    multiprocessing.set_start_method("spawn", force=True)

try:
    import av  # noqa: F401 - only to see that it loads
    import cv2
    import numpy
    import psutil
except ImportError as error:  # the files of the suite below import them too
    if __name__ != "__main__":
        raise
    print(f"The session does not start, and it opened no camera: {error}. Run `uv sync --frozen`. When it still comes on Windows, install the Microsoft "
          "Visual C++ Redistributable (x64)")
    sys.exit(2)

from skellycam.tests.capture.machine_profile import FULL, HD, LAPTOP, LAPTOP_LINUX, SETTING, hash_of, read_profile
from skellycam.tests.capture import restore_run
from skellycam.tests.capture.restore_run import PART as RESTORE
from skellycam.tests.capture.restore_run import RestoreRun, cameras_not_back, files_left
from skellycam.tests.capture.run_platform import EXCLUDED, MODELS, Refused, here, safe_output

# `fast_run` reads the profile at its import. So each function here imports it, after `main` set the profile
ROOT = Path(__file__).parents[3]
MODULE = "skellycam.tests.capture.fast_session"
PROFILE, FOUND, STOP = "cameras.json", "cameras-found.json", "STOP"
SESSION = "SKELLYCAM_HARDWARE_SESSION"  # the process number of the session, for a step
BY_NAME = ("C6", "C7")  # together about 4 hours more: they ask about one fault, not if a computer is good
RUN_KEYS = ("system", "machine", "commit", "profile", "mode")
DARK_STEPS = ("T2", "T5", "T4", "F2", "F5", "F4")  # the trials first: the screen can go off in them
LIMIT_S = {"T": 900.0, "F": 4500.0, "r": 300.0, "C": 10800.0}  # r: the restore. C: 8 or 9 parts of 12 minutes, and the checks of at most 9 recordings
END_S, COOL_S = 240.0, 60.0  # F5A waits for the other app at its end; the processor cools down between two steps
# what a step imports only when it runs, with `STEP_MODULE` of the part of the system
STEP_MODULES = ("av", "cv2", "pytest", "fastapi.testclient", "skellycam.api.http.cameras.camera_router", "skellycam.core.camera.camera_worker",
                "skellycam.core.take_recorder", "skellycam.tests.capture.corrupt_cause_run")
NODE = "26.13.1"  # of the CI (.github/workflows/player.yml)
# F2 must be dark from its first image. In the lit run on Linux that image came 432 s after the start of T2, and about 75 s later when T4 needs a second
# trial. The time counts from the last input of the user, who waits for the line "start T2". So 10 min are too long; Windows offers 5 min
DARK_AFTER_S = 300
READER_S = 30.0  # between two tries of the reader of the player
ALONE_S = 30.0  # the time that a process gets to close its camera and end after its step ended
LAST_LINE = {"T": "trial", "F": "long run", "C": "cause run"}  # the line of a step that did its work


# ----- what is there: no camera is opened -----

def git(root: Path, *arguments: str) -> str:
    try:
        done = subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True, errors="replace")
    except OSError as error:
        raise Refused(f"git does not start ({type(error).__name__}): install Git, and open a new console") from None
    if done.returncode:
        raise Refused(f"git {arguments[0]} failed: {done.stderr.strip()[:200]}")
    return done.stdout.strip()


def refuse_wrong_tree(commit: str, root: Path = ROOT) -> str:
    """The whole commit."""
    head = git(root, "rev-parse", "HEAD")
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit) or not head.startswith(commit):
        raise Refused(f"the worktree is at {head}, not at the commit {commit!r}")
    if changed := git(root, "status", "--porcelain"):
        raise Refused(f"the worktree is not clean: {', '.join(changed.splitlines()[:3])}")
    return head


def refuse_another_run(folder: Path, run: dict) -> None:
    """The steps of one folder belong together: a finished step does not run again, and a long run takes the numbers of its trial. `run`: the
    values of `RUN_KEYS` now. Each start writes them in a line `session`."""
    from skellycam.tests.capture import fast_run

    entries = fast_run.entries_of_both(folder / "results.jsonl")
    old = [entry for entry in entries if entry.get("kind") == "session"]
    differs = [f"the {key} {entry.get(key)}, not {run[key]}" for entry in old for key in RUN_KEYS if entry.get(key) != run[key]]
    if entries and not old:
        differs = ["results that do not tell the system, the machine and the commit"]
    if differs:
        other = folder.with_name("-".join((run["machine"], run["system"], run["commit"][:8], run["profile"][:6], *(["dark"] if run["mode"] == "dark" else []))))
        raise Refused(f"{folder} has {', '.join(dict.fromkeys(differs))}. Use the folder {other}")


def machine_lock(name: str):
    """`with machine_lock(...):` for `session`, and for the step processes `first` and `second`: a step holds its own lock, because it can
    live longer than its session. The system frees a lock also when the process ends by force. The file holds the number of the process."""
    part, path = here(), Path(tempfile.gettempdir()) / f"skellycam-hardware-suite-{name}.lock"
    file = path.open("ab")
    try:
        part.lock(file)
    except BlockingIOError:
        file.close()
        holder = f"process {path.read_text() or '(not known)'}"
        raise Refused(f"another session of this suite runs on this computer: {holder}" if name == "session" else
                      f"a step of an earlier session still runs on this computer: {holder}. It closes its cameras: wait for its end. When it does "
                      "not end, look at it: this suite does not end it") from None
    file.truncate(0)
    file.write(str(os.getpid()).encode())
    file.flush()
    return file


def propose(system) -> list[dict]:
    """The cameras that are plugged in, as entries of a profile. A camera that the laptop has under Linux keeps its label and its values."""
    part, known, found = here(), list(LAPTOP_LINUX), []
    for camera in part.scan(system):
        port, usb_id = part.port_and_id(camera)
        if not port or usb_id in EXCLUDED:
            continue
        product, speed = part.product_text(camera), int(part.speed_of(system, camera))
        same = [place for place in LAPTOP_LINUX if place.usb_id == usb_id]
        ours = next((place for place in known if place in same and place.product in (None, product)), None)
        if ours is not None:
            known.remove(ours)
        label = ours.label if ours else re.sub(r"[^A-Za-z0-9]+", "-", f"{MODELS.get(usb_id, 'camera')}-{port}")
        found.append((LAPTOP_LINUX.index(ours) if ours else len(LAPTOP_LINUX), dict(
            label=label, usb_id=usb_id, port=port, speed=speed, product=product,
            large=list(same[0].large if same else FULL if speed >= 5000 else HD),
            lacks=[], second_app_fps=same[0].second_app_fps if same else None, auto_exposure=bool(same) and same[0].auto_exposure)))
    return [entry for _, entry in sorted(found, key=lambda one: one[0])]


def write_found(system, folder: Path) -> None:
    (folder / FOUND).write_text(json.dumps(dict(machine="", cameras=propose(system)), indent=1), encoding="utf-8")


def plug_text(system) -> list[str]:
    part, lines = here(), []
    for camera in part.scan(system):
        port, usb_id = part.port_and_id(camera)
        name = f"the {EXCLUDED[usb_id]}, which this suite never opens" if usb_id in EXCLUDED else part.product_text(camera)
        lines.append(f"  {port or '(no USB port)'}: {usb_id or '(no USB id)'} at {part.speed_of(system, camera):g} Mbit/s, {name}")
    return lines or ["  no camera"]


def reader_error() -> str | None:
    """The error of the reader of the player on an empty folder. It loads all its code, and finds no recording."""
    from skellycam.tests.capture import night_run

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as empty:
        return night_run.player_reads(Path(empty), limit_s=60.0).get("error")


def missing_tools() -> list[str]:
    """Try what a step starts or imports only when it runs, on something small. Gives what does not work, and what to install. It must show
    while the user is there: with no Node.js, for example, no recording of a night is reliable, and each one stays on the disk."""
    wrong = []
    for name in (*STEP_MODULES, here().STEP_MODULE):
        try:
            importlib.import_module(name)
        except Exception as error:  # noqa: BLE001 - each error is a reason
            wrong.append(f"{name} cannot be imported ({type(error).__name__}: {error}): run `uv sync --frozen`. On Windows, a package can also need the "
                         "Microsoft Visual C++ Redistributable (x64)")
    if wrong:
        return wrong  # the rest needs these packages
    from skellycam.tests.capture import fast_run

    if error := reader_error():
        wrong.append(f"Node.js does not read a recording ({error}): install Node.js {NODE}, and open a new console")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        image = cv2.imencode(".jpg", numpy.random.default_rng(1).integers(0, 255, (240, 320, 3), numpy.uint8))[1].tobytes()
        middle, video = len(image) // 2, Path(place) / "image"
        video.write_bytes(image[:middle] + image[middle + 500:])  # damaged, so libjpeg gives a warning
        try:
            if not fast_run.decode_warnings(video, [(0, SimpleNamespace(byte_offset=0, byte_size=len(image) - 500))]):
                print("The decoder gives no warning for a damaged image here, so 0 decode warnings in a result say nothing.")
        except (OSError, subprocess.SubprocessError) as error:
            wrong.append(f"the decoder does not run: {error}")
    try:
        git(ROOT, "rev-parse", "HEAD")
    except Refused as reason:
        wrong.append(str(reason))
    if isinstance(lines := here().system_lines(time.time()), str):
        print(f"The log of the system cannot be read, so the results do not have its lines: {lines}")
    return wrong


def lengths(folder: Path) -> list[str]:
    """How long each long run with a good trial in `folder` is with the free space of now."""
    from skellycam.tests.capture import fast_run

    results, out = folder / "results.jsonl", []
    for step in dict.fromkeys(name[:2] for name in fast_run.STEPS if name[0] == "F"):
        trials = [fast_run.trial_of(file_of(results, part), part) for part in parts_of(step)]
        if None in trials:
            continue
        parts, seconds = fast_run.parts_and_seconds(sum(trial["mb_s"] for trial in trials), fast_run.free_of(folder) / fast_run.GB)
        out.append(f"{step}: " + (f"{'2 x ' if parts == 2 else ''}{seconds / 60:.0f} min" if parts else "it does not start: too little free space"))
    return out


def p0(system, folder: Path, places, dark: bool = False) -> list[str]:
    """Print what is there. Gives why no step can start. `places`: of the profile, or None."""
    from skellycam.core.certify.disk import disk_kind
    from skellycam.tests.capture import fast_run

    part, wrong = here(), []
    power, heat, no_stop, near = part.on_ac_power(), part.package_temperature(), part.no_heat_stop(), part.zones_near_a_trip()
    print("\n".join([
        f"P0: {part.system_version(system)}. No camera is opened.", "The cameras that are plugged in:", *plug_text(system),
        f"The disk of the results: {disk_kind(folder)}, {part.file_system(folder)}, {fast_run.free_of(folder) / fast_run.GB:.0f} GB free",
        f"The power: {({True: 'mains', False: 'the battery'}).get(power, 'not known, or no battery')}",
        f"The heat: {'not known' if heat is None else f'{heat:g} C'}{''.join(f'; {text}' for text in near)}",
        f"NO LONG RUN CAN START. {no_stop}: only the trials of 60 s can run." if no_stop else
        "A long run ends when the processor is too hot or throttled for 60 s." + (
            " It is throttled now, so a long run would end after 60 s." if near else "")]))
    if part.NOT_MEASURED:
        print(f"This system does not measure: {', '.join(part.NOT_MEASURED.values())}. It also does not tell which program uses a "
              "camera: close each other program that can use one.")
    wrong += (tools := missing_tools())
    if not tools:
        print("The tools of the steps work: Node.js, git, the decoder and each package.")
    if long := lengths(folder):
        print("\n".join(["The long runs with the free space of now:", *(f"  {text}" for text in long)]))
    if power is False:
        wrong.append("the computer runs on its battery")
    if dark:
        after = part.screen_off_after()
        print(f"The screen may go off: {'at a time that is not known' if after is None else f'after {after / 60:g} min with no input'}")
        if after is None and part.TELLS_SCREEN_TIME:
            wrong.append("the system does not tell when it turns the screen off")
        if after is not None and after > DARK_AFTER_S:
            wrong.append(f"the screen goes off only after {after / 60:g} min with no input: ask the user to set {DARK_AFTER_S / 60:g} min or less")
        if after == 0:
            wrong.append("the setting of this computer never turns the screen off. The suite does not change it: ask the user")
        if part.screen_on() is None:
            wrong.append("this computer does not tell if the screen is on, so a run with a dark screen shows nothing")
    if places is None:
        write_found(system, folder)
        wrong.append(f"the cameras of this computer are not confirmed. Give the machine a name and correct {folder / FOUND}, then run this command with `confirm`")
    else:
        try:
            fast_run.cameras_of(system, [place.label for place in places])
        except Refused as reason:
            wrong.append(str(reason))
            if not (folder / PROFILE).exists():
                write_found(system, folder)
    return wrong


def confirm(folder: Path) -> str:
    """The word of a person, or of the session on this computer, that `FOUND` is right."""
    machine, places = read_profile(folder / FOUND)
    shutil.copyfile(folder / FOUND, folder / PROFILE)
    return f"Confirmed for {machine}: " + ", ".join(f"{place.label} at {place.port}" for place in places)


def places_here(folder: Path, system: str = sys.platform):
    """(the name of the machine, the cameras of its profile), or None when a person must confirm them first."""
    if (folder / PROFILE).exists():
        return read_profile(folder / PROFILE)
    return (LAPTOP, LAPTOP_LINUX) if system == "linux" else None


# ----- the steps -----

def parts_of(step: str) -> list[str]:
    from skellycam.tests.capture import fast_run

    if step == RESTORE:
        return [step]
    return [name for name in (step, f"{step}A", f"{step}B") if name in fast_run.STEPS]


def file_of(results: Path, part: str) -> Path:
    from skellycam.tests.capture import fast_run

    return fast_run.both_files(results)[part.endswith("B")]


def finished(results: Path, step: str) -> bool:
    """Each part of the step did its work and closed its cameras. A result with a fault is finished too."""
    from skellycam.tests.capture.night_run import entries_of

    def done(part) -> bool:
        kinds = [entry.get("kind") for entry in entries_of(file_of(results, part)) if entry.get("part") == part]
        last = kinds[len(kinds) - kinds[::-1].index("cameras"):] if "cameras" in kinds else []
        return LAST_LINE[part[0]] in last and "end" in last and not {"stopped", "ended by a person"} & set(last)
    return all(map(done, parts_of(step)))


def stopped(results: Path) -> str | None:
    """Why no camera opens now, also not for the restore: a camera or the app stopped, and no person cleared it. A camera that hangs gets no call."""
    from skellycam.tests.capture import fast_run
    from skellycam.tests.capture.night_run import entries_of

    for path in fast_run.both_files(results):
        for entry in reversed(entries_of(path)):
            if entry.get("kind") == "cleared":
                break
            if entry.get("kind") == "stopped":
                return f"part {entry.get('part')} stopped: {entry.get('reason')}. Look at the cameras, then clear it (see the docstring of test_v4l2_hub.py)"
    return None


def command_of(folder: Path, part: str) -> list[str]:
    return [sys.executable, "-m", MODULE, str(folder), "--part", part]


def start(folder: Path, results: Path, part: str, out: Path, command) -> subprocess.Popen:
    """A Ctrl-C and the close of the terminal go to this process only: a step gets its end from the file `STOP`, or it sees that this process is
    gone. On Windows it has a console of its own with no window (https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags)."""
    alone = dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if sys.platform == "win32" else dict(start_new_session=True)
    more = {SETTING: str(folder / PROFILE)} if (folder / PROFILE).exists() else {}
    with out.open("wb") as file:
        return subprocess.Popen(command(folder, part), cwd=ROOT, stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, **alone,
                                env={**os.environ, **more, "SKELLYCAM_HARDWARE": "1", "SKELLYCAM_HARDWARE_RESULTS": str(file_of(results, part)),
                                     SESSION: str(os.getpid()),
                                     "PYTHONIOENCODING": "utf-8"})


def end_by_force(children: dict, limit_s: float = 30.0) -> tuple[list[str], list[str]]:
    """End the step processes that still run, and each process that they started. `children`: {part: its process}. Gives (the parts that did
    not end by themselves, the processes that still run after it). It counts parts: how many processes a step has depends on the system. On
    Windows the Python of a virtual environment is a launcher that starts the real Python, and a console host can come with it [NV]."""
    parts, found = [], []
    for part, child in children.items():
        if child.poll() is None:
            parts.append(part)
            with contextlib.suppress(psutil.Error):
                process = psutil.Process(child.pid)
                found += [*process.children(recursive=True), process]
    for process in found:
        with contextlib.suppress(psutil.Error):
            process.kill()
    end = time.monotonic() + limit_s
    for child in children.values():
        with contextlib.suppress(subprocess.TimeoutExpired):
            child.wait(max(0.0, end - time.monotonic()))
    while any(not gone(process) for process in found) and time.monotonic() < end:
        time.sleep(0.02)
    return parts, [f"process {process.pid}" for process in found if not gone(process)]


def of_this_session() -> tuple[list[psutil.Process], int]:
    """(the processes, how many Python processes started after this session and the system does not show their environment).
    Each process of the steps of this session, also after its step crashed: the environment that `start` gives goes on to each process
    that a step starts, and holds the number of this session. The environment of a process of another user can be closed to us: it is not ours
    (https://psutil.readthedocs.io/en/latest/#psutil.Process.environ). No other program has this mark."""
    found, hidden = [], 0
    for process in psutil.process_iter():
        with contextlib.suppress(psutil.NoSuchProcess):
            try:
                if process.pid != os.getpid() and process.environ().get(SESSION) == str(os.getpid()) and not gone(process):
                    found.append(process)
            except (psutil.AccessDenied, OSError):
                with contextlib.suppress(psutil.Error, OSError):
                    hidden += "python" in process.name().lower() and process.create_time() >= psutil.Process().create_time()
    return found, hidden


def end_what_is_alone(wait_s: float, limit_s: float = 30.0) -> tuple[list[str], list[str], int]:
    """After the step processes ended: wait for the processes that they started, then end them by force. Gives (those that it had to end,
    those that still run, how many Python processes the system does not show)."""
    end = time.monotonic() + wait_s
    while (seen := of_this_session())[0] and time.monotonic() < end:
        time.sleep(0.1)
    found, hidden = seen
    for process in found:
        with contextlib.suppress(psutil.Error):
            process.kill()
    end = time.monotonic() + limit_s
    while any(not gone(process) for process in found) and time.monotonic() < end:
        time.sleep(0.02)
    return [f"process {process.pid}" for process in found], [f"process {process.pid}" for process in found if not gone(process)], hidden


class Session:
    def __init__(self, folder: Path, say, *, command=command_of, limits=None, end_s: float = END_S, cool_s: float = COOL_S, tick_s: float = 1.0,
                 store: Path | None = None, reader_s: float = READER_S):
        self.folder, self.results, self.stop = folder, folder / "results.jsonl", folder / STOP
        self.say, self.command, self.limits = say, command, limits or LIMIT_S
        self.end_s, self.cool_s, self.tick_s, self.reader_s = end_s, cool_s, tick_s, reader_s
        self.store = store or restore_run.machine_store()
        self.not_done = []  # the steps that were refused, or that ended with an error

    def run(self, steps: list[str]) -> bool:
        """If the session came to its end. `not_done` then has the steps that did not do their work."""
        from skellycam.tests.capture import fast_run
        from skellycam.tests.capture.hub_run import refuse_after_a_stop

        if why := self._restore():
            self.say(f"the session ends before its first step: {why}")
            return False
        before = False
        for step in steps:
            if finished(self.results, step):
                self.say(f"{step} is finished in this folder")
                continue
            if why := self._pause() if before else self._asked():
                self.say(f"the session ends before {step}: {why}")
                return False
            try:
                for path in fast_run.both_files(self.results):
                    refuse_after_a_stop(path, fast_run.TEST)
            except Refused as reason:
                self.say(f"the session ends before {step}: {reason}")
                return False
            before = True
            if why := self._step(step):
                self.say(f"the session ends in {step}: {why}")
                return False
        return True

    def _restore(self) -> str | None:
        """Set the controls back that a dead run left. Gives why no step can run, or None."""
        from skellycam.tests.capture.night_run import entries_of

        if not (left := files_left(self.store)):
            return None
        self.say(f"{len(left)} cameras have controls that a run did not set back, because it died")
        if why := self._asked() or stopped(self.results) or self._step(RESTORE):
            return why
        if RESTORE in self.not_done:
            return "the restore did not do its work. Read its .out file"
        done = next((entry for entry in reversed(entries_of(self.results)) if entry.get("kind") == "restored"), {})
        self.say(f"the controls of these cameras are back: {', '.join(done.get('cameras', ())) or 'none'}")
        if dropped := done.get("dropped"):
            self.say(f"the record of these cameras was not used, so look at their controls: {', '.join(dropped)}")
        if closed := done.get("not_back"):
            self.say(f"no step opens these cameras: {', '.join(f'{label} ({done['why'].get(label, 'its controls are not back')})' for label in closed)}")
        if left := files_left(self.store):
            self.say(f"{len(left)} restore files are still in {self.store}. Plug each camera in where it was, and start again. When a camera is gone "
                     "for good, delete its file")
        return None

    def _asked(self) -> str | None:
        return f"there is a file {STOP}" if self.stop.exists() else None

    def _pause(self) -> str | None:
        end = time.monotonic() + self.cool_s
        try:
            while time.monotonic() < end and not self.stop.exists():
                time.sleep(self.tick_s)
        except KeyboardInterrupt:
            return "Ctrl-C"
        return self._asked()

    def _step(self, step: str) -> str | None:
        """Why the session ends in this step, or None."""
        from skellycam.tests.capture.fast_run import both_files
        from skellycam.tests.capture.night_run import entries_of

        limit_s, clock, children, outs = self.limits[step[0]], time.strftime("%H%M%S"), {}, {}
        lines = {path: len(entries_of(path)) for path in both_files(self.results)}
        self.say(f"start {step}, limit {limit_s:g} s, heat {here().package_temperature()} C")
        began, why, forced, alone, left = time.monotonic(), None, [], [], []
        try:
            for part in parts_of(step):
                outs[part] = Path(here().memory_folder()) / f"skellycam-{os.getpid()}-{part}-{clock}.out"
                children[part] = start(self.folder, self.results, part, outs[part], self.command)
            while why is None and any(child.poll() is None for child in children.values()):
                why = self._asked() or (f"it is over its limit of {limit_s:g} s" if time.monotonic() - began > limit_s else None)
                time.sleep(self.tick_s)
            why = why or self._asked()  # a step can see the file, and end, before this process looks again
        except KeyboardInterrupt:
            why = "Ctrl-C"
        # from here on a second Ctrl-C must not cut the end of a step
        old = {number: signal.signal(number, signal.SIG_IGN) for number in (signal.SIGINT, signal.SIGTERM)}
        try:
            if why is not None:
                self.say(f"end {step}: {why}")
                self.stop.touch()  # each step process looks at it, closes its cameras and ends
                end = time.monotonic() + self.end_s
                while any(child.poll() is None for child in children.values()) and time.monotonic() < end:
                    time.sleep(self.tick_s)
            forced, left = end_by_force(children)
            alone, stay, hidden = end_what_is_alone(ALONE_S)
            if hidden:
                self.say(f"the system does not show {hidden} Python processes, so a process of {step} can still run among them")
            left = sorted({*left, *stay})
            for name in left:
                self.say(f"{name} of {step} still runs")
            for part, out in outs.items():
                try:
                    if out.exists():
                        shutil.move(out, self.folder / f"{part}-{clock}.out")
                except OSError as reason:  # on Windows, for example, a process that still runs holds it
                    self.say(f"the output of {part} stays in {out}: {type(reason).__name__}")
        finally:
            for number, handler in old.items():
                signal.signal(number, handler)
        codes = ", ".join(f"{part} {CODES.get(child.poll(), f'code {child.returncode}')}" for part, child in children.items())
        self.say(f"end {step} after {time.monotonic() - began:.0f} s: {codes}")
        new = [entry for path, count in lines.items() for entry in entries_of(path)[count:]]
        nothing = step != RESTORE and (not finished(self.results, step) or any(entry.get("kind") == "long run" and entry.get("parts") == 0 for entry in new))
        if nothing or any(child.returncode not in (0, 1) for child in children.values()):  # `nothing`: for example, no camera started
            self.not_done.append(step)
        reasons = {entry["folder"]: entry["reason"] for entry in new if entry.get("kind") == "stays"}
        for entry in new:
            if entry.get("kind") == "recording" and (self.folder / entry["folder"]).exists():
                self.say(f"the recording {entry['folder']} stays: {reasons.get(entry['folder'], 'its step ended before its checks')}")
        still = f" These still run: {', '.join(left)}." if left else ""
        if forced:
            return f"{' and '.join(forced)} did not end, so it was ended by force with all its processes.{still} Look at the cameras before the next start"
        if alone:
            return f"{step} ended, but {', '.join(alone)} that it started did not, so it was ended by force.{still} Look at the cameras before the next start"
        if why is None and any((entry.get("player") or {}).get("error") for entry in new if entry.get("kind") == "take"):
            return self._node_fails()
        return why

    def _node_fails(self) -> str | None:
        """Why the session ends after an error of the reader of the player, or None: one error, or one recording that it cannot read, ends no night."""
        try:
            for number in range(2):
                time.sleep(self.reader_s if number else 0)
                if (error := reader_error()) is None:
                    self.say("the reader of the player failed one time, and it works now: the session goes on")
                    return None
        except KeyboardInterrupt:
            return "Ctrl-C"
        return f"Node.js does not read a recording any more ({error}), so each later recording would stay on the disk and fill it"


# ----- one part, in its own process -----

CODES = {0: "good", 1: "with problems", 2: "refused", 3: "stopped", 4: "ended by a person"}


def gone(process: psutil.Process) -> bool:
    try:
        return not process.is_running() or process.status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True
    except (psutil.Error, OSError):  # the system does not let us look: unknown is not gone
        return False


def interrupt_at(stop: Path, session: psutil.Process | None = None) -> None:
    """One Ctrl-C for the main thread when the file is there, or when the session is gone: nothing then ends this step at its time limit. While
    the step closes its cameras after its last recording, it ignores a Ctrl-C: then wait."""
    while not (stop.exists() or session is not None and gone(session)) or signal.getsignal(signal.SIGINT) is not signal.default_int_handler:
        time.sleep(0.5)
    _thread.interrupt_main()


def run_one(folder: Path, part: str) -> int:
    """The step process of `part`. It gives a key of `CODES`."""
    import pytest

    from skellycam.tests.capture import corrupt_cause_run, fast_run, hub_run
    from skellycam.tests.capture.hub_corrupt_run import paths_of_step, refuse_held

    signal.signal(signal.SIGINT, signal.default_int_handler)  # a shell can start a program with an ignored Ctrl-C
    files = lock = None
    try:
        lock = machine_lock("second" if part.endswith("B") else "first")
        try:
            session = psutil.Process(int(os.environ[SESSION])) if SESSION in os.environ else None
        except psutil.NoSuchProcess:
            raise Refused("the session of this step is gone") from None
        threading.Thread(target=interrupt_at, args=(folder / STOP, session), daemon=True).start()
        refuse_held(os.environ)
        results = hub_run.files_of_the_run(os.environ).results
        files = hub_run.Files(results, paths_of_step(results, part)[0], fast_run.TEST)
        with hub_run.only_run(files), pytest.MonkeyPatch.context() as monkeypatch:
            system, store = here().real_system(), restore_run.machine_store()
            try:
                if part == RESTORE:
                    found, facts = fast_run.cameras_of(system, list(fast_run.PLACES)), {}
                    here().refuse_when_in_use(system, found)
                else:
                    found, facts = fast_run.check_step(system, results, part, not_back=cameras_not_back(results, store))
                app = here().guarded_app(monkeypatch, system, found.allowed)
                app.manager.restore_store = store  # as in the server of the app: the values of before live longer than this process
                if part == RESTORE:
                    return 1 if hub_run.run_part(app, system, found, files, part, make=partial(RestoreRun, store=store)) else 0
                return 1 if fast_run.run_step(app, system, found, facts, files, part) else 0
            except Refused as reason:
                files.record(part=part, kind="refused", reason=str(reason))
                raise
    except Refused as reason:
        print(f"the step does not start, and it opened no camera: {reason}")
        return 2
    except KeyboardInterrupt:
        traceback.print_exc()
        return 4
    except Exception:  # noqa: BLE001 - the results have its line `stopped`
        traceback.print_exc()
        return 3
    finally:
        if files is not None and files.results.exists():
            print(f"\n{(corrupt_cause_run if part[0] == 'C' else fast_run).markdown(files.results)}\n\nThe log: {files.log_path}")
        if lock is not None:
            lock.close()


def end_the_part(code: int) -> None:
    """As the conftest does after a hardware test: a call to a camera that never returned must not keep this process alive."""
    bounded = sys.modules.get("skellycam.core.camera.capture.bounded")
    sys.stdout.flush()
    sys.stderr.flush()
    if bounded is not None and bounded.abandoned() > 0:
        os._exit(code)
    sys.exit(code)


# ----- the command -----

def refuse_a_cloud_folder(folder: Path, environ=os.environ) -> None:
    """[NV] the names that OneDrive sets. It would upload each recording, and slow the disk."""
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if environ.get(name) and folder.is_relative_to(Path(environ[name]).resolve()):
            raise Refused("the folder of the results is in OneDrive: take another one")


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(description="The runs of fast_run.py on the real cameras. The docstring of this file tells more.")
    parser.add_argument("folder", type=Path, help="the folder of the results, outside the repository")
    parser.add_argument("steps", nargs="*", help="for example T1 F1, or `p0`, or `confirm`; none: all")
    parser.add_argument("--commit", help="the commit that must be checked out")
    parser.add_argument("--dark", action="store_true", help="the screen may go off by the setting of the user")
    parser.add_argument("--part", help=argparse.SUPPRESS)  # this program starts itself with it
    asked = parser.parse_args(arguments)
    safe_output()
    folder = asked.folder.resolve()
    if asked.part:
        return run_one(folder, asked.part)
    lock = None
    try:
        here()  # it refuses a system with no part, before anything is made
        folder.mkdir(parents=True, exist_ok=True)
        refuse_a_cloud_folder(folder)
        if asked.steps == ["confirm"]:
            print(confirm(folder))
            return 0
        machine, places = places_here(folder) or (None, None)
        if (folder / PROFILE).exists():
            os.environ[SETTING] = str(folder / PROFILE)  # before the first import of `fast_run`
        from skellycam.tests.capture import fast_run, hub_run

        files = hub_run.files_of_the_run({"SKELLYCAM_HARDWARE_RESULTS": str(folder / "results.jsonl"),
                                          "SKELLYCAM_HARDWARE_LOG": str(folder / "session.log")})
        only_p0 = asked.steps == ["p0"]
        every = list(dict.fromkeys(step[:2] for step in fast_run.STEPS))
        steps = [] if only_p0 else asked.steps or (list(DARK_STEPS) if asked.dark else [step for step in every if step not in BY_NAME])
        if unknown := [step for step in steps if step not in every]:
            why = "".join(f". {fast_run.why_no_step(step)}" for step in unknown if step in fast_run.CAUSE_STEPS)
            raise Refused(f"no step {', '.join(unknown)} for the cameras of this computer: it has {', '.join(every)}{why}")
        lock, run = machine_lock("session"), None
        for name in ("first", "second"):
            machine_lock(name).close()
        if not only_p0:
            head = refuse_wrong_tree(asked.commit or "")
            if places is not None:  # else P0 refuses
                run = dict(system=sys.platform, machine=machine, commit=head, profile=hash_of(places), mode="dark" if asked.dark else "usual")
                refuse_another_run(folder, run)
        if wrong := p0(here().real_system(), folder, places, asked.dark):
            raise Refused("; ".join(wrong))
        if only_p0:
            return 0

        def say(text: str) -> None:
            print(time.strftime("%H:%M:%S"), text, flush=True)
            files.log(text)

        def end(*_):
            raise KeyboardInterrupt("SIGTERM")
        signal.signal(signal.SIGINT, signal.default_int_handler)
        signal.signal(signal.SIGTERM, end)
        (folder / STOP).unlink(missing_ok=True)
        files.record(kind="session", **run)
        with here().stay_awake(not asked.dark):
            say(f"the session starts at the commit {asked.commit}: {', '.join(steps)}")
            session = Session(folder, say)
            whole = session.run(steps)
            say("the session ended early" if not whole else f"these steps did not do their work: {', '.join(session.not_done)}. Read their .out files"
                if session.not_done else "each step ran and ended")
        return 0 if whole and not session.not_done else 1
    except Refused as reason:
        print(f"The session does not start, and it opened no camera: {reason}")
        return 2
    finally:
        if lock is not None:
            lock.close()


if __name__ == "__main__":
    end_the_part(main())

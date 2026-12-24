"""The name that a person knows for a program, from the desktop entries of the system: "OBS Studio" for `obs`
(specs/unix-capture.md 4.13.1 item 4). An entry is data of other people: nothing here runs it, and no line goes to a log."""

import os
import shlex
import shutil

ENTRY_LIMIT = 65536  # characters; a longer file is not read


def proper_name(programs: tuple, is_late) -> str | None:
    """The `Name` of the one visible entry whose `Exec` runs the first of `programs` (file names) that has an entry. None: no such
    entry, two names for one program, or `is_late()`."""
    found, seen = {}, set()
    for folder in _folders():
        try:
            files = os.listdir(folder)
        except OSError:
            continue
        for file in files:
            if is_late():
                return None
            if file.endswith(".desktop") and file not in seen:  # an entry hides one with its file name in a later folder
                seen.add(file)
                program, name = _entry(f"{folder}/{file}")
                found.setdefault(program, set()).add(name)
    names = next((found[program] for program in programs if program and program in found), set())
    return names.pop() if len(names) == 1 else None


def _folders() -> list:
    home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    others = os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [f"{folder}/applications" for folder in (home, *others.split(":")) if os.path.isabs(folder)]


def _entry(path: str) -> tuple:
    """(the file name of the program, `Name`), or (None, None) for an entry that is not visible or not clear."""
    nothing = None, None
    try:
        if not os.path.isfile(path):  # an open of a pipe waits
            return nothing
        with open(path, encoding="utf-8", errors="ignore") as file:
            text = file.read(ENTRY_LIMIT + 1)
        group = text.partition("[Desktop Entry]")[2].partition("\n[")[0]
        keys = {key.strip(): value.strip() for key, _, value in (line.partition("=") for line in group.split("\n"))}
        args = shlex.split(keys.get("Exec", ""))
    except (OSError, ValueError):
        return nothing
    hidden = "true" in (keys.get("NoDisplay"), keys.get("Hidden")) or keys.get("TryExec") and not shutil.which(keys["TryExec"])
    if len(text) > ENTRY_LIMIT or hidden or keys.get("Type") != "Application" or not keys.get("Name"):
        return nothing
    if any(arg.startswith(("--app-id=", "--app=")) for arg in args):  # a web page as an app: the browser has another name
        return nothing
    while args and (os.path.basename(args[0]) == "env" or "=" in args[0]):  # env X=1 obs
        args.pop(0)
    program, *rest = args or [""]
    if os.path.basename(program) == "flatpak":  # flatpak run --command=obs <the app>
        program, rest = next((arg.partition("=")[2] for arg in rest if arg.startswith("--command=")), ""), []
    # a file as an argument (`python3 viewer.py`, `java -jar x.jar`): the entry is for that file and not for each use of the program
    if not program or any(not arg.startswith(("-", "%")) for arg in rest):
        return nothing
    return os.path.basename(program), keys["Name"]

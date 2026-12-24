"""T-UNX-210 to T-UNX-219 of specs/unix-capture.md 4.13.1 item 4: the name of the program that uses a camera, on the screen only.

The camera node is a file, and `/proc` is a made folder, so no camera is opened. T-UNX-217 uses the real `/proc` with a second process.
"""

import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from skellycam.core.camera.capture.v4l2 import holders
from skellycam.core.camera.capture.v4l2.errors import IN_USE_REASON
from skellycam.tests.capture.capture_session import capture_app, capture_logs
from skellycam.tests.capture.fake_source import FakeScript

linux_only = pytest.mark.skipif(sys.platform != "linux", reason="/proc is only on Linux")
CANARY = "zq-canary-program"
PACKAGE = Path(holders.__file__).parents[4]


class Proc:
    """A made `/proc`. `node` makes a camera node; `add` makes a process that holds nodes, and maps the nodes of `maps`."""

    def __init__(self, root: Path):
        self.root, self.nodes = root / "proc", root / "dev"
        self.root.mkdir()
        self.nodes.mkdir()

    def node(self, name="video0") -> str:
        path = self.nodes / name
        path.touch()
        return str(path)

    def add(self, pid, comm, *, holds=(), maps=(), exe=None, args=None, parent=1):
        folder = self.root / str(pid)
        (folder / "fd").mkdir(parents=True)
        (folder / "comm").write_bytes((comm if isinstance(comm, bytes) else comm.encode()) + b"\n")
        (folder / "cmdline").write_bytes(b"\0".join(a.encode() for a in args or [f"/usr/bin/{comm}"]) + b"\0")
        (folder / "stat").write_text(f"{pid} (a) b) S {parent} {pid} {pid} 0 -1")  # a `comm` can hold a parenthesis
        os.symlink(exe or f"/usr/bin/{os.fsdecode(comm)}", folder / "exe")
        os.symlink("/dev/null", folder / "fd" / "0")
        for number, node in enumerate(holds, 3):
            os.symlink(node, folder / "fd" / str(number))
        lines = ["7f0000000000-7f0000001000 r-xp 00000000 00:01 77                         /usr/lib/libc.so.6"]
        for node in maps:
            at = os.stat(node)
            lines.append(f"7f1000000000-7f1000001000 rw-s 00000000 {os.major(at.st_dev):02x}:{os.minor(at.st_dev):02x} "
                         f"{at.st_ino}                         {node}")
        (folder / "maps").write_text("\n".join(lines) + "\n")
        return folder

    def names(self, paths, closing=(), **limits):
        return holders.program_names(paths, frozenset(closing), proc=str(self.root), dev=str(self.nodes), **limits)


@pytest.fixture
def proc(tmp_path):
    return Proc(tmp_path)


@pytest.fixture(autouse=True)
def entries(tmp_path, monkeypatch):
    """The two folders of desktop entries, empty: a name must not depend on the programs of this machine."""
    home, system = tmp_path / "home" / "applications", tmp_path / "system" / "applications"
    for folder in (home, system):
        folder.mkdir(parents=True)
    monkeypatch.setenv("XDG_DATA_HOME", str(home.parent))
    monkeypatch.setenv("XDG_DATA_DIRS", f"relative/folder:{tmp_path / 'missing'}:{system.parent}")
    return home, system


def entry(folder, file, name, command, *lines):
    (folder / f"{file}.desktop").write_text("\n".join(
        ["# a comment", "[Desktop Entry]", "Type=Application", f"Name={name}", "Name[de]=Der Name", f"Exec={command}", *lines, "",
         "[Desktop Action new]", "Name=New Window", "Exec=other --new"]) + "\n", encoding="utf-8")


@linux_only
def test_t_unx_210_the_program_that_streams_is_named_and_an_idle_holder_is_not(proc):
    camera, other = proc.node(), proc.node("video2")
    proc.add(10, "idle-panel", holds=[camera, other])
    proc.add(11, "obs", holds=[camera], maps=[camera])
    assert proc.names({"a": camera, "b": other}) == {"a": "obs"}


@linux_only
def test_t_unx_210_only_an_idle_holder_gives_no_name(proc):
    camera = proc.node()
    proc.add(10, "idle-panel", holds=[camera])
    proc.add(11, "old-mapping", maps=[camera])  # the node is closed: another stream can use the camera now
    assert proc.names({"a": camera}) == {}


@linux_only
@pytest.mark.parametrize("comm", ["pipewire", "wireplumber"])
def test_t_unx_210_a_service_that_no_person_closes_gives_no_name(proc, comm):
    camera = proc.node()
    proc.add(10, comm, holds=[camera], maps=[camera])
    assert proc.names({"a": camera}) == {}


@linux_only
def test_t_unx_210_two_programs_give_no_guess_and_two_processes_of_one_program_give_its_name(proc):
    camera, other = proc.node(), proc.node("video2")
    for pid, comm in ((10, "obs"), (11, "cheese")):
        proc.add(pid, comm, holds=[camera], maps=[camera])
    for pid in (12, 13):
        proc.add(pid, "zoom", holds=[other], maps=[other])
    assert proc.names({"a": camera, "b": other}) == {"b": "zoom"}


@linux_only
def test_t_unx_211_processes_that_cannot_be_read_or_that_end_are_passed_over(proc, monkeypatch):
    camera = proc.node()
    proc.add(10, "obs", holds=[camera], maps=[camera])
    ended = proc.add(9, "ended", holds=[camera], maps=[camera])
    (ended / "maps").unlink()
    (proc.root / "8").mkdir()  # it ended before the look at its files
    gone = proc.add(7, "gone")
    os.symlink(proc.nodes / "no-such-node", gone / "fd" / "9")
    foreign = proc.add(6, "root-tool", holds=[camera], maps=[camera])
    (proc.root / "self").mkdir()
    listdir = os.listdir

    def refuse(path):
        if str(path) == str(foreign / "fd"):  # chmod does not refuse root
            raise PermissionError(13, "Permission denied")
        return listdir(path)

    monkeypatch.setattr(holders.os, "listdir", refuse)
    assert proc.names({"a": camera}) == {"a": "obs"}


@linux_only
def test_t_unx_211_a_program_of_another_user_gives_no_name(proc, monkeypatch):
    camera = proc.node()
    proc.add(10, "root-tool", holds=[camera], maps=[camera])
    listdir = os.listdir

    def refuse(path):
        if str(path).endswith("/fd"):
            raise PermissionError(13, "Permission denied")
        return listdir(path)

    monkeypatch.setattr(holders.os, "listdir", refuse)
    assert proc.names({"a": camera}) == {}
    assert proc.names({"a": str(proc.nodes / "unplugged")}) == {}


@linux_only
def test_t_unx_211_a_file_outside_the_node_folder_is_not_followed(proc, monkeypatch):
    """`stat` of a file on a network folder that does not answer waits with no limit."""
    camera = proc.node()
    proc.add(10, "obs", holds=["/mnt/dead-share/take.mkv", camera], maps=[camera])
    seen, stat = [], os.stat
    monkeypatch.setattr(holders.os, "stat", lambda path, **more: seen.append(str(path)) or stat(path, **more))
    assert proc.names({"a": camera}) == {"a": "obs"}
    assert [path for path in seen if "/fd/" in path] == [str(proc.root / "10" / "fd" / "4")]


@linux_only
def test_t_unx_212_the_pass_over_many_processes_ends_at_its_limit(proc):
    camera = proc.node()
    for pid in range(1000, 3000):
        (proc.root / str(pid) / "fd").mkdir(parents=True)
    proc.add(5000, "obs", holds=[camera], maps=[camera])
    assert proc.names({"a": camera}, limit_s=60.0) == {"a": "obs"}
    ticks = []

    def clock():  # each look at the time costs 10 ms
        ticks.append(1)
        return len(ticks) * 0.01

    proc.names({"a": camera}, limit_s=1.0, clock=clock)
    assert 100 <= len(ticks) <= 110, "it ends after about 100 of 2001 processes"


@linux_only
def test_t_unx_212_a_read_that_hangs_does_not_hold_the_answer_and_the_next_look_does_not_wait_for_it(monkeypatch):
    release, looks = threading.Event(), []

    def hang(paths, closing, **_):
        looks.append(1)
        release.wait(30)
        return {}

    monkeypatch.setattr(holders, "LOOK_LIMIT_S", 0.1)
    monkeypatch.setattr(holders, "_nodes", lambda camera_ids: {"a": "/dev/null"})
    monkeypatch.setattr(holders, "program_names", hang)
    try:
        assert holders.programs_of(["a"]) == {}
        assert holders.programs_of(["a"]) == {} and looks == [1], "no second thread piles up on a hang"
    finally:
        release.set()
        assert holders._look.acquire(timeout=10)
        holders._look.release()


@linux_only
def test_t_unx_212_a_second_question_during_a_look_waits_and_also_gets_its_answer(monkeypatch):
    """Two cameras that fail one after the other: the screen asks again before the first answer, and uses the second answer."""
    entered, release, answers = threading.Event(), threading.Event(), {}

    def look(camera_ids, closing):
        entered.set()
        release.wait(30)
        return dict.fromkeys(camera_ids, "obs")

    monkeypatch.setattr(holders, "SCAN_LIMIT_S", 20.0)
    monkeypatch.setattr(holders, "LOOK_LIMIT_S", 30.0)
    monkeypatch.setattr(holders, "_look_up", look)
    threads = [threading.Thread(target=lambda ids=ids: answers.update({len(ids): holders.programs_of(ids)})) for ids in (["a"], ["a", "b"])]
    threads[0].start()
    assert entered.wait(10)
    threads[1].start()
    threads[1].join(0.2)
    release.set()
    for thread in threads:
        thread.join(30)
    assert answers == {1: {"a": "obs"}, 2: {"a": "obs", "b": "obs"}}


@linux_only
@pytest.mark.parametrize("comm, exe, name", [
    ("firefox", "/usr/lib/firefox/firefox", "firefox"),
    ("a-very-long-pro", "/opt/a-very-long-program", "a-very-long-program"),  # the kernel cuts `comm` at 15 characters
    ("a-very-long-pro", "/opt/a-very-long-program (deleted)", "a-very-long-program"),
    ("fifteen-letters", "/usr/bin/python3.13", "fifteen-letters"),  # a script: `exe` is another program
    ("Web Content", "/usr/bin/x", "Web Content"),
    (b"ev\x1b[31mil\t\nna\xffme\xe2\x80\xae", "/x", "ev[31mil name"),  # an escape, a line end, no UTF-8, a text direction mark
    ("<b>$t(x)</b>", "/x", "<b>$t(x)</b>"),  # plain text for the screen
    (b"\x01\x02", "/x", None),
    ("p" * 15, "/opt/" + "p" * 200, "p" * 39 + "…"),
])
def test_t_unx_213_the_name_is_whole_clean_and_short(proc, comm, exe, name):
    camera = proc.node()
    proc.add(10, comm if isinstance(comm, bytes) else comm, holds=[camera], maps=[camera], exe=exe, args=["x"])
    assert proc.names({"a": camera}) == ({"a": name} if name else {})


@linux_only
@pytest.mark.parametrize("command, comm, exe, name", [
    ("obs", "obs", "/usr/bin/obs", "The App"),
    ("/usr/bin/obs %U", "obs", "/usr/bin/obs", "The App"),
    ('"/opt/my app/cam" --from-menu %f', "cam", "/opt/my app/cam", "The App"),
    ("env X=1 Y=2 /snap/bin/obs %U", "obs", "/snap/obs/12/bin/obs", "The App"),
    ("/usr/bin/env X=1 obs", "obs", "/usr/bin/obs", "The App"),
    ("firefox %u", "Web Content", "/usr/lib/firefox/firefox", "The App"),  # a helper process
    ("firefox", "firefox", "/usr/lib/firefox/firefox-bin", "The App"),  # `Exec` is a script with another program below it
    ("cam-link", "cam-link", "/opt/cam-1.2/cam", "The App"),  # a symbolic link: `comm` has the name of the link
    ("flatpak run --branch=stable --command=obs --file-forwarding org.obs @@u %U @@", "obs", "/app/bin/obs", "The App"),
    ("OBS", "obs", "/usr/bin/obs", "obs"),  # another case is another program
    ("cheese", "obs", "/usr/bin/obs", "obs"),
    ("python3 /opt/viewer.py", "python3", "/usr/bin/python3", "python3"),  # the entry is for one script
    ("java -jar x.jar", "java", "/usr/bin/java", "java"),
    ("sh -c 'obs --x'", "obs", "/usr/bin/obs", "obs"),
    ('obs "open quote', "obs", "/usr/bin/obs", "obs"),
    ("", "obs", "/usr/bin/obs", "obs"),
    ("env X=1", "obs", "/usr/bin/obs", "obs"),
    ("flatpak run org.obs", "flatpak", "/usr/bin/flatpak", "flatpak"),
])
def test_t_unx_218_the_name_of_the_one_desktop_entry_of_the_program(proc, entries, command, comm, exe, name):
    camera = proc.node()
    proc.add(10, comm, holds=[camera], maps=[camera], exe=exe)
    entry(entries[1], "app", "The App", command)
    entry(entries[1], "unrelated", "Unrelated", "unrelated")
    assert proc.names({"a": camera}) == {"a": name}


@linux_only
@pytest.mark.parametrize("home, system, name", [
    ([], [("a", "One", "obs"), ("b", "Two", "obs")], "obs"),  # two names for one program: no guess
    ([], [("a", "One", "obs"), ("b", "One", "obs --x")], "One"),
    ([("a", "Mine", "obs")], [("a", "One", "obs")], "Mine"),  # the file of the user takes the place of the file of the system
    ([("a", "Mine", "obs", "NoDisplay=true")], [("a", "One", "obs")], "obs"),
    ([], [("a", "One", "obs", "NoDisplay=true"), ("b", "Two", "obs")], "Two"),
    ([], [("a", "One", "obs", "Hidden=true")], "obs"),
    ([], [("a", "One", "obs", "TryExec=/no/such/program")], "obs"),
    ([], [("a", "One", "obs", "TryExec=sh")], "One"),
    ([], [("a", "One", "obs", "Type=Link")], "obs"),
    ([], [("a", "", "obs")], "obs"),
])
def test_t_unx_218_only_visible_entries_count(proc, entries, home, system, name):
    camera = proc.node()
    proc.add(10, "obs", holds=[camera], maps=[camera])
    for folder, items in zip(entries, (home, system)):
        for item in items:
            entry(folder, *item)
    assert proc.names({"a": camera}) == {"a": name}


@linux_only
def test_t_unx_218_the_name_of_our_app_stays(proc, entries):
    camera = proc.node()
    proc.add(10, "skellycam_server", holds=[camera], maps=[camera])
    entry(entries[1], "app", "Other", "skellycam_server")
    assert proc.names({"a": camera}) == {"a": "SkellyCam"}


@linux_only
def test_t_unx_219_an_entry_is_data_of_other_people(proc, entries, tmp_path):
    camera = proc.node()
    proc.add(10, "obs", holds=[camera], maps=[camera])
    folder, mark = entries[1], tmp_path / "ran"
    (folder / "folder.desktop").mkdir()
    os.mkfifo(folder / "pipe.desktop")  # an open of it waits with no end
    os.symlink("no-such-file", folder / "link.desktop")
    (folder / "bytes.desktop").write_bytes(b"\xff\xfe[Desktop Entry]\nType")
    entry(folder, "long", "Too Long", "obs", "Comment=" + "x" * 70000)
    entry(folder, "shell", "Shell", f"$(touch {mark}) `touch {mark}`; touch {mark}")
    assert proc.names({"a": camera}) == {"a": "obs"} and not mark.exists()
    entry(folder, "app", "\x1b[31m<b>OBS</b>\u202e " + "S" * 100, "obs")
    assert proc.names({"a": camera}) == {"a": "[31m<b>OBS</b> " + "S" * 24 + "…"}
    entry(folder, "app", "\u202e", "obs")
    assert proc.names({"a": camera}) == {"a": "obs"}


@linux_only
def test_t_unx_219_the_entries_are_read_only_for_the_shown_program_and_within_the_limit(proc, entries, monkeypatch):
    camera = proc.node()
    proc.add(10, "idle-panel", holds=[camera])
    reads = []
    real = holders.proper_name
    monkeypatch.setattr(holders, "proper_name", lambda programs, is_late: reads.append(programs) or real(programs, is_late))
    assert proc.names({"a": camera}) == {} and reads == []
    proc.add(11, "obs", holds=[camera], maps=[camera])
    for i in range(300):
        entry(entries[1], f"app{i}", f"App {i}", f"app{i}")
    entry(entries[0], "obs", "OBS Studio", "obs")
    assert proc.names({"a": camera}, limit_s=60.0) == {"a": "OBS Studio"} and reads == [("obs", "obs")]
    looks = []
    assert real(("obs", "obs"), lambda: looks.append(1) or len(looks) > 50) is None and len(looks) == 51, "it ends at the limit"
    monkeypatch.setattr(holders, "proper_name", lambda programs, is_late: None)
    assert proc.names({"a": camera}, limit_s=60.0) == {"a": "obs"}, "then the name of the system"


@linux_only
@pytest.mark.parametrize("parents, name", [
    ([["/opt/SkellyCam/skellycam_server"]], "SkellyCam"),
    ([["/opt/SkellyCam/skellycam_server"], ["/opt/SkellyCam/skellycam"]], "SkellyCam"),
    ([["/venv/bin/python3", "/venv/bin/skellycam"]], "SkellyCam"),
    ([["python", "-m", "skellycam.run"]], "SkellyCam"),
    ([["python", "-c", "from multiprocessing.spawn import spawn_main"], ["python", "-X", "utf8", "-m", "skellycam"]], "SkellyCam"),
    ([["python", "-c", "x"], ["python", "-m", "freemocap"]], "FreeMoCap"),
    ([["python", "viewer.py", "--folder", "skellycam"]], "python3"),
    ([["python", "skellycam_viewer.py"]], "python3"),
    ([["python", "-m", "skellycam_tools"]], "python3"),
    ([["python", "/srv/x/skellycam/tools/viewer.py"]], "python3"),
    ([["ffplay", "x"], ["python", "-m", "skellycam"]], "python3"),  # a program that SkellyCam or a terminal in it started
    ([["python", "-c", "x"], ["code", "/srv/x/skellycam"]], "python3"),
])
def test_t_unx_214_another_skellycam_and_its_camera_processes_are_named_skellycam(proc, parents, name):
    camera = proc.node()
    for i, args in enumerate(parents):
        held = [camera] if i == 0 else []
        proc.add(10 + i, "python3", holds=held, maps=held, args=args, parent=11 + i)
    assert proc.names({"a": camera}) == {"a": name}


@linux_only
@pytest.mark.parametrize("server", [["python", "-m", "skellycam"], ["python", "host.py"], ["/opt/skellycam_server"]])
def test_t_unx_214_a_process_of_this_server_gives_no_name(proc, monkeypatch, server):
    """"Close SkellyCam" does not help a person who looks at SkellyCam."""
    camera = proc.node()
    proc.add(20, "python3", holds=[camera], maps=[camera], args=["python", "-c", "x"], parent=21)
    proc.add(21, "python3", args=server)
    monkeypatch.setattr(holders.os, "getpid", lambda: 21)
    assert proc.names({"a": camera}) == {}


@linux_only
def test_t_unx_214_an_older_camera_process_of_this_server_is_closing_and_another_skellycam_is_not(proc, monkeypatch):
    """The server knows its older processes by their ids. Each other process of this server gives nothing, and another SkellyCam its name."""
    cameras = {camera_id: proc.node(f"video{i}") for i, camera_id in enumerate("abcd")}
    a, b, c, d = cameras.values()
    server, other = ["python", "-m", "skellycam"], ["python", "-c", "x"]
    proc.add(20, "python3", args=server)
    proc.add(21, "python3", holds=[a], maps=[a], args=other, parent=20)  # an older camera process of this server
    proc.add(22, "python3", holds=[b], maps=[b], args=other, parent=20)  # a camera process that works, or a certify child
    proc.add(30, "python3", args=server)
    proc.add(31, "python3", holds=[c], maps=[c], args=other, parent=30)  # another SkellyCam beside this one
    proc.add(23, "python3", holds=[d], maps=[d], args=other, parent=20)  # the camera was refused, and its process still closes it
    proc.add(40, "obs", holds=[d], maps=[d])
    monkeypatch.setattr(holders.os, "getpid", lambda: 20)
    assert proc.names(cameras, closing=[21]) == {"a": None, "c": "SkellyCam", "d": "obs"}
    (proc.root / "21" / "maps").write_text("")
    assert "a" not in proc.names(cameras, closing=[21]), "it only holds the node open: that is not sure"


@linux_only
def test_t_unx_214_the_server_gives_the_processes_that_no_camera_has_now(monkeypatch):
    """A removed camera and a closed group leave a process that still runs; the process of each camera of a group is not one."""
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        assert app.manager.closing_camera_pids() == frozenset()
        app.detect()
        app.apply_all()
        first, second = app.factory.camera_ids
        for camera_id in (first, second):
            app.wait_state(camera_id, "ready")
        old, now = app.worker(first).worker, app.worker(second).worker
        monkeypatch.setattr(type(old), "pid", property(lambda worker: {old: 71, now: 72}.get(worker, 73)))
        assert app.manager.closing_camera_pids() == frozenset()
        with monkeypatch.context() as removed:
            removed.delitem(app.group.cameras.camera_workers, first)
            assert app.manager.closing_camera_pids() == frozenset({71})


@linux_only
def test_t_unx_214_the_answer_has_null_for_an_older_process(monkeypatch):
    failing(monkeypatch, "camera-in-use", IN_USE_REASON)
    monkeypatch.setattr(holders, "_look_up", lambda camera_ids, closing: {camera_ids[0]: None} if closing == {71} else {})
    with capture_app(monkeypatch, [FakeScript()]) as app:
        app.detect()
        app.apply_all()
        busy = app.factory.camera_ids[0]
        app.wait_state(busy, "failed")
        monkeypatch.setattr(type(app.manager), "closing_camera_pids", lambda manager: frozenset({71}))
        assert asked(app) == {"programs": {busy: None}}


def failing(monkeypatch, code, reason):
    """Let each open of the first camera fail with this code and reason."""
    from skellycam.core.camera.capture.source import CaptureFailure
    from skellycam.tests.capture import capture_session

    class Factory(capture_session.FakeSourceFactory):
        def __call__(self, config):
            source = super().__call__(config)
            if config.camera_id == self.camera_ids[0]:
                def refuse(request):
                    raise CaptureFailure("open", reason, code=code)
                source.open = refuse
            return source

    monkeypatch.setattr(capture_session, "FakeSourceFactory", Factory)


def asked(app, **headers) -> dict:
    answer = app.client.get("/skellycam/camera/holders", headers=headers or {"host": "localhost:53117"})
    assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store", answer.text
    return answer.json()


@linux_only
@pytest.mark.parametrize("code, reason, looks", [
    ("camera-in-use", IN_USE_REASON, True),
    ("camera-in-use", "another program changed the camera mode during the start", False),
    ("open-failed", IN_USE_REASON, False),
    ("no-access", "no access to the video device", False),
])
def test_t_unx_215_a_look_only_for_a_camera_that_was_refused_as_busy_and_only_when_the_screen_asks(monkeypatch, code, reason, looks):
    failing(monkeypatch, code, reason)
    seen = []
    monkeypatch.setattr(holders, "_look_up", lambda camera_ids, closing: seen.append(list(camera_ids)) or {camera_ids[0]: "obs"})
    with capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        assert asked(app) == {"programs": {}}, "no group"
        app.detect()
        busy, good = app.factory.camera_ids
        app.apply_all()
        app.wait_state(busy, "failed")
        app.wait_state(good, "ready")
        assert seen == [], "neither the detection nor the start looks"
        assert asked(app) == {"programs": {busy: "obs"} if looks else {}}
        assert seen == ([[busy]] if looks else [])


@linux_only
def test_t_unx_215_a_web_page_gets_no_name(monkeypatch):
    """CORS lets each page read an answer of this server, so the route answers only its own screen and a local program."""
    failing(monkeypatch, "camera-in-use", IN_USE_REASON)
    monkeypatch.setattr(holders, "_look_up", lambda camera_ids, closing: dict.fromkeys(camera_ids, "obs"))
    with capture_app(monkeypatch, [FakeScript()]) as app:
        app.detect()
        app.apply_all()
        busy = app.factory.camera_ids[0]
        app.wait_state(busy, "failed")
        for headers in ({"origin": "http://127.0.0.1:7777"}, {"origin": "http://localhost:7777"},
                        {"host": "localhost:53117"}, {"host": "127.0.0.1:53117"}, {"host": "[::1]:53117"}):
            assert asked(app, **headers) == {"programs": {busy: "obs"}}, headers
        for headers in ({"origin": "https://example.org"}, {"origin": "null"}, {"origin": "http://localhost:8080"}, {"origin": ""},
                        {"origin": "http://127.0.0.1:7777.example.org"}, {"host": "example.org:53117"}, {"host": "localhost.example.org"}):
            assert asked(app, **headers) == {"programs": {}}, headers


@linux_only
def test_t_unx_215_no_look_during_a_recording(monkeypatch, tmp_path):
    failing(monkeypatch, "camera-in-use", IN_USE_REASON)
    monkeypatch.setattr(holders, "_look_up", lambda camera_ids, closing: pytest.fail("a look"))
    with capture_app(monkeypatch, [FakeScript()]) as app:
        app.detect()
        app.apply_all()
        app.wait_state(app.factory.camera_ids[0], "failed")
        monkeypatch.setattr(type(app.manager), "recording", lambda manager: True)
        assert asked(app) == {"programs": {}}


@pytest.mark.parametrize("system", ["win32", "darwin"])
def test_t_unx_215_no_look_on_another_system(monkeypatch, system):
    monkeypatch.setattr(holders.sys, "platform", system)
    monkeypatch.setattr(holders, "_look_up", lambda camera_ids, closing: pytest.fail("a look"))
    assert holders.programs_of(["a"]) == {}


@linux_only
def test_t_unx_216_the_name_is_only_in_the_answer_to_the_screen(monkeypatch, tmp_path, proc, entries):
    """The whole way with a real look: the name is in no log line, state, other answer or file of a recording."""
    failing(monkeypatch, "camera-in-use", IN_USE_REASON)
    node = proc.node()
    proc.add(10, CANARY[:15], holds=[node], maps=[node], exe=f"/opt/{CANARY}")
    monkeypatch.setattr(holders, "PROC", str(proc.root))
    monkeypatch.setattr(holders, "DEV", str(proc.nodes))
    monkeypatch.setattr(holders, "_nodes", lambda camera_ids: {camera_id: node for camera_id in camera_ids})
    entry(entries[1], CANARY, f"{CANARY} Studio", CANARY)  # the name of the entry and the name of the program
    takes = tmp_path / "takes"
    with capture_logs() as logs, capture_app(monkeypatch, [FakeScript(), FakeScript()]) as app:
        app.detect()
        busy, good = app.factory.camera_ids
        answers = [app.apply_all().text]
        app.wait_state(busy, "failed")
        app.wait_state(good, "ready")
        assert asked(app) == {"programs": {busy: f"{CANARY} Studio"}}
        answers.append(app.apply_all().text)  # an answer after the look
        answers.append(json.dumps(app.manager.to_state_dict(), default=str))
        answers.append(json.dumps([status.serialize() for status in app.group.cameras.orchestrator.camera_statuses.values()], default=str))
        answers.append(app.record_start(takes).text)
        app.apply({busy: app.config(busy, use_this_camera=False), good: app.config(good)})
        assert app.record_start(takes, "second").status_code == 200
        answers.append(app.record_stop().text)
    cut = CANARY[:15]
    assert any("camera" in message.lower() for message in logs.messages(0)), "the logs were caught"
    assert [message for message in logs.messages(0) if cut in message] == []
    assert [answer for answer in answers if cut in answer] == []
    files = [path for path in takes.rglob("*") if path.is_file()]
    assert files and [path.name for path in files if cut.encode() in path.read_bytes() or cut in path.name] == []


@linux_only
def test_t_unx_216_an_error_of_the_look_logs_no_name(monkeypatch):
    def fault(camera_ids, closing):
        raise RuntimeError(CANARY)

    monkeypatch.setattr(holders, "_look_up", fault)
    with capture_logs() as logs:
        assert holders.programs_of(["a"]) == {}
    assert any("RuntimeError" in message for message in logs.messages(0))
    assert [message for message in logs.messages(0) if CANARY in message] == [] and logs.tracebacks() == []


def test_t_unx_216_only_the_route_of_the_screen_uses_the_look():
    """So no log line, certify report, crash report or recording file can hold a name."""
    users = {path.relative_to(PACKAGE).as_posix() for path in PACKAGE.rglob("*.py")
             if "tests" not in path.parts and re.search(r"\bprograms_of\b|\bprogram_names\b|\bproper_name\b", path.read_text(encoding="utf-8"))}
    assert users == {"core/camera/capture/v4l2/desktop_names.py", "core/camera/capture/v4l2/holders.py", "api/http/cameras/camera_router.py"}


HOLD = """
import mmap, os, sys
path, name, use = sys.argv[1:]
fd = os.open(path, os.O_RDWR)
held = mmap.mmap(fd, 4096) if use == "stream" else None
with open("/proc/self/comm", "w") as comm:
    comm.write(name)
print("ready", flush=True)
sys.stdin.read()
"""


@linux_only
def test_t_unx_217_a_real_second_process(monkeypatch, tmp_path):
    camera, idle = tmp_path / "video0", tmp_path / "video2"
    for path in (camera, idle):
        path.write_bytes(bytes(4096))
    paths = {"a": str(camera), "b": str(idle)}
    held = [subprocess.Popen([sys.executable, "-c", HOLD, str(path), name, use], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            for path, name, use in ((camera, "fake-streamer", "stream"), (idle, "fake-idle", "open"))]
    try:
        for process in held:
            assert process.stdout.readline() == "ready\n"
        assert holders.program_names(paths, dev=str(tmp_path), limit_s=60.0) == {}, "a process below this process"
        monkeypatch.setattr(holders.os, "getpid", lambda: 0)  # now this process is another program
        assert holders.program_names(paths, dev=str(tmp_path), limit_s=60.0) == {"a": "fake-streamer"}
    finally:
        for process in held:
            process.communicate(timeout=30)
    assert holders.program_names(paths, dev=str(tmp_path), limit_s=60.0) == {}, "the program ended"

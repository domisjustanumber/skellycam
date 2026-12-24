"""The order in which the kernel releases the two nodes of a killed camera process (specs/unix-capture.md 4.3.7):
T-UNX-183 and T-UNX-184. Linux only. No camera is opened, and no test tries to cause the fault in the driver.

`kill_at_each_call` opens a camera of the fake with the real `V4L2Source`, takes some frames and closes it, in a process
of its own for each kill. Each node of the fake is also a plain file, with a real file number and with the maps of the real
`V4L2System`. `inotify` gives one event when the kernel releases such a file. So the order of the events is the release
order.
"""

import ctypes
import functools
import json
import mmap
import os
import signal
import struct
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from skellycam.core.camera.capture.source import CaptureRequest
from skellycam.core.camera.capture.v4l2 import detect, device, source
from skellycam.tests.capture.fake_v4l2 import FakeCamera, FakeV4L2System

pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the release order of the Linux kernel (inotify)")

PRODUCT, NO_NUMBER, META_LAST = "the-product", "maps-hold-no-number", "meta-mapped-last"
VIDEO_FIRST, META_FIRST = ["video", "meta"], ["meta", "video"]
NODES = ("video", "meta")
FILE_BYTES = 64 << 20  # the fake puts buffer n at n MiB. The files are empty and take no space
IN_CLOSE_WRITE = 0x8
FRAMES = 40


class _BothMaps:
    """The map of the fake for the source, and the real map that holds the file."""

    def __init__(self, fake, real, after):
        self._fake, self._real, self._after = fake, real, after

    def __getitem__(self, key):
        return self._fake[key]

    def close(self) -> None:
        self._real.close()
        self._fake.close()
        self._after("munmap")


class _FileSystem(FakeV4L2System):
    """The fake with real file numbers. `after(name)` runs after each call but `QBUF`, `DQBUF` and `poll`."""

    def __init__(self, camera, folder: str, after):
        super().__init__(camera)
        self._folder, self._after, self._real = folder, after, device.V4L2System()

    def open(self, path, flags):
        name = "meta" if self.nodes[path].meta else "video"
        number = self._real.open(os.path.join(self._folder, name), flags)
        self._next_handle = number - 1  # the fake then gives this number to the source
        handle = super().open(path, flags)
        assert handle == number
        self._after("open")
        return handle

    def mmap(self, handle, length, offset):
        both = _BothMaps(super().mmap(handle, length, offset), self._real.mmap(handle, length, offset), self._after)
        self._after("mmap")
        return both

    def close(self, handle):
        super().close(handle)
        self._real.close(handle)
        self._after("close")

    def ioctl(self, handle, request, data):
        try:
            super().ioctl(handle, request, data)
        finally:  # also after a call that fails, for example for a control that the camera does not have
            if request not in (self.v.VIDIOC_QBUF, self.v.VIDIOC_DQBUF):
                self._after(self.calls[-1])


class _MetaMappedLast(source.V4L2Source):
    """A wrong source: it sets up the metadata node after the maps of the video buffers."""

    def _open_meta(self, camera):
        self._late = camera

    def _take_priority(self, video):  # it would refuse the late set-up
        self.priority_record = False

    def _map_buffers(self, handle, kind, count, maps):
        super()._map_buffers(handle, kind, count, maps)
        if kind == source.CAPTURE:
            super()._open_meta(self._late)


def _highest_numbers(folder: str) -> dict:
    """The highest file number of each node, from /proc: the check for a real camera."""
    highest = {}
    for name in os.listdir("/proc/self/fd"):
        try:
            target = os.readlink(f"/proc/self/fd/{name}")
        except OSError:  # the number of the listing itself
            continue
        if os.path.dirname(target) == folder:
            node = os.path.basename(target)
            highest[node] = max(int(name), highest.get(node, -1))
    return highest


def _camera_process(variant: str, kill_at: int | None, folder: str, report: int) -> None:
    calls, starts = [], 0

    def after(name: str) -> None:
        nonlocal starts
        video, meta = system.node(camera).streaming, system.node(camera, meta=True).streaming
        starts += video and name.endswith(":STREAMON")
        # a try of the close starts the video again
        calls.append(dict(call=name, both=video and meta, in_a_try=starts > 1))
        if len(calls) - 1 == kill_at:
            os.write(report, json.dumps(calls[-1] | {"highest": _highest_numbers(folder)}).encode())
            os.kill(os.getpid(), signal.SIGKILL)

    camera = FakeCamera(0, alt_after_off=[3, 3, 0]).with_controls()  # the camera keeps its bandwidth: two tries
    system = _FileSystem(camera, folder, after)
    made = (_MetaMappedLast if variant == META_LAST else source.V4L2Source)(system)

    def feed():
        while not system.node(camera).streaming:
            time.sleep(0.001)
        system.push(camera, *system.frames(FRAMES))
    threading.Thread(target=feed, daemon=True).start()
    camera_id = detect.scan(system, probe=False).cameras[0].camera_id
    made.open(CaptureRequest(camera_id, 1280, 720, 30.0))
    made.close()
    os.write(report, json.dumps(calls).encode())


def _run(variant: str, kill_at: int | None, folder: str, libc):
    """What the process reported, and the nodes in the order of their release."""
    watch = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
    names = {libc.inotify_add_watch(watch, os.path.join(folder, node).encode(), IN_CLOSE_WRITE): node for node in NODES}
    assert watch >= 0 and -1 not in names
    read, write = os.pipe()
    child = os.fork()
    if child == 0:
        try:
            _camera_process(variant, kill_at, folder, write)
        except BaseException as error:  # noqa: BLE001 - the parent shows it
            os.write(write, json.dumps({"error": repr(error)}).encode())
        os._exit(0)
    os.close(write)
    with os.fdopen(read, "rb") as pipe:
        report = json.loads(pipe.read())
    _, status = os.waitpid(child, 0)  # the kernel has released the files of a process that it can wait for
    events = os.read(watch, 4096) if kill_at is not None else b""
    os.close(watch)
    assert "error" not in report, report
    assert kill_at is None or os.WTERMSIG(status) == signal.SIGKILL
    return report, [names[struct.unpack_from("i", events, at)[0]] for at in range(0, len(events), 16)]


def kill_at_each_call(folder: str, variant: str) -> None:
    """Print one row for each kill at which the two streams run."""
    source.CLOSE_TRIES_S = (0.01, 0.02)
    assert threading.active_count() == 1  # a fork copies only this thread
    folder = os.path.realpath(folder)
    for node in NODES:
        with open(os.path.join(folder, node), "wb") as file:
            file.truncate(FILE_BYTES)
    if variant == NO_NUMBER:  # `V4L2System.mmap` imports the module at each call
        sys.modules["mmap"] = SimpleNamespace(**{**vars(mmap), "mmap": functools.partial(mmap.mmap, trackfd=False)})
    libc, rows = ctypes.CDLL(None, use_errno=True), []
    calls, _ = _run(variant, None, folder, libc)
    for index, call in enumerate(calls):
        if call["both"]:
            row, order = _run(variant, index, folder, libc)
            rows.append(row | {"released": order})
    print(json.dumps(rows))


# ----- the tests -----

@pytest.fixture(scope="module")
def kills(tmp_path_factory):
    """`kills(variant)`: one row for each kill at which the two streams run. Each variant runs one time."""
    @functools.cache
    def of(variant: str) -> list:
        code = ("import sys; from skellycam.tests.capture.test_v4l2_release_order import kill_at_each_call; "
                "kill_at_each_call(*sys.argv[1:])")
        run = subprocess.run([sys.executable, "-c", code, str(tmp_path_factory.mktemp("nodes")), variant],
                             capture_output=True, text=True, timeout=120)
        assert run.returncode == 0, run.stderr
        return json.loads(run.stdout)
    return of


def split(rows: list) -> tuple[list, list]:
    """The kills in the open and while the camera streams, and the kills in a bandwidth try of the close."""
    return [row for row in rows if not row["in_a_try"]], [row for row in rows if row["in_a_try"]]


def test_t_unx_183_a_killed_process_releases_the_video_before_the_metadata_node(kills):
    """The metadata stream must not stop while the video streams. This rests on Python: each `mmap` copies the file
    number, and the source maps the video buffers after those of the metadata node."""
    streaming, tries = split(kills(PRODUCT))
    assert streaming[0]["call"].endswith(":STREAMON") and len(streaming) > 5
    assert [row for row in streaming if row["released"] != VIDEO_FIRST] == []
    # The known exception: the `STREAMON` of the two bandwidth tries of the close (4.3.10). The video maps are closed
    # there, so the video has the lower number. It does no harm, by reading of the kernel source: the `STREAMOFF` before
    # it emptied the metadata queue of the driver, and the capture thread has ended, so nothing fills it again (10.1).
    assert [row["call"].split(":")[1] for row in tries] == ["STREAMON"] * 2
    assert [row["released"] for row in tries] == [META_FIRST] * 2


@pytest.mark.parametrize("variant", [NO_NUMBER, META_LAST])
def test_t_unx_183_finds_a_change_that_turns_the_order_round(kills, variant):
    """`trackfd=False` for the maps, or a metadata node that is mapped after the video: each kill gives the wrong
    order."""
    streaming, _ = split(kills(variant))
    assert len(streaming) > 5 and [row for row in streaming if row["released"] != META_FIRST] == []


def test_t_unx_184_the_node_with_the_highest_file_number_is_released_first(kills):
    """So the numbers in `/proc/<pid>/fd` of a real camera process show the order, with no kill."""
    streaming, _ = split(kills(PRODUCT))
    assert all(row["highest"]["video"] > row["highest"]["meta"] for row in streaming)
    rows = [row for variant in (PRODUCT, NO_NUMBER, META_LAST) for row in kills(variant)]
    for row in rows:
        assert row["released"] == sorted(row["highest"], key=row["highest"].get, reverse=True), row

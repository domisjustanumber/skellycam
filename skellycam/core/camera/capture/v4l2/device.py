"""The seam between the V4L2 source and the system: `V4L2System` (specs/unix-capture.md 6.2).

Each method is one call of the standard library. The modules of Linux (`fcntl`, `mmap`, `select.poll`) load inside the
methods, so that this module imports on each system (4.1). A test gives a fake with the same methods.
"""

import os
import platform
from pathlib import Path

from skellycam.core.camera.capture.v4l2 import abi

# the event bits of `poll` on Linux; `select.POLLIN` and the others do not exist on each system
POLLIN, POLLPRI, POLLERR, POLLHUP, POLLNVAL = 0x1, 0x2, 0x8, 0x10, 0x20
# A-12, A-24: the flags of each open of a node. The numbers are those of Linux for a system that has no such flag.
OPEN_FLAGS = os.O_RDWR | getattr(os, "O_NONBLOCK", 0o4000) | getattr(os, "O_CLOEXEC", 0o2000000)


def ioctl(system, handle: int, request: int, struct) -> None:
    """One ioctl through the seam. `fcntl.ioctl` does not retry `EINTR`: an `InterruptedError` is tried again at once
    (A-13) [K11]."""
    while True:
        try:
            return system.ioctl(handle, request, struct)
        except InterruptedError:
            continue


class V4L2System:
    """The real system. Paths of devices are under `dev_root`, paths of sysfs under `sys_root`."""

    def __init__(self, dev_root: str = "/dev", sys_root: str = "/sys"):
        self.dev_root, self.sys_root = dev_root, sys_root
        self._pollers: dict = {}

    def open(self, path: str, flags: int) -> int:
        return os.open(path, flags)

    def ioctl(self, handle: int, request: int, struct) -> None:
        """One ioctl; it changes `struct` in place and raises `OSError`."""
        import fcntl

        fcntl.ioctl(handle, request, struct, True)

    def mmap(self, handle: int, length: int, offset: int):
        import mmap

        return mmap.mmap(handle, length, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE, offset=offset)

    def poll(self, handles: tuple, timeout_ms: int) -> list[tuple[int, int]]:
        """(handle, events) of each handle of `handles` that has an event, after at most `timeout_ms`."""
        import select

        poller = self._pollers.get(handles)
        if poller is None:
            self._pollers.clear()  # the handles of an earlier open
            poller = self._pollers[handles] = select.poll()
            for handle in handles:
                poller.register(handle, select.POLLIN | select.POLLPRI)
        return poller.poll(timeout_ms)

    def close(self, handle: int) -> None:
        self._pollers.clear()
        os.close(handle)

    def listdir(self, path: str) -> list[str]:
        return os.listdir(path)

    def read_text(self, path: str) -> str | None:
        """The text of a small file with no space at its ends, or None when it cannot be read."""
        try:
            return Path(path).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return None

    def inode(self, path: str) -> int | None:
        """The inode number of a sysfs folder: the kernel gives each new folder another one (4.3.1 step 9)."""
        try:
            return os.stat(path).st_ino
        except OSError:
            return None

    def read_bytes(self, path: str) -> bytes | None:
        try:
            return Path(path).read_bytes()
        except OSError:
            return None

    def exists(self, path: str) -> bool:
        return os.path.exists(path)

    def realpath(self, path: str) -> str:
        return os.path.realpath(path)

    def abi(self) -> abi.AbiDescription:
        return abi.host()

    def getgroups(self) -> list[int]:
        return os.getgroups()

    def geteuid(self) -> int:
        return os.geteuid()

    def video_group_id(self) -> int | None:
        import grp

        try:
            return grp.getgrnam("video").gr_gid
        except KeyError:
            return None

    def kernel_release(self) -> str:
        return platform.release()

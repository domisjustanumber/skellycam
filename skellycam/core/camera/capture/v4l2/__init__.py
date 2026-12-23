"""The V4L2 source of Linux (specs/unix-capture.md 4.3). It runs only on Linux. No module of this package imports
`fcntl`, `mmap` or `select.poll` at module level, so that its fake tests run on each system (4.1)."""

import os

LINUX_SETTING = "SKELLYCAM_LINUX_CAPTURE"
LINUX_SOURCES = ("opencv", "v4l2")


def linux_capture_source() -> str:
    """The capture source of Linux in the first build (4.9) [5F7E 2]: the setting `SKELLYCAM_LINUX_CAPTURE`, `opencv`
    (the default) or `v4l2`. The main process (the detection) and each camera process read it."""
    value = os.environ.get(LINUX_SETTING) or "opencv"
    if value not in LINUX_SOURCES:
        raise ValueError(f"{LINUX_SETTING} must be one of {', '.join(LINUX_SOURCES)}, not {value!r}")
    return value

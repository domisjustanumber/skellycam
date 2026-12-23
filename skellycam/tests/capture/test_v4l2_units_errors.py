"""The pure parts of T-UNX-12 and T-UNX-21: the errno table of specs/unix-capture.md 4.3.6 (`v4l2/errors.py`) and the
exposure unit map of A-18 (`capture/exposure_units.py`). Each system.
"""

import errno

import pytest

from skellycam.core.camera.capture import exposure_units
from skellycam.core.camera.capture.v4l2 import errors


@pytest.mark.parametrize("value, native", [(-12, 2), (-11, 5), (-10, 10), (-9, 20), (-8, 39), (-7, 78), (-6, 156),
                                           (-5, 313)])
def test_t_unx_21_the_exposure_map_of_a_18(value, native):
    assert exposure_units.to_native(value, 1, 5000, 1) == native
    assert exposure_units.from_native(native) == value


def test_t_unx_21_the_clamp_the_step_and_the_range():
    assert exposure_units.to_native(-12, 3, 2047, 1) == 3  # the minimum of 3 of one model
    assert exposure_units.to_native(2, 3, 2047, 1) == 2047
    assert exposure_units.to_native(-7, 2, 5000, 10) == 82  # 78 on the grid 2, 12, 22, ...: the nearest step
    assert exposure_units.to_native(-5, 1, 5000, 0) == 313  # a step of 0: not known
    assert exposure_units.log2_range(3, 2047) == (-12, -2, 1) and exposure_units.log2_range(1, 5000) == (-13, -1, 1)
    assert exposure_units.from_native(0) is None and exposure_units.log2_range(0, 0) is None


@pytest.mark.parametrize("number, call, code, stage, reason", [
    (errno.EACCES, "open", "no-access", "open", "no access to the video device"),
    (errno.ENOENT, "open", "not-found", "open", "camera not found"),
    (errno.ENODEV, "open", "not-found", "open", "camera not found"),
    (errno.ENXIO, "open", "not-found", "open", "camera not found"),
    (errno.EBUSY, "reqbufs", "camera-in-use", "open", "in use by another program"),
    (errno.EBUSY, "s-fmt", "camera-in-use", "set mode", "in use by another program"),
    (errno.EBUSY, "s-parm", "camera-in-use", "set mode", "in use by another program"),
    (errno.EBUSY, "streamon", "camera-in-use", "start stream", "in use by another program"),
    (errno.EBUSY, "s-priority", "camera-in-use", "open", "in use by another program"),
    (errno.ENOTTY, "s-priority", "open-failed", "open", "s-priority: ENOTTY"),
    (errno.EIO, "streamon", "usb-bandwidth", "start stream", "USB bandwidth refused, or a device error (errno EIO)"),
    (errno.ENOSPC, "streamon", "usb-bandwidth", "start stream",
     "USB bandwidth refused, or a device error (errno ENOSPC)"),
    (errno.ENOMEM, "streamon", "usb-bandwidth", "start stream",
     "USB bandwidth refused, or a device error (errno ENOMEM)"),
    (errno.EFBIG, "streamon", "usb-bandwidth", "start stream",
     "USB bandwidth refused, or a device error (errno EFBIG)"),
    (errno.EINVAL, "streamon", "open-failed", "start stream", "streamon: EINVAL"),
    (errno.EINVAL, "s-fmt", "no-mode", "set mode", "the camera refused 1280x720 MJPG at 30 fps"),
    (errno.EINVAL, "s-parm", "no-mode", "set mode", "the camera refused 1280x720 MJPG at 30 fps"),
    (errno.EACCES, "s-ext-ctrls", "control-failed", "set controls", "gain: EACCES"),
    (errno.EINVAL, "s-ext-ctrls", "control-failed", "set controls", "gain: EINVAL"),
    (errno.ERANGE, "s-ext-ctrls", "control-failed", "set controls", "gain: ERANGE"),
    (errno.ENODEV, "dqbuf", "device-removed", "streaming", "device removed"),
    (errno.ENODEV, "qbuf", "device-removed", "streaming", "device removed"),
    (errno.ENODEV, "poll", "device-removed", "streaming", "device removed"),
    (errno.ENODEV, "streamoff", "device-removed", "streaming", "device removed"),
    (errno.EPIPE, "querycap", "open-failed", "open", "querycap: EPIPE"),
    (errno.EPIPE, "dqbuf", "stream-error", "streaming", "dqbuf: EPIPE"),
])
def test_t_unx_12_the_errno_table(number, call, code, stage, reason):
    failure = errors.failure(OSError(number, "x"), call, what="1280x720 MJPG at 30 fps" if "fmt" in call or "parm" in call
                             else "gain")
    assert (failure.code, failure.stage, failure.reason) == (code, stage, reason)
    assert (failure.native_code, failure.call, failure.hung) == (number, call, False)


def test_t_unx_12_a_stage_of_the_caller_and_the_errno_name():
    assert errors.failure(OSError(errno.EPIPE, "x"), "streamoff", stage="close").stage == "close"
    assert errors.errno_name(errno.ENOSPC) == "ENOSPC" and errors.errno_name(99999) == "errno 99999"

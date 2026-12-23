"""An errno of a V4L2 call to a failure with its code, stage and reason (specs/unix-capture.md 4.3.6). Pure."""

import errno

from skellycam.core.camera.capture.source import CaptureFailure

IN_USE_REASON = "in use by another program"
REMOVED_REASON = "device removed"
# the stage of each call name of 4.6.3 when the caller gives none
STAGES = {"open": "open", "querycap": "open", "reqbufs": "open", "querybuf": "open", "mmap": "open",
          "s-priority": "open",
          "s-fmt": "set mode", "g-fmt": "set mode", "s-parm": "set mode", "g-parm": "set mode",
          "streamon": "start stream", "s-ext-ctrls": "set controls", "g-ext-ctrls": "set controls",
          "query-ext-ctrl": "set controls", "dqbuf": "streaming", "qbuf": "streaming", "poll": "streaming",
          "streamoff": "streaming", "close": "close"}
BANDWIDTH = (errno.EIO, errno.ENOSPC, errno.ENOMEM, errno.EFBIG)


def errno_name(number: int | None) -> str:
    return errno.errorcode.get(number, f"errno {number}")


def failure(error: OSError, call: str, stage: str | None = None, what: str = "") -> CaptureFailure:
    """The failure of table 4.3.6 for `error` of the call `call` (a name of 4.6.3). `what`: the mode of a mode call,
    or the control of a control call. It carries `native_code` (the errno) and `call`."""
    number, name = error.errno, errno_name(error.errno)
    stage = stage or STAGES.get(call, "open")
    code, reason = None, f"{call}: {name}"  # any other: the default code of the stage
    if call == "open" and number == errno.EACCES:
        code, reason = "no-access", "no access to the video device"
    elif call == "open" and number in (errno.ENOENT, errno.ENODEV, errno.ENXIO):
        code, reason = "not-found", "camera not found"
    elif number == errno.EBUSY and call in ("reqbufs", "s-fmt", "s-parm", "streamon", "s-priority"):
        code, reason = "camera-in-use", IN_USE_REASON
    elif call == "streamon" and number in BANDWIDTH:
        code, reason = "usb-bandwidth", f"USB bandwidth refused, or a device error (errno {name})"
    elif call in ("s-fmt", "s-parm") and number == errno.EINVAL:
        code, reason = "no-mode", f"the camera refused {what}"
    elif call == "s-ext-ctrls" and number in (errno.EACCES, errno.EINVAL, errno.ERANGE):
        code, reason = "control-failed", f"{what}: {name}"
    elif number == errno.ENODEV and call in ("dqbuf", "qbuf", "poll", "streamoff"):
        code, reason, stage = "device-removed", REMOVED_REASON, "streaming"
    made = CaptureFailure(stage, reason, code=code)
    made.native_code, made.call = number, call
    return made

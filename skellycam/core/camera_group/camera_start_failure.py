"""Explain a failed camera start: what was requested, what happened, why, and what to try (port from sfn26).

The explanation is composed once, after the failure, from facts available then: the requested settings, the
failure object of each camera (specs/windows-capture.md section 12), a fresh camera detection (each camera's USB
connection, and requested cameras that are no longer detected) and, on Windows, the USB devices the system
reported surprise-removed during the start (Kernel-PnP event 1010, "surprise removed as it is reported as missing
on the bus"). It is given only where it adds a cause to the reasons of section 12: a camera with a text for its code,
a USB reset, a camera that sends no frames, or a camera that does not open. Other reasons (a rate check, no such mode)
already say what to do.
"""
import logging
import platform
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

NO_FRAMES_STAGES = {"start stream", "first frame", "warm-up"}
CANNOT_OPEN_STAGES = {"open"}
# "Why" and "What to try" of a code, in their order (camera-requests.md 1.5): such a text follows the code of a camera, not
# its stage. `first-frame-timeout` only on Linux: there a camera that another program uses fails before its first image.
CODE_TEXTS = {
    "usb-bandwidth": (
        "The USB connection has no room for {named}. All cameras on one USB port of the computer share what that port can "
        "carry, also through a hub.",
        "Plug {it} into another USB port of the computer, not into the same hub. Or use fewer cameras on that port. A "
        "lower resolution or frame rate can also help."),
    "no-access": (
        "Your user has no permission to use {named}.",
        'Add your user to the group "video". Then log out and log in again.'),
    "first-frame-timeout": (
        "{Named} opened but sent no image.",
        "Unplug {it} and plug it in again. If that does not help, try another cable or USB port."),
}


def usb_disconnects_since(start: datetime) -> int | None:
    """USB devices Windows reported surprise-removed since `start`; None where this is not available."""
    if platform.system() != "Windows":
        return None
    since = start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    query = f"*[System[(EventID=1010) and TimeCreated[@SystemTime>='{since}']]]"
    try:
        result = subprocess.run(["wevtutil", "qe", "Microsoft-Windows-Kernel-PnP/Device Management",
                                 f"/q:{query}", "/f:xml"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.count("<Event ") if result.returncode == 0 else None


def explain_start_failure(failures: dict, configs: dict, detected: list | None,
                          usb_disconnects: int | None, links: dict | None = None) -> str | None:
    """`failures`: camera ID to the failure object of section 12. `detected`: the devices that a list after the
    failure finds (None if it failed). `links`: camera ID to the USB link of the detection before the start; by
    default the links of `detected`. None when no explanation adds a cause."""
    present = {camera.camera_id for camera in detected or []}
    connections = links if links is not None else {camera.camera_id: camera.usb_link for camera in detected or []}
    requested_ids = [camera_id for camera_id, config in configs.items() if config.use_this_camera]
    requested = []
    for camera_id in requested_ids:
        config = configs[camera_id]
        rate = f"{config.framerate:g} fps" if config.framerate > 0 else "the camera's default frame rate"
        link = connections.get(camera_id, "unknown")
        connection = "USB link unknown" if link == "unknown" else link
        requested.append(f"{camera_id} ({connection}): {config.capture_fourcc} "
                         f"{config.resolution.width}×{config.resolution.height} at {rate}")
    # Camera IDs come from detection; when none of them match, they are not detection IDs (or every
    # camera vanished, which an empty detection shows).
    compare = detected is not None and (not detected or any(camera_id in present for camera_id in requested_ids))
    missing = [camera_id for camera_id in requested_ids if compare and camera_id not in present]
    by_code = {code: failed for code in CODE_TEXTS if code != "first-frame-timeout" or platform.system() == "Linux"
               if (failed := [camera_id for camera_id, failure in failures.items() if failure.get("code") == code])}
    stages = {failure["stage"] for failure in failures.values() if failure.get("code") not in by_code}

    happened = [f"Camera {failure['camera_id']} failed during {failure['stage']}: {failure['reason']}".rstrip(". ")
                + "." for failure in failures.values()]
    if usb_disconnects:
        happened.append(f"Windows reported {usb_disconnects} USB device disconnection(s) during the start.")
    if missing:
        happened.append(f"Not detected after the failure: {', '.join(missing)}.")

    whys, advice = [], []
    for code, failed in by_code.items():
        why, what_to_try = CODE_TEXTS[code]
        named = f"camera {failed[0]}" if len(failed) == 1 else f"cameras {', '.join(failed[:-1])} and {failed[-1]}"
        whys.append(why.format(named=named, Named="C" + named[1:]))
        advice.append(what_to_try.format(it="it" if len(failed) == 1 else "each of them"))
    if usb_disconnects or missing:
        whys.append("USB devices disconnecting while cameras start means the USB controller reset. That happens when "
                    "the cameras together request more data than the USB connection can carry. The data each camera "
                    "needs grows with resolution and frame rate, and a USB 2 connection carries far less than USB 3.")
        advice.append("Lower the frame rate or resolution, connect fewer cameras to the same USB controller, or move "
                      "cameras to ports on another USB controller. Detect cameras again before reconnecting.")
    elif stages & NO_FRAMES_STAGES:
        whys.append("A camera that opens but sends no frames is usually in use by another program, or its USB "
                    "connection cannot carry the requested resolution and frame rate.")
        advice.append("Close other programs that use the camera. If none do, lower the frame rate or resolution.")
    elif stages & CANNOT_OPEN_STAGES:
        whys.append("The camera could not be opened. It may be in use by another program, unplugged, or still "
                    "reconnecting.")
        advice.append("Close other programs that use the camera, check its cable, and detect cameras again.")
    if not whys:
        return None
    return "\n".join([
        f"Could not start {len(failures)} of {len(requested)} camera(s) with these settings.",
        "Requested: " + "; ".join(requested) + ".",
        "What happened: " + " ".join(happened),
        "Why: " + " ".join(whys),
        "What to try: " + " ".join(advice),
    ])


def describe_start_failure(failures: dict, configs: dict, started: datetime, detect: Callable[[], list],
                           links: dict | None = None) -> str | None:
    """Gather the post-failure facts and explain. Never raises: the failure objects stay as they are.

    `detect` lists the devices of the caller and must activate no camera: a camera of the group can stream.
    `links` are the USB links of the detection before the start."""
    try:
        detected = detect()
    except Exception as detection_error:
        logger.warning(f"Camera detection after a failed start also failed: {detection_error}")
        detected = None
    try:
        return explain_start_failure(failures, configs, detected, usb_disconnects_since(started), links)
    except Exception as error:
        logger.warning(f"No explanation of the failed start: {type(error).__name__} - {error}")
        return None

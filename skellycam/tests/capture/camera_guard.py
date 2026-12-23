"""The guard of the Linux hardware tests: the app opens only the cameras that a run chose.

`guard` puts `OnlyTheSet` before each open of a node, in the detection child and in the camera processes. The cameras of
a run are `{USB port: USB id}`. A camera that is held, or that a person plugs in later, stays closed. Two cameras can have
one serial text, and the Razer Kiyo Pro has none: their `camera_id` comes from the port, so it does not tell them apart.
"""

import errno
import os
from functools import partial
from types import SimpleNamespace

from skellycam.core.camera.capture.v4l2 import detect
from skellycam.core.camera.capture.v4l2.source import V4L2Source

KIYO_PRO = "1532:0e05"  # [37MS 7]: it stays closed, but for one planned open
KIYO_PRO_SETTING = "SKELLYCAM_HARDWARE_OPEN_KIYO_PRO"
MODELS = {"1bcf:2cd1": "OV9281", "1bcf:2d50": "AR0234", "32e4:5234": "AR0234", "046d:085c": "C922", "046d:0843": "C930e"}
EXCLUDED = {KIYO_PRO: "Kiyo Pro", "4c4a:4a55": "generic"}  # [37MS 7, 8]: the hub test never opens them


class Refused(Exception):
    """The run does not start: the cameras or the settings are not as the test needs them. No camera was opened."""


def port_and_id(camera) -> tuple[str, str]:
    """(USB port, USB id) of a camera of a scan or of a node; empty texts for a camera that is no USB device."""
    if camera.usb_dir is None or camera.vendor_id is None or camera.product_id is None:
        return "", ""
    return os.path.basename(camera.usb_dir), f"{camera.vendor_id:04x}:{camera.product_id:04x}"


def held_by_name(cameras, held_names) -> set:
    """The node of each camera whose name in sysfs, or whose model (`OV9281`, `generic`), has a part of `held_names` (small
    letters). `Refused` when a part matches no camera: a hold with a typing error would open the camera."""
    held, unmatched = set(), set(held_names)
    for camera in cameras:
        usb_id = port_and_id(camera)[1]
        names = f"{camera.name}\n{MODELS.get(usb_id) or EXCLUDED.get(usb_id, '')}".lower()
        matched = {part for part in held_names if part in names}
        unmatched -= matched
        if matched:
            held.add(camera.path)
    if unmatched:
        raise Refused(f"no camera has the held name {', '.join(sorted(unmatched))}: check SKELLYCAM_HARDWARE_HOLD")
    return held


def refuse_the_kiyo_pro(named_id: str) -> None:
    """For each test but T-UNX-135: its one open is alone, at 1280x720 and 30 fps [37MS 7]."""
    if named_id:
        raise Refused(f"{KIYO_PRO_SETTING} is set, and only T-UNX-135 opens the Razer Kiyo Pro")


def not_held(system, held_names=(), named_id: str = "") -> dict:
    """{USB port: USB id} of each camera that is plugged in now and that `held_names` does not hold, without the Kiyo Pro.
    When `named_id` is the USB id of the Kiyo Pro: that camera only. It reads sysfs and opens no node. Raises `Refused`."""
    if named_id not in ("", KIYO_PRO):
        raise Refused(f"{KIYO_PRO_SETTING} holds {named_id!r}, not {KIYO_PRO}")
    cameras = detect.scan(system, probe=False).cameras
    held = held_by_name(cameras, held_names)
    chosen = dict(port_and_id(camera) for camera in cameras
                  if port_and_id(camera)[0] and camera.path not in held and (port_and_id(camera)[1] == KIYO_PRO) == bool(named_id))
    if named_id and len(chosen) != 1:
        raise Refused(f"1 Razer Kiyo Pro that is not held is needed, and {len(chosen)} are plugged in")
    return chosen


def to_hold(system, allowed: dict) -> frozenset:
    """The `camera_id` of each camera that is plugged in now and is not in `allowed`. It opens no node."""
    return frozenset(camera.camera_id for camera in detect.scan(system, probe=False).cameras
                     if allowed.get(port_and_id(camera)[0]) != port_and_id(camera)[1])


class OnlyTheSet:
    """The seam `V4L2System` with a check at each open of a node: only a camera of `allowed` ({USB port: USB id}) passes.
    Each other node gives `EACCES`, and its driver gets no call. The check reads sysfs just before the open."""

    def __init__(self, system, allowed: dict):
        self._system, self._allowed = system, dict(allowed)

    def __getattr__(self, name):
        return getattr(self._system, name)

    def open(self, path, flags):
        port, usb_id = port_and_id(SimpleNamespace(**detect._sysfs_node(self._system, os.path.basename(path))))
        if not port or self._allowed.get(port) != usb_id:
            raise PermissionError(errno.EACCES, "this test run does not open this camera")
        return self._system.open(path, flags)


def guarded_system(make, allowed):
    """For the detection child."""
    return OnlyTheSet(make(), allowed)


def guarded_source(make, allowed, config):
    """The `source_factory` of the camera processes: the source of the product, with the check at its open."""
    return V4L2Source(system=OnlyTheSet(make(), allowed))


def guard(monkeypatch, app, system, allowed: dict, make=detect.real_system) -> None:
    """Each detection of this process scans sysfs again and holds each camera that is not in `allowed`. Its child, and
    each camera process, also open through `OnlyTheSet`, so a camera that comes after that scan stays closed too.

    What remains: the time between the sysfs read of `OnlyTheSet.open` and the open, some microseconds. In that time a
    camera of the run must go and another camera must get the same node number."""
    allowed, real = dict(allowed), detect.detect_v4l2_cameras

    def only_the_set(**options):
        return real(**{**options, "hold": frozenset(options.get("hold", ())) | to_hold(system, allowed),
                       "factory": partial(guarded_system, make, allowed)})
    monkeypatch.setattr(detect, "detect_v4l2_cameras", only_the_set)
    app.manager.source_factory = partial(guarded_source, make, allowed)

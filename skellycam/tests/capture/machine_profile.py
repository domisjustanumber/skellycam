"""The cameras of one machine for `fast_run.py` and `corrupt_cause_run.py`, and where each one is (specs/windows-capture.md 16.9).

The profile of the laptop of the user under Linux is `LAPTOP_LINUX`. For another machine or system, `SKELLYCAM_HARDWARE_CAMERAS` gives a
JSON file outside the repository: a name of the machine, and one object for each camera with the fields of `Place`. It can have any number
of cameras. The name goes into the results, so it is not the host name.

    {"machine": "laptop", "cameras": [{"label": "OV9281", "usb_id": "1bcf:2cd1", "port": "1-1", "speed": 480, "large": [1280, 720]}, ...]}
"""

import hashlib
import json
import os
import platform
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from skellycam.tests.capture.run_platform import EXCLUDED, Refused

SETTING = "SKELLYCAM_HARDWARE_CAMERAS"
HD, FULL = (1280, 720), (1920, 1080)
LEAST_FPS = 30.0


@dataclass(frozen=True)
class Place:
    label: str  # it is also in the names of files and in the lines of the log
    usb_id: str
    port: str  # as `port_and_id` of `run_platform.py` gives it
    speed: int  # of its USB link, in Mbit/s
    product: str | None = None  # the name that the camera gives. It tells two cameras with one USB id apart
    large: tuple = FULL  # its size in the steps at 1080p
    second_app_fps: float | int | None = None  # its rate in the second app of step 5. None: it is in the first app
    auto_exposure: bool = False
    lacks: tuple = ()  # the modes of the steps that it does not have, for example "1280x720@120". It is then not in these steps

    @property
    def usb3(self) -> bool:
        return self.speed >= 5000


# The Global Shutter is almost black with a short manual exposure. The order gives `LEAVE_OUT` of `fast_run.py`
LAPTOP = "laptop"
LAPTOP_LINUX = (
    Place("Global-Shutter", "32e4:5234", "2-3", 5000, second_app_fps=200.0, auto_exposure=True),
    Place("main-AR0234", "1bcf:2d50", "2-2", 5000, "DCXIN Camera"),
    Place("second-AR0234", "1bcf:2d50", "2-4", 5000, "DECXIN Camera"),
    Place("OV9281", "1bcf:2cd1", "1-1", 480, large=HD))


def places_of(entries: list) -> tuple[Place, ...]:
    """The cameras of a profile file. Raises `Refused`."""
    try:
        places = tuple(Place(**{**entry, "large": tuple(entry.get("large", FULL)), "lacks": tuple(entry.get("lacks", ()))}) for entry in entries)
    except Exception as error:  # noqa: BLE001 - a wrong type gives an error of beartype
        raise Refused(f"the camera profile has a wrong field: {type(error).__name__}: {error}") from None
    for place in places:
        for text, wrong in (
                ("a label with other characters than letters, digits and `-`", not re.fullmatch(r"[A-Za-z0-9-]+", place.label)),
                (f"the USB id {place.usb_id!r}", not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", place.usb_id)),
                (f"the {EXCLUDED.get(place.usb_id)}, which this suite never opens", place.usb_id in EXCLUDED),
                (f"the size {place.large}: only {HD} and {FULL} are tested", place.large not in (HD, FULL)),
                (f"in `lacks` the mode {place.lacks}: write for example 1280x720@120",
                 not all(re.fullmatch(r"\d+x\d+@\d+", str(mode)) for mode in place.lacks)),
                (f"{place.second_app_fps} fps", place.second_app_fps is not None and place.second_app_fps < LEAST_FPS)):
            if wrong:
                raise Refused(f"the camera profile has {text} ({place.label})")
    if not places or len({place.label for place in places}) < len(places) or len({place.port for place in places}) < len(places):
        raise Refused("the camera profile needs at least one camera, and each needs its own label and its own port")
    if len({place.second_app_fps for place in places} - {None}) > 1:
        raise Refused("the camera profile has more than one rate for the second app, and one app has one rate")
    return places


def read_profile(path: Path) -> tuple[str, tuple[Place, ...]]:
    """(the name of the machine, its cameras) of a profile file. Raises `Refused`."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Refused(f"the camera profile cannot be read: {type(error).__name__}") from None
    machine, entries = (data.get("machine"), data.get("cameras")) if isinstance(data, dict) else (None, None)
    if not isinstance(machine, str) or not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
        raise Refused("the camera profile needs `machine`, and `cameras` with one object for each camera")
    if not re.fullmatch(r"[A-Za-z0-9-]+", machine) or machine.lower() == platform.node().lower():
        raise Refused("the camera profile needs in `machine` a name of letters, digits and `-` that is not the host name, for example `laptop`")
    return machine, places_of(entries)


def cameras_of_this_machine(environ=os.environ) -> tuple[Place, ...]:
    path = environ.get(SETTING)
    return read_profile(Path(path))[1] if path else LAPTOP_LINUX


def hash_of(places) -> str:
    return hashlib.sha256(json.dumps([asdict(place) for place in places], sort_keys=True).encode()).hexdigest()[:12]

"""The restore that a session of `fast_session.py` makes before its first step (specs/windows-capture.md 16.9).

The product writes the values that each control had before to one file for each camera, and removes the file when the close set them back
(specs/unix-capture.md 4.7.1). So a file that is there at the start of a session is from a run that died: its process was ended by force,
the user logged off, or the computer lost its power. The files of this suite are in one folder of the machine (`machine_store`), not in the
folder of the results: after a new checkout the session takes another folder, and it must see them too.

`RestoreRun` opens each camera with such a file alone, and closes it: the product then sets the values of the file back. A camera that cannot
open is reported in the line `restored`, and no step opens it until a later start sets its controls back (`cameras_not_back`). A camera that
hangs, or whose restore fails, stops the session as in each other run: a person must look at it.

The product uses a record only for a control that still holds the value of the dead run. When the camera holds another value, for example after
a replug, the product drops the record and sets nothing. The line `restored` names such a camera in `dropped`, not in `cameras`.
"""

import json
import time
from pathlib import Path

from skellycam.core.camera.capture import restore_store
from skellycam.core.camera.capture.failure_codes import CUT_CODES, WEDGE_CODES
from skellycam.tests.capture.capture_hardware import first_read_ran
from skellycam.tests.capture.hub_run import EndedByPerson, HubRun, least_mode

STORE, PART = "hardware_suite_restore", "restore"


def machine_store() -> Path:
    """Beside the folder of the app. The files of the app can be of cameras that this suite never opens."""
    return restore_store.default_folder().with_name(STORE)


def files_left(store: Path) -> list[Path]:
    return sorted(Path(store).glob("*.json"))


def cameras_not_back(results: Path, store: Path) -> set[str]:
    """The labels of the last line `restored` whose file is still there."""
    from skellycam.tests.capture.fast_run import both_files
    from skellycam.tests.capture.night_run import entries_of

    last = next((entry for entry in reversed(entries_of(both_files(results)[0])) if entry.get("kind") == "restored"), {})
    return {label for label, names in last.get("not_back", {}).items() if any((Path(store) / name).exists() for name in names)}


def _usb_id(path: Path) -> str | None:
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        return f"{entry['vendor_id']:04x}:{entry['product_id']:04x}"
    except (OSError, ValueError, KeyError, TypeError):
        return None


class RestoreRun(HubRun):
    def __init__(self, *arguments, store, **options):
        super().__init__(*arguments, **{**dict(rounds=1), **options})
        self.store, self.dead, self.why = Path(store), {}, {}  # `dead`: {label: the record of its file}
        self.every, self.dropped = list(self.cameras), []

    def _base_mode(self, modes) -> tuple | None:
        """Each mode does: this is no measurement."""
        return least_mode(modes) or next(((mode["width"], mode["height"], max(mode["framerates"])) for mode in modes if mode["framerates"]), None)

    def _no_mode(self, camera, info) -> None:
        self.why[camera.label] = "the detection gave no mode"
        self.cameras.remove(camera)
        del self.by_label[camera.label]

    def _check(self, labels) -> None:
        for label in labels:
            code = self._code(label)
            if self._state(label) == "failed" and code not in (None, "previous-process-alive", *WEDGE_CODES, *CUT_CODES):
                self.why[label] = code
            else:
                super()._check([label])

    def _steps(self):
        return self._one_camera

    def _one_camera(self, part, number) -> None:
        label = list(self.dead)[number - 1]
        self._request("set the controls back", [label])  # the close sets them back, and it stops the run when that fails
        if label not in self.why and not self._takes(label, self.dead[label].get("before", {})):
            self.dropped.append(label)

    def _takes(self, label, before: dict) -> bool:
        """If the source sets each control of the record back at its close: its own values of before are then those of the record."""
        end = time.monotonic() + 5.0
        while not first_read_ran(data := self._diagnostics(label)) and time.monotonic() < end:
            time.sleep(0.02)
        return bool(before) and all(data.get(f"{name}_before_auto") == auto and (auto or data.get(f"{name}_before") == value)
                                    for name, (_, auto, value) in before.items())

    def run(self) -> None:
        rows, names = self.app.manager.detected_cameras, {}
        for camera in self.every:
            row = rows.get(camera.camera_id)
            ident = restore_store.identity(row, self.store) if row is not None else None
            if ident is None:
                continue
            path = restore_store.entry_path(self.store, ident["key"])
            names[camera.label], there = path.name, path.exists()
            # as the product does before an open: it removes a file with a record that it cannot use
            usable = restore_store.read_entries(self.store, [camera.camera_id], rows, {camera.camera_id: ident})
            if there and not path.exists():
                self.dropped.append(camera.label)
            if usable and camera.label in self.by_label:
                self.dead[camera.label] = usable[camera.camera_id]
        self.rounds = len(self.dead)
        try:
            super().run()
        except KeyboardInterrupt:
            self._close_after_a_signal()
            raise EndedByPerson("a person ended the restore") from None
        left = {path.name: path for path in files_left(self.store)}
        not_back = {label: [name] for label, name in names.items() if name in left}
        back = [label for label in self.dead if label not in not_back and label not in self.dropped]
        others = [path for name, path in left.items() if name not in names.values()]
        for path in others:  # of a camera at another place: it can be each camera of this model
            for camera in self.every:
                if camera.usb_id == _usb_id(path) and camera.label not in back:
                    not_back.setdefault(camera.label, []).append(path.name)
        self.files.record(part=self.part, kind="restored", cameras=back, dropped=self.dropped, not_back=not_back, why=self.why, others=len(others))

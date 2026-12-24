"""The memory of equal cameras (specs/unix-capture.md A-2) [4T9Q].

An identity text that two cameras had at the same time does not tell them apart, also when only one of them is plugged in.
This memory keeps the SHA-256 of each such text: one empty file for each, whose name is the hash. A file is made one time
and never changed, so two servers can use one folder. The main process of the server is the only user. No report, no log
and no answer holds a hash.
"""

import logging
import os
import re
from pathlib import Path

logger = logging.getLogger(__name__)

FOLDER_NAME = "camera_identity"
HASH = re.compile(r"[0-9a-f]{64}")


def default_folder() -> Path:
    """The folder of the server of the app, in its data folder."""
    from skellycam.system.default_paths import get_default_skellycam_base_folder_path
    return Path(get_default_skellycam_base_folder_path()) / FOLDER_NAME


class IdentityMemory:
    """`folder` None (certify, the tests, a host with its own manager): the memory lasts as long as this object."""

    def __init__(self, folder: Path | None = None):
        self.folder = Path(folder) if folder is not None else None
        self._known: set[str] = set()
        self._warned = False

    def shared(self) -> frozenset:
        """The hashes that this server or an earlier one added. It reads the folder each time: another server can add."""
        if self.folder is not None:
            try:
                self._known |= {name for name in os.listdir(self.folder) if HASH.fullmatch(name)}
            except FileNotFoundError:
                pass  # nothing was added yet
            except OSError as error:
                self._warn("read", error)
        return frozenset(self._known)

    def add(self, hashes) -> None:
        new = {name for name in hashes if HASH.fullmatch(name)} - self._known
        self._known |= new
        if self.folder is None or not new:
            return
        try:
            self.folder.parent.mkdir(parents=True, exist_ok=True)
            self.folder.mkdir(mode=0o700, exist_ok=True)
            for name in sorted(new):
                os.close(os.open(self.folder / name, os.O_WRONLY | os.O_CREAT, 0o600))
        except OSError as error:
            self._warn("written", error)

    def _warn(self, what: str, error: OSError) -> None:
        """One time for each server."""
        if not self._warned:
            self._warned = True
            logger.warning(f"The list of equal cameras could not be {what} ({type(error).__name__}). After a restart, a "
                           f"camera can get the settings of an equal camera.")

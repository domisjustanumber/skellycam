"""The adapter of skellycam for the suite `certify-reports` of skellyspecs (its implementer-guide.md)."""

import inspect
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from _pytest.fixtures import FixtureFunctionDefinition

ROOT = Path(__file__).resolve().parents[3]
HEADINGS = ("Codes of skellycam", "Notice codes")


def certify_templates():
    return ROOT / "certify-templates.toml"


def certify_reason_codes():
    """The first cell of each row of the two code tables. A code in "<" and ">" is the name of a class, not one code."""
    codes, heading = [], ""
    for line in (ROOT / "skellycam" / "REASON_CODES.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            heading = line[3:].strip()
        elif line.startswith("|") and heading in HEADINGS:
            code = line.strip()[1:-1].split("|")[0].strip().strip("`")
            if code not in ("Code", "") and not set(code) <= set("-:") and not code.startswith("<"):
                codes.append(code)
    return codes


def _replace_the_machine(patch, folder):
    """Apply each autouse fixture of the certify tests, also a new one: the suite runs with no conftest.py of
    skellycam, and without them a run uses the real encoder, the USB tree and the data folder."""
    from skellycam.tests import conftest as package
    from skellycam.tests.certify import conftest as certify
    values = dict(monkeypatch=patch, request=SimpleNamespace(module=SimpleNamespace(__name__=__name__)),
                  tmp_path_factory=SimpleNamespace(mktemp=lambda name: Path(tempfile.mkdtemp(prefix=name, dir=folder))))
    for item in (*vars(package).values(), *vars(certify).values()):
        if isinstance(item, FixtureFunctionDefinition):
            marker, fixture = item._fixture_function_marker, item.__wrapped__
            if marker.autouse and marker.scope == "function":
                assert not inspect.isgeneratorfunction(fixture), f"{item.name}: a call does not run a fixture with a yield"
                fixture(**{name: values[name] for name in inspect.signature(fixture).parameters})


def certify_reports():
    """A quick run of two good fake cameras, and a full run where one camera is too slow on a known USB controller."""
    from skellycam.core.device_detection import usb_connection
    from skellycam.tests.capture.capture_session import capture_app
    from skellycam.tests.certify.test_certify import good, run_with
    reports = []
    for level, cameras in (("quick", [good(), good()]), ("full", [good(rate=25.0), good()])):
        with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
            _replace_the_machine(patch, folder)
            patch.setattr(usb_connection, "usb_place", lambda path: usb_connection.UsbPlace("8086:a36d", 1))
            with capture_app(patch, cameras) as app:
                reports.append(run_with(app, Path(folder), level=level))
    return reports

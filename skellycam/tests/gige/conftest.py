"""Fixtures of the GigE tests (specs/gige-capture.md, section 9).

The tests that need viva-genicam skip when it is not installed. Each fake bridge answers on a
port of 127.0.0.1 that the system chooses.
"""

from collections.abc import Iterator

import pytest

from skellycam.tests.gige.fake_bridge import FakeBridge


@pytest.fixture
def vg():
    return pytest.importorskip("viva_genicam")


@pytest.fixture
def fake() -> Iterator[FakeBridge]:
    with FakeBridge(device_offset_ns=7_000_000_000) as bridge:
        yield bridge


@pytest.fixture
def broker(vg, monkeypatch):
    from skellycam.core.camera.capture.gige.broker import CAMERAS_ENV, ENV, GigeBroker

    for name in (ENV, CAMERAS_ENV):
        monkeypatch.delenv(name, raising=False)
    gige_broker = GigeBroker()
    gige_broker.start()
    try:
        yield gige_broker
    finally:
        gige_broker.stop()


@pytest.fixture
def sources(vg, fake, broker):
    """The two sources of the fake, given to the broker."""
    from skellycam.core.camera.capture.gige.broker import probe_device

    info = vg.discover_ip("127.0.0.1", timeout_ms=1000, port=fake.port)
    assert info is not None
    return probe_device(broker, info)

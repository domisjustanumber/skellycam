"""GigE discovery for the camera list (specs/gige-capture.md 4.1 and 4.2).

Discovery is off by default [U 7]. `SKELLYCAM_GIGE_DISCOVERY` turns on the broadcast discovery, and
`SKELLYCAM_GIGE_ADDRESSES` ("ip[:port],ip[:port]") gives the typed addresses. The HTTP endpoints of the camera router
change both while the server runs [A]. Each detection asks each typed address with a unicast discovery.

The broker of the server process starts at the first device that a detection finds (3.1 item 1).
"""
import logging
import os
import threading

from skellycam.core.camera.capture.gige.broker import (
    BACKEND,
    GigeBroker,
    GigeSourceInfo,
    broker_env_present,
    probe_device,
)
from skellycam.core.camera.capture.modes import CaptureMode

logger = logging.getLogger(__name__)

DISCOVERY_ENV = "SKELLYCAM_GIGE_DISCOVERY"
ADDRESSES_ENV = "SKELLYCAM_GIGE_ADDRESSES"
GVCP_PORT = 3956
DISCOVERY_TIMEOUT_MS = 500
INDEX_BASE = 1000  # a GigE camera has no OpenCV index; this keeps its index apart from the USB cameras [A]
BACKEND_NAME = "GigE Vision"

_lock = threading.Lock()
_broker: GigeBroker | None = None
_state: dict = {}  # "discovery": bool, "addresses": list of (ip, port), "library": bool | None


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"1", "true", "yes", "on"}


def parse_address(text: str) -> tuple[str, int]:
    """"ip" or "ip:port". The port is the GVCP port of the device; 3956 when not given."""
    text = text.strip()
    if not text:
        raise ValueError("an empty address")
    host, _, port = text.partition(":")
    parts = host.split(".")
    if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
        raise ValueError(f"not an IPv4 address: {host}")
    number = int(port) if port else GVCP_PORT
    if not 0 < number < 65536:
        raise ValueError(f"not a port: {port}")
    return host, number


def _load() -> None:
    """The settings of the environment, read one time."""
    if _state:
        return
    addresses = []
    for part in os.environ.get(ADDRESSES_ENV, "").split(","):
        if not part.strip():
            continue
        try:
            addresses.append(parse_address(part))
        except ValueError as error:
            logger.warning(f"{ADDRESSES_ENV}: {error}")
    _state.update(discovery=_truthy(os.environ.get(DISCOVERY_ENV)), addresses=addresses, library=None)


def settings() -> dict:
    """The discovery settings: on or off, the typed addresses, and whether the library is available."""
    with _lock:
        _load()
        return {"discovery": _state["discovery"],
                "addresses": [f"{ip}:{port}" for ip, port in _state["addresses"]],
                "library_available": _state["library"]}


def set_discovery(on: bool) -> None:
    with _lock:
        _load()
        _state["discovery"] = bool(on)


def add_address(text: str) -> str:
    """4.1 item 2. Answers the address as kept."""
    address = parse_address(text)
    with _lock:
        _load()
        if address not in _state["addresses"]:
            _state["addresses"].append(address)
    return f"{address[0]}:{address[1]}"


def remove_address(text: str) -> None:
    address = parse_address(text)
    with _lock:
        _load()
        if address in _state["addresses"]:
            _state["addresses"].remove(address)


def reset() -> None:
    """For tests: forget the settings and stop the broker."""
    global _broker
    with _lock:
        _state.clear()
        broker, _broker = _broker, None
    if broker is not None:
        broker.stop()


def gige_broker() -> GigeBroker:
    """The broker of this server process. It starts at the first call (3.1 item 1)."""
    global _broker
    with _lock:
        if _broker is None:
            _broker = GigeBroker()
            _broker.start()
        return _broker


def _modes(source: GigeSourceInfo) -> list[CaptureMode]:
    """4.3: one `CaptureMode` for each size, with its rates."""
    sizes: dict[tuple[int, int], list[float]] = {}
    for mode in source.modes:
        rates = sizes.setdefault((mode.width, mode.height), [])
        if mode.fps not in rates:
            rates.append(mode.fps)
    return [CaptureMode(width=w, height=h, framerates=sorted(r)) for (w, h), r in sizes.items()]


def camera_rows(sources: list[GigeSourceInfo], start: int = 0) -> list:
    """4.2: one `CameraDeviceInfo` for each source."""
    from skellycam.core.device_detection.detect_cameras_devices import CameraDeviceInfo

    rows = []
    for n, source in enumerate(sources, start):
        rows.append(CameraDeviceInfo(index=INDEX_BASE + n, name=source.name, path=source.path,
                                     backend=BACKEND, backend_name=BACKEND_NAME, id_source="serial",
                                     has_serial=True, supported_modes=_modes(source), modes_read=True,
                                     usb_link="unknown"))
    return rows


def _find_devices(vg, discovery: bool, addresses: list[tuple[str, int]]) -> list:
    found = {}
    if discovery:
        try:
            for info in vg.discover(timeout_ms=DISCOVERY_TIMEOUT_MS):
                found[(info.ip, getattr(info, "control_port", None) or GVCP_PORT)] = info
        except Exception as error:  # a failed broadcast leaves the typed addresses
            logger.warning(f"GigE discovery failed: {error}")
    for ip, port in addresses:
        if (ip, port) in found:
            continue
        try:
            info = vg.discover_ip(ip, timeout_ms=DISCOVERY_TIMEOUT_MS, port=port)
        except Exception as error:
            logger.warning(f"GigE device at {ip}:{port}: {error}")
            continue
        if info is None:
            logger.info(f"No GigE device answered at {ip}:{port}")
            continue
        found[(ip, port)] = info
    return list(found.values())


def detect_gige_cameras() -> list:
    """The GigE cameras of one detection (4.1). Empty when discovery is off and no address is typed."""
    with _lock:
        _load()
        discovery, addresses = _state["discovery"], list(_state["addresses"])
    if not discovery and not addresses:
        return []
    try:
        import viva_genicam as vg
    except ImportError:
        with _lock:
            first = _state["library"] is not False
            _state["library"] = False
        if first:
            logger.warning("GigE discovery is on, but the GigE library (viva-genicam) is not available on this system")
        return []
    with _lock:
        _state["library"] = True
    infos = _find_devices(vg, discovery, addresses)
    if not infos:
        return []
    broker = gige_broker()
    sources: list[GigeSourceInfo] = []
    seen: set[str] = set()
    for info in infos:
        try:
            device_sources = probe_device(broker, info)
        except Exception as error:  # one device that fails leaves the others
            logger.warning(f"GigE device at {info.ip}: could not read its sources: {error}")
            continue
        for source in device_sources:
            if source.camera_id not in seen:
                seen.add(source.camera_id)
                sources.append(source)
    return camera_rows(sources)


def with_gige(detect):
    """A detection function that adds the GigE cameras to the cameras of `detect`. Certify does not use it: certify
    checks USB cameras only [A]."""

    def detect_with_gige(*args, **kwargs):
        cameras = list(detect(*args, **kwargs))
        try:
            gige = detect_gige_cameras()
        except Exception:
            logger.exception("GigE detection failed")
            gige = []
        known = {c.camera_id for c in cameras}
        return cameras + [c for c in gige if c.camera_id not in known]

    detect_with_gige.__name__ = getattr(detect, "__name__", "detect")
    detect_with_gige.__wrapped__ = detect
    return detect_with_gige


def capture_source_for(config):
    """The GigE source of a camera process, or None (3.2 `owns`). Only a process with the broker in its environment
    asks the broker. A broker that does not answer gives None: the camera then opens as a USB camera."""
    if not broker_env_present():
        return None
    from skellycam.core.camera.capture.gige.broker import BrokerClient
    from skellycam.core.camera.capture.source import CaptureFailure

    try:
        client = BrokerClient()
        try:
            owned = client.call("owns", camera_id=config.camera_id)
        finally:
            client.close()
    except (CaptureFailure, OSError, EOFError) as error:
        logger.warning(f"Camera {config.camera_id}: the GigE broker did not answer: {error}")
        return None
    if not owned:
        return None
    from skellycam.core.camera.capture.gige.source import GigESource
    return GigESource(config.camera_id)

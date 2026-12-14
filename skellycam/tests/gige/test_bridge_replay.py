"""T-GIGE-16: the receiver against the replay program of the SkellyVision bridge (specs/gige-capture.md 9).

Only on a machine of the user: `SKELLYCAM_GIGE_BRIDGE` names the bridge program (`gige-bridge`). The test makes the
replay frames itself, starts the bridge on 127.0.0.1 with a GVCP port that the system chooses, and reads two sources
at the same time. `SKELLYCAM_GIGE_BRIDGE_IFACE` names the interface of 127.0.0.1 when it is not `lo`.
"""

import os
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.gige_local

BRIDGE_ENV = "SKELLYCAM_GIGE_BRIDGE"
IFACE_ENV = "SKELLYCAM_GIGE_BRIDGE_IFACE"
READ_S = 3.0
SOURCES = ((1280, 720, 120.0), (1920, 1080, 60.0))


def _frames(folder: Path, width: int, height: int, count: int = 4) -> None:
    import cv2
    import numpy as np

    folder.mkdir()
    for n in range(count):
        image = np.full((height, width, 3), 40 + 50 * n, dtype=np.uint8)
        cv2.putText(image, f"{n}", (40, height // 2), cv2.FONT_HERSHEY_SIMPLEX, 4, (255, 255, 255), 8)
        ok, jpeg = cv2.imencode(".jpg", image)
        assert ok
        (folder / f"f{n:03d}.jpg").write_bytes(jpeg.tobytes())


@pytest.fixture
def bridge(tmp_path):
    program = os.environ.get(BRIDGE_ENV)
    if not program:
        pytest.skip(f"{BRIDGE_ENV} does not name the bridge program")
    cameras = []
    for channel, (width, height, fps) in enumerate(SOURCES):
        folder = tmp_path / f"replay{channel}"
        _frames(folder, width, height)
        cameras.append(f'[[camera]]\nchannel = {channel}\nreplay = "{folder.as_posix()}"\nreplay_rates = [{fps}]\n')
    config = tmp_path / "bridge.toml"
    config.write_text(f'interface = "{os.environ.get(IFACE_ENV, "lo")}"\ngvcp_bind = "127.0.0.1"\ngvcp_port = 0\n'
                      f"stats_interval_s = 0\n" + "".join(cameras))
    process = subprocess.Popen([program, "run", "--config", str(config)], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, env={**os.environ, "RUST_LOG": "info"})
    port = None
    deadline = time.monotonic() + 10
    while port is None and time.monotonic() < deadline:
        line = process.stdout.readline()
        if not line:
            break
        match = re.search(r"GVCP on 127\.0\.0\.1:(\d+)", line)
        if match:
            port = int(match.group(1))
    if port is None:
        process.kill()
        pytest.fail(f"the bridge did not start: {process.stdout.read()}")
    threading.Thread(target=process.stdout.read, daemon=True).start()  # the log must not fill the pipe
    try:
        yield port
    finally:
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()


def test_two_sources_of_the_bridge_lose_no_frame(vg, bridge, monkeypatch):
    from skellycam.core.camera.capture.gige.broker import ENV, GigeBroker, probe_device
    from skellycam.core.camera.capture.gige.source import GigESource
    from skellycam.core.camera.capture.source import CaptureRequest

    monkeypatch.delenv(ENV, raising=False)
    broker = GigeBroker()
    broker.start()
    results = {}
    try:
        info = vg.discover_ip("127.0.0.1", timeout_ms=1000, port=bridge)
        assert info is not None
        sources = probe_device(broker, info)
        assert len(sources) == len(SOURCES)

        def read(source_info, width, height, fps):
            source = GigESource(source_info.camera_id)
            try:
                mode = source.open(CaptureRequest(camera_id=source_info.camera_id, width=width, height=height,
                                                  framerate=fps))
                end = time.monotonic() + READ_S
                frames = []
                while time.monotonic() < end:
                    frame = source.read_frame(2.0)
                    if frame is not None:
                        frames.append(frame)
                results[source_info.index] = (mode, frames, source.diagnostics())
            except Exception as error:  # the main thread reports it
                results[source_info.index] = error
            finally:
                source.close()

        threads = [threading.Thread(target=read, args=(s, *SOURCES[s.index])) for s in sources]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(READ_S + 20)
    finally:
        broker.stop()

    for index, (width, height, fps) in enumerate(SOURCES):
        result = results[index]
        assert not isinstance(result, Exception), result
        mode, frames, diagnostics = result
        assert (mode.width, mode.height) == (width, height)
        assert diagnostics["gige_frames_lost"] == 0
        assert diagnostics["sequence_lost"] == 0
        assert diagnostics["frames"] >= 0.8 * fps * READ_S
        assert all(f.payload[:2] == b"\xff\xd8" for f in frames)
        assert all(f.sample_ns < f.arrival_ns for f in frames)

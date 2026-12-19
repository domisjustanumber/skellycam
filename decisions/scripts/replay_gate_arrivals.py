# script-purpose: local-study (why two cameras lose frames at 120 fps: each arrival, replayed through a model of the gate)
"""Opens the cameras of MODES in one process with no gate. It keeps (sample_ns, arrival_ns) of each frame, no image.
Run from a skellycam worktree: uv run --no-sync python <this file> <arrivals.json>
Then replay the file with replay_time_gate.py."""
import json
import sys
import time

MODES = {(0x32E4, 0x5234): (1920, 1080), (0x1BCF, 0x2CD1): (1280, 800)}
THIRD = {(0x1BCF, 0x2D50): (1920, 1080)}  # at 30 fps only


def capture(path, opens=8, seconds=10):
    from skellycam.core.camera.camera_worker import media_foundation_process
    from skellycam.core.camera.capture.media_foundation.source import MediaFoundationSource
    from skellycam.core.camera.capture.source import CaptureRequest, ControlSetting
    from skellycam.core.device_detection.detect_cameras_devices import detect_available_cameras

    found = {}
    for c in detect_available_cameras(modes=False):
        if (c.vendor_id, c.product_id) in MODES | THIRD:
            found.setdefault((c.vendor_id, c.product_id), c)
    runs = []
    for fps in (120, 60, 30):
        for _ in range({120: opens, 60: 3, 30: 2}[fps]):
            logs, sources = [], []
            with media_foundation_process(True):
                try:
                    for key, device in found.items():
                        if key in THIRD and fps != 30:
                            continue
                        source = MediaFoundationSource()
                        source.open(CaptureRequest(device.camera_id, *(MODES | THIRD)[key], float(fps)))
                        sources.append(source)
                        source.read_frame(3.0)
                        source.set_controls({"exposure": ControlSetting(False, -8 if fps == 120 else -7)})
                        log = []

                        def put(frame, log=log):
                            log.append((frame.sample_ns, frame.arrival_ns))
                        source._place.put = put
                        logs.append(log)
                    time.sleep(1.0 + seconds)
                finally:
                    for source in sources:
                        source.close()
            print(fps, [len(x) for x in logs], [s.diagnostics().get("restore_ok") for s in sources], flush=True)
            runs.append(dict(fps=fps, logs=logs))
    json.dump(runs, open(path, "w"))


if __name__ == "__main__":
    capture(sys.argv[1])

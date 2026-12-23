# script-purpose: local-study (when the frames of many cameras arrive, for a replay of the gate)
"""Opens each camera that has a 1280x720 MJPG mode at the rate, all in one process, with no gate. It keeps
(sample_ns, arrival_ns) of each frame, no image. It closes the cameras after each run, which restores their controls.
Run from a skellycam worktree: uv run --no-sync python <this file> <arrivals.json> <rate> [<rate> ...]
Then replay the file with replay_time_gate.py."""
import json
import sys
import time

EXPOSURE = {30: -6, 60: -7}  # else -8
SECONDS = 11


def capture(path, rates):
    from skellycam.core.camera.camera_worker import media_foundation_process
    from skellycam.core.camera.capture.media_foundation.source import MediaFoundationSource
    from skellycam.core.camera.capture.source import CaptureRequest, ControlSetting
    from skellycam.core.device_detection.detect_cameras_devices import detect_available_cameras

    cameras = [c for c in detect_available_cameras() if not c.virtual]
    runs = []
    for fps in rates:
        logs, names, sources = [], [], []
        with media_foundation_process(True):
            try:
                for camera in cameras:
                    if not any((m.width, m.height, m.format, round(m.framerate)) == (1280, 720, "MJPG", fps)
                               for m in camera.capture_modes):
                        continue
                    source = MediaFoundationSource()
                    source.open(CaptureRequest(camera.camera_id, 1280, 720, float(fps)))
                    sources.append(source)
                    source.read_frame(3.0)
                    source.set_controls({"exposure": ControlSetting(False, EXPOSURE.get(fps, -8))})
                    log = []

                    def put(frame, log=log):
                        log.append((frame.sample_ns, frame.arrival_ns))
                    source._place.put = put
                    logs.append(log)
                    names.append(camera.name)
                time.sleep(SECONDS)
            finally:
                for source in sources:
                    source.close()
        rates_seen = [round((len(log) - 1) * 1e9 / (log[-1][1] - log[0][1]), 2) for log in logs]
        print(fps, list(zip(names, rates_seen, [s.diagnostics().get("restore_ok") for s in sources])), flush=True)
        runs.append(dict(fps=fps, logs=logs))
    with open(path, "w") as file:
        json.dump(runs, file)


if __name__ == "__main__":
    capture(sys.argv[1], [int(rate) for rate in sys.argv[2:]])

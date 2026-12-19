# script-purpose: local-study (why two cameras lose frames at 120 fps: each arrival, replayed through a model of the gate)
"""capture: both cameras in one process with no gate; it keeps (sample_ns, arrival_ns) of each frame, no image.
replay: a model of `should_grab_by_id` and of the waiting place, for several sizes of the place.
Run from a skellycam worktree: uv run --no-sync python <this file> capture|replay <arrivals.json>"""
import json
import statistics
import sys
import time

MODES = {(0x32E4, 0x5234): (1920, 1080), (0x1BCF, 0x2CD1): (1280, 800)}


def capture(path, opens=8, seconds=10):
    from skellycam.core.camera.camera_worker import media_foundation_process
    from skellycam.core.camera.capture.media_foundation.source import MediaFoundationSource
    from skellycam.core.camera.capture.source import CaptureRequest, ControlSetting
    from skellycam.core.device_detection.detect_cameras_devices import detect_available_cameras

    found = {}
    for c in detect_available_cameras(modes=False):
        if (c.vendor_id, c.product_id) in MODES:
            found.setdefault((c.vendor_id, c.product_id), c)
    runs = []
    for fps in (120, 60):
        for _ in range(opens if fps == 120 else 3):
            logs, sources = [], []
            with media_foundation_process(True):
                try:
                    for key, device in found.items():
                        source = MediaFoundationSource()
                        source.open(CaptureRequest(device.camera_id, *MODES[key], float(fps)))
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


def replay(logs, size, work_ns=700_000, gate_sleep_ns=1_000_000):
    """The lost frames of each camera, and the sample-time difference of each pair of frames with the same count."""
    start = max(log[0][1] for log in logs) + 10 ** 9
    end = min(log[-1][1] for log in logs)
    logs = [[f for f in log if start <= f[1] <= end] for log in logs]
    n = len(logs)
    nxt, place, lost, taken, free = [0] * n, [[] for _ in logs], [0] * n, [[] for _ in logs], [start] * n
    now = start
    while now < end:
        for i in range(n):
            while nxt[i] < len(logs[i]) and logs[i][nxt[i]][1] <= now:
                place[i].append(logs[i][nxt[i]])
                nxt[i] += 1
                if len(place[i]) > size:
                    place[i].pop(0)
                    lost[i] += 1
        counts = [len(t) for t in taken]
        for i in range(n):
            if free[i] <= now:
                if counts[i] > min(counts):
                    free[i] = now + gate_sleep_ns
                elif place[i]:
                    taken[i].append(place[i].pop(0))
                    free[i] = now + work_ns
        now += 100_000
    pairs = [abs(a[0] - b[0]) / 1e6 for a, b in zip(*taken)] if n == 2 else [0]
    return lost, round(statistics.mean(pairs), 1), round(sorted(pairs)[int(len(pairs) * .99)], 1), len(pairs)


def singles(log):
    """The deliveries with one frame only, for each second (frames less than 4 ms apart are one delivery)."""
    groups, last = [], None
    for _, arrival in log:
        if last is not None and arrival - last < 4_000_000:
            groups[-1] += 1
        else:
            groups.append(1)
        last = arrival
    return round(groups.count(1) / ((log[-1][1] - log[0][1]) / 1e9), 1), {k: groups.count(k) for k in sorted(set(groups))}


def main():
    if sys.argv[1] == "capture":
        capture(sys.argv[2])
        return
    for run in json.load(open(sys.argv[2])):
        logs = run["logs"]
        rates = [round((len(x) - 1) / (x[-1][1] - x[0][1]) * 1e9, 2) for x in logs]
        print(run["fps"], "rates", rates, "singles/s", [singles(x)[0] for x in logs], "groups", [singles(x)[1] for x in logs])
        for size in (1, 2, 3, 4):
            lost, mean, p99, count = replay(logs, size)
            print(f"   place of {size}: lost {lost} of {count}; time between paired frames: mean {mean} ms, p99 {p99} ms")


if __name__ == "__main__":
    main()

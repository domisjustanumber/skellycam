# script-purpose: local-study (the time to free the cameras when the main process of a check is killed)
"""Evidence for the quick close of the app during a camera check (specs/certify.md 9.3.2). Fakes only: no real camera.

This process stands in for the backend. It starts the main process of a check, which makes one certify run with two
fake cameras in real camera processes. In a given state it ends the check in one of two ways:
`kill`: it kills the main process of the check only (the design). `cancel`: it sets the cancel and waits for the end
of the main process (the code before the design).
It prints, from the close request: the end of the wait of the backend, the end of the last close of a camera
("released"; not in phase G, 0 when no camera was open), the end of the last process that can hold a
camera (each child of the session child, and the phase G child), the end of the last process of the check, the
count of the cameras of the two whose controls were restored after the request, and the count of the runs whose work
folder was left.

Run: uv run python decisions/scripts/measure_app_close_during_check.py [runs] [kill|cancel ...]
"""
import json
import multiprocessing
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

import psutil

# (level, the end of the name of the step, the wait after it, the time of an open)
# The first state: the camera processes still load their code. The import takes about 2 s.
STATES = {"start": ("quick", ":opens", 1.0, 2.0), "opens 2 s": ("quick", ":opens", 3.0, 2.0),
          "opens 9 s": ("quick", ":opens", 3.0, 9.0), "take": ("quick", "group:take:finished", 1.0, 0.0),
          "focus window": ("full", ":control:autofocus", 0.7, 0.0), "phase G": ("quick", None, 0.0, 2.0)}


def check(folder, state, cancel):
    """The main process of the check."""
    from skellycam.core.camera.capture import codec_check, encoder
    from skellycam.core.camera import identity
    from skellycam.core.certify import run, session_host
    from skellycam.tests.certify import ctrl_c_child
    from skellycam.tests.certify.test_certify import paths
    from skellycam.tests.certify.test_certify_focus_stops import _as_the_test_fixtures, focus

    _as_the_test_fixtures()
    codec_check.quick_sync_va_skipped = lambda: False
    codec_check.h264_encoders = lambda rule=None: []
    codec_check.h264_decode_routes = lambda rule=None: []
    codec_check.h264_va_skipped = lambda rule=None: ((), ())
    codec_check.va_rule = lambda: (False, False)
    folder = Path(folder)
    level = STATES[state][0]
    scripts = [focus(folder / f"sets{n}.jsonl", open_delay_s=STATES[state][3])  # the request comes in the opens
               for n in range(2)]
    factory = ctrl_c_child.Fakes(scripts, source_class=ctrl_c_child.RecordingSource, folder=str(folder),
                                 warm_up_frames=20)
    devices = factory.device_infos()
    jump = [0.0]
    if state == "phase G":  # as the case `phase-g` of ctrl_c_child.py: past the deadline a cancel is not held
        (folder / "go").write_text("", encoding="utf-8")
        factory.block = devices[0].camera_id

        class Clock:
            def __getattr__(self, name):
                return getattr(time, name)

            def monotonic(self):
                return time.monotonic() + jump[0]
        session_host.time = Clock()
    stop = threading.Event()
    threading.Thread(target=lambda: (cancel.wait(), stop.set()), daemon=True).start()

    def progress(message):
        step = (message.get("step") or {}).get("name")
        with open(folder / "steps.jsonl", "a", encoding="utf-8") as out:
            out.write(json.dumps(step) + "\n")
        opened = [c for c in message["checks"] if c["name"].endswith(":opens") and c["result"] is not None]
        if state == "phase G" and step is not None and len(opened) == 2:
            jump[0] = 1e6
            stop.set()

    run.run(level, progress, stop, devices=devices, source_factory=factory, **paths(folder))


def reached(folder, state):
    if state == "phase G":
        return bool(list(folder.glob("phase-g-*.flag")))
    path = folder / "steps.jsonl"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return any(json.loads(line) and json.loads(line).endswith(STATES[state][1]) for line in text.splitlines())


def alive(process):
    try:
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def one(state, how):
    folder = Path(tempfile.mkdtemp(prefix="skellycam-close-"))
    cancel = multiprocessing.Event()
    main = multiprocessing.Process(target=check, args=(str(folder), state, cancel))
    main.start()
    deadline = time.monotonic() + 120
    while not reached(folder, state):
        if not main.is_alive() or time.monotonic() > deadline:
            raise RuntimeError(f"{state}: the state did not come (exit {main.exitcode}, {folder})")
        time.sleep(0.01)
    time.sleep(STATES[state][2])
    root = psutil.Process(main.pid)
    tree = [(p, p.ppid() == root.pid) for p in root.children(recursive=True)]  # (process, a direct child)
    wall, t0 = time.time(), time.perf_counter()
    main.kill() if how == "kill" else cancel.set()
    gone, wait = {}, None
    while wait is None or len(gone) < len(tree):
        now = time.perf_counter() - t0
        if wait is None and not main.is_alive():
            wait = now
        for process, _ in tree:
            if process.pid not in gone and not alive(process):
                gone[process.pid] = now
        if now > 120:
            break
        time.sleep(0.01)
    left = [p.pid for p, _ in tree if p.pid not in gone]
    for process, _ in tree:
        if process.pid in left:
            process.kill()
    holders = [gone.get(p.pid, float("inf")) for p, direct in tree if not direct or state == "phase G"]
    closes = [data for path in folder.glob("close-*.json")
              if (data := json.loads(path.read_text(encoding="utf-8")))["time"] >= wall]
    restored = sum(1 for data in closes if data["restored"])
    restored += len(list(folder.glob("phase-g-set-*.json")))  # the phase G child sets each control back itself
    return dict(wait=wait, released=max((data["time"] - wall for data in closes), default=0.0),
                cameras=max(holders, default=0.0), all=max(gone.values(), default=0.0), restored=restored,
                left=len(left), folder=len(list((folder / "recordings").glob("skellycam-certify-*"))))


if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    print("system", sys.platform, "python", sys.version.split()[0], "psutil", psutil.__version__, "runs", runs)
    for state in STATES:
        for how in sys.argv[2:] or ("kill", "cancel"):
            rows = [one(state, how) for _ in range(runs)]
            cells = [f"{name} median {statistics.median(r[name] for r in rows):.2f} worst {max(r[name] for r in rows):.2f} s"
                     for name in ("wait", "released", "cameras", "all")]
            print(f"{state:13} {how:7}", "; ".join(cells), "; restored", [r["restored"] for r in rows],
                  "left", sum(r["left"] for r in rows), "work folder", sum(r["folder"] for r in rows), flush=True)

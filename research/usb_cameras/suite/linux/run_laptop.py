#!/usr/bin/env python3
# script-purpose: local-study (the USB cameras of the owner on the Ubuntu laptop)
"""The test plan of the Ubuntu laptop, one step at a time (RUNBOOK_LAPTOP.md).

    python3 research/usb_cameras/suite/linux/run_laptop.py check     # what is connected; opens no camera
    python3 research/usb_cameras/suite/linux/run_laptop.py 1         # also 2, 3, 4: the camera setups
    python3 research/usb_cameras/suite/linux/run_laptop.py reboot    # after a restart, with setup 1 connected
    python3 research/usb_cameras/suite/linux/run_laptop.py app       # SkellyCam itself, a short baseline
    python3 research/usb_cameras/suite/linux/run_laptop.py finish    # remove private data, summary, commit

Python's standard library only. Each camera test runs through run_suite.sh, which installs uv when it is missing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]
REPO = RESEARCH.parents[1]
for _p in (str(HERE.parent), str(HERE / "linuxlib")):
    sys.path.insert(0, _p)

from common import results  # noqa: E402
import sysfs  # noqa: E402

OUT = RESEARCH / "results" / "linux" / "laptop"
NAMES = {"1bcf:2cd1": "DECXIN 2cd1", "1bcf:2d50": "DECXIN 2d50", "32e4:5234": "Global Shutter", "046d:085c": "C922",
         "046d:0843": "C930e", "4c4a:4a55": "generic camera", "1532:0e05": "Kiyo Pro"}
SETUPS = {"1": ["1bcf:2cd1", "1bcf:2cd1", "32e4:5234"], "2": ["1bcf:2d50", "1bcf:2d50", "046d:085c"],
          "3": ["046d:0843", "4c4a:4a55", "1532:0e05"], "4": ["046d:085c", "046d:0843", "4c4a:4a55"]}
MAIN = ["--plan", "--wrappers", "pyav,opencv,gst", "--cycles", "50"]
LONG = ["--only", "RATE,SOAK", "--max-height", "0"]
SHARED = ["--only", "ENV,TOPO,MJPEG,MULTI", "--mjpeg-seconds", "2", "--wrappers", ""]


def ids_of(cams: list[dict[str, Any]]) -> list[str]:
    return [f"{c['vid']}:{c['pid']}" for c in cams]


def missing(want: list[str], cams: list[dict[str, Any]]) -> list[str]:
    return [NAMES[i] for i in (Counter(want) - Counter(ids_of(cams))).elements()]


def extra(want: list[str], cams: list[dict[str, Any]]) -> list[str]:
    """Test cameras that do not belong to the setup (the built-in camera may always be there)."""
    return [NAMES[i] for i in (Counter(i for i in ids_of(cams) if i in NAMES) - Counter(want)).elements()]


def show(cams: list[dict[str, Any]]) -> None:
    for c in cams:
        print(f"  {NAMES.get(c['vid'] + ':' + c['pid'], c['name'] + ' (built-in?)'):28} {c['node']:12} USB port {c['usb_name']:10} {c['speed']}")
        if c.get("speed_downgraded"):
            print("    This USB 3 camera runs at USB 2 speed: try another cable or port (a USB-C cable can be USB 2 only).")


def confirm(text: str) -> bool:
    return input(f"{text} [y/N] ").strip().lower() in ("y", "yes")


def wait_for(want: list[str], where: str) -> None:
    print(f"\nConnect {', '.join(NAMES[i] for i in want)} {where}. Disconnect all other test cameras.")
    while True:
        input("Press Enter when they are connected. ")
        time.sleep(2)
        cams = sysfs.discover_cameras()
        show(cams)
        lack, more = missing(want, cams), extra(want, cams)
        if not lack and not more:
            return
        print(f"Missing: {', '.join(lack) or 'none'}. Not in this setup: {', '.join(more) or 'none'}.")
        if confirm("Go on with these cameras?"):
            return


def new_folder(name: str) -> Path:
    return OUT / f"{name}_{results.utc_stamp()}"


def suite(name: str, args: list[str]) -> None:
    """Run the suite; keep the laptop awake, and its screen on and unlocked, while it runs."""
    command = ["bash", str(HERE / "run_suite.sh"), *args, "--out-dir", str(new_folder(name))]
    screen = ["gnome-session-inhibit", "--inhibit", "idle", "--reason", "camera test"]
    if shutil.which(screen[0]) and subprocess.run([*screen, "true"], capture_output=True).returncode == 0:
        command = screen + command
    else:
        print("The screen can go off or lock: switch both off in the power and privacy settings.")
    awake = ["systemd-inhibit", "--what=idle:sleep", "--why=camera test"]
    if shutil.which("systemd-inhibit") and subprocess.run([*awake, "true"], capture_output=True).returncode == 0:
        command = awake + command
    else:
        print("The laptop can go to sleep: switch automatic suspend off in the power settings.")
    code = subprocess.run(command, cwd=REPO).returncode
    if code:
        print(f"The suite ended with code {code}. Its results are kept.")


def check() -> None:
    cams = sysfs.discover_cameras()
    print(f"Kernel {os.uname().release}. Cameras:")
    show(cams)
    free = shutil.disk_usage(Path.home()).free / 1e9
    print(f"Free disk space: {free:.0f} GB (the long recordings leave 20 GB free).")
    mains = [p.read_text().strip() for p in Path("/sys/class/power_supply").glob("A*/online")]
    print("Power:", "mains" if "1" in mains else "BATTERY: connect the power supply" if mains else "not known")
    for c in cams:
        if not os.access(c["node"], os.R_OK | os.W_OK):
            print(f"No access to {c['node']}. Work in the desktop session, not over SSH.")
    subprocess.run(["lsusb", "-t"]) if shutil.which("lsusb") else None


def setup(number: str, hours: float) -> None:
    want = SETUPS[number]
    check()
    if number == "4":
        wait_for(want, "to one USB 2.0 hub, and the hub to one port of the laptop")
        suite("setup4_shared_hub", SHARED)
        print("\nThe bandwidth flag of the driver. This part needs sudo and three replugs of the hub.")
        folder = new_folder("setup4_quirks")
        folder.mkdir(parents=True)      # here, so that it does not belong to root
        nodes = [x for c in sysfs.discover_cameras() if f"{c['vid']}:{c['pid']}" in want for x in ("--dev", c["node"])]
        subprocess.run(["sudo", sys.executable, str(RESEARCH / "bandwidth/linux/uvc_bw_probe.py"), "compare", *nodes,
                        "--mode", "MJPG:1280x720@30", "--mode", "YUYV:640x480@30", "--out", str(folder / "quirks.json")])
        return
    wait_for(want, "directly to the ports of the laptop")
    if len(set(want)) < len(want):    # two cameras of one model
        twins = NAMES[want[0]]
        suite(f"setup{number}_identity_before", ["--only", "ID"])
        input(f"\nSwap the plugs of the two {twins} cameras, then press Enter. ")
        time.sleep(3)
        suite(f"setup{number}_identity_swapped", ["--only", "ID"])
    print("\nFrom here you can leave. Keep the lid open, a light on, and something with detail in view of each camera.")
    suite(f"setup{number}_main", MAIN)
    suite(f"setup{number}_long", [*LONG, "--soak-hours", f"{hours:g}"])


def app(seconds: float) -> None:
    env = {**os.environ, "PATH": f"{Path.home()}/.local/bin:{os.environ['PATH']}"}
    subprocess.run(["uv", "run", "python", str(HERE / "helpers/skellycam_app.py"),
                    str(new_folder("skellycam_app") / "app.json"), "--seconds", f"{seconds:g}"], cwd=REPO, env=env)


# ----------------------------------------------------------------------------------------- finish
def serial_names(folder: Path) -> dict[str, str]:
    """{serial: label}. A firmware version that a maker writes as the serial (01.00.00) is no private value: it stays."""
    found: dict[str, str] = {}
    for path in sorted(folder.rglob("run.json")):
        for c in json.loads(path.read_text(encoding="utf-8")).get("cameras_found") or []:
            serial = c.get("serial") or ""
            if len(serial) >= 4 and not re.fullmatch(r"[\d.]*\.[\d.]*", serial) and serial not in found:
                found[serial] = f"SN-{c['pid']}-{len(found) + 1}"
    return found


def remove_private(folder: Path) -> dict[str, int]:
    """Serials of the cameras and of each other USB device in the kernel log; then host, user, home, IPs, emails."""
    serials = serial_names(folder)
    for path in folder.rglob("*"):
        if path.is_file():
            text = old = path.read_text(encoding="utf-8", errors="surrogateescape")
            text = re.sub(r"(SerialNumber: )[^\s\"\\]+", r"\1<serial>", text)
            for serial, label in serials.items():
                text = re.sub(re.escape(serial), label, text, flags=re.I)
            if text != old:
                path.write_text(text, encoding="utf-8", errors="surrogateescape")
    for path in sorted(folder.rglob("*"), key=lambda p: -len(p.parts)):   # folder names hold the camera key
        name = path.name
        for serial, label in serials.items():
            name = re.sub(re.escape(serial), label, name, flags=re.I)
        if name != path.name:
            path.rename(path.with_name(name))
    return results.scrub_private(folder)


def drop_frame_logs(folder: Path) -> int:
    """The logs with one line for each frame are large and only the analysis on the laptop reads them."""
    logs = [p for name in ("frames.jsonl", "meta.jsonl") for p in folder.rglob(name)]
    for p in logs:
        target = results.raw_root() / p.relative_to(RESEARCH)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), target)
    return len(logs)


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def summary(folder: Path) -> str:
    lines = ["# Camera tests on the Ubuntu laptop", "", "Made by `run_laptop.py finish`. A fact about this laptop and these cameras only.", ""]
    for run in sorted(p for p in folder.iterdir() if p.is_dir()):
        lines += [f"## {run.name}", ""]
        for test in load(run / "summary.json").get("tests") or []:
            lines.append(f"- {test['test']}: {test['verdicts']} ({test['errors']} errors)")
        ident = load(run / "L-ID.json").get("measurements", {}).get("identity") or []
        if "identity" in run.name:
            lines += [f"- {c['node']}: key `{c['key']}`, serial {c['serial']}, port {c['usb_name']}" for c in ident]
        rate = load(run / "L-RATE.json").get("measurements", {}).get("cameras") or {}
        if rate:
            lines += ["", "| Camera | Mode | fps | Lost | MB/s | USB reserved / needed | Pass |", "|---|---|---|---|---|---|---|"]
            for c in rate.values():
                for m in c.get("modes") or []:
                    ratio = (m.get("bandwidth") or {}).get("reserved_over_needed")
                    lines.append(f"| {c['name']} | {m['text']} | {m['fps']} | {m['lost']} of {m['frames']} | "
                                 f"{(m['bytes_s'] or 0) / 1e6:.1f} | {ratio or '-'} | {'yes' if m['ok'] else 'no'} |")
        soak = load(run / "L-SOAK.json").get("measurements", {}).get("cameras") or {}
        if soak:
            lines += ["", "| Camera | Mode | Hours | fps | Lowest minute | Lost | Not written | Longest gap (ms) |", "|---|---|---|---|---|---|---|---|"]
            for c in soak.values():
                m = c["minutes"]
                lines.append(f"| {c['name']} | {c['mode']} | {(c['seconds'] or 0) / 3600:.2f} | {c['fps']} | {m.get('fps_min')} | "
                             f"{c['lost']} of {c['frames']} | {c['writer'].get('frames_not_written')} | {m.get('max_gap_ms')} |")
        for q in load(run / "quirks.json").get("compare", {}).get("runs") or []:
            lines += ["", f"quirks={q['quirks_param']}:", ""]
            for a in q["attempts"]:
                lines.append(f"- {a['mode']}, {a['n_cameras']} camera(s): " + "; ".join(
                    f"{NAMES.get(str(c.get('vid')) + ':' + str(c.get('pid')), c.get('dev'))} alt "
                    f"{[x['bAlternateSetting'] for x in c.get('alt_while_streaming', [])]} "
                    f"{c.get('fps') or c.get('streamon_errno') or c.get('error')}" for c in a["cameras"]))
        got = load(run / "app.json")
        if got:
            lines += [f"- {f}" for f in got.get("files") or []] + ([f"- error: {got['error']}"] if got.get("error") else [])
        lines.append("")
    return "\n".join(lines) + "\n"


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def finish() -> None:
    if not OUT.is_dir():
        sys.exit("There are no results yet.")
    print(f"Moved {drop_frame_logs(OUT)} frame logs out of the repository.")
    print(f"Private data removed: {remove_private(OUT)}")
    (OUT / "SUMMARY.md").write_text(summary(OUT), encoding="utf-8")
    media = [p for p in OUT.rglob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".mjpeg", ".mkv", ".mp4", ".png")]
    if media:
        sys.exit(f"Camera images in the results, not committed: {media[:5]}")
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"Summary: {OUT / 'SUMMARY.md'} (all results: {size:.1f} MB)")
    if not confirm("Read the summary. Commit the results and push them to your fork?"):
        return
    try:
        email = git("config", "user.email")
        if not email.endswith("@users.noreply.github.com"):
            sys.exit("git would publish your email address. Set the GitHub noreply address first: git config user.email ...")
        git("add", "--", str(OUT))
        git("commit", "-m", "Add the camera test results of the Ubuntu laptop")
        git("push", "origin", "HEAD")
        print("Pushed.")
    except subprocess.CalledProcessError as error:
        sys.exit(f"git failed: {(error.stderr or error.stdout or 'is user.email set?').strip()}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["check", *SETUPS, "reboot", "app", "finish"])
    ap.add_argument("--hours", type=float, default=2.0, help="length of the long recording (2)")
    ap.add_argument("--seconds", type=float, default=60.0, help="app: length of the take (60)")
    a = ap.parse_args()
    if a.step in SETUPS:
        setup(a.step, a.hours)
    elif a.step == "reboot":
        suite("setup1_identity_rebooted", ["--only", "ID"])
    else:
        {"check": check, "app": lambda: app(a.seconds), "finish": finish}[a.step]()
    return 0


if __name__ == "__main__":
    sys.exit(main())

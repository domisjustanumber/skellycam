# script-purpose: local-study (USB camera tests; a live view to aim and focus the cameras and to see their data rate)
# /// script
# requires-python = ">=3.10"
# dependencies = ["opencv-python==4.12.0.88", "numpy==2.2.6"]
# ///
"""Live view of the connected test cameras (no built-in webcam, no Kiyo Pro) with a sharpness number and the size of the
compressed frames (what the camera sends over USB). q or Esc closes it."""
import sys, time
from pathlib import Path
import cv2
import numpy as np
limit = float(sys.argv[1]) if len(sys.argv) > 1 else 1e9
caps = []
for d in sorted(Path("/sys/class/video4linux").glob("video*"), key=lambda p: int(p.name[5:])):
    usb = (d / "device").resolve().parent
    ident = "".join((usb / f).read_text().strip() + s for f, s in (("idVendor", ":"), ("idProduct", "")))
    if (d / "index").read_text().strip() != "0" or (usb / "removable").read_text().strip() == "fixed" or ident == "1532:0e05":
        continue
    c = cv2.VideoCapture(int(d.name[5:]), cv2.CAP_V4L2)
    c.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")); c.set(3, 1280); c.set(4, 720); c.set(5, 30)
    c.set(cv2.CAP_PROP_CONVERT_RGB, 0)      # the compressed frame as the camera sent it
    usb3 = float((usb / "speed").read_text()) >= 5000
    caps.append([f"port {usb.name}  {ident}", c, 0.0, 0.0, 0.0, usb3])
if not caps:
    sys.exit("No test camera is connected.")
t0 = time.time(); shown = 0
try:
    while time.time() - t0 < limit:
        tiles = []
        for item in caps:
            ok, raw = item[1].read()
            kb = raw.size / 1000 if ok else 0.0
            f = cv2.imdecode(raw.reshape(-1), cv2.IMREAD_COLOR) if ok else None
            if f is None:
                f = np.zeros((720, 1280, 3), np.uint8)
            s = cv2.Laplacian(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
            item[2] = max(item[2], s)
            item[3] = kb if not item[3] else 0.9 * item[3] + 0.1 * kb       # smoothed
            item[4] = max(item[4], kb)
            f = cv2.resize(f, (800, 450))
            rates = (30, 60, 120, 200) if item[5] else (30, 60, 120)
            cv2.putText(f, f"{item[0]}  sharp {s:.0f}  best {item[2]:.0f}", (10, 30), 0, 0.8, (0, 255, 0), 2)
            cv2.putText(f, f"{item[3]:.0f} KB per frame (peak {item[4]:.0f}) at 1280x720", (10, 60), 0, 0.7, (0, 255, 255), 2)
            cv2.putText(f, "MB/s at " + "/".join(map(str, rates)) + " fps: " + " / ".join(f"{item[3] * r / 1000:.1f}" for r in rates), (10, 88), 0, 0.7, (0, 255, 255), 2)
            cv2.putText(f, "Mbit/s at " + "/".join(map(str, rates)) + " fps: " + " / ".join(f"{item[3] * r * 8 / 1000:.0f}" for r in rates), (10, 144), 0, 0.7, (255, 255, 0), 2)
            cv2.putText(f, "USB 3 link" if item[5] else f"USB 2 limit 24.5 MB/s: {item[3] * rates[-1] / 245:.0f} % at {rates[-1]} fps", (10, 116), 0, 0.7,
                        (0, 255, 255) if item[5] or item[3] * rates[-1] / 1000 < 20 else (0, 0, 255), 2)
            tiles.append(f)
        cv2.imshow("Focus: q closes", np.hstack(tiles) if len(tiles) < 3 else np.vstack([np.hstack(tiles[:2]), np.hstack([tiles[2], np.zeros_like(tiles[2]) if len(tiles) < 4 else tiles[3]])]))
        shown += 1
        if cv2.waitKey(1) & 0xFF in (27, ord("q")):
            break
finally:
    for i in caps: i[1].release()
print("closed;", shown, "views;", "; ".join(f"{i[0]} best sharp {i[2]:.0f}, {i[3]:.0f} KB per frame (peak {i[4]:.0f}) = {i[3] * 30 * 8 / 1000:.0f} Mbit/s at 30 fps" for i in caps))

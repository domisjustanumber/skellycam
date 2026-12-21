# script-purpose: local-study (USB camera tests; the results are facts about one machine)
"""The time stamps of a long recording: one CSV row for each frame, and what they say about the camera's clock.

The CSV keeps the raw numbers, so that each conversion can be made again later. No conversion is stored in it.
"""
from __future__ import annotations

import csv
import json
import queue
import statistics
import threading
import time
from pathlib import Path
from typing import Any

WRAP = 1 << 32
COLUMNS = {
    "frame_number": "the driver's count; a step of more than 1 is a lost frame",
    "camera_pts": "the camera's own time stamp, from the last packet of the frame; ticks of the camera, 32 bits",
    "camera_pts_first_packet": "the same from the first packet; some cameras still have the stamp of the frame before",
    "camera_clock_first": "the camera's clock in the first packet that has one; ticks, 32 bits",
    "camera_clock_first_laptop_ns": "the laptop's time of that packet",
    "camera_usb_count_first": "the USB frame count (1 ms steps, 11 bits) that the camera puts in that packet",
    "laptop_usb_count_first": "the USB frame count of the laptop at that packet",
    "camera_clock_last": "the camera's clock in the last packet that has one",
    "camera_clock_last_laptop_ns": "the laptop's time of that packet",
    "camera_usb_count_last": "as camera_usb_count_first",
    "laptop_usb_count_last": "as laptop_usb_count_first",
    "driver_ns": "the laptop's time that the driver gives the frame",
    "arrival_ns": "the laptop's time at which the program got the frame",
    "bytes": "size of the JPEG",
    "damaged": "1: the driver marks the frame as damaged",
}


def clocks() -> dict[str, int]:
    """The laptop's clocks at one moment. Every *_ns of the CSV is CLOCK_MONOTONIC; it converts to UTC with these."""
    return {"monotonic_ns": time.clock_gettime_ns(time.CLOCK_MONOTONIC),
            "monotonic_raw_ns": time.clock_gettime_ns(time.CLOCK_MONOTONIC_RAW), "utc_ns": time.time_ns()}


NO_PART = (None,) * 10


def camera_part(blocks: list[dict[str, Any]]) -> tuple:
    """The ten camera columns from the packets of one frame (v4l2.parse_uvc_meta)."""
    pts = [b["pts"] for b in blocks if b["pts"] is not None]
    pairs = [(b["stc"], b["ns"], b["dev_sof"], b["host_sof"]) for b in blocks if b["stc"] is not None]
    return (*((pts[-1], pts[0]) if pts else NO_PART[:2]), *(pairs[0] + pairs[-1] if pairs else NO_PART[:8]))


class FrameLog(threading.Thread):
    """Joins the two nodes of the camera by the frame number and writes on its own thread: a slow disk takes no frame."""
    WAIT = 8        # frames that wait for their camera part

    def __init__(self, folder: Path):
        super().__init__(daemon=True, name="frame log")
        self.folder, self.q = folder, queue.SimpleQueue()
        self.frames: dict[int, tuple] = {}
        self.parts: dict[int, tuple] = {}
        self.rows = self.with_stamp = 0
        self.error: str | None = None
        self.start_clocks = clocks()

    def frame(self, number: int, driver_ns: int, arrival_ns: int, size: int, damaged: bool) -> None:
        self.frames[number] = (driver_ns, arrival_ns, size, int(damaged))
        self._join()

    def camera(self, number: int, blocks: list[dict[str, Any]]) -> None:
        self.parts[number] = camera_part(blocks)
        self._join()

    def _join(self, everything: bool = False) -> None:
        while self.frames:
            n = next(iter(self.frames))
            if n not in self.parts and len(self.frames) <= self.WAIT and not everything:
                return
            part = self.parts.pop(n, NO_PART)
            self.rows += 1
            self.with_stamp += part[0] is not None
            self.q.put((n, *part, *self.frames.pop(n)))
            for old in [k for k in self.parts if k < n]:        # the camera part of a frame that was lost
                del self.parts[old]

    def run(self) -> None:
        try:
            with (self.folder / "timestamps.csv").open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(COLUMNS)
                while (row := self.q.get()) is not None:
                    w.writerow(row)
        except OSError as e:
            self.error = f"{type(e).__name__}: {e}"

    def finish(self) -> dict[str, Any]:
        self._join(everything=True)
        self.q.put(None)
        self.join(60)
        out = {"rows": self.rows, "with_camera_stamp": self.with_stamp, "error": self.error, "finished": not self.is_alive()}
        (self.folder / "timestamps.json").write_text(json.dumps(
            {"columns": COLUMNS, "laptop_clock": "CLOCK_MONOTONIC", "start": self.start_clocks, "end": clocks(), **out}, indent=1))
        return out


def fit(x: list[float], y: list[float]) -> tuple[float, float]:
    """Slope and mean offset of y over x (least squares, both centred)."""
    mx, my = statistics.fmean(x), statistics.fmean(y)
    var = sum((a - mx) ** 2 for a in x)
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / var if var else 0.0
    return slope, my - slope * mx


def report(path: Path, block_s: float = 600.0) -> dict[str, Any]:
    """Is the stamp there in each frame, how steady is it, and how does the camera's clock run against the laptop's?"""
    if not path.exists():
        return {"frames": 0}
    n = bad = back = 0
    ticks: list[int] = []
    laptop: list[int] = []
    numbers: list[int] = []
    with path.open(newline="") as f:
        for r in csv.DictReader(f):
            n += 1
            if n == 1:          # the first frame after an open has no good stamp
                continue
            if not r["camera_pts"] or r["camera_pts"] == "0":
                bad += 1
                continue
            p = int(r["camera_pts"])
            step = (p - ticks[-1]) % WRAP if ticks else p
            if ticks and (step == 0 or step > WRAP // 2):
                back += 1
                continue
            ticks.append(ticks[-1] + step if ticks else p)
            laptop.append(int(r["driver_ns"]))
            numbers.append(int(r["frame_number"]))
    out: dict[str, Any] = {"frames": n, "without_stamp": bad, "stamp_not_rising": back}
    if len(ticks) < 30:
        return out
    x, y = [t - ticks[0] for t in ticks], [t - laptop[0] for t in laptop]
    slope, offset = fit(x, y)
    if slope <= 0:
        return out
    left = [(b - offset - slope * a) / 1e6 for a, b in zip(x, y)]
    gaps = [(b - a) * slope / 1e6 for a, b, i, j in zip(x, x[1:], numbers, numbers[1:]) if j == i + 1]
    driver = [(b - a) / 1e6 for a, b, i, j in zip(y, y[1:], numbers, numbers[1:]) if j == i + 1]
    blocks: dict[int, list[int]] = {}
    for i, t in enumerate(y):
        blocks.setdefault(int(t / 1e9 // block_s), []).append(i)
    full = [b for b in blocks.values() if (y[b[-1]] - y[b[0]]) / 1e9 > 0.8 * block_s]
    out.update({
        "ticks_per_s": round(1e9 / slope, 3), "interval_ms": round(statistics.median(gaps), 6),
        "stamp_jitter_ms": round(statistics.pstdev(gaps), 6), "driver_jitter_ms": round(statistics.pstdev(driver), 3),
        "driver_against_fit_ms": round(statistics.pstdev(left), 3),
        # mean distance from one straight line in each block: how far the two clocks bend against each other
        "block_offset_ms": [round(statistics.fmean([left[i] for i in b]), 3) for b in full],
        "block_rate_ppm": [round((fit([x[i] for i in b], [y[i] for i in b])[0] / slope - 1) * 1e6, 2) for b in full]})
    return out

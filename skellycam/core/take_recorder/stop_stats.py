"""The fields of the stop response, from the rows of the timing sidecars (specs/recorder.md, sections 8.1 and 8.2)."""
import logging
import math
import statistics

from skellycam.core.camera.capture.corrupt import CorruptText, Look, shared_in_take
from skellycam.core.take_recorder.sidecar import MISSING

logger = logging.getLogger(__name__)

START_NS = 10**12  # the start of a take in the rule of `corrupt.py`, where a time of 0 is "never"


def duration_s(rows_per_camera) -> float | None:
    """SFF-728 with F-1: the largest `arrival_ns` of the last row that holds one, of each sidecar, as
    whole thousandths of a second (rounded half up). None when no row holds a time."""
    last = [next((r.arrival_ns for r in reversed(rows) if r.arrival_ns is not None), None) for rows in rows_per_camera]
    last = [ns for ns in last if ns is not None]
    return ((max(last) + 500_000) // 10**6) / 1000 if last else None


def _stats(values) -> dict:
    if not values:
        return {"median": math.nan, "mean": math.nan, "std": math.nan, "min": math.nan, "max": math.nan}
    return {"median": statistics.median(values), "mean": statistics.fmean(values), "std": statistics.pstdev(values),
            "min": min(values), "max": max(values)}


def _mean(values) -> float:
    return round(statistics.fmean(values), 2) if values else math.nan


def _mean_rate(times) -> float:
    """The rate of the take (decision M of the user, 2026-11-20; Q609, 2026-11-23; 8.2): frames divided by the elapsed
    time. For each camera, F is the group frames from its first to its last row with an arrival time and T the time
    between them; the sum of F over the sum of T, rounded to 2 decimals [ADR-HQE5]: a camera killed after two frames
    1 ms apart adds almost nothing. NaN (JSON null) when no camera has two such rows."""
    frames = seconds = 0
    for camera in times:
        timed = [(k, t) for k, t in enumerate(camera) if t is not None]
        if len(timed) >= 2 and timed[-1][1] > timed[0][1]:
            frames += timed[-1][0] - timed[0][0]
            seconds += (timed[-1][1] - timed[0][1]) / 1e9
    return round(frames / seconds, 2) if seconds else math.nan


def _per_frame(rows_per_camera):
    if any(rows is None for rows in rows_per_camera):
        raise ValueError("a timing sidecar could not be read")
    times = [[None if r.flags & MISSING else r.arrival_ns for r in rows] for rows in rows_per_camera]
    rates, durations, ranges = [], [], []
    for k in range(max((len(t) for t in times), default=0)):
        live = [t[k] for t in times if k < len(t) and t[k] is not None]
        if live:
            ranges.append((max(live) - min(live)) / 1e6)
        # A pair whose time does not increase (two equal arrival times) has no rate.
        pairs = [(t[k - 1], t[k]) for t in times
                 if 0 < k < len(t) and t[k - 1] is not None and t[k] is not None and t[k] > t[k - 1]]
        if pairs:  # 8.2 [Z7F3]: a median over the cameras, so a burst of one camera does not make the rate
            middle = statistics.median([b - a for a, b in pairs])
            rates.append(1e9 / middle)
            durations.append(middle / 1e6)
    return duration_s(rows_per_camera), rates, durations, ranges, _mean_rate(times)


def corrupt_images(cameras, rows_per_camera) -> list[dict]:
    """The field `corrupt_images` (8.2) [86DB]: the corrupt images of each `TakeCamera` in the take. A corrupt image has
    a `missing` row with a source frame number; a row of a camera that died has none (7.3). None: the source cannot tell,
    or the sidecar could not be read. `behind_hub`: the camera was behind a USB hub at its open. `all_cameras` and
    `hub_cameras`: the images of `count` that all cameras, or all cameras of its USB hub, have at the same moment
    (camera-requests.md 1.5)."""
    times = [None if rows is None or not camera.sees_corrupt else
             [r.arrival_ns for r in rows if r.flags & MISSING and r.source_frame_number is not None]
             for camera, rows in zip(cameras, rows_per_camera)]
    try:
        shared = shared_in_take([_look(*of_camera) for of_camera in zip(cameras, rows_per_camera, times)])
    except Exception:  # as in `stop_response_fields`: the counts stay
        logger.exception("the corrupt images at the same moment could not be found")
        shared = dict.fromkeys((CorruptText.COMPUTER, CorruptText.HUB), [()] * len(times))
    return [{"camera_id": camera.camera_id, "count": None if of_camera is None else len(of_camera),
             "behind_hub": camera.behind_hub, "all_cameras": len(of_all), "hub_cameras": len(of_hub)}
            for camera, of_camera, of_all, of_hub in zip(cameras, times, shared[CorruptText.COMPUTER], shared[CorruptText.HUB])]


def _look(camera, rows, times) -> Look:
    """The camera in the rule of `corrupt.py`. A camera that cannot tell, or whose sidecar could not be read, has no corrupt image but
    counts. So does one with half or more of its images corrupt: it can have its own JPEG form."""
    num, den = camera.nominal_rate
    of_images = [START_NS + r.arrival_ns for r in rows or () if r.source_frame_number is not None and r.arrival_ns is not None]
    first, last = (of_images[0], of_images[-1]) if of_images else (0, 0) if rows is not None else (1, 2**63 - 1)
    times = sorted(START_NS + t for t in times or () if t is not None)
    return Look(times if 2 * len(times) < len(of_images) else (), last, round(1e9 * den / num), camera.hub, first)


def skipped_images(corrupt: list[dict], moments_of_cameras) -> bool:
    """The field `skipped_images` (8.2): all cameras skipped images at the same moment, two times or more. Not beside
    `all_cameras`, whose text says the same and more. A camera that left the take has fewer moments."""
    return max(moments_of_cameras, default=0) >= 2 and not any(item["all_cameras"] for item in corrupt)


def stop_response_fields(rows_per_camera, *, recording_name, recording_path, frame_count) -> dict:
    """Each field of `StopRecordingResponse` but `corrupt_images` and `skipped_images`. `rows_per_camera` holds the rows of the strict read of each
    sidecar, or None for a sidecar that could not be read: then each statistic is NaN. A `missing` row is
    left out of each statistic. A value with no data is NaN (a float field that JSON gives as null); a
    fault is logged, never raised."""
    try:
        duration, rates, durations, ranges, mean_rate = _per_frame(rows_per_camera)
    except Exception:  # the stop request must not fail because of its statistics
        logger.exception("the stop statistics of %s could not be computed", recording_name)
        duration, rates, durations, ranges, mean_rate = None, [], [], [], math.nan
    return {
        "recording_name": recording_name,
        "recording_path": str(recording_path),
        "number_of_cameras": len(rows_per_camera),
        "number_of_frames": frame_count,
        "total_duration_sec": math.nan if duration is None else duration,
        "mean_framerate": mean_rate,
        "mean_inter_camera_sync_ms": _mean(ranges),
        "framerate_stats": _stats(rates),
        "frame_duration_stats": _stats(durations),
        "inter_camera_grab_range_ms_stats": _stats(ranges),
    }

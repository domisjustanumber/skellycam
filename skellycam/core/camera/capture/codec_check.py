"""The H.264 codec checks of full certify (specs/certify.md 3.6.2, "Full, each system: the H.264 codec checks";
ADR-G01A): which H.264 encoders and decode routes of the PyAV wheel work on this system, and how much they do.

The product uses no H.264 code today, so certify only records these answers. Each real open runs in a bounded child
(`bounded.in_child`), because a hardware encoder can hang (Q938). This file imports only numpy, `av` (in the
functions) and `bounded`, so that each of the stream children starts fast.
"""

import hashlib
import multiprocessing
import threading
import time
from fractions import Fraction

import numpy as np

from skellycam.core.camera.capture import bounded as capture_bounded
from skellycam.core.camera.capture.source import CaptureFailure

WIDTH, HEIGHT, RATE = 1920, 1080, 30
ENCODE_FRAMES, POSTHOC_FRAMES, WINDOW_FRAMES, CLIP_FRAMES = 30, 60, 60, 60
LONG_GOP = 30
POOL, STREAM_POOL = 8, 2
WARM_UP_FRAMES = 5  # before each window: the first frames of a new encoder are slow
NOISE_SD = 3  # not 8 as the JPEG rate rows: NVENC slows with the bit rate (3.6.2), 8 gives about 670 KiB a frame
STREAM_CAP = 16  # a cap, not a search: the NVENC limit of a GeForce card is 12
LATE_MAX = 1  # `h264_late_max`, as `quick_sync_late_max`: not calibrated
H264_LIMIT_S = 20.0  # the limit of each message of a child
START_WAIT_S = 15.0  # the most time that a stream child waits for the common start
LADDER, STEP_TICKS, STEP_STOP_S = (1, 2, 4, 8, 16), 20, 2.0
HARDWARE_CAPS = (1 << 18) | (1 << 19)  # AV_CODEC_CAP_HARDWARE | AV_CODEC_CAP_HYBRID

# The table of 3.6.2: (all-intra `gop_size`, constant-quality options). NVENC refuses `gop_size` 1 at the open (K4);
# AMF turns the IDR off with 0 (A8); VideoToolbox ignores 0 (P5).
SETTINGS = {
    "libx264": (1, {"crf": "23", "preset": "veryfast"}),
    "h264_nvenc": (0, {"rc": "constqp", "qp": "23", "i_qfactor": "1", "i_qoffset": "0"}),
    "h264_qsv": (1, {"flags": "+qscale", "global_quality": "2714", "i_qfactor": "1", "i_qoffset": "0"}),
    "h264_amf": (1, {"rc": "cqp", "qp_i": "23", "qp_p": "23"}),
    "h264_mf": (1, {"hw_encoding": "1", "rate_control": "quality", "quality": "70"}),
    "h264_d3d12va": (1, {"rc_mode": "CQP", "qp": "23"}),
    "h264_videotoolbox": (1, {"flags": "+qscale", "global_quality": "8850"}),
    "h264_vaapi": (1, {"rc_mode": "CQP", "qp": "23"}),
}


def settings(name: str) -> tuple[int, dict]:
    gop, options = SETTINGS.get(name, (1, {}))
    return gop, dict(options)


def frame_pool(count: int, width: int = WIDTH, height: int = HEIGHT) -> list:
    """NV12 frames: a horizontal ramp of 16 to 235 with a fixed noise; frame k is frame 0 moved right by 8 k pixels."""
    rng = np.random.default_rng(0)
    base = np.clip(np.linspace(16, 235, width)[None, :] + rng.normal(0, NOISE_SD, (height * 3 // 2, width)), 16, 235)
    base = base.astype(np.uint8)
    return [np.roll(base, 8 * k, axis=1) for k in range(count)]


def _h264_codecs(mode: str) -> list:
    import av

    h264, out = av.Codec("h264", "r").id, []
    for name in sorted(av.codecs_available):
        try:
            codec = av.Codec(name, mode)
        except Exception:  # a name of the other mode, or of no codec
            continue
        if codec.id == h264 and codec.name == name:
            out.append(codec)
    return out


def h264_encoders() -> list:
    """The candidate encoders of the wheel: no device call."""
    return [c.name for c in _h264_codecs("w")
            if "nv12" in [f.name for f in c.video_formats or ()] or c.hardware_configs]


def _device_types() -> set:
    from av.codec.hwaccel import hwdevices_available

    return set(hwdevices_available())


def h264_decode_routes() -> list:
    """`software`, the device types of the decoder `h264` that this FFmpeg can make, and the other H.264 decoders."""
    import av

    devices, routes = _device_types(), ["software"]
    for config in av.Codec("h264", "r").hardware_configs:
        kind = config.device_type.name
        if kind in devices and kind not in routes:
            routes.append(kind)
    return routes + [c.name for c in _h264_codecs("r") if c.name != "h264"]


class H264Encoder:
    """An H.264 encoder of the table of 3.6.2 at 1080p30. `encode(nv12)` gives the packets that came out."""

    def __init__(self, name: str, gop=None, width: int = WIDTH, height: int = HEIGHT, rate: int = RATE):
        import av
        from av.codec.hwaccel import HWAccel

        codec = av.Codec(name, "w")
        intra, options = settings(name)
        self.hardware = bool(codec.capabilities & HARDWARE_CAPS)
        self.upload = "nv12" not in [f.name for f in codec.video_formats or ()]
        hwaccel = None
        if self.upload:  # for example `h264_d3d12va`: PyAV uploads each frame to the device
            kinds = [c.device_type.name for c in codec.hardware_configs or () if c.device_type.name != "none"]
            if not kinds:
                raise ValueError(f"{name}: no nv12 input and no hardware configuration")
            hwaccel = HWAccel(kinds[0], allow_software_fallback=False)
        context = av.CodecContext.create(name, "w", hwaccel=hwaccel)
        context.width, context.height, context.pix_fmt = width, height, "nv12"
        context.time_base, context.framerate = Fraction(1, rate), Fraction(rate, 1)
        context.gop_size, context.max_b_frames = intra if gop is None else gop, 0
        context.options = options  # PyAV ignores an option that the encoder does not have
        context.open()
        self._av, self._context, self._pts = av, context, 0

    def encode(self, frame: np.ndarray) -> list:
        video = self._av.VideoFrame.from_ndarray(frame, format="nv12")
        video.pts, self._pts = self._pts, self._pts + 1
        return list(self._context.encode(video))

    def flush(self) -> list:
        return list(self._context.encode(None))


def open_h264_encoder(name: str, gop=None) -> H264Encoder:
    """`gop` None: all-intra; else that `gop_size`. Raises when the encoder does not open."""
    return H264Encoder(name, gop)


def _encode_frames(encoder, pool, count) -> tuple[list, int]:
    """(the packets, the frames given before the first packet)."""
    packets, held = [], None
    for k in range(count):
        got = encoder.encode(pool[k % len(pool)])
        if got and held is None:
            held = k
        packets += got
    packets += encoder.flush()
    return packets, count if held is None else held


def _software_frames(packets) -> list:
    import av

    context = av.CodecContext.create("h264", "r")
    frames = [f for p in packets for f in context.decode(p)]
    return frames + list(context.decode(None))


ENCODE_EMPTY = dict(works=False, hardware=None, upload=None, open_ms=None, held=None, packets=0, key_frames=0,
                    decoded=0, failure=None, exit_code=None)


def encode_check(name: str, pool, opener=None) -> dict:
    """The numbers of `system:h264-encode:<encoder>`. Never raises for the encoder."""
    out = dict(ENCODE_EMPTY)
    try:
        t0 = time.perf_counter()
        encoder = (opener or open_h264_encoder)(name)
        out.update(open_ms=round((time.perf_counter() - t0) * 1e3, 1), hardware=encoder.hardware,
                   upload=encoder.upload)
        packets, out["held"] = _encode_frames(encoder, pool, ENCODE_FRAMES)
        encoder = None  # release the session before the decode
        out.update(packets=len(packets), key_frames=sum(bool(p.is_keyframe) for p in packets),
                   decoded=len(_software_frames(packets)))
        out["works"] = out["packets"] == out["key_frames"] == out["decoded"] == ENCODE_FRAMES
        out["failure"] = None if out["works"] else "wrong-output"
    except Exception as error:
        out["failure"] = type(error).__name__
    return out


def posthoc_encode(name: str, mode: str, pool, opener=None) -> dict:
    """The numbers of `system:h264-posthoc:<encoder>:<mode>`: the encode only, not the open."""
    out = dict(frames=POSTHOC_FRAMES, seconds_per_minute=None, kb_per_frame=None, key_frames=None, failure=None)
    try:
        encoder = (opener or open_h264_encoder)(name, None if mode == "intra" else LONG_GOP)
        t0 = time.perf_counter()
        packets, _ = _encode_frames(encoder, pool, POSTHOC_FRAMES)
        elapsed = time.perf_counter() - t0
        out.update(seconds_per_minute=round(elapsed * 60 / (POSTHOC_FRAMES / RATE), 2),
                   kb_per_frame=round(sum(p.size for p in packets) / 1024 / max(1, len(packets)), 1),
                   key_frames=sum(bool(p.is_keyframe) for p in packets))
    except Exception as error:
        out["failure"] = type(error).__name__
    return out


def _encoders_in_child(names, posthoc, opener, sender) -> None:
    """The encode child: after each encoder a message `alive` with all results so far, then ("ok", results)."""
    pool, results = frame_pool(POOL), {}
    for name in names:
        result = {"encode": encode_check(name, pool, opener), "posthoc": None}
        if posthoc and result["encode"]["works"]:
            result["posthoc"] = {mode: posthoc_encode(name, mode, pool, opener) for mode in ("intra", "long-gop")}
        results[name] = result
        sender.send(("alive", dict(results)))
    sender.send(("ok", results))


def _each_in_child(stage, target, items, args, lost, *, limit_s, ignore_ctrl_c, stop) -> tuple[dict, str | None]:
    """`target(items, *args, sender)` in bounded children. A hang or a crash gives `lost(failure, exit_code)` to the
    item of that time, and a new child goes on with the next item. Returns (results, the class name of an error of
    the child, or None)."""
    results, todo = {}, list(items)
    while todo and not (stop and stop()):
        times = {}
        try:
            kind, value = capture_bounded.in_child(stage, f"the {stage} process", target, (tuple(todo), *args),
                                                   limit_s=limit_s, name=f"skellycam {stage}", times=times,
                                                   ignore_ctrl_c=ignore_ctrl_c)  # certify.md 9.3.1 rule 2
        except CaptureFailure as error:
            results.update(times.get("alive") or {})
            todo = [item for item in todo if item not in results]
            if todo:
                failure = "timed-out" if error.code == "hung" else "crashed"
                results[todo.pop(0)] = lost(failure, getattr(error, "exit_code", None))
            continue
        except Exception as error:  # the child did not start, or its answer is not a result
            return results, type(error).__name__
        if kind != "ok":
            return results, value
        results.update(value)
        break
    return results, None


def check_h264_encoders(names, *, posthoc: bool = True, limit_s: float = H264_LIMIT_S, opener=None,
                        ignore_ctrl_c: bool = False, stop=None) -> dict:
    """{name: {"encode": numbers, "posthoc": {"intra": numbers, "long-gop": numbers} or None}}, in the order of
    `names`. Never raises an `Exception`; opens no camera and writes no file."""
    def lost(failure, exit_code):
        return dict(encode=dict(ENCODE_EMPTY, failure=failure, exit_code=exit_code), posthoc=None)
    results, error = _each_in_child("h264 encode", _encoders_in_child, names, (posthoc, opener), lost,
                                    limit_s=limit_s, ignore_ctrl_c=ignore_ctrl_c, stop=stop)
    if error:
        results.update({name: lost(error, None) for name in names if name not in results})
    return {name: results[name] for name in names if name in results}


def paced_window(encoder, frames, rate, held, count, *, pending=0, clock=time.perf_counter, sleep=time.sleep,
                 cpu=time.process_time) -> dict:
    """Give `count` frames, frame k at `t0 + k / rate`, then flush. Frame k is late when its packet comes after
    `t0 + (k + held + 1) / rate`, or never. No frame is given 1 s after two times the window time. `pending`: the
    warm-up frames still in the encoder; their packets come first and do not count."""
    period, out_at, given, held_max, failure = 1.0 / rate, [], 0, 0, None
    c0, t0 = cpu(), clock()
    try:
        for k in range(count):
            if clock() - t0 > 2 * count * period + 1.0:
                break
            if (wait := t0 + k * period - clock()) > 0:
                sleep(wait)
            got = len(encoder.encode(frames[k % len(frames)]))
            skip, pending = min(pending, got), pending - min(pending, got)
            given += 1
            out_at += [clock()] * (got - skip)
            held_max = max(held_max, given - len(out_at))
        else:
            got = len(encoder.flush())
            out_at += [clock()] * (got - min(pending, got))
    except Exception as error:
        failure = type(error).__name__
    late = sum(1 for k in range(count) if k >= len(out_at) or out_at[k] > t0 + (k + held + 1) * period)
    return dict(late_frames=late, packets=len(out_at), held_max=held_max, failure=failure, cpu_s=cpu() - c0,
                elapsed_s=(out_at[-1] if out_at else clock()) - t0,
                latencies_ms=[round((out_at[k] - t0 - k * period) * 1e3, 2) for k in range(min(count, len(out_at)))])


def _wait_start(event, state, sender) -> bool:
    """Wait for the common start; a message `alive` each second keeps the child inside its limit."""
    deadline = time.monotonic() + START_WAIT_S
    sender.send(("alive", state))
    while not event.wait(1.0):
        if time.monotonic() > deadline:
            return False
        sender.send(("alive", state))
    return True


def _warm_up(encoder, pool) -> int:
    """Encode the warm-up frames; returns the count of them that are still in the encoder."""
    out = sum(len(encoder.encode(pool[k % len(pool)])) for k in range(WARM_UP_FRAMES))
    return WARM_UP_FRAMES - out


def _stream_in_child(name, held, opener, go30, go60, sender) -> None:
    """One stream child: open, the window `@30`, a new encoder, the window `@60`. Messages `alive` "opened", then
    ("ready", the answer of `@30`); then ("ok", answer)."""
    opener, pool = opener or open_h264_encoder, frame_pool(STREAM_POOL)
    answer = dict(opened=False, failure=None, w30=None, w60=None)
    try:
        encoder = opener(name)
    except Exception as error:
        sender.send(("ok", dict(answer, failure=type(error).__name__)))
        return
    answer["opened"] = True
    try:
        pending = _warm_up(encoder, pool)
    except Exception as error:  # counts as a stream lost in the window `@30`
        sender.send(("ok", dict(answer, failure=type(error).__name__)))
        return
    if not _wait_start(go30, "opened", sender):
        sender.send(("ok", dict(answer, failure="no-start")))
        return
    answer["w30"] = paced_window(encoder, pool, 30, held, WINDOW_FRAMES, pending=pending)
    encoder = None  # one session for each stream: release it before the next open
    try:
        encoder = opener(name)
        pending = _warm_up(encoder, pool)
    except Exception as error:
        sender.send(("ok", dict(answer, failure=type(error).__name__)))
        return
    if not _wait_start(go60, ("ready", answer["w30"]), sender):
        sender.send(("ok", dict(answer, failure="no-start")))
        return
    answer["w60"] = paced_window(encoder, pool, 60, held, WINDOW_FRAMES, pending=pending)
    sender.send(("ok", answer))


def _release(event, slots, threads, ready) -> None:
    deadline = time.monotonic() + START_WAIT_S
    while time.monotonic() < deadline and not all(ready(s) or not t.is_alive() for s, t in zip(slots, threads)):
        time.sleep(0.01)
    event.set()


def check_h264_streams(name: str, held: int, *, count: int = STREAM_CAP, limit_s: float = H264_LIMIT_S, opener=None,
                       ignore_ctrl_c: bool = False) -> dict:
    """The stream test of 3.6.2: `count` stream children, each its own process, as skellycam runs one process for
    each camera. Returns `stream_rows`. Never raises an `Exception`."""
    context = multiprocessing.get_context("spawn")  # an event of the context of the children
    go30, go60 = context.Event(), context.Event()
    slots = [{"times": {}} for _ in range(count)]

    def one(slot):
        try:
            kind, value = capture_bounded.in_child("h264 stream", "an H.264 stream process", _stream_in_child,
                                                   (name, held, opener, go30, go60), limit_s=limit_s,
                                                   name="skellycam h264 stream", times=slot["times"],
                                                   ignore_ctrl_c=ignore_ctrl_c)  # certify.md 9.3.1 rule 2
            slot["answer"] = value if kind == "ok" else dict(opened=False, failure=value, w30=None, w60=None)
        except CaptureFailure as error:
            state = slot["times"].get("alive")
            slot["answer"] = dict(opened=state is not None, failure="timed-out" if error.code == "hung" else "crashed",
                                  w30=state[1] if isinstance(state, tuple) else None, w60=None)
        except Exception as error:
            slot["answer"] = dict(opened=False, failure=type(error).__name__, w30=None, w60=None)

    threads = [threading.Thread(target=one, args=(slot,), name="certify h264 stream", daemon=True) for slot in slots]
    for thread in threads:
        thread.start()
    _release(go30, slots, threads, lambda slot: slot["times"].get("alive") is not None)
    _release(go60, slots, threads, lambda slot: isinstance(slot["times"].get("alive"), tuple))
    for thread in threads:
        thread.join()
    return stream_rows([slot["answer"] for slot in slots])


def _percentile(values, q):
    return round(float(np.percentile(values, q)), 1) if values else None


def _window_row(streams, key, rate) -> dict:
    seconds, windows = WINDOW_FRAMES / rate, [c[key] for c in streams if c[key] is not None]
    latencies = [x for w in windows for x in w["latencies_ms"]]
    failures = [c["failure"] if c[key] is None else c[key]["failure"] for c in streams]
    return dict(streams=len(streams), streams_kept=sum(w["late_frames"] <= LATE_MAX for w in windows),
                late_frames=sum(w["late_frames"] for w in windows) + WINDOW_FRAMES * (len(streams) - len(windows)),
                fps_out=round(sum(w["packets"] for w in windows) / max(w["elapsed_s"] for w in windows), 1)
                if windows else None,
                latency_ms_p50=_percentile(latencies, 50), latency_ms_p95=_percentile(latencies, 95),
                held_max=max((w["held_max"] for w in windows), default=None),
                cpu_cores=round(sum(w["cpu_s"] for w in windows) / seconds, 2) if windows else None,
                failure=next((f for f in failures if f), None))


def stream_rows(children) -> dict:
    """The numbers of `sessions`, `@30` and `@60` from the answers of the stream children. A child that opened ran
    the window `@30` or was lost in it; a child with an answer of `@30` ran `@60` or was lost in it."""
    opened = [c for c in children if c["opened"]]
    return {"sessions": dict(asked=len(children), opened=len(opened),
                             failure=next((c["failure"] for c in children if not c["opened"]), None)),
            "30": _window_row(opened, "w30", 30),
            "60": _window_row([c for c in opened if c["w30"] is not None], "w60", 60)}


def open_decoder(route: str):
    """A decoder context of a route; a hwaccel route has no software fallback."""
    import av
    from av.codec.hwaccel import HWAccel

    if route == "software":
        return av.CodecContext.create("h264", "r")
    if route in _device_types():
        return av.CodecContext.create("h264", "r", hwaccel=HWAccel(route, allow_software_fallback=False))
    return av.CodecContext.create(route, "r")


def _hardware_route(route: str) -> bool:
    import av

    if route == "software":
        return False
    return route in _device_types() or bool(av.Codec(route, "r").capabilities & HARDWARE_CAPS)


class _Stepper:
    """One decoder of the step test: `next()` gives the next frame of the clip, again from its start at its end."""

    def __init__(self, route, packets):
        self._context, self._packets, self._i, self._ready = open_decoder(route), packets, 0, []

    def next(self):
        tries = 0
        while not self._ready:
            tries += 1
            if tries > 2 * len(self._packets):
                raise RuntimeError("the decoder gives no frame")
            self._ready = list(self._context.decode(self._packets[self._i % len(self._packets)]))
            self._i += 1
        return self._ready.pop(0)


def decode_step(open_one, *, ladder=LADDER, ticks: int = STEP_TICKS, stop_s: float = STEP_STOP_S,
                clock=time.perf_counter) -> dict:
    """The ladder of 3.6.2: N decoders in one thread; a tick asks each for its next frame."""
    out = dict(streams_30=0, streams_60=0, streams_tested=None, tick_ms_p95=None, failure=None)
    decoders = []  # the decoders of the N before stay open: an open of a hardware decoder takes about 0.1 s
    for n in ladder:
        t0 = clock()
        try:
            decoders += [open_one() for _ in range(n - len(decoders))]
            for decoder in decoders:
                decoder.next()
            times = []
            for _ in range(ticks):
                t = clock()
                for decoder in decoders:
                    decoder.next()
                times.append(clock() - t)
        except Exception as error:
            out["failure"] = type(error).__name__
            break
        p95 = float(np.percentile(times, 95)) * 1e3
        out.update(streams_tested=n, tick_ms_p95=round(p95, 2))
        if p95 <= 1e3 / 60:
            out["streams_60"] = n
        if p95 > 1e3 / 30:
            break
        out["streams_30"] = n
        if clock() - t0 > stop_s:
            break
    return out


def _frame_hash(frame) -> bytes:
    return hashlib.blake2b(frame.to_ndarray(format="yuv420p").tobytes(), digest_size=16).digest()


DECODE_EMPTY = dict(works=False, hardware=None, open_ms=None, frames=0, frames_differ=0, fps=None, failure=None,
                    exit_code=None)


def decode_check(route: str, packets, reference) -> dict:
    """The numbers of `system:h264-decode:<route>`. Never raises for the route."""
    out = dict(DECODE_EMPTY)
    try:
        out["hardware"] = _hardware_route(route)
        t0 = time.perf_counter()
        context = open_decoder(route)
        out["open_ms"] = round((time.perf_counter() - t0) * 1e3, 1)
        t0 = time.perf_counter()
        frames = [f for p in packets for f in context.decode(p)] + list(context.decode(None))
        elapsed = time.perf_counter() - t0
        hashes = [_frame_hash(f) for f in frames]
        out.update(frames=len(frames), fps=round(len(frames) / elapsed, 1) if elapsed > 0 else None,
                   frames_differ=sum(a != b for a, b in zip(hashes, reference)) + abs(len(hashes) - len(reference)))
        if route in _device_types() and not context.is_hwaccel:  # PyAV drops a device that the decoder lacks
            out["failure"] = "software-fallback"
        elif out["frames"] != CLIP_FRAMES or out["frames_differ"]:
            out["failure"] = "wrong-output"
        else:
            out["works"] = True
    except Exception as error:
        out["failure"] = type(error).__name__
    return out


def _decode_in_child(routes, step, sender) -> None:
    """The decode child: the clip, then each route; a message `alive` after each route. ("error", class name) when
    the clip cannot be made."""
    try:
        packets, _ = _encode_frames(open_h264_encoder("libx264", LONG_GOP), frame_pool(POOL), CLIP_FRAMES)
        reference = [_frame_hash(f) for f in _software_frames(packets)]
    except Exception as error:
        sender.send(("error", type(error).__name__))
        return
    results = {}
    for route in routes:
        result = {"decode": decode_check(route, packets, reference), "step": None}
        if step and result["decode"]["works"]:
            result["step"] = decode_step(lambda: _Stepper(route, packets))
        results[route] = result
        sender.send(("alive", dict(results)))
    sender.send(("ok", results))


def check_h264_decode(routes, *, step: bool = True, limit_s: float = H264_LIMIT_S, ignore_ctrl_c: bool = False,
                      stop=None) -> dict:
    """{"clip_failure": None or a class name, "routes": {route: {"decode": numbers, "step": numbers or None}}}.
    Never raises an `Exception`; opens no camera and writes no file."""
    def lost(failure, exit_code):
        return dict(decode=dict(DECODE_EMPTY, failure=failure, exit_code=exit_code), step=None)
    results, error = _each_in_child("h264 decode", _decode_in_child, routes, (step,), lost, limit_s=limit_s,
                                    ignore_ctrl_c=ignore_ctrl_c, stop=stop)
    return dict(clip_failure=error, routes={route: results[route] for route in routes if route in results})

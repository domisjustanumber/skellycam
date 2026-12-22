"""The H.264 codec checks of full certify (specs/certify.md 3.6.2, "Full, each system: the H.264 codec checks";
ADR-G01A): which H.264 encoders and decode routes of the PyAV wheel work on this system, and how much they do.

The product uses no H.264 code today, so certify only records these answers. Each real open runs in a bounded child
(`bounded.in_child`), because a hardware encoder can hang (Q938). This file imports only numpy, `av` (in the
functions) and `bounded`, so that each of the stream children starts fast.
"""

import contextlib
import hashlib
import multiprocessing
import os
import platform
import stat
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
WARM_UP_MAX = 32  # the warm-up goes on until the first packet, to measure `held` in the stream child
NOISE_SD = 3  # not 8 as the JPEG rate rows: NVENC slows with the bit rate (3.6.2), 8 gives about 670 KiB a frame
STREAM_CAP = 16  # the most sessions: the NVENC limit of a GeForce card is 12
SEARCH_ROUNDS = 4  # the most windows at each rate in the search for the streams that keep up
LATE_MAX = 1  # `h264_late_max`, as `quick_sync_late_max`: not calibrated
H264_LIMIT_S = 20.0  # the limit of each message of a child
START_WAIT_S = 15.0  # the most time that the streams get to open, or to be ready for a window
POLL_S, IDLE_POLL_S = 0.002, 0.02  # a stream child looks for the start of its window, and for a new round
LADDER, STEP_TICKS, STEP_STOP_S = (1, 2, 4, 8, 16), 20, 2.0
HARDWARE_CAPS = (1 << 18) | (1 << 19)  # AV_CODEC_CAP_HARDWARE | AV_CODEC_CAP_HYBRID

# The table of 3.6.2 is also the list of the encoders that can be candidates: a name that is not in it is never opened.
# `h264_v4l2m2m` must never be in it: its open (`ff_v4l2_m2m_codec_init`) opens each `/dev/video*` node, cameras too.
# (all-intra `gop_size`, constant-quality options). NVENC refuses `gop_size` 1 at the open (K4);
# AMF turns the IDR off with 0 (A8); VideoToolbox ignores 0 (P5).
SETTINGS = {
    "libx264": (1, {"crf": "23", "preset": "veryfast", "sc_threshold": "0"}),  # no scene cut: a new noise each frame
    "h264_nvenc": (0, {"rc": "constqp", "qp": "23", "i_qfactor": "1", "i_qoffset": "0"}),
    "h264_qsv": (1, {"flags": "+qscale", "global_quality": "2714", "i_qfactor": "1", "i_qoffset": "0"}),
    "h264_amf": (1, {"rc": "cqp", "qp_i": "23", "qp_p": "23"}),
    "h264_mf": (1, {"hw_encoding": "1", "rate_control": "quality", "quality": "70"}),
    "h264_d3d12va": (1, {"rc_mode": "CQP", "qp": "23"}),
    "h264_videotoolbox": (1, {"flags": "+qscale", "global_quality": "8850"}),
    "h264_vaapi": (1, {"rc_mode": "CQP", "qp": "23"}),
}
# The device types of the decoder `h264` that can be routes. Not `drm` or `v4l2request`, which can find a video node
DECODE_DEVICES = ("cuda", "d3d11va", "d3d12va", "dxva2", "vaapi", "vdpau", "videotoolbox", "vulkan")
OTHER_DECODERS = ("h264_amf", "h264_cuvid", "h264_qsv")  # no `h264_v4l2m2m`, `h264_rkmpp`, `h264_mediacodec`
# Off Windows these reach libva, whose driver can open a video node (`libva-v4l2-request`); `vdpau` through
# `libvdpau-va-gl`. On Windows only the QSV names of them are candidates.
VA_NAMES = ("h264_qsv", "h264_vaapi", "mjpeg_qsv", "vaapi", "vdpau")
NOT_ON_WINDOWS = ("h264_vaapi", "vaapi", "vdpau")
KNOWN_VA_DRIVERS = ("iHD", "i965", "r600", "radeonsi", "nvidia", "d3d12")  # the GPU names of the DRM map of libva
# Kernel drivers whose libva map names are all in KNOWN_VA_DRIVERS and whose DRM name equals their sysfs bus name
# (3.6.2); not `nvidia`, whose DRM name is `nvidia-drm`
KNOWN_KERNEL_DRIVERS = ("amdgpu", "i915", "radeon", "xe")
DEV_DRI, SYS_DRM, SYS_DEV_CHAR = "/dev/dri", "/sys/class/drm", "/sys/dev/char"
AT_SECURE = 23


def _at_secure():
    """The flag `AT_SECURE` of the auxiliary vector, or None when it cannot be read: glibc `secure_getenv` then hides
    each variable from libva."""
    try:
        import ctypes

        getauxval = ctypes.CDLL(None).getauxval
        getauxval.restype, getauxval.argtypes = ctypes.c_ulong, [ctypes.c_ulong]
        return bool(getauxval(AT_SECURE))
    except Exception:
        return None


def _secure_mode() -> bool:
    if os.geteuid() != os.getuid() or os.getegid() != os.getgid():  # the fallback of libva without glibc
        return True
    if platform.system() == "Darwin":  # [NV] libva uses its own fallback there (3.6.2)
        return False
    return _at_secure() is not False


def _char_device(path: str) -> tuple:
    """(major, minor) of a character device, from `stat`: no open."""
    info = os.stat(path)
    if not stat.S_ISCHR(info.st_mode):
        raise OSError(f"{path} is not a character device")
    return os.major(info.st_rdev), os.minor(info.st_rdev)


def _render_nodes() -> list:
    """The numbers of `/dev/dri/renderD128` to `renderD135` that exist: a stat, no open."""
    return [n for n in range(128, 136) if os.path.exists(os.path.join(DEV_DRI, f"renderD{n}"))]


def _kernel_driver(node: int) -> str:
    """By the device number, not by the name: in a container `/sys/class/drm/renderD<n>` can be another device."""
    major, minor = _char_device(os.path.join(DEV_DRI, f"renderD{node}"))
    return os.path.basename(os.readlink(os.path.join(SYS_DEV_CHAR, f"{major}:{minor}", "device", "driver")))


def _nodes_known() -> bool:
    """FFmpeg skips a missing node, a `vgem` node and a node whose `drmGetVersion` fails, and uses the next one, so
    each node that exists must have a listed driver. A node that does not open stops FFmpeg with no driver (3.6.2)."""
    try:
        nodes = _render_nodes()
        return bool(nodes) and all(_kernel_driver(n) in KNOWN_KERNEL_DRIVERS for n in nodes)
    except Exception:
        return False


def va_rule() -> tuple[bool, bool]:
    """3.6.2 the VA driver rule, one answer for one plan, and one more for the Quick Sync rate rows: (for `vaapi`,
    `h264_vaapi`, `h264_qsv` and `mjpeg_qsv`, for `vdpau`). A set `LIBVA_DRIVER_NAME` wins, as in libva; with no name
    libva takes the name of the kernel driver of the node, and `vdpau` needs a listed name. Not used on Windows."""
    if platform.system() == "Windows" or _secure_mode():
        return False, False
    name = os.environ.get("LIBVA_DRIVER_NAME")
    if name is not None:
        return name in KNOWN_VA_DRIVERS, name in KNOWN_VA_DRIVERS
    return _nodes_known(), False


def _va_split(names: list, rule=None) -> tuple[list, list]:
    """(the candidates, the VA names of the wheel that the VA driver rule drops). `rule`: an answer of `va_rule()`."""
    if platform.system() == "Windows":
        return [n for n in names if n not in NOT_ON_WINDOWS], []
    if rule is None and any(n in VA_NAMES for n in names):
        rule = va_rule()
    dropped = [n for n in names if n in VA_NAMES and not rule[n == "vdpau"]]
    return [n for n in names if n not in dropped], dropped


def quick_sync_va_skipped() -> bool:
    """3.6.2: the wheel has `mjpeg_qsv` and the VA driver rule drops it, so the Quick Sync rate rows start no child.
    A wheel with no `mjpeg_qsv` (macOS) does not ask the rule: its open raises, as before."""
    import av

    return bool(_va_split([n for n in ("mjpeg_qsv",) if n in av.codecs_available])[1])


def settings(name: str) -> tuple[int, dict]:
    gop, options = SETTINGS.get(name, (1, {}))
    return gop, dict(options)


def frame_pool(count: int, width: int = WIDTH, height: int = HEIGHT) -> list:
    """NV12 frames: a horizontal ramp of 16 to 235 that moves right by 8 pixels a frame, and a new noise in each frame,
    as the sensor noise of a camera: a P-frame cannot copy the frame before it."""
    rng, ramp = np.random.default_rng(0), np.linspace(16, 235, width)
    return [np.clip(np.roll(ramp, 8 * k)[None, :] + rng.normal(0, NOISE_SD, (height * 3 // 2, width)), 16, 235)
            .astype(np.uint8) for k in range(count)]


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


def _wheel_encoders() -> list:
    return [c.name for c in _h264_codecs("w") if c.name in SETTINGS]


def h264_encoders(rule=None) -> list:
    """The encoders of the wheel that are in the table of 3.6.2 and pass the VA driver rule: no device call."""
    return _va_split(_wheel_encoders(), rule)[0]


def _device_types() -> set:
    from av.codec.hwaccel import hwdevices_available

    return set(hwdevices_available())


def _wheel_routes() -> list:
    import av

    devices, routes = _device_types(), ["software"]
    for config in av.Codec("h264", "r").hardware_configs:
        kind = config.device_type.name
        if kind in DECODE_DEVICES and kind in devices and kind not in routes:
            routes.append(kind)
    return routes + [c.name for c in _h264_codecs("r") if c.name in OTHER_DECODERS]


def h264_decode_routes(rule=None) -> list:
    """`software`, the device types of `DECODE_DEVICES` that the decoder `h264` has and this FFmpeg can make, and the
    other H.264 decoders of `OTHER_DECODERS` that the wheel has; each passes the VA driver rule."""
    return _va_split(_wheel_routes(), rule)[0]


def h264_va_skipped(rule=None) -> tuple:
    """(the encoders, the routes) of the wheel that the VA driver rule drops: they get `not-run` rows (3.6.2)."""
    encoders, routes = _wheel_encoders(), _wheel_routes()
    if rule is None and any(n in VA_NAMES for n in encoders + routes):
        rule = va_rule()
    return _va_split(encoders, rule)[1], _va_split(routes, rule)[1]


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
    out = dict(seconds_per_minute=None, kb_per_frame=None, key_frames=None, failure=None)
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


class Children:
    """The `times` of each bounded child of the H.264 rows, so that certify can kill each one at a stop and at the end
    of the rows (certify.md 9.3.1), and read the results that the children sent before a stop."""

    def __init__(self):
        self._lock, self._all, self._done, self.killed = threading.Lock(), [], {}, False

    def new(self, stage: str) -> dict:
        with self._lock:  # a child that starts after `kill` is killed at its start (`times["kill"]`)
            times = {"stage": stage, "kill": self.killed}
            self._all.append(times)
        return times

    def done(self, stage: str) -> dict:
        return self._done.setdefault(stage, {})

    def partial(self, stage: str) -> dict:
        """The results of a stage so far: the last message `alive` of each child, and the items that a child lost."""
        out = {}
        for times in [t for t in list(self._all) if t["stage"] == stage]:
            if isinstance(times.get("alive"), dict):
                out.update(times["alive"])
        return out | self.done(stage)

    def kill(self) -> None:
        with self._lock:
            self.killed = True
            every = list(self._all)
        for times in every:
            times["kill"] = True
            child = times.get("child")
            if child is not None:
                with contextlib.suppress(Exception):  # a child that ended or did not start
                    child.kill()


def _each_in_child(stage, target, items, args, lost, *, limit_s, ignore_ctrl_c, stop, children) -> tuple[dict, str | None]:
    """`target(items, *args, sender)` in bounded children. A hang or a crash gives `lost(failure, exit_code)` to the
    item of that time, and a new child goes on with the next item. Returns (results, the class name of an error of
    the child, or None)."""
    results, todo = children.done(stage), list(items)
    while todo and not (stop and stop()) and not children.killed:
        times = children.new(stage)
        try:
            kind, value = capture_bounded.in_child(stage, f"the {stage} process", target, (tuple(todo), *args),
                                                   limit_s=limit_s, name=f"skellycam {stage}", times=times,
                                                   ignore_ctrl_c=ignore_ctrl_c)  # certify.md 9.3.1 rule 2
        except CaptureFailure as error:
            results.update(times.get("alive") or {})
            todo = [item for item in todo if item not in results]
            if todo and not times["kill"]:
                failure = "timed-out" if error.code == "hung" else "crashed"
                results[todo.pop(0)] = lost(failure, getattr(error, "exit_code", None))
            continue
        except Exception as error:  # the child did not start, or its answer is not a result
            return dict(results), type(error).__name__
        if kind != "ok":
            results.update(times.get("alive") or {})
            return dict(results), value
        results.update(value)
        break
    return dict(results), None


def check_h264_encoders(names, *, posthoc: bool = True, limit_s: float = H264_LIMIT_S, opener=None,
                        ignore_ctrl_c: bool = False, stop=None, children=None) -> dict:
    """{name: {"encode": numbers, "posthoc": {"intra": numbers, "long-gop": numbers} or None}}, in the order of
    `names`. Never raises an `Exception`; opens no camera and writes no file."""
    def lost(failure, exit_code):
        return dict(encode=dict(ENCODE_EMPTY, failure=failure, exit_code=exit_code), posthoc=None)
    results, error = _each_in_child("h264 encode", _encoders_in_child, names, (posthoc, opener), lost,
                                    limit_s=limit_s, ignore_ctrl_c=ignore_ctrl_c, stop=stop,
                                    children=children or Children())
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


def _poll(condition, sender, state, every=POLL_S) -> None:
    """Wait for `condition()`; a message `alive` each second keeps the child inside its limit."""
    beat = time.monotonic()
    while not condition():
        time.sleep(every)
        if time.monotonic() - beat >= 1.0:
            sender.send(("alive", state))
            beat = time.monotonic()


def _warm_up(encoder, pool) -> tuple[int, int]:
    """Encode the warm-up frames, and more until the first packet (at most `WARM_UP_MAX`). Returns (`held`: the frames
    given before the first packet, the frames still in the encoder)."""
    given, out, held = 0, 0, None
    while given < WARM_UP_FRAMES or (held is None and given < WARM_UP_MAX):
        got = len(encoder.encode(pool[given % len(pool)]))
        if got and held is None:
            held = given
        given, out = given + 1, out + got
    return (given if held is None else held), given - out


def _stream_in_child(index, name, opener, plan, members, go, sender) -> None:
    """One stream child: open (the session test), then one window for each round of `plan` (round, rate) in which
    `members[index]` is set. A stream that is not a member holds no encoder. Messages `alive` ("opened",), then
    ("ready", round) and ("done", round, numbers) in each round; at the round -1 ("ok", None). ("ok", class name)
    when an open or a warm-up raises."""
    opener, pool = opener or open_h264_encoder, frame_pool(STREAM_POOL)
    try:
        encoder = opener(name)
    except Exception as error:
        sender.send(("ok", type(error).__name__))
        return
    state, seen = ("opened",), 0
    sender.send(("alive", state))
    while True:
        _poll(lambda: plan[0] != seen, sender, state, IDLE_POLL_S)
        seen, rate = plan[0], plan[1]
        if seen < 0:
            break
        if not members[index]:
            encoder = None
            continue
        try:
            encoder = encoder or opener(name)  # a window flushes its encoder, so each window opens a new one
            held, pending = _warm_up(encoder, pool)
        except Exception as error:
            sender.send(("ok", type(error).__name__))
            return
        state = ("ready", seen)
        sender.send(("alive", state))
        _poll(lambda: go.value == seen or plan[0] != seen, sender, state)
        if go.value == seen:
            state = ("done", seen, dict(paced_window(encoder, pool, rate, held, WINDOW_FRAMES, pending=pending),
                                        held=held))
            sender.send(("alive", state))
        encoder = None
    sender.send(("ok", None))


def _until(condition, seconds, stop=None) -> None:
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline and not (stop and stop()):
        time.sleep(0.01)


def search_streams(group, rate, run_round, stop=None) -> tuple[dict, int]:
    """The search of 3.6.2: a window of all `group`; while a stream is late, a window of fewer streams: at most the
    packets of the window before in one second divided by the rate, and at most 3/4 of the streams before. Returns (the row of the first window, the
    largest count of streams that all kept up, or 0)."""
    first, group = None, list(group)
    for _ in range(SEARCH_ROUNDS):
        if not group or (stop and stop()):
            break
        row, live = run_round(group, rate)
        first = first or row
        if row["streams_kept"] == len(group):
            return first, len(group)
        # 3/4: a stream can be late with enough frames a second in all (a latency of about one period)
        fewer = min(int((row["fps_out"] or 0) // rate), len(group) * 3 // 4)
        group = [i for i in group if i in live][:fewer]
    return first or window_row([], rate), 0


def check_h264_streams(name: str, *, count: int = STREAM_CAP, limit_s: float = H264_LIMIT_S, opener=None,
                       ignore_ctrl_c: bool = False, stop=None, children=None) -> dict:
    """The stream test of 3.6.2: `count` stream children, each its own process, as skellycam runs one process for
    each camera. Returns {"sessions", "30", "60"}. Never raises an `Exception`."""
    children = children or Children()
    context = multiprocessing.get_context("spawn")  # the shared plan of the children
    plan, members, go = context.Array("i", 2), context.Array("b", count), context.Value("i", 0)
    slots = [dict(times=children.new("h264 stream"), end=None) for _ in range(count)]

    def one(slot, index):
        try:
            kind, value = capture_bounded.in_child("h264 stream", "an H.264 stream process", _stream_in_child,
                                                   (index, name, opener, plan, members, go), limit_s=limit_s,
                                                   name="skellycam h264 stream", times=slot["times"],
                                                   ignore_ctrl_c=ignore_ctrl_c)  # certify.md 9.3.1 rule 2
            slot["end"] = value if kind == "ok" else "crashed"
        except CaptureFailure as error:
            slot["end"] = "timed-out" if error.code == "hung" else "crashed"
        except Exception as error:
            slot["end"] = type(error).__name__

    threads = [threading.Thread(target=one, args=(slot, i), name="certify h264 stream", daemon=True)
               for i, slot in enumerate(slots)]
    for thread in threads:
        thread.start()
    state = lambda i: slots[i]["times"].get("alive")  # noqa: E731
    live = lambda i: threads[i].is_alive()  # noqa: E731
    _until(lambda: all(state(i) is not None or not live(i) for i in range(count)), START_WAIT_S, stop)
    opened = [i for i in range(count) if state(i) is not None]
    closed = [slots[i]["end"] or "timed-out" for i in range(count) if state(i) is None]
    rounds = [0]

    def run_round(group, rate):
        rounds[0] += 1
        r = rounds[0]
        for i in range(count):
            members[i] = i in group
        plan[1], plan[0] = rate, r
        ready = lambda i: (state(i) or ("",))[0] in ("ready", "done") and state(i)[1] == r  # noqa: E731
        done = lambda i: (state(i) or ("",))[0] == "done" and state(i)[1] == r  # noqa: E731
        _until(lambda: all(ready(i) or not live(i) for i in group), START_WAIT_S, stop)
        go.value = r
        _until(lambda: all(done(i) or not live(i) for i in group), limit_s + 2 * WINDOW_FRAMES / rate + 2, stop)
        streams = [dict(window=state(i)[2] if done(i) else None,
                        failure=None if done(i) else slots[i]["end"] or "timed-out") for i in group]
        return window_row(streams, rate), [i for i in group if live(i)]

    try:
        row30, kept30 = search_streams(opened, 30, run_round, stop)
        row60, kept60 = search_streams([i for i in opened if live(i)][:kept30], 60, run_round, stop)
    finally:
        plan[0] = -1
        for thread in threads:
            thread.join(limit_s)
    return {"sessions": dict(opened=len(opened), failure=next((f for f in closed if f), None)),
            "30": dict(row30, streams_sustained=kept30), "60": dict(row60, streams_sustained=kept60)}


def _percentile(values, q):
    return round(float(np.percentile(values, q)), 1) if values else None


def window_row(streams, rate) -> dict:
    """The numbers of one window from its streams, each {"window": the numbers of `paced_window` or None (lost),
    "failure"}."""
    seconds, windows = WINDOW_FRAMES / rate, [s["window"] for s in streams if s["window"] is not None]
    latencies = [x for w in windows for x in w["latencies_ms"]]
    failures = [s["failure"] if s["window"] is None else s["window"]["failure"] for s in streams]
    return dict(streams=len(streams), streams_kept=sum(w["late_frames"] <= LATE_MAX for w in windows),
                late_frames=sum(w["late_frames"] for w in windows) + WINDOW_FRAMES * (len(streams) - len(windows)),
                fps_out=round(sum(w["packets"] for w in windows) / max(w["elapsed_s"] for w in windows), 1)
                if windows else None,
                latency_ms_p50=_percentile(latencies, 50), latency_ms_p95=_percentile(latencies, 95),
                held=max((w["held"] for w in windows), default=None),
                held_max=max((w["held_max"] for w in windows), default=None),
                cpu_cores=round(sum(w["cpu_s"] for w in windows) / seconds, 2) if windows else None,
                failure=next((f for f in failures if f), None))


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
                      stop=None, children=None) -> dict:
    """{"clip_failure": None or a class name, "routes": {route: {"decode": numbers, "step": numbers or None}}}.
    Never raises an `Exception`; opens no camera and writes no file."""
    def lost(failure, exit_code):
        return dict(decode=dict(DECODE_EMPTY, failure=failure, exit_code=exit_code), step=None)
    results, error = _each_in_child("h264 decode", _decode_in_child, routes, (step,), lost, limit_s=limit_s,
                                    ignore_ctrl_c=ignore_ctrl_c, stop=stop, children=children or Children())
    return dict(clip_failure=error, routes={route: results[route] for route in routes if route in results})

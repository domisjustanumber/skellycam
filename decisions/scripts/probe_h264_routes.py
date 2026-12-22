# script-purpose: local-study (the H.264 encoders and decode routes of the PyAV wheel on the development machine)
"""The probes behind ADR-G01A: what the PyAV wheel lists, which encoder opens with which settings, which decode route
gives the frames of the software decoder, whether NVENC and Quick Sync run in parallel threads of one process, and
what PyAV does with an option that an encoder does not have. It loads the GPU for a few seconds: run it through the
exclusive test lock. The output is the evidence file of ADR-G01A.

    uv run python decisions/scripts/probe_h264_routes.py
"""

import hashlib
import threading
import time
from fractions import Fraction

import av
import numpy as np
from av.codec.hwaccel import HWAccel, hwdevices_available

W, H = 1920, 1080
ALL_INTRA = {  # (gop_size, options): the probe values of the settings table of specs/certify.md 3.6.2
    "libx264": (1, {"crf": "23", "preset": "veryfast"}),
    "h264_nvenc": (0, {"rc": "constqp", "qp": "23", "i_qfactor": "1", "i_qoffset": "0"}),
    "h264_qsv": (1, {"flags": "+qscale", "global_quality": str(23 * 118), "i_qfactor": "1", "i_qoffset": "0"}),
    "h264_amf": (1, {"rc": "cqp", "qp_i": "23", "qp_p": "23"}),
    "h264_mf": (1, {"hw_encoding": "1", "rate_control": "quality", "quality": "70"}),
    "h264_d3d12va": (1, {"rc_mode": "CQP", "qp": "23"}),
}
rng = np.random.default_rng(0)
BASE = np.clip(np.linspace(16, 235, W)[None, :] + rng.normal(0, 8, (H * 3 // 2, W)), 16, 235).astype(np.uint8)
FRAMES = [np.roll(BASE, 8 * k, axis=1) for k in range(8)]


def context(name, gop, options, device=None):
    c = av.CodecContext.create(name, "w", hwaccel=HWAccel(device, allow_software_fallback=False) if device else None)
    c.width, c.height, c.pix_fmt = W, H, "nv12"
    c.time_base, c.framerate, c.gop_size, c.max_b_frames = Fraction(1, 30), Fraction(30, 1), gop, 0
    c.options = dict(options)
    c.open()
    return c


def encode(c, count):
    packets, held = [], None
    for k in range(count):
        frame = av.VideoFrame.from_ndarray(FRAMES[k % 8], format="nv12")
        frame.pts = k
        out = c.encode(frame)
        if out and held is None:
            held = k
        packets += out
    return packets + c.encode(None), held


def decoded(packets, route="software"):
    if route == "software":
        d = av.CodecContext.create("h264", "r")
    elif route in hwdevices_available():
        d = av.CodecContext.create("h264", "r", hwaccel=HWAccel(route, allow_software_fallback=False))
    else:
        d = av.CodecContext.create(route, "r")
    frames = [f for p in packets for f in d.decode(p)] + d.decode(None)
    return d, [hashlib.blake2b(f.to_ndarray(format="yuv420p").tobytes(), digest_size=16).digest() for f in frames]


def main():
    h264 = av.Codec("h264", "r").id
    names = sorted(av.codecs_available)
    print("PyAV", av.__version__, "FFmpeg", av.ffmpeg_version_info)
    print("encoders", [n for n in names if _is(n, "w", h264)])
    print("decoders", [n for n in names if _is(n, "r", h264)])
    print("hwdevices_available", hwdevices_available())
    print("configs of h264", sorted({c.device_type.name for c in av.Codec("h264", "r").hardware_configs if c.device_type}))
    for name, (gop, options) in ALL_INTRA.items():
        for device in (None, "d3d12va") if name == "h264_d3d12va" else (None,):
            try:
                t0 = time.perf_counter()
                packets, held = encode(context(name, gop, options, device), 30)
                print(name, device, f"{(time.perf_counter() - t0):.2f} s", "packets", len(packets),
                      "key", sum(p.is_keyframe for p in packets), "held", held, "decoded", len(decoded(packets)[1]))
            except Exception as error:
                print(name, device, "raised", type(error).__name__)
    clip, _ = encode(context("libx264", 30, ALL_INTRA["libx264"][1]), 60)
    _, reference = decoded(clip)
    for route in ["software", "cuda", "dxva2", "d3d11va", "d3d12va", "qsv", "amf", "h264_cuvid", "h264_qsv", "h264_amf"]:
        try:
            d, hashes = decoded(clip, route)
            print("decode", route, "is_hwaccel", d.is_hwaccel, "frames", len(hashes),
                  "differ", sum(a != b for a, b in zip(hashes, reference)))
        except Exception as error:
            print("decode", route, "raised", type(error).__name__)
    try:
        encode(context("libx264", 1, {"crf": "23", "made_up_option": "1"}), 2)
        print("an unknown option: no error")
    except Exception as error:
        print("an unknown option:", type(error).__name__)
    for name in ("h264_nvenc", "h264_qsv"):
        for threads in (1, 4, 8):
            print(name, "threads", threads, f"{threaded_fps(name, threads):.0f} frames/s in all")


def _is(name, mode, h264):
    try:
        codec = av.Codec(name, mode)
    except Exception:
        return False
    return codec.name == name and codec.id == h264


def threaded_fps(name, threads, seconds=2.0):
    contexts, counts = [context(name, *ALL_INTRA[name]) for _ in range(threads)], [0] * threads

    def work(i):
        t0, k = time.perf_counter(), 0
        while time.perf_counter() - t0 < seconds:
            frame = av.VideoFrame.from_ndarray(FRAMES[0], format="nv12")
            frame.pts, k = k, k + 1
            counts[i] += len(contexts[i].encode(frame))
    workers = [threading.Thread(target=work, args=(i,)) for i in range(threads)]
    t0 = time.perf_counter()
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    return sum(counts) / (time.perf_counter() - t0)


if __name__ == "__main__":
    main()

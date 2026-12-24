# script-purpose: local-study (the H.264 encode speed against the noise of the frames, ADR-G01A)
"""Encode 120 all-intra 1080p frames with the product encoder `codec_check.open_h264_encoder` for each noise level and
each encoder, and print the frames/s and the mean frame size. One process, one encoder at a time.

Run it under the exclusive test lock: `uv run python decisions/scripts/measure_h264_noise.py`.
"""

import time

import numpy as np

from skellycam.core.camera.capture import codec_check

for sd in (8, 4, 3, 2.5, 2, 1):
    rng = np.random.default_rng(0)
    base = np.clip(np.linspace(16, 235, 1920)[None, :] + rng.normal(0, sd, (1620, 1920)), 16, 235).astype(np.uint8)
    pool = [np.roll(base, 8 * k, axis=1) for k in range(8)]
    for name in ("h264_nvenc", "h264_qsv", "h264_mf", "libx264"):
        try:
            encoder = codec_check.open_h264_encoder(name)
        except Exception as error:
            print("sd", sd, name, "open raised", type(error).__name__, flush=True)
            continue
        t0 = time.perf_counter()
        packets, _ = codec_check._encode_frames(encoder, pool, 120)
        seconds = time.perf_counter() - t0
        encoder = None
        print("sd", sd, name, round(120 / seconds, 1), "frames/s",
              round(sum(p.size for p in packets) / 1024 / len(packets), 1), "KiB", flush=True)

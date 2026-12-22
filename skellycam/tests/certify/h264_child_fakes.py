"""Fake openers for the H.264 children of certify (specs/certify.md 3.6.2, T-CERT-551 and T-CERT-552). A `spawn`
child imports its target by name, so each fake is a function of this module. Each opener stands for
`codec_check.open_h264_encoder(name, gop)`; a name that no fake knows opens the real encoder."""

import os
import time

from skellycam.core.camera.capture import codec_check


class _Encoder:
    """Gives one packet for each frame at once, or hangs at the frame `hang_at`."""
    hardware, upload = False, False

    def __init__(self, hang_at=None):
        self.hang_at, self.given = hang_at, 0

    def encode(self, frame):
        if self.given == self.hang_at:
            time.sleep(60)
        self.given += 1
        return [b"p"]

    def flush(self):
        return []


def opener(name, gop=None):
    if name == "fake_hangs":
        time.sleep(60)
    if name == "fake_exits_3":
        os._exit(3)
    if name == "fake_raises":
        raise RuntimeError("a fake open error")
    if name == "fake_keeps_up":
        return _Encoder()
    if name == "fake_hangs_in_window":
        return _Encoder(hang_at=5)
    return codec_check.open_h264_encoder(name, gop)

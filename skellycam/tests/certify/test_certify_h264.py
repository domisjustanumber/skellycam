"""T-CERT-543 to T-CERT-550, T-CERT-554, T-CERT-555, a part of T-CERT-556, and T-CERT-557 to T-CERT-574: the H.264
codec checks of full (specs/certify.md 3.6.2, "Full, each system: the H.264 codec checks", ADR-G01A). The pure parts
of `codec_check` with fakes and a virtual clock, and the rows of a full run with fakes of the three product calls.
No test opens an encoder of a GPU, a camera or a file.
"""

import os
import platform
import threading
import time
from types import SimpleNamespace

import av
import av.codec.hwaccel
import numpy as np
import pytest

from skellycam.tests.capture.capture_session import capture_app
from skellycam.tests.certify.report_rules import assert_valid, assert_valid_report, camera_items
from skellycam.tests.certify.test_certify import CATALOG, RUN, by_name, good, labels, paths, product, run_with

CODEC = "skellycam.core.camera.capture.codec_check"
ENCODERS, ROUTES = ["h264_good", "h264_bad"], ["software", "route_bad"]
# before each fixture: the certify fixture replaces the two candidate lists with empty lists
REAL_LISTS = (product(CODEC).h264_encoders, product(CODEC).h264_decode_routes, product(CODEC).h264_va_skipped)
REAL_RULE = product(CODEC).va_rule
REAL_CALLS = (product(CODEC).check_h264_encoders, product(CODEC).check_h264_decode)


def names_of(encoders, routes):
    catalog = product(CATALOG)
    return ([n for e in encoders for n in catalog.h264_encoder_names(e)]
            + [n for r in routes for n in catalog.h264_route_names(r)])


def test_t_cert_543_the_candidates_come_from_the_wheel():
    """T-CERT-543: the encoders and the decode routes of the PyAV wheel of the test system."""
    h264 = av.Codec("h264", "r").id
    encoders = REAL_LISTS[0]()
    assert encoders == sorted(set(encoders)) and "libx264" in encoders and "h264" not in encoders, encoders
    for name in encoders:
        found = av.Codec(name, "w")
        assert name in av.codecs_available and found.id == h264 and found.name == name, name
        assert "nv12" in [f.name for f in found.video_formats or ()] or found.hardware_configs, name
    routes = REAL_LISTS[1]()
    assert routes[0] == "software" and len(routes) == len(set(routes)), routes
    configs = {c.device_type.name for c in av.Codec("h264", "r").hardware_configs}
    devices = set(av.codec.hwaccel.hwdevices_available())
    for route in routes[1:]:
        if route in configs:
            assert route in devices, route
        else:
            found = av.Codec(route, "r")
            assert found.id == h264 and found.name == route and route != "h264", route


def fake_codec(name, formats=("nv12",), kinds=()):
    configs = [SimpleNamespace(device_type=SimpleNamespace(name=kind)) for kind in kinds]
    return SimpleNamespace(name=name, video_formats=[SimpleNamespace(name=f) for f in formats],
                           hardware_configs=configs)


EVERY = (["h264_qsv", "h264_vaapi", "libx264"], ["software", "cuda", "vaapi", "vdpau", "h264_cuvid", "h264_qsv"])
SAFE = (["libx264"], ["software", "cuda", "h264_cuvid"])
SKIPPED = (["h264_qsv", "h264_vaapi"], ["vaapi", "vdpau", "h264_qsv"])


def va_wheel(monkeypatch):
    """A wheel with each VA name, and `lists(system, name, ...)`: (the candidates, the skipped names) with the system,
    `LIBVA_DRIVER_NAME`, the ids (euid, uid, egid, gid), `AT_SECURE` and the render nodes {number: kernel driver or
    OSError} faked. No test reads the real environment, `/dev` or `/sys`."""
    codec = product(CODEC)
    wheel = {"w": [fake_codec("h264_qsv"), fake_codec("h264_vaapi", formats=(), kinds=("vaapi",)), fake_codec("libx264")],
             "r": [fake_codec("h264"), fake_codec("h264_cuvid"), fake_codec("h264_qsv")]}
    monkeypatch.setattr(codec, "_h264_codecs", lambda mode: wheel[mode])
    monkeypatch.setattr(codec, "_device_types", lambda: {"cuda", "drm", "qsv", "vaapi", "vdpau"})
    monkeypatch.setattr(codec, "va_rule", REAL_RULE)  # the certify fixture fakes it
    monkeypatch.setattr(av, "Codec", lambda name, mode: fake_codec(name, kinds=("cuda", "vaapi", "vdpau", "drm")))

    def lists(system, name, ids=(1000, 1000, 1000, 1000), secure=False, nodes=None):
        monkeypatch.setattr(platform, "system", lambda: system)
        for call, value in zip(("geteuid", "getuid", "getegid", "getgid"), ids):
            monkeypatch.setattr(codec.os, call, lambda value=value: value, raising=False)
        monkeypatch.setattr(codec, "_at_secure", lambda: secure)
        nodes = nodes or {}
        monkeypatch.setattr(codec, "_render_nodes", lambda: sorted(nodes))

        def driver(node):
            if isinstance(nodes[node], Exception):
                raise nodes[node]
            return nodes[node]
        monkeypatch.setattr(codec, "_kernel_driver", driver)
        if name is None:
            monkeypatch.delenv("LIBVA_DRIVER_NAME", raising=False)
        else:
            monkeypatch.setenv("LIBVA_DRIVER_NAME", name)
        return (REAL_LISTS[0](), REAL_LISTS[1]()), REAL_LISTS[2]()
    return lists


def test_t_cert_554_no_candidate_scans_the_video_nodes(monkeypatch):
    """T-CERT-554: a wheel that lists `h264_v4l2m2m` and other names outside the table of 3.6.2 gives none of them.
    `ff_v4l2_m2m_codec_init` opens each `/dev/video*` node, cameras too; the `drm` and `v4l2request` device types are
    not on the list either."""
    codec = product(CODEC)
    wheel = {"w": [fake_codec("h264_nvenc"), fake_codec("h264_rkmpp"), fake_codec("h264_v4l2m2m"),
                   fake_codec("h264_vulkan", formats=(), kinds=("vulkan",)), fake_codec("libx264")],
             "r": [fake_codec("h264"), fake_codec("h264_cuvid"), fake_codec("h264_mediacodec"),
                   fake_codec("h264_rkmpp"), fake_codec("h264_v4l2m2m")]}
    monkeypatch.setattr(codec, "_h264_codecs", lambda mode: wheel[mode])
    monkeypatch.setattr(codec, "_device_types", lambda: {"cuda", "drm", "v4l2request", "vaapi"})
    monkeypatch.setattr(av, "Codec", lambda name, mode: fake_codec(name, kinds=("drm", "v4l2request", "cuda")))
    assert REAL_LISTS[0]() == ["h264_nvenc", "libx264"]
    assert REAL_LISTS[1]() == ["software", "cuda", "h264_cuvid"]
    lists = va_wheel(monkeypatch)
    for system in ("Linux", "FreeBSD"):
        for name in ("iHD", "i965", "r600", "radeonsi", "nvidia", "d3d12"):
            assert lists(system, name) == (EVERY, ([], [])), (system, name)
        for name in (None, "v4l2_request", "pvr", "IHD", ""):
            assert lists(system, name) == (SAFE, SKIPPED), (system, name)
    for ids in ((0, 1000, 1000, 1000), (1000, 1000, 0, 1000)):  # libva hides the name from a setuid or setgid program
        assert lists("Linux", "iHD", ids=ids) == (SAFE, SKIPPED), ids
    assert lists("Linux", "iHD", secure=True) == (SAFE, SKIPPED)  # glibc `secure_getenv`: for example file capabilities
    assert lists("Linux", "iHD", secure=None) == (SAFE, SKIPPED)  # the flag cannot be read
    assert lists("Darwin", "iHD", secure=None) == (EVERY, ([], []))  # no glibc: libva looks only at the ids
    assert lists("Darwin", "iHD", secure=None, ids=(1000, 1000, 0, 1000)) == (SAFE, SKIPPED)
    for name in (None, "iHD", "v4l2_request"):
        assert lists("Windows", name, secure=True) == (
            (["h264_qsv", "libx264"], ["software", "cuda", "h264_cuvid", "h264_qsv"]), ([], [])), name


def test_t_cert_544_the_settings_and_the_frame_pool():
    """T-CERT-544: the table of 3.6.2, and the frames of the pool."""
    codec = product(CODEC)
    assert codec.settings("libx264") == (1, {"crf": "23", "preset": "veryfast", "sc_threshold": "0"})
    assert codec.settings("h264_nvenc") == (0, {"rc": "constqp", "qp": "23", "i_qfactor": "1", "i_qoffset": "0"})
    assert codec.settings("h264_qsv") == (1, {"flags": "+qscale", "global_quality": "2714", "i_qfactor": "1",
                                              "i_qoffset": "0"})
    assert codec.settings("h264_amf") == (1, {"rc": "cqp", "qp_i": "23", "qp_p": "23"})
    assert codec.settings("h264_mf") == (1, {"hw_encoding": "1", "rate_control": "quality", "quality": "70"})
    assert codec.settings("h264_d3d12va") == (1, {"rc_mode": "CQP", "qp": "23"})
    assert codec.settings("h264_videotoolbox") == (1, {"flags": "+qscale", "global_quality": "8850"})
    assert codec.settings("h264_vaapi") == (1, {"rc_mode": "CQP", "qp": "23"})
    assert codec.settings("h264_v4l2m2m") == (1, {})
    assert codec.settings("h264_other") == (1, {})
    pool = codec.frame_pool(3)
    assert len(pool) == 3 and all(f.shape == (1620, 1920) and f.dtype == np.uint8 for f in pool)
    assert all(f.min() >= 16 and f.max() <= 235 for f in pool)
    for k, frame in enumerate(pool[1:], 1):  # each frame its own noise: no frame is the one before it moved
        moved = np.roll(pool[k - 1], 8, axis=1).astype(int)
        assert np.abs(frame.astype(int) - moved).mean() > codec.NOISE_SD, k
        assert abs(float(frame.mean(axis=0)[8 * k + 200]) - float(pool[0].mean(axis=0)[200])) < 1.5, k


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(0.0, seconds)


class FakeEncoder:
    """Holds `held` frames; each call takes `call_s` (or `slow` for the frame indices of `slow_at`); raises at
    `raise_at`."""

    def __init__(self, clock, held=0, call_s=0.001, slow_at=(), slow_s=0.0, raise_at=None):
        self.clock, self.held, self.call_s, self.slow_at, self.slow_s = clock, held, call_s, slow_at, slow_s
        self.raise_at, self.given, self.out = raise_at, 0, 0

    def encode(self, frame):
        k = self.given
        if k == self.raise_at:
            raise RuntimeError("a fake encode error")
        self.clock.now += self.slow_s if k in self.slow_at else self.call_s
        self.given += 1
        ready = max(0, self.given - self.held - self.out)
        self.out += ready
        return ["p"] * ready

    def flush(self):
        rest = self.given - self.out
        self.out = self.given
        return ["p"] * rest


def window(encoder, clock, held, count=60, rate=30, pending=0):
    return product(CODEC).paced_window(encoder, [np.zeros(1)], rate, held, count, pending=pending, clock=clock,
                                       sleep=clock.sleep, cpu=lambda: 0.0)


def test_t_cert_545_the_paced_window():
    """T-CERT-545: the late rule `t0 + (k + held + 1) / rate`, the latency from the due time, `held_max`, a raise and
    the stop time."""
    clock = Clock()
    on_time = window(FakeEncoder(clock), clock, 0)
    assert (on_time["late_frames"], on_time["packets"], on_time["held_max"], on_time["failure"]) == (0, 60, 0, None)
    assert len(on_time["latencies_ms"]) == 60 and max(on_time["latencies_ms"]) == pytest.approx(1.0, abs=0.01)
    clock = Clock()
    holds = window(FakeEncoder(clock, held=2), clock, 2)
    assert (holds["late_frames"], holds["packets"], holds["held_max"]) == (0, 60, 2), holds
    clock = Clock()
    late = window(FakeEncoder(clock, held=2), clock, 0)  # the encode row said 0, so the held frames are late
    assert late["late_frames"] > 0, late
    clock = Clock()
    slow = window(FakeEncoder(clock, slow_at={10, 20}, slow_s=0.05), clock, 0)  # one late frame each
    assert slow["late_frames"] == 2 and slow["failure"] is None, slow
    clock = Clock()
    raised = window(FakeEncoder(clock, raise_at=30), clock, 0)
    assert raised["failure"] == "RuntimeError" and raised["late_frames"] == 30, raised
    clock = Clock()
    stopped = window(FakeEncoder(clock, call_s=0.1), clock, 0)  # 60 calls of 0.1 s: the stop at 2 * 2 s + 1 s
    assert stopped["packets"] < 60 and stopped["late_frames"] >= 60 - stopped["packets"], stopped
    assert clock.now - 100.0 < 5.0 + 0.2, clock.now
    clock = Clock()
    encoder = FakeEncoder(clock, held=2)
    encoder.given = 2  # 2 warm-up frames still in the encoder: the first 2 packets are theirs
    warm = window(encoder, clock, 2, pending=2)
    assert (warm["late_frames"], warm["packets"]) == (0, 60), warm
    assert warm["elapsed_s"] == pytest.approx(59 / 30 + 0.001), warm


class FakeDecoder:
    def __init__(self, clock, frame_s, raise_at=None, open_s=0.0):
        self.clock, self.frame_s, self.raise_at, self.count = clock, frame_s, raise_at, 0
        clock.now += open_s

    def next(self):
        if self.count == self.raise_at:
            raise ValueError("a fake decode error")
        self.count += 1
        self.clock.now += self.frame_s


def step(frame_s, raise_at=None, open_s=0.0):
    clock = Clock()
    return product(CODEC).decode_step(lambda: FakeDecoder(clock, frame_s, raise_at, open_s), clock=clock)


def test_t_cert_546_the_decode_ladder():
    """T-CERT-546: N 1, 2, 4, 8, 16; N holds at a rate when the p95 of the tick is at most one period."""
    fast = step(0.001)  # 16 decoders: 16 ms a tick
    assert (fast["streams_30"], fast["streams_60"], fast["streams_tested"], fast["failure"]) == (16, 16, 16, None)
    assert fast["tick_ms_p95"] == pytest.approx(16.0, abs=0.01), fast
    middle = step(0.003)  # 4: 12 ms, 8: 24 ms, 16: 48 ms
    assert (middle["streams_30"], middle["streams_60"], middle["streams_tested"]) == (8, 4, 16), middle
    slow = step(0.05)  # N 1 does not hold at 30 fps
    assert (slow["streams_30"], slow["streams_60"], slow["streams_tested"]) == (0, 0, 1), slow
    late = step(0.0101)  # 2: 20 ms a tick, 4: 40 ms: the ladder stops after 4
    assert (late["streams_30"], late["streams_60"], late["streams_tested"]) == (2, 1, 4), late
    long = step(0.001, open_s=0.6)  # 8: 4 new opens, 2.4 s, more than 2 s: the ladder stops after that step
    assert (long["streams_30"], long["streams_tested"]) == (8, 8), long
    raised = step(0.001, raise_at=5)
    assert raised["failure"] == "ValueError" and raised["streams_tested"] is None, raised


def kept(late=0, packets=60, elapsed_s=2.0, held=1):
    return dict(late_frames=late, packets=packets, held_max=1, held=held, latencies_ms=[5.0] * packets, cpu_s=0.5,
                failure=None, elapsed_s=elapsed_s)


def test_t_cert_547_the_window_row():
    """T-CERT-547: four streams of one window: kept up, late, lost with a hang, kept up with a held frame more."""
    streams = [dict(window=kept(), failure=None), dict(window=kept(late=4, elapsed_s=1.5), failure=None),
               dict(window=None, failure="timed-out"), dict(window=kept(held=3), failure=None)]
    row = product(CODEC).window_row(streams, 30)
    assert (row["streams"], row["streams_kept"], row["late_frames"], row["failure"]) == (4, 2, 4 + 60, "timed-out"), row
    assert row["fps_out"] == pytest.approx(180 / 2.0) and row["latency_ms_p50"] == 5.0, row
    assert (row["held"], row["held_max"]) == (3, 1) and row["cpu_cores"] == pytest.approx(1.5 / 2.0), row
    empty = product(CODEC).window_row([], 60)
    assert (empty["streams"], empty["streams_kept"], empty["fps_out"], empty["failure"]) == (0, 0, None, None), empty


def capacity_rounds(fps_limit, lost=(), late_above=None):
    """A fake `run_round`: the encoder gives at most `fps_limit` frames a second over all streams; a stream of `lost`
    is lost in the first window; with more than `late_above` streams each stream is late with each frame on time."""
    groups = []

    def run_round(group, rate):
        groups.append(list(group))
        dead = set(lost) if len(groups) == 1 else set()
        each = min(rate, fps_limit / (len(group) - len(dead & set(group))))
        on_time = each >= rate and (late_above is None or len(group) <= late_above)
        streams = [dict(window=None, failure="crashed") if i in dead else
                   dict(window=kept(late=0 if on_time else 60, packets=60, elapsed_s=60 / each), failure=None)
                   for i in group]
        return product(CODEC).window_row(streams, rate), [i for i in group if i not in dead]
    return run_round, groups


def test_t_cert_559_the_search_for_the_streams_that_keep_up():
    """T-CERT-559: the search of 3.6.2 (S4a): all streams, then at most the frames a second over the rate; and the
    `held` that a stream measures itself in its warm-up (S4d)."""
    codec = product(CODEC)
    run_round, groups = capacity_rounds(482)  # NVENC at 1080p60 [ADR-G01A]
    row, sustained = codec.search_streams(list(range(12)), 60, run_round)
    assert (sustained, [len(g) for g in groups]) == (8, [12, 8]), groups
    assert (row["streams"], row["streams_kept"]) == (12, 0), row
    run_round, groups = capacity_rounds(10_000)
    assert codec.search_streams(list(range(16)), 30, run_round)[1] == 16 and len(groups) == 1
    run_round, groups = capacity_rounds(1)
    assert codec.search_streams(list(range(16)), 30, run_round)[1] == 0 and len(groups) == 1  # 1 fps: no round of 0
    run_round, groups = capacity_rounds(482, lost=(0, 1))
    row, sustained = codec.search_streams(list(range(12)), 60, run_round)
    assert sustained == 8 and 0 not in groups[1] and 1 not in groups[1] and row["failure"] == "crashed", groups
    assert codec.search_streams([], 60, run_round)[1] == 0
    run_round, groups = capacity_rounds(65)  # 3 streams at 30: 65 // 30 = 2
    assert codec.search_streams(list(range(3)), 30, run_round)[1] == 2 and len(groups) == 2
    run_round, groups = capacity_rounds(10_000, late_above=9)  # as `h264_mf` at 1080p60: 12, then 3/4 of 12
    assert codec.search_streams(list(range(12)), 60, run_round)[1] == 9 and [len(g) for g in groups] == [12, 9]
    run_round, groups = capacity_rounds(10_000, late_above=1)
    assert codec.search_streams(list(range(12)), 60, run_round)[1] == 0 and len(groups) == codec.SEARCH_ROUNDS
    clock = Clock()
    assert codec._warm_up(FakeEncoder(clock, held=2), [np.zeros(1)]) == (2, 2)
    assert codec._warm_up(FakeEncoder(clock, held=16), [np.zeros(1)]) == (16, 16)
    assert codec._warm_up(FakeEncoder(clock, held=40), [np.zeros(1)]) == (codec.WARM_UP_MAX, codec.WARM_UP_MAX)


@pytest.mark.parametrize("name", ["media-foundation", "v4l2", "avfoundation"])
def test_t_cert_548_the_plan(monkeypatch, tmp_path, name):
    """T-CERT-548: full lists the rows as the last rows; quick lists none; the seconds."""
    catalog, run, codec = product(CATALOG), product(RUN), product(CODEC)
    monkeypatch.setattr(product("skellycam.core.camera.identity"), "system_backend", lambda: name)
    monkeypatch.setattr(codec, "h264_encoders", lambda rule=None: list(ENCODERS))
    monkeypatch.setattr(codec, "h264_decode_routes", lambda rule=None: list(ROUTES))
    full = run.plan("full", devices=[], checks_path=tmp_path / "c.json")
    checks = full["details"]["checks"]
    space = checks.index(catalog.RECORDING_SPACE)  # with no camera: no camera row and no disk row
    assert checks[space + 1:space + 1 + 16] == names_of(ENCODERS, ROUTES), checks
    assert catalog.h264_encoder_names("x") == [
        "system:h264-encode:x", "system:h264-posthoc:x:intra", "system:h264-posthoc:x:long-gop",
        "system:h264-sessions:x", "system:h264-realtime:x@30", "system:h264-realtime:x@60"]
    assert catalog.h264_route_names("y") == ["system:h264-decode:y", "system:h264-decode-step:y"]
    assert full["total"] == len(checks)
    quick = run.plan("quick", devices=[], checks_path=tmp_path / "c.json")
    assert not [n for n in quick["details"]["checks"] if "h264" in n]
    base = catalog.seconds_estimate("full", 0, 0)
    assert full["seconds_estimate"] == base + catalog.H264_START_SECONDS + 2 * catalog.H264_ENCODER_SECONDS \
        + 2 * catalog.H264_ROUTE_SECONDS
    assert catalog.seconds_estimate("full", 0, 0, codecs=((), ())) == base
    assert catalog.h264_seconds((["e"] * 20, ["r"] * 20)) == catalog.H264_TOTAL_SECONDS == 180
    monkeypatch.setattr(codec, "h264_encoders", lambda rule=None: [])
    monkeypatch.setattr(codec, "h264_decode_routes", lambda rule=None: [])
    empty = run.plan("full", devices=[], checks_path=tmp_path / "c.json")
    assert not [n for n in empty["details"]["checks"] if "h264" in n] and empty["seconds_estimate"] == base


ENCODE_OK = dict(works=True, hardware=True, upload=False, open_ms=150.0, held=2, packets=30, key_frames=30,
                 decoded=30, failure=None, exit_code=None)
ENCODE_BAD = dict(ENCODE_OK, works=False, open_ms=None, held=None, packets=0, key_frames=0, decoded=0,
                  failure="UnknownError")
POSTHOC = dict(seconds_per_minute=4.2, kb_per_frame=180.5, key_frames=60, failure=None)
WINDOW = dict(streams=12, streams_kept=12, streams_sustained=12, late_frames=0, fps_out=360.0, latency_ms_p50=8.0,
              latency_ms_p95=40.0, held=2, held_max=2, cpu_cores=0.4, failure=None)
STREAMS = {"sessions": dict(opened=12, failure="UnknownError"), "30": WINDOW,
           "60": dict(WINDOW, streams_kept=0, streams_sustained=8, late_frames=300, failure="timed-out")}
DECODE_OK = dict(works=True, hardware=False, open_ms=5.0, frames=60, frames_differ=0, fps=800.0, failure=None,
                 exit_code=None)
DECODE_BAD = dict(DECODE_OK, works=False, frames=0, fps=None, failure="software-fallback")
STEP = dict(streams_30=16, streams_60=8, streams_tested=16, tick_ms_p95=20.0, failure=None)


@pytest.fixture
def fakes(monkeypatch):
    codec, calls = product(CODEC), {"encoders": [], "streams": [], "decode": []}
    monkeypatch.setattr(codec, "h264_encoders", lambda rule=None: list(ENCODERS))
    monkeypatch.setattr(codec, "h264_decode_routes", lambda rule=None: list(ROUTES))
    state = {"clip": None, "gate": None, "started": None}

    def encoders(names, **kwargs):
        calls["encoders"].append(list(names))
        return {name: dict(encode=ENCODE_OK, posthoc={"intra": POSTHOC, "long-gop": dict(POSTHOC, key_frames=2)})
                if name == "h264_good" else dict(encode=ENCODE_BAD, posthoc=None) for name in names}

    def streams(name, **kwargs):
        calls["streams"].append(name)
        if state["started"] is not None:
            state["started"].set()
            state["gate"].wait(30)
        return STREAMS

    def decode(routes, **kwargs):
        calls["decode"].append(list(routes))
        if state["clip"]:  # the clip of a second child failed: the routes before it keep their answers
            return dict(clip_failure=state["clip"], routes={"software": dict(decode=DECODE_OK, step=STEP)})
        return dict(clip_failure=None, routes={r: dict(decode=DECODE_OK, step=STEP) if r == "software"
                                               else dict(decode=DECODE_BAD, step=None) for r in routes})
    monkeypatch.setattr(codec, "check_h264_encoders", encoders)
    monkeypatch.setattr(codec, "check_h264_streams", streams)
    monkeypatch.setattr(codec, "check_h264_decode", decode)
    return calls, state


def without_works(numbers):
    return {k: v for k, v in numbers.items() if k not in ("works", "failure", "exit_code")}


def full_no_camera(tmp_path, **options):
    (tmp_path / "recordings").mkdir(parents=True, exist_ok=True)
    return product(RUN).run("full", devices=[], **paths(tmp_path), **options)


def test_t_cert_549_the_rows_of_a_full_run(tmp_path, fakes):
    """T-CERT-549: `record-only` rows with the numbers of the fakes, a failure as the reason and its facts
    (report-format.md 5.8 rules 3 and 9), `codec-not-working` for the rows of an encoder or route that does not work,
    no summary item; then a run in which the clip of a second decode child raised."""
    calls, state = fakes
    report = full_no_camera(tmp_path)
    assert_valid(report)
    rows = by_name(report)
    h264 = [n for n in rows if ":h264-" in n]
    assert h264 == names_of(ENCODERS, ROUTES), h264
    assert not [rows[n] for n in h264 if "module" in rows[n]]
    good = {n: rows[n] for n in product(CATALOG).h264_encoder_names("h264_good")}
    sessions, at_60 = good["system:h264-sessions:h264_good"], good["system:h264-realtime:h264_good@60"]
    assert all(r["result"] == "record-only" for r in good.values()), good
    assert [n for n, r in good.items() if r["reason"] is not None] == [sessions["name"], at_60["name"]], good
    assert good["system:h264-encode:h264_good"]["numbers"] == without_works(ENCODE_OK)
    assert good["system:h264-posthoc:h264_good:intra"]["numbers"] == without_works(POSTHOC)
    assert good["system:h264-posthoc:h264_good:long-gop"]["numbers"] == without_works(dict(POSTHOC, key_frames=2))
    assert (sessions["reason"], sessions["numbers"], sessions["facts"]) == ("raised", dict(opened=12),
                                                                          {"error": "UnknownError"}), sessions
    assert good["system:h264-realtime:h264_good@30"]["numbers"] == without_works(WINDOW)
    assert (at_60["reason"], at_60["numbers"]) == ("timed-out", without_works(STREAMS["60"])), at_60
    bad = product(CATALOG).h264_encoder_names("h264_bad")
    assert (rows[bad[0]]["result"], rows[bad[0]]["reason"], rows[bad[0]]["numbers"], rows[bad[0]]["facts"]) == (
        "record-only", "raised", without_works(ENCODE_BAD), {"error": "UnknownError"}), rows[bad[0]]
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "codec-not-working") for n in bad[1:])
    assert calls["streams"] == ["h264_good"], calls
    assert rows["system:h264-decode:software"]["numbers"] == without_works(DECODE_OK)
    assert rows["system:h264-decode-step:software"]["numbers"] == without_works(STEP)
    fallback = rows["system:h264-decode:route_bad"]
    assert (fallback["reason"], fallback["numbers"]) == ("software-fallback", without_works(DECODE_BAD)), fallback
    assert "facts" not in fallback, fallback
    assert (rows["system:h264-decode-step:route_bad"]["result"],
            rows["system:h264-decode-step:route_bad"]["reason"]) == ("not-run", "codec-not-working")
    assert not [item for item in report.get("summary", []) if "h264" in str(item)]
    state["clip"] = "RuntimeError"
    report = full_no_camera(tmp_path / "second")
    assert_valid(report)
    rows = by_name(report)
    assert rows["system:h264-decode:software"]["numbers"] == without_works(DECODE_OK)  # L1: the answer stays
    for name in names_of([], ["route_bad"]):
        assert (rows[name]["result"], rows[name]["reason"]) == ("not-run", "codec-not-working"), rows[name]
        assert rows[name]["facts"] == {"error": "RuntimeError"}, rows[name]


@pytest.mark.alone  # Q1584: a bound of 1.5 s of real time
def test_t_cert_555_the_rows_come_after_the_camera_session(monkeypatch, tmp_path, fakes):
    """T-CERT-555: the H.264 rows run after the camera session has ended, so a slow H.264 part takes no time from
    the session limit (report-format.md 5.6 rule 5), and they come after the camera rows in the report."""
    calls, _ = fakes
    codec, session_host, events = product(CODEC), product("skellycam.core.certify.session_host"), []
    slow_encoders = codec.check_h264_encoders

    def encoders(names, **kwargs):
        events.append("h264")
        time.sleep(3.0)
        return slow_encoders(names, **kwargs)
    real_drive = session_host._drive

    def drive(session, rows, reporter, stops, deadline, *args, **kwargs):
        events.append(("session", deadline - time.monotonic()))
        try:
            return real_drive(session, rows, reporter, stops, deadline, *args, **kwargs)
        finally:
            events.append("session-end")
    monkeypatch.setattr(codec, "check_h264_encoders", encoders)
    monkeypatch.setattr(session_host, "_drive", drive)
    limit = 60.0
    with capture_app(monkeypatch, [good()]) as app:
        report = run_with(app, tmp_path, level="full", budget_s=limit)
    assert_valid(report)
    assert [e if isinstance(e, str) else e[0] for e in events] == ["session", "session-end", "h264"], events
    assert events[0][1] > limit - 1.5, f"the session got {events[0][1]:.1f} s of {limit:.0f} s"
    names = [check["name"] for check in report["checks"]]
    label = labels(app.factory.device_infos())[0]
    camera = [i for i, name in enumerate(names) if name.startswith(label + ":")]
    h264 = [i for i, name in enumerate(names) if ":h264-" in name]
    assert camera and h264 and min(h264) > max(camera), names
    assert by_name(report)["system:h264-encode:h264_good"]["result"] == "record-only"


@pytest.mark.alone  # Q1584: a bound of 2 s of real time
def test_t_cert_550_a_cancel_and_a_refused_run(monkeypatch, tmp_path, fakes):
    """T-CERT-550: a cancel while the fake stream test runs; a refused run."""
    calls, state = fakes
    state["gate"], state["started"] = threading.Event(), threading.Event()
    cancel, when = threading.Event(), {}

    def cancel_in_the_streams():
        state["started"].wait(30)
        when["cancel"] = time.monotonic()
        cancel.set()
    threading.Thread(target=cancel_in_the_streams, daemon=True).start()
    try:
        report = full_no_camera(tmp_path, cancel=cancel)
        seconds = time.monotonic() - when["cancel"]
    finally:
        state["gate"].set()
    rows = by_name(report)
    catalog = product(CATALOG)
    done = catalog.h264_encoder_names("h264_good")[:3] + catalog.h264_encoder_names("h264_bad")
    assert all(rows[n]["reason"] in (None, "raised", "codec-not-working") for n in done), [rows[n] for n in done]
    rest = [n for n in names_of(ENCODERS, ROUTES) if n not in done]
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "cancelled") for n in rest), [rows[n] for n in rest]
    assert seconds < 2.0, f"the run returned {seconds:.2f} s after the cancel"
    calls["encoders"].clear()
    monkeypatch.setattr(product(RUN), "_group_open", lambda: True)
    report = full_no_camera(tmp_path / "refused")
    rows = by_name(report)
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "cameras-busy")
               for n in names_of(ENCODERS, ROUTES))
    assert not calls["encoders"]


@pytest.mark.alone  # Q1584: a bound of 3 s of real time
def test_t_cert_557_the_time_limit_of_the_h264_rows(monkeypatch, tmp_path, fakes):
    """T-CERT-557: at the end of the time of the H.264 rows the rows that ended keep their results, the rows of the
    stream test that runs are `record-only` `timed-out`, and the rows that did not begin are `not-run`
    `codec-time-up`. The run goes on."""
    _, state = fakes
    state["gate"], state["started"] = threading.Event(), threading.Event()
    monkeypatch.setattr(product(RUN), "H264_TOTAL_S", 1.0)
    t0 = time.monotonic()
    try:
        report = full_no_camera(tmp_path)
    finally:
        state["gate"].set()
    assert time.monotonic() - t0 < 1.0 + 3.0
    assert_valid(report)
    rows, catalog = by_name(report), product(CATALOG)
    good = catalog.h264_encoder_names("h264_good")
    assert all(rows[n]["reason"] is None for n in good[:3]), [rows[n] for n in good[:3]]
    assert all((rows[n]["result"], rows[n]["reason"]) == ("record-only", "timed-out") for n in good[3:])
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "codec-time-up") for n in names_of([], ROUTES))


def test_t_cert_558_a_crash_and_a_class_name_give_a_reason_and_facts():
    """T-CERT-558: report-format.md 5.8 rules 3 and 9 for the H.264 rows: no class name in the numbers."""
    run, facts = product(RUN), product("skellycam.core.certify.facts")
    crashed = facts.with_facts(run._record("x", dict(ENCODE_EMPTY_OF(), failure="crashed", exit_code=3)))
    assert (crashed["reason"], crashed["facts"]) == ("crashed", {"exit_code": 3}), crashed
    assert "failure" not in crashed["numbers"] and "exit_code" not in crashed["numbers"], crashed
    raised = facts.with_facts(run._record("x", dict(POSTHOC, failure="OSError")))
    assert (raised["reason"], raised["facts"]) == ("raised", {"error": "OSError"}), raised
    assert "failure" not in raised["numbers"], raised
    wrong = facts.with_facts(run._record("x", dict(ENCODE_EMPTY_OF(), failure="wrong-output")))
    assert (wrong["reason"], "facts" in wrong) == ("wrong-output", False), wrong


def ENCODE_EMPTY_OF():  # noqa: N802
    return dict(product(CODEC).ENCODE_EMPTY)


@pytest.mark.alone  # Q1584: a bound of 2 s of real time
def test_t_cert_560_a_cancel_in_the_encode_part_keeps_the_encoders_that_ended(monkeypatch, tmp_path, fakes):
    """T-CERT-560: the encoders that the encode child ended before a cancel keep their rows (L2)."""
    gate, started, cancel = threading.Event(), threading.Event(), threading.Event()

    def encoders(names, children=None, **kwargs):
        children.done("h264 encode")["h264_good"] = dict(encode=ENCODE_OK, posthoc={"intra": POSTHOC,
                                                                                    "long-gop": POSTHOC})
        started.set()
        gate.wait(30)
        return {}
    monkeypatch.setattr(product(CODEC), "check_h264_encoders", encoders)

    def cancel_in_the_encoders():
        started.wait(30)
        cancel.set()
    threading.Thread(target=cancel_in_the_encoders, daemon=True).start()
    try:
        report = full_no_camera(tmp_path, cancel=cancel)
    finally:
        gate.set()
    rows, catalog = by_name(report), product(CATALOG)
    good, bad = catalog.h264_encoder_names("h264_good"), catalog.h264_encoder_names("h264_bad")
    assert rows[good[0]]["numbers"] == without_works(ENCODE_OK) and rows[good[1]]["reason"] is None, rows[good[0]]
    assert all(rows[n]["reason"] == "cancelled" for n in good[3:] + bad + names_of([], ROUTES))


def test_t_cert_556_no_child_starts_after_the_kill():
    """T-CERT-556 (the second part): after `Children.kill()` a product call starts no child and gives no answer."""
    codec = product(CODEC)
    children = codec.Children()
    children.kill()
    assert REAL_CALLS[0](["libx264"], children=children) == {}
    assert REAL_CALLS[1](["software"], children=children) == dict(clip_failure=None, routes={})
    assert children.new("h264 stream")["kill"] is True


def full_with_a_camera(monkeypatch, tmp_path, **options):
    """A full run (or a run of the level in `options`) with one fake camera whose gate checks pass (as T-CERT-47), and
    the record of checked models."""
    with capture_app(monkeypatch, [good()]) as app:
        label = labels(app.factory.device_infos())[0]
        report = run_with(app, tmp_path, **{"level": "full", **options})
    record = product("skellycam.core.camera.capture.camera_checks").read_rows(tmp_path / "camera_checks.json")
    return report, by_name(report), label, label.rsplit(".", 1)[0], record


def phase_g_calls(monkeypatch, events):
    phase_g = product("skellycam.core.certify.phase_g")
    real = phase_g._phase_g

    def recorded(*args, **kwargs):
        events.append("phase-g")
        return real(*args, **kwargs)
    monkeypatch.setattr(phase_g, "_phase_g", recorded)


def test_t_cert_561_a_raise_in_the_h264_rows_changes_no_camera_row(monkeypatch, tmp_path, fakes):
    """T-CERT-561: the H.264 rows run after phase G and the gate rows; a raise in them gives each H.264 row
    `not-run` `raised`, and each camera row, `:units` row and gate row, the restore of the cameras and the record
    stay."""
    codec, events = product(CODEC), []
    phase_g_calls(monkeypatch, events)

    class Raises:
        def __init__(self):
            events.append("h264")
            raise RuntimeError("a fake fault of the H.264 rows")
    monkeypatch.setattr(codec, "Children", Raises)
    report, rows, label, model, record = full_with_a_camera(monkeypatch, tmp_path)
    assert_valid(report)
    assert events == ["phase-g", "h264"], events
    assert (rows[f"{label}:opens"]["result"], rows[f"{model}:gate"]["result"]) == ("pass", "pass")
    assert rows[f"{model}:units"]["result"] == "record-only"
    h264 = names_of(ENCODERS, ROUTES)
    assert all((rows[n]["result"], rows[n]["reason"], rows[n].get("facts")) == ("not-run", "raised",
                                                                              {"error": "RuntimeError"})
               for n in h264), [rows[n] for n in h264]
    names = [check["name"] for check in report["checks"]]
    assert min(names.index(n) for n in h264) > names.index(f"{model}:gate"), names
    assert record, "the record of checked models was not written"


@pytest.mark.alone  # Q1584: a wait of real time for the work thread
def test_t_cert_562_an_interrupt_in_the_h264_rows_kills_their_children(monkeypatch, tmp_path, fakes,
                                                                     no_progress_gap):
    """T-CERT-562: a `KeyboardInterrupt` of the progress callable at a stream row goes to the caller after phase G;
    `_h264` kills its children, and its work thread starts no other part."""
    calls, state = fakes
    state["gate"], state["started"] = threading.Event(), threading.Event()
    codec, events, kills = product(CODEC), [], []
    phase_g_calls(monkeypatch, events)

    class Recorded(codec.Children):
        def kill(self):
            kills.append(True)
            super().kill()
    monkeypatch.setattr(codec, "Children", Recorded)

    def progress(message):
        if (message["step"] or {}).get("name", "").startswith("system:h264-realtime"):
            raise KeyboardInterrupt
    try:
        with pytest.raises(KeyboardInterrupt):
            full_with_a_camera(monkeypatch, tmp_path, progress=progress)
    finally:
        state["gate"].set()
    assert events == ["phase-g"] and kills, (events, kills)
    for thread in [t for t in threading.enumerate() if t.name == "certify h264"]:
        thread.join(5)
        assert not thread.is_alive()
    assert calls["decode"] == [], calls


@pytest.mark.alone  # Q1584: a cancel in a wait of real time
def test_t_cert_563_a_cancel_in_the_h264_rows_keeps_the_camera_rows(monkeypatch, tmp_path, fakes):
    """T-CERT-563 (N1): a cancel while the fake stream test runs. The camera rows, the `:units` row, the gate rows and
    the summary item keep their results; the H.264 rows that did not end are `not-run` `cancelled` and the reasons
    have `cancelled` [U Q1675]; the cancel came only in the H.264 rows, so the record is written as for a run with no
    cancel: one row of the model with its summary item and its gate rows (2.5 [U Q1670], ADR-7KYE)."""
    _, state = fakes
    state["gate"], state["started"] = threading.Event(), threading.Event()
    cancel = threading.Event()

    def cancel_in_the_streams():
        state["started"].wait(60)
        cancel.set()
    threading.Thread(target=cancel_in_the_streams, daemon=True).start()
    try:
        report, rows, label, model, record = full_with_a_camera(monkeypatch, tmp_path, cancel=cancel)
    finally:
        state["gate"].set()
    assert_valid(report)
    assert (rows[f"{label}:opens"]["result"], rows[f"{model}:gate"]["result"]) == ("pass", "pass")
    assert rows[f"{model}:units"]["result"] == "record-only"
    assert [item["result"] for item in camera_items(report)] == ["pass"]
    good_rows = product(CATALOG).h264_encoder_names("h264_good")
    assert all(rows[n]["reason"] is None for n in good_rows[:3])
    rest = good_rows[3:] + names_of([], ROUTES)
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "cancelled") for n in rest), [rows[n] for n in rest]
    assert "cancelled" in report["evidence"]["reasons"]
    models = [r for r in record if r["device"] != "pipeline"]
    assert len(models) == 1, record
    gate = {step: rows[f"{model}:gate:{step}"]["result"] for step in product(CATALOG).GATE_STEPS}
    assert (models[0]["level"], models[0]["item"], {k: models[0]["gate"][k] for k in gate}) == ("full", "pass", gate)


def cancel_at(cancel, events, name):
    """A stand-in for the product function `name` that sets the cancel first: phase G and `system:disk` do not read
    the cancel, so the run sees it first at the end of the camera part (3.6.2)."""
    module_name, function = name.rsplit(".", 1)
    module = product(module_name)
    real = getattr(module, function)

    def wrapped(*args, **kwargs):
        events.append(function)
        cancel.set()
        return real(*args, **kwargs)
    return module, function, wrapped


def assert_camera_part_cancelled(report, record, calls):
    """2.5 [U Q1702]: a cancel of the camera part: no H.264 call, each H.264 row `not-run` `cancelled`, no record."""
    rows = by_name(report)
    h264 = names_of(ENCODERS, ROUTES)
    assert calls["encoders"] == [] and calls["decode"] == [], calls
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "cancelled") for n in h264), [rows[n] for n in h264]
    assert "cancelled" in report["evidence"]["reasons"], report["evidence"]
    assert record == [], record


def test_t_cert_566_a_cancel_in_a_camera_check_writes_no_record(monkeypatch, tmp_path, fakes):
    """T-CERT-566: 2.5 [U Q1702] holds for a cancel during a camera check, also with the H.264 rows planned."""
    calls, _ = fakes
    cancel, seen = threading.Event(), []

    def progress(message):
        name = (message["step"] or {}).get("name") or ""
        if name.endswith(":opens") and not cancel.is_set():
            seen.append(name)
            cancel.set()
    report, _, _, _, record = full_with_a_camera(monkeypatch, tmp_path, progress=progress, cancel=cancel)
    assert seen, "the progress named no open step"
    assert_valid_report(report)  # a cancelled full run: the known exception of open-work.md
    assert_camera_part_cancelled(report, record, calls)


@pytest.mark.parametrize("step", ["skellycam.core.certify.disk.disk_row", "skellycam.core.certify.phase_g._phase_g"])
def test_t_cert_567_a_cancel_in_the_disk_check_or_phase_g_writes_no_record(monkeypatch, tmp_path, fakes, step):
    """T-CERT-567: the run reads the stop once more at the end of the camera part (3.6.2), so a cancel in
    `system:disk` or in phase G is a cancel of the camera part: Q1702 holds (2.5, ADR-7KYE, ADR-HP1T)."""
    calls, _ = fakes
    cancel, events = threading.Event(), []
    monkeypatch.setattr(*cancel_at(cancel, events, step))
    report, rows, label, model, record = full_with_a_camera(monkeypatch, tmp_path, cancel=cancel)
    assert events == [step.rsplit(".", 1)[1]], events
    assert_valid_report(report)  # a cancel in `system:disk` stops before the computed rows
    assert rows[f"{label}:opens"]["result"] == "pass"
    assert_camera_part_cancelled(report, record, calls)


def test_t_cert_567_a_cancel_in_phase_g_of_quick_writes_no_record(monkeypatch, tmp_path):
    """T-CERT-567 (quick): the end of the camera part is also in quick, which has no H.264 row (3.6.2)."""
    cancel, events = threading.Event(), []
    monkeypatch.setattr(*cancel_at(cancel, events, "skellycam.core.certify.phase_g._phase_g"))
    report, rows, label, _, record = full_with_a_camera(monkeypatch, tmp_path, level="quick", cancel=cancel)
    assert events == ["_phase_g"] and rows[f"{label}:opens"]["result"] == "pass", events
    assert "cancelled" in report["evidence"]["reasons"], report["evidence"]
    assert record == [], record


@pytest.mark.alone  # Q1584: a cancel in a wait of real time
@pytest.mark.parametrize("both", [False, True])
def test_t_cert_568_an_abandon_in_the_h264_rows_writes_no_record(monkeypatch, tmp_path, fakes, both):
    """T-CERT-568: an abandon in the H.264 rows keeps Q1702 (2.5); with a cancel and an abandon the abandon wins
    (C 2.4)."""
    _, state = fakes
    state["gate"], state["started"] = threading.Event(), threading.Event()
    cancel, abandon = threading.Event(), threading.Event()

    def stop_in_the_streams():
        state["started"].wait(60)
        if both:
            cancel.set()
        abandon.set()
    threading.Thread(target=stop_in_the_streams, daemon=True).start()
    try:
        report, rows, _, _, record = full_with_a_camera(monkeypatch, tmp_path, cancel=cancel, abandon=abandon)
    finally:
        state["gate"].set()
    rest = product(CATALOG).h264_encoder_names("h264_good")[3:] + names_of([], ROUTES)
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "cancelled") for n in rest), [rows[n] for n in rest]
    assert "cancelled" in report["evidence"]["reasons"]
    assert record == [], record


def interrupted_with_a_camera(monkeypatch, tmp_path, progress):
    """The run of `full_with_a_camera` with a `wedged_out` set, which a `KeyboardInterrupt` ends. Returns (the set,
    the IDs of the real cameras, the record)."""
    held = set()
    with capture_app(monkeypatch, [good()]) as app:
        cameras = {device.camera_id for device in app.factory.device_infos() if not device.virtual}
        with pytest.raises(KeyboardInterrupt):
            run_with(app, tmp_path, level="full", progress=progress, wedged_out=held)
    record = product("skellycam.core.camera.capture.camera_checks").read_rows(tmp_path / "camera_checks.json")
    return held, cameras, record


def test_t_cert_569_an_interrupt_after_the_restore_marks_no_camera(monkeypatch, tmp_path, fakes):
    """T-CERT-569: 2.4 [U Q1672]: a `KeyboardInterrupt` of the progress callable in the H.264 rows comes after phase G
    restored the camera, so `wedged_out` gets no camera; the children are killed; no record (ADR-7KYE item 7)."""
    calls, state = fakes
    state["gate"], state["started"] = threading.Event(), threading.Event()
    codec, events, kills = product(CODEC), [], []
    phase_g_calls(monkeypatch, events)

    class Recorded(codec.Children):
        def kill(self):
            kills.append(True)
            super().kill()
    monkeypatch.setattr(codec, "Children", Recorded)

    def progress(message):
        if (message["step"] or {}).get("name", "").startswith("system:h264-realtime"):
            raise KeyboardInterrupt
    try:
        held, cameras, record = interrupted_with_a_camera(monkeypatch, tmp_path, progress)
    finally:
        state["gate"].set()
    assert events == ["phase-g"] and kills and cameras, (events, kills, cameras)
    assert calls["decode"] == [], calls
    assert record == [], record
    assert held == set(), f"{len(held & cameras)} restored camera(s) marked never to open again"


@pytest.mark.parametrize("where", ["disk", "phase-g", "_usb_controller_items", "_codec_items"])
def test_t_cert_570_an_interrupt_before_the_end_of_phase_g_marks_the_cameras(monkeypatch, tmp_path, fakes, where):
    """T-CERT-570: 2.4 [U Q1604]: an interrupt before phase G (at the step `system:disk`), inside it (after its work,
    before it returns), or after it and before the end of the camera part (in the summary items) still marks each
    camera of the run."""
    catalog, phase_g, check_rows = (product(CATALOG), product("skellycam.core.certify.phase_g"),
                                    product("skellycam.core.certify.check_rows"))
    seen = []
    if where.startswith("_"):
        def items(*args, **kwargs):
            seen.append(where)
            raise KeyboardInterrupt
        monkeypatch.setattr(check_rows, where, items)

    def progress(message):
        if where == "disk" and (message["step"] or {}).get("name") == catalog.DISK:
            seen.append(where)
            raise KeyboardInterrupt
    if where == "phase-g":
        real = phase_g._phase_g

        def interrupted(*args, **kwargs):
            real(*args, **kwargs)
            seen.append(where)
            raise KeyboardInterrupt
        monkeypatch.setattr(phase_g, "_phase_g", interrupted)
    held, cameras, _ = interrupted_with_a_camera(monkeypatch, tmp_path, progress)
    assert seen == [where], seen
    assert cameras and held == cameras, (len(held), len(cameras))


@pytest.mark.parametrize("abandoned", [None, "interrupt", "kill"])
def test_t_cert_571_a_camera_that_the_run_found_wedged_stays_marked(monkeypatch, tmp_path, fakes, abandoned):
    """T-CERT-571: 2.4 [U Q1616, Q1672]: after a clean session with a `camera-wedged`, a `stalled` and an unclosed
    camera (the stand-ins of T-CERT-368), an interrupt in the H.264 rows marks exactly these three; with `abandon` set
    before the interrupt, or between the two adds of the IDs (at the kill step), each camera."""
    gate_tests = product("skellycam.tests.certify.test_certify_gate")
    identity, session_host = product("skellycam.core.camera.identity"), product("skellycam.core.certify.session_host")
    roles = gate_tests.ROLES
    devices = [gate_tests._camera(role, vendor_id=0xFEED, product_id=n + 1) for n, role in enumerate(roles)]
    names = dict(zip(roles, (label for label, _, _ in identity.camera_units(devices, gate_tests.BACKEND, ()))))

    def drive(session, rows, *args, **kwargs):
        gate_tests.opens(rows, names, [r for r in roles if r != "stalled"])
        gate_tests.opens(rows, names, ["stalled"], "fail", "stalled")
        return gate_tests.driven(None, True, dict(
            touched=list(names.values()), unclosed=[names["unclosed"]],
            release={names["wedged"]: "camera-wedged", names["not_restored"]: "camera-not-restored",
                     names["unclosed"]: "camera-not-restored"}))
    monkeypatch.setattr(session_host, "_ThreadSession", gate_tests.StandInSession)
    monkeypatch.setattr(session_host, "_drive", drive)
    abandon, held, seen, run_module = threading.Event(), set(), [], product(RUN)
    real_kill = run_module._kill_detection

    def kill_with_an_abandon(state):
        if abandoned == "kill":
            abandon.set()
        real_kill(state)
    monkeypatch.setattr(run_module, "_kill_detection", kill_with_an_abandon)

    def progress(message):
        if (message["step"] or {}).get("name", "").startswith("system:h264-"):
            seen.append(True)
            if abandoned == "interrupt":
                abandon.set()
            raise KeyboardInterrupt
    (tmp_path / "recordings").mkdir()
    with pytest.raises(KeyboardInterrupt):
        product(RUN).run("full", progress=progress, devices=devices, manager=object(), abandon=abandon,
                         wedged_out=held, **paths(tmp_path))
    assert seen
    role_of = {device.camera_id: role for device, role in zip(devices, roles)}
    expected = set(roles) if abandoned else {"wedged", "stalled", "unclosed"}
    assert {role_of[camera_id] for camera_id in held} == expected


def test_t_cert_571_an_opencv_camera_that_the_block_found_wedged_stays_marked(monkeypatch, tmp_path, fakes):
    """T-CERT-571 (the OpenCV block): its cleanup row `camera-wedged` joins the state before the end of the camera part,
    so an interrupt in the H.264 rows still marks that camera, and not the healthy one (2.4, 10.8)."""
    opencv_block = product("skellycam.core.certify.opencv_block")
    gate_tests = product("skellycam.tests.certify.test_certify_gate")
    wedged, healthy = (gate_tests._camera(f"o{n}", vendor_id=0xFEED, product_id=n + 1) for n in range(2))
    monkeypatch.setattr(opencv_block, "_opencv_camera", lambda unit, *args: (
        "ended", None, ["camera-wedged"] if unit["device"].camera_id == wedged.camera_id else []))
    held, seen = set(), []

    def progress(message):
        if (message["step"] or {}).get("name", "").startswith("system:h264-"):
            seen.append(True)
            raise KeyboardInterrupt
    (tmp_path / "recordings").mkdir()
    with pytest.raises(KeyboardInterrupt):
        product(RUN).run("full", progress=progress, devices=[], opencv=dict(devices=[wedged, healthy]),
                         opencv_checks=True, wedged_out=held, **paths(tmp_path))
    assert seen
    assert held == {wedged.camera_id}, (held, wedged.camera_id, healthy.camera_id)


def test_t_cert_572_a_cancelled_check_row_stops_the_record(monkeypatch, tmp_path, fakes):
    """T-CERT-572: the guard of 2.5 [P ADR-HP1T]: the caller sets the cancel during `system:disk` and clears it again, so
    the stop reads none, but the disk row is `cancelled`: no record."""
    cancel = threading.Event()
    disk = product("skellycam.core.certify.disk")

    def set_and_clear(folder, loads, stop=None, **kwargs):
        cancel.set()  # the certify fixture fakes `disk_row`: this one stops as the real one does (`disk.py`)
        try:
            return disk._row("not-run", "cancelled") if stop() else None, None
        finally:
            cancel.clear()
    monkeypatch.setattr(disk, "disk_row", set_and_clear)
    report, rows, _, _, record = full_with_a_camera(monkeypatch, tmp_path, cancel=cancel)
    assert rows[product(CATALOG).DISK]["reason"] == "cancelled", rows[product(CATALOG).DISK]
    assert record == [], record


def test_t_cert_572_a_row_with_no_reason_still_gives_the_report(monkeypatch, tmp_path):
    """T-CERT-572: the guard reads a row that has no `reason` key (a `done` row of the session that
    `session_host._well_formed` accepts) as not cancelled: the run returns its report and writes the record."""
    gate_tests = product("skellycam.tests.certify.test_certify_gate")

    def drive(rows, names):
        for label in names.values():
            rows[f"{label}:opens"] = {"name": f"{label}:opens", "result": "pass"}
        return gate_tests.driven(None, True, dict(touched=list(names.values())))
    result, _, _, _ = gate_tests.held_run(monkeypatch, tmp_path, drive)
    assert isinstance(result, dict), repr(result)
    assert gate_tests.record_rows(tmp_path), "no record was written"


def test_t_cert_573_a_cancel_just_before_the_h264_rows_still_writes_the_record(monkeypatch, tmp_path, fakes):
    """T-CERT-573: a cancel set after the end of the camera part and before the H.264 rows read it is a cancel of the
    H.264 rows (2.5 [U Q1670]): the record is written, and the report has `cancelled` [U Q1675]."""
    cancel, run_module = threading.Event(), product(RUN)
    real = run_module._h264

    def cancel_first(*args, **kwargs):
        cancel.set()
        return real(*args, **kwargs)
    monkeypatch.setattr(run_module, "_h264", cancel_first)
    report, rows, _, _, record = full_with_a_camera(monkeypatch, tmp_path, cancel=cancel)
    assert all(rows[n]["reason"] == "cancelled" for n in names_of(ENCODERS, ROUTES)), [rows[n] for n in names_of(
        ENCODERS, ROUTES)]
    assert "cancelled" in report["evidence"]["reasons"]
    assert [r["item"] for r in record if r["device"] != "pipeline"] == ["pass"], record


def test_t_cert_574_a_cancel_and_an_error_in_the_h264_rows_write_the_record(monkeypatch, tmp_path, fakes):
    """T-CERT-574: a cancel in the H.264 rows and then an `Exception` of the rows: the run reads the stop after the
    raise, so the report has `cancelled` and the record is written (2.5 [U Q1670, Q1675])."""
    cancel, codec = threading.Event(), product(CODEC)

    class Raises:
        def __init__(self):
            cancel.set()
            raise RuntimeError("a fake fault of the H.264 rows")
    monkeypatch.setattr(codec, "Children", Raises)
    report, rows, _, _, record = full_with_a_camera(monkeypatch, tmp_path, cancel=cancel)
    assert all(rows[n]["reason"] == "raised" for n in names_of(ENCODERS, ROUTES))
    assert "cancelled" in report["evidence"]["reasons"], report["evidence"]
    assert [r["item"] for r in record if r["device"] != "pipeline"] == ["pass"], record


def test_t_cert_564_a_name_that_the_va_rule_drops_gets_not_run_rows(monkeypatch, tmp_path, fakes):
    """T-CERT-564: the rows of a name that the VA driver rule drops are planned, `not-run` `va-driver-not-known` with
    no fact, cost no second of the estimate, and start no child."""
    calls, _ = fakes
    codec, catalog, run = product(CODEC), product(CATALOG), product(RUN)
    monkeypatch.setattr(codec, "h264_encoders", lambda rule=None: ["h264_good"])
    monkeypatch.setattr(codec, "h264_decode_routes", lambda rule=None: ["software"])
    monkeypatch.setattr(codec, "h264_va_skipped", lambda rule=None: (["h264_vaapi"], ["vaapi"]))
    names = names_of(["h264_good", "h264_vaapi"], ["software", "vaapi"])
    plan = run.plan("full", devices=[], checks_path=tmp_path / "c.json")
    assert [n for n in plan["details"]["checks"] if ":h264-" in n] == names
    assert plan["seconds_estimate"] == catalog.seconds_estimate("full", 0, 0) + catalog.H264_START_SECONDS \
        + catalog.H264_ENCODER_SECONDS + catalog.H264_ROUTE_SECONDS
    report = full_no_camera(tmp_path)
    assert_valid(report)
    rows = by_name(report)
    assert [n for n in rows if ":h264-" in n] == names
    dropped = names_of(["h264_vaapi"], ["vaapi"])
    assert all((rows[n]["result"], rows[n]["reason"], rows[n].get("facts")) == ("not-run", "va-driver-not-known", None)
               for n in dropped), [rows[n] for n in dropped]
    assert (calls["encoders"], calls["decode"]) == ([["h264_good"]], [["software"]]), calls


def test_t_cert_565_the_render_nodes_decide_when_no_name_is_set(monkeypatch, tmp_path):
    """T-CERT-565: with no `LIBVA_DRIVER_NAME`, the VA names are candidates only when each render node that exists has a
    listed kernel driver; `vdpau` never by the nodes; a set name wins over the nodes, as in libva."""
    codec, lists = product(CODEC), va_wheel(monkeypatch)
    by_nodes = (EVERY[0], ["software", "cuda", "vaapi", "h264_cuvid", "h264_qsv"])
    for nodes in ({128: "i915"}, {128: "xe", 129: "amdgpu"}, {130: "radeon"}):
        assert lists("Linux", None, nodes=nodes) == (by_nodes, ([], ["vdpau"])), nodes
    for nodes in ({128: "i915", 129: "nouveau"}, {128: "i915", 129: "nvidia"}, {128: "i915", 129: OSError("link")},
                  {128: "nvidia-drm"}, {}):
        assert lists("Linux", None, nodes=nodes) == (SAFE, SKIPPED), nodes
    assert lists("Linux", None, nodes={128: "i915"}, secure=True) == (SAFE, SKIPPED)
    assert lists("Linux", "iHD", nodes={128: "nouveau"}) == (EVERY, ([], []))
    assert lists("Linux", "v4l2_request", nodes={128: "i915"}) == (SAFE, SKIPPED)
    monkeypatch.undo()
    for name in ("renderD129", "renderD128", "renderD136", "card0", "renderD12"):
        (tmp_path / name).write_bytes(b"")
    monkeypatch.setattr(codec, "DEV_DRI", str(tmp_path))
    assert codec._render_nodes() == [128, 129]
    with pytest.raises(OSError):  # a node that is not a character device
        codec._char_device(str(tmp_path / "renderD128"))
    # a container: the entry of the same name in /sys/class/drm is another device than the node
    links = {os.path.join(codec.SYS_DRM, "renderD128", "device", "driver"): "../../../../bus/pci/drivers/nouveau",
             os.path.join(codec.SYS_DEV_CHAR, "226:129", "device", "driver"): "../../../../bus/pci/drivers/i915"}
    monkeypatch.setattr(codec, "_char_device", lambda path: (226, 129))
    monkeypatch.setattr(codec.os, "readlink", lambda path: links[str(path)])
    assert codec._kernel_driver(128) == "i915"
    monkeypatch.undo()


def test_t_cert_565_the_rule_is_read_once_for_the_candidates(monkeypatch):
    """T-CERT-565 (the last part): `_h264_candidates` reads the render nodes once, so a node that comes or goes between
    two reads cannot put a VA name in two lists or in none."""
    codec, lists, reads = product(CODEC), va_wheel(monkeypatch), []
    lists("Linux", None, nodes={128: "i915"})

    def changing():
        reads.append(1)
        return len(reads) % 2 == 1
    monkeypatch.setattr(codec, "_nodes_known", changing)
    for real, name in zip(REAL_LISTS, ("h264_encoders", "h264_decode_routes", "h264_va_skipped")):
        monkeypatch.setattr(codec, name, real)
    monkeypatch.setattr(codec, "va_rule", REAL_RULE)
    encoders, routes, skipped = product(RUN)._h264_candidates("full")
    assert len(reads) == 1, reads
    assert (encoders, routes, skipped) == (tuple(EVERY[0]), ("software", "cuda", "vaapi", "h264_cuvid", "h264_qsv"),
                                           ((), ("vdpau",)))

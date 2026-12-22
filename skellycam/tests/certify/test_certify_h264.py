"""T-CERT-543 to T-CERT-550: the H.264 codec checks of full (specs/certify.md 3.6.2, "Full, each system: the H.264
codec checks", ADR-G01A). The pure parts of `codec_check` with fakes and a virtual clock, and the rows of a full run
with fakes of the three product calls. No test opens an encoder of a GPU, a camera or a file.
"""

import threading
import time
from types import SimpleNamespace

import av
import av.codec.hwaccel
import numpy as np
import pytest

from skellycam.tests.capture.capture_session import capture_app
from skellycam.tests.certify.report_rules import assert_valid
from skellycam.tests.certify.test_certify import CATALOG, RUN, by_name, good, labels, paths, product, run_with

CODEC = "skellycam.core.camera.capture.codec_check"
ENCODERS, ROUTES = ["h264_good", "h264_bad"], ["software", "route_bad"]
# before each fixture: the certify fixture replaces the two candidate lists with empty lists
REAL_LISTS = (product(CODEC).h264_encoders, product(CODEC).h264_decode_routes)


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
    assert codec.h264_encoders() == ["h264_nvenc", "libx264"]
    assert codec.h264_decode_routes() == ["software", "cuda", "h264_cuvid"]


def test_t_cert_544_the_settings_and_the_frame_pool():
    """T-CERT-544: the table of 3.6.2, and the frames of the pool."""
    codec = product(CODEC)
    assert codec.settings("libx264") == (1, {"crf": "23", "preset": "veryfast"})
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
    for k, frame in enumerate(pool):
        assert np.array_equal(frame, np.roll(pool[0], 8 * k, axis=1)), k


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


def child(opened=True, failure=None, w30=None, w60=None):
    return dict(opened=opened, failure=failure, w30=w30, w60=w60)


def kept(late=0, packets=60, elapsed_s=2.0):
    return dict(late_frames=late, packets=packets, held_max=1, latencies_ms=[5.0] * packets, cpu_s=0.5, failure=None,
                elapsed_s=elapsed_s)


def test_t_cert_547_the_stream_rows():
    """T-CERT-547: six children: kept up, late, open raised, lost before the open, lost at @30, lost at @60."""
    children = [child(w30=kept(), w60=kept(elapsed_s=0.9)), child(w30=kept(late=4), w60=kept(late=9, elapsed_s=1.0)),
                child(opened=False, failure="RuntimeError"), child(opened=False, failure="timed-out"),
                child(failure="timed-out"), child(w30=kept(elapsed_s=1.5), failure="crashed")]
    rows = product(CODEC).stream_rows(children)
    assert rows["sessions"] == dict(opened=4, failure="RuntimeError"), rows
    assert rows["30"]["streams"] == 4 and rows["30"]["streams_kept"] == 2, rows
    assert rows["30"]["late_frames"] == 4 + 60 and rows["30"]["failure"] == "timed-out", rows
    assert rows["60"]["streams"] == 3 and rows["60"]["streams_kept"] == 1, rows
    assert rows["60"]["late_frames"] == 9 + 60 and rows["60"]["failure"] == "crashed", rows
    assert rows["30"]["fps_out"] == pytest.approx(180 / 2.0) and rows["60"]["fps_out"] == pytest.approx(120 / 1.0)
    assert rows["30"]["latency_ms_p50"] == 5.0 and rows["30"]["held_max"] == 1, rows
    assert rows["30"]["cpu_cores"] == pytest.approx(1.5 / 2.0), rows


@pytest.mark.parametrize("name", ["media-foundation", "v4l2", "avfoundation"])
def test_t_cert_548_the_plan(monkeypatch, tmp_path, name):
    """T-CERT-548: full lists the rows after the JPEG rate rows; quick lists none; the seconds."""
    catalog, run, codec = product(CATALOG), product(RUN), product(CODEC)
    monkeypatch.setattr(product("skellycam.core.camera.identity"), "system_backend", lambda: name)
    monkeypatch.setattr(codec, "h264_encoders", lambda: list(ENCODERS))
    monkeypatch.setattr(codec, "h264_decode_routes", lambda: list(ROUTES))
    full = run.plan("full", devices=[], checks_path=tmp_path / "c.json")
    checks = full["details"]["checks"]
    last_jpeg = checks.index(catalog.JPEG_ENCODE_RATE[-1])
    assert checks[last_jpeg + 1:last_jpeg + 1 + 16] == names_of(ENCODERS, ROUTES), checks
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
    monkeypatch.setattr(codec, "h264_encoders", lambda: [])
    monkeypatch.setattr(codec, "h264_decode_routes", lambda: [])
    empty = run.plan("full", devices=[], checks_path=tmp_path / "c.json")
    assert not [n for n in empty["details"]["checks"] if "h264" in n] and empty["seconds_estimate"] == base


ENCODE_OK = dict(works=True, hardware=True, upload=False, open_ms=150.0, held=2, packets=30, key_frames=30,
                 decoded=30, failure=None, exit_code=None)
ENCODE_BAD = dict(ENCODE_OK, works=False, open_ms=None, held=None, packets=0, key_frames=0, decoded=0,
                  failure="UnknownError")
POSTHOC = dict(seconds_per_minute=4.2, kb_per_frame=180.5, key_frames=60, failure=None)
WINDOW = dict(streams=16, streams_kept=12, late_frames=300, fps_out=400.0, latency_ms_p50=8.0, latency_ms_p95=40.0,
              held_max=2, cpu_cores=0.4, failure=None)
STREAMS = {"sessions": dict(opened=12, failure="UnknownError"), "30": WINDOW, "60": dict(WINDOW, streams_kept=7)}
DECODE_OK = dict(works=True, hardware=False, open_ms=5.0, frames=60, frames_differ=0, fps=800.0, failure=None,
                 exit_code=None)
DECODE_BAD = dict(DECODE_OK, works=False, frames=0, fps=None, failure="software-fallback")
STEP = dict(streams_30=16, streams_60=8, streams_tested=16, tick_ms_p95=20.0, failure=None)


@pytest.fixture
def fakes(monkeypatch):
    codec, calls = product(CODEC), {"encoders": [], "streams": [], "decode": []}
    monkeypatch.setattr(codec, "h264_encoders", lambda: list(ENCODERS))
    monkeypatch.setattr(codec, "h264_decode_routes", lambda: list(ROUTES))
    state = {"clip": None, "gate": None, "started": None}

    def encoders(names, **kwargs):
        calls["encoders"].append(list(names))
        return {name: dict(encode=ENCODE_OK, posthoc={"intra": POSTHOC, "long-gop": dict(POSTHOC, key_frames=2)})
                if name == "h264_good" else dict(encode=ENCODE_BAD, posthoc=None) for name in names}

    def streams(name, held, **kwargs):
        calls["streams"].append((name, held))
        if state["started"] is not None:
            state["started"].set()
            state["gate"].wait(30)
        return STREAMS

    def decode(routes, **kwargs):
        calls["decode"].append(list(routes))
        if state["clip"]:
            return dict(clip_failure=state["clip"], routes={})
        return dict(clip_failure=None, routes={r: dict(decode=DECODE_OK, step=STEP) if r == "software"
                                               else dict(decode=DECODE_BAD, step=None) for r in routes})
    monkeypatch.setattr(codec, "check_h264_encoders", encoders)
    monkeypatch.setattr(codec, "check_h264_streams", streams)
    monkeypatch.setattr(codec, "check_h264_decode", decode)
    return calls, state


def without_works(numbers):
    return {k: v for k, v in numbers.items() if k != "works"}


def full_no_camera(tmp_path, **options):
    (tmp_path / "recordings").mkdir(parents=True, exist_ok=True)
    return product(RUN).run("full", devices=[], **paths(tmp_path), **options)


def test_t_cert_549_the_rows_of_a_full_run(tmp_path, fakes):
    """T-CERT-549: `record-only` rows with the numbers of the fakes, `codec-not-working` for the rows of an encoder or
    route that does not work, the `held` of the encode row, no summary item; then a run in which the clip raised."""
    calls, state = fakes
    report = full_no_camera(tmp_path)
    assert_valid(report)
    rows = by_name(report)
    h264 = [n for n in rows if ":h264-" in n]
    assert h264 == names_of(ENCODERS, ROUTES), h264
    assert not [rows[n] for n in h264 if "module" in rows[n]]
    good = {n: rows[n] for n in product(CATALOG).h264_encoder_names("h264_good")}
    assert all(r["result"] == "record-only" and r["reason"] is None for r in good.values()), good
    assert "works" not in good["system:h264-encode:h264_good"]["numbers"]
    assert good["system:h264-encode:h264_good"]["numbers"] == without_works(ENCODE_OK)
    assert good["system:h264-posthoc:h264_good:intra"]["numbers"] == POSTHOC
    assert good["system:h264-posthoc:h264_good:long-gop"]["numbers"] == dict(POSTHOC, key_frames=2)
    assert good["system:h264-sessions:h264_good"]["numbers"] == STREAMS["sessions"]
    assert good["system:h264-realtime:h264_good@30"]["numbers"] == WINDOW
    assert good["system:h264-realtime:h264_good@60"]["numbers"] == dict(WINDOW, streams_kept=7)
    bad = product(CATALOG).h264_encoder_names("h264_bad")
    assert (rows[bad[0]]["result"], rows[bad[0]]["numbers"]) == ("record-only", without_works(ENCODE_BAD))
    assert all((rows[n]["result"], rows[n]["reason"]) == ("not-run", "codec-not-working") for n in bad[1:])
    assert calls["streams"] == [("h264_good", 2)], calls
    assert rows["system:h264-decode:software"]["numbers"] == without_works(DECODE_OK)
    assert rows["system:h264-decode-step:software"]["numbers"] == STEP
    assert rows["system:h264-decode:route_bad"]["numbers"] == without_works(DECODE_BAD)
    assert (rows["system:h264-decode-step:route_bad"]["result"],
            rows["system:h264-decode-step:route_bad"]["reason"]) == ("not-run", "codec-not-working")
    assert not [item for item in report.get("summary", []) if "h264" in str(item)]
    state["clip"] = "RuntimeError"
    report = full_no_camera(tmp_path / "second")
    assert_valid(report)
    rows = by_name(report)
    for name in names_of([], ROUTES):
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
    assert all(rows[n]["reason"] in (None, "codec-not-working") for n in done), [rows[n] for n in done]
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

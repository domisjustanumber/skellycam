"""T-CERT-551 to T-CERT-553: the bounded children of the H.264 codec checks (specs/certify.md 3.6.2, ADR-G01A). The
children are real `spawn` children of `bounded.in_child`, so these tests are `capture_timing`. The encoders are the
fakes of `h264_child_fakes.py` and the software encoder `libx264`; no test opens an encoder of a GPU. The tests keep
the real product calls from the import of this file, so that a fake of a certify fixture does not replace them.
"""

import pytest

from skellycam.tests.capture.test_quick_sync_child import assert_no_new_child, descendants
from skellycam.tests.certify import h264_child_fakes
from skellycam.tests.certify.test_certify import product

CODEC = product("skellycam.core.camera.capture.codec_check")
REAL_ENCODERS, REAL_STREAMS, REAL_DECODE = CODEC.check_h264_encoders, CODEC.check_h264_streams, CODEC.check_h264_decode


@pytest.mark.capture_timing  # spawned children: slow under load
def test_t_cert_551_the_encode_child_goes_on_after_a_hang_a_crash_and_a_raise():
    """T-CERT-551: a hang, an end with code 3 and a raise, then the real `libx264`."""
    before = descendants()
    names = ["fake_hangs", "fake_exits_3", "fake_raises", "libx264"]
    result = REAL_ENCODERS(names, limit_s=10.0, opener=h264_child_fakes.opener)
    assert list(result) == names, result
    assert result["fake_hangs"]["encode"]["failure"] == "timed-out", result
    assert (result["fake_exits_3"]["encode"]["failure"], result["fake_exits_3"]["encode"]["exit_code"]) == ("crashed", 3)
    assert result["fake_raises"]["encode"]["failure"] == "RuntimeError", result
    assert not any(result[n]["encode"]["works"] for n in names[:3]), result
    good = result["libx264"]
    assert good["encode"]["works"] and good["encode"]["key_frames"] == 30 and good["encode"]["decoded"] == 30, good
    assert good["encode"]["hardware"] is False and good["encode"]["upload"] is False, good
    assert good["posthoc"]["intra"]["failure"] is None and good["posthoc"]["long-gop"]["failure"] is None, good
    assert good["posthoc"]["intra"]["key_frames"] == 60 and good["posthoc"]["long-gop"]["key_frames"] == 2, good
    assert good["posthoc"]["intra"]["seconds_per_minute"] > 0, good
    assert_no_new_child(before)


@pytest.mark.capture_timing  # spawned children: slow under load
def test_t_cert_552_the_stream_children():
    """T-CERT-552: 3 children that keep up, 3 whose open raises, 3 that hang in the window `@30`."""
    before = descendants()
    up = REAL_STREAMS("fake_keeps_up", 0, count=3, opener=h264_child_fakes.opener)
    assert up["sessions"] == dict(asked=3, opened=3, failure=None), up
    assert (up["30"]["streams"], up["30"]["streams_kept"], up["30"]["failure"]) == (3, 3, None), up
    assert (up["60"]["streams"], up["60"]["streams_kept"], up["60"]["failure"]) == (3, 3, None), up
    raised = REAL_STREAMS("fake_raises", 0, count=3, opener=h264_child_fakes.opener)
    assert raised["sessions"] == dict(asked=3, opened=0, failure="RuntimeError"), raised
    assert raised["30"]["streams"] == 0 and raised["60"]["streams"] == 0, raised
    hung = REAL_STREAMS("fake_hangs_in_window", 0, count=3, limit_s=2.0, opener=h264_child_fakes.opener)
    assert hung["sessions"]["opened"] == 3, hung
    assert (hung["30"]["streams"], hung["30"]["streams_kept"], hung["30"]["failure"]) == (3, 0, "timed-out"), hung
    assert hung["60"]["streams"] == 0, hung
    assert_no_new_child(before)


@pytest.mark.capture_timing  # spawned children: slow under load
def test_t_cert_553_the_software_decode_route():
    """T-CERT-553: the real `check_h264_decode(["software"])`."""
    before = descendants()
    result = REAL_DECODE(["software"])
    assert result["clip_failure"] is None and list(result["routes"]) == ["software"], result
    decode, step = result["routes"]["software"]["decode"], result["routes"]["software"]["step"]
    assert decode["works"] and decode["frames"] == 60 and decode["frames_differ"] == 0, decode
    assert decode["hardware"] is False and decode["failure"] is None, decode
    assert step["failure"] is None and step["streams_tested"] >= 1, step
    assert_no_new_child(before)

"""T-UNX-126 and T-UNX-127: the blocks of a uvcvideo metadata buffer (`v4l2/meta.py`) and the clock model
(`v4l2/clock.py`) of specs/unix-capture.md 4.3.9, and two cases of the stamp rule of `v4l2/stamps.py`. Pure: no device, each system.
"""

import struct

from skellycam.core.camera.capture.v4l2 import clock, meta, stamps
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS
from skellycam.tests.capture.fake_v4l2 import FakeV4L2System

PTS, SCR, EOF = 0x04, 0x08, 0x02


def block(ns: int, sof: int, pts: int | None = None, scr: tuple[int, int] | None = None, flags: int = 0) -> bytes:
    """One `struct uvc_meta_buf` in the format UVCH: `ns`, `sof`, then the standard part of the payload header."""
    flags |= (PTS if pts is not None else 0) | (SCR if scr is not None else 0)
    body = (struct.pack("<I", pts) if pts is not None else b"") + (struct.pack("<IH", *scr) if scr is not None else b"")
    return struct.pack("<QHBB", ns, sof, 2 + len(body), flags) + body


def test_t_unx_126_blocks_of_a_metadata_buffer():
    ms = 1_000_000
    data = (block(1 * ms, 7, pts=111, scr=(500, 0x0801)) + block(2 * ms, 8, pts=222) + block(3 * ms, 9)
            + block(4 * ms, 10, pts=333, scr=(900, 12), flags=EOF))
    found = meta.blocks(data)
    assert [(b.ns, b.sof, b.pts, b.stc) for b in found] == [
        (1 * ms, 7, 111, 500), (2 * ms, 8, 222, None), (3 * ms, 9, None, None), (4 * ms, 10, 333, 900)]
    assert found[0].device_sof == 1 and found[3].device_sof == 12  # 11 bits of the USB frame count of the camera
    assert found[3].flags & EOF
    # the stamp of a frame: the last PTS; the pair of the clock: the SCR of the first USB transfer (4.3.9 items 2, 3)
    assert meta.frame_part(data) == meta.FramePart(pts=333, stc=500, ns=1 * ms, blocks=4, pts_blocks=3)
    assert meta.frame_part(block(5, 1)) == meta.FramePart(pts=None, stc=None, ns=None, blocks=1, pts_blocks=0)


def test_t_unx_126_a_buffer_that_ends_inside_a_block_and_an_empty_buffer():
    whole = block(1_000, 7, pts=111, scr=(500, 1)) + block(2_000, 8, pts=222, scr=(600, 2))
    for cut in (1, 5, 11, 13, 21):  # inside the fixed part, and inside the header part, of the second block
        assert [b.pts for b in meta.blocks(whole[:22 + cut])] == [111], cut
    assert meta.blocks(b"") == [] and meta.blocks(b"\x00" * 5) == []
    assert meta.frame_part(b"") == meta.FramePart(pts=None, stc=None, ns=None, blocks=0, pts_blocks=0)


RATE = 48_000_000 * (1 - 17e-6)  # the true rate of the camera clock: 17 ppm under its declared 48 MHz
PERIOD_NS = 8_323_100  # a camera at about 120 fps


def camera_ticks(t_ns: int, start: int = 0) -> int:
    return (start + round(t_ns * RATE / 1e9)) % clock.WRAP


def feed(model, frames: int, start: int = 0, first: int = 0, t0_ns: int = 5_000_000_000):
    """Give `frames` pairs: the camera sends at `t`, and the laptop gets the packet 0 to 4 ms later (a sawtooth, as the
    4 ms steps of the measurements). Returns the send time of each frame."""
    sent = []
    for i in range(first, first + frames):
        t = t0_ns + i * PERIOD_NS
        model.add(camera_ticks(t - t0_ns, start), t + (i * 1_370_000) % 4_000_000)
        sent.append(t)
    return sent


def test_t_unx_127_not_ready_before_30_pairs_and_one_second():
    model = clock.CameraClock()
    feed(model, 29)
    assert not model.ready and model.to_ns(camera_ticks(0)) is None and model.ticks_per_second is None
    feed(model, 80, first=29)  # 109 pairs span 0.9 s: enough pairs, too short
    assert not model.ready
    feed(model, 15, first=109)  # 124 pairs span 1.02 s
    assert model.ready and model.to_ns(camera_ticks(0)) is not None


def test_t_unx_127_rate_and_stamp_after_ten_seconds():
    model = clock.CameraClock()
    sent = feed(model, 1300)  # 10.8 s
    assert abs(model.ticks_per_second / RATE - 1) < 50e-6
    t0 = sent[0]
    for t in sent[-200:]:
        converted = model.to_ns(camera_ticks(t - t0))
        assert abs(converted - t) < 500_000  # within 0.5 ms of the time at which the camera sent the packet
    # no pair of the window is earlier than the line: a packet cannot arrive before the camera sent it
    assert all(model.to_ns(ticks % clock.WRAP) <= ns + 1 for ticks, ns in model.pairs)
    assert len(model.pairs) <= clock.MAX_PAIRS and model.pairs[-1][1] - model.pairs[0][1] <= clock.WINDOW_NS


def test_t_unx_127_at_most_2048_pairs_and_a_new_fit_each_second():
    model = clock.CameraClock()
    fits = []
    for i in range(4000):  # 250 fps for 16 s: more than 2048 pairs in 10 s
        t = 1_000_000_000 + i * 4_000_000
        model.add(camera_ticks(t), t + (i * 1_370_000) % 4_000_000)
        if model.fits != (fits[-1][0] if fits else 0):
            fits.append((model.fits, t))
    assert len(model.pairs) == clock.MAX_PAIRS
    gaps = [b[1] - a[1] for a, b in zip(fits, fits[1:])]
    assert 14 <= len(fits) <= 16 and all(990_000_000 <= gap <= 1_010_000_000 for gap in gaps)


def test_t_unx_127_the_wrap_of_the_counter_gives_no_step():
    model = clock.CameraClock()
    start = clock.WRAP - 48_000_000 * 3  # the counter wraps about 3 s into the stream
    sent = feed(model, 1300, start=start)
    t0 = sent[0]
    stamps = [model.to_ns(camera_ticks(t - t0, start)) for t in sent[-900:]]  # these span the wrap
    steps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert all(abs(step - PERIOD_NS) < 2_000 for step in steps)
    # a PTS a little before the newest pair, and one a little after it, convert on the same line
    assert model.to_ns(camera_ticks(sent[-1] - t0 + PERIOD_NS, start)) - stamps[-1] in range(PERIOD_NS - 2000,
                                                                                         PERIOD_NS + 2000)


def test_t_unx_127_a_long_gap_starts_the_model_again():
    model = clock.CameraClock()
    feed(model, 600)
    assert model.ready
    model.add(123, 5_000_000_000 + 600 * PERIOD_NS + 6_000_000_000)  # no pair for 6 s: the counter can have wrapped
    assert not model.ready and len(model.pairs) == 1


def test_t_unx_127_the_scale_of_the_pts():
    model = clock.CameraClock()
    sent = feed(model, 400)
    stc = camera_ticks(sent[-1] - sent[0])
    assert model.seconds_apart(stc - 48_000, stc) < 0.002  # a PTS 1 ms before the SCR: one clock
    assert model.seconds_apart(123_456, stc) > 1.0  # a PTS in milliseconds beside an SCR in ticks: another scale


def test_t_unx_126_the_clock_pair_is_the_last_block_of_the_first_group():
    # the driver gets the packets in groups (one USB transfer) and reads the time for each packet: the blocks of a
    # group are some microseconds apart, the groups 125 us or more. The last block of a group has the least delay
    data = (block(1_000_000, 7, pts=111, scr=(500, 1)) + block(1_002_400, 7, pts=222, scr=(700, 1))
            + block(1_005_000, 7, pts=222, scr=(800, 1)) + block(5_000_000, 11, pts=222, scr=(900, 5))
            + block(5_002_400, 11, pts=222, scr=(950, 5)))
    assert meta.frame_part(data) == meta.FramePart(pts=222, stc=800, ns=1_005_000, blocks=5, pts_blocks=5)
    # blocks with no SCR before the first pair do not end the group; a frame of one block gives that block
    alone = block(1_000_000, 7, pts=111) + block(3_000_000, 9, pts=222, scr=(600, 3))
    assert meta.frame_part(alone) == meta.FramePart(pts=222, stc=600, ns=3_000_000, blocks=2, pts_blocks=2)
    assert meta.GROUP_GAP_NS == 50_000


def test_t_unx_127_a_pair_far_before_the_line_is_not_used():
    model = clock.CameraClock()
    sent = feed(model, 400)
    rate, pairs = model.ticks_per_second, len(model.pairs)
    late = sent[-1] + PERIOD_NS
    model.add(camera_ticks(late - sent[0] + 50_000_000), late)  # a clock value 50 ms too high
    assert (model.rejected, len(model.pairs), model.ticks_per_second) == (1, pairs, rate)
    assert abs(model.to_ns(camera_ticks(late - sent[0])) - late) < 500_000
    for i in range(clock.REJECT_LIMIT):  # the clock of the camera jumped: the line is wrong, and the model starts again
        model.add(camera_ticks(late - sent[0] + 50_000_000 + i * PERIOD_NS), late + i * PERIOD_NS)
    assert not model.ready and model.rejected == clock.REJECT_LIMIT and len(model.pairs) == 1


def run_stamps(frames, flagged=()):
    """Each frame of the fake through `Stamps`, as the capture thread gives them: (the object, each `sample_ns`)."""
    model = stamps.Stamps()
    out = []
    for frame in frames:
        model.add_meta(frame.sequence, frame.meta, frame.sequence in flagged)
        out.append(model.frame(frame.sequence, frame.stamp_ns, frame.arrival_ns))
    return model, out


def test_t_unx_129_one_block_for_each_frame_gives_no_camera_stamp():
    """4.3.9 item 2: the first block of a frame can hold the PTS of the frame before. A buffer with one block has no
    second block that shows the PTS of its frame, so its PTS is no stamp: a stamp one frame early would pass as good."""
    frames = FakeV4L2System().frames(120, one_block=True)
    model, out = run_stamps(frames)
    assert (model.kind, model.reason, model.pts_frames) == ("driver", "pts-one-block", 0)
    assert all(sample in (NO_SAMPLE_NS, frame.stamp_ns) for sample, frame in zip(out, frames))
    assert out[-1] == frames[-1].stamp_ns  # the buffer time of the driver


def test_t_unx_128_a_flagged_metadata_buffer_gives_no_stamp():
    """4.3.9 item 2: the driver lost blocks of a flagged buffer, or the frame has an error."""
    frames = FakeV4L2System().frames(120)
    model, out = run_stamps(frames, flagged={100})
    assert model.kind == "camera" and out[99] != NO_SAMPLE_NS and out[101] != NO_SAMPLE_NS
    assert out[100] == NO_SAMPLE_NS and model.pts_missing == 1


def test_t_unx_129_a_camera_with_few_good_buffers_gets_a_decision():
    """4.3.9 item 4: one frame of the first 30 has a stamp, then each frame has one block. The kind must not stay
    open: no frame would get a time."""
    system = FakeV4L2System()
    frames = system.frames(1) + system.frames(200, first=1, start_ns=system.frames(2)[1].arrival_ns, one_block=True)
    model, out = run_stamps(frames)
    assert (model.kind, model.reason, model.pts_frames) == ("driver", "pts-one-block", 0)
    assert out[-1] == frames[-1].stamp_ns


def test_t_unx_129_each_buffer_flagged_has_its_own_reason():
    frames = FakeV4L2System().frames(40)
    model, _ = run_stamps(frames, flagged=set(range(40)))
    assert (model.kind, model.reason) == ("driver", "meta-flagged")


def test_t_unx_128_a_pts_equal_to_the_one_before_gives_no_stamp():
    frames = FakeV4L2System().frames(120)
    frames[100].meta = frames[99].meta  # the camera sent the PTS of the frame before in each block
    model, out = run_stamps(frames)
    assert out[100] == NO_SAMPLE_NS and out[99] != NO_SAMPLE_NS and out[101] != NO_SAMPLE_NS and model.pts_missing == 1


def test_t_unx_129_no_fit_in_five_seconds_and_a_late_fit():
    slow = FakeV4L2System().frames(40, period_ns=200_000_000)  # 5 fps: 30 pairs take 6 s
    model, _ = run_stamps(slow)
    assert (model.kind, model.reason) == ("driver", "no-fit")
    model, out = run_stamps(FakeV4L2System().frames(200))  # 30 fps: the fit comes 1 s after the first frame
    assert (model.kind, model.reason) == ("camera", "fit") and out[-1] != NO_SAMPLE_NS


def test_t_unx_129_the_five_seconds_start_again_after_a_restart():
    """4.3.3 step 4: the driver started the stream again (a resume). The model starts again, and so does its limit."""
    system = FakeV4L2System()
    model = stamps.Stamps()
    for frame in system.frames(20):
        model.add_meta(frame.sequence, frame.meta)
        model.frame(frame.sequence, frame.stamp_ns, frame.arrival_ns)
    model.restart()
    later = system.frames(200, first=20, start_ns=system.frames(1)[0].arrival_ns + 4_800_000_000)
    for frame in later:
        model.add_meta(frame.sequence, frame.meta)
        model.frame(frame.sequence, frame.stamp_ns, frame.arrival_ns)
    assert (model.kind, model.reason) == ("camera", "fit")

"""T-UNX-166 and T-UNX-167 (specs/unix-capture.md 4.3.9 items 2 and 3): corrupt buffers do not bend the clock model of the
camera. Behind a USB hub, a packet can come with no UVC header. The driver then reads image data as the header, so the
PTS and the SCR of its block are random. Pure: no device, no camera image and no real time."""

import random
import struct

import pytest

from skellycam.core.camera.capture.corrupt import ImageJoin, Part
from skellycam.core.camera.capture.v4l2 import clock, stamps
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS
from skellycam.tests.capture.fake_v4l2 import FakeBuffer, FakeV4L2System, meta_block

MS, S = 1_000_000, 1_000_000_000
RATE = 124_690_000.0  # the measured clock of the camera that had the corrupt images: its counter wraps each 34.4 s
TRUTH_NS = -24 * MS + 100_000  # from the arrival of a fake frame to its stamp: the least delay of a packet is 0.1 ms

# One start of the camera behind the hub: 750 images at 30 fps, 63 of them corrupt. Image number -> its buffers, from
# the saved flags and marks. `s` start mark, `e` end mark, `!` error flag, `x` the block of the clock pair is random,
# `w` the last block is random, `0` no block.
SAVED = {
    2: "s !x e", 7: "se!", 13: "se!", 21: "s", 36: "s !x - !x e", 37: "s 0 e", 46: "s x e", 61: "se!", 65: "s!",
    81: "s !0 e", 102: "s!w", 115: "s !x e", 125: "se!", 147: "se!", 164: "s!", 196: "s!w", 198: "s !x e",
    227: "s !0 e", 236: "s !0 e", 239: "se!", 255: "s !0 e", 261: "se!", 262: "s x e", 275: "se!", 293: "se!",
    294: "s !0 e", 296: "s !0 e", 300: "s !x e", 303: "se!", 305: "s !0 e", 309: "s !x e", 313: "s", 334: "s!",
    338: "s !x e", 344: "se!", 352: "s", 385: "se!", 393: "s!", 407: "s !x e", 408: "s", 443: "s!", 450: "s !x e",
    452: "s!w", 463: "se!", 474: "s x e", 493: "se!", 494: "s", 507: "s !x e", 512: "s!w", 519: "se!", 537: "se!",
    551: "s 0 e", 560: "s !x e", 569: "se!", 583: "se!", 586: "s !0 e", 592: "s 0 e", 595: "s !x e", 596: "s !0 e",
    632: "s!w", 677: "se!", 704: "s !0 e", 736: "!x e"}
# The forms of all 14 runs in which the block of the clock pair was random, and three forms with the same fault in the
# first buffer: an image with the flag, one with only its start mark, and one with only its end mark.
RANDOM_PAIR = ["s !x e", "s x e", "!x e", "s !x - !x e", "s !x !w", "se!x", "sx", "ex"]


def random_block(ns: int, rng: random.Random) -> bytes:
    """The block of a packet with no UVC header: image data in the place of the flags, the PTS and the SCR."""
    return meta_block(ns, 0, rng.getrandbits(32), (rng.getrandbits(32), rng.getrandbits(16)), rng.getrandbits(8) & 0xF0)


def buffers_of(form: str, frame: FakeBuffer, rng: random.Random) -> list[tuple[bytes, bytes, bool, int]]:
    """(payload, metadata, the error flag, arrival) of each buffer of the image `frame` in the form `form`."""
    out = []
    for index, token in enumerate(form.split()):
        arrival = frame.arrival_ns + index * MS
        payload = b"\xff\xd8\xff\xda\x00\x02" * ("s" in token) + b"\x55" * 20 + b"\xff\xd9" * ("e" in token)
        whole = frame.meta
        if "0" in token:
            whole = b""
        elif "x" in token and "s" not in token:  # a piece of one packet
            whole = random_block(arrival - 100_000, rng)
        elif "x" in token:  # the last packet of the first USB transfer
            at = len(whole) // 3 * 2
            whole = whole[:at] + random_block(struct.unpack_from("<Q", whole, at // 2)[0] + 3_000, rng) + whole[at:]
        elif "w" in token:  # the last packet of the buffer
            whole += random_block(arrival - 100_000, rng)
        out.append((payload, whole, "!" in token, arrival))
    return out


def run(frames, forms, seed=1, nodrop=True):
    """The frames of the fake through `ImageJoin` and `Stamps`, as the capture thread gives them. `forms`: number ->
    the form of a corrupt image. Returns the stamps object and, for each image with no fault, (its number, the error of
    its stamp or None). `nodrop` False: the driver keeps each buffer with the error flag for itself."""
    rng, join, model, good, sequence = random.Random(seed), ImageJoin(), stamps.Stamps(), [], 0
    for number, frame in enumerate(frames):
        for payload, meta, flagged, arrival in buffers_of(forms.get(number, "se"), frame, rng):
            sequence += 1
            if flagged and not nodrop:
                continue
            model.add_meta(sequence, meta, flagged)
            part, corrupt, _ = join.add(payload, arrival, flagged)
            if part is Part.EARLY:
                model.drop(sequence)
                continue
            sample = model.frame(sequence, arrival - 4 * MS, arrival, piece=part is Part.PIECE,
                                 clean=join.feeds_clock(part, corrupt, flagged))
            assert not (flagged and sample != NO_SAMPLE_NS and model.kind == "camera")  # 4.3.9 item 2
            if number not in forms:
                good.append((number, None if sample == NO_SAMPLE_NS else sample - frame.arrival_ns - TRUTH_NS))
    return model, good


def frames_of(fps: int, seconds: float, **arguments):
    return FakeV4L2System().frames(round(fps * seconds), period_ns=S // fps, rate_hz=RATE, **arguments)


def check(model, good, forms, fps):
    """Each good image after the first fit has a stamp, 1 ms or less from the truth. The first fit waits for no more
    than the images that the corrupt ones took from it."""
    assert (model.kind, model.reason) == ("camera", "fit")
    first = next(number for number, error in good if error is not None)
    lost = sum(number <= first for number in forms)
    assert first <= max(fps, clock.MIN_PAIRS) + 1 + lost
    late = [number for number, error in good if number > first and error is None]
    assert late == [], f"{len(late)} good images have no time"
    wrong = [(number, error / 1e6) for number, error in good if error is not None and abs(error) > MS]
    assert wrong == [], f"{len(wrong)} good images have a wrong time"


# ----- T-UNX-166: a corrupt buffer does not feed the model -----

@pytest.mark.parametrize("nodrop", [True, False])
@pytest.mark.parametrize("fps", [30, 120])
@pytest.mark.parametrize("share", [3, 30, 86])
def test_t_unx_166_random_headers_at_the_shares_of_the_hub(share, fps, nodrop):
    for seed in range(3):
        rng = random.Random(seed)
        frames = frames_of(fps, 60)
        forms = {number: rng.choice(RANDOM_PAIR) for number in range(1, len(frames)) if rng.random() < share / 1000}
        assert len(forms) > 2
        model, good = run(frames, forms, seed, nodrop)
        check(model, good, forms, fps)
        assert model.model.rejected == 0  # no random pair came to the model: its second guard had no work


@pytest.mark.parametrize("nodrop", [True, False])
@pytest.mark.parametrize("fps", [30, 120])
def test_t_unx_166_the_saved_pattern_of_the_hub(fps, nodrop):
    frames = frames_of(fps, 750 / fps)
    model, good = run(frames, SAVED, nodrop=nodrop)
    check(model, good, SAVED, fps)
    assert model.model.rejected == 0


@pytest.mark.parametrize("form", RANDOM_PAIR)
def test_t_unx_166_each_form_before_the_first_fit(form):
    """The model has no line in the first second, so its second guard cannot help."""
    forms = {10: form, 20: form}
    for seed in range(5):
        model, good = run(frames_of(30, 12), forms, seed)
        check(model, good, forms, 30)


def test_t_unx_166_a_camera_with_its_own_jpeg_form_keeps_its_time():
    """Each image but the first has a start mark and no end mark, and no error flag: the images are not cut, the camera
    has its own form. Its pairs feed the model as before: one image that looks good does not end that. An image with
    the error flag still does not feed it."""
    frames = frames_of(30, 20)
    forms = dict.fromkeys(range(1, len(frames)), "s")
    plain, _ = run(frames, {})
    model, _ = run(frames, forms)
    assert (model.kind, model.pts_frames, model.pts_missing) == ("camera", plain.pts_frames, plain.pts_missing)
    assert list(model.model.pairs) == list(plain.model.pairs)
    model, _ = run(frames, forms | {10: "s!x", 200: "s!x"})
    assert model.kind == "camera" and model.model.rejected == 0
    assert set(model.model.pairs) <= set(plain.model.pairs)


def test_t_unx_166_many_flagged_images_are_not_an_own_form():
    """More than half of the images have the error flag, which says nothing about the JPEG form of the camera. An image
    with a fault of the marks only still does not feed the model."""
    forms = {number: "se!" for number in range(1, 40) if number % 3} | {33: "sx", 36: "sx"}
    model, good = run(frames_of(30, 12), forms)
    check(model, good, forms, 30)


def test_t_unx_166_the_flag_of_a_later_piece_is_a_flag_of_the_image():
    """A split image whose later piece has the error flag is no sign of an own JPEG form, and it counts one time."""
    join, rng = ImageJoin(), random.Random(1)
    seen = []
    for frame, form in zip(frames_of(30, 1), ("se", "s !x !x e", "s")):
        for payload, _, flagged, arrival in buffers_of(form, frame, rng):
            join.add(payload, arrival, flagged)
        seen.append(join.images.own_form)
    assert seen == [False, False, True]  # 1 good; then 0 with only a fault of the marks; then 1 of them


def test_t_unx_166_a_full_metadata_buffer_of_a_good_image_feeds_the_model():
    """The driver flags the metadata buffer when its 465 blocks are full. The image is good, and so is its pair."""
    model = stamps.Stamps()
    for frame in frames_of(30, 3):
        model.add_meta(frame.sequence, frame.meta, frame.sequence % 2 == 0)
        model.frame(frame.sequence, frame.stamp_ns, frame.arrival_ns)
    assert len(model.model.pairs) == 90 and model.kind == "camera"


# ----- T-UNX-167: a pair that is much too late -----

def pairs(count: int, fps: int = 30, first: int = 0, delay=lambda i: (i % 3) * MS, jump: int = 0):
    """(camera clock, laptop time) of each image; the wrap of the counter comes each 34.4 s."""
    for i in range(first, first + count):
        t = 1000 * S + i * S // fps
        yield round(t * RATE / 1e9 + jump) % clock.WRAP, t + delay(i)


def error_ns(model, i: int, fps: int = 30, jump: int = 0) -> int | None:
    t = 1000 * S + i * S // fps
    stamp = model.to_ns(round(t * RATE / 1e9 + jump) % clock.WRAP)
    return None if stamp is None else stamp - t


def add_all(model, items):
    for stc, ns in items:
        model.add(stc, ns)


@pytest.mark.parametrize("fps", [30, 120])
def test_t_unx_167_random_pairs_of_images_that_look_good(fps):
    """The second guard alone, over two wraps of the counter: each wrong pair comes from a buffer that looks good. A
    pair in the 42 ms that the guard lets through is as rare as the numbers say, and bends the line by under 1 ms."""
    rng, model, wrong = random.Random(5), clock.CameraClock(), 0
    for i, (stc, ns) in enumerate(pairs(70 * fps, fps)):
        if i > 2 * fps and rng.random() < 0.086:
            stc, wrong = rng.getrandbits(32), wrong + 1
        model.add(stc, ns)
        if i > 2 * fps:
            assert abs(error_ns(model, i, fps)) < MS, i
    assert wrong > 100 and wrong - 3 <= model.rejected <= wrong


def test_t_unx_167_the_limit():
    model = clock.CameraClock()
    add_all(model, pairs(200))
    used = len(model.pairs)
    add_all(model, pairs(1, first=200, delay=lambda i: clock.LATE_NS - MS))  # a real late packet is used
    assert (model.rejected, len(model.pairs)) == (0, used + 1)
    add_all(model, pairs(1, first=201, delay=lambda i: clock.LATE_NS + MS))
    assert (model.rejected, len(model.pairs)) == (1, used + 1)
    assert clock.LATE_NS >= 32 * MS + 6_660_000  # the longest USB transfer, and the latest good packet of the saved data


@pytest.mark.parametrize("seconds", [-3, 3, -0.06, 0.06])
def test_t_unx_167_a_clock_that_jumps_starts_the_model_again(seconds):
    model, jump = clock.CameraClock(), round(seconds * RATE)
    add_all(model, pairs(300))
    add_all(model, pairs(29, first=300, jump=jump))
    assert model.ready and model.rejected == 29
    add_all(model, pairs(1, first=329, jump=jump))
    assert not model.ready and model.rejected == 30
    at = 330
    while not model.ready:
        add_all(model, pairs(1, first=at, jump=jump))
        at += 1
        assert at < 370
    assert abs(error_ns(model, at, jump=jump)) < MS
    add_all(model, pairs(1, first=at, jump=jump - round(5 * RATE)))  # the count in a row began again too
    assert model.ready and model.rejected == 31


def test_t_unx_167_early_and_late_pairs_count_together():
    """Pairs that are wrong on both sides in turn must not hold an old line for ever."""
    model = clock.CameraClock()
    add_all(model, pairs(300))
    for i, (stc, ns) in enumerate(pairs(30, first=300)):
        model.add((stc + (1 if i % 2 else -1) * round(3 * RATE)) % clock.WRAP, ns)
    assert not model.ready and model.rejected == 30


def test_t_unx_167_a_machine_that_stops_for_some_time_loses_no_stamp():
    """The driver holds 5 transfers, so a stop makes a few packets late: their pairs are not used, and the line stays."""
    model = clock.CameraClock()
    late = {600: 900, 601: 880, 602: 870, 603: 860, 1200: 45, 1201: 41}
    for i, (stc, ns) in enumerate(pairs(3000, 120, delay=lambda i: late.get(i, i % 3) * MS)):
        if i not in range(604, 720):  # the packets of the rest of the stop are lost
            model.add(stc, ns)
        if i > 240:
            assert abs(error_ns(model, i, 120)) < MS, i
    assert model.rejected == len(late)


@pytest.mark.parametrize("at", [1, 5, 15, 28])
@pytest.mark.parametrize("seconds", [-15, -2, 2, 15])
def test_t_unx_167_a_wrong_pair_before_the_first_fit_ends(at, seconds):
    """No guard can see it before the first line. The good pairs then do not fit the line, and the model starts again. A
    pair that is wrong by less than about 0.6 s can stay for the 10 s of the window (10.1)."""
    model = clock.CameraClock()
    for i, (stc, ns) in enumerate(pairs(300)):
        model.add(stc if i != at else round(stc + seconds * RATE) % clock.WRAP, ns)
        if i > 4 * 30:
            assert abs(error_ns(model, i)) < MS, i

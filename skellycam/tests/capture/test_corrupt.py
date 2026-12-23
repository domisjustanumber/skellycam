"""T-UNX-147 and T-UNX-148 (specs/unix-capture.md 4.3.3 step 6), and the counts of T-UNX-150 with no COM: `corrupt.py`
tells which buffer of a camera begins an image. Pure: no camera, no camera image and no real time."""

import random
from collections import Counter

import pytest

from skellycam.core.camera.capture.corrupt import CorruptImages, ImageJoin, Part

HEAD, END = b"\xff\xd8\xff\xda\x00\x02", b"\xff\xd9"  # the start mark with an empty scan header, and the end mark
WHOLE = HEAD + b"\x55" * 40 + END
MS, S = 1_000_000, 1_000_000_000
PERIOD = 33 * MS

# The corrupt images of two runs of one camera behind a USB hub, in order: the bytes of each buffer, negative with the
# error flag of the driver. Only the sizes and the flags were saved. One buffer of a full size is a whole image.
RUN_1 = [(-4565,), (-87281,), (-57893,), (-34877,), (-87247,), (-68221,), (-62305,), (-87747,), (50704, 525, 35964),
         (-49581,), (3344, -670, 83710), (-13816,)]
RUN_F1 = [(110736, -1221, 11639), (83376, -1029, 38846), (102116, -1105, 20631), (52248, 404, 71309), (-123295,),
          (89624, -976, 32684), (-124131,), (-123975,), (26700, -1325, 95888), (-122963,), (-124010,),
          (55500, -1048, 67324), (-123681,), (79984,), (-123983,), (-122869,), (73436, -1343, 47489),
          (57540, -1145, 16332, -1236, 46201), (-123778,), (-62057,), (48288, 36, 75896), (45744, 1272, 77518),
          (83172, -365, 12857), (70856, -1281, 51168), (-47949,), (69064, -1336, 52544), (-122104,), (-92357,),
          (52244, -1058, 69148), (81688, -1053, 39547), (49428, 1304, 71478), (-122081,), (79640, -409),
          (9524, -1093, 113238), (97252, -1269, 25561), (98260, 992, 24474), (-123473,), (-123726,)]


def feed(*buffers, join=None):
    """The answer for each buffer, one letter each: `.` a good image, `C` a corrupt image, `p` a piece, `-` a buffer
    before the first start mark. A buffer is its bytes, or (its bytes, the error flag)."""
    join = join if join is not None else ImageJoin()
    out = ""
    for at, buffer in enumerate(buffers):
        payload, flagged = buffer if isinstance(buffer, tuple) else (buffer, False)
        part, corrupt, _ = join.add(payload, at * MS, flagged)
        out += "-" if part is Part.EARLY else "p" if part is Part.PIECE else "C" if corrupt else "."
    return out


def of_sizes(sizes, full_size):
    """The buffers of one corrupt image with the marks set by hand: the start mark in the first buffer, the end mark in
    the last one, but not in an image that is shorter than a full one."""
    total = sum(map(abs, sizes))
    image = bytearray(HEAD.ljust(total, b"\x55"))
    if total > 0.9 * full_size:
        image[-2:] = END
    out, at = [], 0
    for size in sizes:
        out.append((bytes(image[at:at + abs(size)]), size < 0))
        at += abs(size)
    return out


@pytest.mark.parametrize("run, images, full_size", [(RUN_1, 12, 87_700), (RUN_F1, 38, 96_000)])
def test_t_unx_147_the_saved_corrupt_images(run, images, full_size):
    """One number for each corrupt image, and none for a piece."""
    join, answers = ImageJoin(), ""
    for sizes in run:
        answers += feed(WHOLE, *of_sizes(sizes, full_size), join=join)
    assert len(run) == images and Counter(answers) == {
        ".": images, "C": images, "p": sum(len(sizes) - 1 for sizes in run if len(sizes) > 1)}
    assert (join.images.count, join.images.pieces) == (images, answers.count("p"))


FILL = b"\x00\xff\x00"
A, B, C = WHOLE[:20], WHOLE[20:30], WHOLE[30:]  # the pieces of one image


@pytest.mark.parametrize("buffers, answers", [
    ([A, (B, True), C], "Cpp"),
    ([A, B, C], "Cpp"),  # no buffer has the flag
    ([A, (B, True), B, (B, True), C], "Cpppp"),
    ([A, C], "Cp"),  # also: the driver dropped the middle piece
    ([(WHOLE, True)], "C"),
    ([(A, True)], "C"),
    ([A], "C"),
    ([C], "C"),  # an image that lost its start
    ([B], "C"),  # neither mark
    ([B, C], "Cp"),
    ([b""], "C"),
    ([b"", B, C], "Cpp"),  # an empty buffer leaves its image open
    ([FILL], "p"),
    ([A, b"", C], "Cpp"),
    ([A, FILL, C], "Cpp"),
    ([WHOLE + FILL], "."),  # fill bytes after the end mark
    ([HEAD[:2] + b"\x55" * 40 + END], "C"),  # both marks, and a header that does not fit (frame-ring.md 5.2 step 4)
])
def test_t_unx_147_one_number_for_each_image(buffers, answers):
    """Each case comes between whole images, and each of these keeps its own number."""
    assert feed(WHOLE, *buffers, WHOLE, WHOLE) == f".{answers}.."


def test_t_unx_147_images_that_follow_each_other():
    """No time in the rule: two whole images 1 ms apart stay two. An image with no end and then a whole one stay two."""
    assert feed(WHOLE, WHOLE) == ".."
    assert feed(A, WHOLE) == "C."
    assert feed(A, A, C) == "CCp"
    assert feed(WHOLE, C) == ".C"
    # The known limit (10.1), not a wish: an image with no end, and directly after it an image with no start
    assert feed(WHOLE, A, C, WHOLE) == ".Cp."


def test_t_unx_147_nothing_before_the_first_start_mark():
    join = ImageJoin()
    assert feed((B, True), C, b"", FILL, WHOLE, C, join=join) == "----.C"
    assert (join.images.count, join.images.pieces) == (1, 0)
    assert feed(A, join=join) == "C"
    join.restart()  # a resume: the open image is gone, and the counts stay
    assert feed(C, A, C, join=join) == "-Cp" and join.images.count == 3


def test_t_unx_147_the_marks_of_a_buffer():
    join = ImageJoin()
    assert [join.add(data, 0, False)[2] for data in (WHOLE, A, B, C)] == [3, 1, 0, 2]


def test_t_unx_147_the_last_10_s():
    """Each corrupt image with its arrival and the flag of any of its buffers, and the number of the good images."""
    join = ImageJoin()
    images = join.images
    for at_s, payload, flagged in [(0, WHOLE, False), (1, A, False), (1.01, B, True), (1.02, C, False), (2, C, False),
                                   (2.01, FILL, True),  # after the end of the image: not its flag
                                   (3, WHOLE, True), (4, WHOLE, False), (5, WHOLE, False)]:
        join.add(payload, round(at_s * S), flagged)
    assert images.last_10_s(5 * S) == (((1 * S, True), (2 * S, False), (3 * S, True)), 3)
    assert images.last_10_s(11 * S) == (((1 * S, True), (2 * S, False), (3 * S, True)), 2)
    assert images.last_10_s(11 * S + 1) == (((2 * S, False), (3 * S, True)), 2)
    assert images.last_10_s(60 * S) == ((), 0) and images.count == 3
    for second in range(6, 40):
        join.add(WHOLE, second * S, False)
    assert len(images._recent) == 11, "an old image leaves the memory"


def test_t_unx_150_the_counts_of_a_source_that_does_not_join():
    """The counts that the Media Foundation source uses: each frame is one image, and a frame with no start mark also
    counts in `pieces`."""
    images = CorruptImages()
    for at, payload in enumerate((WHOLE, A, C, B, b"", WHOLE)):
        images.add_frame(at * S, payload)
    assert (images.count, images.pieces) == (4, 3)
    assert images.last_10_s(6 * S) == (tuple((at * S, False) for at in (1, 2, 3, 4)), 2)


# ----- the fuzz -----

def camera(number, packets, idle, rng, split, loss, group):
    """The USB packets of `number` images, None for an idle interval. A packet is [lost, frame bit, end bit, error bit,
    image, bytes]. The camera changes the frame bit at each end bit. `split`: the share of the images with two end bits
    in the middle. `loss`: the share of the images with a group of about `group` lost packets."""
    out, frame_bit = [], 0
    for image in range(number):
        at = rng.randrange(1, packets - 1) if rng.random() < split else None
        for k in range(packets):
            cut = at is not None and k in (at - 1, at)
            data = HEAD if k == 0 else END if k == packets - 1 else b"\x55"
            out.append([False, frame_bit, cut or k == packets - 1, cut and k == at, image, data])
            frame_bit ^= cut or k == packets - 1
        out += [None] * idle
    at = 0
    while loss:
        at += int(rng.expovariate(loss / (packets + idle))) + 1
        if at >= len(out):
            break
        end = at + (max(1, int(rng.expovariate(1 / group))) if group > 1 else 1)
        for packet in out[at:end]:
            if packet is not None:
                packet[0] = True
        at = end
    return out


def kernel(packets, nodrop):
    """The buffers that uvcvideo makes from the packets (uvc_video.c of v7.0.14: `uvc_video_decode_start` and
    `_end`): (the image of its first packet, the error flag, its bytes)."""
    out, held, last, error = [], [], None, False

    def end():
        nonlocal held, error
        if nodrop or not error:
            out.append((held[0][4], error, b"".join(packet[5] for packet in held)))
        held, error = [], False
    for packet in packets:
        if packet is None:
            continue
        if packet[0]:
            error = True
            continue
        _, frame_bit, end_bit, error_bit, _, _ = packet
        if held and frame_bit != last:  # a new image with no end bit before it; the driver reads the header again
            error = error or error_bit
            end()
        error = error or error_bit
        if not held and frame_bit == last:
            continue  # out of sync: the driver drops the packet
        last = frame_bit
        held.append(packet)
        if end_bit:
            end()
    return out


@pytest.mark.parametrize("nodrop", [1, 0])
@pytest.mark.parametrize("packets, idle", [(227, 40), (114, 20), (57, 10), (34, 6)], ids=["30", "60", "120", "200"])
def test_t_unx_148_the_fuzz(packets, idle, nodrop):
    """No image has two numbers. An image with a buffer and no number lost its start, and the image before it lost its
    end: the known limit (10.1)."""
    split_images = unnumbered = 0
    for split, loss, group in ((0.1, 0, 1), (0.1, 0.05, 1), (0.1, 0.05, 8), (0.1, 0.05, 40), (0, 0.1, 40)):
        rng = random.Random(148)
        join, numbers, before = ImageJoin(), Counter(), b""
        buffers = kernel(camera(600, packets, idle, rng, split, loss, group), nodrop)
        pieces = Counter(image for image, _, _ in buffers)
        split_images += sum(count > 1 for count in pieces.values())
        for image, flagged, payload in buffers:
            part = join.add(payload, 0, flagged)[0]
            numbers[image] += part is Part.IMAGE
            if part is Part.PIECE and not numbers[image]:
                assert not payload.startswith(HEAD) and not before.endswith(END), (split, loss, group, image)
                unnumbered += 1
            before = payload
        assert max(numbers.values()) == 1, (split, loss, group, [i for i, n in numbers.items() if n > 1][:5])
        assert sum(numbers.values()) == join.images.count + sum(1 for _, corrupt, _ in join.images._recent if not corrupt)
    assert split_images > 100, "the fuzz made no split images"
    print(f"{split_images} split images, {unnumbered} images with no number")


def test_t_unx_148_with_no_fault_each_buffer_has_its_number():
    """Also with gaps in `sequence`: the rule does not see a buffer that never came."""
    rng = random.Random(148)
    buffers = kernel(camera(2000, 34, 6, rng, 0, 0, 1), 1)
    assert len(buffers) == 2000
    kept = [buffer for buffer in buffers if rng.random() > 0.1]
    assert feed(*(payload for _, _, payload in kept)) == "." * len(kept)

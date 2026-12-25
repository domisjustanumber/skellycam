"""T-REQ-282, T-REQ-283 and T-REQ-286: a corrupt image of several cameras at the same moment (specs/camera-requests.md 1.5). The
pure rule of `corrupt.py`, several real camera loops on one virtual clock, and the live rule beside the rule of the stop
answer on the same images. No camera and no real wait."""

import random
from dataclasses import replace
from itertools import islice

import pytest

from skellycam.core.camera.capture import camera_loop, corrupt
from skellycam.core.camera.capture.corrupt import CorruptImages, CorruptText, Look
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.tests.capture.corrupt_camera import CorruptSource, NowControl
from skellycam.tests.capture.test_corrupt_hub_text import HUB_TEXT
from skellycam.tests.capture.test_corrupt_warning import TEXT
from skellycam.tests.capture_timings.loop_harness import START_NS, VClock, make_loop

MS, S = 1_000_000, 1_000_000_000
NONE, CAMERA, COMPUTER, HUB = CorruptText.NONE, CorruptText.CAMERA, CorruptText.COMPUTER, CorruptText.HUB
FAR = 10_000  # s, after each image of a test


def look(*times_s, looked_s=FAR, fps=30, hub=0, streams=True, opened_s=-100, before_s=None):
    """A camera with corrupt images at `times_s`. The time 0 of a test is START_NS."""
    return Look([START_NS + round(t * S) for t in sorted(times_s)], START_NS + round(looked_s * S), S // fps, hub,
                START_NS + round(opened_s * S), 0 if before_s is None else START_NS + round(before_s * S), streams)


def texts(looks, now_s, was=NONE):
    return [corrupt.corrupt_text(looks, me, START_NS + round(now_s * S), was) for me in range(len(looks))]


def shared_counts(looks, text=COMPUTER):
    """The rule of the stop answer: a camera is in the take up to its last row, and none streams now."""
    return [len(times) for times in corrupt.shared_in_take([replace(each, streams=False) for each in looks])[text]]


# ----- T-REQ-282: which images are shared -----

def test_t_req_282_the_moments_of_the_measured_run():
    """The five moments of four cameras at 120 fps, as they came: the time of the first image and the spread. One more image
    came to one camera alone."""
    moments = [(100.0, 1.7), (108.1, 5.5), (581.1, 7.1), (583.1, 4.7), (677.3, 6.9)]
    of_camera = [[at + part * spread / 1000 for at, spread in moments] for part in (0, 0.3, 0.8, 1)]
    of_camera[3].append(633.3)
    looks = [look(*times, fps=120) for times in of_camera]
    assert shared_counts(looks) == [5, 5, 5, 5]
    for now, expected in ((101, NONE), (109, COMPUTER), (582, NONE), (584, COMPUTER), (634, NONE), (678, NONE)):
        assert texts(looks, now) == [expected] * 4, now


@pytest.mark.parametrize("fps, other_fps", [(30, 30), (60, 60), (120, 120), (200, 200), (120, 30)])
def test_t_req_282_the_window_is_the_longest_period_and_10_ms(fps, other_fps):
    window = S // min(fps, other_fps) + 10 * MS
    for spread, expected in ((window, 1), (window + 1, 0)):
        looks = [Look([at], START_NS + FAR * S, S // rate, 0, START_NS) for at, rate in ((START_NS, fps), (START_NS + spread, other_fps))]
        assert shared_counts(looks) == [expected] * 2, spread


def test_t_req_282_one_camera_and_some_cameras_keep_their_own_text():
    assert texts([look(1, 3)], 4) == [CAMERA] and shared_counts([look(1, 3)]) == [0]
    assert texts([look(1, 3), look(1, 3), look(1, 3), look()], 4) == [CAMERA] * 3 + [NONE]
    assert shared_counts([look(1, 3), look(1, 3), look(1, 3), look()]) == [0] * 4


@pytest.mark.parametrize("fps, share", [(30, (0.03, 0.03)), (30, (0.3, 0.01)), (120, (0.05, 0.002))])
def test_t_req_282_two_bad_cables_never_blame_the_computer(fps, share):
    """Two cameras with faults that have nothing to do with each other, 10 minutes. Many match by chance."""
    rng = random.Random(1)
    looks = [look(*(k / fps for k in range(600 * fps) if rng.random() < part), fps=fps) for part in share]
    assert len(corrupt.shared_images(looks, COMPUTER)[1]) > 10, "no chance moment, so this test shows nothing"
    assert shared_counts(looks) == [0, 0]
    for now in range(20, 600, 7):
        recent = [[t for t in each.times if START_NS + (now - 10) * S <= t <= START_NS + now * S] for each in looks]
        today = [CAMERA if times and times[-1] - times[0] >= 500 * MS else NONE for times in recent]
        assert texts([replace(each, times=times) for each, times in zip(looks, recent)], now) == today, now


def test_t_req_282_a_camera_with_its_own_faults_keeps_its_text_and_the_others_have_the_shared_one():
    """B has only shared images, and A reaches the threshold alone (Q114)."""
    looks = [look(1, 1.7, 2.4, 3), look(1, 3)]
    assert texts(looks, 4) == [CAMERA, COMPUTER] and shared_counts(looks) == [0, 2]
    assert texts([look(1, 3), look(1, 3)], 4) == [COMPUTER, COMPUTER]


@pytest.mark.parametrize("own, moments, expected", [
    ((3, 4, 5), (1, 9), COMPUTER),  # 3 x 87 ms of 10 s is 0.026, and 0.026 ** 2 is 0.0007
    ((3, 4, 5, 6), (1, 9), CAMERA),  # 0.035 ** 2 is 0.0012
    ((3, 4, 5, 6), (1, 5.5, 9), COMPUTER),  # 0.035 ** 3
])
def test_t_req_282_a_match_with_a_bad_cable_counts_only_when_chance_is_under_0_001(own, moments, expected):
    looks = [look(*own, *moments), look(*moments)]
    assert texts(looks, 9.5) == [CAMERA, expected]
    assert shared_counts(looks) == [0, len(moments) if expected is COMPUTER else 0]


def test_t_req_282_soon_after_the_open_the_window_of_the_chance_is_short():
    """Three images of a bad camera in the first 1.9 s are often, and not 3 in 10 s. A take begins the same way."""
    for opened_s, expected in ((0, CAMERA), (-100, COMPUTER)):
        looks = [look(0.25, 0.75, 1, 1.4, 1.9, opened_s=opened_s), look(1, 1.9, opened_s=opened_s)]
        assert texts(looks, 2.5) == [CAMERA, expected] and shared_counts(looks) == [0, 2 if expected is COMPUTER else 0]


def test_t_req_282_chance_is_judged_only_with_the_images_that_are_known():
    """A full look has the newest 128 images: here 30 a second of 4.3 s. What came before is not known, and not clean."""
    bad = [6 + n / 30 for n in range(128)]
    looks = [look(*bad, fps=200), look(*bad[:128:16], fps=200)]
    assert texts(looks, 10.3) == [CAMERA, CAMERA]
    looks = [look(1.2, 1.9, 3, 4), look(1.2, 1.9)]
    assert texts(looks, 5) == [CAMERA, COMPUTER] and texts(looks, 11.1) == [CAMERA, CAMERA], "too old for a first proof"


DENSE = [n / 10 for n in range(5, 60)]  # one very bad cable: each image of another camera has one of these near it


def test_t_req_282_two_cameras_that_match_each_other_need_no_test_of_chance():
    assert texts([look(*DENSE), look(1, 3)], 4) == [CAMERA, CAMERA] and shared_counts([look(*DENSE), look(1, 3)]) == [0, 0]
    looks = [look(*DENSE), look(1, 3), look(1, 3)]
    assert texts(looks, 4) == [CAMERA, COMPUTER, COMPUTER] and shared_counts(looks) == [0, 2, 2]
    looks = [look(*DENSE), look(1, 3), look(2, 4)]
    assert texts(looks, 5) == [CAMERA] * 3 and shared_counts(looks) == [0, 0, 0], "each one matches only the bad camera"
    looks = on_hubs((0, 1, 1), [DENSE, (1, 3), (1, 3)])
    assert texts(looks, 4) == [CAMERA] * 3 and shared_counts(looks) == [0, 0, 0], "the hub can make its two cameras match"


def test_t_req_282_a_text_that_shows_needs_no_new_proof():
    """The first of the two moments is older than 10 s, so one is left. The faults of A go on."""
    looks = [look(1, 1.7, 2.4, 3, 6, 9), look(1, 3)]
    assert texts(looks, 12, COMPUTER) == [CAMERA, COMPUTER] and texts(looks, 13.1, COMPUTER) == [CAMERA, NONE]


def test_t_req_282_own_faults_at_another_time_of_the_take():
    """C has its own faults at 30 s. At 2 and 4 s, it and B match each other beside the very bad camera, as the live text said."""
    looks = [look(*DENSE), look(2, 4), look(2, 4, 30, 32)]
    assert texts(looks, 5) == [CAMERA, COMPUTER, COMPUTER] and shared_counts(looks) == [0, 2, 0]
    assert shared_counts([look(*DENSE), look(2), look(2, 30, 32)]) == [0, 0, 0], "one moment is not enough then"


def test_t_req_282_one_shared_and_one_own_image_together_give_the_shared_text():
    """The own faults of a camera win only when they reach the threshold alone, live and in the report."""
    looks = [look(1, 3), look(1)]
    assert texts(looks, 4) == [COMPUTER, NONE] and shared_counts(looks) == [1, 1]
    looks = on_hubs((1, 1, 0), [(1, 3), (1,), ()])
    assert texts(looks, 4) == [HUB, NONE, NONE] and shared_counts(looks, HUB) == [1, 1, 0]
    assert texts([look(1, 3, hub=1), look(1)], 4) == [COMPUTER, NONE], "also for a camera that is alone on its hub"
    assert texts([look(1, 3, 3.6), look(1)], 4) == [CAMERA, NONE], "two of its own"
    assert texts([look(1, 3), look(1)], 4, CAMERA)[0] is CAMERA, "it reached the threshold before, and 10 s did not pass"


def test_t_req_282_the_text_stays_until_10_s_have_no_shared_image():
    looks = [look(1, 3, 9), look(1, 3)]
    assert texts(looks, 10.9, COMPUTER) == [COMPUTER, COMPUTER]
    assert texts(looks, 12.9, COMPUTER) == [COMPUTER, COMPUTER], "one shared image is left, and one of its own came"
    assert texts(looks, 13.1, COMPUTER) == [NONE, NONE], "one image of its own is no cable warning"
    assert texts([look(3), look()], 12.9, CAMERA) == [CAMERA, NONE] and texts([look(3), look()], 13.1, CAMERA) == [NONE, NONE]


# ----- T-REQ-282: the cameras that count -----

def test_t_req_282_a_camera_that_ended_counts_for_10_s():
    """A plug comes loose at 10 s. The others do not become "all cameras" at once."""
    ended = look(looked_s=10, streams=False)
    soon, late = [look(12, 14), look(12, 14), ended], [look(21, 23), look(21, 23), ended]
    assert texts(soon, 18)[:2] == [CAMERA, CAMERA] and shared_counts(soon) == [0, 0, 0]
    assert texts(late, 24)[:2] == [COMPUTER, COMPUTER] and shared_counts(late) == [2, 2, 0]
    assert texts([look(8, 9), look(8, 9), look(8, 9, looked_s=10, streams=False)], 14) == [COMPUTER] * 3, "it had them too"


def test_t_req_282_a_camera_that_joins_counts_from_its_open_on():
    """Its images can say nothing about a moment before its open, and its place is not known then. The text does not become the
    one of the cable."""
    never = Look([], 0, 0, None, 0, streams=True)
    for joins in (never, look(opened_s=3.5), look(opened_s=3.5, hub=None)):
        assert texts([look(1, 3), look(1, 3), joins], 4, COMPUTER)[:2] == [COMPUTER, COMPUTER]
    assert texts([look(1, 3), look(1, 3), look(opened_s=0.5)], 4)[:2] == [CAMERA, CAMERA], "it was there, with no corrupt image"
    again = look(opened_s=12, before_s=4.9)
    assert texts([look(3, 5), look(3, 5), again], 12.5)[:2] == [CAMERA, CAMERA], "it was there before its new open"


def test_t_req_282_after_a_new_open_the_old_images_give_no_text():
    """Also with one camera, and also while the times of the earlier open stay in the cells for the others."""
    published, now = cells(), START_NS + 4 * S
    corrupt.write_look(published, now, [START_NS + S, START_NS + 3 * S], S // 30, 0, START_NS)
    assert corrupt.corrupt_text([corrupt.read_look(published, True)], 0, now, NONE) is CAMERA
    corrupt.write_look(published, now + S, [], S // 30, 0, now + S // 2)
    again = corrupt.read_look(published, True)
    assert len(again.times) == 2 and corrupt.corrupt_text([again], 0, now + S, NONE) is NONE
    assert texts([look(1, 3, 5, opened_s=4)], 6) == [NONE], "one old image and one new one"
    assert texts([look(1, 3, 5, 7, opened_s=4)], 8) == [CAMERA]
    assert texts([look(1, 3, opened_s=4, before_s=3.5), look(1, 3)], 5) == [NONE, COMPUTER], "the other camera keeps its text"


def test_t_req_282_an_unknown_usb_place_keeps_the_text_of_the_camera():
    for looks in ([look(1, 3), look(1, 3, hub=None)], [look(1, 3, hub=1), look(1, 3, hub=1), look(hub=None)]):
        assert texts(looks, 4)[:2] == [CAMERA, CAMERA]
        assert not any(shared_counts(looks) + shared_counts(looks, HUB))


# ----- T-REQ-282: the computer or the hub -----

def on_hubs(hubs, times):
    return [look(*of_camera, hub=hub) for hub, of_camera in zip(hubs, times)]


@pytest.mark.parametrize("name, hubs, bad, expected", [
    ("two hubs, all cameras", (1, 1, 2, 2), (0, 1, 2, 3), COMPUTER),
    ("two hubs, one hub", (1, 1, 2, 2), (2, 3), HUB),
    ("two hubs, one camera", (1, 1, 2, 2), (2,), CAMERA),
    ("two hubs, one camera of each", (1, 1, 2, 2), (0, 2), CAMERA),
    ("one hub, all cameras", (1, 1, 1), (0, 1, 2), HUB),
    ("one hub, some cameras", (1, 1, 1), (0, 1), CAMERA),
    ("one hub and a straight camera, all cameras", (1, 1, 0), (0, 1, 2), COMPUTER),
    ("one hub and a straight camera, the hub", (1, 1, 0), (0, 1), HUB),
    ("one camera on the hub, and it alone", (1, 0, 0), (0,), CAMERA),
    ("one camera on each hub, all cameras", (1, 2), (0, 1), COMPUTER),
    ("no hub, all cameras", (0, 0), (0, 1), COMPUTER),
])
def test_t_req_282_the_computer_or_the_hub(name, hubs, bad, expected):
    looks = on_hubs(hubs, [(1, 3) if i in bad else () for i in range(len(hubs))])
    assert texts(looks, 4) == [expected if i in bad else NONE for i in range(len(hubs))]
    for text in (COMPUTER, HUB):
        assert shared_counts(looks, text) == [2 if i in bad and text is expected else 0 for i in range(len(hubs))]


def test_t_req_282_the_own_faults_of_a_straight_camera_leave_the_text_of_the_hub():
    mates = [(1, 3), (1, 3)]
    looks = on_hubs((0, 1, 1), [(1.2, 1.9, 2.6), *mates])
    assert texts(looks, 4) == [CAMERA, HUB, HUB] and shared_counts(looks) == [0, 0, 0] and shared_counts(looks, HUB) == [0, 2, 2]
    looks = on_hubs((0, 1, 1), [(1, 1.7, 2.4), (1, 3, 5), (1, 3, 5)])
    assert texts(looks, 6) == [CAMERA, HUB, HUB] and shared_counts(looks) == [0, 0, 0] and shared_counts(looks, HUB) == [0, 2, 2], (
        "one moment of all cameras, and two of the hub alone")
    looks = on_hubs((1, 1, 0), [(1, 1.7, 2.4, 3), (1, 3), ()])
    assert texts(looks, 4) == [CAMERA, HUB, NONE] and shared_counts(looks, HUB) == [0, 2, 0], "the faults of a camera of the hub (Q114)"
    looks = on_hubs((1, 1, 0), [DENSE, (1, 3), ()])
    assert texts(looks, 4) == [CAMERA, CAMERA, NONE] and shared_counts(looks, HUB) == [0, 0, 0], "it can be chance"


def test_t_req_282_a_moment_of_all_cameras_beside_a_bad_cable_does_not_blame_the_hub():
    """The straight camera has the moments too, and faults of its own. The two others get the text of the computer (Q114)."""
    looks = on_hubs((0, 1, 1), [(1, 1.7, 2.4, 3), (1, 3), (1, 3)])
    assert texts(looks, 4) == [CAMERA, COMPUTER, COMPUTER]
    assert shared_counts(looks) == [0, 2, 2] and shared_counts(looks, HUB) == [0, 0, 0]


def test_t_req_282_an_image_of_all_cameras_is_no_own_fault_in_the_look_at_the_hub():
    """The straight camera is slow, so the window of all cameras is wider than the one of the hub."""
    looks = [look(1, 3, hub=1, fps=120), look(1.03, hub=1, fps=120), look(1, fps=30)]
    assert texts(looks, 4) == [COMPUTER, NONE, NONE] and shared_counts(looks) == [1, 1, 1]


def test_t_req_282_a_camera_that_opens_in_the_window_of_an_image_counts():
    """Two cameras have a corrupt image, and the open of the third one ends some ms later, before the end of the window."""
    for opened_s, expected in ((1.02, 0), (1.05, 1)):
        looks = [look(1), look(1), look(opened_s=opened_s)]
        assert shared_counts(looks) == [expected, expected, 0], opened_s


def test_t_req_282_with_very_many_images_the_hub_is_not_compared():
    """A limit for the work of one look. The cameras of the hub then have the text of today."""
    for count, expected in ((110, HUB), (128, CAMERA)):
        bad = [0.5 + n / 200 for n in range(count)]
        looks = [look(*bad, hub=1, fps=200), look(*bad, hub=1, fps=200), look(1.2, hub=0, fps=200)]
        assert texts(looks, 1.3)[:2] == [expected] * 2, count
    looks = [look(*bad, hub=1, fps=200)] * 3
    assert texts(looks, 1.3) == [HUB] * 3, "with one hub only, the look at the hub is the only one"


def test_t_req_282_one_moment_of_the_hub_and_one_of_all_cameras_give_the_text_of_the_hub():
    looks = on_hubs((1, 1, 0), [(1, 3), (1, 3), (3,)])
    assert texts(looks, 4) == [HUB, HUB, NONE] and shared_counts(looks) == [1, 1, 1] and shared_counts(looks, HUB) == [1, 1, 0]
    looks = on_hubs((1, 1, 0), [(1, 30), (1, 30), (30,)])
    assert shared_counts(looks) == [1, 1, 1] and shared_counts(looks, HUB) == [1, 1, 0], "each image counts one time"


def test_t_req_282_the_text_of_the_hub_waits_for_the_other_cameras():
    """At the look of the first camera, the straight camera did not look past the second moment."""
    mates = [look(1, 3, hub=1), look(1, 3, hub=1)]
    assert texts([*mates, look(1, looked_s=2.9)], 3.2) == [NONE] * 3
    assert texts([*mates, look(1, 3, looked_s=3.1)], 3.2) == [COMPUTER] * 3
    assert texts([*mates, look(1, looked_s=3.1)], 3.2)[:2] == [HUB, HUB]


def test_t_req_282_the_first_camera_of_a_hub_waits_for_the_second_one():
    """The straight camera is clean, and the other camera of the hub did not look yet: no text of one camera for a moment."""
    assert texts([look(1, 3, hub=1), look(hub=1, looked_s=0.9), look(looked_s=3.1)], 3.2)[0] is NONE
    assert texts([look(1, 3, hub=1), look(hub=1, looked_s=3.1), look(looked_s=3.1)], 3.2)[0] is CAMERA


def test_t_req_282_the_text_goes_from_the_computer_to_the_hub_and_stays_until_10_s():
    looks = on_hubs((1, 1, 0), [(1, 3, 9, 11), (1, 3, 9, 11), (1, 3)])
    assert texts(looks, 9.5, COMPUTER)[:2] == [COMPUTER, COMPUTER], "one moment of the hub"
    assert texts(looks, 11.5, COMPUTER)[:2] == [HUB, HUB]
    assert texts(looks, 20.9, HUB)[:2] == [HUB, HUB] and texts(looks, 21.1, HUB)[:2] == [NONE, NONE]


def test_t_req_282_only_images_that_count_for_the_warning_are_published():
    """A camera with its own JPEG form fails the marks in each image, with no flag of the driver. It proves nothing about
    the images of the other camera."""
    own_form, bad = CorruptImages(), CorruptImages()
    for n in range(300):
        own_form.add_image(START_NS + n * 33 * MS, True, False)
        bad.add_image(START_NS + n * 33 * MS, n in (30, 90), True)
    now = START_NS + 300 * 33 * MS
    assert own_form.counted(now) == () and len(bad.counted(now)) == 2
    assert bad.warns(now, False) and not own_form.warns(now, False)
    looks = [Look(images.counted(now), now + S, S // 30, 0, START_NS, streams=True) for images in (bad, own_form)]
    assert [corrupt.corrupt_text(looks, me, now, NONE) for me in (0, 1)] == [CAMERA, NONE]


# ----- T-REQ-282: a late or missing look -----

def test_t_req_282_one_clean_look_of_one_other_camera_is_enough():
    silent = look(looked_s=0)
    assert texts([look(1, 3), look(looked_s=3.0), silent], 3.2)[0] is NONE, "no camera looked past the image"
    assert texts([look(1, 3), look(looked_s=3.1), silent], 3.2)[0] is CAMERA
    assert texts([look(1, 3), look(1, 3, looked_s=3.1), silent], 3.2)[:2] == [NONE, NONE], "that camera has the image too"


def test_t_req_282_with_no_look_of_another_camera_the_image_waits_3_s():
    looks = [look(1, 3), look(looked_s=0.5)]
    assert texts(looks, 5.9)[0] is NONE and texts(looks, 6)[0] is CAMERA


# ----- T-REQ-282: the shared cells -----

def cells():
    return [0] * corrupt.LOOK_CELLS


def test_t_req_282_the_cells_give_the_look_back():
    published = cells()
    times = [START_NS, START_NS + 2 * S]
    corrupt.write_look(published, START_NS + 3 * S, times, S // 60, 0, START_NS)
    assert corrupt.read_look(published, True) == Look(times, START_NS + 3 * S - corrupt.LOOK_BEHIND_NS, S // 60, 0, START_NS, 0, True)
    corrupt.write_look(published, START_NS + 3 * S, times, S // 60, 2 ** 32, START_NS)
    assert corrupt.read_look(published, False).hub == 2 ** 32
    corrupt.write_look(published, START_NS + 3 * S, times, S // 60, None, START_NS)
    assert corrupt.read_look(published, False).hub is None and corrupt.read_look(cells(), False).looked_ns == 0


def test_t_req_282_a_reader_between_two_writes_never_sees_a_look_with_a_missing_time():
    class Watched(list):
        def __setitem__(self, index, value):
            super().__setitem__(index, value)
            seen.append(corrupt.read_look(self, True))

    seen, published, times = [], Watched(cells()), []
    for second in range(1, 40):
        now = START_NS + second * S
        times += [now - 700 * MS, now - 200 * MS]
        corrupt.write_look(published, now, [t for t in times if t >= now - corrupt.SPAN_NS], S // 30, 0, START_NS)
        for found in seen:
            due = {t for t in times if now - corrupt.SPAN_NS <= t <= found.looked_ns}
            assert due <= set(found.times), (second, found)
        seen.clear()


def test_t_req_282_the_look_is_behind_the_clock_because_an_image_can_be_on_its_way():
    published = cells()
    corrupt.write_look(published, START_NS + S, [], S // 30, 0, START_NS)
    assert corrupt.read_look(published, True).looked_ns == START_NS + S - 100 * MS


def test_t_req_282_the_times_of_an_earlier_open_stay_11_s():
    """A camera that starts again has a new count. Its old images still prove that the images of the others are shared."""
    published = cells()
    corrupt.write_look(published, START_NS + S, [START_NS], S // 30, 0, START_NS - S)
    corrupt.write_look(published, START_NS + 2 * S, [], S // 30, 0, START_NS + 2 * S)
    again = corrupt.read_look(published, True)
    assert again.times == [START_NS]
    assert (again.opened_ns, again.before_ns) == (START_NS + 2 * S, START_NS + S - corrupt.LOOK_BEHIND_NS)
    corrupt.write_look(published, START_NS + 11 * S + 1, [], S // 30, 0, START_NS + 2 * S)
    assert corrupt.read_look(published, True).times == []


def test_t_req_282_a_time_that_does_not_count_any_more_goes():
    """An image with no flag stops to count when half of the images are corrupt."""
    published = cells()
    corrupt.write_look(published, START_NS + S, [START_NS], S // 30, 0, START_NS - S)
    corrupt.write_look(published, START_NS + 2 * S, [], S // 30, 0, START_NS - S)
    assert corrupt.read_look(published, True).times == []


def test_t_req_282_a_full_look_keeps_the_newest_times_and_gives_the_text_of_the_camera():
    """At 200 fps with each image corrupt, 128 times are 0.6 s. What is older is not known, so it is not shared."""
    published, now = cells(), START_NS + 10 * S
    each = [START_NS + n * 5 * MS for n in range(2000)]
    corrupt.write_look(published, now, each, 5 * MS, 0, START_NS)
    full = corrupt.read_look(published, True)
    assert full.times == each[-128:]
    other = Look([each[100], each[900]], now, 5 * MS, 0, START_NS, streams=True)
    assert [corrupt.corrupt_text([full, other], me, now, NONE) for me in (0, 1)] == [CAMERA, CAMERA]


# ----- T-REQ-286: the live rule and the rule of the stop answer on the same images -----

def live(looks, end_s):
    """Each text that a camera shows, with one look each second, through the shared cells. A camera ends at its `looked_ns`. The
    cells have 16 places for times, and no camera here has so many in 11 s: with all 128, the test takes longer."""
    published, was = [[0] * (corrupt.TIMES + 16) for _ in looks], [NONE] * len(looks)
    shown = [set() for _ in looks]
    for tick in range(end_s * len(looks)):
        me, now = tick % len(looks), START_NS + tick * S // len(looks)
        of_camera = looks[me]
        if now > of_camera.looked_ns:
            continue
        recent = [t for t in of_camera.times if now - corrupt.SPAN_NS <= t <= now]
        corrupt.write_look(published[me], now, recent, of_camera.period_ns, of_camera.hub, START_NS)
        if not recent:  # then the rule gives no text, whatever the others have
            was[me] = NONE
            continue
        read = [corrupt.read_look(found, now <= other.looked_ns) for found, other in zip(published, looks)]
        was[me] = corrupt.corrupt_text(read, me, now, was[me])
        shown[me].add(was[me])
    return shown


def agree(looks, end_s):
    """For each camera, the report has a text of all cameras or of the hub only when the camera does not reach the threshold alone
    at any time, and never when it showed only the cable text. Returns the texts that were live, the ones of the report, and the
    cameras with a live text that the report leaves out."""
    shown, left_out = live(looks, end_s), []
    counts = {text: shared_counts(looks, text) for text in (COMPUTER, HUB)}
    ended = [replace(each, streams=False) for each in looks]
    of_all, of_hub = (corrupt.shared_images(ended, text) for text in (COMPUTER, HUB))
    for i, of_camera in enumerate(looks):
        for text, shared in ((COMPUTER, of_all[i]), (HUB, of_all[i] | of_hub[i])):
            own = [t for t in of_camera.times if t not in shared]
            alone = any(S // 2 <= b - a <= 10 * S for a in own for b in own)
            assert not (alone and counts[text][i]), shown
            assert not counts[text][i] or CAMERA not in shown[i] or shown[i] & {COMPUTER, HUB}, shown
            if text in shown[i] and not alone and not counts[COMPUTER][i] and not counts[HUB][i]:
                left_out.append(i)
    return set().union(*shown) - {NONE}, {text for text in counts if any(counts[text])}, left_out


@pytest.mark.parametrize("name, looks, shown, reported", [
    ("two moments", [look(20, 28.1), look(20, 28.1)], {COMPUTER}, {COMPUTER}),
    ("one moment", [look(20), look(20)], set(), {COMPUTER}),
    ("two bad cables that match one time", [look(20, 22.6), look(20, 30.4, 35.6)], {COMPUTER, CAMERA}, set()),
    ("one shared image and one of its own", [look(20, 22.6), look(20)], {COMPUTER}, {COMPUTER}),
    ("a camera that ends", [look(33, 35.6), look(33, 35.6), look(looked_s=30)], {CAMERA}, set()),
    ("a camera that ended long ago", [look(43, 45.6), look(43, 45.6), look(looked_s=30)], {COMPUTER}, {COMPUTER}),
    ("an unknown place", [look(20, 22.6), look(20, 22.6, hub=None)], {CAMERA}, set()),
    ("one hub", [look(20, 22.6, hub=1), look(20, 22.6, hub=1)], {HUB}, {HUB}),
    ("two hubs", [look(20, 22.6, hub=1), look(20, 22.6, hub=2)], {COMPUTER}, {COMPUTER}),
    ("one of two hubs", [look(20, 22.6, hub=1), look(20, 22.6, hub=1), look(hub=2), look(hub=2)], {HUB}, {HUB}),
])
def test_t_req_286_live_and_report_say_the_same(name, looks, shown, reported):
    left_out = [0] if name == "two bad cables that match one time" else []  # one moment proves nothing when the faults of B are known
    assert agree(looks, 80) == (shown, reported, left_out)


def made_up_takes():
    """300 takes with 2 to 4 cameras, straight and on two hubs: moments of all cameras, moments of the first hub, faults of one
    camera, and in half of them a camera that ends. The images are on a grid of 2.6 s, so that no pair is 8 to 10 s apart: a
    look can miss such a pair (1.5)."""
    rng = random.Random(2)
    for _ in range(300):
        hubs = [rng.choice((0, 0, 1, 1, 2)) for _ in range(rng.randint(2, 4))]
        times = [set() for _ in hubs]
        for slot in range(1, 40):
            kind = rng.random()
            hit = times if kind < 0.05 else [of_camera for of_camera, hub in zip(times, hubs) if hub == 1] if kind < 0.09 else \
                [rng.choice(times)] if kind < 0.11 else []
            for of_camera in hit:
                of_camera.add(2.6 * slot + rng.random() * 0.03)
        ends = [FAR] * len(hubs)
        if rng.random() < 0.5:
            ends[0] = 2.6 * rng.randint(5, 35) + 2  # not near 10 s before an image
        yield hubs, [look(*(t for t in of_camera if t < end), looked_s=end, hub=hub) for of_camera, end, hub in zip(times, ends, hubs)]


# In how many takes of each part the report leaves out a live text, because of faults of a camera at another time (1.5). The seed
# fixes the takes, so these are the measured counts. Their sum must stay 3 or less: that is the limit for all 300 takes
MOST_LEFT_OUT = (1, 0, 1, 0, 0)


@pytest.mark.parametrize("part, most", list(enumerate(MOST_LEFT_OUT)))
def test_t_req_286_live_and_report_say_the_same_for_made_up_takes(part, most):
    """In parts, because a quick test has a limit of 30 s in CI (ADR-9NRJ)."""
    results, left_out = [], 0
    for hubs, looks in islice(made_up_takes(), part, None, len(MOST_LEFT_OUT)):
        *found, missing = agree(looks, 125)
        results.append(tuple(found))
        assert not missing or CAMERA in found[0] or len({*hubs} - {0}) > 0, "it needs a camera with other images than the others"
        left_out += bool(missing)
    assert left_out <= most
    for expected in (({CAMERA}, set()), ({COMPUTER}, {COMPUTER}), ({HUB}, {HUB}), (set(), {COMPUTER}), (set(), {HUB})):
        assert expected in results, expected


# ----- T-REQ-283: the camera loops -----

def item(text, **key):
    return dict(kind="corrupt_images", camera_ids=["a1b2"], text=text, **key)


def of_computer():
    return item(corrupt.LOG_TEXTS[COMPUTER], cause="computer")


def of_hub():
    return item(corrupt.LOG_TEXTS[HUB], cause="hub")


def cable():
    return item(TEXT)


class Group:
    """Real camera loops at 30 fps on one virtual clock, each with the status of the others. Camera i gives its images 5 ms
    after camera i - 1. `faults`: for each camera, the images with the error flag. Image n comes (n + 1) / 30 s after 0.
    `hubs`: the hub of each camera. Without it, each camera is straight in the computer."""

    def __init__(self, monkeypatch, *faults, hubs=None):
        from skellycam.core.camera.config.camera_config import CameraConfig

        monkeypatch.setattr(camera_loop, "_ControlThread", NowControl)
        self.clock, self.loops, self.shown = VClock(), [], []
        for i, images in enumerate(faults):
            source = self.source_of(i, lambda n, images=images: "flagged" if n in images else None)
            loop = make_loop(monkeypatch, self.clock, source, config=CameraConfig(
                camera_id="a1b2", camera_index=0, exposure_mode="MANUAL", exposure=-7, framerate=30))
            loop.reference_rate, loop.control, loop.hub = 30.0, NowControl(loop), hubs[i] if hubs else 0
            loop.behind_hub, loop.opened_ns = bool(loop.hub), self.clock.now()
            loop.ring_writer.set_first_group_frame = lambda value: None
            self.loops.append(loop)
            self.shown.append([])
        for loop in self.loops:
            loop.gate.camera_statuses = {f"camera {i}": other.status for i, other in enumerate(self.loops)}
        self.start, self.runs = self.clock.now(), list(self.loops)

    def source_of(self, i, fault):
        return CorruptSource(self.clock, 30, 30, fault, lambda n: i * 5 * MS)

    def seconds(self):
        return (self.clock.now() - self.start) / S

    def until(self, end_s):
        """The camera whose image is the next one makes a pass. `shown`: (the time, the items) at each change."""
        while self.seconds() < end_s:
            loop = min(self.runs, key=lambda each: each.source.frames * 5000 + self.loops.index(each))
            loop._pass()
            for each, shown in zip(self.loops, self.shown):
                items = each.status.serialize()["warnings"]
                if items != (shown[-1][1] if shown else []):
                    shown.append((self.seconds(), items))

    def texts(self):
        return [[items for _, items in shown] for shown in self.shown]


def test_t_req_283_all_cameras_get_the_text_of_the_computer_and_never_the_cable_text(monkeypatch, caplog):
    group = Group(monkeypatch, *[(59, 119)] * 3)  # at 2 and 4 s
    group.until(17)
    assert group.texts() == [[[of_computer()], []]] * 3
    for shown in group.shown:
        assert 4 < shown[0][0] < 6.3 and 14 <= shown[1][0] < 15.3, shown
    assert [r.getMessage() for r in caplog.records if corrupt.LOG_TEXTS[COMPUTER] in r.getMessage()] == [f"Camera a1b2: {corrupt.LOG_TEXTS[COMPUTER]}"] * 3


@pytest.mark.parametrize("hubs, bad, expected", [
    ((1, 1, 2, 2), (0, 1, 2, 3), of_computer()),
    ((1, 1, 2, 2), (0, 1), of_hub()),
    ((1, 1, 2, 2), (0,), item(HUB_TEXT, behind_hub=True)),
    ((1, 1), (0, 1), of_hub()),
])
def test_t_req_283_cameras_on_hubs_get_one_text_and_never_another_one_first(monkeypatch, hubs, bad, expected):
    group = Group(monkeypatch, *[(59, 119) if i in bad else () for i in range(len(hubs))], hubs=hubs)
    group.until(7)
    assert group.texts() == [[[expected]] if i in bad else [] for i in range(len(hubs))]


def test_t_req_283_some_cameras_get_the_cable_text_with_no_long_wait(monkeypatch):
    group = Group(monkeypatch, (59, 119), (59, 119), ())
    group.until(7)
    assert group.texts() == [[[cable()]], [[cable()]], []]
    assert all(4 < shown[0][0] < 6.3 for shown in group.shown[:2]), group.shown


def test_t_req_283_a_silent_camera_holds_the_text_for_3_s_only(monkeypatch):
    group = Group(monkeypatch, (59, 119), (59, 119), ())
    group.until(1.5)
    group.runs.pop()  # its loop hangs, and its state stays
    group.until(9)
    assert group.texts() == [[[cable()]], [[cable()]], []]
    assert all(6.9 < shown[0][0] < 8.3 for shown in group.shown[:2]), group.shown


def test_t_req_283_a_camera_that_fails_counts_for_10_s(monkeypatch):
    group = Group(monkeypatch, (89, 149, 629, 689), (89, 149, 629, 689), ())  # at 3, 5, 21 and 23 s
    group.until(2.5)
    group.runs.pop()._fail(CaptureFailure("streaming", "device removed", code="device-removed"))
    group.until(26)
    assert group.texts()[:2] == [[[cable()], [], [of_computer()]]] * 2


def test_t_req_283_a_camera_that_starts_does_not_change_the_text_of_the_others(monkeypatch):
    group = Group(monkeypatch, (59, 119), (59, 119), ())
    group.runs.pop().status.set_state("starting")  # its open did not end yet: it published nothing
    group.until(7)
    assert group.texts() == [[[of_computer()]], [[of_computer()]], []]


def test_t_req_283_a_source_that_cannot_tell_keeps_the_text_of_the_others(monkeypatch):
    group = Group(monkeypatch, (59, 119), (59, 119), (59, 119))
    group.loops[2].source.corrupt_images = None
    group.until(7)
    assert group.texts() == [[[cable()]], [[cable()]], []]
    assert all(4 < shown[0][0] < 6.3 for shown in group.shown[:2]), "its look is clean, so there is no wait of 3 s"


@pytest.mark.parametrize("broken", ["corrupt_text", "write_look"])
def test_t_req_283_an_error_in_the_rule_ends_no_camera(monkeypatch, caplog, broken):
    """One log line for each camera, no text, and the images go on. The next open tries it again."""
    def fails(*args):
        raise ValueError("a fault of the rule")

    group = Group(monkeypatch, (59, 119), (59, 119))
    monkeypatch.setattr(camera_loop, broken, fails)
    group.until(8)
    lines = [record for record in caplog.records if "the check for corrupt and skipped images failed" in record.getMessage()]
    assert len(lines) == 2 and group.texts() == [[], []]
    assert all(loop.status.state == "ready" and not loop.failed and loop.gate_count > 200 for loop in group.loops)


def test_t_req_283_a_bad_cable_beside_moments_of_all_cameras(monkeypatch):
    """Camera 0 has two images of its own before the two moments of both cameras, at 8 and 10 s (Q114)."""
    group = Group(monkeypatch, (200, 220, 239, 299), (239, 299))
    group.until(14)
    assert group.texts() == [[[cable()]], [[of_computer()]]]


def test_t_req_283_the_old_images_of_removed_cameras_do_not_count_for_the_limit(monkeypatch):
    """Two very bad cameras that the person removed leave 256 times. The hub of the others still gets its text."""
    group = Group(monkeypatch, (389, 449), (389, 449), (), (), (), hubs=(1, 1, 0, 0, 0))  # at 13 and 15 s
    for loop in group.loops[3:]:
        group.runs.remove(loop)
        corrupt.write_look(loop.status.corrupt_look, group.start + S, [group.start + n * 5 * MS for n in range(1, 129)], S // 30, 0,
                           group.start)
        loop.status.set_state("failed")
    group.until(18)
    assert group.texts()[:3] == [[[of_hub()]], [[of_hub()]], []]


def test_t_req_283_an_unknown_usb_place_keeps_the_cable_text(monkeypatch):
    group = Group(monkeypatch, (59, 119), (59, 119), hubs=(None, None))
    group.until(7)
    assert group.texts() == [[[cable()]]] * 2


def test_t_req_283_the_open_publishes_a_look_and_the_place(monkeypatch):
    from skellycam.core.device_detection.usb_connection import UsbPlace

    monkeypatch.setattr(camera_loop, "usb_place", lambda path: UsbPlace(None, 1, 7))
    group = Group(monkeypatch, ())
    loop = group.loops[0]
    opened = loop.source.open

    def look_at_the_first_read(request):
        monkeypatch.setattr(loop.source, "read_frame", lambda timeout_s, read=loop.source.read_frame: (
            seen.append(corrupt.read_look(loop.status.corrupt_look, True)), read(timeout_s))[1])
        return opened(request)

    seen, loop.source.open = [], look_at_the_first_read
    loop._start_up()
    assert seen[0].looked_ns > 0 and (seen[0].hub, seen[0].period_ns) == (7, round(S / 30))

"""T-REQ-287 and T-REQ-288: images that all cameras skip at the same moment (specs/camera-requests.md 1.5 "Skipped images"). The
pure rule of `skipped.py`, and several real camera loops on one virtual clock. No camera and no real wait."""

import pytest

from skellycam.core.camera.capture import camera_loop, corrupt, skipped
from skellycam.core.camera.capture.skipped import SkipLook, SkippedImages
from skellycam.core.device_detection.usb_connection import UsbPlace
from skellycam.tests.capture.corrupt_camera import CorruptSource
from skellycam.tests.capture.test_corrupt_together import Group, of_computer
from skellycam.tests.capture_timings.loop_harness import START_NS

MS, S = 1_000_000, 1_000_000_000
P = S // 120
FAR = START_NS + 10_000 * S


def camera(*skips, taken_ns=FAR, period_ns=P, hub=0):
    """`skips`: (ms, an image was late). The time 0 of a test is START_NS."""
    return SkipLook([(START_NS + round(at * MS), late) for at, late in skips], taken_ns, period_ns, hub)


def moments_ms(*looks):
    return [round((at - START_NS) / MS) for at in skipped.moments(looks)]


# ----- T-REQ-287: which moments count -----

@pytest.mark.parametrize("name, late, counts", [
    ("all late: the data came late to the computer", (True, True, True), True),
    ("none late: the loops did not take the images", (False, False, False), True),
    ("one late camera: the gate makes each camera skip", (True, False, False), False),
    ("two of three", (True, True, False), False),
])
def test_t_req_287_all_cameras_or_no_camera_had_a_late_image(name, late, counts):
    looks = [camera((100 + 3 * i, one)) for i, one in enumerate(late)]
    assert moments_ms(*looks) == ([100] if counts else [])


def test_t_req_287_each_camera_must_skip_in_the_window():
    """The difference of the rates makes the faster cameras skip, and never the slowest one."""
    assert moments_ms(camera((100, False), (900, False)), camera((103, False)), camera()) == []
    assert moments_ms(camera((100, False))) == [], "one camera"
    width = P / MS + 10
    assert moments_ms(camera((100, False)), camera((100 + width - 0.1, False))) == [100]
    assert moments_ms(camera((100, False)), camera((100 + width + 0.1, False))) == []
    slow = dict(period_ns=S // 30)
    assert moments_ms(camera((100, False)), camera((140, False), **slow)) == [100], "the longest period counts"


def test_t_req_287_a_moment_waits_until_each_camera_took_an_image_after_it():
    at = START_NS + 100 * MS
    assert moments_ms(camera((100, False)), camera((100, False), taken_ns=at + 5 * MS)) == []
    assert moments_ms(camera((100, False)), camera((100, False), taken_ns=at + P + 10 * MS)) == [100]


def test_t_req_287_a_camera_that_ended_counts_for_10_s_and_an_unused_place_does_not():
    pair = [camera((20_000, False)), camera((20_000, False))]
    assert moments_ms(*pair, camera(taken_ns=START_NS + 15 * S)) == []
    assert moments_ms(*pair, camera(taken_ns=START_NS + 9 * S)) == [20_000]
    assert moments_ms(*pair, SkipLook([], 0, 0, None)) == [20_000]


def test_t_req_287_all_cameras_on_one_hub(monkeypatch):
    """The user decided that the text comes too (Q111). The rule has one line for it."""
    looks = [camera((100, False), hub=1), camera((100, False), hub=1)]
    for text, expected in ((True, [100]), (False, [])):
        monkeypatch.setattr(skipped, "SKIPPED_TEXT_ON_ONE_HUB", text)
        assert moments_ms(*looks) == expected
        assert moments_ms(looks[0], camera((100, False), hub=2)) == [100] == moments_ms(camera((100, False)), camera((100, False)))


def test_t_req_287_the_text_needs_two_moments_in_10_s():
    def on(now_s, *at_s, was=False):
        return skipped.skips_text([START_NS + round(at * S) for at in at_s], START_NS + round(now_s * S), was)

    assert not on(5, 1) and not on(5, 1, 1.4) and on(5, 1, 1.5) and not on(12, 1, 11.5)
    assert on(12, 1, 3, was=True) and not on(13.1, 1, 3, was=True)
    assert not on(1300, 255), "one moment in 20 minutes"


def test_t_req_287_the_take_counts_each_moment_one_time():
    take = skipped.TakeMoments(START_NS + S)
    for found in ([0.5], [0.5, 2], [0.5, 2, 2.3], [2, 2.3, 4], [4]):  # each look has the moments of the last 10 s
        take.add([START_NS + round(at * S) for at in found])
    assert take.count == 2, "not the one before the take, and 2.3 s belongs to 2 s"


# ----- T-REQ-287: one camera -----

def arrivals(count=100, late=None, lost=()):
    """The arrivals of `count` images at 120 fps. `late`: {image: ms}. `lost`: the driver never gave them."""
    return [START_NS + n * P + round((late or {}).get(n, 0) * MS) for n in range(count) if n not in lost]


@pytest.mark.parametrize("name, images, late", [
    ("in time", arrivals(), False),
    ("the grid of 4 ms of the USB driver", [at - (at - START_NS) % (4 * MS) for at in arrivals()], False),
    ("less than half a period", arrivals(late={50: 4}), False),
    ("half a period", arrivals(late={50: 4.2}), True),
    ("the image before the skip, which a newer one replaced", arrivals(late={49: 8}), True),
    ("an image that the driver lost", arrivals(lost=(50,)), True),
    ("another moment", arrivals(late={70: 20}), False),
])
def test_t_req_287_a_late_image_is_half_a_period_behind_the_images_before_it(name, images, late):
    at = START_NS + 50 * P
    period = skipped.period_of(images)
    assert abs(period - P) < P // 50
    assert skipped.had_late_image(images, at - P - 10 * MS, at + P, period) == late


def test_t_req_287_the_skips_come_from_the_numbers_of_the_images():
    one = SkippedImages()
    for number, compare in ((1, True), (2, True), (5, True), (6, True), (9, False), (12, True), (13, True), (15, True)):
        one.add(number, START_NS + number * P, compare)
    skips, taken_ns, period = one.look(arrivals())
    assert skips == [(START_NS + 5 * P, False), (START_NS + 15 * P, False)] and taken_ns == START_NS + 15 * P
    assert abs(period - P) <= 1


def test_t_req_287_no_skip_across_a_pause():
    one = SkippedImages()
    one.add(1, START_NS, True)
    one.pause()
    one.add(9, START_NS + 8 * P, True)
    assert one.look(arrivals())[0] == []


def test_t_req_287_a_skip_is_judged_when_the_next_image_is_due():
    """Until then, the look says that it is complete only up to the skip."""
    one = SkippedImages()
    for number in (39, 41):
        one.add(number, START_NS + number * P, True)
    assert one.look(arrivals(42))[:2] == ([], START_NS + 41 * P - 1)
    assert one.look(arrivals(43))[:2] == ([(START_NS + 41 * P, False)], START_NS + 41 * P)


def test_t_req_287_the_cells_give_the_look_back():
    cells = [0] * skipped.SKIP_CELLS
    skips = [(START_NS + n * S, n % 3 == 0) for n in range(100)]
    for end in (3, 100):
        skipped.write_skips(cells, skips[:end], FAR, P, 5)
        assert skipped.read_skips(cells) == SkipLook(skips[max(end - 32, 0):end], FAR, P, 5)
    skipped.write_skips(cells, [], FAR, P, None)
    assert skipped.read_skips(cells) == SkipLook([], FAR, P, None)


def test_t_req_287_the_skips_of_the_earlier_open_stay():
    earlier = SkipLook([(START_NS, True)], START_NS + S, P, 0)
    again = SkippedImages(earlier)
    assert again.look([])[:2] == ([(START_NS, True)], START_NS + S), "until its first image, it took nothing new"
    again.add(1, START_NS + 5 * S, True)
    assert again.look([])[:2] == ([(START_NS, True)], START_NS + 5 * S), "its numbers start again, and that is no skip"


# ----- T-REQ-287: a computer that is too slow all the time -----

def steady(*cameras, seconds=14, stops=()):
    """Cameras that skip all the time: (fps, the loop does not take each image `every`; 0 takes all). Image n of camera i comes 5 ms
    after the one of camera i - 1. In the 60 ms after each time of `stops` (s), no loop takes an image. Each camera looks one time a second, each at another time in the second. It gives (the time in s,
    the text is on) of each look, and the moments that the largest count of a take has."""
    ones = [SkippedImages() for _ in cameras]
    cells = [[0] * skipped.SKIP_CELLS for _ in cameras]
    takes = [skipped.TakeMoments(START_NS) for _ in cameras]
    for each in cells:  # the open of each camera
        skipped.write_skips(each, [], START_NS, 0, 0)
    came, was, shown = [[] for _ in cameras], [False] * len(cameras), []
    for tick in range(1, seconds * len(cameras)):
        me = tick % len(cameras)
        now, (fps, every), images = START_NS + tick * S // len(cameras), cameras[me], came[me]
        while (at := START_NS + me * 5 * MS + len(images) * S // fps) <= now:
            stopped = any(0 <= at - START_NS - round(stop * S) < 60 * MS for stop in stops)
            if not stopped and (not every or len(images) % every != every - 1):
                ones[me].add(len(images), at, True)
            images.append(at)
        skipped.write_skips(cells[me], *ones[me].look([at for at in images if at >= now - 10 * S]), 0)
        found = skipped.moments([skipped.read_skips(each) for each in cells])
        takes[me].add(found)
        was[me] = skipped.skips_text(found, now, was[me])
        shown.append(((now - START_NS) / S, was[me]))
    return shown, max(take.count for take in takes)


@pytest.mark.parametrize("fps, every, skips", [(120, 6, 20), (60, 2, 30), (120, 2, 60), (200, 2, 100)])
def test_t_req_287_a_computer_that_is_always_too_slow_keeps_the_text(fps, every, skips):
    """`skips` a second on each of four cameras. The newest 32 of each one are 0.3 to 1.6 s, and the looks are not at the same time."""
    shown, count = steady(*[(fps, every)] * 4)
    assert all(on for at_s, on in shown if at_s > 5), [at_s for at_s, on in shown if at_s > 5 and not on]
    assert count >= 5, "in the report"


@pytest.mark.parametrize("fast, every, slow", [(120, 6, 100), (120, 2, 60), (200, 2, 100)])
def test_t_req_287_a_steady_difference_of_the_rates_is_no_moment(fast, every, slow):
    """Three cameras skip all the time, because the gate waits for the slowest one. That one skips nothing."""
    shown, count = steady((fast, every), (fast, every), (fast, every), (slow, 0))
    assert not any(on for _, on in shown) and count == 0


@pytest.mark.parametrize("fast, every, slow", [(120, 6, 100), (200, 2, 100)])
def test_t_req_287_a_computer_that_stops_now_and_then_beside_a_difference_of_the_rates(fast, every, slow):
    """The faster cameras skip one image 20 or 100 times a second. A stop of the computer is their largest skip in its slot, and
    not the first one: each stop ends 0.13 to 0.21 s after the start of a slot."""
    stops = (2.05, 5.35, 8.3, 11.35)
    for stop in stops:
        assert 130 * MS < (START_NS + round((stop + 0.06) * S)) % skipped.SLOT_NS < 210 * MS
    shown, count = steady((fast, every), (fast, every), (fast, every), (slow, 0), stops=stops)
    assert all(on for at_s, on in shown if at_s > 8) and not any(on for at_s, on in shown if at_s < 5.35)
    assert count == len(stops), "in the report"


def test_t_req_287_after_the_overload_the_single_skips_come_back():
    """One skip of each slot covers 10 s in 32 cells. 10 s after the overload, the camera publishes each skip again."""
    one, images = SkippedImages(), [START_NS + n * P for n in range(120 * 30)]
    taken = [n for n in range(len(images)) if n < 1200 and n % 2 == 0 or n >= 1200 and n not in (3000, 3012)]
    looks = {}
    for second in range(1, 30):
        end = second * 120
        for n in taken:
            if end - 120 <= n < end:
                one.add(n, images[n], True)
        looks[second] = [at for at, _ in one.look(images[max(end - 1200, 0):end])[0]]
    assert len(looks[10]) <= 32 and looks[10][0] < START_NS + S and looks[10][-1] > START_NS + 9 * S
    assert looks[29][-2:] == [images[3001], images[3013]], "each skip, also two in 0.1 s"


# ----- T-REQ-288: the camera loops -----

class SkipSource(CorruptSource):
    """Image `n` of `skips` comes, and a newer one replaces it before the loop takes it."""

    skips = ()

    def read_frame(self, timeout_s):
        while self.frames in self.skips:
            n = self.frames
            self.corrupt_images.add_image(self.start + round((n + 1) * self.period_ns) + self.jitter(n), False, False)
            self.frames += 1
        return super().read_frame(timeout_s)


class SkipGroup(Group):
    """`Group` at 30 fps. Each camera skips the images `skips`. `late`: {camera: {image: ms}}."""

    def __init__(self, monkeypatch, *faults, skips=(59, 119), late=None):
        self.skips, self.late = skips, late or {}
        super().__init__(monkeypatch, *faults)

    def source_of(self, i, fault):
        late = self.late.get(i, {})
        source = SkipSource(self.clock, 30, 30, fault, lambda n: (i * 5 + late.get(n, 0)) * MS)
        source.skips = self.skips
        return source


def skipped_item():
    return dict(kind="skipped_images", camera_ids=["a1b2"], text=skipped.LOG_TEXT)


LATE = {59: 25, 119: 25}  # ms, of a period of 33 ms


@pytest.mark.parametrize("late", [{}, {0: LATE, 1: LATE, 2: LATE}])
def test_t_req_288_all_cameras_skip_two_times(monkeypatch, late):
    group = SkipGroup(monkeypatch, (), (), (), late=late)
    group.until(17)
    assert group.texts() == [[[skipped_item()], []]] * 3
    for shown in group.shown:
        assert 4 < shown[0][0] < 6.3 and 14 <= shown[1][0] < 15.3, shown


@pytest.mark.parametrize("skips, late", [((59, 119), {0: LATE}), ((59,), {}), ((), {0: LATE, 1: LATE, 2: LATE})])
def test_t_req_288_one_late_camera_one_moment_and_no_skip_give_no_text(monkeypatch, skips, late):
    group = SkipGroup(monkeypatch, (), (), (), skips=skips, late=late)
    group.until(8)
    assert group.texts() == [[], [], []]


@pytest.mark.parametrize("reason", ["a pause", "a camera that is not ready"])
def test_t_req_288_a_pause_and_a_camera_that_is_not_ready_do_not_count(monkeypatch, reason):
    """The start of a recording pauses each loop."""
    group = SkipGroup(monkeypatch, (), (), ())
    for end_s in (1.98, 3.98):
        group.until(end_s)
        if reason == "a pause":
            for loop in group.loops:
                loop.status.should_pause.value = True
                loop._pass()
                loop.status.should_pause.value = False
        else:
            group.loops[2].status.set_state("checking")
        group.until(end_s + 0.2)
        group.loops[2].status.set_state("ready")
    group.until(8)
    assert group.texts() == [[], [], []]


def test_t_req_288_a_late_camera_that_opens_again_gives_the_others_no_text(monkeypatch):
    """The two others waited for it. While it opens again, they do not become "all cameras"."""
    monkeypatch.setattr(camera_loop, "usb_place", lambda path: UsbPlace(None, 0, 0))
    group = SkipGroup(monkeypatch, (), (), (), late={2: LATE})
    group.until(6.5)
    again = group.loops[2]
    again._start_up()
    again.status.set_state("ready")
    for loop in group.loops[:2]:  # their next look, before the loop of the third camera takes an image
        loop.next_diagnostics_ns = 0
        loop._pass()
    assert [loop.status.serialize()["warnings"] for loop in group.loops[:2]] == [[], []]


def test_t_req_288_a_camera_that_just_opened_counts_before_its_first_image(monkeypatch):
    """The two others skip. The third one is ready, and its loop took no image yet: they are not "all cameras"."""
    monkeypatch.setattr(camera_loop, "usb_place", lambda path: UsbPlace(None, 0, 0))
    group = SkipGroup(monkeypatch, (), (), ())
    new = group.runs.pop()
    new._start_up()
    new.status.set_state("ready")
    group.until(8)
    assert group.texts()[:2] == [[], []]


def test_t_req_288_a_camera_that_is_added_leaves_the_text_of_the_others(monkeypatch):
    """It was not there at their moments."""
    monkeypatch.setattr(camera_loop, "usb_place", lambda path: UsbPlace(None, 0, 0))
    group = SkipGroup(monkeypatch, (), (), ())
    new = group.runs.pop()
    group.until(6.5)
    assert [items[-1] for items in group.texts()[:2]] == [[skipped_item()]] * 2
    new._start_up()
    new.status.set_state("ready")
    for loop in group.loops:
        loop.next_diagnostics_ns = 0
        loop._pass()
    assert [loop.status.serialize()["warnings"] for loop in group.loops] == [[skipped_item()], [skipped_item()], []]


def test_t_req_288_a_camera_that_opens_again_does_not_show_its_old_text(monkeypatch):
    """The person just set the lower rate that the text asks for. The others keep the text."""
    monkeypatch.setattr(camera_loop, "usb_place", lambda path: UsbPlace(None, 0, 0))
    group = SkipGroup(monkeypatch, (), (), ())
    group.until(6.5)
    assert [items[-1] for items in group.texts()] == [[skipped_item()]] * 3
    again = group.loops[0]
    again._start_up()
    again.status.set_state("ready")
    for loop in group.loops:
        loop.next_diagnostics_ns = 0
        loop._pass()
    assert [loop.status.serialize()["warnings"] for loop in group.loops] == [[], [skipped_item()], [skipped_item()]]


@pytest.mark.parametrize("limit, kinds", [(256, {"corrupt_images", "skipped_images"}), (1, {"corrupt_images"})])
def test_t_req_288_with_very_many_corrupt_images_the_skips_are_not_compared(monkeypatch, limit, kinds):
    """A limit for the work of one look. Camera 0 has two corrupt images, and all cameras skip."""
    monkeypatch.setattr(corrupt, "MANY_TIMES", limit)
    group = SkipGroup(monkeypatch, (20, 50), (), ())
    group.until(8)
    of_each = [{item["kind"] for items in texts for item in items} for texts in group.texts()]
    assert of_each == [kinds, {"skipped_images"}, {"skipped_images"}]


def test_t_req_288_the_text_of_the_computer_comes_alone(monkeypatch):
    group = SkipGroup(monkeypatch, (57, 117), (57, 117))
    group.until(8)
    assert group.texts() == [[[of_computer()]]] * 2


def test_t_req_288_the_loop_counts_the_moments_of_a_take(monkeypatch):
    """A look sees a moment some time later, and a moment before the take does not count."""
    group = SkipGroup(monkeypatch, (), (), skips=(29, 89, 149, 209))
    group.until(2)
    for loop in group.loops:
        loop.gate.record, loop.take.give = True, lambda frame: False
    group.until(9.2)
    assert [loop.status.take_skipped_moments.value for loop in group.loops] == [3, 3]

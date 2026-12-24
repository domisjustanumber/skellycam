"""T-CAP-350 and T-REQ-270: the ends of the rate windows of a camera with corrupt images (specs/windows-capture.md 10.1 and
10.2, specs/camera-requests.md 1.3), on a virtual clock. Image `n` has the `source_frame_number` `n`."""

import random

import pytest

from skellycam.core.camera.capture.exposure_search import ExposureSearch
from skellycam.core.camera.capture.rate_check import early_deadline_ns, measured_rate
from skellycam.core.camera.capture.source import CaptureFailure
from skellycam.tests.capture.corrupt_camera import EARLY, corrupt_loop

UP_START, UP_END = 5, 89  # warm-up frames 6 to 90
START, END = 15, 74  # the check of 10.2: 15 frames to skip, then 60 frames


def at(*numbers, fault="split"):
    return lambda n: fault if n in numbers else None


def started(monkeypatch, *arguments, **options):
    """(the failure code or None, the measured rate, the source) after the start-up of a camera in MANUAL."""
    loop, source = corrupt_loop(monkeypatch, *arguments, **options)
    try:
        loop._start_up()
        code = None
    except CaptureFailure as failure:
        code = failure.code
    return code, loop.status.info_dict()["measured_fps"], source


def checked(monkeypatch, *arguments, kept=False, **options):
    """(the state, the measured rate, the source, the time of the decision) of a check of 10.2 that starts now. `kept`:
    the check starts when the loop has taken each of its frames (`recent_frames`)."""
    loop, source = corrupt_loop(monkeypatch, *arguments, **options)
    now = loop.last_arrival
    if kept:
        for _ in range(END + 1):
            loop._pass()
    loop._start_check(now)
    while loop.check is not None:
        assert source.frames < 400, "the check does not end"
        loop._pass()
    return loop.status.state, loop.status.info_dict()["measured_fps"], source, loop.source.clock.now()


def rate(source, a, b):
    return measured_rate(a, source.arrivals[a], b, source.arrivals[b])


# ----- the start-up window (10.1) -----

@pytest.mark.parametrize("fps, split, window", [
    (29.3, UP_START, (UP_START + 1, UP_END)),  # with its early time: 29.0 fps, "too slow"
    (30.6, UP_END, (UP_START, UP_END - 1)),  # with its early time: 30.9 fps, "too fast"
])
def test_t_cap_350_a_split_image_at_an_end_of_the_start_up_window(monkeypatch, fps, split, window):
    code, measured, source = started(monkeypatch, 30, fps, at(split))
    assert code is None and measured == rate(source, *window), measured


def test_t_cap_350_a_start_up_window_with_no_good_image_ends_as_before(monkeypatch):
    code, measured, source = started(monkeypatch, 30, 30, at(*range(200), fault="cut"))
    assert code is None and measured == rate(source, UP_START, UP_END)


# ----- the check of 10.2 -----

@pytest.mark.parametrize("kept", [False, True], ids=["each frame", "from the kept frames"])
@pytest.mark.parametrize("fps, split, window", [
    (29.5, START, (START + 1, END + 1)),  # with its early time, frame s_a + 59 is after the deadline
    (30.6, END, (START, END - 1)),  # with its early time: 31.1 fps, "too fast"
])
def test_t_cap_350_a_split_image_at_an_end_of_the_check(monkeypatch, fps, split, window, kept):
    state, measured, source, _ = checked(monkeypatch, 30, fps, at(split), kept=kept)
    assert state == "ready" and measured == rate(source, *window), measured


@pytest.mark.parametrize("fault", ["split", "flagged"])
def test_t_cap_350_a_corrupt_end_frame_of_a_camera_near_the_limit(monkeypatch, fault):
    """A guard: the check does not wait for a good frame, because that frame comes after the deadline."""
    state, measured, source, _ = checked(monkeypatch, 30, 29.5, at(END, fault=fault))
    assert state == "ready" and measured == rate(source, START, END - 1), measured


@pytest.mark.parametrize("faults, window", [
    ((END - 2, END - 1, END), (START, END - 3)),
    (range(START + 1, 200), (START, END)),  # no good frame after the start: the end frame counts
    (range(200), (START, END)),  # no good frame at all: as before
    ((START, START + 1, END + 2), (START + 2, END + 1)),  # the end moves with the start
])
def test_t_cap_350_the_last_good_frame_of_the_check(monkeypatch, faults, window):
    state, measured, source, _ = checked(monkeypatch, 30, 30, at(*faults, fault="cut"))
    assert state == "ready" and measured == rate(source, *window), measured


@pytest.mark.parametrize("faults", [(), (END,), (START + 1, 40, END - 1, END)])
def test_t_cap_350_the_end_frame_does_not_come_in_time(monkeypatch, faults):
    """The deadline of the check does not move for a corrupt image after the start."""
    state, measured, source, now = checked(monkeypatch, 30, 28, at(*faults, fault="flagged"))
    deadline = early_deadline_ns(source.arrivals[START], 30.0)
    assert state == "too_slow" and now == deadline and measured < 29.1
    assert max(source.arrivals) < END


@pytest.mark.parametrize("fault", [None, "flagged"])
def test_t_cap_350_an_end_frame_that_the_loop_takes_after_the_deadline(monkeypatch, fault):
    """The loop waited at the gate, so no read ended at the deadline. The end frame itself came too late: too slow, as with a
    read that ends at the deadline. The last good frame, at 29.5 fps, does not save it."""
    state, _, _, _ = checked(monkeypatch, 30, 29.5, at(END, fault=fault), kept=True,
                             jitter=lambda n: 60_000_000 if n >= END else 0)
    assert state == "too_slow"


# ----- a short window: at least half of the frames, else the end frame counts -----

def late(number, by_ms):
    return lambda n: by_ms * 1_000_000 if n == number else 0


@pytest.mark.parametrize("mode, uneven, by_ms", [(30, 7, -4), (120, 20, -4)])  # was: "too fast", 31.9 and 124.0 fps
def test_t_cap_350_few_good_images_at_the_start_up_do_not_end_the_window(monkeypatch, mode, uneven, by_ms):
    code, measured, source = started(monkeypatch, mode, mode, at(*range(uneven + 1, 200), fault="flagged"),
                                     jitter=late(uneven, by_ms))
    assert code is None and measured == rate(source, UP_START, UP_END), measured


def test_t_cap_350_few_good_images_in_the_check_do_not_end_the_window(monkeypatch):
    state, measured, source, _ = checked(monkeypatch, 120, 120, at(*range(21, 200), fault="flagged"), jitter=late(20, 4))
    assert state == "ready" and measured == rate(source, START, END), measured  # was: "too slow", 109.5 fps


@pytest.mark.parametrize("good, end", [(UP_START + 41, UP_END), (UP_START + 42, UP_START + 42)])
def test_t_cap_350_half_of_the_start_up_window(monkeypatch, good, end):
    _, measured, source = started(monkeypatch, 30, 30, at(*range(good + 1, 200)))
    assert measured == rate(source, UP_START, end), measured


@pytest.mark.parametrize("good, end", [(START + 29, END), (START + 30, START + 30)])
def test_t_cap_350_half_of_the_window_of_the_check(monkeypatch, good, end):
    _, measured, source, _ = checked(monkeypatch, 30, 30, at(*range(good + 1, 200)))
    assert measured == rate(source, START, end), measured


@pytest.mark.parametrize("good, start", [(44, 44), (45, UP_START)])  # frame 45 of the warm-up is image 44
def test_t_cap_350_the_last_new_start_of_the_start_up_window(monkeypatch, good, start):
    code, measured, source = started(monkeypatch, 30, 30, at(*range(UP_START, good)))
    assert code is None and measured == rate(source, start, UP_END), measured


@pytest.mark.parametrize("mode", [30, 60, 120, 200])
@pytest.mark.parametrize("speed, code", [(1.05, "rate-high"), (0.95, "rate-low")])
@pytest.mark.parametrize("faults", [
    range(20, 200), range(UP_START, 44), range(UP_START, 60), [n for n in range(200) if n % 2]],
    ids=["from image 20 on", "up to image 44", "up to image 60", "each second image"])
def test_t_cap_350_a_wrong_rate_still_fails_with_a_short_window(monkeypatch, mode, speed, code, faults):
    got, measured, _ = started(monkeypatch, mode, mode * speed, at(*faults))
    assert got == code, measured


# ----- a camera with no corrupt image: the same number to the bit -----

@pytest.mark.parametrize("mode", [30, 60, 120, 200])
def test_t_cap_350_a_healthy_camera_has_the_same_rate_to_the_bit(monkeypatch, mode):
    for seed in range(10):
        spread = random.Random(seed)
        jitter = [spread.randrange(-4_000_000, 1, 1_000_000) for _ in range(400)]
        _, measured, source = started(monkeypatch, mode, mode * 1.001, jitter=jitter.__getitem__)
        assert measured == rate(source, UP_START, UP_END)
        _, measured, source, _ = checked(monkeypatch, mode, mode * 1.001, jitter=jitter.__getitem__)
        assert measured == rate(source, START, END)


# ----- the whole start in MANUAL and in AUTO -----

@pytest.mark.parametrize("exposure_mode", ["MANUAL", "AUTO"])
@pytest.mark.parametrize("mode", [30, 60, 120, 200])
@pytest.mark.parametrize("speed, share, code", [
    (1.0, 10, None), (1.1, 0, "rate-high"), (1.1, 10, "rate-high"), (0.95, 0, "rate-low"), (0.95, 10, "rate-low")])
def test_t_cap_350_the_start_of_a_camera(monkeypatch, exposure_mode, mode, speed, share, code):
    """`share` % of the images are split: the camera is refused only when it is really too fast or too slow, and the
    search keeps no value of a camera that is too slow."""
    faults = random.Random(mode)
    split = [faults.random() * 100 < share for _ in range(3000)]
    loop, _ = corrupt_loop(monkeypatch, mode, mode * speed, lambda n: "split" if split[n] else None,
                           exposure_mode=exposure_mode)
    got = None
    try:
        loop._start_up()
        while loop.status.state in ("waiting", "adjusting", "checking"):
            loop._pass()
    except CaptureFailure as failure:
        got = failure.code
    assert got == code and (code is not None or loop.status.state == "ready")
    if exposure_mode == "AUTO":
        kept = {trial["kept_rate"] for trial in loop.status.info_dict()["exposure_search"]["trials"]}
        assert kept == {code != "rate-low"}


# ----- the window of the exposure search (camera-requests.md 1.3) -----

def trial_of(fps, fault_at=(), frames=30):
    """The trial of one exposure value at `fps` in a mode of 30 fps. `fault_at`: the split frames after frame a, whose
    first piece comes early; each other frame is good."""
    search, start = ExposureSearch(30.0, 0, (-8, -8, 1)), 10**9
    search.set_done(search.take_pending(start), start)
    sfn = 0
    while search.result is None:
        after = sfn - 9  # frame a is the 10th frame
        corrupt = after in fault_at
        arrival = start + round((sfn + 1 - EARLY * corrupt) * 1e9 / fps)
        if search.wake_ns < arrival:
            search.no_frame(search.wake_ns)
        else:
            search.frame(sfn, arrival, lambda: 100.0, corrupt)
        sfn += 1
    return search.trials[0]


@pytest.mark.parametrize("fault_at", [(30,), (60,), (30, 60)])
def test_t_req_270_a_split_image_keeps_no_exposure_that_is_too_long(fault_at):
    """28.8 fps is too slow. With the early time of frame s_a + 30 it reads 29.7 fps."""
    trial = trial_of(28.8, fault_at)
    assert not trial["kept_rate"] and trial["measured_fps"] < 29.1, trial


@pytest.mark.parametrize("fps", [29.5, 30])
@pytest.mark.parametrize("fault_at", [(30,), (28, 29, 30), range(1, 200)])
def test_t_req_270_a_corrupt_image_drops_no_good_value(fps, fault_at):
    """A guard: the search does not wait for a good frame after frame s_a + 30."""
    trial = trial_of(fps, fault_at)
    assert trial["kept_rate"] and trial["first_fps"] is None, trial


@pytest.mark.parametrize("fps", [28, 28.8, 29.5, 30, 31])
def test_t_req_270_a_healthy_camera_has_the_same_trial_to_the_bit(fps):
    start, trial = 10**9, trial_of(fps)

    def arrival(sfn):
        return start + round((sfn + 1) * 1e9 / fps)

    if fps >= 29.1:
        assert trial["measured_fps"] == measured_rate(9, arrival(9), 39, arrival(39)) and trial["kept_rate"]
    else:  # the early decision, two times: frame s_a + 30 and then frame s_a + 60 cannot come in time
        for key, frames in (("first_fps", 30), ("measured_fps", 60)):
            now = arrival(9) + round(frames / (0.97 * 30.0) * 1e9)
            last = max(sfn for sfn in range(100) if arrival(sfn) <= now)
            assert trial[key] == measured_rate(9, arrival(9), last, now)
        assert not trial["kept_rate"]


def trial_with(frames, sets=1):
    """The last trial of a search in a mode of 30 fps. `frames(k)`: (how many ms frame a + k is late, if it is corrupt).
    With more than one set, each earlier value has only good frames, and each set delays the frames after it by 50 ms."""
    search, start, sfn = ExposureSearch(30.0, 0, (-8, -9 + sets, 1)), 10**9, 0
    for turn in range(sets):
        search.set_done(search.take_pending(start), start)
        first = sfn
        while len(search.trials) == turn:
            late_ms, corrupt = frames(sfn - first - 9) if turn == sets - 1 and sfn - first > 9 else (0, False)
            arrival = 10**9 + round((sfn + 1) * 1e9 / 30) + round((late_ms + 50 * turn) * 1e6)
            search.frame(sfn, arrival, lambda: 100.0, corrupt)
            sfn, start = sfn + 1, arrival
    return search.trials[-1]


@pytest.mark.parametrize("good, share", [(14, 30 / 29.1), (15, 1.0)])
def test_t_req_270_half_of_the_window_of_the_search(good, share):
    """Each frame after frame a + `good` is split, so its first piece comes 0.9 of a period early."""
    trial = trial_with(lambda k: (-EARLY * 1000 / 30 if k > good else 0, k > good))
    assert trial["measured_fps"] == pytest.approx(30 * share, abs=1e-5) and trial["kept_rate"], trial


def test_t_req_270_half_of_the_longer_window_of_the_search():
    """Frame a + 30 comes 50 ms late: the window grows to 60 frames. The last good frame, a + 29, is less than half of it."""
    trial = trial_with(lambda k: (50 if k == 30 else -EARLY * 1000 / 30 if k > 30 else 0, k > 29))
    assert trial["first_fps"] is not None
    assert trial["measured_fps"] == pytest.approx(30 * 60 / 59.1, abs=1e-5), trial


@pytest.mark.parametrize("corrupt", [False, True])
def test_t_req_270_an_end_frame_after_the_deadline_keeps_no_rate(corrupt):
    """The loop takes the frame late, so `no_frame` did not decide. The last good frame, a + 29, came at 30 fps."""
    trial = trial_with(lambda k: (200 if k >= 30 else 0, corrupt and k >= 30))
    assert not trial["kept_rate"] and trial["measured_fps"] < 27, trial


def test_t_req_270_a_good_frame_of_an_earlier_value_ends_no_window():
    trial = trial_with(lambda k: (0, True), sets=2)
    assert trial["value"] == -7 and trial["measured_fps"] == pytest.approx(30.0, abs=1e-5), trial

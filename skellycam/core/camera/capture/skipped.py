"""Images that all cameras of a group skip at the same moment (specs/camera-requests.md 1.5 "Skipped images"). Pure: no clock
and no wait. The camera loop uses it in its look of about each second. The capture thread does nothing for it.

One late camera makes each camera skip, because the gate waits for it. So a moment counts only when all cameras had a late
image, or none of them had one: then the computer was slow to give the images, or to take them.
"""

from bisect import bisect_left, bisect_right
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass, field

from skellycam.core.camera.capture.corrupt import APART_NS, SPAN_NS, SPREAD_NS, Cells

LOG_TEXT = "all cameras skipped images at the same moment"  # as `corrupt.LOG_TEXTS`
EARLIER = 20  # the images before an image that give the time at which it is due
SKIPPED_TEXT_ON_ONE_HUB = True  # the user decided it (Q111); False gives no text when all cameras are on one USB hub
TAKEN, PERIOD, HUB, SINCE, SKIPS = range(5)  # the cells of a published look; a skip is 2 x its time, plus 1 when an image was late
MANY_SKIPS = 32  # a limit for the work of a look: with more in 10 s, a camera publishes only the largest skip of each slot
SLOT_NS = 331_000_000  # of the clock that all cameras share. 32 slots are more than 10 s. No multiple of a frame period, so that
# the border of the slots does not fall between the same images of the cameras each time
SKIP_CELLS = SKIPS + MANY_SKIPS


def period_of(arrivals: Sequence[int]) -> int:
    """The measured time between two images; 0 when there are too few."""
    return (arrivals[-1] - arrivals[0]) // (len(arrivals) - 1) if len(arrivals) > EARLIER else 0


def had_late_image(arrivals: Sequence[int], start_ns: int, end_ns: int, period_ns: int) -> bool:
    """If an image that arrived from `start_ns` to `end_ns` came half a period or more after its time. The images before it give
    its time. An image that the driver lost makes the next one late."""
    for i in range(max(EARLIER, bisect_left(arrivals, start_ns)), bisect_right(arrivals, end_ns)):
        due = sorted(arrivals[i - back] + back * period_ns for back in range(1, EARLIER + 1))[EARLIER // 2]
        if 2 * (arrivals[i] - due) >= period_ns:
            return True
    return False


@dataclass(frozen=True)
class SkipLook:
    """What one camera tells the others about its skips."""

    skips: Sequence[tuple[int, bool]]  # (the arrival of the image after the skip, an image was late), in their order
    taken_ns: int  # each skip up to here is in `skips`; 0 for a camera that never gave an image
    period_ns: int
    hub: int | None
    since_ns: int = 0  # the first open: the camera does not count for a moment before it


class SkippedImages:
    """The skips of one camera: where the number of an image that the loop takes is not the next one."""

    def __init__(self, earlier: SkipLook | None = None):
        """`earlier`: the look of the open before. Its skips stay, so that a late camera that opens again still explains them."""
        self.taken_ns = earlier.taken_ns if earlier else 0  # the arrival of the last image that the loop took
        self.since_ns = earlier.since_ns if earlier else 0
        self._number = None  # of the last image, or None when the next one is not compared
        self._open = deque()  # (time, lost images) of each skip that `look` did not judge yet
        skips = earlier.skips if earlier else ()
        self._newest = deque(skips, maxlen=MANY_SKIPS)  # (time, an image was late)
        self._of_slots = deque(skips, maxlen=MANY_SKIPS)  # the one of each slot that lost the most images
        self._slot, self._lost = -1, 0  # of the last one in `_of_slots`
        self._dropped_ns = 0  # the last skip that is not in `_newest`

    def open(self, opened_ns: int) -> None:
        """The camera counts for the others from its first open on, also before its first image."""
        if not self.taken_ns:
            self.since_ns = opened_ns
        self.taken_ns = opened_ns

    def add(self, number: int, arrival_ns: int, compare: bool) -> None:
        """Each image that the loop takes. `compare`: each camera in the gate is `ready`."""
        if compare and self._number is not None and number > self._number + 1:
            self._open.append((arrival_ns, number - self._number - 1))
        self._number = number if compare else None
        self.taken_ns = arrival_ns

    def pause(self) -> None:
        """The loop pauses, for example at the start of a recording: the images of the pause are no skip."""
        self._number = None

    def look(self, arrivals: Sequence[int], spread_ns: int = SPREAD_NS) -> tuple[list[tuple[int, bool]], int, int]:
        """(the judged skips, up to when they are complete, the measured period). A skip is judged when the image after it
        is due, so that a late one is in `arrivals` (`CorruptImages.arrivals`). With more than MANY_SKIPS in the last 10 s, only
        the one of each slot that lost the most images: the newest ones of two cameras that look at different times have no time in
        common, and a stop of the computer is the largest skip of its slot on each camera."""
        period_ns = period_of(arrivals)
        due = []
        while self._open and period_ns and arrivals[-1] >= self._open[0][0] + period_ns:
            due.append(self._open.popleft())
        for newer, (at_ns, lost) in zip(range(len(due) - 1, -1, -1), due):
            slot = at_ns // SLOT_NS
            largest = slot != self._slot or lost > self._lost
            if newer >= MANY_SKIPS and not largest:
                self._dropped_ns = at_ns  # no list keeps it, so it is not judged
                continue
            skip = (at_ns, had_late_image(arrivals, at_ns - period_ns - spread_ns, at_ns + period_ns, period_ns))
            if largest:
                if slot == self._slot:
                    self._of_slots.pop()
                self._slot, self._lost = slot, lost
                self._of_slots.append(skip)
            if len(self._newest) == MANY_SKIPS:
                self._dropped_ns = max(self._dropped_ns, self._newest[0][0])
            self._newest.append(skip)
        many = self._dropped_ns and self._dropped_ns >= self.taken_ns - SPAN_NS
        return list(self._of_slots if many else self._newest), self._open[0][0] - 1 if self._open else self.taken_ns, period_ns


def write_skips(cells: Cells, skips: Sequence[tuple[int, bool]], taken_ns: int, period_ns: int,
                hub: int | None, since_ns: int = 0) -> None:
    """Publish in shared cells with no lock, as `corrupt.write_look`: a skip keeps its cell, and TAKEN is written last."""
    new = {2 * at_ns + late for at_ns, late in skips[-(len(cells) - SKIPS):]}
    free = [i for i in range(SKIPS, len(cells)) if cells[i] not in new]
    added = sorted(new - set(cells[SKIPS:]))
    for i, value in zip(free, added + [0] * len(free)):
        cells[i] = value
    cells[PERIOD] = period_ns
    cells[HUB] = 0 if hub is None else hub + 1
    cells[SINCE] = since_ns
    cells[TAKEN] = taken_ns


def read_skips(cells: Cells) -> SkipLook:
    taken_ns, hub, period_ns = cells[TAKEN], cells[HUB], cells[PERIOD]
    return SkipLook([(value // 2, bool(value % 2)) for value in sorted(cells[SKIPS:]) if value], taken_ns, period_ns,
                    hub - 1 if hub else None, cells[SINCE])


def moments(looks: Sequence[SkipLook]) -> list[int]:
    """The start of each moment at which all cameras skipped, and all of them or none of them had a late image. A camera counts for
    10 s after its last image. A moment that a camera did not pass yet is not in the list."""
    found: list[int] = []
    times = [[at_ns for at_ns, _ in look.skips] for look in looks]
    for start_ns in sorted(set().union(*times)):
        places = [i for i, look in enumerate(looks) if 0 < look.taken_ns and look.taken_ns >= start_ns - SPAN_NS
                  and look.since_ns <= start_ns + look.period_ns + SPREAD_NS]
        members = [looks[i] for i in places]
        if len(members) < 2 or not SKIPPED_TEXT_ON_ONE_HUB and len({look.hub for look in members}) == 1 and members[0].hub:
            continue
        end_ns = start_ns + max(look.period_ns for look in members) + SPREAD_NS
        if found and start_ns - found[-1] <= end_ns - start_ns or any(look.taken_ns < end_ns for look in members):
            continue
        of_each = [[late for _, late in looks[i].skips[bisect_left(times[i], start_ns):bisect_right(times[i], end_ns)]] for i in places]
        if all(of_each) and len({any(late) for late in of_each}) == 1:
            found.append(start_ns)
    return found


def skips_text(found: Sequence[int], now_ns: int, was: bool) -> bool:
    """If the warning `skipped_images` is on: the last 10 s have two moments that are APART_NS or more apart. It stays until
    10 s have none."""
    recent = [at_ns for at_ns in found if now_ns - SPAN_NS <= at_ns <= now_ns]
    return bool(recent) and (was or recent[-1] - recent[0] >= APART_NS)


@dataclass
class TakeMoments:
    """The moments of one take, for the stop answer. Two that are less than APART_NS apart are one."""

    start_ns: int
    count: int = 0
    _last_ns: int = field(default=0, init=False)

    def add(self, found: Sequence[int]) -> None:
        for at_ns in found:
            if at_ns >= max(self.start_ns, self._last_ns + APART_NS):
                self.count, self._last_ns = self.count + 1, at_ns

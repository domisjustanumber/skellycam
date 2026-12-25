"""Which buffer of a camera begins an image, and the count of the corrupt images (specs/unix-capture.md 4.3.3 step 6).

The USB driver of Linux can give one image in several buffers, for example behind a USB hub that loses data. Pure: no
driver call, no clock and no wait. The capture thread of a source writes; each other thread only reads.

The second half compares the cameras of a group (camera-requests.md 1.5 "Several cameras at the same moment"): which corrupt
images all cameras, or all cameras of one USB hub, have at the same moment, and which text a camera gets. The camera loop
uses it for the live warning, and `stop_stats.py` for the stop answer.
"""

import ctypes
import enum
from bisect import bisect_left, bisect_right
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import accumulate

from skellycam.core.ipc.frame_ring.capture_check import has_end_mark, has_start_mark, walk_to_sos

SPAN_NS = 10_000_000_000  # how long an image stays in the list of the last images
APART_NS = 500_000_000  # camera-requests.md 1.5 [U Q68]: one event can corrupt two images within some milliseconds
FILL = b"\x00\xff"
# Several cameras at the same moment (camera-requests.md 1.5)
SPREAD_NS = 10_000_000  # one fault shows in images up to one period apart, and this much more for the arrival
LOOK_BEHIND_NS = 100_000_000  # an image can be in the source, and not yet in the list, for this time
WAIT_NS = 3_000_000_000  # the longest wait for the look of another camera
KEEP_NS = SPAN_NS + 1_000_000_000  # a published time stays longer than an image of another camera needs it
LOOKED, PERIOD, HUB, OPENED, BEFORE, TIMES = range(6)  # the cells of a published look; the times are in the cells from TIMES on
MANY_TIMES = 256  # above it, a look compares no hub beside other places, and no skips: it must stay well under a frame period
type Cells = ctypes.Array | list[int]  # shared cells; a ctypes array is no `Sequence`
CHANCE = 0.001  # camera-requests.md 1.5: a match with a bad cable that is more probable than this by chance proves nothing
LOOK_CELLS = TIMES + 128  # 0.6 s at 200 fps: a full look still reaches the threshold


class Part(enum.Enum):
    EARLY = "early"  # before the first start mark of a start: the source drops it
    IMAGE = "image"  # the first buffer of an image: it gets a number
    PIECE = "piece"  # a later buffer of an image, or only fill bytes: no number


class CorruptImages:
    """The corrupt images and the pieces since the open, and the images of the last 10 s."""

    def __init__(self):
        self.count = self.pieces = 0
        # since the open: the good images, and the corrupt ones with no error flag in any buffer
        self._good = self._odd = 0
        self._recent = deque()  # (arrival, corrupt, the error flag of the driver) of each image

    def add_image(self, arrival_ns: int, corrupt: bool, flagged: bool) -> None:
        self.count += corrupt
        self._good += not corrupt
        self._odd += corrupt and not flagged
        self._recent.append((arrival_ns, corrupt, flagged))
        while self._recent[0][0] < arrival_ns - SPAN_NS:
            self._recent.popleft()

    def flag_last(self) -> None:
        """A later buffer of the last image has the error flag."""
        arrival_ns, corrupt, flagged = self._recent[-1]
        self._odd -= corrupt and not flagged
        self._recent[-1] = (arrival_ns, corrupt, True)

    def add_frame(self, arrival_ns: int, payload: bytes) -> None:
        """One JPEG frame of a source that joins no buffers (4.6.2). One with no start mark also counts as a piece."""
        start = has_start_mark(payload)
        self.add_image(arrival_ns, not (start and has_end_mark(payload) and walk_to_sos(payload)), False)
        self.pieces += not start

    def last_10_s(self, now_ns: int) -> tuple[tuple[tuple[int, bool], ...], int]:
        """The arrival and the error flag of each corrupt image of the last 10 s, and the number of the good images."""
        images = [image for image in tuple(self._recent) if image[0] >= now_ns - SPAN_NS]
        corrupt = tuple((arrival_ns, flagged) for arrival_ns, corrupt, flagged in images if corrupt)
        return corrupt, len(images) - len(corrupt)

    def arrivals(self) -> list[int]:
        """The arrival of each image of the last 10 s, also of one that a newer image replaced (`skipped.py`)."""
        return [arrival_ns for arrival_ns, _, _ in tuple(self._recent)]

    @property
    def own_form(self) -> bool:
        """If the camera can have its own JPEG form: the good images are not more than the images whose marks alone say
        corrupt. The same idea as in `warns`, but over the whole open, so that it costs nothing for each image."""
        return self._odd >= self._good

    def counted(self, now_ns: int) -> tuple[int, ...]:
        """The arrival of each corrupt image of the last 10 s that counts for the warning (camera-requests.md 1.5) [86DB]. An
        image with no error flag counts only while more than half of the images are good: else the camera can have its own
        JPEG form."""
        corrupt, good = self.last_10_s(now_ns)
        return tuple(arrival_ns for arrival_ns, flagged in corrupt if flagged or good > len(corrupt))

    def warns(self, now_ns: int, warned: bool) -> bool:
        """If the warning `corrupt_images` is on, for one camera alone (camera-requests.md 1.5) [86DB]. It comes at two counted
        images of the last 10 s that are APART_NS or more apart, and stays (`warned`) until 10 s have none."""
        times = self.counted(now_ns)
        return bool(times) and (warned or times[-1] - times[0] >= APART_NS)


class ImageJoin:
    """The rule of 4.3.3 step 6 for the buffers of one open, in their order."""

    def __init__(self):
        self.images = CorruptImages()
        self.restart()

    def restart(self) -> None:
        """The driver starts the stream: wait for a start mark. The counts stay."""
        self._early, self._open = True, False

    def add(self, payload: bytes, arrival_ns: int, flagged: bool) -> tuple[Part, bool, int]:
        """(what the buffer is, if it begins a corrupt image, its marks: 1 for the start mark plus 2 for the end mark)."""
        start, end = has_start_mark(payload), has_end_mark(payload)
        marks = start + 2 * end
        if self._early and not start:
            return Part.EARLY, False, marks
        self._early = False
        if not start and (self._open or (payload and not payload.strip(FILL))):
            self.images.pieces += 1
            if self._open and flagged:
                self.images.flag_last()
            self._open = self._open and not end
            return Part.PIECE, False, marks
        self._open = not end
        corrupt = flagged or not (start and end and walk_to_sos(payload))  # [ring 5.2]
        self.images.add_image(arrival_ns, corrupt, flagged)
        return Part.IMAGE, corrupt, marks

    def feeds_clock(self, part: Part, corrupt: bool, flagged: bool) -> bool:
        """If the clock pair of the buffer that `add` just took can feed the clock model (4.3.9 item 3): the first buffer
        of an image that is not corrupt. An image with a fault of the marks only feeds it while the camera seems to
        have its own JPEG form: else such a camera would have no time."""
        return part is Part.IMAGE and (not corrupt or not flagged and self.images.own_form)


# ----- several cameras at the same moment (camera-requests.md 1.5) -----

class CorruptText(enum.Enum):
    """The words of COMPUTER and HUB are in the texts of the UI (camera-requests.md 1.8d): the server gives only the value."""

    NONE = "none"
    CAMERA = "camera"  # the text of the camera: its USB connection, or its USB hub
    COMPUTER = "computer"  # all cameras at the same moment, straight in the computer or on two or more hubs
    HUB = "hub"  # all cameras of one USB hub at the same moment


# The `text` of the warning, for the log. The UI does not show it: it takes its words from `cause`
LOG_TEXTS = {CorruptText.COMPUTER: "corrupt images of all cameras at the same moment",
             CorruptText.HUB: "corrupt images of all cameras of one USB hub at the same moment"}


@dataclass(frozen=True)
class Look:
    """What one camera tells the others: the counted corrupt images, and up to when they are complete."""

    times: Sequence[int]  # in their order, also of the earlier open
    looked_ns: int  # each corrupt image up to here is in `times`; in a take, the last row of the camera
    period_ns: int
    hub: int | None  # `UsbPlace.hub`: 0 is straight in the computer, None is not known
    opened_ns: int  # the time of the open; in a take, the first row; 0 for a camera that never opened
    before_ns: int = 0  # `looked_ns` of the earlier open, or 0
    streams: bool = False  # the camera starts or streams now


def write_look(cells: Cells, now_ns: int, times: Sequence[int], period_ns: int, hub: int | None,
               opened_ns: int) -> None:
    """Publish the look of a camera in shared cells with no lock. A time keeps its cell, and the time of the look is
    written last. Thus a reader never sees a look that is newer than its times. The times of an earlier open stay."""
    counted, old = set(times), {t for t in cells[TIMES:] if t}
    kept = {t for t in old if t >= now_ns - KEEP_NS and (t in counted or t < max(now_ns - SPAN_NS, opened_ns))}
    new = set(sorted(kept | counted)[-(len(cells) - TIMES):])
    free = [i for i in range(TIMES, len(cells)) if cells[i] not in new]
    for i, t in zip(free, sorted(new - old)):
        cells[i] = t
    for i in free[len(new - old):]:
        cells[i] = 0
    cells[PERIOD] = period_ns
    cells[HUB] = 0 if hub is None else hub + 1
    if cells[OPENED] != opened_ns:
        cells[BEFORE] = cells[LOOKED]
        cells[OPENED] = opened_ns
    cells[LOOKED] = now_ns - LOOK_BEHIND_NS


def read_look(cells: Cells, streams: bool, since_ns: int = 0) -> Look:
    """The look of a camera, read in the opposite order of `write_look`. `since_ns`: older times are not read. A camera that was
    removed leaves its last times in its cells."""
    looked_ns, opened_ns, before_ns, hub, period_ns = (cells[i] for i in (LOOKED, OPENED, BEFORE, HUB, PERIOD))
    return Look(sorted(t for t in cells[TIMES:] if t and t >= since_ns), looked_ns, period_ns, hub - 1 if hub else None, opened_ns, before_ns,
                streams)


def _width(looks: Sequence[Look]) -> int:
    return max(look.period_ns for look in looks) + SPREAD_NS


class _Groups:
    """The cameras that one fault of the computer, or of one USB hub, hits together, at each time. The same few sets of cameras
    come again and again, so each set is judged one time."""

    def __init__(self, looks: Sequence[Look], text: CorruptText):
        self._looks, self._text, self._found = looks, text, {}
        # A camera counts from its open to 10 s after its last look. One that opens in the window of an image counts too
        ahead_ns = _width(looks) if looks else 0
        self._spans = [(look.opened_ns - ahead_ns if look.opened_ns > 0 else 1 << 63, look.looked_ns + SPAN_NS,
                        look.before_ns + SPAN_NS if look.before_ns > 0 else 0) for look in looks]

    def at(self, at_ns: int) -> list[tuple[int, list[int]]]:
        """(the window, the places of the cameras in the looks) of each group. With an unknown place there is no group."""
        there = tuple([opened <= at_ns <= until or at_ns <= before for opened, until, before in self._spans])
        if there not in self._found:
            self._found[there] = self._groups([i for i, counts in enumerate(there) if counts])
        return self._found[there]

    def _groups(self, members: list[int]) -> list[tuple[int, list[int]]]:
        hub_of = {i: self._looks[i].hub for i in members}
        hubs = set(hub_of.values())
        if None in hubs:
            return []
        if self._text is CorruptText.COMPUTER:
            groups = [members] if len(hubs) > 1 or hubs == {0} else []  # all on one hub: it is the hub
        else:
            groups = [[i for i in members if hub_of[i] == hub] for hub in hubs - {0}]
        return [(_width([self._looks[i] for i in group]), group) for group in groups if len(group) > 1]


def shared_images(looks: Sequence[Look], text: CorruptText) -> list[set[int]]:
    """For each camera, its corrupt images that all cameras of its group have at the same moment: a window of the longest
    period and SPREAD_NS holds a corrupt image of each one."""
    shared: list[set[int]] = [set() for _ in looks]
    groups = _Groups(looks, text)
    for start_ns in sorted({t for look in looks for t in look.times}):
        for width, places in groups.at(start_ns):
            images = []
            for i in places:
                times = looks[i].times
                images.append(times[bisect_left(times, start_ns):bisect_right(times, start_ns + width)])
                if not images[-1]:
                    break
            else:
                for i, of_camera in zip(places, images):
                    shared[i].update(of_camera)
    return shared


def _has(look: Look, start_ns: int, end_ns: int) -> bool:
    i = bisect_left(look.times, start_ns)
    return i < len(look.times) and look.times[i] <= end_ns


def _waits(looks: Sequence[Look], groups: _Groups, me: int, at_ns: int, now_ns: int) -> bool:
    """If the image of camera `me` at `at_ns`, which is not shared, can still become shared. One other camera of the group that
    looked past it and has no corrupt image near it is enough to say no."""
    if now_ns - at_ns >= WAIT_NS:
        return False
    for width, places in groups.at(at_ns):
        if me in places:
            others = [looks[i] for i in places if i != me]
            if any(other.looked_ns >= at_ns + width and not _has(other, at_ns - width, at_ns + width) for other in others):
                return False
            return any(other.streams and other.looked_ns < at_ns + width for other in others)
    return False


type _Ends = tuple[int, int] | None  # the first and the last image of a list in the last 10 s


def _ends(times: Sequence[int], now_ns: int) -> _Ends:
    first, end = bisect_left(times, now_ns - SPAN_NS), bisect_right(times, now_ns)
    return (times[first], times[end - 1]) if first < end else None


def _reach(*of_lists: _Ends) -> bool:
    """If the images of the lists together reach the threshold of the warning."""
    found = [ends for ends in of_lists if ends]
    return bool(found) and max(last for _, last in found) - min(first for first, _ in found) >= APART_NS


def _teams(looks: Sequence[Look], text: CorruptText) -> list[list[int]]:
    """The cameras whose own faults can look like a fault of the computer or of their hub: all cameras, or all of one hub."""
    if text is CorruptText.COMPUTER:
        return [list(range(len(looks)))]
    return [[i for i, look in enumerate(looks) if look.hub == hub] for hub in {look.hub for look in looks} - {0, None}]


def _proven(looks: Sequence[Look], text: CorruptText, me: int, bad: set[int], shared: list[set[int]], own: dict[int, list[int]],
            known_ns: int = 0) -> set[int]:
    """The shared images of camera `me` that say something, beside the cameras `bad`, which have faults of their own. Two or more
    other cameras that match each other are enough: a shared image is one of each camera at the same moment. One camera alone, or
    the cameras of one hub in the look for the computer, can match a bad camera by chance. `own`: the images that are not shared.
    `known_ns`: older images are not known."""
    def enough(good: list[int]) -> bool:
        hubs = {looks[i].hub for i in good}
        return len(good) > 1 and (text is CorruptText.HUB or len(hubs) > 1 or hubs == {0})

    groups, proven, single, then = _Groups(looks, text), set(), [], []
    for t in sorted(shared[me]):
        for _, places in groups.at(t):
            if me not in places:
                continue
            if enough([i for i in places if i not in bad]):
                proven.add(t)
                continue
            single.append(t)
            # in a take: a camera that had its own faults at another time. It counts with two moments, as in the live text
            good = [i for i in places if i not in bad or not _reach(_ends(own[i], t))]
            if len(good) < len(places) and enough(good):
                then.append(t)
    for t in then:
        if any(APART_NS <= abs(t - other) <= SPAN_NS for other in then[bisect_left(then, t - SPAN_NS):bisect_right(then, t + SPAN_NS)]):
            proven.add(t)
    # c: the share of the last 10 s in which an image would match one of the bad cameras. k: the moments in these 10 s
    around = 2 * _width(looks)
    others = sorted(t for i in bad for t in own[i])
    covered = [0, *accumulate(min(around, after - t) for t, after in zip(others, others[1:]))]
    full_ns = max((looks[i].times[0] for i in bad if len(looks[i].times) >= LOOK_CELLS - TIMES), default=0)
    moments: list[int] = []
    for t in single:
        if not moments or t - moments[-1] >= APART_NS:
            moments.append(t)
    for end, t in enumerate(moments):
        # soon after an open, the window is shorter than 10 s
        since_ns = max(t - SPAN_NS, known_ns, full_ns, *(looks[i].opened_ns for i in bad if looks[i].opened_ns <= t))
        first, last = bisect_left(others, since_ns), bisect_right(others, t) - 1
        start = bisect_left(moments, t - SPAN_NS)
        c = (covered[last] - covered[first] + around) / max(t - since_ns, 1) if last >= first else 0.0
        if end > start and min(c, 1.0) ** (end - start + 1) < CHANCE:
            proven.update(at_ns for at_ns in single if moments[start] <= at_ns < t + APART_NS)
    return proven


def many_times(looks: Sequence[Look]) -> bool:
    """If the looks have more than MANY_TIMES images: then a look leaves out a part of its work."""
    return sum(len(look.times) for look in looks) > MANY_TIMES


def corrupt_text(looks: Sequence[Look], me: int, now_ns: int, was: CorruptText) -> CorruptText:
    """The text that camera `me` shows now; `was` is the text that it showed at its last look. First all cameras are
    compared, then the cameras of its hub. Only the images of `me` since its open count for its text. With more than
    MANY_TIMES images and cameras on several places, the hub is not compared."""
    since_ns = max(looks[me].opened_ns, now_ns - SPAN_NS)

    def mine(times) -> _Ends:
        return _ends(sorted(t for t in times if t >= since_ns), now_ns)

    each = mine(looks[me].times)
    found = mixed = CorruptText.NONE
    if each is None:
        return found
    waiting: list[set[int]] = [set() for _ in looks]  # an image that all cameras can still have is not yet one of the hub
    explained: list[set[int]] = [set() for _ in looks]  # an image of all cameras is no own fault in the look at the hub
    of_all: list[set[int]] = [set() for _ in looks]  # beside own faults of another camera: not of the computer, and not of the hub
    alone: set[int] = set()  # the cameras whose own faults reach the threshold
    # each streaming camera looked past an image before this time, so it does not wait
    looked_ns = min((look.looked_ns for look in looks if look.streams), default=now_ns) - _width(looks)
    many = many_times(looks) and len({look.hub for look in looks}) > 1
    for text in (CorruptText.COMPUTER, CorruptText.HUB):
        team = next((team for team in _teams(looks, text) if me in team), None)
        if team is None or many and text is CorruptText.HUB:
            break
        shared = [images - late for images, late in zip(shared_images(looks, text), waiting)]
        if alone.difference(team):
            shared = [images - others for images, others in zip(shared, of_all)]
        groups = _Groups(looks, text)
        for i in team:
            waiting[i] |= {t for t in looks[i].times if t > looked_ns and t not in shared[i] and _waits(looks, groups, i, t, now_ns)}
        own = {i: set(looks[i].times) - shared[i] - waiting[i] - explained[i] for i in team}
        alone = {i for i in team if _reach(mine(own[i]) if i == me else _ends(sorted(own[i]), now_ns))}
        proven = shared[me]
        if alone and not (me not in alone and was is text and mine(shared[me])):  # a text that shows needs no new proof
            # an old moment is not judged: a part of the 10 s before it is not known any more
            fresh = [{t for t in images if t >= now_ns - SPAN_NS} for images in shared]
            proven = set() if me in alone or max(fresh[me], default=0) < now_ns - WAIT_NS - APART_NS else _proven(
                looks, text, me, alone, fresh, {i: sorted(own[i]) for i in alone}, now_ns - KEEP_NS)
        if alone and not mine(proven):
            # each camera has its text of `warns`, or the one of its hub
            found = CorruptText.CAMERA if was is not CorruptText.NONE or _reach(each) else CorruptText.NONE
            waiting, of_all = [set() for _ in looks], shared
            was = CorruptText.HUB if was is CorruptText.COMPUTER else was  # a text that shows does not go for a moment
            continue
        shared_of_me = mine(proven)
        if shared_of_me and (was is text or _reach(shared_of_me)):
            return text
        explained = of_all = shared
        found = CorruptText.CAMERA if was is CorruptText.CAMERA else CorruptText.NONE
        if mixed is CorruptText.NONE and shared_of_me and _reach(shared_of_me, mine(own[me])):
            mixed = text  # its own images win only when they reach the threshold alone, as in `shared_in_take`
    return mixed if found is CorruptText.NONE else found


def shared_in_take(looks: Sequence[Look]) -> dict[CorruptText, list[set[int]]]:
    """For COMPUTER and for HUB, the shared images of each camera in a whole take. The report does not blame the computer, or a hub,
    in the lines of a camera that reaches the threshold at a time of the take with images that are not shared. The other
    cameras then have only the images of `_proven`. An image that counts for the computer does not count for a hub. Neither does an
    image of all cameras, when a camera that is not on the hub reaches the threshold alone."""
    kinds = {}
    explained: list[set[int]] = [set() for _ in looks]
    computer: list[set[int]] = [set() for _ in looks]
    of_all: list[set[int]] = [set() for _ in looks]
    alone: set[int] = set()
    for text in (CorruptText.COMPUTER, CorruptText.HUB):
        shared = shared_images(looks, text)
        kept: list[set[int]] = [set() for _ in looks]
        for team in _teams(looks, text):
            if alone.difference(team):
                for i in team:
                    shared[i] = shared[i] - of_all[i]
            own = {i: sorted(set(looks[i].times) - shared[i] - explained[i]) for i in team}
            bad = {i for i, times in own.items() if any(_reach(_ends(times, t)) for t in times)}
            for i in set(team) - bad:
                kept[i] = _proven(looks, text, i, bad, shared, own) if bad else shared[i]
            if text is CorruptText.COMPUTER:
                alone, of_all = bad, shared
                explained = shared if any(kept) else explained
        kinds[text] = [images - of_computer for images, of_computer in zip(kept, computer)]
        computer = kinds[CorruptText.COMPUTER]
    return kinds

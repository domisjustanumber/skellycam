"""Which buffer of a camera begins an image, and the count of the corrupt images (specs/unix-capture.md 4.3.3 step 6).

The USB driver of Linux can give one image in several buffers, for example behind a USB hub that loses data. Pure: no
driver call, no clock and no wait. The capture thread of a source writes; each other thread only reads.
"""

import enum
from collections import deque

from skellycam.core.ipc.frame_ring.capture_check import has_end_mark, has_start_mark, walk_to_sos

SPAN_NS = 10_000_000_000  # how long an image stays in the list of the last images
APART_NS = 500_000_000  # camera-requests.md 1.5 [U Q68]: one event can corrupt two images within some milliseconds
FILL = b"\x00\xff"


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

    @property
    def own_form(self) -> bool:
        """If the camera can have its own JPEG form: the good images are not more than the images whose marks alone say
        corrupt. The same idea as in `warns`, but over the whole open, so that it costs nothing for each image."""
        return self._odd >= self._good

    def warns(self, now_ns: int, warned: bool) -> bool:
        """If the warning `corrupt_images` is on (camera-requests.md 1.5) [86DB]. It comes at two corrupt images of the last
        10 s that are APART_NS or more apart, and stays (`warned`) until 10 s have no corrupt image. An image with no
        error flag counts only while more than half of the images are good: else the camera can have its own JPEG form."""
        corrupt, good = self.last_10_s(now_ns)
        times = [arrival_ns for arrival_ns, flagged in corrupt if flagged or good > len(corrupt)]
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

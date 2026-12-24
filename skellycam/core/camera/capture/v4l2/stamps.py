"""The time stamp of each frame of one open, and the kind of time of that open (specs/unix-capture.md 4.3.9 items 2,
4 and 5). Pure: the capture thread gives it the metadata buffers and the frames.
"""

from skellycam.core.camera.capture.v4l2 import meta
from skellycam.core.camera.capture.v4l2.clock import CameraClock, _signed
from skellycam.core.ipc.frame_ring import NO_SAMPLE_NS

WINDOW_NS = 200_000_000  # a stamp more than 200 ms before the arrival is not used [W 4.2]
DECIDE_FRAMES = 30  # no PTS and SCR in this many delivered frames: the kind `driver`
SCALE_LIMIT_S = 1.0  # a PTS this far from the SCR of its frame has another scale
RATE_TOLERANCE = 0.05  # the PTS and the SCR of one clock advance by the same count
NO_FIT_NS = 5_000_000_000  # no fit this long after the first delivered frame: the kind `driver`
KEPT_PARTS = 64
PTS_BLOCKS = 2  # the PTS of a buffer is the stamp of its frame only when this many blocks have a PTS


class Stamps:
    """`kind`: None before the decision, then `camera` or `driver` for the rest of the open."""

    def __init__(self, reason: str | None = None, window_ns: int = WINDOW_NS):
        """`reason`: why the open has no metadata (`no-meta-node`, `meta-setup-failed`); None: the node streams.
        `window_ns`: how long before its arrival a stamp can be (200 ms and the time that the buffers hold)."""
        self.kind = "driver" if reason else None
        self.reason = reason
        self.window_ns = window_ns
        self.model = CameraClock()
        self.driver_kept = True  # the window rule of the buffer time, for the rest of the open
        self.pts_frames = self.pts_missing = self.pts_out_of_window = 0
        self._parts: dict[int, tuple[meta.FramePart, bool]] = {}  # sequence -> (the part, the buffer was flagged)
        self._delivered = self._with_both = self._one_block = self._flagged = 0
        self._first_arrival_ns: int | None = None
        self._first_both: tuple[int, int] | None = None  # (PTS, SCR clock) of the first frame that has both
        self._last_pts: int | None = None

    def add_meta(self, sequence: int, data: bytes, flagged: bool = False) -> None:
        """The metadata buffer of the frame `sequence`. `flagged`: the buffer has the error flag (the driver lost
        blocks, or the frame has an error)."""
        if self.kind == "driver":
            return
        self._parts[sequence] = (meta.frame_part(data), flagged)
        while len(self._parts) > KEPT_PARTS:
            del self._parts[next(iter(self._parts))]

    def drop(self, sequence: int) -> None:
        """A frame that is not delivered (the first buffer of a start): its metadata does not feed the model."""
        self._parts.pop(sequence, None)

    def restart(self) -> None:
        """The driver started the stream again with no `STREAMON` (a resume): the clock of the camera can have
        jumped, so the model starts again. The kind stays. With no kind yet, the 5 s of the decision start again."""
        self._parts.clear()
        self.model.reset()
        self._last_pts = None
        if self.kind is None:
            self._first_arrival_ns = None

    def frame(self, sequence: int, buffer_ns: int, arrival_ns: int, piece: bool = False,
              clean: bool = True) -> int:
        """The `sample_ns` of a delivered frame. `buffer_ns`: the buffer time of the driver. `piece`: a later buffer of
        an image (4.3.3 step 6): it is in no count of the frames. `clean`: the clock pair of this buffer can feed the
        model (`ImageJoin.feeds_clock`). A corrupt buffer can hold image data in the place of a packet header."""
        if not arrival_ns - self.window_ns <= buffer_ns <= arrival_ns:
            self.driver_kept = False
        if self.kind == "driver":
            return buffer_ns if self.driver_kept else NO_SAMPLE_NS
        part, flagged = self._parts.pop(sequence, (None, False))
        self._delivered += 1
        if self._first_arrival_ns is None:
            self._first_arrival_ns = arrival_ns
        # The first block of a frame can hold the PTS of the frame before (4.3.9 item 2). Only a later block shows
        # the PTS of the frame: a buffer with one PTS, and a flagged buffer, give no stamp. A stamp that is one frame
        # early is inside the window, so nothing else would catch it.
        has_pts = part is not None and part.pts is not None
        usable = has_pts and not flagged and part.pts_blocks >= PTS_BLOCKS
        self._one_block += has_pts and part.pts_blocks < PTS_BLOCKS
        self._flagged += has_pts and flagged
        both = usable and part.stc is not None
        self._with_both += both
        if clean and part is not None and part.stc is not None:
            self.model.add(part.stc, part.ns)
        if self.kind is None:
            self._decide(part if both else None, arrival_ns)
            if self.kind is None:
                return NO_SAMPLE_NS
            if self.kind == "driver":
                self._parts.clear()
                return buffer_ns if self.driver_kept else NO_SAMPLE_NS
        # a PTS equal to that of the frame before is not the stamp of this frame either
        fresh = usable and part.pts != self._last_pts
        if has_pts:
            self._last_pts = part.pts
        if piece:
            return NO_SAMPLE_NS
        stamp = self.model.to_ns(part.pts) if fresh else None
        if stamp is None:  # no stamp, or no line after a new start of the model
            self.pts_missing += 1
            return NO_SAMPLE_NS
        if not arrival_ns - self.window_ns <= stamp <= arrival_ns:
            self.pts_out_of_window += 1
            return NO_SAMPLE_NS
        self.pts_frames += 1
        return stamp

    def _decide(self, part, arrival_ns: int) -> None:
        if part is not None and self._first_both is None:
            self._first_both = (part.pts, part.stc)
        if self.model.ready and part is not None:  # the first fit, and a frame with a PTS and an SCR
            # one clock: the PTS is near the SCR of its frame (as a 32-bit difference), and the two advanced by the
            # same count since the first frame. A PTS in milliseconds can be near the SCR by chance, but it advances
            # by far less.
            pts_moved = _signed(part.pts - self._first_both[0])
            scr_moved = _signed(part.stc - self._first_both[1])
            same_scale = (self.model.seconds_apart(part.pts, part.stc) <= SCALE_LIMIT_S
                          and abs(pts_moved - scr_moved) <= RATE_TOLERANCE * abs(scr_moved))
            self.kind, self.reason = ("camera", "fit") if same_scale else ("driver", "pts-scale")
        elif self._delivered >= DECIDE_FRAMES and not self._with_both:
            self.kind, self.reason = "driver", self._no_stamp_reason()
        elif arrival_ns - self._first_arrival_ns > NO_FIT_NS:
            # no decision after 5 s: no fit, or a fit and no frame with a stamp since. The kind must not stay open,
            # because a frame before the decision has no time
            self.kind, self.reason = "driver", self._no_stamp_reason() if self.model.ready else "no-fit"

    def _no_stamp_reason(self) -> str:
        return "pts-one-block" if self._one_block else "meta-flagged" if self._flagged else "no-pts"

    def fill(self, diagnostics: dict) -> None:
        rate = self.model.ticks_per_second
        diagnostics.update(ts_kind=self.kind, ts_kind_reason=self.reason, pts_frames=self.pts_frames,
                           pts_missing=self.pts_missing, pts_out_of_window=self.pts_out_of_window,
                           clock_pairs_rejected=self.model.rejected,
                           camera_clock_hz=round(rate, 1) if rate is not None and self.kind == "camera" else None)

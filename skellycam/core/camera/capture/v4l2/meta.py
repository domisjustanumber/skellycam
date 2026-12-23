"""The blocks of one uvcvideo metadata buffer in the format `UVCH` (specs/unix-capture.md 4.3.9 item 1). Pure.

uvcvideo writes one block for each packet of the frame whose header has an SCR that changed: `struct uvc_meta_buf
{u64 ns; u16 sof; u8 length; u8 flags; u8 buf[];}`, packed [K8]. `ns` is the laptop time (`CLOCK_MONOTONIC`) and `sof`
the USB frame count at which the driver got the packet. The driver gets the packets in groups (one USB transfer, about
4 ms and 32 packets on the system of the measurements). It reads the time for each packet, so the blocks of a group
have `ns` values some microseconds apart (2 to 5 [M]), and the last block of a group is the one that the camera sent
last before that time. `length` and `flags` are the first two bytes of the UVC payload header. For `UVCH` the driver copies
only the standard part of that header: a PTS of 4 bytes when the flag PTS is set, then an SCR of 6 bytes (the clock of
the camera, 4 bytes, and its USB frame count, 11 bits) when the flag SCR is set.
"""

import struct
from typing import NamedTuple

from skellycam.core.camera.capture.v4l2.abi import UVC_STREAM_PTS, UVC_STREAM_SCR

_HEAD = struct.Struct("<QHBB")
_PTS = struct.Struct("<I")
_SCR = struct.Struct("<IH")
GROUP_GAP_NS = 50_000  # two blocks of one USB transfer are less than this apart; two transfers are 125 000 or more


class Block(NamedTuple):
    ns: int
    sof: int
    flags: int
    pts: int | None
    stc: int | None  # the clock of the camera in the SCR
    device_sof: int | None  # the USB frame count of the camera in the SCR


class FramePart(NamedTuple):
    """What the time stamps take from the blocks of one frame (4.3.9 items 2 and 3)."""
    pts: int | None  # the PTS of the last block that has one
    stc: int | None  # the camera clock of the last block of the first USB transfer that has an SCR
    ns: int | None  # the `ns` of that block
    blocks: int
    pts_blocks: int  # how many blocks have a PTS


def blocks(data: bytes) -> list[Block]:
    """Each whole block of `data`. A buffer that ends inside a block gives the blocks before it."""
    out, offset, size = [], 0, len(data)
    while offset + 12 <= size:
        ns, sof, _, flags = _HEAD.unpack_from(data, offset)
        has_pts, has_scr = flags & UVC_STREAM_PTS, flags & UVC_STREAM_SCR
        end = offset + 12 + (4 if has_pts else 0) + (6 if has_scr else 0)
        if end > size:
            break
        at = offset + 12
        pts = stc = device_sof = None
        if has_pts:
            pts = _PTS.unpack_from(data, at)[0]
            at += 4
        if has_scr:
            stc, count = _SCR.unpack_from(data, at)
            device_sof = count & 0x7FF
        out.append(Block(ns, sof, flags, pts, stc, device_sof))
        offset = end
    return out


def frame_part(data: bytes) -> FramePart:
    """The last PTS, and the pair of the clock model, of the blocks of one frame, in one pass. The pair is the SCR of
    the last block of the first group of the frame: it has the least delay between the camera and `ns`."""
    pts = stc = pair_ns = last_ns = None
    first_group = True
    count, with_pts, offset, size = 0, 0, 0, len(data)
    while offset + 12 <= size:
        ns, _, _, flags = _HEAD.unpack_from(data, offset)
        has_pts, has_scr = flags & UVC_STREAM_PTS, flags & UVC_STREAM_SCR
        end = offset + 12 + (4 if has_pts else 0) + (6 if has_scr else 0)
        if end > size:
            break
        if has_pts:
            pts = _PTS.unpack_from(data, offset + 12)[0]
            with_pts += 1
        if first_group and last_ns is not None and ns - last_ns >= GROUP_GAP_NS and stc is not None:
            first_group = False  # the next USB transfer: the pair is complete
        if has_scr and first_group:
            stc, pair_ns = _SCR.unpack_from(data, end - 6)[0], ns
        last_ns = ns
        count += 1
        offset = end
    return FramePart(pts, stc, pair_ns, count, with_pts)

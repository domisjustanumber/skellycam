"""T-UNX-01, 02, 03 and the layout part of T-UNX-30: the V4L2 structs and ioctl numbers of `v4l2/abi.py`
(specs/unix-capture.md A-23, 6.3). No device and no Linux call: the tests run on each system.

The reference values are those of the research layer (`research/usb_cameras/suite/linux/linuxlib/v4l2.py`,
`REF_SIZES`, `REF_OFFSETS`, `REF_IOCTLS`), which ran on a real kernel on LP64.
"""

import ctypes
import struct

import pytest

from skellycam.core.camera.capture.v4l2 import abi

LP64_SIZES = {
    "v4l2_capability": 104, "v4l2_fmtdesc": 64, "v4l2_frmsizeenum": 44, "v4l2_frmivalenum": 52,
    "v4l2_pix_format": 48, "v4l2_format": 208, "v4l2_captureparm": 40, "v4l2_streamparm": 204,
    "v4l2_requestbuffers": 20, "v4l2_timeval": 16, "v4l2_timecode": 16, "v4l2_buffer": 88,
    "v4l2_query_ext_ctrl": 232, "v4l2_ext_control": 20, "v4l2_ext_controls": 32,
}
LP64_OFFSETS = {
    ("v4l2_buffer", "timestamp"): 24, ("v4l2_buffer", "sequence"): 56, ("v4l2_buffer", "m"): 64,
    ("v4l2_buffer", "length"): 72, ("v4l2_format", "fmt"): 8, ("v4l2_streamparm", "parm"): 4,
    ("v4l2_frmivalenum", "u"): 20, ("v4l2_frmsizeenum", "u"): 12, ("v4l2_query_ext_ctrl", "minimum"): 40,
    ("v4l2_query_ext_ctrl", "flags"): 72, ("v4l2_query_ext_ctrl", "dims"): 88, ("v4l2_ext_control", "u"): 12,
    ("v4l2_ext_controls", "controls"): 24,
}
LP64_IOCTLS = {
    "VIDIOC_QUERYCAP": 0x80685600, "VIDIOC_ENUM_FMT": 0xC0405602, "VIDIOC_G_FMT": 0xC0D05604,
    "VIDIOC_S_FMT": 0xC0D05605, "VIDIOC_REQBUFS": 0xC0145608, "VIDIOC_QUERYBUF": 0xC0585609,
    "VIDIOC_QBUF": 0xC058560F, "VIDIOC_DQBUF": 0xC0585611, "VIDIOC_STREAMON": 0x40045612,
    "VIDIOC_STREAMOFF": 0x40045613, "VIDIOC_G_PARM": 0xC0CC5615, "VIDIOC_S_PARM": 0xC0CC5616,
    "VIDIOC_G_EXT_CTRLS": 0xC0205647, "VIDIOC_S_EXT_CTRLS": 0xC0205648, "VIDIOC_ENUM_FRAMESIZES": 0xC02C564A,
    "VIDIOC_ENUM_FRAMEINTERVALS": 0xC034564B, "VIDIOC_QUERY_EXT_CTRL": 0xC0E85667,
    # not in the research layer: `_IOW('V', 68, __u32)` of `include/uapi/linux/videodev2.h`
    "VIDIOC_S_PRIORITY": 0x40045644,
}


def test_t_unx_01_struct_sizes_and_offsets_on_lp64():
    v = abi.build(abi.LP64)
    assert {name: ctypes.sizeof(getattr(v, name)) for name in LP64_SIZES} == LP64_SIZES
    assert {key: getattr(getattr(v, key[0]), key[1]).offset for key in LP64_OFFSETS} == LP64_OFFSETS
    # A-13: `fcntl.ioctl` releases the GIL only for a buffer of 1024 bytes or less
    assert all(ctypes.sizeof(kind) <= 1024 for kind in v.structs)


def test_t_unx_02_ioctl_numbers_on_lp64():
    v = abi.build(abi.LP64)
    assert {name: getattr(v, name) for name in LP64_IOCTLS} == LP64_IOCTLS
    assert set(LP64_IOCTLS) == set(v.ioctls)  # each number that the source can send has a reference value
    assert abi.fourcc("MJPG") == 0x47504A4D and abi.fourcc("UVCH") == 0x48435655
    assert abi.fourcc_text(0x47504A4D) == "MJPG"


def test_t_unx_03_packed_bytes_equal_golden_bytes():
    v = abi.build(abi.LP64)
    buffer = v.v4l2_buffer(index=3, type=abi.BUF_TYPE_VIDEO_CAPTURE, bytesused=70000, flags=abi.BUF_FLAG_ERROR,
                           sequence=41, memory=abi.MEMORY_MMAP, length=1843200)
    buffer.timestamp.tv_sec, buffer.timestamp.tv_usec, buffer.m.offset = 12, 345678, 0x4000
    golden = (struct.pack("<5I4x2q", 3, 1, 70000, 0x40, 0, 12, 345678) + bytes(16)
              + struct.pack("<2IQ2Ii4x", 41, 1, 0x4000, 1843200, 0, 0))
    assert bytes(buffer) == golden

    fmt = v.v4l2_format(type=abi.BUF_TYPE_VIDEO_CAPTURE)
    fmt.fmt.pix.width, fmt.fmt.pix.height, fmt.fmt.pix.pixelformat = 1280, 720, abi.fourcc("MJPG")
    assert bytes(fmt) == struct.pack("<I4x3I", 1, 1280, 720, 0x47504A4D) + bytes(208 - 20)

    pair = (v.v4l2_ext_control * 2)()
    pair[0].id, pair[0].u.value = abi.CID_EXPOSURE_AUTO, 1
    pair[1].id, pair[1].u.value = abi.CID_EXPOSURE_ABSOLUTE, 78
    assert bytes(pair) == (struct.pack("<3Iq", 0x009A0901, 0, 0, 1) + struct.pack("<3Iq", 0x009A0902, 0, 0, 78))
    controls = v.v4l2_ext_controls(which=0, count=2, controls=0x7F0000001000)
    assert bytes(controls) == struct.pack("<3Ii I4x Q".replace(" ", ""), 0, 2, 0, 0, 0, 0x7F0000001000)


@pytest.mark.parametrize("description, buffer_size, dqbuf, fmt_offset, fmt_size, controls_size", [
    (abi.ARM32, 80, 0xC0505611, 4, 204, 24),  # pointer and long 4 bytes, a 64-bit integer aligned to 8
    (abi.I386, 76, 0xC04C5611, 4, 204, 24),   # a 64-bit integer aligned to 4
])
def test_t_unx_30_layout_of_a_32_bit_userspace(description, buffer_size, dqbuf, fmt_offset, fmt_size, controls_size):
    v = abi.build(description)
    assert ctypes.sizeof(v.v4l2_buffer) == buffer_size and v.VIDIOC_DQBUF == dqbuf
    assert ctypes.sizeof(v.v4l2_timeval) == 16  # the 64-bit time layout: two 64-bit integers (A-23)
    assert v.v4l2_format.fmt.offset == fmt_offset and ctypes.sizeof(v.v4l2_format) == fmt_size
    assert ctypes.sizeof(v.v4l2_ext_controls) == controls_size and ctypes.sizeof(v.v4l2_ext_control) == 20
    assert ctypes.sizeof(v.v4l2_query_ext_ctrl) == 232  # its 64-bit members are at offsets that are multiples of 8


def test_t_unx_30_the_host_description_and_the_systems_that_are_refused():
    host = abi.host()
    assert host.pointer == ctypes.sizeof(ctypes.c_void_p) and host.long == ctypes.sizeof(ctypes.c_long)
    assert abi.build(host) is abi.build(host)  # built one time for each description
    assert abi.refusal(abi.LP64, "7.0.0-48-generic") is None
    assert abi.refusal(abi.AbiDescription(pointer=4, long=4, align64=4, x32=True), "7.0.0") == "x32"
    assert abi.refusal(abi.ARM32, "5.4.0-rc1") == "kernel-before-5.6"  # a 32-bit userspace needs kernel 5.6
    assert abi.refusal(abi.ARM32, "5.6.0") is None and abi.refusal(abi.I386, "6.12.3") is None
    assert abi.refusal(abi.ARM32, "not a version") == "kernel-before-5.6"

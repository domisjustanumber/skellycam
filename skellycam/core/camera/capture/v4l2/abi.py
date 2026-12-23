"""The V4L2 structs, ioctl numbers and constants, computed for an ABI description (specs/unix-capture.md A-23).

`build(description)` gives each struct as a `ctypes.Structure` and each ioctl number by the `_IOC` arithmetic from the
size of its struct. At run time the description is `host()`. A test gives the descriptions of other systems. The
layouts follow `include/uapi/linux/videodev2.h` [K27]; the LP64 values equal those of the research layer, which ran on
a real kernel (T-UNX-01, T-UNX-02).

The ioctl encoding is the generic one of the kernel (x86, arm, arm64, riscv): number 8 bits, type 8 bits, size 14
bits, direction 2 bits. Pure: no device, no Linux call.
"""

import ctypes
import functools
import platform
import re
from dataclasses import dataclass
from types import SimpleNamespace

u8, u32, s32, s64, u64 = ctypes.c_uint8, ctypes.c_uint32, ctypes.c_int32, ctypes.c_int64, ctypes.c_uint64


@dataclass(frozen=True)
class AbiDescription:
    """The size of a pointer, the size of a `long` and the alignment of a 64-bit integer, in bytes; `x32`: the x32
    ABI of x86_64, which the source refuses [K28]."""
    pointer: int
    long: int
    align64: int
    x32: bool = False


LP64 = AbiDescription(pointer=8, long=8, align64=8)
ARM32 = AbiDescription(pointer=4, long=4, align64=8)  # 32-bit arm (EABI)
I386 = AbiDescription(pointer=4, long=4, align64=4)


def host() -> AbiDescription:
    """The description of the system that runs the code, measured with `ctypes`."""
    pointer = ctypes.sizeof(ctypes.c_void_p)
    return AbiDescription(pointer=pointer, long=ctypes.sizeof(ctypes.c_long), align64=ctypes.alignment(ctypes.c_int64),
                          x32=pointer == 4 and platform.machine().lower() in ("x86_64", "amd64"))


def refusal(description: AbiDescription, kernel_release: str) -> str | None:
    """Why native capture cannot run on this ABI and kernel, or None (A-23): `x32`, or a 32-bit userspace on a kernel
    before 5.6 (the 64-bit time layout of `v4l2_buffer` came with that release)."""
    if description.x32:
        return "x32"
    if description.pointer == 4:
        found = re.match(r"(\d+)\.(\d+)", kernel_release or "")
        if not found or (int(found.group(1)), int(found.group(2))) < (5, 6):
            return "kernel-before-5.6"
    return None


# ----- constants (videodev2.h, v4l2-controls.h) -----

BUF_TYPE_VIDEO_CAPTURE, BUF_TYPE_META_CAPTURE = 1, 13
MEMORY_MMAP, MEMORY_USERPTR = 1, 2
FIELD_ANY = 0
CAP_VIDEO_CAPTURE, CAP_META_CAPTURE, CAP_STREAMING, CAP_DEVICE_CAPS = 0x1, 0x00800000, 0x04000000, 0x80000000
CAP_TIMEPERFRAME = 0x1000
FRMSIZE_TYPE_DISCRETE = 1
FRMIVAL_TYPE_DISCRETE = 1
BUF_FLAG_ERROR = 0x40
BUF_FLAG_TIMESTAMP_MASK, BUF_FLAG_TIMESTAMP_MONOTONIC = 0xE000, 0x2000
BUF_FLAG_TSTAMP_SRC_MASK, BUF_FLAG_TSTAMP_SRC_EOF, BUF_FLAG_TSTAMP_SRC_SOE = 0x70000, 0x0, 0x10000
CTRL_FLAG_DISABLED, CTRL_FLAG_INACTIVE = 0x1, 0x10
CTRL_WHICH_CUR_VAL = 0
CID_BASE, CID_CAMERA_BASE = 0x00980900, 0x009A0900
PRIORITY_RECORD = 3  # `V4L2_PRIORITY_RECORD` (4.13.1)
CID_AUTO_WHITE_BALANCE, CID_AUTOGAIN, CID_GAIN = CID_BASE + 12, CID_BASE + 18, CID_BASE + 19
CID_POWER_LINE_FREQUENCY, CID_WHITE_BALANCE_TEMPERATURE = CID_BASE + 24, CID_BASE + 26
CID_EXPOSURE_AUTO, CID_EXPOSURE_ABSOLUTE = CID_CAMERA_BASE + 1, CID_CAMERA_BASE + 2
CID_EXPOSURE_AUTO_PRIORITY = CID_CAMERA_BASE + 3  # `exposure_dynamic_framerate`
CID_FOCUS_ABSOLUTE, CID_FOCUS_AUTO = CID_CAMERA_BASE + 10, CID_CAMERA_BASE + 12
EXPOSURE_AUTO, EXPOSURE_MANUAL, EXPOSURE_SHUTTER_PRIORITY, EXPOSURE_APERTURE_PRIORITY = 0, 1, 2, 3  # the menu [K2]
UVC_STREAM_EOF, UVC_STREAM_PTS, UVC_STREAM_SCR, UVC_STREAM_ERR = 0x02, 0x04, 0x08, 0x40  # the UVC payload header


def fourcc(text: str) -> int:
    return ord(text[0]) | ord(text[1]) << 8 | ord(text[2]) << 16 | ord(text[3]) << 24


def fourcc_text(value: int) -> str:
    return "".join(chr(value >> 8 * i & 0xFF) for i in range(4))


PIX_FMT_MJPEG, META_FMT_UVC = fourcc("MJPG"), fourcc("UVCH")
_IOC_WRITE, _IOC_READ = 1, 2


def _ioc(direction: int, number: int, kind) -> int:
    size = ctypes.sizeof(kind)
    assert size < 1 << 14
    return direction << 30 | size << 16 | ord("V") << 8 | number


@functools.cache
def build(description: AbiDescription) -> SimpleNamespace:
    """The structs and ioctl numbers for `description`. `.structs`: each struct; `.ioctls`: name -> number."""
    pointer = u64 if description.pointer == 8 else u32
    unsigned_long = u64 if description.long == 8 else u32
    # a struct with a 64-bit member: on a system that aligns a 64-bit integer to 4 bytes (i386), pack to 4
    wide = {"_pack_": 4} if description.align64 == 4 else {}

    def struct(name, fields, **extra):
        return type(name, (ctypes.Structure,), {"_fields_": fields, **extra})

    def union(name, fields, **extra):
        return type(name, (ctypes.Union,), {"_fields_": fields, **extra})

    v4l2_capability = struct("v4l2_capability", [
        ("driver", ctypes.c_char * 16), ("card", ctypes.c_char * 32), ("bus_info", ctypes.c_char * 32),
        ("version", u32), ("capabilities", u32), ("device_caps", u32), ("reserved", u32 * 3)])
    v4l2_fmtdesc = struct("v4l2_fmtdesc", [
        ("index", u32), ("type", u32), ("flags", u32), ("description", ctypes.c_char * 32), ("pixelformat", u32),
        ("mbus_code", u32), ("reserved", u32 * 3)])
    frmsize_discrete = struct("v4l2_frmsize_discrete", [("width", u32), ("height", u32)])
    frmsize_stepwise = struct("v4l2_frmsize_stepwise", [(name, u32) for name in (
        "min_width", "max_width", "step_width", "min_height", "max_height", "step_height")])
    v4l2_frmsizeenum = struct("v4l2_frmsizeenum", [
        ("index", u32), ("pixel_format", u32), ("type", u32),
        ("u", union("v4l2_frmsize_u", [("discrete", frmsize_discrete), ("stepwise", frmsize_stepwise)])),
        ("reserved", u32 * 2)])
    v4l2_fract = struct("v4l2_fract", [("numerator", u32), ("denominator", u32)])
    frmival_stepwise = struct("v4l2_frmival_stepwise", [("min", v4l2_fract), ("max", v4l2_fract), ("step", v4l2_fract)])
    v4l2_frmivalenum = struct("v4l2_frmivalenum", [
        ("index", u32), ("pixel_format", u32), ("width", u32), ("height", u32), ("type", u32),
        ("u", union("v4l2_frmival_u", [("discrete", v4l2_fract), ("stepwise", frmival_stepwise)])),
        ("reserved", u32 * 2)])
    v4l2_pix_format = struct("v4l2_pix_format", [(name, u32) for name in (
        "width", "height", "pixelformat", "field", "bytesperline", "sizeimage", "colorspace", "priv", "flags",
        "ycbcr_enc", "quantization", "xfer_func")])
    v4l2_meta_format = struct("v4l2_meta_format", [("dataformat", u32), ("buffersize", u32)])
    # the kernel union also holds `struct v4l2_window`, which has pointers: `fmt` gets the alignment of a pointer
    v4l2_format = struct("v4l2_format", [("type", u32), ("fmt", union("v4l2_format_u", [
        ("pix", v4l2_pix_format), ("meta", v4l2_meta_format), ("raw_data", u8 * 200), ("align", pointer)]))])
    v4l2_captureparm = struct("v4l2_captureparm", [
        ("capability", u32), ("capturemode", u32), ("timeperframe", v4l2_fract), ("extendedmode", u32),
        ("readbuffers", u32), ("reserved", u32 * 4)])
    v4l2_streamparm = struct("v4l2_streamparm", [("type", u32), ("parm", union("v4l2_streamparm_u", [
        ("capture", v4l2_captureparm), ("raw_data", u8 * 200)]))])
    v4l2_requestbuffers = struct("v4l2_requestbuffers", [
        ("count", u32), ("type", u32), ("memory", u32), ("capabilities", u32), ("flags", u8), ("reserved", u8 * 3)])
    # the 64-bit time layout on each system: two 64-bit integers [K27]
    v4l2_timeval = struct("v4l2_timeval", [("tv_sec", s64), ("tv_usec", s64)], **wide)
    v4l2_timecode = struct("v4l2_timecode", [
        ("type", u32), ("flags", u32), ("frames", u8), ("seconds", u8), ("minutes", u8), ("hours", u8),
        ("userbits", u8 * 4)])
    v4l2_buffer = struct("v4l2_buffer", [
        ("index", u32), ("type", u32), ("bytesused", u32), ("flags", u32), ("field", u32),
        ("timestamp", v4l2_timeval), ("timecode", v4l2_timecode), ("sequence", u32), ("memory", u32),
        ("m", union("v4l2_buffer_m", [("offset", u32), ("userptr", unsigned_long), ("planes", pointer), ("fd", s32)])),
        ("length", u32), ("reserved2", u32),
        ("r", union("v4l2_buffer_r", [("request_fd", s32), ("reserved", u32)]))], **wide)
    v4l2_query_ext_ctrl = struct("v4l2_query_ext_ctrl", [
        ("id", u32), ("type", u32), ("name", ctypes.c_char * 32), ("minimum", s64), ("maximum", s64), ("step", u64),
        ("default_value", s64), ("flags", u32), ("elem_size", u32), ("elems", u32), ("nr_of_dims", u32),
        ("dims", u32 * 4), ("reserved", u32 * 32)], **wide)
    v4l2_ext_control = struct("v4l2_ext_control", [  # packed in the kernel
        ("id", u32), ("size", u32), ("reserved2", u32),
        ("u", union("v4l2_ext_control_u", [("value", s32), ("value64", s64)], _pack_=1))], _pack_=1)
    v4l2_ext_controls = struct("v4l2_ext_controls", [
        ("which", u32), ("count", u32), ("error_idx", u32), ("request_fd", s32), ("reserved", u32),
        ("controls", pointer)])

    read, write, both = _IOC_READ, _IOC_WRITE, _IOC_READ | _IOC_WRITE
    ioctls = {
        "VIDIOC_QUERYCAP": _ioc(read, 0, v4l2_capability), "VIDIOC_ENUM_FMT": _ioc(both, 2, v4l2_fmtdesc),
        "VIDIOC_G_FMT": _ioc(both, 4, v4l2_format), "VIDIOC_S_FMT": _ioc(both, 5, v4l2_format),
        "VIDIOC_REQBUFS": _ioc(both, 8, v4l2_requestbuffers), "VIDIOC_QUERYBUF": _ioc(both, 9, v4l2_buffer),
        "VIDIOC_QBUF": _ioc(both, 15, v4l2_buffer), "VIDIOC_DQBUF": _ioc(both, 17, v4l2_buffer),
        "VIDIOC_STREAMON": _ioc(write, 18, ctypes.c_int), "VIDIOC_STREAMOFF": _ioc(write, 19, ctypes.c_int),
        "VIDIOC_G_PARM": _ioc(both, 21, v4l2_streamparm), "VIDIOC_S_PARM": _ioc(both, 22, v4l2_streamparm),
        "VIDIOC_G_EXT_CTRLS": _ioc(both, 71, v4l2_ext_controls),
        "VIDIOC_S_EXT_CTRLS": _ioc(both, 72, v4l2_ext_controls),
        "VIDIOC_ENUM_FRAMESIZES": _ioc(both, 74, v4l2_frmsizeenum),
        "VIDIOC_ENUM_FRAMEINTERVALS": _ioc(both, 75, v4l2_frmivalenum),
        "VIDIOC_QUERY_EXT_CTRL": _ioc(both, 103, v4l2_query_ext_ctrl),
        "VIDIOC_S_PRIORITY": _ioc(write, 68, ctypes.c_uint32),
    }
    structs = (v4l2_capability, v4l2_fmtdesc, v4l2_frmsizeenum, v4l2_fract, v4l2_frmivalenum, v4l2_pix_format,
               v4l2_meta_format, v4l2_format, v4l2_captureparm, v4l2_streamparm, v4l2_requestbuffers, v4l2_timeval,
               v4l2_timecode, v4l2_buffer, v4l2_query_ext_ctrl, v4l2_ext_control, v4l2_ext_controls)
    names = {number: name for name, number in ioctls.items()}
    return SimpleNamespace(description=description, structs=structs, ioctls=ioctls, ioctl_names=names,
                           **{kind.__name__: kind for kind in structs}, **ioctls)

# script-purpose: local-study (auto focus off and a focus value in one call or in two, on one C922, ADR-YJ9T)
"""It made the table "The fault of the focus set" of decisions/evidence/YJ9T-lock-check-on-a-real-camera.md.

Run from the root of the repository: `uv run python -B decisions/scripts/measure_v4l2_focus_order.py PORT`, for example
with the USB port 3-1. It opens only the C922 at that port, starts no stream, and puts auto focus back at the end.
"""

import ctypes
import errno
import sys

from check_v4l2_record_priority import OnlyTheSet, Raw, abi, detect, ioctl

USB_ID = "046d:085c"
AUTO, FOCUS = abi.CID_FOCUS_AUTO, abi.CID_FOCUS_ABSOLUTE


def one_call(raw, pairs) -> str:
    items = (raw.v.v4l2_ext_control * len(pairs))()
    for item, (ident, value) in zip(items, pairs):
        item.id, item.u.value = ident, value
    block = raw.v.v4l2_ext_controls(which=abi.CTRL_WHICH_CUR_VAL, count=len(pairs), controls=ctypes.addressof(items))
    try:
        ioctl(raw.system, raw.handles["video"], raw.v.VIDIOC_S_EXT_CTRLS, block)
        return "ok"
    except OSError as error:
        return f"{errno.errorcode[error.errno]} error_idx={block.error_idx}"


def main(port: str) -> None:
    raw = Raw(OnlyTheSet(detect.real_system(), {port: USB_ID}), port, USB_ID)
    print("open", raw.open("video"))
    old = raw.get(AUTO), raw.get(FOCUS)
    print("before: auto, focus", old, flush=True)
    try:
        for _ in range(3):
            print("auto on:", raw.do("set", AUTO, 1), "| one call (auto 0, focus):",
                  one_call(raw, [(AUTO, 0), (FOCUS, old[1])]), "| now", raw.do("get", AUTO), raw.do("get", FOCUS), flush=True)
            print("auto on:", raw.do("set", AUTO, 1), "| two calls: auto 0:", raw.do("set", AUTO, 0),
                  "focus:", raw.do("set", FOCUS, old[1]), "| now", raw.do("get", AUTO), raw.do("get", FOCUS), flush=True)
        print("auto off already, one call:", one_call(raw, [(AUTO, 0), (FOCUS, old[1])]), flush=True)
    finally:
        print("put back auto:", raw.do("set", AUTO, old[0]), "| now", raw.do("get", AUTO), raw.do("get", FOCUS))
        print("close", raw.close("video"))


if __name__ == "__main__":
    main(sys.argv[1])

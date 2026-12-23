"""The reserved USB bandwidth of a camera and of a PC port on Linux (specs/camera-requests.md 3.8, T-REQ-268).

The descriptors are made here, so each test runs on each system and reads no real device. The tests that need a sysfs
tree are in `test_usb_tree.py`. They use the descriptors of this file.
"""
import struct

import pytest

from skellycam.core.device_detection.usb_bandwidth import alternate_reservations, port_limit

DEVICE = bytes([18, 1]) + bytes(16)
VIDEO, AUDIO = 0x0E, 0x01
ISOCHRONOUS, BULK, INTERRUPT = 5, 2, 3


def configuration(number, *parts):
    return bytes([9, 2, 0, 0, 1, number, 0, 0x80, 50]) + b"".join(parts)


def interface(number, alternate, *endpoints, kind=VIDEO, subclass=2):
    return bytes([9, 4, number, alternate, len(endpoints), kind, subclass, 0, 0]) + b"".join(endpoints)


def endpoint(packet, interval=1, attributes=ISOCHRONOUS, superspeed=None, superspeed_plus=None):
    """`packet` is the raw `wMaxPacketSize`. `superspeed` and `superspeed_plus` are the bytes of each interval."""
    parts = struct.pack("<BBBBHB", 7, 5, 0x81, attributes, packet, interval)
    if superspeed is not None:
        parts += struct.pack("<BBBBH", 6, 0x30, 0, 0x80 if superspeed_plus else 0, superspeed)
    if superspeed_plus is not None:
        parts += struct.pack("<BBHI", 8, 0x31, 0, superspeed_plus)
    return parts


CONTROL = interface(0, 0, endpoint(16, 6, INTERRUPT), subclass=1)
# the alternate settings of a real USB 2 camera: 1, 2 and 3 packets in each microframe
USB2 = DEVICE + configuration(1, CONTROL, interface(1, 0), interface(1, 1, endpoint(192)),
                              interface(1, 7, endpoint(2688)), interface(1, 10, endpoint(5056)),
                              interface(1, 11, endpoint(5116)))
USB2_RATES = {1: {0: 0, 1: 12_288_000, 7: 81_920_000, 10: 184_320_000, 11: 195_840_000}}
USB3 = DEVICE + configuration(1, CONTROL, interface(1, 0), interface(1, 1, endpoint(192, superspeed=192)),
                              interface(1, 8, endpoint(1024, superspeed=10240)),
                              interface(1, 11, endpoint(1024, superspeed=49152)))


@pytest.mark.parametrize("descriptors, speed, expected", [
    pytest.param(USB2, 480, USB2_RATES, id="USB 2"),
    pytest.param(USB3, 5000, {1: {0: 0, 1: 12_288_000, 8: 655_360_000, 11: 3_145_728_000}}, id="USB 3"),
    pytest.param(DEVICE + configuration(1, interface(1, 0), interface(1, 1, endpoint(1023))), 12,
                 {1: {0: 0, 1: 8_184_000}}, id="USB 1: an interval of 1 ms"),
    pytest.param(DEVICE + configuration(1, interface(1, 0), interface(1, 1, endpoint(5116, interval=2)),
                                        interface(1, 2, endpoint(5116, interval=4))), 480,
                 {1: {0: 0, 1: 97_920_000, 2: 24_480_000}}, id="a longer interval"),
    pytest.param(DEVICE + configuration(1, interface(1, 0), interface(1, 1, endpoint(1024, superspeed=1,
                                                                                    superspeed_plus=98304))), 10000,
                 {1: {0: 0, 1: 6_291_456_000}}, id="10 Gbit/s with the larger companion"),
    pytest.param(DEVICE + configuration(1, interface(1, 0, endpoint(512, 0, BULK))), 480, {1: {0: 0}}, id="bulk"),
    pytest.param(DEVICE + configuration(1, interface(1, 0), interface(1, 1, endpoint(192)),
                                        interface(2, 0, kind=AUDIO), interface(2, 1, endpoint(200, 4), kind=AUDIO),
                                        interface(3, 0), interface(3, 1, endpoint(384)))
                 + configuration(2, interface(1, 0), interface(1, 1, endpoint(5116))), 480,
                 {1: {0: 0, 1: 12_288_000}, 3: {0: 0, 1: 24_576_000}},
                 id="two video streams; no audio and no other configuration"),
])
def test_t_req_268_the_reservation_of_each_alternate_setting(descriptors, speed, expected):
    assert alternate_reservations(descriptors, speed, configuration=1) == expected


def test_t_req_268_the_limit_of_each_speed():
    assert [port_limit(speed) for speed in (1.5, 12, 480, 5000, 10000, 20000, None)] == [
        None, 9_000_000, 330_000_000, 3_600_000_000, 8_700_000_000, 17_000_000_000, None]

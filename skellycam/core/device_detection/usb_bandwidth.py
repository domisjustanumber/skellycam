"""The USB bandwidth that a camera reserves, from sysfs (Linux; specs/camera-requests.md 3.8).

A UVC camera sends its video through an isochronous endpoint. The host reserves a fixed part of the bus for it while it
streams. The alternate setting of its video streaming interface gives the size of that part. The camera asks for a
size when a stream starts, and Linux takes the smallest alternate setting that holds it. Thus the reservation of a mode
is known only while the camera streams; before that, only the largest one is known.

These functions read files of sysfs only. They open no camera, and they send no request to a hub or to a camera.

The bytes of each interval are those of `usb_endpoint_max_periodic_payload` of the kernel
(https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/usb/core/usb.c#L1126-L1145).
"""
import struct
from dataclasses import dataclass
from pathlib import Path

CONFIGURATION, INTERFACE, ENDPOINT, SUPERSPEED_COMPANION, SUPERSPEED_PLUS_COMPANION = 0x02, 0x04, 0x05, 0x30, 0x31
VIDEO_STREAMING = (0x0E, 0x02)  # the class and the subclass of the interface
TRANSFER_TYPE, ISOCHRONOUS = 0x3, 0x1  # of `bmAttributes` of an endpoint

# `{speed of the link in Mbit/s: the bit/s that all cameras behind one PC port can reserve together}`. Not measured
# [NV]. 12, 480 and 5000 are the limits less the reserved share of the software table of the xHCI driver, rounded:
# (1285 - 129) x 1 byte x 1000/s, (1607 - 322) x 4 bytes x 8000/s and (3906 - 391) x 16 bytes x 8000/s
# (https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/usb/host/xhci.h#L638-L650).
# The faster links are 90 % of the data rate. The driver uses its table only for one old controller; each other
# controller decides itself.
PORT_LIMITS = {12: 9_000_000, 480: 330_000_000, 5000: 3_600_000_000, 10000: 8_700_000_000, 20000: 17_000_000_000}


@dataclass(frozen=True)
class UsbReservation:
    """The reserved bandwidth of one camera, in bit/s."""
    domain: str  # the sysfs name of the device on the PC port, for example "1-4": all behind it share its bandwidth
    now: int  # 0: the camera does not stream
    largest: int  # the most that it can ask for; the sum when it has two video streams
    alternates: dict[int, dict[int, int]]  # {number of the video streaming interface: {alternate setting: bit/s}}


def port_limit(speed: int | float | None) -> int | None:
    """The bit/s that the cameras behind a PC port can reserve together. `speed`: the link of the device on it."""
    return PORT_LIMITS.get(speed)


def alternate_reservations(descriptors: bytes, speed: int | float, configuration: int) -> dict[int, dict[int, int]]:
    """`{video streaming interface: {alternate setting: bit/s}}` of the sysfs file `descriptors` of a USB device, whose
    link has `speed` Mbit/s. An endpoint that is not isochronous reserves nothing. Damaged descriptors raise."""
    found: dict[int, dict[int, int]] = {}
    endpoints: list[tuple[int, int, list[int]]] = []  # (interface, alternate setting, [bytes, bInterval])
    here, setting, last, at = None, None, None, 0
    while at < len(descriptors):
        length, kind = struct.unpack_from("<BB", descriptors, at)
        item = descriptors[at:at + length]
        if length < 2 or len(item) < length:
            raise ValueError(f"a damaged USB descriptor at byte {at}")
        if kind == CONFIGURATION:
            here, setting = item[5], None
        elif kind == INTERFACE:
            setting = (item[2], item[3]) if here == configuration and (item[5], item[6]) == VIDEO_STREAMING else None
            if setting:
                found.setdefault(item[2], {})[item[3]] = 0
        if kind in (INTERFACE, ENDPOINT):
            last = None  # a companion belongs to the endpoint before it
        if kind == ENDPOINT and setting and item[3] & TRANSFER_TYPE == ISOCHRONOUS:
            packet = struct.unpack_from("<H", item, 4)[0]
            last = [(packet & 0x7FF) * (1 + ((packet >> 11) & 0x3)), item[6]]
            endpoints.append((*setting, last))
        elif kind == SUPERSPEED_COMPANION and last and speed >= 5000:
            last[0] = struct.unpack_from("<H", item, 4)[0]
        elif kind == SUPERSPEED_PLUS_COMPANION and last and speed >= 10000:
            last[0] = struct.unpack_from("<I", item, 4)[0]
        at += length
    for interface, alternate, (size, interval) in endpoints:
        found[interface][alternate] += (size * 8 * (8000 if speed >= 480 else 1000)) >> (max(interval, 1) - 1)
    return found


def device_reservation(folder: Path) -> UsbReservation | None:
    """The reservation of the camera whose USB device is the sysfs folder `folder`, for example `.../1-4.3`. None when a
    value is missing or damaged, also after an unplug."""
    try:
        active, configuration = {}, 0
        for item in folder.glob(f"{folder.name}:*.*"):  # "1-4.3:1.1": configuration 1, interface 1
            configuration, number = map(int, item.name.rpartition(":")[2].split("."))
            active[number] = int((item / "bAlternateSetting").read_text())
        alternates = alternate_reservations((folder / "descriptors").read_bytes(),
                                            float((folder / "speed").read_text()), configuration)
        if not alternates:
            return None
        return UsbReservation(domain=folder.name.partition(".")[0],
                              now=sum(rates[active[number]] for number, rates in alternates.items()),
                              largest=sum(max(rates.values()) for rates in alternates.values()), alternates=alternates)
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return None

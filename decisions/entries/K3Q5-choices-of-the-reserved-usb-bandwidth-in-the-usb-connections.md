# K3Q5 — Choices of the reserved USB bandwidth in the USB connections

**Status:** proposed, 2026-12-23 (agent).

## Decision

Rule 8 of [ADR-73SV](73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md) lets the pop-up "USB
connections" show the reserved bandwidth of each camera and of each bus when the data has it. The user accepted this
as the next build step on 2026-12-23. These are the choices of the agent
([`specs/camera-requests.md`](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections) 3.8,
T-REQ-268 and T-REQ-269).

1. **Two values for each camera.** The present reservation comes from the present alternate setting. The largest one
   is the maximum of all alternate settings, not the value of the last one that a mode used. The pop-up shows no value
   for the selected mode: the camera gives it only in the negotiation of a stream.
2. **One domain for each PC port.** The domain key is the sysfs name of the device on the PC port. All cameras behind
   that device share it. A USB 3 hub is two devices, so it is two domains.
3. **The limit of a port is not 80 % of 480 Mbit/s.** It is 330 Mbit/s at USB 2 and 3600 Mbit/s at 5 Gbit/s [NV]. The
   xHCI driver of Linux 7.0 has a software table of the hardware rule
   ([`xhci.h`](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/usb/host/xhci.h#L596-L650)).
   At USB 2 it gives 1607 blocks of 4 bytes for each microframe, and it keeps 20 % free: 1285 x 4 x 8 x 8000 =
   329 Mbit/s. This is an upper bound by the table: the 1285 blocks also pay 26 blocks for each packet, and the
   figures of the cameras leave them out. At USB 3 it gives 3906 blocks of 16 bytes, and it keeps 10 % free: 3600 Mbit/s. The values of 10 and
   20 Gbit/s are 90 % of the data rate, from arithmetic only.
4. **No figure is better than a wrong one.** When one camera of a hub cannot be read, the hub has no figure.
5. **The hub also shows the sum of the largest values** when that sum is more than the limit. Before a start each
   present value is 0, so the sum is the only sign that a hub can be too full.
6. **The pop-up reads again when the state of a camera changes**, only with one figure or more and not during a
   recording. It reads again at the end of a recording. On Windows nothing changes.
7. **The detection reads no descriptors.** Only the route does.
8. **One reader for other code.** `camera_reservation(path)` gives the domain, the present value, the largest value and
   the value of each alternate setting of one camera. The start order of a group can use it.

## Reason

- With a limit of 384 Mbit/s, two USB 2 cameras with 184 (368 together) fit. By the table of the driver they do not
  fit, because each packet also costs 26 blocks. The limit of 330 agrees with the table for this pair, for two cameras
  with 196, which do not fit, and for two with 127, which fit.
- The limit of 330 does not agree with the table for each set. A C922 at the alternate setting 9 (127) with an OV9281 at
  10 (184) is 311, below 330. By the table it needs 548 + 798 = 1346 blocks, so the table refuses it. Nothing is
  measured yet.
- The driver uses this table only for one old Intel controller
  ([`xhci-pci.c`](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/usb/host/xhci-pci.c#L349-L354)).
  Each other controller decides itself. Thus the UI writes "about".

## Consequences

- `UsbNode` of the server contract has the new field `bandwidth`. A host whose server does not give it shows the
  pop-up as before.
- The open work and the weak points are in
  [`specs/camera-requests.md`](../../specs/camera-requests.md#91-not-built) 9.1.

## Evidence

- `usb_endpoint_max_periodic_payload` of the kernel gives the bytes of each interval
  ([`usb.c`](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/usb/core/usb.c#L1126-L1145)),
  and `uvcvideo` takes the smallest alternate setting that holds the request of the camera
  ([`uvc_video.c`](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L2001-L2037)).
- The product code of this branch read the sysfs of the laptop of the measurements (1 run, 2026-12-23, no camera
  streamed). The largest values: 196 Mbit/s for each of the four USB 2 cameras, 2163 and 3146 Mbit/s for the two USB 3
  cameras. The hub with two cameras: 392 Mbit/s of about 330.

## Alternatives rejected

- **A limit of 384 Mbit/s.** It is bus time. It includes the packet overhead and the bit stuffing, and a reservation
  does not.
- **The packet overhead in the figure of each camera.** The figure would then not agree with the figure that other
  tools show, and the overhead that a controller counts is not known.
- **A read each second.** The state of the cameras tells when a reservation changes.

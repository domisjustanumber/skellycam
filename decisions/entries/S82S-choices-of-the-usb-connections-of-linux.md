# S82S — Choices of the USB connections of Linux

**Status:** absorbed into [`specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections`](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections), 2026-12-23 (commit to dom/linux-v4l2-source; was accepted, 2026-12-23 (user; was proposed, 2026-12-22, agent)).

## Decision

Rule 8 of [ADR-73SV](73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md) gives Linux the "USB
connections" pop-up of Windows, from sysfs. These are the choices of the agent for its data
([`specs/camera-requests.md`](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections) 3.8,
T-REQ-267).

1. **One reader for the detection and the route.** A read of sysfs sends no request to a hub or to a camera, and it
   needs no root. So the Linux code has no second, slower read of the ports.
2. **One hub for each controller.** Linux gives an xHCI controller a USB 2 root hub and a USB 3 root hub. The tree
   shows them as one hub, with the USB 3 ports after the USB 2 ports. Windows numbers the ports of a controller in
   the same way. Thus a socket with two free halves counts one time, and `port` of `usb_controller` is one number
   space for each controller.
3. **The name of a controller** comes from the PCI ID list of the system. With no name there, it is
   `USB controller <vendor>:<device>`, or the name of the sysfs folder for a controller that is no PCI device.
4. **A port that the user cannot reach** is a port whose `connect_type` is `hardwired` or `not used`. A port with no
   `connect_type` counts: a system with no firmware table gives none.
5. **No UI change.** The UI shows the chip and the pop-up when the server gives `usb_controller` and the route
   gives nodes.
6. **Not built.** The reserved bandwidth of each camera and of each bus. It needs new fields of the nodes, a read of
   the USB descriptors for a USB 3 camera, and a UI change.

## Reason

- The same data model as Windows needs no new UI code and no new test of the pop-up.
- On the laptop of the measurements, the tree from sysfs agrees with the sockets: seven cameras on one controller,
  two of them behind a hub on one PC port (1 run, 2026-12-22, with the product code of this branch).

## Consequences

- The number of a PC port on Linux is not the port number of sysfs for a USB 3 device.
- The tree is not verified on a system with two or more controllers, with a USB 3 hub, or with a controller that
  is no PCI device. The tests cover these cases against a made sysfs tree only.

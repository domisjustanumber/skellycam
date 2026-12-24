# 4T9Q — The USB port text of a Linux camera

**Status:** proposed, 2026-12-24 (agent; commit to dom/port-identity). The user decided item 1.

## Decision

[`specs/unix-capture.md`](../../specs/unix-capture.md) A-2 has the full rules. The Linux V4L2 capture is not on by default.

1. **A steadier port address (user, Q88, "yes").** Asked: "should cameras without a unique serial number be recognised by a
   steadier port address? The current one includes a USB bus number that can change. Their saved IDs would change once."

**These are choices of the agent and of the supervisor.**

2. **The form.** `v4l2:port:<vid>:<pid>:<controller>/<usb2 or usb3>/<port chain>:<interface>`. The controller is its sysfs path with
   no PCI bus number. When it cannot be read, the name of the interface folder is used, with one log line.
3. **The two sides of a USB 3 socket are two ports.** The `peer` links are not used.
4. **The model is in the text.** Another model in the same socket is another camera.
5. **The restore key** ([`specs/unix-capture.md`](../../specs/unix-capture.md) 4.7.1) is the port text with the serial text. The
   detection keeps it in its row, and the store does not read sysfs again. A record in memory has the same owner check (4.7). This replaces the key input `v4l2:port:<interface folder>` of
   [ADR-HQE5](HQE5-choices-of-fix-lane-4.md).
6. **The hold follows the USB device** (4.3.1 step 9). A held camera whose `camera_id` changes is not opened. The `devnum` is part of
   the check, so another camera in the same socket is not held by mistake.
7. **No migration.** The `camera_id` of each camera with no serial, or with a serial that another camera shares, changes one time.

## Reason

- Item 2: the kernel gives the USB bus numbers in the order in which the controllers start. The UI deletes the settings of a camera
  that it does not find, so one start with other numbers loses them.
- Item 3: a wrong pair of ports gives two cameras one ID, and the detection then refuses the whole list. The kernel pairs the ports
  of a hub that the firmware does not describe by their number only
  ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/usb/core/port.c#L643)).
- Item 5: with two equal cameras that were plugged in again in the other order, and no new detection, the old store gave each camera
  the key of the other one. After a kill of the server, each would get the control values of the other.
- Item 6: a serial text can be shared. The ID of such a camera changes when an equal camera comes or goes.

## Evidence

Sysfs of one laptop, read on 2026-12-24 with no open of a camera: seven cameras, seven IDs. The USB bus numbers were the same in all
19 starts in its journal, so a change of them was not seen. The tests T-UNX-197 to 202 and T-UNX-230 to 233 use a fake sysfs. Not
verified: a dock, an added card, two controllers and an ARM board.

## Alternatives rejected

- **The PCI address of the controller**, as `ID_PATH` of udev has it. It holds a PCI bus number, which can change behind a bridge.
- **The firmware path of the controller**, as libcamera does. A controller on a card or in a dock can have none of its own.
- **The hold by the sysfs folder alone.** Another camera in the same socket would show as a camera that hung.
- **A serial that looks like a version is no serial.** The user said on 2026-12-24 that two of the cameras with such a serial differ
  in other ways. Their names tell them apart, so the rule would tie them to a socket without need.

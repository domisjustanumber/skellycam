# 4T9Q — The USB port text of a Linux camera, and which serial counts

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
5. **A version is no serial.** Digits in two or more groups with dots, or zeros only: the camera uses its port from its first use.
   A user sees this: the settings of such a camera follow the socket.
6. **The restore key** ([`specs/unix-capture.md`](../../specs/unix-capture.md) 4.7.1) is the port text that the detection keeps in its
   row. The store does not read sysfs again. This replaces the key input `v4l2:port:<interface folder>` of
   [ADR-HQE5](HQE5-choices-of-fix-lane-4.md).
7. **The hold follows the USB device** (4.3.1 step 9). A held camera whose `camera_id` changes is not opened. The `devnum` is part of
   the check, so another camera in the same socket is not held by mistake.
8. **No migration.** The `camera_id` of each camera with no serial, or with a version, changes one time.

## Reason

- Item 2: the kernel gives the USB bus numbers in the order in which the controllers start. The UI deletes the settings of a camera
  that it does not find, so one start with other numbers loses them.
- Item 3: a wrong pair of ports gives two cameras one ID, and the detection then refuses the whole list. The kernel pairs the ports
  of a hub that the firmware does not describe by their number only
  ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/usb/core/port.c#L643)).
- Item 5: four cameras of the laptop of the user have the serial `01.00.00` or `01.00.000`, two of each model. The old rule saw the
  fault only while both were plugged in. Alone, each of the two had the same ID, so the settings went from one to the other.
- Item 6: with two equal cameras that were plugged in again in the other order, and no new detection, the old store gave each camera
  the key of the other one. After a kill of the server, each would get the control values of the other.
- Item 7: a serial text that does not look like a version can still be shared, so an ID can still change.

## Evidence

Sysfs of one laptop, read on 2026-12-24 with no open of a camera: seven cameras, seven IDs. The USB bus numbers were the same in all
19 starts in its journal, so a change of them was not seen. The tests T-UNX-197 to 203 and T-UNX-230 to 233 use a fake sysfs. Not
verified: a dock, an added card, two controllers and an ARM board.

## Alternatives rejected

- **The PCI address of the controller**, as `ID_PATH` of udev has it. It holds a PCI bus number, which can change behind a bridge.
- **The firmware path of the controller**, as libcamera does. A controller on a card or in a dock can have none of its own.
- **The hold by the sysfs folder alone.** Another camera in the same socket would show as a camera that hung.

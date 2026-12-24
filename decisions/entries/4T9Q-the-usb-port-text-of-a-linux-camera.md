# 4T9Q — The identity of a Linux camera with no serial of its own

**Status:** proposed, 2026-12-24 (agent; commit to dom/port-identity). The user decided items 1 and 2.

## Decision

[`specs/unix-capture.md`](../../specs/unix-capture.md) A-2 has the full rules. The Linux V4L2 capture is not on by default.

1. **A steadier port address (user, Q88, "yes").** Asked: "should cameras without a unique serial number be recognised by a
   steadier port address? The current one includes a USB bus number that can change. Their saved IDs would change once."

2. **A camera with no serial keeps its settings at each port (user, Q98, "yes", 2026-12-24).** This is the C930e; the AR0234 with
   a version as its serial already did. The user was told the cost: a second C930e that was never seen beside the first can take
   its settings and calibration. On the way there, the user said: "There is a difference between the ar0234 cameras that can be
   used. The ov9281s are identical, so valid issue and still needs your workaround.", and "No, not just the names, there are
   other metadata fields you can also use".

**These are choices of the agent and of the supervisor.**

3. **Three levels.** The serial, else the model (the names, `bcdDevice`, the serial text and the VideoControl units, as one hash),
   else the port. A serial that looks like a version, or only zeros, is not the serial of one unit.
4. **A memory of equal cameras.** A text that two cameras had at the same time is never used again, also after a restart. The
   hashes are files in the data folder, with no salt.
5. **An open camera keeps its ID until its group closes.** Then the row names the ID before, and the UI moves the settings. The open
   gets the USB device of the row, so a Retry never opens an equal camera in its place.
6. **The form of the port text.** `v4l2:port:<vid>:<pid>:<controller>/<usb2 or usb3>/<port chain>:<interface>`. The controller is its sysfs path with
   no PCI bus number. When it cannot be read, the name of the interface folder is used, with one log line.
7. **The two sides of a USB 3 socket are two ports.** The `peer` links are not used.
8. **The model is in the port text.** Another model in the same socket is another camera.
9. **The restore key** ([`specs/unix-capture.md`](../../specs/unix-capture.md) 4.7.1) is the port text with the serial, or with the
   model hash. The detection keeps it in its row, and the store does not read sysfs again. A record in memory has the same owner
   check (4.7). This replaces the key input `v4l2:port:<interface folder>` of [ADR-HQE5](HQE5-choices-of-fix-lane-4.md).
10. **The hold follows the USB device** (4.3.1 step 9). A held camera whose `camera_id` changes is not opened. The `devnum` is part of
   the check, so another camera in the same socket is not held by mistake. The memory of failed cameras follows too.
11. **A stuck USB device costs only its camera** (4.3.1 step 10). The names and the serial are read one time for each plug-in, with a
   thread for each device and one limit of 2 s. An unknown camera whose texts do not come is not listed for that scan.
12. **No migration.** The `camera_id` of each camera with no serial, or with a serial that another camera shares, changes one time.

## Reason

- Item 3: two variants of the AR0234 have one serial text and differ in their names and units. A camera of the same model then keeps
  its settings at each port. Fields that can follow the USB speed are left out.
- Item 4: with no memory, a lone OV9281 has the ID of its twin and takes its settings.
- Item 5: the ID of an open camera would change when an equal camera comes, and the open finds a camera by its ID.
- Item 6: the kernel gives the USB bus numbers in the order in which the controllers start. The UI deletes the settings of a camera
  that it does not find, so one start with other numbers loses them.
- Item 7: a wrong pair of ports gives two cameras one ID, and the detection then refuses the whole list. The kernel pairs the ports
  of a hub that the firmware does not describe by their number only
  ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/usb/core/port.c#L643)).
- Item 9: with two equal cameras that were plugged in again in the other order, and no new detection, the old store gave each camera
  the key of the other one. After a kill of the server, each would get the control values of the other.
- Item 10: a serial text can be shared. The ID of such a camera changes when an equal camera comes or goes.
- Item 11: the reads wait for the lock of the USB device. One stuck camera with a serial failed each detection.

## Evidence

Sysfs of one laptop, read on 2026-12-24 with no open of a camera: seven cameras, seven IDs. The USB bus numbers were the same in all
19 starts in its journal, so a change of them was not seen. The tests T-UNX-197 to 203 and T-UNX-230 to 239 use a fake sysfs. Not
verified: a dock, an added card, two controllers, an ARM board, and the model text of one camera at two USB speeds.

The two OV9281 gave the same identity and equal values in all 26 controls of their extension units: `calbench identify` 0.1.0a1 of
skellycalibrations, 3 reads of each camera on 2026-12-24, GET requests only. So nothing that they report tells them apart, and they
keep the port text.

## Alternatives rejected

- **The PCI address of the controller**, as `ID_PATH` of udev has it. It holds a PCI bus number, which can change behind a bridge.
- **The firmware path of the controller**, as libcamera does. A controller on a card or in a dock can have none of its own.
- **The hold by the sysfs folder alone.** Another camera in the same socket would show as a camera that hung.
- **The port for each camera with a version as its serial.** The user said that two of these cameras differ in other ways. Their
  model tells them apart, so the port would tie their settings to a socket without need.
- **The endpoints, the frame sizes or the firmware text in the model hash.** They can change with the USB speed or need a request
  to the camera.

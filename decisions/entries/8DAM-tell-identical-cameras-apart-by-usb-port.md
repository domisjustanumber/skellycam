# 8DAM — Tell identical cameras apart by the USB port when their serial numbers are equal

**Status:** proposed, 2026-12-18 (an agent; waits for the user).

## Decision

1. Two connected cameras of one model with the same serial number have no usable serial number. On Windows, each of them gets
   its `camera_id` from the USB port, as A-2 of [`unix-capture.md`](../../specs/unix-capture.md) states for Linux.
2. SkellyCam remembers such a model on this computer. A camera of this model then uses the port also when it is alone, so that
   its ID does not depend on the other cameras.
3. The camera list shows one message for these cameras: "Identical cameras: keep each one in the same USB port." The live
   picture shows which camera is which.
4. Each other camera keeps its `camera_id`. A camera of such a model gets a new ID one time, so its saved settings are set
   again one time.

## Reason

- The `camera_id` is a hash of the device path of Windows. The path does not hold the serial number. It holds a short value
  that Windows makes for the parent USB device. The ID of that parent holds the serial number, or a port name.
- The connected DECXIN pairs each have one number for both units: `01.00.00` (model 2CD1) and `01.00.000` (model 2D50). These
  look like firmware versions.
- Windows gives the number to one unit of a pair and a port name to the other. The parent IDs of the two pairs show this. Thus
  the two units can change IDs when the user plugs them in again in another order. Then settings and calibration go to the wrong camera.

## Consequences

- A camera that moves to another port is a new camera for SkellyCam. The message tells the user.
- FreeMoCap takes the IDs from SkellyCam. A calibration with these cameras must be made again one time.

## Evidence

The USB descriptors of five connected cameras on one Windows 11 computer, 2026-12-18, read with a local script that is not
kept. The Global Shutter Camera has another kind of number, `2605160001`; only one unit was connected.

Not tested: the change of IDs after a new plug order. It follows from the rules of Windows
(7.6 item 11 of [`windows-capture.md`](../../specs/windows-capture.md)).

## Alternatives rejected

- **Use the port for each camera.** All users then lose the settings of all cameras one time, and a good serial number is better.
- **Only a message.** The IDs can still change places with no sign.

## Open work

The user decides. Then: the spec (7.2 of `windows-capture.md`), failing tests, the code, and a test that plugs two identical
cameras in again in the other order.

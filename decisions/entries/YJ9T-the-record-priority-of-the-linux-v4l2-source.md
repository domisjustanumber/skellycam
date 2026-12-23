# YJ9T — The RECORD priority of the Linux V4L2 source

**Status:** proposed, 2026-12-23 (agent; commit to dom/exclusive-access).

## Decision

**The user decided these on 2026-12-23.** The words of the user are in quotes.

- Q45, "yes" to: "If both can't work, timestamps win. The app then only warns when another program changes a setting."
- Q52, "yes" to: no V4L2 control events.
- Q53, "yes" to: the names of the programs that hold a camera are shown only on the screen, never in a log, a recording or
  a report. This is built after the lock.
- Q54, "yes" to: the checks on real cameras come after the code review, on one camera at 1280x720 and 30 fps that is not the
  Razer Kiyo Pro. The forced kill and Chromium come last.
- Q58, "yes" to: "Lock the whole time the camera is open", also in the preview. The question said: "Until you close it,
  other programs couldn't change settings SkellyCam doesn't offer, such as white balance. You'd have to set those before
  opening the camera."

**These are choices of the agent.** [`specs/unix-capture.md`](../../specs/unix-capture.md#4131-linux-q786) 4.13.1 has the
full rules.

1. **The place of the call.** The source takes the RECORD priority on the video node at step 7a of the open: after the
   `STREAMON` of the metadata node and before the `REQBUFS` of the video node. This replaces "right after `open()`" of rule
   10 of [ADR-AA4X](AA4X-decisions-of-the-user-on-exclusive-access-of-a-camera.md). The two nodes share the priority, so an earlier call refuses the
   set-up of the metadata node, and the camera time stamps are lost. The source then reads the mode again. A changed mode
   fails the open with `camera-in-use`.
2. **No lock on two kinds of device.** A USB device with more than one VideoStreaming interface: the lock of one stream
   refuses the open of the other stream. Such a device also gives no warning, because its streams can share
   their controls. A driver other than `uvcvideo`: its nodes can share the priority in another way.
3. **The errors.** `EBUSY` fails the open with `camera-in-use`, because another program holds the lock. A hang is a hang of
   the open. An unplug fails the open. With each other error the camera opens as before, with one log line and no failure.
   An `EBUSY` of the close does not replace the call that failed the open in the diagnostics.
4. **The warning with no lock.** Each source states `priority_record`. When it is false, the loop compares each read of the
   controls (one time each second) with the read before it. It gives the warning `control_changed_by_other` for the
   exposure, the gain and the focus, one time for each control until the app sets it or the camera opens again. A read that
   failed is not compared. The loop does not compare with the config: a camera can round a value, and the config holds no
   focus in some modes. The OpenCV source and the Media Foundation source give no such warning.
5. **The texts.** The status and the log have `Camera a1b2: another program changed the gain.` The row of the camera has
   "Another program changed the gain." The same forms are for the exposure and the focus.
6. **What this entry does not build**: the control events, the names, and a take mark for a change that the warning finds. The lists of the spec hold them
   ([10.2](../../specs/unix-capture.md#102-not-built), [10.3](../../specs/unix-capture.md#103-not-verified)).
7. **The focus in two calls.** The source turns auto focus off in one call and sets the value in the next. When the value
   fails, auto focus goes back to its state of before the set (A-17 of the spec). The restore record also holds the state
   between the two calls, so a kill there does not leave auto focus off (4.7 of the spec).

## Reason

- The kernel refuses each set of another handle with `EBUSY` when one handle has the RECORD priority
  ([the check](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/v4l2-core/v4l2-ioctl.c#L3119-L3123)).
  A read or a second look at the values cannot do this.
- uvcvideo keeps this state for each video chain
  ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_driver.c#L2051)).
  The metadata node needs calls that the lock refuses only before it streams. So the order of step 7a gives the lock and
  the time stamps.
- The kernel ends the priority when the file closes, also when the process is killed. Thus no lock can stay.

## Consequences

- While a camera is open, no other program can change its white balance or another setting. A person must set it before.
- A tool that sets a control from a second handle gets `EBUSY` while the app has the camera open.
- An open makes three more calls: `S_PRIORITY`, `G_FMT` and `G_PARM`.

## Evidence

The fake of the tests has the rules of the kernel source (tag v7.0.14). The tests are T-UNX-102, T-UNX-143 to T-UNX-146 and T-UNX-153.

[The check](../scripts/check_v4l2_record_priority.py) ran on one C922. Its first run found the fault that
item 7 fixes. With the two calls, the parts a to f passed ([the results](../evidence/YJ9T-lock-check-on-a-real-camera.md)).
The record of item 7 ran on the fake only. Chromium is not checked. The entry stays `proposed`: the user decides.

## Alternatives rejected

- **The lock right after the open, and no metadata node.** The camera time stamps are lost (Q45).
- **The lock on the metadata node.** It then refuses the calls of the source to its video node.
- **A failed open when the lock is not there.** Q45 asks for a warning only.
- **To set the changed value back.** Two programs can then change it in turn without end.

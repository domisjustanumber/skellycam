# V39H — The start text of a camera that the USB bus refused follows its code

**Status:** absorbed into [`specs/camera-requests.md#15-api`](../../specs/camera-requests.md#15-api),
[`specs/camera-requests.md#18c-the-live-view-of-2026-12-18`](../../specs/camera-requests.md#18c-the-live-view-of-2026-12-18),
[`specs/camera-requests.md#91-not-built`](../../specs/camera-requests.md#91-not-built),
[`specs/unix-capture.md#432-open`](../../specs/unix-capture.md#432-open),
[`specs/unix-capture.md#436-errors`](../../specs/unix-capture.md#436-errors),
[`specs/unix-capture.md#4131-linux-q786`](../../specs/unix-capture.md#4131-linux-q786),
2026-12-24 (commit to dom/linux-ui-texts; was accepted, 2026-12-24 (user, Q86: "Q83-86 yes"; the supervisor asked the question and
relayed the answer). The user accepted the texts of the table. The other items are choices of the agent).

## Decision

The user agreed to a true text for a full USB port, on Linux and on Windows
([ADR-KR28](KR28-answers-of-the-user-of-2026-12-23-on-the-linux-camera-work.md) item 3). These are the choices of the agent. The
words are in [`specs/camera-requests.md`](../../specs/camera-requests.md) 1.5.

1. **The code decides.** Each camera with the code `usb-bandwidth` gets the new text, at each stage. `NO_FRAMES_STAGES` does not
   change, because a camera with another code can also fail at `start stream`.
2. **It comes first.** When a USB reset or another failed camera also has a text, that text comes after it, unchanged.
3. **All errnos of the code get it**: `EIO`, `ENOSPC`, `ENOMEM` and `EFBIG`. The line "What happened" still says "or a device error".
4. **The row, the tile and the tooltip do not change.** Their text for `usb-bandwidth` is true: "USB port out of bandwidth. Try
   another PC port." The UI still does not show the item `start_failure`. The log panel, the log and the API do.
5. **The user accepted the texts of the table below (Q86).** Asked: "should SkellyCam use the clearer texts from the table I showed you
   earlier?" They are built on 2026-12-24. Items 6 to 9 are choices of the agent for the build.
6. **`stream-error`**: only a reason that starts with "stream error" gets the new text. The same code also comes from a fault of the
   program (for example `KeyError`), and the USB connection is then not the cause. Such a failure keeps "Camera failed: <reason>".
7. **The start texts of `no-access` and `first-frame-timeout`** follow items 1 and 2. Their order is that of
   [`specs/camera-requests.md`](../../specs/camera-requests.md) 1.5. For more cameras, "it" becomes "each of them".
8. **The tile and the pop-up "USB connections" show the words of the row**, because they use the same function.
9. **The gain and the focus** have the form of the exposure: "Another program changed the gain. Close it, then set the gain again."

## The texts

Before this entry, a text in this table was wrong, or it did not say what to do.

| Case | Now | Proposal |
|---|---|---|
| `no-access`, row | Camera failed: no access to the video device. | No permission to use this camera. |
| `no-access`, tooltip on Linux | (the reason only) | Add your user to the group "video". Then log out and log in again. |
| `no-access`, start text | It may be in use by another program, unplugged, or still reconnecting. | Your user has no permission to use camera X. (Then the advice of the tooltip.) |
| `first-frame-timeout`, start text on Linux | A camera that opens but sends no frames is usually in use by another program, … | Camera X opened but sent no image. Unplug it and plug it in again. If that does not help, try another cable or USB port. |
| `camera-in-use`, row | In use by another program. | In use by another program. Close that program, then retry. |
| `stalled`, row | Images stopped sending. | Camera stopped sending images. Unplug it and plug it in again. |
| `stream-error`, row | Camera failed: stream error (EIO). | USB connection to this camera failed. Try another cable, port or hub. |
| `open-failed`, row | Camera failed: streamon: EINVAL. (for example) | Camera could not start. Unplug it and plug it in again. |
| `control_changed_by_other`, row | Another program changed the exposure. | Another program changed the exposure. Close it, then set the exposure again. |
| No lock on the settings, log only | Camera X: SkellyCam cannot lock its settings (<reason>); another program can change them | Camera X: another program can change its settings while SkellyCam uses it. Close other camera programs. (<reason>) |
| The backup time stamps, log only | Camera X: the metadata node gives no time stamps (<reason>); the frames get the buffer time of the driver | Camera X does not give its own image times. SkellyCam uses the times of the computer. You do not need to do anything. (<reason>) |

Three more texts can be untrue, and each needs more than new words:

- `usb-bandwidth` with `ENOMEM`, or with `EIO` from a broken descriptor (A-15 of [`specs/unix-capture.md`](../../specs/unix-capture.md)),
  is no full port. It needs a code of its own.
- On Windows, `0xC00D3704` says "in use by another program", and the cause can be the bandwidth.
  [`specs/windows-capture.md`](../../specs/windows-capture.md) 21.4 item 4 has the words. They come with the exclusive access.
- "The USB controller reset" also comes when a person unplugged one requested camera. The app cannot tell the two cases apart.

A camera that gets the backup time stamps after its first images (`no-pts`, `no-fit`) gives no text at all.

## Reason

- Item 1: a stage tells where the open failed, and the code tells why.
- Item 2: two cameras of one group can fail for two reasons, and one text for both was the fault.
- On Linux, a camera that another program uses fails with `EBUSY` before its first frame. Thus a camera with no first frame is not
  "usually in use by another program" there.

## Evidence

Before the change, T-UNX-176 and T-UNX-177 failed. T-UNX-177 showed the wrong text in the answer of the app for `ENOSPC`. The tests use
fakes. No real camera ran with the new text.

## Alternatives rejected

- **Take `start stream` out of `NO_FRAMES_STAGES`.** `camera-in-use` at `STREAMON` would then lose its true text.
- **One text for all failures of a start.** It would again be untrue for one of the cameras.

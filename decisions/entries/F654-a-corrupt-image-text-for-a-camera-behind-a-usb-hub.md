# F654 — A text of its own for corrupt images of a camera behind a USB hub

**Status:** absorbed into [`specs/camera-requests.md#15-api`](../../specs/camera-requests.md#15-api),
[`specs/camera-requests.md#18c-the-live-view-of-2026-12-18`](../../specs/camera-requests.md#18c-the-live-view-of-2026-12-18),
[`specs/camera-requests.md#18d-corrupt-images-in-the-ui`](../../specs/camera-requests.md#18d-corrupt-images-in-the-ui),
[`specs/camera-requests.md#91-not-built`](../../specs/camera-requests.md#91-not-built),
[`specs/recorder.md#82-the-stop-response-r5`](../../specs/recorder.md#82-the-stop-response-r5),
2026-12-24 (commit to dom/linux-ui-texts; was accepted, 2026-12-24 (user, Q91: "Q91 yes"; the supervisor asked the question and
relayed the answer; Q96 yes, 2026-12-24, for the two sentences of item 9). Items 1 to 3 and those two sentences are of the user.
The rest is the choice of the agent).

## Decision

The wish of the user (2026-12-24): "we know USB hubs do odd things, and advise people against using them. I'd like to be able to
detect when frames are getting corrupted due to a hub, so we can tell the user to remove it, but don't need to fix it."

**The user accepted these (Q91).**

1. A camera behind a USB hub with the warning `corrupt_images` gets this text: "This camera's images are getting corrupted, and it's
   connected through a USB hub. Plug it straight into the computer."
2. A camera that is not behind a hub keeps the text of before.
3. The advice about the hub also shows in the question before a recording and in the report after it.

**These are choices of the agent.** The rules in full are in [`specs/camera-requests.md`](../../specs/camera-requests.md) 1.5 and 1.8d.

4. **The rule**: `hub_depth` of `usb_place` is 1 or more. With 0, or when it is not known, the text of before stays.
5. **The text does not say that the hub is the cause.** The program knows only that the images are corrupt and that a hub is there.
6. **One read at each open**, in the camera process, after the open and before the first frame of the loop. A source that cannot
   tell a corrupt image makes no read.
7. **The field `behind_hub`** is in the warning item, and only when it is true. It is in each item of `corrupt_images` of the stop
   answer. No file of a recording has it. The UI reads the field and not the text.
8. **The camera row shows the text whole.** It is longer than the limit of 90 characters, and a cut takes away what to do.
9. **The question and the report** use the words of item 1 in shorter sentences. The user accepted them (Q96): "<camera> is connected
   through a USB hub. Plug it straight into the computer." In the report the line already starts with the name of the camera, so the
   sentence starts with "It's". These parts are choices of the agent: the form for more cameras ("are connected", "Plug them"), and that
   the question names only the cameras behind a hub.

## Reason

- The hub depth is a fact that the program already reads for certify. A new detection of the cause is not necessary for the advice.
- A read in the frame loop can delay a frame. On macOS the read starts a program.
- The warning can end before the recording ends. Thus the report needs the fact in the stop answer.

## Consequences

- The program cannot tell an external hub from a hub in a laptop, a monitor, a dock or the computer. The text can then ask for a thing
  that is not possible.
- A camera that a person moves without a new open keeps its text. A move of the plug ends the stream, so each move gives a new open.

## Evidence

- T-UNX-204 to T-UNX-208, T-REC-61, T-REQ-278 and T-REQ-279.
- `usb_place` on 14 video nodes of the Linux development machine, 2026-12-24, one read each with no open of a camera: 0.25 to 0.39 ms,
  with `time.perf_counter`. The depth was 0 or 1. Not measured on Windows.

## Alternatives rejected

- The detection reads the place, and the config carries it to the camera process: more parts, and it is old after a move.
- A field `hub_depth` in place of `behind_hub`: each client then needs the rule of item 4.

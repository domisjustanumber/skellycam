# 61VF — The settings of an absent camera stay

**Status:** proposed, 2026-12-24 (agent; commit to dom/keep-camera-settings). The user decided item 1.

## Decision

[`specs/camera-requests.md`](../../specs/camera-requests.md) 1.8a has the full rules.

1. **A detection deletes no settings of a camera because the camera is absent (user, Q116, "yes", 2026-12-24).** Asked: "should SkellyCam
   keep them, so they're still there when you plug the camera back in?" At most 50 cameras are stored, the most recently seen
   ones. This applies to Windows, macOS, Linux and FreeMoCap.

**These are choices of the agent.**

2. **A time in each entry** (`lastSeen`). A listed camera never goes. An entry with no time counts as the oldest.
3. **The USB model in each entry** (`usbModel`). A camera of another model with the same ID gets the defaults, when the list has no
   row with that ID.
4. **The entry of an old ID is deleted** when the settings move to the new ID of the camera.
5. **A virtual camera is not stored.**

Item 1 replaces the end of item 11 of [ADR-13D4](13D4-choices-of-the-hot-plug-lane.md): a camera that comes back has its stored settings, not the
defaults. Its tick does not change: while cameras are open, it comes back unticked (Q1061).

## Reason

- Item 1: a Detect, or a start of the app, with one camera unplugged deleted the settings of that camera.
- Item 2: the order of the keys cannot tell the time. A camera ID can have digits only, and a JavaScript object lists such keys first.
- Item 3: with OpenCV on Linux, the ID comes from the number of the video node. Another camera can get the number of an absent one.
- Item 4: another camera that gets the old ID must not get these settings.

## Consequences

- Another camera of the same model gets the settings of an absent one when it gets the same ID, for example in the same port with
  no serial number. Before, this was so only with no detection between the two.
- "Reset all cameras" resets the listed cameras only. An absent camera keeps its stored settings.

## Alternatives rejected

- **No limit.** With OpenCV or by port, one camera can leave an entry for each node or port.
- **A second key for absent cameras.** Each host would need one more key, and an older version would not read it.

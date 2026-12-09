# SW0V — Choices of the apply-at-once lane

**Status:** proposed, 2026-12-09 (agent, the lane dom/ui-apply-at-once; built on these choices).

## Decision

The choices of the lane for [ADR-1P9T](1P9T-decisions-of-the-user-each-camera-setting-applies-at-once-q1433-to-q1438.md).
[`camera-requests.md`](../../specs/camera-requests.md) 1.8a and 1.8b state them; the marks [SW0V n] there are the items.

1. The box `CameraGridSettingsModal.tsx` is the only settings UI of a camera in the app. The row of the side bar and
   the tile open it. The app does not mount `CameraConfigPanel.tsx` and the tree view files since commit 05433c39e.
   Thus the reset of one camera in the box is the reset of the side bar too. The row gets no reset button of its own.
2. The triggers: a pick of a segment or of a list item; for a slider, pointer up, key up and blur; for the exposure
   number, a click of minus or plus, Enter and blur.
3. A request holds only the camera of the change, with its whole desired config. A difference that waits for that
   camera (a prepared copy) goes with it.
4. One lock for each camera, in this order: a recording, a request that holds the camera ("Applying…"), another
   request or a detection, `starting` or `waiting`, `adjusting`. While any request of the UI runs, each camera is
   locked: the server takes one change at a time. The UI does not queue a change.
5. A refused request (an HTTP error or no answer) puts the applied config back into the desired config of each camera
   of the request. An answer that reports a failed camera keeps the change (ADR-Z7F3).
6. A change that the UI does not send now stays in the desired config: a camera with no group, unticked, `failed` or
   `dead`, or locked by a race.
7. "Update Settings" sends each camera that streams, has no lock and has a difference. It is enabled only when such a
   camera exists and no recording and no request of the UI runs.
8. "Reset" of one camera asks no question. It keeps the frame rate (one value for all cameras) and the tick. It sets
   `focus: 'auto'` when the status gives focus `auto: false` and `auto_supported: true`, else null.
9. "Reset all" sits at the place of "Clear" in the footer of the box. Its question shows in the footer, with "Cancel"
   and "Reset". It keeps the ticks: the old "Clear" ticked each camera, and while cameras are open a tick opens a
   camera.
10. During a recording each control of the box is locked, also "Copy to N others", "Update Settings", "Reset" and
    "Reset all". The box does not call `requestGuardedAction`.
11. The disabled reason of the focus and gain sliders during a recording becomes the text of the lock, so the box
    shows one text.
12. The key `clearCameraSettings` leaves `en-english.json`. The other locale files keep it unused until a cleanup.
13. `hasConfigMismatch` keeps its meaning. No component shows it, and the lane adds no mark.
14. A reset of a camera in `AUTO` starts no new search. "Search again" searches.
15. A slider value or a typed number that is not released before the box closes is not sent.

## Reason

1. The code: `CameraTreeItem.tsx` renders `CameraGridSettingsModal`, and no file renders `CameraConfigTreeSection`
   (commit 05433c39e replaced it). A reset button in the row needs room that the minimum width of the side bar does
   not give ([ADR-E6TG](E6TG-decision-of-the-user-on-the-minimum-sidebar-width-q1164.md)).
2. A release is the end of a move. A key up after each arrow key is the end of a keyboard move.
3. The server takes a whole config for each camera. A smaller request needs a server change.
4. `_check_busy` of `camera_group_manager.py` refuses a second apply request with 409 while one runs
   (`request_runs`), and `_check_request` refuses a changed config of a camera in `starting`, `waiting` or
   `adjusting`. A queue hides from the user that a change waits; a disabled control shows it.
5. A control must show what the camera does. A failed camera keeps the edit because "Update Cameras" opens it with
   that config, as today.
6. These are the rules of 1.8 for a camera that is not open.
7. The button must not send a camera that the server refuses (409) or that does not stream.
8. A question for one camera slows the user and protects little. A null focus writes nothing, so it does not give
   auto focus back.
9. The user knows the place of "Clear". A question in the box does not close the box (a click outside closes it).
10. The words of Q1435: no setting can stop a recording.
11. One text for one rule.
12. As the key `recommend` of 1.8.
13. A new mark is a change that nobody asked for.
14. `_apply_change` of `camera_loop.py` keeps the held value of a camera that stays in `AUTO`.
15. The box closes at a click outside; a draft that has no release is not a decision of the user.

## Alternatives rejected

- A queue of one change for each camera: it hides the wait, and the server takes one change of the group at a time.
- A request for each camera of "Reset all": more requests, and each one locks the group.
- A browser `confirm` dialog for "Reset all": a click outside the box closes the box, and the app has no dialog
  component for a plain question (`RecordingInterruptionModal` has the title "Recording in Progress").
- A reset button in the row of the side bar: it needs a wider minimum of the side bar (ADR-E6TG).

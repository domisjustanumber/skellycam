# KR28 — Answers of the user of 2026-12-23 on the Linux camera work

**Status:** absorbed into [`specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11`](../../specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11),
[`specs/unix-capture.md#21-linux-v4l2-uvcvideo`](../../specs/unix-capture.md#21-linux-v4l2-uvcvideo),
[`specs/unix-capture.md#4151-the-linux-work-before-the-merge-37ms`](../../specs/unix-capture.md#4151-the-linux-work-before-the-merge-37ms),
[`specs/unix-capture.md#101-weak-points`](../../specs/unix-capture.md#101-weak-points),
[`specs/unix-capture.md#102-not-built`](../../specs/unix-capture.md#102-not-built),
[`specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections`](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections),
[`specs/windows-capture.md#53-frame-numbers-d27`](../../specs/windows-capture.md#53-frame-numbers-d27),
[`specs/windows-capture.md#1153-focus-at-the-close`](../../specs/windows-capture.md#1153-focus-at-the-close),
2026-12-24 (commit to dom/record-user-decisions; was accepted, 2026-12-23 (user; the supervisor asked the questions and relayed the answers)).

## Decision

The user answered numbered questions on 2026-12-23. This entry holds the lasting answers that no other entry and no spec stated.
(Qn) is the number in that session, not a Q number of this log. The answer to Q49, Q50 and Q51: "Q51 - I've plugged a different hub
in for this and moved cameras around - is it what you need now? Otherwise Q49-54 yes".

1. **No stop order (Q49).** Asked: "drop 'stop the largest camera first' from the plan? Yes." All cameras of a group get the stop at
   the same time.
2. **No start order (Q50).** Asked: "hold off, and build it only if the hub test shows that the order changes how many cameras run?
   Yes." The hub test shows no such change: two of three cameras ran in each of the six orders
   ([ADR-P1J7](P1J7-the-usb-2-bandwidth-of-one-port-on-the-hub-test.md)). Thus the order is not built, and it leaves the merge gate of
   [ADR-37MS](37MS-linux-work-before-the-merge.md) (rules 1 and 2). This is the condition of the user, applied to the measurement.
3. **The start text for `usb-bandwidth` (Q51).** Asked: "when the USB port is full, the app can say the camera 'is usually in use by
   another program'. Fix that wording on Linux and Windows, along with the other UI texts? Yes." It is not built.
4. **The texts of the reserved bandwidth in the pop-up "USB connections" (Q61).** "Q59-62 yes": the user accepts them.
5. **OpenCV on macOS (Q72).** "Otherwise Q68-73 yes": it is a known limit that macOS with OpenCV saves a corrupt image as a good one.
6. **The matching of the frames between the cameras (Q73, Q74).** The user: "Changing how we match frames is a big task that has a
   lot of downstream repercussions in the whole tracking and 3d reconstruction pipeline so is a major job that needs consideration
   across Windows, Linux, Mac, OpenCV and a dedicated session. Leave the frame matching logic as it is on Windows for now, and we'll
   tackle making it more accurate later. For now let's just collect the additional timestamps."
   The gate is shared code. Thus the matching stays by count on each system. It gets a session of its own, at a time that the user
   names. This replaces the part of Q73 that made it the next project after this branch.
7. **Focus and gain after a reopen (Q78).** Yes to: accept for now that focus and gain can stay in manual in two cases. The first is a
   stop in the close of the old stream of a reopen. The second is a reopen whose open fails. The next open repairs only a camera whose
   value did not move. A reopen still keeps focus and gain
   ([ADR-AP5N](AP5N-decisions-of-the-user-on-focus-and-gain-of-step-3c-q1244-to-q1260.md) item 14).
8. **A push while macOS is red (Q63).** Asked: "During the build, allow pushes to your fork when Linux and Windows are green. macOS
   still has to be green before the merge." The user: "Q63, Q64 yes". This is for the branch `dom/linux-v4l2-source` only, because the
   push approval of the user names only that branch (rule 14 of [ADR-37MS](37MS-linux-work-before-the-merge.md)). For each other
   branch, a red CI run still stops each later push.
9. **The default kernel settings.** The user: "before I move any cameras - can you check if/which kernel quirks are enabled that
   changes camera bandwidth allocation? I'd like to test against default linux so users don't need a root command to change kernel
   quirks unless we absolutely need it." This is about the kernel settings in general. The agent applies it to `nodrop`: the
   source works with the value that the system has, and no text asks a person to change it.

## Reason

- Item 1: the tries of the close free a reservation that stays, and an order makes one camera wait for another at the stop. In the
  run that planned the stop of the largest camera first, the next camera still kept its reservation in 9 of 9 rounds, for 0.62 to
  0.65 s. In that run the largest camera also stopped late
  ([ADR-GS8Q](GS8Q-two-bandwidth-tries-at-the-close-and-the-hub-test.md)), so it is weak evidence against the order.
- Item 2: an order cannot make a full set fit. It only decides which camera the bus refuses.
- Item 7: a restore in these cases needs a new open of a camera that must close.

## Consequences

- [ADR-00WR](00WR-pair-the-waiting-frames-by-time.md), a design that matches by time, stays `proposed`. No code of it is built before
  the session of item 6.
- With `nodrop` 0, the driver drops an image with an error. The app then sees only a gap, and most corrupt images give no warning.

## Evidence

- Item 1: [`FINDINGS.md`](../../research/usb_cameras/results/linux/laptop/FINDINGS.md) section 5, the run `bandwidth_stops_1`.
- Item 2: [ADR-P1J7](P1J7-the-usb-2-bandwidth-of-one-port-on-the-hub-test.md), one hub and three cameras.
- Item 3: `NO_FRAMES_STAGES` in `skellycam/core/camera_group/camera_start_failure.py` holds the stage `start stream`.

# KR28 — Answers of the user of 2026-12-23 on the Linux camera work

**Status:** absorbed into [`specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11`](../../specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11),
[`specs/unix-capture.md#101-weak-points`](../../specs/unix-capture.md#101-weak-points),
[`specs/unix-capture.md#102-not-built`](../../specs/unix-capture.md#102-not-built),
[`specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections`](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections),
[`specs/windows-capture.md#53-frame-numbers-d27`](../../specs/windows-capture.md#53-frame-numbers-d27),
[`specs/windows-capture.md#1153-focus-at-the-close`](../../specs/windows-capture.md#1153-focus-at-the-close),
2026-12-24 (commit to dom/record-user-decisions; was accepted, 2026-12-23 (user; the supervisor asked the questions and relayed the answers)).

## Decision

The user answered numbered questions on 2026-12-23. This entry holds the lasting answers that no other entry and no spec stated.
(Qn) is the number in that session, not a Q number of this log. For items 1 to 3, the questions are quoted from the design study, and
the supervisor relayed that the user accepted the recommended answers. This entry has no words of the user for them.

1. **No stop order (Q49).** "Drop 'stop the largest first' from the spec?" Yes. All cameras of a group get the stop at the same time.
2. **No start order for now (Q50).** "Leave the start order unbuilt until the hub run shows a need?" Yes. It is built only when one of
   these is measured: on one hub, one order gives more running cameras than another; or a group that the one-rate rule allows starts
   in one order and gets `usb-bandwidth` in another.
3. **The start text for `usb-bandwidth` (Q51).** "Correct the start warning for `usb-bandwidth`, also on Windows, as a separate
   change?" Yes. The text says that the camera "is usually in use by another program", also when the USB bus refused it. It is not
   built. It comes with the UI texts.
4. **The texts of the reserved bandwidth in the pop-up "USB connections" (Q61).** "Q59-62 yes": the user accepts them.
5. **OpenCV on macOS (Q72).** "Otherwise Q68-73 yes": it is a known limit that macOS with OpenCV saves a corrupt image as a good one.
6. **The matching of the frames between the cameras (Q73, Q74).** The user: "Changing how we match frames is a big task that has a
   lot of downstream repercussions in the whole tracking and 3d reconstruction pipeline so is a major job that needs consideration
   across Windows, Linux, Mac, OpenCV and a dedicated session. Leave the frame matching logic as it is on Windows for now, and we'll
   tackle making it more accurate later. For now let's just collect the additional timestamps."
   The gate is shared code. Thus the matching stays by count on each system. It gets a session of its own, at a time that the user names. This replaces
   the part of Q73 that made it the next project after this branch.
7. **Focus and gain after a reopen (Q78).** Yes to: accept for now that focus and gain can stay in manual in two cases. The first is a
   stop in the close of the old stream of a reopen. The second is a reopen whose open fails. The next open repairs only a camera whose
   value did not move. A reopen still keeps focus and gain
   ([ADR-AP5N](AP5N-decisions-of-the-user-on-focus-and-gain-of-step-3c-q1244-to-q1260.md) item 14).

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
- Item 2 changes step 2 of the build order of [ADR-37MS](37MS-linux-work-before-the-merge.md) rule 2. The user did not say whether
  that step also leaves the merge gate.

## Evidence

- Item 1: [`FINDINGS.md`](../../research/usb_cameras/results/linux/laptop/FINDINGS.md) section 5, the run `bandwidth_stops_1`.
- Item 2: the hub test gave the same number of running cameras in each of six orders
  ([ADR-P1J7](P1J7-the-usb-2-bandwidth-of-one-port-on-the-hub-test.md)). It ran after the design of the question.
- Item 3: `NO_FRAMES_STAGES` in `skellycam/core/camera_group/camera_start_failure.py` holds the stage `start stream`.

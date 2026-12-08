# JHK0 — Decisions of the user of 2026-12-08: Q1243, Q1252 and Q1261

**Status:** accepted, 2026-12-08 (user, his answers of 2026-12-08; commit to dom/native-jpeg-next).

## Decision

The supervisor asked the user these questions. Each had a recommendation, and "yes" accepted it. This entry gives
each question in short form, not word for word.

The answers of the user, word for word:

- "Otherwise Q1243-1252 agree"
- "Q1261 yes"
- "Q1291 b" (a later answer of the same day; rule 4)

The rules:

1. **Q1243.** The user confirms the three test changes of
   [ADR-J0T5](J0T5-decisions-of-the-user-on-the-test-speed-review.md). His first answer to them ended with
   a question mark.
2. **Q1252.** The branch `dom/native-jpeg` in the main folder moves by a fast-forward to the commit that holds the
   tile draw callback of [ADR-ASB7](ASB7-choices-of-the-tile-draw-callback-lane.md). FreeMoCap copies
   `skellycam-ui/src/player/` from that folder. Each later move of that branch needs a new word of the user.
3. **Q1261.** When the player is paused, stepped or moved to a frame, each camera shows row k of that frame.
   During play, the choice of the image stays by time (`specs/player.md` 7.3). The reason of the question: on a
   real take, a paused player showed row k+1 of one camera at frame k, and the 3D data of FreeMoCap for frame k
   comes from row k of each camera. This changes a rule that comes from the file format (SFF-783). It needs a
   spec change and a check against skellyfileformat before any code. The work comes after items 1 and 2 of step
   3c, with the same-frame pause of the preview
   ([ADR-7HA2](7HA2-decisions-of-the-user-on-the-review-of-the-standalone-app-q1238-to-q1242.md)).

4. **Q1291.** Two tests show that the stall watch does not end a camera. The options were: (a) the two tests run
   on the test clock, (b) only F9 does, (c) neither does. The user chose (b). F9 (the watch is off in a close from
   the group flag) runs on the virtual clock, with the check that the watch makes at least 30 rounds in the close
   ([ADR-F4TX](F4TX-lane-l7-shorter-fake-waits-of-the-capture-tests.md)). The OpenCV stall-watch test that streams
   for 10 s stays in real time.

5. **Q1292.** T-PRV-43 failed one time on a loaded machine. The fake camera writer of the preview test server
   gave each frame the clock time of its wake-up, and a late wake-up moved the rate text outside 30.0 ± 0.5 fps.
   The options were: (a) keep the test and accept rare failures under load, (b) the fake writer gives each frame
   its scheduled time, as a hardware timestamp does, (c) a longer window for the rate, (d) T-PRV-43 alone under
   the exclusive lock. The user chose (b). No test, limit or tolerance changed. The user also confirmed the rule of
   [ADR-SV00](SV00-decision-of-the-user-on-docs-files-in-a-mixed-change.md) to the supervisor of the lanes.

## Reason

These are the answers of the user.

## Open work

[open-work.md](../open-work.md)

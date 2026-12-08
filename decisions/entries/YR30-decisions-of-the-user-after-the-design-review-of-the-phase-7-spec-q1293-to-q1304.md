# YR30 — Decisions of the user after the design review of the phase 7 spec: Q1293 to Q1304

**Status:** accepted, 2026-12-08 (user, his answers of 2026-12-08; commit to dom/native-jpeg-next).

## Decision

A design review of the phase 7 spec update found points that only the user can decide. The supervisor asked Q1293
to Q1304 in two rounds. Each question had a recommendation, and "yes" accepted it. This entry gives the rules in
short form, not the questions word for word. The answers of the user, word for word:

- "Q1295 - how does skellycam handle a mix of opencv and native cameras right now? Is it going to be a problem
  having a blend?"
- "Q1296 - a quick test that runs with a single camera and fails is not conclusive for general testing purposes,
  but it proves that system with that camera will fail when running native capture, so should switch that system
  back to OpenCV until things change (different camera, new software version, or OS update)."
- "Otherwise Q1293-1301 agree"
- "Q1302-1303 agree"
- "Q1304 if you get to that scenario, the issue is the camera model, not the native vs opencv path, so just fail
  the camera"

These rules add to [ADR-J83M](J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md).
Rules 5, 9 and 10 replace the step back to OpenCV in the same open of its rule 8. Rule 7 replaces the two turn-on
steps of the product of its rule 12.

1. **Q1293.** In the full run, the probes of alternatives run after all the gate checks. The Kiyo Pro runs last.
   A model whose probe hangs goes on the list of failing models.
2. **Q1294.** A camera on native capture that gives no first frame, hangs, stalls, or whose process ends is a
   wedge. SkellyCam records the model as failing on that machine and makes no other open of that camera. A message
   asks for a replug.
3. **Q1295.** Not enough USB bandwidth and no matching mode give the error of today. They record nothing. A
   failed control at an open leaves the camera on native capture, with a warning.
4. **Q1302.** A camera group uses one source: all native or all OpenCV. There is no blend.
5. **Q1296, Q1303.** A camera model that fails on native capture is recorded as failing on that machine: in a
   quick run, at an open, or by rule 2 or rule 6.
   - While a camera of that model is in use, the machine uses OpenCV for all cameras.
   - With that camera not in use, the other cameras use native capture again, with no new test.
   - A new SkellyCam version removes the record, and the model gets one new try. An OS update makes the system
     unchecked (J83M rule 6).
   - The record of a wedge (rule 2) stays until a full run passes with that model.
   - A failed system check in a certify run, and a known-bad row of a release, turn the system off for each camera.
6. **Q1297 (b).** A camera on native capture fails after it started, also during a recording. The first such
   failure of a model on a machine gives a message that asks for a certify run. The second records the model as
   failing.
7. **Q1298 (a).** The product turns native capture on in one step. All code is written before the first visit.
   The full run tests the frames and the controls on the machines of the user. A system uses native capture in the
   product only when both pass. No native source runs without its exposure control.
8. **Q1299.** A low rate in `MANUAL` gives the error of Windows. It records nothing. In `AUTO`, a model fails by
   its rate only when the exposure search finds no value that holds the rate.
9. **Q1300.** A model that failed the gate of a full run, and a model on the list of a release, return to native
   capture only by a full run that passes on that machine. A quick pass does not bring them back.
10. **Q1304.** A camera that fails on native capture during an open fails: its error shows, and SkellyCam does not
    open it with OpenCV in that open. The other cameras of that open stay as they are. Rule 5 then applies from the
    next open. This is the reading of the supervisor of the answer above.
11. **Q1301.** One certify probe on Linux reads the clock data of the camera (PTS and SCR) from the metadata
    node. It only reads. It changes no driver and no setting. The product stays at tier 0.

## Reason

These are the answers of the user. The review showed that a blend of sources puts two kinds of exposure and of
frame time in one recording, and that no test or real run ever had a blend. The facts about Linux and macOS in
these rules are not verified [NV] until a certify report gives them.

## Open work

[open-work.md](../open-work.md)

# YR30 — Decisions of the user after the design reviews of the phase 7 spec: Q1293 to Q1313

**Status:** accepted, 2026-12-08 (user, his answers of 2026-12-08; commit to dom/native-jpeg-next).

## Decision

Two design reviews of the phase 7 spec update found points that only the user can decide. The supervisor asked
Q1293 to Q1313 in four rounds. Each question had a recommendation, and "yes" accepted it. The later answers
replace some earlier ones. This entry gives only the rules that stay, in short form. The answers of the user that
were not a plain agreement, word for word:

- "Q1296 - a quick test that runs with a single camera and fails is not conclusive for general testing purposes,
  but it proves that system with that camera will fail when running native capture, so should switch that system
  back to OpenCV until things change (different camera, new software version, or OS update)."
- "Q1304 if you get to that scenario, the issue is the camera model, not the native vs opencv path, so just fail
  the camera"
- "Q1305 & 1306 - a failing camera should not force a fallback to OpenCV. Only a complete lack of native capture
  working forces a fallback to OpenCV."
- "Q1308 - agree, but "At 60 fps the group already falls back to 30 fps by itself" must not be true. If the group
  can't start at the selected frame rate, it must fail loudly and say so, not silently fall back to a lower frame
  rate."

These rules add to [ADR-J83M](J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md).
Rules 1 and 2 replace the step back to OpenCV of its rule 8. Rule 6 replaces the two turn-on steps of its rule 12.

1. **Q1310.** A machine uses native capture when its system checks pass and at least one tested camera model
   passes on it. It uses OpenCV for all cameras only when native capture does not work at all: a system check
   fails, or no tested camera passes. A quick run with one camera that fails, on a machine with no other passing
   camera, is this case. A person can put the whole machine on OpenCV with a setting.
2. **Q1304, Q1305, Q1306.** On a machine with native capture, a camera that fails on it fails with its error.
   SkellyCam never opens it with OpenCV, and it never changes the source of another camera. Thus a group never
   has two sources (Q1302).
3. **Q1294, Q1311.** A camera on native capture that gives no first frame, hangs, stalls, or whose process ends
   is a wedge. Only a wedge is recorded. SkellyCam refuses the next open of that model on that machine, with a
   message, until a full certify run passes with it. Each other failure records nothing: the camera gets a new
   try at each open. A stall after the start gives its message each time, as on Windows.
4. **Q1295, Q1309.** Not enough USB bandwidth and no matching mode give the error of today. A failed set of the
   exposure at an open fails the camera, as on Windows. A failed set of focus or gain gives only a warning.
5. **Q1293.** In the full run, the probes of alternatives run after all the gate checks. The Kiyo Pro runs last.
   A model whose probe hangs counts as a wedge of rule 3.
6. **Q1298.** The product turns native capture on in one step. All code is written before the first visit. The
   full run tests the frames and the controls on the machines of the user. No native source runs without its
   exposure control.
7. **Q1299, Q1308.** A rate failure in the app never records a camera model, in `MANUAL` and in `AUTO`. A slow
   camera behaves as on Windows, with the text "Camera is slow. Try adding more light". The rate check of certify
   finds a native route that is slow by itself.
8. **Q1300, Q1307.** A quick run never overrules a full run. A wedge record, a model that failed the gate of a
   full run, and a system that a full run turned off return only by a full run that passes on that machine.
9. **Q1301.** One certify probe on Linux reads the clock data of the camera (PTS and SCR) from the metadata
   node. It only reads. The product stays at tier 0.
10. **Q1312.** On each system, a request for 60 fps never changes the rate by itself. A camera that cannot hold
    60 fps fails with the text "This camera cannot hold 60 fps. Pick 30 fps or add light." The other cameras of
    the group run at 60 fps. This replaces the fall back to 30 fps of `specs/camera-requests.md` 2.4.
11. **Q1313.** The change of rule 10 is its own lane with a design review. It comes after the lanes of step 3c
    and the real-camera tests of the user, before the first full run and push.

The supervisor reads rule 3 with rule 1 like this: a model on the failing list of a certify report gets its try
at an open, but for a model that failed by a hang. The user did not rule on this reading.

## Reason

These are the answers of the user. The reviews showed that a blend of sources puts two kinds of exposure and of
frame time in one recording, and that a record of each failure needs many rules. The facts about Linux and macOS
in these rules are not verified [NV] until a certify report gives them.

## Open work

[open-work.md](../open-work.md)

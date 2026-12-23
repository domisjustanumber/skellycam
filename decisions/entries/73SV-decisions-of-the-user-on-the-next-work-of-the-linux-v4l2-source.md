# 73SV — Decisions of the user on the next work of the Linux V4L2 source

**Status:** accepted, 2026-12-22 (user). Rules 4 and 9 have no absorb document: they are rules for the work of an
agent. Rules 1 and 11 are complete actions. `specs/unix-capture.md` states the other rules.

## Decision

On 2026-12-22 the agent asked the user 29 questions about the open items of the first build
([ADR-5F7E](5F7E-decisions-of-the-user-on-the-first-build-of-the-linux-v4l2-source.md)). Each question had a
recommended answer. The user accepted each one, with the words below, and said "Yes" to the summary. Later that day
the user gave the scope of the modes.

1. **The two entries.** The user accepts
   [ADR-4WZX](4WZX-choices-of-the-first-build-of-the-linux-v4l2-source.md) and
   [ADR-S48M](S48M-choices-after-the-code-review-of-the-linux-v4l2-source.md). The source keeps the name
   `v4l2_native`.
2. **One metadata block.** A frame with one metadata block keeps the driver time. The user: "pass this on to the
   calibration session so it can measure single metadata blocks and determine if they can be trusted for a specific
   camera model." The rule changes for a model only after such a measurement.
3. **The modes.** The user: "we only care about 720p and 30fps and higher modes." The agent reads this as: 720
   lines or more, at 30 fps or more. No test and no measurement runs a mode below that.
4. **The branch and the push.** Each part of the Linux work stays on one branch. The first push goes to the fork
   with no PR, after a review of the last fix and a quick set that passes. Each later push needs its own approval.
   The branch merges into the product branch only after the recording proof of rule 6.
5. **The kind of time in a recording.** The recorder writes, for each camera of a take, which time `sample_ns`
   holds: `camera`, `driver` or `none`. A camera has one value for each recording. The agent writes the field as a
   draft in skellyspecs and does not push it. The user reviews that text. SkellyCam builds against the draft.
   On 2026-12-23 the user accepted the text: the footer line `# sample_time source=<value>` of the video timing
   sidecar (skellyspecs `ADR-TXK4`, not pushed).
6. **The recording proof.** One recording of 60 s through the app with the setting on, with each camera that is
   plugged in but the Razer Kiyo Pro, at 1280x720 and 30 fps. If the USB bus refuses a camera, the proof uses the
   largest set that starts. It passes when no frame is lost, each camera that sends a PTS has camera stamps, the
   generic camera has the driver time with the reason `no-pts`, the restore passes, and each USB reservation is 0
   after the close. The recording stays outside the repository until the user says to delete it.
   On 2026-12-23 the user accepted the proof with five cameras as enough for the merge of rule 4. The merge also
   brings `dom/live-view-fixes` into the product branch.
7. **Bandwidth tests.** The user: "you got a bunch of cameras including a hub, so now you can also implement
   bandwidth tests and the USB tree view that windows has." The bandwidth tests are the bus map, the
   reserved-against-needed test and the contention test of the suite with the hub, and one hardware test of the
   source: each camera starts at the same time, a camera that the bus refuses gets the code `usb-bandwidth`, and
   each reservation is 0 after the close. No test forces a smaller reservation: that needs a driver setting change.
8. **The "USB connections" pop-up on Linux.** Linux gets the pop-up that Windows has. Its data comes from sysfs,
   with no root and no request to a hub or a camera. It can show the reserved bandwidth of each camera and of each
   bus; the UI shows that figure only when the data has it. This replaces the decision that the pop-up is for
   Windows only. That decision and the pop-up are on a branch that this branch does not hold yet.
9. **The Razer Kiyo Pro.** It stays closed in the work of 2026-12-22: the detection, the trials and the recording
   proof hold it. It gets one open, alone, only when the user says so.
10. **The order after that.** The certify turn-on rules, then the UI texts, then the exclusive access and the order
    of a group by USB reservation.
11. **Small actions.** The stale UI message fixture is repaired in its own commit. `FINDINGS.md` of the suite is
    tracked, and the raw output of its runs is not. The suite stays in `research/usb_cameras/`.

## Reason

- A recording through the app is the largest claim that no run has shown. The certify rules and the UI texts
  describe a source that must record first.
- A take that mixes camera stamps and driver times with no field for it misleads each later synchronisation.
- The laptop stopped one time during a run of small modes at up to 640 fps. Those modes are not in use. The cause
  is not known: the laptop stopped again on the same day with no known camera run.

## Consequences

- The one-block rule has no case in the modes of rule 3 on the measured models: the blocks of a frame follow the
  frame rate, about 8000 each second ([the evidence](../evidence/73SV-fast-modes-of-the-linux-cameras.md)).
- The pop-up of rule 8 needs the merge of the branch that holds it.
- "No frame is lost" in rule 6 means: no lost frame that `replaced_count` does not explain. The gate of a group
  takes the frames at the rate of the slowest camera, as on Windows.

## Evidence

- [`evidence/73SV-fast-modes-of-the-linux-cameras.md`](../evidence/73SV-fast-modes-of-the-linux-cameras.md): 23
  runs of the modes above 30 fps on four models, after rule 3.
- [`evidence/73SV-recording-proof-of-the-linux-v4l2-source.md`](../evidence/73SV-recording-proof-of-the-linux-v4l2-source.md):
  the recording proof of rule 6. It passed with five cameras. The app refused the generic camera, so the part of
  rule 6 for that camera did not run.
- [`evidence/73SV-bandwidth-test-of-the-linux-v4l2-source.md`](../evidence/73SV-bandwidth-test-of-the-linux-v4l2-source.md):
  the hardware test of rule 7. The bus refused no camera.

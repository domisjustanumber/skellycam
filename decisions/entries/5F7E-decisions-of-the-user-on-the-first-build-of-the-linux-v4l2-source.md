# 5F7E — Decisions of the user on the first build of the Linux V4L2 source

**Status:** accepted, 2026-12-22 (user). Rules 5 and 7 have no absorb document: they are rules for the work of an agent
and for later lanes. `specs/unix-capture.md` states the other rules.

## Decision

The user tested USB cameras on a Linux laptop on 2026-12-21 and 2026-12-22. The user then asked for native Linux
capture in SkellyCam, with "an equal or better level of camera control as it does on Windows with the MF path". The
agent asked four questions on 2026-12-22. Each question had options, and the user chose one option of each. The
chosen options, word for word:

- Scope: "Source behind a setting (Recommended)": "First correct specs/unix-capture.md with the measured facts (one
  decision entry). Then build the V4L2 frame path and controls (lanes L2 and L6) tests-first against a fake, and try
  them on the real cameras here. It runs only with SKELLYCAM_LINUX_CAPTURE=v4l2. The certify turn-on rules and the UI
  texts come later."
- Time stamps: "Yes, in the first build": "The first V4L2 source already reads the metadata node and stores both
  stamps."
- Place of work: "New worktree from linux-camera-tests".
- Cameras: "Yes, with the test rules (Recommended)": "No sudo, no driver setting change, no unbind or reset of a USB
  device. If the Kiyo Pro stops, I do not touch it and ask you to replug it. Frames stay outside the repository."

The rules:

1. **The first build.** The V4L2 frame path (lane L2 of `specs/unix-capture.md` 4.15) and the V4L2 controls (lane
   L6) are built now, on Linux, tests first against the fake. The agent also tries them on the real cameras of the
   Linux laptop of the user. This changes rule 12 of
   [ADR-J83M](J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md) for
   Linux: the Linux code is not written on Windows before a first visit.
2. **The setting.** The product uses the V4L2 source only when `SKELLYCAM_LINUX_CAPTURE` is `v4l2`. With no
   setting, Linux uses OpenCV, as before. The setting part of the dispatch lands with this build, before the other
   lanes. This changes the order of lane L9 in 4.15 only for the setting.
3. **Later.** The certify turn-on rules (`system_state`, lanes L0, L1, L4 and L10), the UI texts (lane L8) and the
   handoff of the source by the main process (the rest of lane L9) come later. Rule 6 of
   [ADR-YR30](YR30-decisions-of-the-user-after-the-design-review-of-the-phase-7-spec-q1293-to-q1304.md) stays: no
   certify row turns on a part of the native source.
4. **Camera time stamps.** On Linux, the product reads the time stamp of the camera (the UVC PTS and SCR) from the
   metadata node of uvcvideo, in the first build. Each frame keeps the camera stamp and the arrival time. This
   reverses the non-goal of `specs/unix-capture.md` 1.3 for Linux ("the product stays at tier 0"). The product
   changes no driver setting: `hwtimestamps` stays as the system has it.
5. **Real cameras.** The agent can open the cameras of the laptop to try the source. It uses no `sudo`. It changes no
   driver setting. It does not unbind or reset a USB device. When the Razer Kiyo Pro stops, the agent makes no call
   to it and asks the user to plug it in again. Camera frames and recordings stay outside the repository.
6. **The slow-down in dim light.** The user decided on 2026-12-21, in the camera test session: SkellyCam turns
   `exposure_dynamic_framerate` off on each camera that lists it. Its effect needs no measurement.
7. **Which cameras.** The user said in the camera test session: SkellyCam supports any camera, "although probably
   nothing with PTZ". SkellyCam imports no "LED off" command of a vendor. The DECXIN cameras are named by their
   sensor (the OV9281 pair, the AR0234 mono and the AR0234 colour), because two of them have one USB id.

## Reason

The spec of the Linux source was written with no Linux machine. A Linux laptop with nine camera models now gives
measurements, so the code can be tried on real hardware while it is written. The camera stamp is exact to under
0.001 ms from frame to frame on six of the nine models, and the arrival time moves in steps of about 4 ms.

## Consequences

- Each fact of the measurements is a fact of one laptop, one kernel and one USB controller. It is `[NV]` for each
  other system until a certify report gives it.
- A person who sets `SKELLYCAM_LINUX_CAPTURE=v4l2` uses a source that no certify run has passed.

## Evidence

The measurements are in the Evidence section of
[ADR-4WZX](4WZX-choices-of-the-first-build-of-the-linux-v4l2-source.md).

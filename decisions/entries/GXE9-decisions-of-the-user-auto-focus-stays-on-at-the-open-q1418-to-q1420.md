# GXE9 — Decisions of the user: auto focus stays on at the open, Q1418 to Q1420

**Status:** accepted, 2026-12-09 (user, his words of 2026-12-09; commit to dom/focus-auto-on).

## Decision

On 2026-12-09 T-CAP-77 failed on the Kiyo Pro. The user then said, word for word:

> for now, I want to test only for auto focus in skellycertify full tests, and not disable auto-focus on camera open
> until we have more work. This is because we cannot reliably set the focus until a calibration run when the user
> will be in the desired capture location (and thus distance from the camera that we need to focus on). So the
> focus setting work will need to go into a calibration process.

The supervisor asked Q1418 to Q1420. The user answered "agree" to Q1418 and Q1420:

> (Q1418) (a) The row shows "Auto" until the user moves the slider. A move switches auto focus off for that camera
> and sets the value. A stored value is written again at the next open. The close gives auto focus back, as today.
> The only code that goes away is the write "auto focus off" at an open with no stored value. [...] The Q1415 note
> is then not needed as a separate lane: the row says "Auto", and no value is written back from the camera.

> (Q1420) T-CAP-77 stays as a measurement that records the result for each camera, and it is no longer a gate for a
> release. The spec records the result of today: true position on the C930e and the c922, not on the Kiyo Pro. The
> calibration work needs this fact.

On Q1419 he said: "we need to check if turning auto focus off blurs the image so we can flag that model of camera".

The rules:

1. **No focus write without a value.** An open writes focus only when the config holds a focus value. With no
   value, the open makes no focus write, and the camera stays as found.
2. **The row "Focus".** It shows "Auto" until the user moves the slider. A move turns auto focus off for that camera
   and sets the value. The product writes a stored value again at the next open.
3. **The close** restores each control that the product changed, as today. Thus it gives auto focus back after a
   focus write.
4. **No value from the camera.** The product does not store the focus that the camera reads as a value of the user.
   There is no separate UI note for a camera whose focus read is not true. This replaces Q1415 (a).
5. **T-CAP-77 is a measurement.** It keeps its steps and records the result for each camera. It is not a gate for a
   release.
6. **The result of 2026-12-09** (M-CAP-7): the focus read with auto focus on is the true position on the C930e and
   the C922. It is not the true position on the Kiyo Pro.
7. **Later work.** A check of auto focus in the certify level `full` flags a camera model whose image blurs when
   auto focus goes off (Q1419). The focus setting goes into a calibration process.

The rules of the entries that this entry supersedes:

| Rule | Result |
|---|---|
| [ADR-4RBJ](4RBJ-decisions-of-the-user-on-step-3c-focus-gain-and-the-opencv-stage.md) 1 | stays: [1.2](../../specs/windows-capture.md#12-scope), [14.2](../../specs/windows-capture.md#142-windows-the-temporary-setting-and-the-deletion-d8) |
| 4RBJ 2 | changed by rules 1 to 3; the manual focus controls stay: [1.8](../../specs/camera-requests.md#18-ui) |
| 4RBJ 3, 4 | stay: [1.8](../../specs/camera-requests.md#18-ui), [1.3d](../../specs/camera-requests.md#13d-gain-in-the-search-step-3c-item-2) |
| 4RBJ 5 | stays: [head notes](../../specs/windows-capture.md#phase-3-capture-specification-windows-native-capture-3a-3b-3c) |
| 4RBJ 6 | stays: [merge and push](../../.claude/skills/supervise-lanes/SKILL.md#merge-and-push) |
| [ADR-AP5N](AP5N-decisions-of-the-user-on-focus-and-gain-of-step-3c-q1244-to-q1260.md) 1, 9, 14 | stay, for a focus that the product wrote: [11.5.3](../../specs/windows-capture.md#1153-focus-at-the-close) |
| AP5N 10, 13, 16 | stay, for the write of a focus value: [11.5.2](../../specs/windows-capture.md#1152-focus-at-the-open-item-1) |
| AP5N 3, 4, 15, 19 | stay: [11.5.4](../../specs/windows-capture.md#1154-manual-focus-config-api-and-status) |
| AP5N 2, 8 | stay: [11.5.5](../../specs/windows-capture.md#1155-gain-item-2) |
| AP5N 6 | stays: [11.5.7](../../specs/windows-capture.md#1157-sources-systems-and-facts-not-verified) |
| AP5N 5, 11, 18 | stay: [1.3d](../../specs/camera-requests.md#13d-gain-in-the-search-step-3c-item-2), [16.8](../../specs/windows-capture.md#168-tests-of-step-3c-items-1-and-2-focus-and-gain) |
| AP5N 7 | stays, for a value that the user set: [1.8](../../specs/camera-requests.md#18-ui) |
| AP5N 12 | changed by rule 5 |
| AP5N 17 | changed for focus: a reopen writes focus again only when the config holds a focus value. Gain stays. |

No rule is void.

## Reason

These are the words of the user. Before a calibration run, the product cannot know the distance to focus on.

## Evidence

T-CAP-77 (`skellycam/tests/capture/test_hardware_focus_gain.py`), 2026-12-09, Windows development machine, real
cameras. The steps: read focus with auto focus on, then `Set(Focus, value read, Manual)`, then compare the sharpness.

- C930e and C922: pass (the sharpness after is at least 0.8 of the sharpness before).
- Kiyo Pro: 4 runs of 4 fail. Value read with auto on: 65 each time. Read-back after the set: auto off, 65.
  Sharpness before/after: 1612/524, 1374/557, 1554/561, 1543/565. Each restore was ok. No wedge.
- Linux and macOS: not verified.

## Consequences

- [ADR-T34V](T34V-choices-of-the-auto-focus-stays-on-spec.md) (proposed) holds the choices of the spec lane.
- The certify check `<label>:auto-off:af` of `specs/certify.md` still names a focus write at each open. A later
  certify lane changes it (rule 7).
- `decisions/open-work.md` has no room for the items of rule 7. `specs/windows-capture.md` 11.5.7 states them.

## Open work

[open-work.md](../open-work.md)

# T34V — Choices of the spec of auto focus that stays on at the open

**Status:** proposed, 2026-12-09 (agent; spec lane of [ADR-GXE9](GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md); waits for the design review and the user).

## Decision

The choices of the spec change of ADR-GXE9 that the user did not decide. The spec marks item n as [T34V n]. The
changed sections are `specs/windows-capture.md` 1.2, 2.3, 9.1, 11.3, 11.4, 11.5.2 to 11.5.5, 11.5.7, 16.2, 16.3,
16.6, 16.7, 16.8, 17.1, 17.3 and 20, `specs/camera-requests.md` 1.8 and 1.11, and `specs/unix-capture.md` 4.3.5, 4.4.6, 4.7
and 4.14.

1. `CameraConfig.focus` holds only a value that a user or a host asked for. With `focus: None` the open stores no
   read in it, and the config keeps None. The status gives the read. Thus the UI does not store a camera read as a
   value of the user (rule 4 of ADR-GXE9).
2. A focus write at an open that fails keeps the asked value in the config. The next open writes it again. Gain
   keeps its rule (the read from before the write).
3. `af_off_ok` is null when the config holds no focus value at the open: the product asked for no write.
4. The way back to auto while the camera is open: the request value `focus: "auto"`. The camera loop sets
   `{"focus": ControlSetting(auto=True, value=None)}` in one bounded call, as a live change with no rate check. It
   is the call form of the restore, so no source changes. The config then holds None. A camera that reads auto on
   gets no call. At an open (for example a reopen with "auto"), the open writes auto on only when the read gives
   auto off. The config never stores "auto". `same_config` never gives "auto" as the same config: the loop decides
   from its read. The failure text is `Camera a1b2: auto focus could not be turned on: <reason>.`
5. The UI row "Focus": the text "Auto" beside the slider while the desired and the applied focus are null and the
   status gives auto on. The slider shows the value of the status. A button "Auto" shows while the status gives
   auto off; it puts 'auto' in the desired config, and "Update Settings" sends it. A desired 'auto' never equals an
   applied config. The stored settings keep null for 'auto'.
6. Stored settings of an older build: an entry with no `focusRule: 2` loads with `focus: null`, one time. An older
   3c build stored the focus read as the desired value after each apply (`keepControls`), and the next connect would
   send it as a manual value. This waits for a question to the user, because it drops a stored value.
7. The record start (D37): no `auto_control` for focus when the config holds no focus value. Auto focus is then the
   chosen state. A config with a focus value and a camera that still reads auto on gives the item, as before. The
   capture info records the auto flag in each case. This waits for a question to the user: a visible change.
8. The chip "Focus not set" stays. It shows for each failed focus write of the product: an open with a focus value,
   a live change, and the "Auto" button.
9. Tests: T-CAP-269 gets two cases; case (2) (`focus: 30`) is the camera of the tests that need a focus write at
   the open. T-CAP-300 moves to gain, because only gain and "auto" still give a None ask. T-CAP-287 adds one live
   focus change, so that the restore of a focus that the product wrote still runs on the real cameras. T-CAP-77
   asserts only the restore. One new fake test, T-CAP-303, for "auto".
10. The default focus of `FakeScript` stays auto off ([ADR-8KWZ](8KWZ-choices-of-the-step-3c-focus-and-gain-spec.md)
    item 31).
11. In ADR-8KWZ: item 3 holds only for a config with a focus value; items 22 and 36 change by items 5 and 9 of
    this entry and rule 5 of ADR-GXE9.

## Reason

- Items 1, 2, 6: a camera read must never become a manual value. On the Kiyo Pro the read with auto focus on is not
  the lens position (ADR-GXE9 rule 6).
- Item 4: the call exists already (the restore), and the restore record holds an auto ask as each other ask.
- Item 7: a warning at each take for each camera tells the user nothing new after a decision to keep auto focus.

## Alternatives rejected

- Back to auto only at the next open (the UI clears its value). The server keeps the value until the group
  closes, and a reopen writes it again. The row would show a value that the camera does not use.
- A field `focus_auto`. The config has one field for focus (ADR-8KWZ item 8).
- `af_off_ok` false with no write. A diagnostics dump would show a failure that did not occur.

## Open work

[open-work.md](../open-work.md)

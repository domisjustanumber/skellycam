# FS8V — Choices of the phase 7 spec update

**Status:** proposed, 2026-12-08 (agent; spec lane of phase 7).

## Decision

The choices of the agent in draft 3 of `specs/unix-capture.md` and in `specs/certify.md`, for the rules of
[ADR-J83M](J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md). The base is
draft 2 with the choices of [ADR-AT04](AT04-choices-of-the-linux-and-macos-capture-spec.md). The specs mark item n
as [FS8V n].

1. Source selection (unix-capture.md 4.9): the pure function `system_state` with eight rules in a fixed order; a
   model is failing by its newest local row, the `failing_models` of the shipped row, a `known-bad` camera row or a
   fallback row, unless a newer local pass exists; the step back to OpenCV at an open for a fixed list of codes, one
   time, in the same process, with no OpenCV open after a wedge code or a hung close; a handshake (request, row,
   flag `fallback_recorded`, at most 5 s) before the OpenCV open; new ready and main-process limits at the step
   back; an OpenCV failure then fails the camera and keeps the row; no loop; the file `native_fallbacks.json`, by
   the main process only, with the skellycam version, kept in memory when the write fails; rule 6 takes the lower
   step.
2. Data (certify.md 2.5, 11.2, 11.5): the local rows get `turn_on`, `written_utc` and `native_step`; a shipped
   `systems` row of Linux or macOS has the key (OS key, ABI, backend), `native_step` and `failing_models`; one
   full report from a machine of the owner verifies a system; the rule of 3 reports from 2 systems stays a
   proposal; a later report from a machine of the owner that fails makes the row `known-bad`.
3. The quick turn-on: a named list of checks that quick already has, so quick stays within 30 s with no risk; a
   `not-run` gives `not-run`, never `fail`; a quick run checks a reviewed model while the system is off; in push 1
   the `settings-stick` checks are `not-run` `not-built`.
4. The alternatives (certify.md 10.9): each probe in its own child (30 s with no message, 120 s in all), no
   `module`, no record row; the failure facts `call_ms`, `ioctl_request`, `ioctl_size`, `native_selector` and the key
   `driver_version`; `details.native` for each model, also a model whose open failed; no new option: the owner
   passes `opencv_checks=True`; the Linux probes run `V4L2Source` with `memory` and `buffer_count`; device classes.
5. Phase P (the alternatives) after phase E and before phase F, so that a wedge in an experimental probe cannot
   remove a camera from the gate checks and the take of 30 s [owner question].
6. macOS: step 2 of the probes runs each variant at 720p30 and at 1080p30; a take of 5 s through the product
   recorder for each JPEG route that works or appears (up to 7 for each model).
7. The uvcvideo metadata node, its PTS and its SCR are read by a certify probe only; the product stays at tier 0.
8. The time budget table of 10.9 with four models: Linux 1715 s (about 29 min), macOS 2765 s (about 46 min, over
   the 45 minutes by about 1 min); a full run does not stop at 45 minutes.
9. The status fields `native_capture` and `native_fallback`, and the proposed app texts of unix-capture.md 4.9.
10. The contract needs a record type for a capture system with no camera model (certify.md 11.6).
11. Focus and gain on V4L2: the auto controls set to 0 with no value; the ranges from `VIDIOC_QUERY_EXT_CTRL`. On
    macOS: `fcam` of the chosen route; the range from `fcnr`, `fcar` or `fcdr`.
12. A `rate-low` of a camera in `MANUAL` gives no step back; in push 1 a `rate-low` below `DARK_LUMA` opens OpenCV
    for that open only, with no row [owner question].
13. The table of unix-capture.md 4.14: the features of the product after draft 2 on Linux and macOS; a hung camera
    is released by a Detect whose listing no longer has it.
14. The build order of unix-capture.md 4.15: a native source of push 1 has the control surface of the OpenCV source;
    the lanes L0 to L8, with the camera-safety lanes marked; L4 after L2, L3 and L0; L8 for the UI texts.
15. The open questions for the owner. The specs mark each place with "[owner question]":
    - the place of phase P against the cycles and the gate;
    - which codes are wedge codes in the step back, and whether `first-frame-timeout` is one;
    - which codes are on the step-back list (`usb-bandwidth`, `no-mode`, `control-failed`);
    - what turns a whole system off, and the effect of a quick run on only some cameras;
    - a failure after the first `ready` or during a take;
    - the exposure of push 1 and its rate check, and the rate step back in `MANUAL` and `AUTO`;
    - a local quick pass against a model in the shipped `failing_models`;
    - the UI texts and the prompts;
    - the metadata-node probe against "no PTS testing", and its product path for contract 5.6 item 3;
    - what a newer version does with an older fallback row;
    - how the macOS full run stays within 45 minutes.

## Reason

- Items 1, 12: J83M rule 8 names the open and the rate check; a fault of the person or of the light must not mark
  a model failing, and a model must not go between two routes at each open.
- Items 2, 3: J83M rules 5 to 7 work on rows that certify already writes, with three fields more.
- Items 4 to 8: J83M rules 9 to 11 ask one run for all facts within 45 minutes, with no spoil of later blocks
  ([C 5.6] item 5 of the contract). The estimate meets 45 minutes on Linux, not on macOS (item 15).
- Item 14: J83M rule 12 turns on the frames before the controls; the OpenCV control surface already has tests.

## Alternatives rejected

- A turn-on for each model beside the system: J83M rule 6 forbids it.
- The product writes into `camera_checks.json`: that file has one writer, certify.
- A retry of the native route after a time: it can flap, and each try is a stream start on a camera that can wedge.
- The alternatives in phases C and D: a wedge there costs the gate of that model.

## Open work

[open-work.md](../open-work.md)

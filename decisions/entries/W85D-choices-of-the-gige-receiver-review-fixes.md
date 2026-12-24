# W85D — Choices of the fixes after the review of the GigE receiver

**Status:** proposed, 2026-12-23 (agent). The user said on 2026-12-23 to fix the four blocking and the medium findings
of the review and to push them, with no merge.

## Decision

[`specs/gige-capture.md`](../../specs/gige-capture.md) states each rule. The choices are:

1. A source counts as open from its `open`, and it belongs to the connection that opened it. The broker closes it when
   that connection ends (3.5).
2. The packet size test runs one time while the broker holds a device. Each later source takes its result (3.4).
3. The camera loop and the read thread call the broker for nothing while the camera streams. A second thread does it,
   with its own connection. `fit` and `diagnostics` ask the device nothing (3.2, 5.2).
4. The status question comes after 1 s with no frame, and the failure after 2 s. Thus the user sees the reason and not
   only "no frame for 2 s" (5.3).
5. A jump of the device clock starts a new fit. A time stamp that cannot be true is "not known" (6.3, 6.4).
6. The environment of a camera process tells which camera is a GigE camera. The call `owns` is gone (3.1, 4.1).
7. A frame that is not JPEG gives the existing code `no-native-jpeg`, not a new code (5.2, 9).
8. The shutdown of the server waits for the broker for 3 s at the most (3.5).
9. The broker finds a lost control with a write of a value that is there already, and only when the source is `Ready`
   (5.3). The library reports a lost control only at a write.
10. A detection of a known device waits for the lock of the device (4.1).

## Reason

- The review of 2026-12-23 showed each fault with the fake device or in the code.
- viva-genicam holds the camera object for the whole packet size test. So a test outside the lock of the broker does
  not help. The sources of a device use one network path, so one test is sufficient.
- One lost control packet cost 42 to 63 frames at 120 fps in the review, because the threads of the camera process
  waited for the broker.
- With `owns`, a USB camera waited for the broker, and a GigE camera that the broker refused opened as a USB camera.

## Open work

[`specs/gige-capture.md`](../../specs/gige-capture.md) 12.2 and 12.3.

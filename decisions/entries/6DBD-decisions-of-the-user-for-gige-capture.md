# 6DBD — Decisions of the user for GigE Vision capture from the SkellyVision bridge

**Status:** accepted, 2026-12-11 (user).

## Decision

SkellyCam receives the cameras of the SkellyVision bridge. The bridge shows USB cameras on one GigE Vision
device, with one stream channel for each camera. The spec is [`specs/gige-capture.md`](../../specs/gige-capture.md).
The user said yes to each recommendation of two rounds of questions on 2026-12-11.

Round one:

1. The work is on the branch `agent/gige-receiver`, from `dom/native-jpeg`. Its PR goes into `dom/native-jpeg` on
   the fork of the user.
2. One broker in the server process holds the GVCP control channel of each device. Each source of the device has
   its own camera process, as each other camera has, with a GigE source that receives its stream channel.
3. The sample time of a frame is the start of the exposure, on the clock of `time.perf_counter_ns()`.
4. The ring keeps the exposure time of each frame in microseconds in the reserved bytes 56 to 59 of the slot header.
5. Two new frame flag bits give the source of the time stamp of the frame.
6. The sidecar CSV gets a column `mid_exposure_ns`. The ring layout version becomes 3.
7. Discovery of GigE devices is opt-in. The user can also type the IP address of a device.
8. The backend name is `gige`. The camera ID comes from the serial number of the device and the number of the
   source.
9. The first PR holds the broker, the receiver, the resend of lost packets, the clock sync, the time stamps, the
   counts of lost frames, the GigE cameras in the camera list with mode, exposure and gain, and the reconnect. A
   second PR adds a statistics panel.
10. The tests use a fake GigE device in Python, a test against the replay program of the bridge that runs only on a
    machine of the user, and a bench with two cameras at 720p120 and one camera at 1080p120.
11. The docs are `specs/gige-capture.md` and this entry.
12. Windows, Linux and macOS work from the first PR. Windows gets a large socket receive buffer.

Round two:

13. The library is viva-genicam, from the fork of the user, branch `agent/jpeg-multistream`.
14. GitHub Actions on that fork builds the Python wheels and attaches them to a release of the fork. SkellyCam pins
    each wheel by its URL and its SHA-256.
15. The broker in SkellyCam does the clock sync with the time stamp latch of the device, on `perf_counter_ns`.
    viva-genicam gives only the register access for it.
16. A PR to the upstream viva-genicam comes only after the replay tests pass and the user says yes.

Day-1 payload: JPEG, with more than one camera from one device. H.264 comes in phase 3. The design must not block
it.

## Reason

The bridge gives the timing that the user needs for motion capture: a time stamp of the device for each frame,
the exposure time and a clock that the host can map. One broker for each device keeps one GVCP control channel, as
the standard wants. One camera process for each source keeps the frame ring, the recorder and the checks of each
camera the same as for a USB camera.


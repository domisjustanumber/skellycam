# Linux and macOS native capture specification (V4L2 and AVFoundation)

Status: draft 4, 2026-12-22 (draft 3 of 2026-12-08 with the changes of the note of 2026-12-22). The first build of the Linux source
is in work (the note of 2026-12-22); no macOS code exists. The decisions and rulings of the user that bind it are in
[ADR-22EJ](../decisions/entries/22EJ-decisions-of-the-user-for-linux-and-macos-native-capture.md).
The choices of the agent are in
[ADR-AT04](../decisions/entries/AT04-choices-of-the-linux-and-macos-capture-spec.md). Section 9
holds the questions that wait for the user. Draft 2 fixes the 16 findings of an independent review of
draft 1, applies the rulings of the user of 2026-11-20, and takes the names and values of the certify
spec for each key, value, check name and code that certify reads. A later ruling of the same day
accepts seven recommendations of draft 2, computes the V4L2 layout for 32-bit systems too, makes
certify try each macOS approach for exposure and JPEG, and lets the apply request answer before the
exposure search ends. A cross-spec review then made the camera requests spec the owner of the exposure
search, the frame rate rules and the USB link lookup, and the certify spec the owner of the check names
and of the record of checked models; this spec now points to them and keeps only what is specific to
V4L2 and AVFoundation. The macOS controls follow the widest working route (4.4.6) [U].

Note of 2026-12-22 (draft 4): the user tested nine camera models on a Linux laptop, and decided the first build of
the Linux source ([ADR-5F7E](../decisions/entries/5F7E-decisions-of-the-user-on-the-first-build-of-the-linux-v4l2-source.md)).
The choices of the agent are in [ADR-4WZX](../decisions/entries/4WZX-choices-of-the-first-build-of-the-linux-v4l2-source.md)
and, after the code review, in [ADR-S48M](../decisions/entries/S48M-choices-after-the-code-review-of-the-linux-v4l2-source.md)
(both proposed); the Evidence section of each holds the measurements. Marks: **[5F7E n]**, **[4WZX n]** and **[S48M n]**. **[M]** marks a fact
that those measurements gave: it is a fact of one laptop (Ubuntu 26.04, kernel 7.0, one Intel xHCI controller), and it
stays [NV] for each other system. What changes:

- The V4L2 frame path and the V4L2 controls are built now, on Linux, and tried on real cameras. The product uses
  them only with the setting `SKELLYCAM_LINUX_CAPTURE=v4l2` (4.9, 4.15) [5F7E 1 to 3].
- The source reads the time stamp of the camera from the metadata node (4.3.9) [5F7E 4]. Section 1.3 no longer
  keeps it out of the product on Linux.
- The source asks for 0.1 s of buffers, 8 to 32 (A-11), drops the first frame of each start (4.3.3), turns
  `exposure_dynamic_framerate` off (A-17), sends no control value outside its range (4.3.5), and frees USB bandwidth
  that a stopped camera keeps (4.3.10).
- Section 10.2 lists what the first build leaves out. Section 10.3 lists the facts that are not verified.
- Section 4.15.1 gives the build order, the limits of the camera runs and the merge gate of the Linux branch. The user
  decided them on 2026-12-23 ([ADR-37MS](../decisions/entries/37MS-linux-work-before-the-merge.md)). The mark is **[37MS n]**.
- The close makes two bandwidth tries, not three (4.3.10 item 2), and the hub test T-UNX-142 is written. The choices of
  the agent are in [ADR-GS8Q](../decisions/entries/GS8Q-two-bandwidth-tries-at-the-close-and-the-hub-test.md) (proposed).
  The mark is **[GS8Q n]**.
- The source holds the RECORD priority while a camera is open, also in the preview (4.13.1). Another program can then
  change no V4L2 control of the camera. A person must set a setting that SkellyCam does not offer, for example the white
  balance, before the camera opens. The answers of the user and the choices of the agent are in
  [ADR-YJ9T](../decisions/entries/YJ9T-the-record-priority-of-the-linux-v4l2-source.md) (proposed). The mark is **[YJ9T n]**.
- One image of a camera can arrive in several buffers. The source counts them as one image (4.3.3 step 6). The words of
  the user and the choices of the agent are in [ADR-D1VF](../decisions/entries/D1VF-a-split-camera-image-is-one-image.md) (proposed).
  The mark is **[D1VF n]**.
- A corrupt buffer does not feed the clock model of the camera (4.3.9 item 3). The choices of the agent are in
  [ADR-56DX](../decisions/entries/56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md) (proposed). The mark is **[56DX]**.
- The three identity texts of a camera, the memory of equal cameras (A-2), the key of its restore file (4.7.1) and the hold of a camera whose ID changes are in [ADR-4T9Q](../decisions/entries/4T9Q-the-usb-port-text-of-a-linux-camera.md) (proposed). The mark is **[4T9Q]**.
- The two runs on the real cameras for the corrupt images and for the merge gate are in
  [ADR-V9AG](../decisions/entries/V9AG-the-run-for-the-cause-of-the-corrupt-images.md) and
  [ADR-HW6T](../decisions/entries/HW6T-choices-of-the-night-session-on-the-real-cameras.md) (proposed). The marks are **[V9AG n]** and **[HW6T n]**.
- The release order of a killed camera process, and the controls after a USB reset, need no change of the code (4.3.7, A-20). The
  words of the user and the reasons are in
  [ADR-A3FW](../decisions/entries/A3FW-no-change-of-the-open-order-for-a-killed-camera-process.md) (proposed). The mark is **[A3FW]**.
- The answers of the user of 2026-12-23 that no other entry holds are in
  [ADR-KR28](../decisions/entries/KR28-answers-of-the-user-of-2026-12-23-on-the-linux-camera-work.md).
  The mark is **[KR28 n]**. The bandwidth that the hub test measured is in
  [ADR-P1J7](../decisions/entries/P1J7-the-usb-2-bandwidth-of-one-port-on-the-hub-test.md). The mark is **[P1J7 n]**.
- The line of the camera clock stays (4.3.9 item 3). The measured steps and errors (10.1) and the candidates are in
  [ADR-Y81B](../decisions/entries/Y81B-the-line-of-the-camera-clock-stays.md). The mark is **[Y81B]**.

Note of 2026-12-08 (draft 3): the user decided the order of work and the turn-on of native capture on Linux and
macOS ([ADR-J83M](../decisions/entries/J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md)).
Native capture now turns on for a system, not for a camera model (4.9). A full run on a machine of the owner proves
a system, and a quick pass then turns it on on another machine of that system. The full run tests the alternatives
of [cert 10.9]. All code of both systems is written against fakes before the first visit, and the product turns
native capture on in one step (4.15). After the design review, the user added the rules of [ADR-YR30](../decisions/entries/YR30-decisions-of-the-user-after-the-design-review-of-the-phase-7-spec-q1293-to-q1304.md)
(4.9, 4.15). Rule 13 of J83M makes draft 2 with the choices of AT04 the base; the questions of section 9
stay proposed (section 9). Section 4.14 brings the spec up to date with the
product features of Windows that came after draft 2. The choices of the agent for draft 3 are in
[ADR-FS8V](../decisions/entries/FS8V-choices-of-the-phase-7-spec-update.md) (proposed). The spec gets a design
review before any code [J83M 13].

Note of 2026-11-25: section 4.13 and its tests in 6.9 (exclusive access of a camera, the RECORD priority, control
events, the macOS configuration lock and in-use flag) are accepted by the user (Q813, [ADR-5PAR](../decisions/entries/5PAR-decisions-of-the-user-on-the-control-read-the-holder-and-the-exclusive-access-drafts.md)),
[ADR-AA4X](../decisions/entries/AA4X-decisions-of-the-user-on-exclusive-access-of-a-camera.md). They land with
phase 7. Section 4.13.2 reverses M-11.

The user moved this work up on 2026-11-20: "certify runs to validate assumptions about linux and mac
code. Ideally as much real code is implemented as possible now so a single test run provides as much
information as possible and can be used there and then if the tests pass." [U] Thus the native
sources are written now, without a Linux or macOS machine. Each fact that the code relies on is an
assumption of section 2. Each assumption has a run-time check, a diagnostic key and a certify check.
A certify run on a real system then confirms or refutes each one. When a certify report of a system passes by
the rules of [cert 11.3], native capture is used on that system at once (section 4.9) [J83M 4 to 8].

## 0. How to read this spec

Marks:

- **[U]**: a decision or ruling of the user ([ADR-22EJ](../decisions/entries/22EJ-decisions-of-the-user-for-linux-and-macos-native-capture.md),
  [ADR-SC3Y](../decisions/entries/SC3Y-later-rulings-of-the-user-for-native-capture-on-linux-and-macos.md)).
- **[A]**: a choice of the agent ([ADR-AT04](../decisions/entries/AT04-choices-of-the-linux-and-macos-capture-spec.md)). Section 8 lists each one.
- **[Q n]**: question n of section 9. Its recommendation is a proposed choice of
  [ADR-AT04](../decisions/entries/AT04-choices-of-the-linux-and-macos-capture-spec.md). Rule 13 of J83M makes it
  part of the base of this spec. The user did not answer the question by itself.
- **[owner question]**: the text waits for an answer of the owner (FS8V).
- **[J83M n]**: rule n of [ADR-J83M](../decisions/entries/J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md),
  a decision of the user of 2026-12-08. **[FS8V n]**: item n of
  [ADR-FS8V](../decisions/entries/FS8V-choices-of-the-phase-7-spec-update.md), a proposed choice of the agent for
  draft 3. **[YR30 n]**: rule n of [ADR-YR30](../decisions/entries/YR30-decisions-of-the-user-after-the-design-review-of-the-phase-7-spec-q1293-to-q1304.md), a decision of the user of 2026-12-08.
- **[W x.y]**: section x.y of [`windows-capture.md`](windows-capture.md). **[W Dn]**, **[W Un]**,
  **[W Wn]**: a decision of that spec (its section 20). **[rec x.y]**: [`recorder.md`](recorder.md).
- **[cert x.y]**: section x.y of [`certify.md`](certify.md). The certify spec owns each check name,
  number key, value and reason code that
  certify reads, and the record of checked models `camera_checks.json` [U]. This spec uses them.
  Section 4.6.4 lists what certify must still add.
- **[req x.y]**: section x.y of [`camera-requests.md`](camera-requests.md) (the camera requests spec).
  It owns the exposure search (its
  algorithm, its states and their order, its field and endpoint names, its time limit), the slow-camera
  texts, the 60 fps rule and the USB link lookup [U]. This spec points to it. [req 2.4] builds rule 10 of YR30 [ADR-2GYZ](../decisions/entries/2GYZ-decisions-of-the-user-on-rates-above-30-fps.md).
- **[R file]**: a research file on branch `dom/research` (commit 56d2b907d). These files are not on
  this branch. "xplat" is `research/usb_cameras/docs/xplat_capture_plan.md`; "stack" is
  `research/usb_cameras/docs/capture_stack_options_plan.md`; "macctl" is
  `research/usb_cameras/docs/macos_uvc_controls_review.md`; "linuxlib" is
  `research/usb_cameras/suite/linux/linuxlib/v4l2.py`; "mac_avf" is
  `research/usb_cameras/suite/macos/helpers/mac_avf.py`; "plan" is
  `research/NATIVE_JPEG_CAPTURE_PLAN.md`. Each research helper was written on Windows and never ran on
  Linux or macOS hardware [R xplat §2.4, stack §4.2, §4.3].
- **[K n]**: a primary source of section 0.1.
- **[NV]**: not verified. No primary source or measurement proves it. A certify check must observe it.

This spec uses British spelling. Code names are from branch `dom/recorder-connection` at commit
72b939fbb, read on 2026-11-20. "This step" means the work that this spec specifies.

### 0.1 Primary sources

Each source was read on 2026-11-20. The kernel sources are `torvalds/linux` master of that date.

| ID | Source | What this spec takes from it |
|---|---|---|
| K1 | https://docs.kernel.org/userspace-api/media/v4l/buffer.html | `V4L2_BUF_FLAG_ERROR` (0x40); timestamp types (mask 0xE000, MONOTONIC 0x2000 is `CLOCK_MONOTONIC`); sources (mask 0x70000, EOF 0, SOE 0x10000); `sequence` counts dropped frames; `bytesused`. |
| K2 | https://docs.kernel.org/userspace-api/media/v4l/ext-ctrls-camera.html | The order of the `V4L2_CID_EXPOSURE_AUTO` menu; `V4L2_CID_EXPOSURE_ABSOLUTE` in 100 µs units; `V4L2_CID_EXPOSURE_AUTO_PRIORITY` acts only in the auto and aperture-priority modes; focus controls. |
| K3 | https://docs.kernel.org/userspace-api/media/v4l/vidioc-qbuf.html | `VIDIOC_DQBUF` blocks unless `O_NONBLOCK`; then `EAGAIN`; `EIO`. |
| K4 | https://docs.kernel.org/userspace-api/media/v4l/vidioc-streamon.html | Error codes of `STREAMON`; `STREAMOFF` removes all buffers. |
| K5 | https://docs.kernel.org/userspace-api/media/v4l/vidioc-g-fmt.html | `S_FMT` adjusts the values and returns no error for them; `EBUSY` while the device streams or holds buffers. |
| K6 | https://docs.kernel.org/userspace-api/media/v4l/vidioc-reqbufs.html | The granted count can differ; `count = 0` frees the buffers. |
| K7 | https://docs.kernel.org/userspace-api/media/v4l/vidioc-g-parm.html | `timeperframe`: the driver returns the actual period; `V4L2_CAP_TIMEPERFRAME`. |
| K8 | https://raw.githubusercontent.com/torvalds/linux/master/drivers/media/usb/uvc/uvc_video.c | No fast enough alternate setting gives `-EIO`; errors of `usb_set_interface` and of the URB submit come back as they are; the buffer time is `ktime_get()` (monotonic clock parameter) at the frame start; `sequence` increments on each frame start; `UVC_STREAM_ERR` marks the buffer bad; `hwtimestamps` replaces the time with a value from the camera clock on the same base. |
| K9 | https://raw.githubusercontent.com/torvalds/linux/master/drivers/media/usb/uvc/uvc_queue.c | `timestamp_flags = MONOTONIC | TSTAMP_SRC_SOE` (fixed); a bad buffer is requeued unless `nodrop`; after a disconnect a queued buffer comes back with the error state and "the next QBUF call will fail with -ENODEV". |
| K10 | https://raw.githubusercontent.com/torvalds/linux/master/drivers/media/usb/uvc/uvc_driver.c | `clock` default `CLOCK_MONOTONIC`; `nodrop` default 1; `hwtimestamps` default 0; the metadata node has `V4L2_CAP_META_CAPTURE | V4L2_CAP_STREAMING` only; the card name comes from the USB product string; `v4l2_device_register` uses the VideoControl interface. |
| K11 | https://raw.githubusercontent.com/python/cpython/3.13/Modules/fcntlmodule.c | `fcntl.ioctl` releases the GIL for an integer, for a mutable buffer of 1024 bytes or less and for a read-only buffer; it does not retry `EINTR`. |
| K12 | https://docs.python.org/3.13/library/time.html | `perf_counter` uses the clock of `monotonic` (3.13); macOS: `mach_absolute_time()`; else `clock_gettime(CLOCK_MONOTONIC)`. |
| K13 | https://developer.apple.com/tutorials/data/documentation/coremedia/cmclockgethosttimeclock().json | "In macOS, the host time clock uses `mach_absolute_time`". |
| K14 | https://developer.apple.com/tutorials/data/documentation/avfoundation/avcapturesession/synchronizationclock.json | All sample buffer times are on `synchronizationClock`; macOS 12.3 and later. |
| K15 | https://developer.apple.com/tutorials/data/documentation/avfoundation/avcapturevideodataoutput/videosettings.json | "To receive samples in their device-native format, set this value to an empty dictionary"; `nil` gives a default uncompressed format. |
| K16 | https://developer.apple.com/tutorials/data/documentation/avfoundation/avcapturevideodataoutput.md | "This object supports compressed video data output for macOS only." |
| K17 | https://developer.apple.com/tutorials/data/documentation/avfoundation/requesting-authorization-to-capture-and-save-media.json | `NSCameraUsageDescription` and `com.apple.security.device.camera`; without them "the system terminates your app"; `authorizationStatus(for:)`. |
| K18 | https://chromium.googlesource.com/chromium/src/+/main/media/capture/video/apple/video_capture_device_avfoundation.mm | Chromium asks for `kCMVideoCodecType_JPEG_OpenDML` through `kCVPixelBufferPixelFormatTypeKey`, maps it to MJPEG, extracts the sample bytes, converts the PTS with `CMClockConvertHostTimeToSystemUnits`, and falls back to a decoded format for one Logitech model. (Read through a summary of the decoded file; the review could not read it.) |
| K19 | Apple documentation JSON of `AVCaptureDevice`: `exposureMode`, `ExposureMode.custom`, `ExposureMode.locked`, `isExposureModeSupported(_:)`, `setExposureModeCustom(duration:iso:completionHandler:)`, `exposureDuration` | `custom` is listed for macOS 10.15 and later; `setExposureModeCustom` and `exposureDuration` exist only on iOS, iPadOS, Mac Catalyst and tvOS; `locked` and `isExposureModeSupported` exist on macOS. |
| K20 | https://developer.apple.com/forums/thread/791278 | One unanswered report: a UVC MJPEG mode of 1000x6000 does not stream on macOS. |
| K21 | https://pypi.org/pypi/pyobjc-framework-AVFoundation/json and the JSON of `pyobjc-core`, `-Cocoa`, `-Quartz`, `-CoreAudio`, `-CoreMedia`, `-CoreMediaIO`, `-libdispatch` | Each is at 13.0 (2026-10-30, the latest); Python 3.11 and later; cp313 universal2 wheels for macOS 10.13 and later; AVFoundation requires pyobjc-core, CoreMedia, CoreAudio, Cocoa and Quartz. Wheel sizes: core 6.73 MB, Cocoa 392 kB, Quartz 216 kB, AVFoundation 87 kB, CoreAudio 35 kB, CoreMedia 29 kB, CoreMediaIO 17 kB, libdispatch 16 kB. |
| K22 | https://pypi.org/pypi/linuxpy/json | linuxpy 0.25.0 (2026-08-20), GPL-3.0-or-later. |
| K23 | https://github.com/orgs/community/discussions/63910 | On a hosted ubuntu-22.04 runner, `linux-modules-extra-$(uname -r)` for the Azure kernel had no installation candidate. Nothing found for ubuntu-24.04. |
| K24 | https://lkml.iu.edu/hypermail/linux/kernel/2503.3/06002.html | The uvcvideo series "Implement Granular Power Saving" (v6, 2025-03). The kernel release that holds it is not shown. |
| K25 | `uvcvideo.h` and `videobuf2-v4l2.c`, `videobuf2-core.c` of the same tree | `UVC_CTRL_CONTROL_TIMEOUT` and `UVC_CTRL_STREAMING_TIMEOUT` are 5000 ms; `REQBUFS` returns `EBUSY` for a file that does not own the queue; after a queue error `DQBUF` returns `EIO`. |
| K26 | `uvc_v4l2.c` and `uvc_ctrl.c` of the same tree | `S_FMT` runs the probe of `uvc_v4l2_try_format`, then returns `EBUSY` when the queue is busy; inside one `S_EXT_CTRLS` the value of the master (auto) control in the same call decides, and an absolute value with the master not manual gives `EACCES` ([the check](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_ctrl.c#L1469-L1495)). Manual is MANUAL (1) only for the exposure ([the table](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_ctrl.c#L790-L801)), and 0 for the focus. This check does not look at the camera. After it, the driver sends each control of the call, also one with an unchanged value ([the mark](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_ctrl.c#L2659-L2663)). It sends them one by one in the order of their index, not in the order of the call ([the loop](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_ctrl.c#L2243-L2291)): AE mode 1, exposure time 3, focus absolute 5, focus auto 17. An error of the camera ends the loop: the controls before it stay set, and the ones after it are not sent. The error "wrong state" of a camera is `EACCES` ([the errors](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_video.c#L130-L141)). uvcvideo has no auto gain control. |
| K27 | https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/videodev2.h | `v4l2_buffer` holds `struct timeval timestamp` for user space and `struct __kernel_v4l2_timeval` (two `long long`) in the kernel, "the user space version of timeval for 64-bit time_t"; `m.userptr` is `unsigned long`, `m.planes` a pointer; `v4l2_format.fmt` holds `v4l2_window` with pointers; `v4l2_ext_controls.controls` is a pointer; `v4l2_ext_control` and its union are packed. |
| K28 | https://raw.githubusercontent.com/torvalds/linux/master/drivers/media/v4l2-core/v4l2-compat-ioctl32.c and `v4l2-ioctl.c` of the same tree | A 64-bit kernel takes `v4l2_buffer32` (timestamp of two `compat_s64`), "correct for all architectures including i386, but not x32", and `v4l2_buffer32_time32` with `old_timeval32` only with `CONFIG_COMPAT_32BIT_TIME`; a 32-bit kernel translates the `VIDIOC_*_TIME32` numbers only when `!CONFIG_64BIT && CONFIG_COMPAT_32BIT_TIME`. |
| K29 | The macOS approaches list of 2026-11-20 (a research note of this work, not in the repository), with the macOS 26.5 SDK headers that it read (mirror https://github.com/alexey-lysiuk/macos-sdk): `CMIOHardwareControl.h`, `CMIOHardwareStream.h`, `CMIOHardwareDevice.h`, `AVCaptureVideoDataOutput.h`, `AVCaptureFileOutput.h`, `AVCaptureDevice.h`, `IOUSBLib.h` | The approaches A1 to A10 and B1 to B7, their certify checks, the proof rules, the order and the drop rules. `IOUSBLib.h` L1221: "The device does not have to be open to use this function, but standard requests that change the state of the device may require that the device is opened first". The exposure absolute unit of the `xpsr` class is EV in one report; the `shtr` class carries seconds. |

## 1. Purpose, scope, method

### 1.1 Purpose

This step replaces OpenCV capture on Linux with V4L2 through the standard library, and on macOS with
AVFoundation through PyObjC [A, U]. The camera JPEG goes byte-true to the recorder and the JPEG
ring; the shared loop inserts a DHT when the camera sends none [U, rec 4.1]. The sources plug into the
shared loop of [W 5] through the capture interface of [W 4]. The shared changes of section 4.2 apply
to each source, Media Foundation included.

The user stated the aim of the certify runs: "the aim of this is to use certify to test out the native
capture features and see if they work. OpenCV is already fairly proven to work, so no need to test
here." [U] Certify tests the native capture only. The OpenCV source of a camera group (4.9) never runs inside
certify [U].

### 1.2 Scope

| Step | Delivers |
|---|---|
| 7s (shared) | The failure code beside the failure text; `diagnostics()` on each source; the source side of the exposure rules of [req 1] (4.5); the restore of the controls at the close; the generic bounded call; the exposure scales; the source selection, which reads the record of checked models [cert 2.5]; the evidence fields; the native detection dispatch (section 4). |
| 7a (Linux) | `skellycam/core/camera/capture/v4l2/`: detection, `camera_id`, `supported_modes`, `V4L2Source` (MJPG, mmap streaming), manual exposure, gain, focus (section 4.3). The read of white balance and power line frequency moves to step 5d [J83M 15]. 64-bit and 32-bit userspace: the layout is computed for the host (A-23) [U]. |
| 7b (macOS) | `skellycam/core/camera/capture/avfoundation/`: detection, `camera_id`, `supported_modes`, `AVFoundationSource` (MJPG block buffers if M-5 holds), exposure through CoreMediaIO controls, permission state (section 4.4). macOS 12.3 and later [U]. |

Each step has its own fake-layer tests (section 6). Its hardware validation is a certify run (6.7) [U]. The steps
are the parts of the code. The product turns native capture on in one step, with the frame path and the control
path together [YR30 6]. Section 4.15 gives the build order and the code lanes.

### 1.3 Non-goals

- A compiled extension of our own, Rust, libusb or libuvc [U, R xplat §1]. A driver change, a kernel
  module parameter change or a udev rule [R xplat §1].
- UVC PTS/SCR timestamps on macOS. On Linux, the source reads them from the uvcvideo metadata node (4.3.9)
  [5F7E 4]; before 2026-12-22 the product stayed at tier 0 [R plan §2]. The certify probe
  `probe:<model>:v4l2-time-sources` [cert 10.9] also reads the PTS and the SCR from the metadata node in a full
  run. The source and the probe only read. They change no driver and no setting [YR30 9].
- Uncompressed modes (YUY2, NV12) on Linux and macOS. They follow step 3b of Windows [W 13].
- UVC requests on endpoint 0 on macOS in the product [U].
- Hot-unplug tests [U]. The source still maps a removal to `dead` (4.3.8, 4.4.9).
- Modes below 30 fps and modes below the size floor (640 wide and 360 high); any group rate other than one rate
  (30 or 60) for all cameras [U, W U11, W 22.2 U Q887 to Q889].
- H.264 modes [W D4]. The removal of the lockstep gate (phase 8).
- macOS before 12.3 and the x32 ABI of Linux: these systems keep the OpenCV source [U, A].

### 1.4 Method

For each fact that the code needs, this spec gives:

1. The **assumption**: the fact, its source and its confidence (section 2).
2. The **run-time check** in the source: the code checks the fact on each open, where it can.
3. The **diagnostic**: a fixed key of `diagnostics()` that records what the source saw (4.6).
4. The **certify check** that reads the key on a real system [cert 10.2].
5. The **fallback** when the fact is false: a failure with a fixed code, a reduced feature, or, outside
   certify, the OpenCV source for each camera when native capture does not work on the system at all (4.9).

A false assumption must give a clear failure code and a diagnostic, never a wrong frame, a wrong
timestamp or a silent hang [A].

## 2. Assumptions

Each item has: the statement; the source; what breaks if it is false; the run-time check; the
diagnostic keys (4.6); the certify check [cert 10.2] and its reason codes; the confidence (high: a
primary source; medium: a primary source for part, or strong field evidence; low: little evidence).

### 2.1 Linux (V4L2, uvcvideo)

**A-1. The video nodes.** A capture node is a `/dev/videoN` whose `VIDIOC_QUERYCAP` has
`V4L2_CAP_DEVICE_CAPS` in `capabilities` and `V4L2_CAP_VIDEO_CAPTURE` and `V4L2_CAP_STREAMING` in
`device_caps`. uvcvideo makes a second node for each stream with only `V4L2_CAP_META_CAPTURE |
V4L2_CAP_STREAMING` [K10]; detection skips it.
- Confidence: high. If false: a camera shows twice, or a metadata node fails at `S_FMT`.
- Run-time check: detection reads `device_caps` of each node.
- Diagnostics: `nodes_seen`, `nodes_skipped_meta`.
- Certify: `detect`.

**A-2. Identity from sysfs.** `/sys/class/video4linux/videoN/device` is the VideoControl interface
of the camera [K10]; its parent is the USB device with `idVendor`, `idProduct`, `devnum`, `speed` and, if the camera has
one, `serial`. The `camera_id` input is the first of these three texts that no other camera of the scan has, and that is
not in the memory of equal cameras [A, U] [4T9Q]:

1. **The serial text** `v4l2:serial:<vid>:<pid>:<serial>:<interface>`. A serial that looks like a version (`01.00.00`), or that
   has only zeros, is not the serial of one unit and gives no serial text. A camera with a serial text gets nothing else.
2. **The model text** `v4l2:model:<vid>:<pid>:<hash>:<interface>`. The hash is the SHA-256 of what the camera says about
   itself: `bcdDevice`, the `manufacturer` and `product` names, its serial text, and the terminals and units of its
   VideoControl interface in the file `descriptors` of sysfs. Thus the settings follow the camera to each port. The header of
   the VideoControl interface, the frame sizes, the intervals and the endpoints are not in it, because they can change with
   the USB speed. A camera with no serial has this level too: a decision of the user (Q98). The constant
   `MODEL_WITHOUT_SERIAL` of `detect.py` holds that choice.
3. **The port text**, for two equal cameras, and for a camera whose model text cannot be made.

A node with an `index` above 0 in sysfs adds `:<index>` to each input: each node of one device has the same VideoControl
interface. The input of a node comes from sysfs only, so that a scan that opens no node gives the same `camera_id` (4.3.1
step 7, 4.3.2 step 1).

- **The memory of equal cameras.** When two cameras of one scan have the same serial text or model text, the main process
  keeps the SHA-256 of that text. From then on no camera is known by it, also when only one of them is plugged in. Thus
  camera 2 does not get the ID of camera 1. The memory is the folder `camera_identity` of the data folder, with one empty
  file for each hash. The folder has the mode 0700. A file is never changed or removed, so two servers can use the folder.
  Only the server of the app has the folder: certify and the tests keep the memory in RAM. When the folder cannot be read
  or written, the server writes one warning and goes on with the memory in RAM. A hash has no salt. It is in no answer, no
  log and no report. Code: `skellycam/core/camera/identity_memory.py`.
- **An open camera keeps its ID.** Each detection gets the `usb_unit` (4.3.1 step 9) and the `camera_id` of each camera of a
  group. A camera with that `usb_unit` keeps the text that gives this ID, also when an equal camera comes. The first
  detection after the close gives it its new ID.
- **A name that the kernel could not read at the plug-in** has a number in the device descriptor and no file in sysfs. The
  camera then has its port text until the next plug-in, with one log line. A camera with no `descriptors` has it too.
- **The port text** is `v4l2:port:<vid>:<pid>:<controller>/<half>/<port chain>:<interface>`, for example
  `v4l2:port:1bcf:2cd1:pci0000:00/14.0/usb2/2.1:1.0`. `<controller>` is each folder between `/sys/devices/` and the root hub
  `usb<N>`. A folder that is a PCI address keeps only its device and function (`0000:00:14.0` gives `14.0`), and each other
  name stays. `<half>` is `usb3` when `speed` of the root hub is 5000 or more, else `usb2`. Thus the text has no USB bus
  number and no PCI bus number: they can change at a start of the computer, or when a card or a dock is added.
- **The two sides of a socket are two ports.** A USB 3 camera that comes up at USB 2 speed has another port text. The
  `peer` links of sysfs are not used: some ports have none, the kernel removes a link when one half of a hub goes, and it
  pairs the ports of most hubs by number only. Two cameras could then have one ID.
- **The model is in the text**, so another model in the same socket is another camera.
- **When the place is not known** (another form of the path, or no `speed` of the root hub), the text has the name of the
  interface folder in its place, with the bus number (`v4l2:port:<vid>:<pid>:1-2.1:1.0`). The scan writes one log line for
  each such camera. The two forms are never equal: only the first has a `/`.
- **A node that is not on USB** has no port text. Its input is `v4l2:port:` and the name of its device folder, or of the
  node (`v4l2:port:video6`).
- **Two equal cameras.** Detection logs one time that two cameras have the same data and use their port. Only then does the
  input of one camera depend on the other cameras [A] (10.1).

The `/dev/v4l/by-id` names collide for identical cameras with no serial [R xplat §2.6 G-ID]; this spec does not use them.

- Source: sysfs layout [R naming/README.md, unit-tested on a fake tree only]. [M]: two cameras of one model
  reported the same serial text, and only the port told them apart; the port inputs and the serial input of a third
  camera stayed the same over a port swap and a restart. The `/dev/videoN` numbers followed the order of plugging in.
  The texts are checked on one laptop with one controller (seven cameras, seven IDs). [M]: one AR0234 went from a hub socket to
  a port of the laptop, both at 5 Gbit/s, and kept its ID (model text). The IDs of the five other cameras stayed the same. [NV]: a dock, an added card,
  two controllers, an ARM board, and the model text of one camera at two USB speeds.
  Confidence: medium.
- If false: no USB IDs (label `nousb-nousb`), or two cameras collide (refused [W D13]).
- Run-time check: detection refuses two equal `camera_id` values [W 7.1].
- Diagnostics: `id_source` (`serial`, `model`, `id-path`), `has_serial`. No serial, path or port is in the
  diagnostics [cert 9.4].
- Certify: `<label>:identity:stable` (`id-unstable`), `<label>:identity:unique` (`id-collision`).

**A-3. Virtual cameras.** A v4l2loopback node has the driver name `v4l2 loopback` in `QUERYCAP` and no
USB parent in sysfs [NV]. Detection gives it `virtual: true` [W W5]. A name with "virtual" is virtual
too [W 7.1].
- Confidence: medium. If false: a virtual camera is selectable.
- Certify: `detect` (its count `virtual`).

**A-4. Mode list.** `VIDIOC_ENUM_FMT`, `VIDIOC_ENUM_FRAMESIZES` and `VIDIOC_ENUM_FRAMEINTERVALS` give
the MJPG sizes and their frame intervals; for a UVC frame-based descriptor the types are discrete
[R linuxlib, xplat §2.6] [NV on our cameras]. A discrete interval `n/d` seconds gives `fps_num = d`,
`fps_den = n` [A]. A stepwise or continuous interval range gives only the rates 30000/1001, 30/1 and
60/1 that fall inside it [A].
- Confidence: high. If false: `supported_modes` is empty or wrong.
- Run-time check: the mode choice of [W 7.5]; the read-backs of A-5 and A-6.
- Diagnostics: `modes_listed`, `mjpg_sizes`, `interval_types` (`discrete`, `stepwise`, `mixed`).
- Certify: `<label>:detect`, `<label>:modes:granted:<mode>` (`mode-not-granted`).

**A-5. `S_FMT` can grant another size.** The driver adjusts a request and returns no error [K5]. The
source reads back width, height and pixel format. A difference is a failure, stage `set mode`, code
`no-mode`.
- Confidence: high.
- Diagnostics: `requested_fourcc`, `granted_fourcc`, `requested_w`, `requested_h`, `granted_w`,
  `granted_h` (D-1).
- Certify: `<label>:modes:granted:<mode>`, `<label>:native-jpeg:*`.

**A-6. `S_PARM` sets the rate.** With `V4L2_CAP_TIMEPERFRAME`, `VIDIOC_S_PARM` sets `timeperframe`,
and the driver returns the actual period [K7]. The source calls `S_FMT`, then `S_PARM`, then
`G_PARM`. A rate that is not equal to the chosen mode rate with the relative tolerance of 0.0001
[W D17] is a failure, stage `set mode`, code `no-mode`. 30000/1001 and 30/1 differ by 0.1 %, so a
read-back of one for the other is a failure.
- Confidence: high. The order `S_FMT` then `S_PARM` is the order of the research layer [NV].
- Diagnostics: `requested_fps_num`, `requested_fps_den`, `granted_fps_num`, `granted_fps_den` (D-1).
- Certify: `<label>:rate`, `<label>:modes:granted:<mode>`.

**A-7. MJPG buffers are the camera's JPEG.** uvcvideo copies the payloads of each frame into the
mmap buffer and sets `bytesused` [K8]; it does not decode or re-encode. The source copies
`bytesused` bytes into one `bytes` object and requeues the buffer at once.
- Source: [K8]; [R xplat §2.6 G-MJPEG: "Raw V4L2 mmap is the reference"]. Confidence: high.
- Run-time check: the capture check of the shared loop (`check_jpeg`) [W 5.1 step 5].
- Diagnostics: `delivered` (`jpeg`), `bytesused_equals_payload`, `sha256_00` to `sha256_29` (D-11).
- Certify: `<label>:native-jpeg:*`.

**A-8. Corrupt frames carry `V4L2_BUF_FLAG_ERROR`.** With `nodrop=1` (the default of the newest driver [K10]; an
older kernel can have 0 [NV], and the key `nodrop_param` gives the value), a frame
with the UVC error bit or a lost packet arrives with the error flag [K1, K8, K9]. On a kernel with
`nodrop=0` the driver drops it, and `sequence` has a gap (A-10). The source sets `driver_error = True`
for a flagged buffer and for `bytesused = 0`; the shared loop then flags the slot `CAPTURE_ERROR`
[W 5.1]. The flag alone does not find each corrupt image. [M]: behind one USB hub, about 38 of about 577 images of one
camera were corrupt, and 21 of these were split: 19 in three buffers, 1 in two and 1 in five. The sizes of the buffers
add up to one image, and mostly only a middle one had the flag. In 6 of the 24 split images of all runs, no buffer had
it. Thus the source also reads the start mark and the end mark of each buffer (4.3.3 step 6) [D1VF 1].
- Confidence: high. The kernel release that changed the default is 6.14 by the research [R xplat
  §2.6] [NV]. [M]: with `nodrop` 1, 50 of 55 flagged frames had a whole JPEG, with its start and end markers. Only
  the flag showed them.
- The source works with the value of `nodrop` that the system has. It does not set it, and no text asks a person to change it.
  The user wants "default linux", "so users don't need a root command to change kernel quirks unless we absolutely need it". The
  user said this about the kernel settings in general; `nodrop` is one case of it [KR28 9].
- Diagnostics: `error_flag_frames`, `zero_bytes`, `corrupt_images`, `corrupt_pieces`, `nodrop_param` (from
  `/sys/module/uvcvideo/parameters/nodrop`, or null).
- Certify: `<label>:native-jpeg:*` (`error_flag_frames`, `corrupt_images`, `corrupt_pieces`).

**A-9. The buffer time is on the clock of `perf_counter_ns`.** uvcvideo stamps each buffer with
`ktime_get()` when the `clock` parameter is `CLOCK_MONOTONIC`, the default, at the first payload of the
frame [K8, K10]. Its flags always say `TIMESTAMP_MONOTONIC | TSTAMP_SRC_SOE` [K9]; "SOE" is a label
only: the time is the arrival of the first payload, not the start of exposure [K8]. CPython 3.13
`perf_counter_ns` on Linux reads `clock_gettime(CLOCK_MONOTONIC)` [K12]. Thus
the buffer time `tv_sec × 10^9 + tv_usec × 1000` is on the base of `arrival_ns`. It is the `sample_ns` of a frame
only in an open of the time kind `driver` (4.3.9); in the kind `camera`, `sample_ns` is the stamp of the camera on
the same base [4WZX 6]. With `hwtimestamps=1` the buffer time comes from the camera clock, mapped to the same base
[K8]. The source never sets that option [5F7E 4].
- Confidence: high for the base. [M]: the buffer time and the arrival move in steps of about 4 ms (the grain of the
  URB completions [R xplat §2.6 G-TS]), and the buffer time of the first frame of a start is 0.15 to 1.7 s too
  early.
- If false: a root user set `clock` to realtime. The flags still say monotonic [K9].
- Run-time check, in the kind `driver`: the 200 ms rule of [W 4.2] (`NO_SAMPLE_NS` for the rest of the open after a
  sample time later than its arrival, or earlier by more than the window). On Linux the window is 200 ms and the
  time that the buffers of A-11 hold (466 ms with 8 buffers at 30 fps) [4WZX 16]: a capture thread that waits 250 ms
  loses no frame, and it must not end the sample time of the open. A realtime stamp is decades away from the
  monotonic clock, so the rule catches it. When a stamp fails the rule and is more than 1 s from its arrival, the
  source sets `clock` to `realtime` when the stamp is within 1 s of `time.time_ns()`, else `unknown`.
- Diagnostics: `clock` (`monotonic`, `realtime`, `unknown`), `tstamp_src` (`soe`, `eof`, `unknown`),
  `ts_conversion`, `sample_time_kept`, `sample_minus_arrival_p5_ms`, `_p50_ms`, `_p95_ms`,
  `later_than_arrival`, `clock_param`, `hwtimestamps_param`, `frame_log` (D-2).
- Certify: `<label>:clock:base` (`clock-base-differs`), `<label>:clock:before-arrival`
  (`sample-after-arrival`), `<label>:clock:near-arrival` (`sample-too-early`).

**A-10. `sequence` shows lost frames.** uvcvideo increments `sequence` at each frame start, also for
a frame that it drops [K8, K1]. A gap sets `discontinuity = True` on that frame, or on the next delivered frame when the
buffer after the gap gives no frame (4.3.3 step 6) [W D34].
`source_frame_number` is the count of images since the open (4.3.3 step 6) [W D27].
Read in the kernel source, release 7.0: two buffers never have one `sequence`. A buffer starts only
[when the frame bit of the USB header changes](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1209-L1225), and
[that change adds 1](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1171-L1179).
A lost packet [sets the error flag and starts no buffer](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1531-L1540).
When a frame ends with no end mark, the driver
[reads the same header two times](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1543-L1549)
[before it stores the bit](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1243-L1272).
Thus on plain 7.0 `sequence` has a gap of 1 there and no frame is lost [NV]. The commit
[f078966ca1fb](https://github.com/torvalds/linux/commit/f078966ca1fb1b3865d8e6bbe2705cfd277fc637) removes this false gap.
The commit [2f24ac8dd879](https://github.com/torvalds/linux/commit/2f24ac8dd87983a55f0498898f34a5f2b735b802) puts a gap
at the correct image. The changelog of the Ubuntu kernel package lists the two under 7.0.0-38.38, so the Ubuntu kernel
7.0.0-48.48 has them [A3FW]. The source works with both kinds of kernel. A buffer can also end
[because it is full](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1335-L1341);
it then has the error flag. So a second buffer of one frame with no gap needs two things: the end of the first
buffer (an end mark or a full buffer) and a new frame bit.
No gap does not prove that no frame was lost. When all packets of one frame are lost, the next frame has the same
frame bit as the last one that the driver stored. The driver
[drops it as out of sync](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1209-L1217),
and `sequence` counts neither frame [NV].
- Confidence: high.
- Diagnostics: `sequence_available` (true), `sequence_gaps`, `sequence_lost`, `discontinuity_flags`,
  the `sequence` column of `frame_log` (D-3).
- Certify: `<label>:sequence` (`sequence-unreliable`).

**A-11. Buffers and the newest frame.** `VIDIOC_REQBUFS` with a count that holds 0.1 s of frames at the rate of the
mode, not under 8 and not over 32 (8 up to 80 fps, 12 at 120 fps, 20 at 200 fps) [4WZX 1]; the driver can grant
another count [K6]; the source accepts 2 or more. The metadata node gets the same count. [M]: a control set takes up
to 44 ms, and with 4 buffers a camera at 120 fps lost 2 or 3 frames at each set; with 8 or 16 buffers it lost none.
A control call holds the lock of the video node, so `DQBUF` waits for it (read in the kernel source). The count at
200 fps is [NV]. A capture thread dequeues each buffer, copies it,
requeues it and puts the frame into the waiting place of [W 4.3]. Thus the source is a push source,
with `replaced_count` as on Windows [W D26].
- Confidence: high. If fewer than 2 are granted: stage `open`, code `open-failed`.
- Diagnostics: `buffers_requested`, `buffers_granted`.
- Certify: `<label>:opens`.

**A-12. No call waits for a frame without a limit.** The node opens with `O_RDWR | O_NONBLOCK |
O_CLOEXEC`. The capture thread waits in `select.poll` with a timeout of 100 ms [A], then calls
`VIDIOC_DQBUF`; `EAGAIN` means no buffer [K3].
- Confidence: high.
- Diagnostics: `poll_timeouts`.
- Certify: `<label>:opens`, `<label>:cycles`.

**A-13. Blocking ioctls, the GIL and a stuck kernel wait.** `S_FMT`, `S_PARM`, `STREAMON`, `STREAMOFF`,
the control ioctls and `close()` send USB control requests or stop USB transfers, and they can block.
Each such call is a bounded call. uvcvideo gives each control request a timeout of 5000 ms [K25].
`S_FMT`, `S_PARM` and `STREAMON` send two or more requests (probe, then commit). Thus their limit is
11 s; the limit of every other call is 5 s [W 6.6] [A]. A call that runs at the 15 s ready deadline is
not cut short [W 9.3]. `fcntl.ioctl` releases the GIL during the call for a buffer of 1024 bytes or
less [K11]; each struct of this step is 232 bytes or less [R linuxlib]. `fcntl.ioctl` does not retry
`EINTR` [K11]; the source retries an `InterruptedError` at once.
- A thread in an uninterruptible kernel wait cannot be killed until the wait ends. The camera process
  reports the hang, then calls `os._exit` [W 6.6]. The process can stay alive until the kernel call
  returns; the control request timeouts of 5000 ms bound one request [K25].
- The main process does not wait for that exit. "Apply again" for that camera while the old process
  lives gets the failure code `previous-process-alive`, stage `open`, with no open of the node [A].
  The wait of 10 s then a kill of ADR-6EKB item 84 stays.
- Confidence: high for the GIL; medium for the stuck wait.
- Diagnostics: `t_*_ms` (D-6); on a hang `fail_code` `hung` and `call`.
- Certify: `self:hang-100ms:gap` and `self:hang-100ms:hard-end` (the software rule); a real driver hang cannot be made [cert 7].

**A-14. "In use" is `EBUSY` at `REQBUFS` or `S_FMT`.** V4L2 allows more than one open, so `open()`
succeeds while another process streams. `REQBUFS` returns `EBUSY` for a file that does not own the
queue [K25]. `S_FMT` sends a PROBE request to the camera (`uvc_v4l2_try_format`) and returns `EBUSY` only
after it [K26]. Thus the source calls `VIDIOC_REQBUFS` with `count = 0` first [A]: it sends no USB
request and catches a holder that has buffers. A holder that set a format but has no buffers is not
caught there; `S_FMT` then returns `EBUSY` after its PROBE. `EBUSY` at any open step gives the code
`camera-in-use` and the reason "in use by another program" [W D13]. The source also holds the RECORD priority
(4.13.1).
- Confidence: high.
- Diagnostics: `busy_call` (`reqbufs`, `s-fmt`, `s-parm`, `streamon`, `s-priority`, `g-fmt`, or null). An `EBUSY` of the close does not
  replace the call that failed the open.
- Certify: `<label>:in-use` (`outcome`, `call`); `probe:camera-holders`. The summary item of a model
  whose every unit another program holds is `skipped` with the reason `busy` in the certify format
  1.4.0 [U] [cert 3.4].

**A-15. A USB bandwidth refusal fails `STREAMON`.** uvcvideo returns `EIO` when no alternate setting is
fast enough [K8]. A refusal of the host controller at `usb_set_interface` or at the URB submit comes
back as it is [K8]; the research names `ENOSPC` and `ENOMEM` [R xplat §2.6 G-BW], and `EFBIG` is
possible at the submit [NV for each]. [M]: `ENOSPC` came for a second OV9281 behind one hub, in each try
[P1J7 5]. `EIO` also comes from a broken bulk descriptor [K8]. The source
maps `EIO`, `ENOSPC`, `ENOMEM` and `EFBIG` at `STREAMON` to the code `usb-bandwidth` with the reason
"USB bandwidth refused, or a device error (errno <name>)" [A].
- Confidence: medium.
- Diagnostics: `native_code`, `native_domain` (`errno`), `call` (`streamon`); `usb_alt` (A-22).
- Certify: `group:open` (`refusal_signal`, `native_code`, `call`).

**A-16. Access to the node.** A desktop seat gives the user an ACL on `/dev/videoN`; an SSH session
needs the `video` group [R xplat §2.6 L-DESK]. `open()` fails with `EACCES` without access: code
`no-access`, stage `open`. Detection still lists the camera from sysfs, with `modes_read: false` [A].
- Confidence: high for `EACCES`; medium for the seat ACL.
- Diagnostics: `access` (`seat-acl`: access with no `video` group; `video-group`: `os.getgroups()`
  holds the group id of `video`; `root`: effective user id 0; `none`) (D-8).
- Certify: `system:camera-access`.

**A-17. The controls and their ids.** The source uses the control ids of `videodev2.h`, never the
names [R linuxlib]: `V4L2_CID_EXPOSURE_AUTO` (menu), `V4L2_CID_EXPOSURE_ABSOLUTE`, `V4L2_CID_GAIN`,
`V4L2_CID_AUTOGAIN`, `V4L2_CID_FOCUS_ABSOLUTE`, `V4L2_CID_FOCUS_AUTO`, `V4L2_CID_AUTO_WHITE_BALANCE`,
`V4L2_CID_WHITE_BALANCE_TEMPERATURE`, `V4L2_CID_POWER_LINE_FREQUENCY` and
`V4L2_CID_EXPOSURE_AUTO_PRIORITY`. The menu order is AUTO, MANUAL, SHUTTER_PRIORITY,
APERTURE_PRIORITY [K2], that is 0 to 3. UVC cameras often offer only MANUAL (1) and
APERTURE_PRIORITY (3) [NV]. `VIDIOC_QUERY_EXT_CTRL` gives the range, the step, the default and the
flags.
- Manual exposure: one `VIDIOC_S_EXT_CTRLS` with the menu set to MANUAL (1) and the absolute value.
  uvcvideo sends the menu to the camera before the value, whatever the order in the call, and returns `EACCES` for an
  absolute value while the menu is not MANUAL [K26]. The source puts the menu
  first and never sends an absolute value alone in an auto mode.
- Exposure in SHUTTER_PRIORITY (2), only at the restore (4.7): one call with MANUAL and the value, and then one call
  with the menu item 2. uvcvideo refuses a value in one call with the item 2 [K26].
- Manual focus: two calls of `VIDIOC_S_EXT_CTRLS`, first `V4L2_CID_FOCUS_AUTO` = 0 and then the value. In one call,
  uvcvideo sends the value first [K26], and a camera with auto focus on refuses it. [M]: the C922 gave `EACCES` 3
  times in 3, and auto focus stayed on; the two calls passed 3 times in 3
  ([the evidence](../decisions/evidence/YJ9T-lock-check-on-a-real-camera.md)). Other models are [NV].
- When the second call of a focus set fails, the source sets `V4L2_CID_FOCUS_AUTO` back to its value of before the set.
  The failure of the second call is the failure of the set. When the mode cannot go back, the reason also says
  "auto focus is off now". The source sets no mode back in three cases: after a hang, after an unplug, and at the restore,
  where auto focus was off before the open.
- The restore record holds the state between the two calls (4.7), so a kill between them does not leave auto focus off.
- `V4L2_CID_EXPOSURE_AUTO_PRIORITY` (`exposure_dynamic_framerate`) acts only in the auto modes [K2]. It lets a
  camera lower its rate in dim light. After the first frame of each open, the source sets it to 0 when the camera
  lists it and its value is not 0 [5F7E 6] [4WZX 8]. The close does not set it back (4.7). A value that cannot be
  read is not taken as 0: `dynamic_framerate_off` is then false, with a log line.
- The source sends no value outside the range of `VIDIOC_QUERY_EXT_CTRL` (4.3.5) [4WZX 9]. [M]: the driver turned a
  gain of -5 into the maximum gain and reported no error.
- White balance and power line frequency: read only [W D43, D44]. Gain and focus: set (4.3.5).
- Confidence: high.
- If false: `control-failed` with the errno; the camera keeps its earlier values [W U14].
- Diagnostics: the control keys of D-4 (4.6.2); `ae_off_ok`, `af_off_ok`, `ae_back_on_after_s`.
- Certify: `<label>:controls`, `<label>:settings-stick:*`, `<label>:auto-off:*`.

**A-18. The exposure unit map.** skellycam keeps the unit of today: a power of two in seconds
[W D35]. `exposure_time_absolute` is in units of 100 µs [K2]. The map is
`native = clamp(floor(2^v × 10000 + 0.5), min, max)`, rounded to the step of the control from its
minimum; the read-back is `v = round(log2(native / 10000))` [A].

| v (log2 s) | Exposure | Native (100 µs) | Error |
|---|---|---|---|
| -12 | 0.244 ms | 2 (3 when the minimum is 3) | -18 % (+23 %) |
| -11 | 0.488 ms | 5 | +2.4 % |
| -10 | 0.977 ms | 10 | +2.4 % |
| -9 | 1.95 ms | 20 | +2.4 % |
| -8 | 3.91 ms | 39 | -0.16 % |
| -7 | 7.81 ms | 78 | -0.16 % |
| -6 | 15.6 ms | 156 | -0.16 % |
| -5 | 31.25 ms | 313 | +0.16 % |

The read-back of each set compares the native value that was sent after the clamp with the value
read. The status reports the log2 value (an int [W 8.4]); the diagnostics hold the native value.
- Source: [K2]; the minimum of 3 is the C922 value of the research [NV]. Confidence: high.
- Diagnostics: `exposure_unit` (`100us`), `exposure_native_at_m7` (78), `exposure_value`,
  `exposure_min`, `exposure_max`, `exposure_step`.
- Certify: `<label>:controls:exposure-scale` (`unit-mapping`), `<label>:settings-stick:*`,
  `<label>:exposure:<base>`.

**A-19. A read-back can come from the cache.** uvcvideo can answer `G_EXT_CTRLS` from its cache
[R xplat §2.6 G-CTRL]. A read-back proves that the driver took the value, not that the camera uses it.
- Confidence: medium. Run-time check: none.
- Certify: `<label>:settings-stick:image-effect` (`no-image-effect`).

**A-20. Controls hold while the stream runs.** The source sets the controls after the first frame
[W D20] and keeps the node open and streaming. Read in the kernel source, release 7.0 [A3FW]: an open file does not keep
the camera awake, but a stream does
([the code](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_queue.c#L178-L206)).
Only [some calls](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_v4l2.c#L1204-L1230)
wake it. The first of them in an open is `S_FMT`. A camera that was idle can get a USB reset there, and lose its
controls. uvcvideo then
[writes the controls again](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_ctrl.c#L2966-L2994)
that were changed since the plug-in. The source reads and sets the controls after the first frame, so after such a reset.
The stream then keeps the camera awake until `STREAMOFF`. Thus the source makes no second check of the controls. When the
write of uvcvideo fails, a value can be wrong (10.1). The source never sets a control on a
camera that does not stream; the restore of 4.7 runs before `STREAMOFF` [A].
- Confidence: medium.
- Diagnostics: `<control>_before`, `<control>_value`.
- Certify: `<label>:settings-stick:holds` (`setting-reverted`), `<label>:settings-stick:each-open`
  (`setting-lost-on-reopen`).

**A-21. Close and reopen.** `STREAMOFF`, `munmap` and `close()` release the camera in under 1 s (the tries of 4.3.10 can add 1.5 s), and a
reopen at once works. [M]: 8 of 8 reopens on each of four models, each close in 0.15 s or less, and 50 open and
close cycles. A stopped camera can keep its USB bandwidth (4.3.10). The Kiyo Pro needs the USB `NO_LPM` quirk of kernel 7.0 and of the stable
kernels 6.12.81, 6.18.34 and 6.19.12 [R xplat §2.6] [NV].
- Confidence: low.
- Diagnostics: `t_close_ms`, `kernel` (`major.minor`).
- Certify: `<label>:cycles` (it holds the open and close times), `system:kernel`.

**A-22. The alternate setting.** The USB link label comes from the lookup of [req 3.4] with the
values of [req 3.2] (`"USB 1"`, `"USB 2"`, `"USB 3"`, `"unknown"`) [U]; this spec has no second lookup.
The source reads only the granted alternate setting. The node's `device` link is the VideoControl
interface [K10], whose alternate setting is always 0. The granted alternate setting is
`bAlternateSetting` of the VideoStreaming interface: a sibling under the same USB device with
`bInterfaceClass` 0e and `bInterfaceSubClass` 02, read after `STREAMON` [A]. When the function has two
or more VideoStreaming interfaces, the source takes the one with a non-zero value; with two non-zero
values, `usb_alt` is null [A].
- Confidence: medium.
- Diagnostics: `usb_alt` (D-9).
- Certify: `group:open`, `system:usb`.

**A-23. The binary layout is computed for the host.** `abi.py` builds each struct with
`ctypes.Structure` from the C types of `videodev2.h`, and each ioctl number with the `_IOC` arithmetic
from `ctypes.sizeof` of its struct [U]. The builder takes an ABI description: the size of a pointer,
the size of a `long` and the alignment of a 64-bit integer [A]. At run time the description is that of
the host, measured with `ctypes` (`sizeof(c_void_p)`, `sizeof(c_long)`, `alignment(c_int64)`); a test
passes the descriptions of other systems. For a pointer or `long` of 4 bytes the builder uses
`c_uint32` stand-ins, and for a 64-bit alignment of 4 it sets `_pack_ = 4`. Thus the layout and the
numbers follow the C ABI of the system that runs the code [A]:
- `v4l2_buffer.timestamp` has the 64-bit time layout: two 64-bit integers, as
  `__kernel_v4l2_timeval` "for 64-bit time_t" [K27]. On LP64 this is the `struct timeval` of today.
  On a 32-bit userspace it is the layout of a program built with a 64-bit `time_t`, which uses the
  standard ioctl numbers [K27]. The source never uses the old 32-bit `timeval` layout and its
  `_TIME32` numbers: a 32-bit kernel translates those only with `CONFIG_COMPAT_32BIT_TIME`, and a
  64-bit kernel takes the 64-bit time layout of a 32-bit program as `v4l2_buffer32` (two
  `compat_s64`), "correct for all architectures including i386, but not x32" [K28].
- `m.userptr` is an `unsigned long` and `m.planes` a pointer [K27]: 4 bytes on a 32-bit userspace.
- `v4l2_format.fmt` holds `struct v4l2_window`, which has pointers [K27]; the ctypes union holds a
  `c_void_p` member, so that `fmt` gets the alignment of a pointer (offset 8 on LP64, 4 on ILP32).
- `v4l2_ext_controls.controls` is a pointer (`c_void_p`); `v4l2_ext_control` and its union are
  packed [K27, K28].
- The alignment of a 64-bit integer differs: 8 on 32-bit arm (EABI), 4 on i386. `ctypes` takes it from
  the host [A]. By this arithmetic `v4l2_buffer` is 88 bytes on LP64 (`VIDIOC_DQBUF` 0xC0585611), 80
  bytes on 32-bit arm (0xC0505611) and 76 bytes on i386 (0xC04C5611) [NV for the 32-bit values].
- The research layer (linuxlib) fixes LP64 with `u64` stand-ins for the pointers; the port replaces
  them with `c_void_p` and `c_ulong` [A].
- The x32 ABI of x86_64 has other alignment rules [K28]. Native detection refuses there (a 4-byte
  pointer on an x86_64 machine): the native backend is missing, and the OpenCV source is used [A].
- A 32-bit userspace needs kernel 5.6 or later: the 64-bit time layout of `v4l2_buffer` for a 32-bit
  program and the `_TIME32` translation came with that release [R cross-spec review §5 item 4] [NV
  against the kernel history]. On ILP32 with an older kernel, native detection refuses
  (`backend-missing`) [A].
- A 32-bit system is unverified, as any system: it keeps the OpenCV source until a certify run passes
  there (4.9) [U]. The local record and the evidence key hold the ABI (`lp64`, `ilp32`) [A].
- Confidence: high for LP64; medium for 32-bit.
- Certify: `detect` (`backend-missing` on x32), and the camera checks on a 32-bit system.

**A-24. Spawned processes and file handles.** Camera processes use `spawn` [U]. The node opens with
`O_CLOEXEC`, so no child inherits it. Confidence: high.

### 2.2 macOS (AVFoundation, CoreMediaIO)

**M-1. Enumeration.** `AVCaptureDeviceDiscoverySession` with the device types `external` and
`builtInWideAngleCamera` (and `continuityCamera` where present) and the media type video lists the
cameras, with no camera permission [R mac_avf] [NV].
- Confidence: medium. If false: detection is empty until permission is granted.
- Diagnostics: `tcc`; `nodes_seen`.
- Certify: `detect`, `system:camera-access`.

**M-2. Identity.** For a USB camera, `uniqueID` is the hex form of `locationID << 32 | VID << 16 |
PID`; it holds the port [R xplat §2.5 item 4] [NV]. The `camera_id` input is `avf:` plus the
lower-case `uniqueID` [A, U]. VID and PID come from `uniqueID`, else from `modelID` [R mac_avf]
[NV]. A built-in or Continuity camera has no USB IDs.
- Confidence: medium.
- Diagnostics: `id_source` (`unique-id`), `has_serial` (false: AVFoundation gives no serial).
- Certify: `<label>:identity:stable`, `<label>:identity:unique`.

**M-3. Virtual cameras.** A virtual camera has a `transportType` that is not USB, or a name with
"virtual" [W 7.1] [NV for the transport value]. A built-in or Continuity camera is real.
- Confidence: low. Certify: `detect` (its count `virtual`).

**M-4. Mode list.** Each `AVCaptureDeviceFormat` has a media subtype, the dimensions and
`videoSupportedFrameRateRanges`. An MJPG mode of a UVC camera has the subtype `'dmb1'`
(`kCMVideoCodecType_JPEG_OpenDML`) [K18]. A range whose minimum and maximum rates are equal gives its
exact `minFrameDuration` `v/t` as `fps_num = t`, `fps_den = v` [A]. A range with a lower minimum than
maximum gives the rates 30000/1001, 30/1 and 60/1 that fall inside it, as A-4 does [A]; the source
then sets that exact frame duration. One third-party run saw the MJPG modes offered only as decoded
`'420v'` [R stack §4.3] [NV].
- Confidence: medium.
- Diagnostics: `modes_listed`, `mjpg_sizes`, `subtypes` (a fixed string of the FourCCs seen).
- Certify: `<label>:detect`, `<label>:modes:granted:<mode>`.

**M-5. The camera JPEG arrives in a block buffer (the gating question).** With `videoSettings = {}`
the output gives "samples in their device-native format" [K15]; compressed output exists on macOS
only [K16]. Chromium asks for `'dmb1'` through `kCVPixelBufferPixelFormatTypeKey` and reads the bytes
of each sample as MJPEG [K18]. Thus a sample of a `'dmb1'` format has a `CMBlockBuffer` with the JPEG
and no `CVPixelBuffer` [NV]. Whether these are the camera's bytes, or a JPEG that Apple's UVC camera
extension made again, no source shows [NV].
- Confidence: low to medium. This is the largest risk (7.3, risk 1).
- Run-time check on the first sample of each open: `CMSampleBufferGetImageBuffer` is null,
  `CMSampleBufferGetDataBuffer` is not null, the subtype is `'dmb1'`, and the bytes start with
  `FF D8`: `delivered = jpeg`. A pixel buffer: `delivered = decoded`. The source tries the variants
  `empty` and `dmb1` (4.4.3).
- Diagnostics: `delivered`, `video_settings` (`empty`, `dmb1`), `bytesused_equals_payload`,
  `sha256_00` to `sha256_29`, `dqt_sha256` (D-1, D-11).
- Certify: `<label>:native-jpeg:*`. Byte-true is shown only by the DQT and DHT proof rules of 4.4.10:
  `dqt_sha256` equals the value of the same model on Windows or Linux in the evidence file
  [cert 11.2], or `dht_present` is false for a model with no DHT, and the DQT differs from Apple's
  encoder (B4) [A, K29].
- Certify also tries each other approach of 4.4.10 as a probe [U].

**M-6. Session order, mode and rate.** The session preset is applied when the input is added [NV]. Thus the order is: `beginConfiguration`; `addInput`; `addOutput`;
`lockForConfiguration` of the device; `activeFormat`; `activeVideoMinFrameDuration` and
`activeVideoMaxFrameDuration` set to the chosen exact duration; `commitConfiguration`; `startRunning`
while the device lock is held; then `unlockForConfiguration` [R mac_avf header] [A]. Each later
`startRunning` (the variant restart of 4.4.3) takes the lock again in the same way. The source reads
back `activeFormat` and `activeVideoMinFrameDuration`; a difference is stage `set mode`, code
`no-mode`.
- Confidence: medium.
- Diagnostics: the keys of D-1.
- Certify: `<label>:opens`, `<label>:rate`, `<label>:modes:granted:<mode>`.

**M-7. Threads and the run loop.** The sample delegate runs on a serial dispatch queue that the
source makes (`dispatch_queue_create`). Sample delivery needs no main run loop. AVFoundation
notifications come through `addObserverForName:object:queue:usingBlock:` with an
`NSOperationQueue`. CoreMediaIO sends its notifications on the main run loop unless
`kCMIOHardwarePropertyRunLoop` is set to NULL [NV]. A spawned child runs no main run loop,
so `PyObjCLayer.__init__` sets that property to NULL before any other CoreMediaIO call [A]. Each of
these facts is [NV] in a spawned child with no `NSApplication`.
- Confidence: low to medium.
- If false: no frame (`first-frame-timeout`), or no removal event (then the 2 s stall rule [W 9.5]).
- Diagnostics: `t_first_frame_ms`, `notifications_seen`.
- Certify: `<label>:opens`.

**M-8. PyObjC releases the GIL during an Objective-C call.** A blocked `startRunning`, `stopRunning`
or `lockForConfiguration` must not stop the other threads of the camera process, or the bounded calls
and the 100 ms rule fail [U, W 6.6] [NV].
- Confidence: medium.
- If false: a hung call stops the camera process, and its camera holds the gate until the stall watch
  of the main process [U].
- Certify: `self:hang-100ms:gap` and `self:hang-100ms:hard-end`; T-UNX-84 checks the GIL release on the macOS runner.

**M-9. The sample time is host time on the clock of `perf_counter_ns`.** Each sample time is on
`synchronizationClock` [K14]. The host time clock uses `mach_absolute_time` [K13], and so does
`perf_counter` [K12]. The source converts each PTS: when the sync clock is not the host clock, first
`CMSyncConvertTime(pts, syncClock, CMClockGetHostTimeClock())`; then
`CMClockConvertHostTimeToSystemUnits` to mach units, as Chromium does [K18]; then the timebase of
`mach_timebase_info` to nanoseconds, the base of `perf_counter_ns` [A]. Whether the PTS is the host
time at arrival or a time from the camera clock is not known [R xplat §2.5 item 3] [NV].
- Confidence: medium for the base; low for its meaning.
- If false: the 200 ms rule of [W 4.2] gives `NO_SAMPLE_NS`.
- Diagnostics: `clock` (`host` when the sync clock is the host clock, else `device`), `tstamp_src`
  (`unknown`), `ts_conversion`, `sync_clock_is_host`, `sample_time_kept`,
  `sample_minus_arrival_p5_ms`, `_p50_ms`, `_p95_ms`, `later_than_arrival`, `frame_log` (D-2).
- Certify: `<label>:clock:*`.

**M-10. Drops are visible.** `captureOutput:didDropSampleBuffer:fromConnection:` comes for each frame
that AVFoundation drops (`alwaysDiscardsLateVideoFrames` is true) [NV]. `CMIOSampleBufferGetSequenceNumber`
gives a sequence number for each sample [R mac_avf] [NV]. A drop or a sequence gap sets
`discontinuity = True` on the next frame [W D34].
- Confidence: low to medium.
- Diagnostics: `drops_reported`, `sequence_available`, `sequence_gaps`, `sequence_lost`,
  `discontinuity_flags` (D-3).
- Certify: `<label>:sequence` (`not-run` with `no-sequence` when `sequence_available` is false). Then
  the sequence check does not block the gate: `<label>:time-gaps` judges the gaps from the arrival
  times [cert 10.2, 11.3] [ADR-H0BQ](../decisions/entries/H0BQ-user-rulings-of-the-spec-integration.md).

**M-11. Another app can use the camera at the same time.** Reversed on 2026-11-25 (Q787 of
[ADR-AA4X](../decisions/entries/AA4X-decisions-of-the-user-on-exclusive-access-of-a-camera.md)): 4.13.2 replaces
the rule "the source never fails for sharing alone" below. The text of the draft stays for the record. macOS lets
two processes stream one camera [NV]. The other app can change the active format [NV]. The source never fails for sharing alone. It
checks the dimensions of the format description of each sample against the opened mode; a change
gives the failure code `format-changed`, stage `streaming` [A]. `AVErrorDeviceInUseByAnotherApplication`
gives `camera-in-use` [NV that macOS returns it].
- Confidence: low.
- Diagnostics: `format_changes`.
- Certify: `<label>:in-use` (`outcome` `shared` or `refused`).

**M-12. Errors and removal.** `AVCaptureSessionRuntimeErrorNotification` carries an `NSError` in
`AVCaptureSessionErrorKey`. `AVCaptureDeviceWasDisconnectedNotification` reports a removal. The source
maps an error by its `AVError` name, read from the PyObjC constants, never from a number in the code
[A] [NV for which names exist on macOS].
- Confidence: medium.
- Diagnostics: `fail_code`, `native_code`, `native_domain` (`nserror`), `call`.
- Certify: the in-use check sees the error path; no unplug test [U].

**M-13. A USB bandwidth refusal has no documented signal.** It can be a runtime error, a session with
no frame, or a low rate [R xplat §2.5 item 6]. The source gives `first-frame-timeout`, or the rate
check fails; it cannot tell bandwidth from another cause [A].
- Confidence: low.
- Certify: `group:open` (`refusal_signal` `zero-frames` or `low-rate`).

**M-14. Camera permission.** `AVCaptureDevice.authorizationStatus(for: .video)` gives `notDetermined`,
`restricted`, `denied` or `authorized` [K17] (0 to 3 in the header [NV against a page]). A process
without permission gets zero frames and no error [R xplat §2.5 item 5] [NV]. The source reads the
status before each open. Any value other than `authorized` gives the code `no-permission`, stage
`open`, reason "camera permission is <status>". The source never calls `requestAccess`; the app asks
(`askForMediaAccess('camera')` in `skellycam-ui/electron/main/index.ts`). The packaged app already has
`NSCameraUsageDescription` and `com.apple.security.device.camera` (`skellycam-ui/electron-builder.json`,
`skellycam-ui/entitlements.mac.plist`), which Apple requires [K17]. The permission belongs to the app
that starts the process [R xplat §2.5 item 5] [NV].
- Confidence: medium.
- Diagnostics: `tcc` (`granted`, `denied`, `restricted`, `not-determined`) (D-8).
- Certify: `system:camera-access`.

**M-15. Controls.** On macOS, `AVCaptureDevice.ExposureMode.custom` is listed (macOS 10.15 and
later), but `setExposureModeCustom` and `exposureDuration` do not exist there [K19]. Thus AVFoundation
cannot set an exposure value on macOS; it can lock the current exposure (`locked`, after
`isExposureModeSupported(.locked)`) [K19]. Values are possible only through CoreMediaIO feature
controls (a public API, through Apple's own driver) or UVC class requests on endpoint 0 [R macctl §1,
K29]. A device request with no open is documented for requests that do not change the state of the
device as a standard request does (`IOUSBLib.h`, [K29]). CoreMediaIO coverage on our four cameras is
not known; one report needed undocumented control classes [R macctl §1, §3 R1] [NV].
- The user ruled: "I want to use the widest/best supported route for camera control and prefer that
  over the measurement units for exposure. So if the method that uses EV is better than the one that
  uses seconds, I'd take that." [U] This replaces the rule of the earlier commits "exposure only where
  the control gives seconds".
- Thus A1 (`NativeValue`), A2 (`AbsoluteValue`, in any unit, EV included) and A3 (`NativeData` on the
  `uc**` classes) are the candidate product routes for exposure, gain and focus [U]. The route of each
  control of a model is chosen by 4.4.6. Endpoint 0 (A5, A6) and the exclusive opens (A7, A8) stay
  certify probes [U].
- A camera with no working route for exposure has no manual exposure: no Manual, no Auto and no
  exposure control in native capture; the camera keeps the exposure that macOS gives it; the warning
  `no_manual_exposure` says so (4.5) [U]. Rule 6 of YR30 changes this outside certify (4.5 item 3).
- Confidence: low.
- Diagnostics: `control_path` (`cmio-native`, `cmio-absolute`, `cmio-native-data`, `none`),
  `exposure_unit` (`seconds`, `ev`, `native`, `native-data`, `none`), `<c>_route_proven`, the set and
  get return codes (`native_domain` `osstatus`) (D-4).
- Certify: `<label>:controls`, `<label>:settings-stick:*`, and the probes
  `probe:<model>:a1-cmio-native:<control>`, `a2-cmio-absolute:<control>`,
  `a3-cmio-native-data:<control>`, `a5-ep0-interface:<control>`, `a6-ep0-device:<control>`
  [cert 10.7].

**M-16. Video effects.** Center Stage, Portrait, Studio Light and Reactions change the frames, and
AVFoundation reports them; Edge Light (macOS 26.2 and later) is not reported [R xplat §2.5 item 5].
The source reads the flags at the open and does not change them [A].
- Confidence: medium.
- Diagnostics: `center_stage`, `portrait`, `studio_light`, `reactions` (booleans or null),
  `edge_light` (always null) (D-8).
- Certify: `system:video-effects`.

**M-17. Close.** The observers are removed, the delegate is set to nil, the restore of 4.7 runs,
`stopRunning`, then the input and the output are removed and the objects released. Each step is
bounded. The close takes under 1 s [NV].
- Confidence: low. Diagnostics: `t_close_ms`. Certify: `<label>:cycles`.

**M-18. The USB link.** The label comes from the lookup of [req 3.4] [U]. `usb_alt` is null on
macOS.

**M-19. macOS 12.3 and later.** `synchronizationClock` needs macOS 12.3 [K14]; the PyObjC wheels allow
macOS 10.13 [K21]. Native detection refuses on an older macOS: the native backend is missing, and the
OpenCV source is used [U]. No `masterClock` fallback is written [A].
- Confidence: high. Certify: `detect` (`backend-missing`).

**M-20. PyObjC in the frozen app.** PyInstaller 6.22.3 collects the PyObjC frameworks that the source
imports [NV]. T-UNX-88 finds a gap; then `skellycam.spec` adds hidden imports on macOS only.
- Confidence: medium. Certify: `detect` (`backend-missing`).

### 2.3 Assumption summary

| ID | Short statement | Conf. | Certify check |
|---|---|---|---|
| A-1 | Capture nodes by `device_caps`; metadata nodes skipped | high | `detect` |
| A-2 | Identity: serial, else port chain from sysfs; by-id not used | med | `<label>:identity:*` |
| A-3 | v4l2loopback: no USB parent, driver name | med | `detect` (its count `virtual`) |
| A-4 | ENUM ioctls give discrete MJPG sizes and intervals | high | `<label>:detect`, `<label>:modes:granted:*` |
| A-5 | `S_FMT` can grant another size; read back | high | `<label>:modes:granted:*`, `<label>:native-jpeg:*` |
| A-6 | `S_PARM` sets the rate; read back with tolerance 0.0001 | high | `<label>:rate`, `<label>:modes:granted:*` |
| A-7 | mmap MJPG buffers are the camera's bytes | high | `<label>:native-jpeg:*` |
| A-8 | Corrupt frames carry `V4L2_BUF_FLAG_ERROR` (nodrop) | high | `<label>:native-jpeg:*` |
| A-9 | Buffer time is `CLOCK_MONOTONIC`, the base of `perf_counter_ns` | high (grain NV) | `<label>:clock:*` |
| A-10 | `sequence` gaps show lost frames | high | `<label>:sequence` |
| A-11 | 0.1 s of mmap buffers, from 8 to 32; push source with the newest frame | high | `<label>:opens` |
| A-12 | `O_NONBLOCK` and `poll`: no unbounded wait for a frame | high | `<label>:cycles` |
| A-13 | Blocking ioctls bounded (11 s for probe and commit, else 5 s); GIL released | high / med | `self:hang-100ms:gap` and `self:hang-100ms:hard-end` |
| A-14 | In use is `EBUSY` at `REQBUFS(0)` or after the PROBE of `S_FMT`; the RECORD priority (4.13.1) | high | `<label>:in-use`, `<label>:in-use-mid-take` |
| A-15 | Bandwidth refusal is `EIO` (or `ENOSPC`, `ENOMEM`, `EFBIG`) at `STREAMON` | med | `group:open` |
| A-16 | No access is `EACCES`; seat ACL, `video` group or root | high / med | `system:camera-access` |
| A-17 | Control ids; the exposure menu in the same call, auto focus off in its own call; no absolute value in auto | high | `<label>:controls`, `<label>:auto-off:*` |
| A-18 | log2 s to 100 µs map; -7 gives 78 | high | `<label>:controls:exposure-scale` |
| A-19 | Read-back can be cached | med | `<label>:settings-stick:image-effect` |
| A-20 | Controls hold while streaming | med | `<label>:settings-stick:holds`, `<label>:settings-stick:each-open` |
| A-21 | Close under 1 s; reopen works; Kiyo Pro quirk by kernel | low | `<label>:cycles`, `system:kernel` |
| A-22 | Alternate setting of the VideoStreaming interface; USB link from [req 3.4] | med | `group:open`, `system:usb` |
| A-23 | Layout and ioctl numbers from an ABI description; 64-bit time layout; x32 and ILP32 before kernel 5.6 refused | high / med | `detect` |
| A-24 | `spawn` and `O_CLOEXEC` | high | — |
| M-1 | Discovery session lists cameras with no permission | med | `detect` |
| M-2 | `uniqueID` = locationID, VID, PID (holds the port) | med | `<label>:identity:*` |
| M-3 | Virtual by transport type or name | low | `detect` (its count `virtual`) |
| M-4 | MJPG modes have subtype `'dmb1'`; ranges give 29.97, 30, 60 inside them | med | `<label>:detect`, `<label>:modes:granted:*` |
| M-5 | `'dmb1'` samples hold the camera JPEG in a block buffer | low–med | `<label>:native-jpeg:*` |
| M-6 | Session order; format and duration under the lock across `startRunning` | med | `<label>:rate`, `<label>:modes:granted:*` |
| M-7 | Delegate queue and notifications with no run loop; CMIO run loop NULL | low–med | `<label>:opens` |
| M-8 | PyObjC releases the GIL | med | T-UNX-84, `self:hang-100ms:gap` and `self:hang-100ms:hard-end` |
| M-9 | PTS converted to the host clock and the `perf_counter_ns` base | med / low | `<label>:clock:*` |
| M-10 | Drops and sequence numbers are visible | low–med | `<label>:sequence`, `<label>:time-gaps` |
| M-11 | Reversed (4.13.2): a camera in use is refused, the configuration lock is held, the in-use flag is watched | low | `<label>:in-use`, `<label>:in-use-mid-take`, `probe:<model>:hog-mode` |
| M-12 | Runtime errors and removal by notification | med | `<label>:in-use` |
| M-13 | No bandwidth error; first-frame timeout or low rate | low | `group:open` |
| M-14 | Permission status read; no permission gives zero frames | med | `system:camera-access` |
| M-15 | Controls through the widest working CoreMediaIO route (A1, A2, A3), any unit; else no manual exposure | low | `<label>:controls`, `<label>:settings-stick:*`, `probe:<model>:a1-cmio-native:<control>` and the other probes of [cert 10.7] |
| M-16 | Effect flags readable; Edge Light not | med | `system:video-effects` |
| M-17 | Close under 1 s | low | `<label>:cycles` |
| M-18 | USB link from [req 3.4] | — | `system:usb` |
| M-19 | macOS 12.3 and later | high | `detect` |
| M-20 | PyObjC works in the frozen app | med | T-UNX-88, `detect` |

## 3. What stays and what is shared

- The capture interface of [W 4.1] stays: `open`, `read_frame`, `set_controls`, `close` and
  `replaced_count`. Section 4.2 adds `diagnostics()` and the failure code.
- The shared loop, the gate, the warm-up, the rate check, the recorder and the rings stay as
  [W 5] to [W 12] give them, with the changes of 4.2 and 4.5. The floor of 30 fps [W U11], the size
  floor (640 wide and 360 high) [W 22.2, U Q887 to Q889] and one rate (30 or 60) for all cameras [U] apply to each source. The
  size floor is in the shared code (`modes.py`, the whole-request check, the shared loop); it is [NV] on
  Linux and macOS until a certify report.
- `CaptureWaitingPlace` of `source.py` serves both new sources (push sources).
- The OpenCV source stays on each Linux and macOS system until a certify report of that system passes
  [cert 11.3], and while native capture does not work there at all (4.9) [J83M 4] [YR30 1, 2].

## 4. The design

### 4.1 Package layout

| Path | Content |
|---|---|
| `skellycam/core/camera/capture/bounded.py` | The bounded call of [W 6.6], moved out of `media_foundation/bounded.py` with no COM, with a limit argument (5 s default, 11 s for A-13). `media_foundation/bounded.py` keeps a wrapper that joins the MTA in each worker [A]. |
| `skellycam/core/camera/capture/failure_codes.py` | The failure codes of 4.6.3. Pure. |
| `skellycam/core/camera/capture/exposure_units.py` | The map of A-18, and the macOS route scales of 4.4.6. Pure. |
| `skellycam/core/camera/capture/camera_checks.py` | The reader of the record of checked models of [cert 2.5] and of the shipped evidence file, for the main process, and the writer `write_record` of the record, which only certify calls. The pure function `system_state` (4.9) also goes here; it is not built. Pure file I/O. |
| `skellycam/core/camera/capture/v4l2/` | Linux only at run time. `abi.py` (ctypes structs and ioctl numbers computed for the host (A-23), and constants; ported from linuxlib, whose LP64 reference values become test values); `device.py` (the seam: `V4L2System`, with the real calls `os.open`, `fcntl.ioctl`, `mmap`, `select.poll`, `os.close`, and sysfs reads under a root path); `detect.py`; `controls.py`; `errors.py` (errno to code, pure); `meta.py` (the blocks of a metadata buffer, pure), `clock.py` (the clock model of 4.3.9, pure) and `stamps.py` (the kind of time of an open and the stamp of each frame, pure) [4WZX 13]; `source.py` (`V4L2Source`). |
| `skellycam/core/camera/capture/avfoundation/` | macOS only at run time. `layer.py` (the seam: `AVLayer`, and `PyObjCLayer`, the real calls); `detect.py`; `controls.py` (CoreMediaIO); `errors.py` (AVError name to code, pure); `source.py` (`AVFoundationSource`). |
| `skellycam/tests/capture/fake_v4l2.py`, `fake_avfoundation.py` | The fake layers of 6.2. |

Import rule [A, Q 1]. `media_foundation/` is Windows only [U]; Linux and macOS each get their own
folder [U]. `v4l2/` runs only on Linux and `avfoundation/` only on macOS. Each of their modules imports
only the standard library at module level: `fcntl`, `mmap` and `select.poll` load inside
`V4L2System` methods; `objc` and the PyObjC frameworks load inside `PyObjCLayer.__init__`. Thus the
fake-layer tests run on Windows, Linux and macOS, as the parity ruling asks [U]. This differs from
[W U18].

### 4.2 Shared changes (step 7s)

1. `CaptureFailure` gets `code: str`, a value of 4.6.3. The failure object of [W 12] gets `"code"`
   beside `stage` and `reason` [U]. A `rate-low` failure also gets `"declared_fps"` and `"measured_fps"` [W 12]
   [ADR-G46F](../decisions/entries/G46F-choices-of-the-tile-style-lane.md). Media Foundation sets codes too: the in-use HRESULTs give
   `camera-in-use`, the removal HRESULTs give `device-removed`, `0x800718CF`
   (`USB_INSUFFICIENT_BANDWIDTH`, in `errors.py`) gives `usb-bandwidth`, others `open-failed` or
   `stream-error` [W 6.7]. `_mark_ended` of `camera_group.py` gives `process-ended`. The text form
   stays `Camera {id} failed during {stage}: {reason}` [W D40].
2. Each source has `diagnostics() -> dict` with every key of 4.6.2 (null where it cannot fill one).
   The OpenCV source gives `backend` and null for each other source key. The diagnostics do not go
   into `CameraStatus.info`: that array holds 16,384 bytes, and `update_info` cuts a longer JSON text,
   so the JSON breaks (`camera_status.py`). The path [ADR-AC5B](../decisions/entries/AC5B-choices-of-the-third-consistency-check.md):
   - The camera process sends the full dict (the source keys and the keys of the shared loop, item 3)
     to the main process one time per second, and at the end of `open`, at a failure and at the
     close. At the close, the loop closes the source
     ([ADR-X6JW](../decisions/entries/X6JW-choices-of-the-close-dict-order-lane.md)), then stops the decode stage, then builds the
     close dict ([ADR-0TSX](../decisions/entries/0TSX-decision-of-the-user-on-the-order-of-the-close-dict-q1176.md)).
     `DecodeStage.stop` joins its thread with no time limit: the device is already closed then, so a decode that
     never returns holds the close dict. A second stop of the decode stage does nothing and counts nothing
     ([ADR-X6JW](../decisions/entries/X6JW-choices-of-the-close-dict-order-lane.md)).
     Thus the close dict holds the final `decoded_by_skellycam` of the open. A dict of each second or
     of a failure can be behind it. A close that hangs sends no close dict. It uses its own topic, `TopicTypes.DIAGNOSTICS`, with the message `DiagnosticsMessage`
     (`camera_id`, `diagnostics: dict`), through the same pubsub mechanism as a take error. The main
     process reads it from `CameraGroupIPC.diagnostics_subscription` by `CameraGroup._take_diagnostics`
     in the watch thread (`_watch_workers`). Thus no diagnostics message goes into `finished`
     [ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md). The main process reads this topic also during the close of
     the group, and a camera process waits at most 0.8 s for its close dict to reach the pipe. Then its log lines get the
     rest of the 1.0 s ([W 4.5] item 5) [ADR-M1X6](../decisions/entries/M1X6-log-lines-off-the-camera-loop.md), and it exits anyway. A closed group keeps its last dicts in `CameraGroupManager.diagnostics()`. A failure that
     the main process sets (the stall watch, `_mark_ended`, a disk stall, `_give_up`) also sets
     `fail_code` in the dict that it keeps. "Apply again" clears the counter subset of the status.
   - The pickled message is at most 32 KiB. The largest dict (about 150 keys, 64 `frame_log` rows and
     60 hash keys) is about 14 kB. A dict over the limit is not sent, and the camera process logs it
     one time.
   - The main process keeps only the newest dict of each camera. `CameraGroup.diagnostics(camera_id)
     -> dict` returns it (`{}` before the first message). `CameraGroupManager.diagnostics() -> dict`
     returns `{camera_id: dict}` for each camera of each group. Certify reads these.
   - `CameraStatus.serialize()` (thus `app_state` and `GET /camera/group/state`) adds `"diagnostics"`
     with only the counter subset: `backend`, `frames`, `sequence_gaps`, `sequence_lost`,
     `discontinuity_flags`, `error_flag_frames`, `zero_bytes`, `drops_reported`, `poll_timeouts`,
     `format_changes`, `long_intervals`, `long_intervals_with_seq_gap`, `later_than_arrival`,
     `decoded_by_skellycam`, `encoded_by_skellycam`, `dht_inserted`, `restore_ok`, `restore_failed`
     and `fail_code`. It never holds `frame_log` or a hash key of D-11.
3. The shared loop adds its own keys to the same dict: `decoded_by_skellycam`,
   `encoded_by_skellycam` (D-10), `dht_inserted`, and the frame hashes of D-11 (4.6.2).
4. The exposure rules of [req 1] apply to each source, with the source parts of 4.5 [U].
5. The restore of the controls at the close (4.7) is on by default on each native source and on the
   fake source [U]. The OpenCV source has none: it cannot read the auto flag [ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md).
6. `select_capture_source()` of `camera_worker.py` covers Linux and macOS by 4.9.
7. On Linux and macOS, `detect_available_cameras()` calls the native detection only when the source of the
   machine is native (4.9), and inside certify. When the source is OpenCV (a system that is `off`, or the setting),
   the detection is the OpenCV detection of today, and the product behaves as today in each part [FS8V 1]. This
   differs from Windows [W D11]. Inside certify, the OpenCV block of [cert 10.8] opens the node that the native
   detection names (Linux: `cv2.VideoCapture(<node>, cv2.CAP_V4L2)`); on macOS it takes the index of the device in
   the list of `AVCaptureDevice.devicesWithMediaType_` that OpenCV uses, found by `uniqueID` [A] [NV]. With the
   OpenCV detection, the fields of item 8 that come from the native detection are null.
8. `CameraDeviceInfo` gets `backend` (`v4l2`, `avfoundation`, `media-foundation`), `id_source`,
   `has_serial`, `evidence` (`verified`, `known-bad`, `unknown`) and `checked` (from the record of
   [cert 2.5] for its model on this OS key). `usb_link` comes from [req 3.2, 3.4]. The status gets `system_evidence` [cert 11.3]. The app uses them
   for the prompt to run certify [cert 11.4]. The status also gets `native_capture` (4.9) [J83M 8]
   [YR30 1].
9. The `camera_id` hash stays the function of today; its input changes on Linux and macOS (A-2,
   M-2). Each Linux and macOS camera gets a new ID one time, as on Windows [W D11] [U]: when its system turns on.
   A system that is `off` keeps the `camera_id` of today (item 7).

### 4.3 The V4L2 source (step 7a)

#### 4.3.1 Detection

In a short-lived `spawn` child, each call bounded, as on Windows [W 7.1, A]:

1. Refuse on the x32 ABI (A-23).
2. List `/dev/video*`. For each node: `open(O_RDWR | O_NONBLOCK | O_CLOEXEC)`, `VIDIOC_QUERYCAP`
   (A-1), `close()`. Skip a node with no video capture or no streaming in `device_caps`.
3. Read the sysfs data of A-2, and `usb_link` from the lookup of [req 3.4]. A node that cannot be opened (`EACCES`) is listed from sysfs
   with `modes_read: false` (A-16).
4. Open the capture node again, list the modes (A-4), and close it. Find the metadata node of the camera in sysfs: the node of the same USB
   interface whose `index` is the `index` of the capture node plus 1, with `V4L2_CAP_META_CAPTURE` in `device_caps`
   [4WZX 3]. Detection does not open it for more than `QUERYCAP`.
5. Build `CameraDeviceInfo` with the fields of 4.2 item 8, `name` (the card name of `QUERYCAP`) and
   `path` (`/dev/videoN`, as the OS gives it [W W6]).
6. Refuse two equal `camera_id` values [W D13].
7. **A scan that opens no node** [S48M 1 to 3]. With `modes` False (the check after a failed start), and at the open of a camera
   (4.3.2 step 1), the scan reads sysfs only: each node with an even `index` is a camera (uvcvideo makes the
   capture node first, then its metadata node), with `modes_read: false` and the name of sysfs. A camera of `hold`
   is listed in the same way: neither its capture node nor its metadata node is opened. A node with an even
   `index` that is not a capture node is in this list, and not in the list of a scan that opens the nodes. With
   `known` (the last result), a camera that the scan did not open keeps its row with its modes, when the row has
   the same node path, the same USB vendor and product, and the same USB port folder of sysfs [S48M 2]. Each other
   camera with no modes has `needs_detect` [W 7.6 items 6, 13, 14]. The read of the sysfs data is one bounded call (step 10). The open of a camera also finds a
   capture node with an odd `index` by its `camera_id` (a driver that made no metadata node); the scan with no open
   does not list such a node.
8. **The camera of a hang** [W 7.6 item 16] [S48M 4]. Before each call on a node, the child tells the main process the
   `camera_id` of that node; for a metadata node, the `camera_id` of its capture node. A hang or an end of the child during that call gives a `CaptureFailure` with
   `hung_camera_id`. The manager then holds that camera, and the next detection does not open it.
9. **The hold also follows the USB device** [4T9Q]. The `camera_id` of a camera with a serial text changes when an equal
   camera comes or goes (A-2). So each row has a `usb_unit`: the sysfs folder of the USB device, its `devnum`, the inode number of
   that folder and the `index` of the node. Each plug-in gives a new `devnum`, but the numbers start again when a dock with its
   own controller comes back. The kernel gives each new sysfs folder another inode number, and the number does not change while
   the device stays ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/fs/kernfs/dir.c#L660);
   [NV] with a dock). It is in no answer. A failure of step 8 also has `hung_usb_unit`. For each
   camera that it holds, the manager keeps the last `usb_unit` and puts it into `hold` beside the `camera_id`. The scan opens
   no node of a camera whose `camera_id` or `usb_unit` is in `hold`. When a camera that hung, or that was released [W 7.6 item
   18], is listed with the same `usb_unit` and a new `camera_id`, the new one takes the place of the old one in the set. Thus
   its row has `hung`, and an apply does not open it. The new row has the old ID in `previous_camera_id`, and it keeps that in the
   next detections. The UI then gives the settings of the old ID to the new one, unless the new one has its own. When the
   reason is an identical camera, so that the camera is now known by its port, the row also has `previous_camera_reason`
   `equal-camera`. The camera list then shows one note, a `Callout` that a person can close [U Q101]: "Two identical cameras are
   connected, so SkellyCam now tells them apart by USB port. Calibrate again, and keep each camera in its port." The note is due
   when the UI has no settings under the new ID yet, so it comes one time, also over a restart. During a recording it waits. An entry of the memory of failed cameras ([W 11.3]) moves to the new
   `camera_id` in the same way, and an entry that blocks wins over one that does not. A camera that is listed under another `camera_id` did not leave USB, so it
   gets no mark of a replug ([req 1.8]). A real replug gives another `usb_unit`, and the rules of [W 7.6 item 18] apply.
10. **A stuck USB device costs only its camera** [4T9Q]. A read of `serial`, `manufacturer` or `product` in sysfs waits for the
   lock of the USB device (read in the kernel source). Thus each device has its own thread for these three texts, and all
   threads of one scan have one limit of 2 s. A thread that waits does not stop the child: the wait ends with the process.
   - The kernel reads the texts at the plug-in. So the manager keeps them for each `usb_unit`, and no later scan and no open
     reads them again. A known camera keeps its ID when its device is stuck. `hung_usb_unit` comes with these texts, so a camera
     that hung at its first detection is known too.
   - A camera that is not known, and whose texts do not come in time or cannot be read, is not in the list. No node of it is
     opened. One log line names its node. It gets no ID of a lower level: it would then have other settings. The next detection
     tries again.
   - The texts hold a serial number. They are in no answer, no log and no `repr`.
   - The detection does not read the name of each USB device for `usb_controller`, because that read has the same wait. The USB
     tree of `GET /camera/usb` reads the names in the same way, with one limit of 2 s: a stuck device shows its USB IDs.

#### 4.3.2 Open

Each step is a bounded call (A-13). The 15 s ready limit of [W 9.3] applies.

1. The scan of 4.3.1 step 7 in the camera process (no child, sysfs only), and the match by `camera_id` [W 6.2]. The request
   has the `usb_unit` of the row and the memory of equal cameras (A-2) [4T9Q]. The device with that `usb_unit` has the
   `camera_id` of the request. When it is gone, a text of the memory matches no other device: `not-found`. A later open in
   the same camera process takes only the device that this process opened first.
   No match: `not-found`. Two: `open-failed` [W D13]. The open opens no node of another camera (the one exception is a device with capture nodes at `index` 0
   and 1, see 10.1): a call on such a
   node can wait for the lock of a camera that starts (up to 11 s, A-13), and it would touch a camera that the user
   must replug.
2. `open()` the node (`EACCES`: `no-access`; `ENOENT`, `ENODEV`, `ENXIO`: `not-found`). `VIDIOC_QUERYCAP` (a node
   with no video capture: `not-found`) and the mode list of A-4, on this handle.
3. `VIDIOC_REQBUFS` with `count = 0` (A-14).
4. Choose the mode by [W 7.5]. `S_FMT` with MJPG, then `G_FMT` (A-5).
5. `S_PARM`, then `G_PARM` (A-6).
6. Free USB bandwidth that the camera still keeps from an earlier stream (4.3.10), for at most 1 s.
7. Set up the metadata node (4.3.9): `open()`, `VIDIOC_QUERYCAP` (the node must have `V4L2_CAP_META_CAPTURE`: the
   scan found it by its `index` only), `S_FMT` with `V4L2_BUF_TYPE_META_CAPTURE` and `UVCH`, `REQBUFS` with
   the count of A-11, `QUERYBUF`, `mmap` and `QBUF` of each buffer, `STREAMON`. A camera with no metadata node skips this
   step. A failure of this step closes the metadata node and does not fail the open. One log line tells of it: "Camera <id> does
   not give its own image times. SkellyCam uses the times of the computer. You do not need to do anything. (<reason>)"
   [ADR-V39H](../decisions/entries/V39H-the-start-text-follows-the-code-usb-bandwidth.md).

   7a. Take the RECORD priority (4.13.1 item 2). Then read `G_FMT` and `G_PARM` again: another program can change the mode
   until this step. A changed mode gives `camera-in-use`, stage `set mode`, `busy_call` `g-fmt`, and the reason "another
   program changed the camera mode during the start".
8. `REQBUFS` with the count of A-11, `QUERYBUF` and `mmap` of each buffer, `QBUF` of each.
9. `STREAMON` (A-15). Read `usb_alt` (A-22).
10. Start the capture thread. Wait for the first delivered frame, at most 5 s [W 6.4]: else
    `first-frame-timeout`, then the close with its bounded steps. The capture thread does not deliver the first
    buffer of the start (4.3.3).
11. Read each control (the "before" values of 4.7), before any set.
12. Turn `exposure_dynamic_framerate` off (A-17). A failure of this set is logged and counted; it does not fail the
    open. Return `OpenedMode`.

A failure at steps 2 to 12 runs the close of 4.3.7 for the steps that ran.

#### 4.3.3 The capture thread

One thread for each source, named `v4l2 capture`:

1. `poll` of the video node and the metadata node, with a timeout of 100 ms (A-12). A timeout: check the stop
   flag, poll again. An error of the metadata node alone never fails the camera: after 200 polls with only an
   error of that node, the thread stops its poll of it. It also stops when the open has the time kind `driver`
   (4.3.9). At each wake with a metadata event, the thread reads each metadata buffer that waits, also when the
   video node has no buffer: a metadata buffer that waits makes each `poll` return at once.
2. `VIDIOC_DQBUF` of the video node; `arrival_ns = perf_counter_ns()` first after it returns [W D28]. `EAGAIN`: poll
   again. `ENODEV`: the error marker with `device-removed`. `EIO`, or `POLLERR`: the source checks
   whether `/sys/class/video4linux/videoN` still exists. Gone: `device-removed`. Present: count it;
   three in a row give `stream-error` [A].
3. Copy `bytesused` bytes into one `bytes` object. `QBUF` the buffer at once. `ENODEV` at `QBUF`
   gives `device-removed` [K9].
4. Drop the first buffer after each `STREAMON`: it gets no `source_frame_number`, it does not go to the waiting
   place, and the next buffer starts the sequence check of A-10 [4WZX 2]. [M]: the first frame was corrupt in 16 of
   300 starts of one model, and its time stamps were wrong on each model. A buffer whose `sequence` is lower than
   that of the buffer before is also the first buffer of a start: the driver starts the stream again after a
   suspend, and counts from 0 (read in the kernel source). The thread drops it, the clock model of 4.3.9 starts
   again, and the next buffer starts the sequence check. After each of these two first buffers, the thread also drops
   each buffer until one begins with the start mark: the pieces of the first image can come later [D1VF 1]. The buffer
   with that start mark then starts the sequence check. A dropped buffer counts in `first_frames_dropped` and in
   no other key: it is not in `frame_log`, the percentiles, the rule of A-9 or the clock model.
5. Read each metadata buffer that waits (`VIDIOC_DQBUF` until `EAGAIN`, `QBUF` at once), and give its blocks to the
   time stamps of 4.3.9 by its `sequence`.
6. **One number for each image** [D1VF 1]. `corrupt.py` tells which buffer begins an image. It is pure: it makes no
   driver call and it does not wait. It uses no time, no rate and no size. The start mark is `FF D8` in the first two bytes.
   The end mark is the rule of [ring 5.2] step 2. An image is **open** until a buffer of it has the end mark.
   - A buffer with the start mark is a new image, also when an image is open.
   - A buffer with no start mark while an image is open is a **piece** of that image.
   - A buffer with no start mark while no image is open is an image that lost its start. An empty buffer is one too.
   - A buffer that has only fill bytes (`00` or `FF`) while no image is open is no image. It counts as a piece.

   An image goes on with its first buffer, at once. It gets a `source_frame_number`. A piece gets no number, no frame,
   no gate count and no row. Thus a split image is one image at each rate.
   A **corrupt image** is an image with the error flag, with no bytes, or with a fault of the marks or of the header walk of
   [ring 5.2]. A split image is one corrupt image. The list of the last 10 s has the error flag of
   an image when any buffer of it has the flag. `driver_error` of the frame is only the flag of its first buffer.
   The sequence check of A-10 and the time stamps of 4.3.9 run for each buffer, also for a piece. The `discontinuity`
   of a gap goes to the next frame that the source delivers. A resume (step 4) drops a gap that waits and closes the open
   image.
7. Build `CapturedFrame`: `payload`, `format` `MJPG`, `arrival_ns`, `sample_ns` (4.3.9), `delivered_len = bytesused`,
   `driver_error` (A-8), `source_frame_number`, `discontinuity` (A-10), `corrupt`. A split image has the payload and the
   times of its first buffer.
8. Put the frame into the waiting place. Update the counters of the diagnostics.

The thread does no file I/O, no logging per frame and no decode [W 4.3]. Each pass waits in `poll`.
The source reads the time through a module name `perf_counter_ns`, so that a test can give it a
virtual clock, as `camera_loop.py` does [A].

#### 4.3.4 `read_frame`

`read_frame(timeout_s)` takes from the waiting place, as `MediaFoundationSource` does [W 4.2].

#### 4.3.5 Controls

`set_controls(changes)` is one bounded call: for each change read before, set, then read every control
back [W D20, W 6.8].

| skellycam control | V4L2 | Unit |
|---|---|---|
| `exposure` (a value) | `V4L2_CID_EXPOSURE_AUTO` = 1 and `V4L2_CID_EXPOSURE_ABSOLUTE` = A-18 value, in one `S_EXT_CTRLS`, menu first | log2 s outside, 100 µs inside |
| `exposure` (`auto: true`) | Never sent: the camera's own auto exposure is never set (4.5) [U], except by the restore at the close (4.7) [U] | — |
| `gain` | `V4L2_CID_AUTOGAIN` = 0 when present, then `V4L2_CID_GAIN`, in one `S_EXT_CTRLS`. uvcvideo has no `V4L2_CID_AUTOGAIN` [K26], so this is one control on a UVC camera | raw |
| `focus` | Only when [W 11.5.2] item 4 gives a write (a focus value of the config, since 2026-12-09, [ADR-GXE9](../decisions/entries/GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md)): `V4L2_CID_FOCUS_AUTO` = 0, then `V4L2_CID_FOCUS_ABSOLUTE` in its own `S_EXT_CTRLS` (A-17); `V4L2_CID_FOCUS_AUTO` = 1 only by the restore (4.7) and by the request `focus: "auto"` [W 11.5.4] | raw |
| `white_balance`, `power_line` | read only, from step 5d [J83M 15]; phase 7 does not read them, and their D-4 keys are null until then | raw, menu |

- A control that `QUERY_EXT_CTRL` does not list is absent (`present: false`) [W D43].
- A control with the flag `inactive` or `disabled` at a set gives `control-failed` [A].
- A value outside the range of `QUERY_EXT_CTRL` gives `control-failed`, and the source sends no ioctl for it
  [4WZX 9]. The shared loop clamps a focus or gain value before the set [W 11.5.4], and the map of A-18 clamps an
  exposure value, so this rule guards only against a fault of the caller. The source reads the range at each set,
  before the set and before the restore record gets the ask (4.7). The restore at the close puts a "before" value
  outside the range to the nearest end of the range, with a log line: the camera gave that value itself.
- When the read-back after a set differs from the value that was set, the source reads that control one more time
  after 50 ms, and uses the second value [4WZX 10]. [M]: one model gave the old value just after the set.
- `exposure_dynamic_framerate` is no control of `set_controls`: the open turns it off (4.3.2 step 12).
- [M], facts that the source does not act on: an exposure that is set before the stream is ignored on four models
  and still reads back (the source sets each control after the first frame, A-20); the exposure value is not a true
  time on two models; a listed focus control does nothing on four models (10.2).
- Focus and gain follow the rules of [W 11.5] with no change [AP5N 1 to 17]: the camera's own auto gain off at each
  open, and auto focus off only for a focus value of the config (changed on 2026-12-09, [ADR-GXE9](../decisions/entries/GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md)); one write rule at each open, also at a reopen (a write only when
  the read differs from the wanted state); a value outside the range clamped, with a log line; a reopen keeps focus
  and gain (`close(keep=("focus", "gain"))` and `kept_before`); the restore at the last close in the order focus,
  gain, exposure; no rate check after a live change of focus, and the rate check after a live change of gain. The
  differences on V4L2 [FS8V 11]:
  - The auto flag is its own control. The open sets `V4L2_CID_AUTOGAIN` = 0 with no value. It sets
    `V4L2_CID_FOCUS_AUTO` = 0 only for a focus value of the config, and that value follows ([ADR-GXE9](../decisions/entries/GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md)
    rule 1). Media Foundation must write a value with the manual flag [W 11.5.2 item 4]; V4L2 does not. When a gain
    value is due, it goes in the same `S_EXT_CTRLS` after the auto control. A focus value goes in its own call (A-17).
  - The two calls of a focus set are in one bounded call, with the limit of today. The camera gets the same two USB
    requests as from one call. Only a failure of the value adds one more request.
  - `control_ranges()` gives `minimum`, `maximum`, `step` and `default_value` of `VIDIOC_QUERY_EXT_CTRL`, and auto
    supported when the auto control is listed.
  - `takes_focus_gain` is true.
  - This is [NV]: T-UNX-24 takes the cases, and the certify checks `<label>:auto-off:af`, `<label>:control:focus`
    and `<label>:control:gain` give the result.

#### 4.3.6 Errors

| errno | Call | Code | Stage | Reason |
|---|---|---|---|---|
| `EACCES` | `open` | `no-access` | `open` | "no access to the video device" |
| `ENOENT`, `ENODEV`, `ENXIO` | `open` | `not-found` | `open` | "camera not found" |
| `EBUSY` | `reqbufs`, `s-fmt`, `s-parm`, `streamon` | `camera-in-use` | the stage of the call | "in use by another program" [W D13] |
| `EIO`, `ENOSPC`, `ENOMEM`, `EFBIG` | `streamon` | `usb-bandwidth` | `start stream` | "USB bandwidth refused, or a device error (errno <name>)" |
| `EINVAL` | `s-fmt`, `s-parm` | `no-mode` | `set mode` | "the camera refused <mode>" |
| `EACCES`, `EINVAL`, `ERANGE` | `s-ext-ctrls` | `control-failed` | `set controls` | "<control>: <errno name>" |
| `ENODEV` | `dqbuf`, `qbuf`, `poll`, `streamoff` | `device-removed` | `streaming` | "device removed" |
| `EIO` or `POLLERR`, node gone | `dqbuf`, `poll` | `device-removed` | `streaming` | "device removed" |
| `EIO` three times, node present | `dqbuf` | `stream-error` | `streaming` | "stream error (EIO)" |
| any other | any | `open-failed` or `stream-error` | the stage of the call | "<call>: <errno name>" |
| (hang) | any bounded call | `hung` | the stage of the call | "<call> did not return in <limit> s" |

#### 4.3.7 Close

Each step is bounded; a hung step stops the close and the process ends hard [W 6.6]:

1. Set the stop flag; join the capture thread (at most 1 s). A thread that still runs then is a hang of the close:
   the later steps would use the node under it.
2. The restore of 4.7.
3. `STREAMOFF` of the video node.
4. `munmap` each video buffer; `REQBUFS` with `count = 0`.
5. Read the USB state, and free USB bandwidth that the camera still keeps (4.3.10), with waits of 1.5 s in all. Only when the
   `STREAMON` of this open passed, and not after a removal. 4.3.10 item 2 gives when the close makes no try.
6. `close()` the video node.
7. The metadata node, when it is open: `STREAMOFF`, `munmap` of each buffer, `REQBUFS` with `count = 0`, `close()`.
   A failure of one of these calls is logged; the close goes on. A hung call is a hang of the close.

**The video stops before the metadata node** [A3FW]. uvcvideo 7.0 takes the first metadata buffer under a lock and
[uses it after the lock](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1722-L1737).
A stop of the metadata stream
[does not wait for the video transfers](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_queue.c#L211-L218).
Thus a metadata stop during the video can give back a buffer that the driver still uses. No crash from it was seen here.

**A killed process has the same order** [A3FW]. The kernel releases the node that has the highest file number first:

- The kernel [closes the numbers upward](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/fs/file.c#L484-L501), and the last number of
  a file [queues its release](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/fs/file_table.c#L519-L547).
- The queue [runs the newest release first](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/kernel/task_work.c#L53-L78).

The order of the two `open()` calls thus does not decide it. The safe order rests on two facts:

1. The `mmap` of Python
   [copies the file number](https://github.com/python/cpython/blob/0d4bd512fc429e3d4eacdd113c975e161f21644d/Modules/mmapmodule.c#L1660-L1669),
   unless it gets `trackfd=False`. The Python version is pinned. Thus each buffer map holds one number.
2. The source maps the metadata buffers at step 7 of the open and the video buffers at step 8. Thus the video has the highest
   number while it streams.

T-UNX-183 and T-UNX-184 guard this. A change of one of the two facts must keep the highest number of the video above each
number of the metadata node. The cases with the other order are in 10.1.

A failed call of the close does not replace the `fail_code` and the `fail_stage` of an earlier failure of the open in
the diagnostics; it adds to `failed_calls` [S48M 9]. The one exception is a hang of the close (10.1).

#### 4.3.8 Removal

A removal makes the camera dead at once [W D38] (table 4.3.6). Without an error, the stall rule of
2 s applies [W 9.5]. No unplug test runs [U].

#### 4.3.9 The time stamp of the camera [5F7E 4]

A UVC camera can send its own time stamp (the PTS) and pairs of its clock and the USB frame count (the SCR) in the
header of each packet. uvcvideo gives these headers on the metadata node of the camera, in the format `UVCH`: one
block for each packet whose header has an SCR that changed (read in the kernel source), with the laptop time (`ns`, on `CLOCK_MONOTONIC`) and the USB frame count at which the
driver got the packet [K8]. [M]: eight of nine models sent a PTS in each frame after the first; the frame interval
by the PTS had a jitter under 0.0001 ms on five models, and the arrival time moved in steps of about 4 ms.

1. **The parts** [4WZX 13]. `meta.py` reads the blocks of one metadata buffer: for each block `ns`, the flags, and
   the PTS and the SCR clock value when the header has them. A buffer that ends inside a block gives the blocks
   before it. `clock.py` holds the clock model, and `stamps.py` decides the kind of time and gives the stamp of a
   frame. The three are pure.
2. **The stamp of a frame** [4WZX 4] is the PTS of the last block of the frame that has one. [M]: the first packet
   had the PTS of the frame before on three models. Only a later block shows the PTS of the frame, and a stamp that
   is one frame early is inside the window of item 5. Thus a frame gets a stamp only when its metadata buffer has
   two or more blocks with a PTS and no error flag [S48M 5]. A PTS that equals the last PTS of the frame before is no stamp
   either. A metadata buffer holds 465 blocks; the driver then drops the later blocks and sets the error flag of
   the buffer (each frame of a camera under about 17 fps, and the first buffer of each start). The driver also sets
   that flag when the video buffer of the frame has an error. `meta_flagged` counts both. A camera whose SCR
   changes one time for each frame gives one block for each frame: its open gets the kind `driver`, with the reason
   `pts-one-block` (item 4). The metadata buffer of a frame has the `sequence` of its video
   buffer. [NV]: uvcvideo completes the metadata buffer of a frame before its video buffer (read in the kernel
   source); the key `pts_missing` counts each frame that had no metadata buffer when the source built it.
   The later pieces of an image (4.3.3 step 6) are not in `pts_frames`, `pts_missing` or `pts_out_of_window`, and they do
   not feed the clock model (item 3).
3. **The clock model** [4WZX 5]. The driver gets the packets in groups (one USB transfer). [M]: on one camera a
   group had 32 packets, the groups were 3.9 ms apart, and the `ns` values of the blocks of one group were 2 to 5 µs
   apart, because the driver reads the time for each packet. A group ends at a block whose `ns` is 50 µs or more
   after the block before [S48M 6] (two transfers are 125 µs or more apart). For each frame, the model takes the pair of the
   last block of the first group that has an SCR: its `ns`, and its SCR clock value. That block left the camera
   last before `ns`, so its delay is the least. [M], three runs of 20 s on each of two cameras: the rate of the
   first fit was 14 to 72 ppm from the rate of the last fit with this pair, and 130 to 664 ppm with the first block
   of each frame. The model counts the 32-bit camera clock
   on past its wrap, for each SCR value and for each PTS that it converts. After 5 s with no pair it starts again,
   because the counter can have wrapped unseen. It keeps the pairs of the last 10 s, at
   most 2048. One time each second it fits a line from camera clock to laptop time: the rate by least squares, and
   the offset so that no pair of the window is earlier than the line. A packet cannot arrive before the camera
   sent it, so the earliest pair is the best one. The model is ready when its pairs span 1 s or more and number 30
   or more. The source never uses the clock rate that the camera declares. [M]: one model declared 48 MHz and ran
   at 124.69 MHz.

   **Which pairs it uses** [56DX]. Behind a USB hub, a packet can come with no UVC header. The driver then reads image data as
   the header, so the PTS and the SCR of that block are random. Two rules keep such a pair out of the line:
   - Only the first buffer of an image that is not corrupt (4.3.3 step 6) feeds the model. A later piece does not, and an
     image with the error flag does not. An image with no error flag and a fault of the marks feeds it only while the good
     images of the open are not more than such images: the camera can have its own JPEG form, and else it would have
     no time. The error flag of the metadata buffer does not count here, because a full buffer also has it.
   - When the model has a line, a pair that is more than 2 ms earlier or more than 40 ms later than the line is not used, and it is
     counted (`clock_pairs_rejected`). A wrong pair would move or bend the line for 10 s. After 30 such pairs in a row, early or
     late, the model starts again: the clock of the camera jumped, or the line is wrong. [M]: in 24,323 saved images of six
     cameras that ran alone and together, the first packet was at most 6.7 ms late. The 40 ms also hold the longest USB transfer
     (32 packets of 1 ms at full speed). A machine that stops for a longer time makes only the few pairs late that wait in the
     5 transfers of the driver.
4. **One kind of time for each open** [4WZX 6]. The source decides the kind one time:
   - `camera`: `sample_ns` is the stamp of the frame on the line of item 3, in nanoseconds on the base of
     `arrival_ns`.
   - `driver`: `sample_ns` is the buffer time of A-9, with the 200 ms rule of [W 4.2].

   The kind is `driver` when the camera has no metadata node or its set-up failed; when no frame of the first 30
   delivered frames has a stamp by item 2 and an SCR (`no-pts`; `pts-one-block` when frames had one block with a
   PTS; `meta-flagged` when their buffers had the error flag); when 5 s after the first delivered frame the model
   is not ready (`no-fit`), or it is ready and no frame since the fit had a stamp; and
   when, at the first fit, the PTS has another scale than the SCR. The PTS has the same scale when two things are
   true: the last PTS of a frame and the SCR clock value of that frame are 1 s or less apart by the measured rate,
   as a signed 32-bit difference; and since the first frame that had both, the two advanced by the same count
   within 5 %. The second rule catches a PTS in milliseconds that is near the SCR by chance, at the wrap of the
   counter. [M]: one model sent no PTS, and one
   model counted its PTS in milliseconds and its SCR at 30 MHz. Else the kind is `camera`, from the first frame with a stamp and an SCR after the
   first fit. A frame before the decision has `NO_SAMPLE_NS`. The kind never changes in an open, so one open never mixes the
   two kinds.
5. **A stamp outside the window** [4WZX 7]. In the kind `camera`, a frame with no stamp gets `NO_SAMPLE_NS` and
   counts in `pts_missing`, also a frame after a new start of the model, before its next fit. A frame whose
   converted stamp is later than its arrival, or earlier by more than the window of A-9, gets `NO_SAMPLE_NS` and
   counts in `pts_out_of_window`. The model goes on.
6. **What the stamp is not.** It is not known to be the time of the exposure. [M]: on five models it is within 2.1 ms
   of the first packet of the frame; on two models it is about one frame earlier. The line can step by a part of a
   millisecond at a new fit (10.1).
7. **Diagnostics.** `tstamp_src` is `camera-pts` in the kind `camera`, and `ts_conversion` is `uvc-pts-scr-fit`. The
   Linux keys of 4.6.2 add `meta_node` (the open used the metadata node), `ts_kind` (`camera`, `driver`, null before
   the decision), `ts_kind_reason` (`fit`, `no-meta-node`, `meta-setup-failed`, `no-pts`, `pts-one-block`, `meta-flagged`,
   `no-fit`, `pts-scale`),
   `pts_frames`, `pts_missing`, `pts_out_of_window`, `clock_pairs_rejected`, `meta_flagged`, `camera_clock_hz` (the
   measured rate) and `first_frames_dropped`. In both kinds, the column `raw_ts_ns` of `frame_log`,
   `later_than_arrival`, `sample_time_kept` and the percentiles of D-2 use the buffer time of the driver.

#### 4.3.10 USB bandwidth that a stopped camera keeps [4WZX 11]

[M]: while one USB 3 camera streamed at 200 fps with the largest reservation that USB 3 allows, the controller
refused the change of each USB 2 camera back to its idle alternate setting ("Not enough bandwidth for altsetting
0"). `STREAMOFF` reported no error. The stopped camera kept its reservation in 9 of 9 rounds, and a later start of
it could give corrupt first frames. A start and a stop of the stream made the driver try again.

1. The source reads `bAlternateSetting` of the VideoStreaming interface of the camera (A-22) after `STREAMOFF`, and
   at step 6 of an open. Step 6 is after `REQBUFS(0)`, so the source never makes a try on a camera that another
   program streams. The source makes a try only when the USB device has exactly one VideoStreaming interface: with
   two, the value can be that of another stream, and a try can damage its frames. `usb_alt_left` is then null.
2. When the value is not 0, the source makes a try: `REQBUFS` with the buffer count, `STREAMON`, `STREAMOFF`,
   `REQBUFS` with `count = 0`. At the close the tries are 0.5 s and 1.5 s after `STREAMOFF` [GS8Q 1]; at the open they
   are at once, and 0.5 s and 1 s later. The main process waits 3.0 s for a camera process after the stop, and then
   ends it by force with the code `camera-close-cut`, which keeps the camera closed on the automatic paths
   ([W 11.3]). Thus no try of the close can start 3 s after `STREAMOFF`: a healthy camera would get that code. After the
   last try, the messages and the log lines of the process share one wait of at most 1.0 s ([W 4.5] item 5) [ADR-M1X6](../decisions/entries/M1X6-log-lines-off-the-camera-loop.md). The tries stop when the value is 0. Each call is bounded; a hang there is
   a hang of the close or of the open. A refusal for USB bandwidth at the `STREAMON` of a try (the code
   `usb-bandwidth`, for example `ENOSPC`) does not end the tries. Each other error of a try ends the tries at that
   call. A try can
   free the reservation only after the camera with the large reservation stopped, so few tries do the same as
   many. A try starts the stream of the camera again. Thus the close makes no try on a camera that failed: when
   the loop closes it with no restore (a wedge), when the source has an error (for example `stream-error`), when
   the wait for the first frame of this open did not pass, or when a call of this close failed (for example the
   `STREAMOFF`, or a set of the restore) [S48M 8]. The close still reads the value for `usb_alt_left`. When a call of
   a try gets the code `camera-in-use` (`EBUSY` at `REQBUFS` or `STREAMON`), another program has the node: that try
   ends there, the tries stop, and `usb_alt_left` is null. After a hung call the source sends no call that
   changes the state of the camera, also not from the worker of that call when it returns later [W 6.6]: the
   worker refuses each such call after the end of its limit. That refusal is a hang of the open or of the close,
   also in a step that only logs a failed call (a bandwidth try, the set of 4.3.2 step 12, the metadata node at the
   close).
3. A reservation that stays is logged one time and counted in `usb_alt_left` (the alternate setting that stayed, or
   0). It fails neither the close nor the open.
4. **No order in a group.** All cameras of a group get the stop at the same time, and no camera waits for another. The rule
   "stop the camera with the largest reservation first" is gone [KR28 1]. All cameras also start at the same time. A start order
   by USB reservation is not built (10.2) [KR28 2].

### 4.4 The AVFoundation source (step 7b)

#### 4.4.1 Detection

In a short-lived `spawn` child, each call bounded [A]:

1. Refuse before macOS 12.3 (M-19).
2. Read the permission status (M-14). Detection runs also without permission.
3. The discovery session of M-1. For each device: `uniqueID`, `modelID`, `localizedName`,
   `transportType`, `deviceType`, the formats (M-4).
4. Build `CameraDeviceInfo` with the fields of 4.2 item 8, `path` = `uniqueID` as the OS gives it
   [W W6], `virtual` (M-3), and `usb_link` from the lookup of [req 3.4].
5. Refuse two equal `camera_id` values [W D13].

#### 4.4.2 Open

Each step is bounded:

1. Permission (M-14): not `authorized` gives `no-permission`.
2. Find the device by `camera_id` (detection again).
3. `AVCaptureDeviceInput.deviceInputWithDevice_error_`; an `NSError` gives its code (4.4.8).
4. `AVCaptureVideoDataOutput` with `alwaysDiscardsLateVideoFrames = True`, the delegate on a serial
   dispatch queue, the observers of M-12 (M-7).
5. Choose the mode by [W 7.5] from the `'dmb1'` formats (M-4). Configure in the order of M-6 with the
   `videoSettings` variant of 4.4.3, and `startRunning` under the device lock.
6. Wait for the first frame, at most 5 s [W 6.4]. Check `delivered` (M-5). Read the effect flags
   (M-16) and each control (the "before" values of 4.7).
7. Return `OpenedMode`.

#### 4.4.3 The JPEG variants (M-5)

1. Variant `empty`: `videoSettings = {}` [K15]. The first sample decides `delivered`.
2. When it is decoded: `stopRunning`, set variant `dmb1` (`kCVPixelBufferPixelFormatTypeKey` =
   `'dmb1'` [K18]), take the device lock again, `startRunning`, unlock (M-6). From phase 7 the source holds the lock
   from the first `startRunning` to the close (4.13.2 item 2): it keeps the lock through this restart and does not
   unlock here.
3. When the second variant is decoded too, or the output refuses it: failure `no-native-jpeg`, stage
   `start stream` [A]. The camera fails with its error, and no OpenCV open of it follows (4.9) [YR30 2]. Nothing is
   recorded: the camera gets a new try at each open [YR30 3].

#### 4.4.4 The delegate

`captureOutput:didOutputSampleBuffer:fromConnection:` on the serial queue:

1. `arrival_ns = perf_counter_ns()` first [W D28].
2. Check the dimensions of the format description (M-11).
3. Copy the block buffer into one `bytes` object (`CMBlockBufferCopyDataBytes` [R mac_avf]).
4. `sample_ns` from the PTS (M-9), with the 200 ms rule of [W 4.2].
5. The sequence number and the drop flag (M-10). `driver_error` is `False` [A].
6. Put the frame into the waiting place.

`captureOutput:didDropSampleBuffer:fromConnection:` counts a drop and marks the next frame with
`discontinuity`. The delegate never raises into Objective-C: an exception becomes the error marker
[W 4.3].

#### 4.4.5 `read_frame`

As in 4.3.4.

#### 4.4.6 Controls (M-15)

**The route of each control of a model** [U]. The candidate routes are A1 (`fcnv` on the generic
classes `xpsr`, `gain`, `fcus`), A3 (`fcnd` on the `uc**` classes) and A2 (`fcav`, in its unit) of
4.4.10. For exposure, gain and focus each, the source chooses:

1. With evidence: the local `full` row of the model in the record of checked models [cert 2.5], then
   the shipped row of the model [cert 11.2]. Each row holds, for each control, the result of each route
   that was tried, keyed by its `control_path` value (`cmio-native`, `cmio-absolute`,
   `cmio-native-data`): `works`, `unproven` or `no`. The source uses a route whose result is `works`.
   When several routes work, it uses the one that works on the most models of the shipped file. With
   no `works` route, it uses an `unproven` route by the same rule, and the control is offered in the
   UI. When each route of the control is `no`, the control is absent (the UI hides it) [U] [ADR-FC1C](../decisions/entries/FC1C-choices-of-the-spec-integration.md).
2. With no evidence, inside certify (certify never applies the record to itself [cert 2.5]), or with
   the setting `SKELLYCAM_MACOS_CAPTURE=avfoundation`: the fixed order A1, then A3, then A2, by the
   number of field reports [K29]. The source takes the first route that the listing shows present and
   settable and whose set reads back. The control is then "unproven" (`<c>_route_proven` false)
   [U, A].

**The scale of exposure** [U, A]. The search of [req 1.3] tries the 8 values -12 to -5, and Manual
holds one value. The source maps each value onto the ordered scale of the route:

- A route with a time unit maps exactly: `2^v` s for A2 in seconds; the map of A-18 for a native
  value that the evidence proves to be in UVC units of 100 µs (the 62.5 ms frame-rate proof: native
  625 halves the frame rate) or for A3 on `ucea` (UVC `CT_EXPOSURE_TIME_ABSOLUTE`, 100 µs [K29]). Such
  a route reports `exposure_unit` `100us` (A2 in seconds: `seconds`) [ADR-FC1C](../decisions/entries/FC1C-choices-of-the-spec-integration.md).
- A route in EV: 8 evenly spaced points over the EV range, -12 at the shortest exposure (EV is
  already a log scale).
- Any other route: 8 log-spaced points over the native range, -12 at the low end [NV that the low end
  is the shortest exposure].
- A route in EV or another native value has no time unit (`exposure_unit` `ev`, `native` or
  `native-data`). Manual then shows eight plain steps from darkest to brightest, with no time label,
  for now (item 10 of [ADR-BVK7](../decisions/entries/BVK7-certify-rulings-of-the-user-one-test-one-row.md)). `exposure` holds the step index 0 to 7, and the step k is the k-th point
  of the scale above, -12 + k of the search [req 1.1, 1.3].

**The calls:**

| skellycam control | Path | When absent |
|---|---|---|
| `exposure` (a value) | The chosen route: `fcam` = 0, then `fcnv` (A1), `fcnd` (A3) or `fcna` = 1 and `fcav` (A2); and AVFoundation `exposureMode = locked` when `isExposureModeSupported(.locked)`, so that AVFoundation does not apply its own auto mode again [R macctl §1 item 3] | `no_manual_exposure` [U] |
| `gain` | The chosen route, `fcam` = 0 | absent |
| `focus` | Only when [W 11.5.2] item 4 gives a write (a focus value of the config, since 2026-12-09): the chosen route, `fcam` = 0, and the value; `fcam` = 1 only by the restore (4.7) and by the request `focus: "auto"` [W 11.5.4] | absent |
| `white_balance`, `power_line` | CoreMediaIO read, if published, from step 5d [J83M 15]; phase 7 does not read them | absent |

- The source finds the CoreMediaIO device whose `kCMIODevicePropertyDeviceUID` equals `uniqueID`
  [R macctl §1]. It reads the constants from `pyobjc-framework-CoreMediaIO`, never from FourCCs in
  the code [A].
- After each `startRunning`, also after the variant restart of 4.4.3, the source sets the controls
  again [R macctl §1 item 3] [W D20].
- `fcam` = 1 for exposure is never set, except by the restore at the close (4.7) [U].
- Each set and get records its `OSStatus` (D-4).
- Focus and gain follow [W 11.5] as on Linux (4.3.5) [AP5N 1 to 17]. The differences on macOS
  [FS8V 11]: the auto flag is `fcam` of the chosen route, set to 0 with no value; `control_ranges()` gives the
  range of the route (`fcnr` for A1, `fcar` for A2, `fcdr` for A3) with no `default` (no CoreMediaIO property gives one [NV]) and
  auto supported when `fcam` is settable; a control with no working route is absent (4.4.6), as a control that
  the camera does not have. This is [NV]: T-UNX-48 takes the cases, and the certify checks
  `<label>:auto-off:af`, `<label>:control:focus` and `<label>:control:gain` give the result.

#### 4.4.7 Close (M-17)

1. Remove the observers; set the delegate to nil.
2. The restore of 4.7.
3. `stopRunning` (bounded).
4. Remove the input and the output; release.

#### 4.4.8 Errors

| Event | Code | Stage | Reason |
|---|---|---|---|
| Permission not `authorized` | `no-permission` | `open` | "camera permission is <status>" |
| No device with the `camera_id` | `not-found` | `open` | "camera not found" |
| `AVErrorDeviceInUseByAnotherApplication` | `camera-in-use` | the current stage | "in use by another program" |
| `AVErrorDeviceNotConnected`, `AVCaptureDeviceWasDisconnectedNotification` | `device-removed` | the current stage | "device removed" |
| Format refused, read-back differs | `no-mode` | `set mode` | as on Windows |
| No JPEG after both variants | `no-native-jpeg` | `start stream` | "the camera gives no JPEG through AVFoundation" |
| No first frame in 5 s | `first-frame-timeout` | `first frame` | "no frame in 5 s" |
| A runtime error with another code | `stream-error` | `streaming` | "<AVError name or code>" |
| The format changed while streaming | `format-changed` | `streaming` | "another program changed the camera mode" |
| A control call fails | `control-failed` | `set controls` | "<control>: OSStatus <n>" |
| A hang | `hung` | the stage | "<call> did not return in 5 s" |

#### 4.4.9 Removal

The removal notification makes the camera dead at once [W D38]. Else the stall rule applies.

#### 4.4.10 Approaches for exposure and for the camera's JPEG [U]

The user ruled that, for now, a certify run on macOS tries every approach that might work for
exposure control and for the delivery of the camera's own JPEG; the test is trimmed once a working
one is found [U]. The one exception: the exclusive opens A7 and A8 run only when A5 and A6 both
failed (item 7 of [ADR-BVK7](../decisions/entries/BVK7-certify-rulings-of-the-user-one-test-one-row.md)). The probes run once per camera model (USB vendor id and product id), not per unit,
and the longer macOS full run is accepted until one approach is proven [U]. The product uses only the
approaches that the rulings allow. The names A1 to A10 and B1 to B7 are those of the approaches list
[K29]. The certify spec owns the probe names, their steps, their order, the proof rules and the drop
rules [cert 10.7] [U].

**Proof rules** [cert 10.7]. A control works only when the image changes; a read-back alone
"appears" to work. A JPEG is the camera's own only by the DQT and DHT rules: the DQT of the same model
(VID:PID) from a Media Foundation or V4L2 passthrough run, or no DHT for a model whose reference frames
have none, and a DQT that differs from Apple's encoder (B4). The key of the reference is VID:PID only:
the diagnostics carry no `bcdDevice` [A]. A firmware change can then give a false "appears", never a
false "works".

**Exposure and other controls (Table A of the list):**

| ID | Approach | Product | Certify |
|---|---|---|---|
| A1 | CoreMediaIO feature control, `NativeValue` (`fcnv`) on the generic classes | Candidate route for exposure, gain and focus (4.4.6) [U] | `probe:<model>:a1-cmio-native:<control>`, through the product layer |
| A2 | CoreMediaIO feature control, `AbsoluteValue` (`fcna` = 1, `fcun`, `fcar`, `fcav`), any unit | Candidate route for exposure, gain and focus (4.4.6) [U] | `a2-cmio-absolute:<control>`, through the product layer |
| A3 | CoreMediaIO `NativeData` (`fcnd`, `fcdr`) on the undocumented `uc**` classes | Candidate route for exposure, gain and focus (4.4.6) [U] | `a3-cmio-native-data:<control>`, through the product layer |
| A4 | CoreMediaIO Tune (`fctn` = 1), one shot | No: it runs the camera's own auto [U] | `a4-cmio-tune:exposure`, through the product layer |
| A5 | IOKit interface `ControlRequestTO` on pipe 0, no `USBInterfaceOpen` | No [U: endpoint 0 only as a certify probe] | `a5-ep0-interface:<control>`, certify code, risky phase |
| A6 | IOKit device `DeviceRequestTO`, no `USBDeviceOpen` | No [U] | `a6-ep0-device:<control>`, certify code, risky phase |
| A7 | `USBDeviceOpen` (no seize), request, close within 100 ms | No: an exclusive device open | `a7-device-open:exposure`, certify code, only when A5 and A6 both fail |
| A8 | `IOUSBHostDevice` with no options, `sendDeviceRequest` | No: exclusive ownership | `a8-iousbhost:exposure`, certify code, only when A5 and A6 both fail (as A7) |
| A9 | AVFoundation continuous auto, then locked | No: "Auto by lock" is removed [U] | `a9-avf-lock:exposure`, through the product layer |
| A10 | The iOS-only AVFoundation selectors at run time (`respondsToSelector:`) | No | `a10-avf-custom:exposure`, through the product layer, only with a selector |

**The camera's JPEG (Table B of the list):**

| ID | Approach | Product | Certify |
|---|---|---|---|
| B1 | `AVCaptureVideoDataOutput`, `videoSettings = {}` on a `'dmb1'` format | Yes, the first variant (4.4.3) [U] | `b1-empty`, through the product layer |
| B2 | `videoSettings` with `kCVPixelBufferPixelFormatTypeKey`: variants `dmb1`, `jpeg4cc`, `dmb1_sized`, `chromium` | Variant `dmb1` only, the second try (4.4.3) [U] | `b2-dmb1`, `b2-jpeg4cc`, `b2-dmb1-sized`, `b2-chromium`, through the product layer |
| B3 | `videoSettings = nil` (the decoded control) | No | `b3-nil`, through the product layer |
| B4 | `AVVideoCodecKey` = JPEG at `AVVideoQualityKey` 0.5 and 0.9: Apple's encoder, the re-encode reference | No: a re-encode | `b4-apple-jpeg`, through the product layer |
| B5 | `AVCaptureMovieFileOutput` with output settings `{}` and the file-output delegate | No | `b5-movie-file`, certify code; the `.mov` is a camera recording, deleted at the end and never in the report |
| B6 | CoreMediaIO stream direct (`CMIOStreamCopyBufferQueue`, `CMIODeviceStartStream`) | No | `b6-cmio-stream`, certify code |
| B7 | Decode, then a SkellyCam re-encode | The OpenCV source of a system that is `off` (4.9) [YR30 1] | none: it is the floor, not a passthrough |

**What the product layer exposes for the probes** [A]. `PyObjCLayer` (6.2) takes these parameters;
the source uses only the allowed values, and certify passes the others:

- `configure(..., variant)` with `variant` one of `nil`, `empty`, `dmb1`, `jpeg4cc`, `dmb1_sized`,
  `chromium`, `codec-jpeg-q50`, `codec-jpeg-q90` (B1 to B4). The source passes only `empty` and
  `dmb1`.
- Each sample gives `has_block_buffer`, `has_image_buffer`, the subtype and `cv_pixel_format` (S0 and
  B1 to B4).
- `formats()`, `available_pixel_formats()` and `available_codec_types()` of an output that is not in a
  session (S0).
- `cmio_objects()`: the owned control objects of the device and of each stream, with class and base
  class, and for each property of the list (`fcoo`, `fcam`, `fcna`, `fctn`, `fcnv`, `fcav`, `fcnr`,
  `fcar`, `fcun`, `fcnd`, `fcdr`, and `eroi`, `etgt`, `eint`, `emax` for reading only) whether it
  exists, whether it is settable, and its value (S0).
- `cmio_set(object, form, value)` with `form` one of `native` (A1), `absolute` (A2), `native-data`
  (A3), `tune` (A4) and `mode` (`fcam`), and `cmio_get(object, form)`. The source uses the form of
  the chosen route of each control (4.4.6), and never `tune`.
- `avf_modes()` and `set_avf_mode(control, mode)` for the exposure, focus and white balance modes,
  `isExposureModeSupported` for 0 to 3, and `responds_to(selector)` with a guarded `call_selector`
  (A9, A10). The source uses only `locked` for exposure (4.4.6).
- Each call records its `OSStatus` or `NSError` code and its time (D-5).

**What certify codes itself** [A]: the endpoint-0 requests A5 and A6 (and the `VS_COMMIT` `GET_CUR`
read and the IORegistry descriptor read of S0, which use the same IOKit code), the exclusive opens A7
and A8, the movie file output B5, and the CoreMediaIO direct stream B6. These need no product code
path; the product ships none of them [U].

**Order and drop rules.** The order and the drop rules are those of [cert 10.7]. For the
controls, a route stays in the run while it works on any model; the product prefers the route that
works on the most models of the shipped file (4.4.6) [U]. A probe that proves an approach the product
does not use (for example B5 for the JPEG) needs a ruling of the user before the product uses it [U].

### 4.5 Exposure: the source parts

The camera requests spec owns the exposure rules: the modes, the search (its algorithm, the states
and their order, the field and endpoint names, the time limit of 20 s), the slow-camera texts and the
60 fps rule [req 1.1 to 1.5a, 1.9, 2.4] [U]. This spec does not repeat them. In short: Auto is
SkellyCam's search, and it stays the stored mode; the held value is in `exposure`, beside
`exposure_found_at_fps`; a search runs at each open, at a frame-rate change and on request
(`POST /camera/group/exposure/auto`, or an apply that switches `MANUAL` to `AUTO`); its status is
`exposure_search`; the order of an open in Auto is `starting`, `waiting`, `adjusting`, `checking`,
then `ready` or `too_slow` [req 1.3b]. The apply request answers when the cameras stream, and the
search result arrives through the status [U].

What is specific to V4L2 and AVFoundation:

1. Each source sets each value of the search and each Manual value as a manual value: Linux with the
   menu MANUAL in the same `S_EXT_CTRLS` (4.3.5); macOS on the chosen route of 4.4.6, with its scale.
   No source ever sets the camera's own auto exposure, except the restore at the close, which is the
   one allowed call that may turn it back on (4.7) [U].
2. The search runs on the native sources of Linux and macOS [U]. The refusal of [req 1.5] and the
   text "Exposure is set by the camera on this system" of [req 1.7] apply only to a camera whose
   source is OpenCV, for now (item 9 of [ADR-BVK7](../decisions/entries/BVK7-certify-rulings-of-the-user-one-test-one-row.md)).
3. A camera with no manual exposure is a macOS camera with no working route (4.4.6), or a Linux or macOS camera
   whose evidence gives each exposure route the result `no` (4.4.6, 4.9). No native source runs without its
   exposure control [YR30 6]. Outside certify, such a camera fails at the open with the code `no-manual-exposure`
   (stage `set controls`); no OpenCV open of it follows, and nothing is recorded (4.9). Inside
   certify it opens with no Manual, no Auto and no exposure control, the search never runs for it (no
   `adjusting`), and the warning of the kind `no_manual_exposure` (the snake_case form of [W 11.3]) is in the
   status, so that the report gives its facts; the certify reason code is `no-manual-exposure`. An `unproven` route
   keeps the control [ADR-FC1C](../decisions/entries/FC1C-choices-of-the-spec-integration.md).
4. `adjusting` refuses a changed config, as [req 1.4] says [U].
5. The reason of a camera that fails the start-up rate check is the form of [req 1.5a]
   (`declared 30.00 fps, measured 25.76 fps. Camera is slow. Try adding more light`); the failure
   object may also carry `declared_fps` and `measured_fps` as numbers [A]. A `too_slow` camera has
   `failure: null` [W 8.4]; its row text is the sentence of [req 1.5a].
6. A camera that cannot hold its rate fails, and the other cameras run at the rate ([req 2.4], rule 10 of YR30) [ADR-2GYZ](../decisions/entries/2GYZ-decisions-of-the-user-on-rates-above-30-fps.md).

Changes for Media Foundation: the same rules [U], applied in
[`windows-capture.md`](windows-capture.md); the note of 2026-11-20 at its top names the sections and
tests that change.

### 4.6 Diagnostics

#### 4.6.1 Rules

- `diagnostics()` returns one dict with fixed keys. Each value is an int, a float, a bool, null or a
  string of a fixed vocabulary, with one exception: `frame_log`, a list of at most 64 rows [A].
- Each key, value and code that certify reads has the name of [cert 10.2, 10.3, 15]. Section 4.6.4
  lists what certify must add.
- No value holds a serial number, a device path, a `uniqueID`, a `camera_id`, a camera name, a host
  name or a user name [cert 9.4]. A SHA-256 of frame bytes is allowed: it does not show the image.
- Every source gives every key; a key that a source cannot fill is null.
- The `app_state` message of the websocket carries only the counter subset of 4.2 item 2, not
  `frame_log` and not the hash keys of D-11 (about 6 kB per camera per second) [A, cross-spec review
  §4 Q2]. Certify reads the full dict through `CameraGroupManager.diagnostics()` in its own process
  (4.2 item 2).
- Cost [A]: a few integer operations per frame for the counters; `frame_log` is a ring of 64 rows of
  six integers (under 4 KiB); the 30 hashes cost one SHA-256 per frame for 30 frames after each
  trigger (about 0.2 ms for a 200 kB JPEG at 1 GB/s [NV]); the percentiles use the last 256
  differences and run only when `diagnostics()` is called, one time per second.

#### 4.6.2 Keys

| D | Keys | Linux | macOS | Windows |
|---|---|---|---|---|
| — | `backend` (`v4l2`, `avfoundation`, `media-foundation`, `opencv`) | yes | yes | yes |
| D-1 | `requested_fourcc`, `granted_fourcc`, `requested_w`, `requested_h`, `granted_w`, `granted_h`, `requested_fps_num`, `requested_fps_den`, `granted_fps_num`, `granted_fps_den`, `delivered` (`jpeg`, `decoded`, `none`), `video_settings` (`nil`, `empty`, `dmb1`, null), `bytesused_equals_payload` | `G_FMT`, `G_PARM` | active format, durations | read-back type |
| D-2 | `clock` (`monotonic`, `realtime`, `host`, `device`, `unknown`), `tstamp_src` (`soe`, `eof`, `camera-pts`, `unknown`), `ts_conversion` (`timeval-to-ns`, `uvc-pts-scr-fit`, `host-to-mach-to-ns`, `sync-to-host-to-mach-to-ns`, `100ns-units`), `sample_time_kept`, `sample_minus_arrival_p5_ms`, `sample_minus_arrival_p50_ms`, `sample_minus_arrival_p95_ms`, `later_than_arrival` (count since the open, counted before the 200 ms rule) | yes | yes | yes (`clock` `unknown`) |
| D-2, D-3 | `frame_log`: rows `[source_frame_number, sequence, raw_ts_ns, arrival_ns, bytesused, marks]`, `bytesused` negative when the error flag is set; `marks` (Linux; else null) is 1 for the start mark plus 2 for the end mark; a row for each buffer, and a piece has the number of the image before it (4.3.3 step 6) [D1VF 3]; the intervals and the percentiles use no piece; certify computes `grain_ms` and `jitter_p95_ms` from it | yes | sequence null when absent | sequence null |
| D-3 | `frames`, `sequence_available`, `sequence_gaps`, `sequence_lost`, `discontinuity_flags`, `error_flag_frames`, `zero_bytes` (these two count buffers, also pieces), `corrupt_images`, `corrupt_pieces` (4.3.3 step 6; on Windows the frames that fail [ring 5.2] or have a wrong raw length, and the MJPG frames with no start mark: Windows joins no frames) [D1VF 4], `drops_reported`, `poll_timeouts`, `format_changes`, `long_intervals` (intervals over 1.5 periods of the mode rate since the open), `long_intervals_with_seq_gap` (those with a sequence gap); for the last start-up rate check of the open (not built, [cert 3.5.6]): `rate_window_frames`, `rate_interval_p95_ms`, `rate_interval_max_ms`, `rate_interval_max_end_ns` (`perf_counter_ns`), `rate_long_intervals`, `rate_luma_mean` (the mean grey value of the last frame of the window at 1/8 size) | yes | yes | yes; null: `sequence_gaps`, `sequence_lost`, `long_intervals_with_seq_gap` (no sequence number), `error_flag_frames` (no error flag), `drops_reported` (no drop report; a drop gives `discontinuity_flags`) |
| D-4 | For each control `c` of `exposure`, `gain`, `focus`, `white_balance`, `power_line`: `c_present`, `c_min`, `c_max`, `c_step`, `c_default`, `c_auto_supported`, `c_native_id`, `c_value` (native), `c_auto`, `c_set_rc`, `c_get_rc`, `c_before`, `c_before_auto`; `c_route_proven`; and `exposure_unit` (`log2-s`, `100us`, `seconds`, `ev`, `native`, `native-data`, `none`), `exposure_native_at_m7`, `control_path` (`v4l2`, `cmio-native`, `cmio-absolute`, `cmio-native-data`, `avf-lock`, `ep0`, `iam`, `ks`, `none`), `ae_off_ok`, `af_off_ok`, `ae_back_on_after_s`, `restore_ok`, `restore_failed` (4.7) | yes | yes | yes; `c_min` to `c_auto_supported` from `GetRange` on the IAM route, null on the KS route; null: `c_set_rc`, `c_get_rc`, `c_route_proven`, `exposure_native_at_m7`, `ae_off_ok`, `af_off_ok`, `ae_back_on_after_s` (step 3c and certify) |
| D-5 | `fail_code`, `native_code` (a number), `native_domain` (`errno`, `hresult`, `nserror`, `osstatus`, `ioreturn`), `call` (4.6.3), `fail_stage`, `failed_calls`, `busy_call`; `call_ms` (the time of the call that failed), `ioctl_request` and `ioctl_size` (Linux: the request number and the struct size that the source sent in that call, A-23), `native_selector` (macOS: the CoreMediaIO property code of that call, as a number) [FS8V 4]; not built [cert 3.5.3]: `first_fail_code` (the code of the first failure of the open, kept when a later hang gives `hung`; the source also keeps the native code of the first failure that had one), `exit_code` (the main process fills it when the camera process ended, as it fills `fail_code`; null while the process runs) | yes | yes | yes |
| D-6 | `t_enumerate_ms`, `t_open_ms`, `t_set_mode_ms`, `t_buffers_ms`, `t_stream_on_ms`, `t_first_frame_ms`, `t_controls_ms`, `t_close_ms` | yes | yes | yes |
| D-7 | `id_source` (`serial`, `model`, `id-path`, `unique-id`, `mf-link`), `has_serial` | A-2 | M-2 | `mf-link` |
| D-8 | `access` (`seat-acl`, `video-group`, `root`, `none`); `tcc` (`granted`, `denied`, `restricted`, `not-determined`); `center_stage`, `portrait`, `studio_light`, `reactions`, `edge_light` | `access` | `tcc`, effects | null |
| D-9 | `usb_alt` (`usb_link` is in the detection result, [req 3.2]) | sysfs (A-22) | null | null |
| D-10 | `decoded_by_skellycam`, `encoded_by_skellycam` (the shared loop) | yes | yes | yes |
| D-11 | `sha256_00` to `sha256_29` and `sha256_frame_00` to `sha256_frame_29` (the `source_frame_number` of each hashed frame), `sha256_trigger` (`ready`, `recording`), `dht_inserted`, `dqt_sha256`, `dqt_distinct` (distinct DQT hashes over the 30 frames), `dht_present` (a DHT in the camera's bytes) (the shared loop) | yes | yes | yes |
| Linux | `kernel`, `driver`, `driver_version` (the `version` field of `VIDIOC_QUERYCAP`) [FS8V 4], `nodrop_param`, `clock_param`, `hwtimestamps_param`, `buffers_requested`, `buffers_granted`, `interval_types`, `nodes_seen`, `nodes_skipped_meta`, `modes_listed`, `mjpg_sizes`; the keys of 4.3.9 item 7 (`meta_node`, `ts_kind`, `ts_kind_reason`, `pts_frames`, `pts_missing`, `pts_out_of_window`, `clock_pairs_rejected`, `meta_flagged`, `camera_clock_hz`, `first_frames_dropped`), `usb_alt_left` (4.3.10), `dynamic_framerate_off` (true: the open set it to 0; false: the set failed; null: not listed, or it was 0) and `priority_record` (4.13.1 item 7) | yes | null | null |
| macOS | `macos`, `subtypes`, `notifications_seen`, `sync_clock_is_host`, `modes_listed`, `mjpg_sizes` | null | yes | null |

D-2 on Media Foundation [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md): the source reads only `IMFSample::GetSampleTime` (`sample_ns` = 100 x
its value, [W 4.2]) and no other attribute of the sample. No value that it reads names the base of that
time, so `clock` is `unknown` (the source cannot tell) and `tstamp_src` is `unknown`. Certify then gives
`clock:base` `not-run` with `clock-unknown` [cert 10.2]. The values themselves still go to
`frame_log`, `later_than_arrival` and the percentiles, so `clock:before-arrival` and
`clock:near-arrival` judge them. `long_intervals` counts with the period of the granted mode, set at the
mode set of each open. Whether a sample time is on the QPC clock of `perf_counter_ns` is [NV].

D-11 [A]: the shared loop hashes the bytes that it gives to the ring and the recorder (after a DHT
insertion), for the first 30 frames that it takes after the first move to `ready` of each open and
after each record start. A live change, which ends in `ready` again, does not re-arm the set. Each new
trigger replaces the set; certify reads the ring slots of those frames before the ring laps. Thus certify compares each hash with the ring slot and the
MKV block of the same `source_frame_number`. Warm-up frames are never hashed: they reach neither the
ring nor the recorder [W 9.2].

#### 4.6.3 Failure codes and call names

Codes [U, cert 15]: `not-found`, `no-access`, `no-permission`, `camera-in-use`, `usb-bandwidth`,
`no-mode`, `below-floor`, `open-failed`, `first-frame-timeout`, `no-native-jpeg`, `not-ready`,
`rate-low`, `rate-high`, `control-failed`, `device-removed`, `stalled`, `hung`, `disk-stall`,
`previous-process-alive`, `stream-error`, `format-changed`, `process-ended` (certify added the last
four [cert 18.1]), `start-method-fork` (the start of a camera process refuses the method `fork`, 4.12)
[ADR-HQE5](../decisions/entries/HQE5-choices-of-fix-lane-4.md). On Windows and inside certify, `no-manual-exposure` is not a failure code of `CaptureFailure`: a camera with no
manual exposure opens, with the warning kind `no_manual_exposure` (4.5) [req 1.5], and `no-manual-exposure`
is only a certify reason code [cert 15] [ADR-FC1C](../decisions/entries/FC1C-choices-of-the-spec-integration.md).
On Linux and macOS outside certify, it is a failure code of `CaptureFailure` at the open (4.5 item 3, 4.9) [YR30 6].

The code of each existing failure [ADR-AC5B](../decisions/entries/AC5B-choices-of-the-third-consistency-check.md).
`CaptureFailure(stage, reason, *, hung=False, code=None)` gets the keyword `code`. When a site gives
no code, the default is `open-failed` at the stages before streaming (`open`, `set mode`,
`set controls`, `first frame`, `warm-up`, `rate check`, `detection`, and `start stream`, the Media Foundation
stage between `set mode` and `first frame`) and `stream-error` after (`streaming`, `recording`, `close`). A hung
failure with no code gets `hung`. `failure_codes.py` holds the list and the default. The Media Foundation source
keeps no failure of a control call. After the open, a control call that fails with no hang does not fail the camera (windows-capture.md
11.2). A hung control call fails the camera. A failed set at the open (stage `set controls`) also fails the camera.
For these two, the loop writes its `fail_code` into the dict that the camera process sends. A failed call of the open,
the mode set, the first read, `Flush` or a `Shutdown` call sets `fail_code` in the source. The restore control calls of
the close do not set it [[ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md) item 10].

| Site (the symbol, or file:line on this branch) | Reason text | Code |
|---|---|---|
| `CameraLoop.run` (any other exception of the loop) | `<type>: <text>` | the default |
| `CameraLoop._lost_heartbeat` | `lost the server's heartbeat` | the default |
| `CameraLoop._read` (W 9.5) | `no frame for 2 s` | `stalled` |
| `CameraLoop._start_up`; `modes.py:84`, `:88`, `:95` | `no mode at 30 fps or more` | `below-floor` |
| `modes.py:91` | `no <fourcc> mode at <w>x<h> ...` | `no-mode` |
| `CameraLoop._start_up` (start-up rate check) | the text of [req 1.5a] | `rate-low` below the limit, `rate-high` above it |
| `CameraLoop._check_deadline_of_start` | `not ready in 15 s` | `not-ready` |
| `media_foundation/bounded.py:69`; `media_foundation/source.py:97`, `:107`, `:135` (`hung=True`) | `... did not return in 5 s` and the others | `hung` |
| `media_foundation/errors.py:39` (`check`), `source.py:237`, `:284` (an HRESULT) | `hresult_reason` | `camera-in-use` for `IN_USE`, `device-removed` for `REMOVED`, `usb-bandwidth` for `0x800718CF`; else the default |
| `media_foundation/source.py:52`, `:239`, `:241` | `<type>: <text>`, `E_FAIL`, `end of stream` | `stream-error` |
| `media_foundation/source.py:172`; `media_foundation/detect.py:59` | `camera not found` | `not-found` |
| `media_foundation/source.py:174` | `<n> devices have the camera_id ...` | `open-failed` |
| `media_foundation/source.py:220` | `no frame in 5 s` | `first-frame-timeout` |
| `media_foundation/source.py:222` | the reason of the stored stream error | the code of that error |
| `media_foundation/source.py:315` | `the camera set <got> instead of <chosen>` | `no-mode` |
| `media_foundation/source.py:363`, `:366`; `opencv_source.py:94` | `no <name> control` | `control-failed` |
| `camera_loop.py` (`_reopen`, windows-capture.md 11.5.3 item 6) | `a control call did not end in 6 s; the camera is closed with no restore` | `control-failed` |
| `opencv_source.py:57` | `<type>: <text>` | `open-failed` |
| `media_foundation/detect.py:118`, `:128`, `:132` (detection, not a camera status) | `<type>: <text>`; `... did not answer in 7 s`; `... ended with code <n>` | `open-failed`; `hung`; `process-ended` |

The failure dicts that the main process writes get a code too:

| Main-process site | Stage, reason | Code |
|---|---|---|
| `CameraGroup._give_up` (`camera_group.py:292`) | `open` or `warm-up`, `no answer from the camera process in 30 s` | `open-failed` at `open`; `not-ready` at `warm-up` |
| `CameraGroup._mark_ended` (`camera_group.py:348`) | `open` or `streaming`, `camera process ended (exit code <n>)` | `process-ended` |
| `GroupTake._end_stuck_camera` (`group_take.py`) and the stuck writer of `_collect_results` ([recorder.md](recorder.md) 5.3) | `recording`, `disk stall` | `disk-stall` |
| The stall watch of 4.10 | `streaming`, `no loop pass for 2.5 s` | `stalled` |
| `CameraWorker.start` when the start method is `fork` (4.12) | `open`, the text of 4.12 | `start-method-fork` |

The new sources set their own codes (4.3.6, 4.4.8): `not-found`, `no-access`, `no-permission`,
`camera-in-use`, `no-native-jpeg`, `previous-process-alive`, `format-changed` and the others above.

Call names (`call`, `busy_call`): the values of [cert 10.2] `open`, `s-fmt`, `reqbufs`, `streamon`,
`session-start`, `first-frame`, and these that certify must add: `querycap`, `s-parm`, `qbuf`, `dqbuf`,
`poll`, `streamoff`, `close`, `s-ext-ctrls`, `g-ext-ctrls`, `add-input`, `lock-config`,
`stop-running`, `cmio-set`, `cmio-get`, `activate`, `set-mode`, `read-sample`, `flush`, `shutdown`, and `s-priority` and
`g-fmt` of 4.3.2 step 7a.
Not built [cert 3.5.15 P1]: `reader-release` and `control-release` (the release of the source reader
and of the control interfaces in the close of Media Foundation), and `set-controls` (a control call
that hangs; a control call that returns an error records no call).

#### 4.6.4 What certify must still add or change

[cert 18.1] applied the earlier list of this section. These items remain:

| # | Item | This spec | Change in certify |
|---|---|---|---|
| 1 | macOS control routes | A1, A2, A3 are product candidates in any unit (4.4.6) [U] | `exposure_unit` adds `ev`, `native`, `native-data`; `control_path` splits `cmio` into `cmio-native`, `cmio-absolute`, `cmio-native-data`; the -7 pass rule of `<label>:controls` and the `unit-mapping` failure apply only to a route with a time unit; 10.1 and 10.7 drop the seconds sentence |
| 2 | Drop rules of the control probes | per control, a route stays while it works on any model | 10.7 drop rows per control; 11.2 `approaches` per control (for example `a1-cmio-native:exposure`) |
| 3 | The record of checked models [cert 2.5] | 4.9 reads it | each `full` row holds the result of each turn-on check of 11.3, and for each of exposure, gain and focus the result of each route tried, keyed by `control_path` (`works`, `unproven`, `no`), so that 4.4.6 and 4.9 can read them |
| 4 | Turn-on rule | named checks of a full run [U] | the list of named turn-on checks in 11.3 (4.9 points to it); a failed exposure, gain or focus check does not block |
| 5 | Exposure fields | the names of [req 1.3a, 1.5]: `exposure`, `exposure_found_at_fps`, `exposure_search` | 5.3 reads them, not `exposure_found`; it waits while a camera is `adjusting` or `checking` |
| 6 | Restore keys | `restore_ok`, `restore_failed` in D-4 (4.7) | read them (18.2 item 4) |
| 7 | Long intervals | `long_intervals`, `long_intervals_with_seq_gap` in D-3 | read them (18.2 item 5) |
| 8 | No manual exposure | warning kind `no_manual_exposure`; code `no-manual-exposure` | use the snake_case kind where it reads a warning |
| 9 | USB link values | `"USB 1"`, `"USB 2"`, `"USB 3"`, `"unknown"` [req 3.2] | copy the product value into `usb_link` |
| 10 | JPEG reference key | VID:PID, no `bcdDevice` | 10.7 proof 1 keys by VID:PID |
| 11 | Citation | one repository state | each spec cites sections, not commit ids |

[cert 18.2] items 1 (`system:kernel`), 2 (the probe names of 10.7), 3 (the quick rows: certify owns
the record), 6 (the citation of 0) and 7 (4.4.10 filled) are applied here.

### 4.7 Restore of the controls at the close [U]

- At the first control read of each open, before any set, the source keeps each control value and
  its auto flag (`c_before`, `c_before_auto`).
- At the close, each source sets each changed control back to its "before" value and auto flag and
  reads it back, before `STREAMOFF`, `stopRunning` or the Media Foundation flush (A-20). A failed
  restore is logged and recorded (`restore_ok` false, `restore_failed` the count of controls); the
  close continues [A]. This is on by default on each system [U], for each native source and the fake
  source; the OpenCV source has no restore, because it cannot read the auto flag [ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md).
- The restore is the one allowed call that may turn the camera's own auto exposure back on, when it
  was on before the open: the camera is then closed, so auto exposure is not a mode [U].
- The setting `SKELLYCAM_RESTORE_CONTROLS=0` turns it off, for a debug run only [A].
- One exception on Linux: the close does not set `exposure_dynamic_framerate` back (A-17) [5F7E 6]. It is no
  control of the restore, and the record of 4.7.1 does not hold it.
- On Linux the source keeps the "before" exposure also in the units of the camera, with its menu item. The restore
  writes that value and that item: the log2 value of the record is not exact (a value of 100 would come back as
  78), and SHUTTER_PRIORITY (2) is a manual mode too, which gets its own call (A-17) [S48M 7]. A "before" value from the record of 4.7.1 is in log2
  seconds only: the restore of such a value is not exact.
- A camera that failed, hung or was removed is not opened again to restore it [U]. The restore runs
  only inside the close of an open camera. It is skipped when the failure of the shared loop is a
  wedge: the code `hung`, `stalled` (for example the stall rule of [W 9.5], which sets no error of the
  source) or `device-removed` (the wedge of [cert 10.7] item 5; `WEDGE_CODES` of `failure_codes.py`,
  which also holds `process-ended`, a code that never reaches a close). On Linux and macOS a close after
  `first-frame-timeout` has no "before" value, because the source reads them only after the first frame (4.3.2
  step 11, 4.4.2 step 6), so it writes no control (4.9).
  The loop then calls `close(restore=False)`, so a camera that can be wedged gets no set and no
  read-back [ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md). A restore call that
  hangs ends the close as hung, within the bound of one call [W 6.6].
- Each other failure of the loop gets the restore at its close: for example `rate-low`, `not-ready`,
  `open-failed` and a lost heartbeat of the server ([`recorder.md`](recorder.md) section 9), which is
  not a camera fault (a decision of the user of 2026-11-21) [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md). A source that holds a stream error
  of its own (the Media Foundation source after an error of `OnReadSample`, the fake after its removal)
  restores too, unless the code of that error is a wedge code (for example `device-removed`); a
  `stream-error` or a `usb-bandwidth` error restores.
- **A record belongs to one device** [4T9Q], not to a `camera_id`: on Linux, two equal cameras can have one `camera_id`, one
  after the other. The main process keeps the identity text (4.7.1) of the last start with the record. When the row of the
  last detection has another text at a create, a retry or a select, the record in memory is dropped, and the new start gets the
  key of the file of its own device. Linux has no notice of a replug, so a row can be old. The open therefore compares the
  text of the row with the device that it finds. When they are not equal, that camera process reads and writes no record,
  in memory or on disk, and it still restores what it changes itself. With no row and no earlier start, nothing is compared.
- The "before" values survive the camera process [ADR-NYT6](../decisions/entries/NYT6-choices-of-fix-lane-2.md).
  The source keeps the shared record `controls_before` of `CameraStatus` (a JSON array that the main
  process makes with the status). For each control that this app changed, it holds the name, the
  "before" value and auto flag, and the value and auto flag that this app set last. Before each set,
  the source writes the value that it asks for; after the set, the value that the camera read back.
  A restore with no failure clears the record. A camera process that ends with no restore (a kill, a
  hang, a failed loop) leaves the record. At the first read of a later open, a control of the record
  whose current read still holds the value that this app set last (the same auto flag, and with auto
  off a value not more than one step from that value) takes its "before" value from the record, in
  place of the value that the camera reads then; the record drops each other control. The step is the
  `step` of the range of that control at this open (`c_step`). A control with no range, or with a step
  that is not above 0, needs the same value [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md).
  Reason: a camera can round a value at a new open. A Logitech C930e read back manual exposure -8 in
  the open that set it, and -7 at the next open; a Logitech C922 read back -8 in both. The user decided
  on 2026-11-23 (Q584): "as long as the frame rate still passes, a one step exposure tolerance is fine
  for all cameras". The tolerance changes only which value the close restores [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md). It does not change
  the exposure that the app sets or the rate of the camera while the app has it. No rate check judges
  the restored value. The rate of each open is judged as before: the start-up rate check of [W 10.2]
  for a manual value, the check after the search in `AUTO` [req 1.3b]. T-UNX-91 shows that an open
  that used the record one step away still runs the normal rate check. Thus the "before"
  values stay the values of the
  first open, the close of the next open restores them, and a value that another program set meanwhile
  stays. What is left: another unit of the same model in the same USB port (a camera with no serial
  number has the same `camera_id` there), or a value that another program set to not more than one step
  from the value that this app set last, takes the "before" values of the record. A record that a kill tore during its
  write reads as no record. "Apply again" keeps the record (`reset_for_start`), and
  `CameraGroupManager` keeps it from a group close to the next group, for the life of the app, also
  when the close raises for a process that cannot be killed. A group close does not restore a camera
  whose process ended: the rule above forbids an open only to restore. The camera process finds the
  record through `RESTORE_RECORDS` of `capture/source.py` [ADR-NYT6](../decisions/entries/NYT6-choices-of-fix-lane-2.md).
  The record is also on disk (4.7.1), so that a restart of the app keeps it.
- Step 3c ([W 11.5.3], [ADR-8KWZ](../decisions/entries/8KWZ-choices-of-the-step-3c-focus-and-gain-spec.md),
  proposed): the auto focus off (only for a focus value of the config, since 2026-12-09, [ADR-GXE9](../decisions/entries/GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md)) and the camera's
  own auto gain off at each open are changes under this rule. The
  close restores them as each other change, and the record holds them. Like the camera's own auto exposure, the
  restore is the one call that may turn them on again, with one exception for focus: the request `focus: "auto"`
  ([W 11.5.4], since 2026-12-09). Its set is a change under this rule too: the record holds its ask `[true, v]`, and a
  kill or a hang during it leaves the record for the next open ([W 11.5.3] item 9). When the auto focus was off before the open, the close
  restores the state that the first read found (rule 1 of [ADR-AP5N](../decisions/entries/AP5N-decisions-of-the-user-on-focus-and-gain-of-step-3c-q1244-to-q1260.md)).
- The ask and the read-back (changed on 2026-12-08, step 3c, item 23 of
  [ADR-8KWZ](../decisions/entries/8KWZ-choices-of-the-step-3c-focus-and-gain-spec.md), proposed). This replaces "Before each
  set, the source writes the value that it asks for" above. Before each set, the record holds the ask of each
  control in `ask` (`[auto, value]`). A value of None in the ask is resolved to the value of the read just before
  the set, so the ask never holds null. The "set last" value (`set`) changes only from the read-back after a set,
  and that read-back removes the ask. A read-back removes only the ask of its own set: the ask of an earlier set that
  failed stays until a read-back of its own set. A restore set is an ask too: it does not change `set` before its read-back.
  At the first read of a later open, a control takes its "before" value from the record when its current read
  matches `set` or `ask` by the rule above (the same auto flag; with auto off, not more than one step). Reason: a
  hang or a kill between the ask and the read-back, a failed restore set and a hung restore set each left a "set
  last" value that the camera did not hold, and the next open then dropped the control: auto focus or the camera's
  own auto exposure then stayed off ([W 11.5.3] item 5 gives each path and its test).
- A set of two calls on Linux (A-17). When a focus set turns auto focus off, the camera has a state between the calls: auto
  focus off with the old focus value. The source writes the record before each call:
  1. Before the first call, the ask of the focus is auto off with the value of the read just before the set.
  2. After the first call, the source reads the focus value again. This read is "set last". The ask is then the asked
     value.
  3. Before auto focus goes back after a failed value, the ask is auto on.

  Thus the next open finds its own state after a kill at each of these steps, after a hang of the second call and after a
  failed way back. The restore uses the same steps. The form of the record is the same, and Windows does not have these steps.
- The exposure restore in SHUTTER_PRIORITY also has two calls. A kill between them leaves MANUAL with the value of before.
  The record matches this state. But the record holds no menu item, so the next close leaves the camera in MANUAL, not in
  SHUTTER_PRIORITY. The exposure value is the value of before.
- A reopen keeps focus and gain (step 3c, [W 11.5.3] item 6, rule 14 of
  [ADR-AP5N](../decisions/entries/AP5N-decisions-of-the-user-on-focus-and-gain-of-step-3c-q1244-to-q1260.md)): the close
  of a reopen restores each changed control except focus and gain, and a restore with no failure then keeps their
  part of the record, in place of "A restore with no failure clears the record" above. The new open takes their
  "before" state from the record.

#### 4.7.1 The restore record on disk [U Q608]

The user decided on 2026-11-23 (Q608) that the restore record stays on disk, so that a restore survives
a kill of the whole server [ADR-81RE](../decisions/entries/81RE-decisions-of-the-user-on-the-restore-file-the-take-rate-and-pace-tests.md).
Before, the record was only in the memory of the server: after a kill, a new server read the manual
value of this app as the camera's own value, and three cameras stayed in manual exposure (a real-camera
run of 2026-11-23). The agent chose the details [ADR-HQE5](../decisions/entries/HQE5-choices-of-fix-lane-4.md).

- **Place.** One file for each camera in the folder `camera_restore` of the data folder of the app
  (`get_default_skellycam_base_folder_path()`, the folder of `camera_checks.json`). Never in a
  recording folder. The functions of `skellycam/core/camera/capture/restore_store.py` take the folder
  as an argument. Only the server of the app (`get_or_create_camera_group_manager`) gives the default
  folder. Each other `CameraGroupManager` (certify, the tests) has no folder unless its caller gives
  one; with no folder it reads and writes no file.
- **Identity input.** The input of the key is the stable identity of the camera that the product has:
  the lower-case Media Foundation link on Windows ([W 7.2]: it holds the USB port, or the serial
  number), the AVFoundation unique ID on macOS (it begins with the USB location ID), and on Linux
  the port text of A-2 with the serial text and the model hash of the camera, whatever level its ID has. Thus two cameras that
  a serial or a model tells apart do not get the record of each other when they change sockets. The detection keeps the input in its row
  (`restore_text`), and the store
  uses only that [4T9Q]. The store does not read sysfs through `/dev/video<n>`: after a replug, that number can be another
  camera, and the camera would get the record of the other one. The input is in no answer, no message, no log and no report. A
  `/dev/video<n>` path is never an input. A camera with no stable input (the index alone, the USB IDs with the index, a
  camera that is not on USB, a row of the OpenCV detection on Linux) has no file, and no entry is used for it. Thus on Linux
  the key is the USB port, the serial text and the model hash: a replug into the same port keeps the key, and the file of a
  port that is not used again stays until the salt changes.
- **Key.** The key is the HMAC-SHA-256 (64 hex digits) of the identity input with the salt of the
  folder. The salt is 32 random bytes in the file `.salt` of the folder (hex). Thus the name of a file
  differs on each machine, and a serial number cannot be found from it by a search. The main process
  computes each key and gives it to the camera process; a camera process never reads the salt.
- **The salt.** A salt that is missing (`FileNotFoundError`) or damaged (not 32 bytes of hex) means
  that no entry is used: the main process makes a new salt, and only after the new salt is in place
  it removes each entry file, which no key can match now. A missing salt is created with no replace
  (a hard link of a temporary file, or an exclusive create): when another server made a salt first,
  this server reads that salt back and removes nothing. A damaged salt is replaced (temporary file,
  then `os.replace`). A salt that exists and cannot be read (another `OSError`, for example a sharing
  violation or a folder in its place) means that no entry is used this time, and nothing is removed
  or written.
- **Mode.** On POSIX, `.salt` and each entry file have the mode 0600 (the user only).
- **Name and form.** `<key>.json`, UTF-8 JSON:
  `{"version": 2, "key": "<64 hex>", "vendor_id": <int or null>, "product_id": <int or null>,
  "written_utc": "<ISO 8601>", "record": {"before": ..., "names": [...], "set": ..., "ask": ...}}`. The record is
  the record of 4.7. Version 2 adds `ask` (step 3c, 2026-12-08); a file of version 1 is read as a record with no
  ask. A file of version 1 that holds an ask is damaged.
- **Write (the camera process).** Each write of a record with names also writes the file: the first
  set of a control, each later set and each read-back that changes the record. The camera process
  writes it, in the call that writes `controls_before`. The write goes to a temporary file
  `.<key>.<pid>.tmp` in the same folder, then `os.replace` gives it its name: a reader sees the old
  file or the new file, never a part of one. A failed write is logged one time for each file and kind
  of fault in each process. A write error never fails an open or a set: the camera opens as with no
  file.
- **Removal.** The camera process removes the file when its record becomes empty: a restore with no
  failure, or a first read that drops each control of the record. The main process removes the file
  of each entry that it drops at a read, and each temporary file whose process does not run (a kill
  between the write and the replace).
- **Read (the main process).** At each group creation, the main process reads the file of each camera
  of the request that has no record in memory. It uses the entry only when the camera of the
  detection result with that key has the `vendor_id` and the `product_id` of the entry (detection
  refuses two equal `camera_id` values). Else it drops the entry. A camera that is not in the
  detection result keeps its file. The source then uses the entry under the rule above: a control
  whose current read holds the value that this app set last (within one step) takes its "before"
  value, and the record drops each other control
  [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md).
- **A valid record.** `names` is a list of names of `CONTROL_NAMES` (4.2); `before[name]` is
  `[present, auto, value]` with two booleans and an integer or null; `set[name]` is `[auto, value]`
  with a boolean and an integer or null; `ask[name]` (version 2) is `[auto, value]` with a boolean and an integer.
  Each name has `set[name]`, `ask[name]` or both. A boolean is not an integer here. Each other form is a
  damaged file. At the first read of an open, a "before" value with auto off that is outside the range
  of that control at this open (when the source knows the range) drops that control from the record.
  A fault in the use of the record at the first read drops the whole record; it never fails the open.
- **Two cameras of one model.** The identity input tells them apart: each input above holds the USB
  port. What is left is the case of 4.7: two cameras of one model with no serial
  number that change ports between two servers. A replug resets most cameras to their own values;
  then the value rule drops the entry.
- **A damaged file.** A file that cannot be read, that is not JSON, or that has no valid record of
  version 1 or 2 is dropped: one log line, and the file is removed. A file of a later `version` is left as
  it is and not used (a later version of the app wrote it). A damaged file never fails a group
  creation or an open.
- **Age.** No age limit. The value rule is the guard: an old entry applies only when the camera still
  holds the value that this app set last.
- **Two servers.** One file for each camera, and a camera is open in one server at a time. The atomic
  replace keeps each file whole. The last writer wins.
- **Privacy.** The file holds the key (an HMAC with a salt of this machine), the USB IDs, the time and
  the control values. It holds no path, no link, no user name, no host name, no camera name and no
  serial number, although it is a local file. A tracked file never holds the path of the folder: the
  code finds it with its own function.
- **Tests.** T-UNX-96 to T-UNX-101 (`skellycam/tests/capture/test_restore_store.py`).

### 4.8 Threads

| Thread | Linux | macOS |
|---|---|---|
| Capture | `v4l2 capture` (4.3.3) | the serial dispatch queue (4.4.4) |
| Waiting place, camera loop, control thread | as [W 4.3] [W U16] | as [W 4.3] |
| Bounded-call workers | `capture/bounded.py` | the same |
| Notifications | none | the `NSOperationQueue` of M-7 |
| Log thread | as [W 4.5] | the same |

No thread spins [W 4.3].

### 4.9 Source selection [U]

This section applies rules 4 to 8 of J83M and the rules of
[ADR-YR30](../decisions/entries/YR30-decisions-of-the-user-after-the-design-review-of-the-phase-7-spec-q1293-to-q1304.md).
Native capture turns on for a system, not for a camera model [J83M 6]. This replaces rule 1 of
[ADR-F2KY](../decisions/entries/F2KY-rulings-of-the-user-after-the-third-consistency-check.md). Rules 1 and 2 of
YR30 replace the step back to OpenCV of J83M rule 8. Rule 6 of YR30 replaces the two turn-on steps of J83M rule 12.
[cert 11.3] owns the pass rules of a run: the system checks, the exposure part and the turn-on of a model. Each fact
about Linux and macOS in this section is [NV] until a certify report gives it.

- **The system** is the backend, the ABI and the OS key of [cert 11.2] (Linux: the kernel major and minor version;
  macOS: the major version) [J83M 6]. A new OS version is a new key: the rows of the old key do not apply, and the
  system is unchecked again. No system is on in advance [J83M 4].
- **The rows that count.** The selection reads only judged rows of `camera_checks.json` (`turn_on` `pass` or
  `fail`) of the key. "Newer" compares `turn_on_utc` [cert 2.5]. A row with `turn_on` `not-run` changes no result.
- **A passing model of this machine:** a local model row of the key whose newest judged `turn_on` is `pass`. A model
  whose newest judged `full` row is `fail` counts again only after a newer `full` row with `pass`: a quick pass does
  not bring it back [YR30 8].
- **One source for all cameras [YR30 1, 2].** The source is the same for each camera of the machine: native when
  the state of the system is `on`, OpenCV for each camera when it is `off`. A system whose source is OpenCV uses the
  OpenCV detection and the `camera_id` of today, and behaves as today in each part (4.2 items 7 and 9) [FS8V 1]. A
  group never has two sources. A camera that fails never changes the source of another camera. A new state applies
  from the next group creation; a group that is open keeps its source until it closes.
- **The state of the system.** The pure function `camera_checks.system_state` gives it. Its inputs are the local
  rows, the shipped rows and the setting. The first row of this table that applies decides [FS8V 1]:

  | Reason | When | State | What ends it |
  |---|---|---|---|
  | `certify` | inside certify: always the native source, also with the OpenCV setting [cert 2.1]. Certify reads no row [cert 2.5]. | `on` | the end of the run |
  | `setting` | `SKELLYCAM_LINUX_CAPTURE` (`opencv`, `v4l2`) or `SKELLYCAM_MACOS_CAPTURE` (`opencv`, `avfoundation`) is set, on the model of [W 14.2]; or the UI setting is on (below) [YR30 1]. The environment setting wins. A wrong value gives an error that names the allowed values. | `on` (`v4l2`, `avfoundation`) or `off` | the person removes the setting |
  | `failed-locally` | the newest judged local `pipeline` row has `turn_on` `fail` (a system check of [cert 11.3]; in quick also a check of the quick list that the rule of [cert 3.6.10] gives to the pipeline); or the newest judged local `full` `pipeline` row has `turn_on` `fail` or a `gate` value `fail` (`pipeline:gate`) [YR30 8] | `off` | after a quick run, a later run whose `pipeline` row passes; after a full run, only a full run that passes |
  | `no-model-passed` | the newest judged local `full` run passed its system checks and `pipeline:gate`, but no model of it passed; and no later quick run passed with a model that this full run did not include, on a system with a shipped `verified` row [YR30 1, 8] | `off` | a later full run that passes; or, with a shipped `verified` row, a quick pass of a model that this full run did not include [YR30 1] |
  | `local-full` | the newest judged local `full` run passed [cert 11.3] [J83M 5]. It wins over a shipped `known-bad` row, because YR30 rule 1 speaks of a machine [FS8V 1]. | `on` | a later state of this table |
  | `known-bad` | a shipped `systems` row of the key with `known-bad` [J83M 4] | `off` | a release without that row, or a full pass on this machine |
  | `verified-and-quick` | a shipped `verified` `systems` row of the key, a local quick `pipeline` row with `turn_on` `pass`, and at least one passing model of this machine [J83M 5] [YR30 1] | `on` | a later state of this table |
  | `no-model-passed` | a local quick `pipeline` row with `turn_on` `pass` and no passing model of this machine (for example a quick run with one camera that fails, and no earlier passing camera) [YR30 1]; or a shipped `no-model-passed` row and no local run | `off` | the local case: a model that passes in a later run (a quick run turns the system on only with a shipped `verified` row); the shipped case: a local full pass, or a release that changes the row |
  | `quick-needed` | a shipped `verified` row and no local judged run | `off` | a quick run that passes |
  | `unchecked` | each other case | `off` | a full run that passes |

  A run that turns a system on proves the frames and the controls together [YR30 6]. No row turns on a part of the
  native source. A model with no manual exposure route fails the turn-on by the exposure part of [cert 11.3].
- **The UI setting [YR30 1] [FS8V 1].** The main process keeps "Use OpenCV for all cameras" in `capture_choice.json`
  in the skellycam base folder (`{"format": 1, "opencv_for_all": true}`). The UI sets it through a route of the
  server that lane L8 adds. It survives a restart. A missing file counts as off; a damaged file counts as off, with
  one log line.
- **The handoff of the source [FS8V 1].** The main process chooses the source one time, at the group creation, with
  `system_state`. Each reopen, join and retry of that group uses the same source. The main process gives the source
  to each camera process with the config or the `source_factory` of the worker. On Linux and macOS the given source
  is required: `create_capture_source` builds only that source and never makes a choice of its own. A camera process
  never reads `camera_checks.json`. `select_capture_source()` (`camera_worker.py`) keeps only the environment
  setting. Until lane L9 (4.15) the source of each camera is OpenCV, so no status gives `source` `native`. The one
  exception is the setting of the first build of Linux (the next item).
- **The first build of Linux [5F7E 2, 3] [4WZX 12].** Before lane L9, `select_capture_source()` reads
  `SKELLYCAM_LINUX_CAPTURE` on Linux, in the main process and in each camera process (a `spawn` child gets the
  environment of its parent). `v4l2` gives the V4L2 source and the native detection; `opencv`, or no setting, gives
  OpenCV, as before. A wrong value gives an error that names the allowed values. Nothing else of this section is
  built: no `system_state`, no `capture_choice.json`, no `native_capture` in the status. Thus a person turns the
  V4L2 source on by hand, and no certify run has passed for it. Three facts follow. (1) The two detections give a
  camera two different `camera_id` values (the OpenCV detection has no identity input of A-2), so a change of the
  setting gives each camera a new ID, and a stored config of the other source does not match. The rule "one
  time" of 4.2 item 9 holds from lane L9. (2) A certify run with the setting on runs the V4L2 source; no row of
  such a run turns native capture on, because the certify lanes are not built. (3) `V4L2Source.name`, the status
  `source` and `device.backend` of a take, is `v4l2_native`: a take of the OpenCV source on Linux already has the
  name `v4l2`, from the backend name of OpenCV [4WZX 15].
- **What a camera failure does** on a machine whose source is native, outside certify [YR30 2 to 4, 7, 10]. The camera
  fails with its error. SkellyCam never opens it with OpenCV, and the other cameras go on. No failure of a camera is
  recorded across a replug or a restart [YR30 3]:

  | Failure | Result | Text |
  |---|---|---|
  | A wedge: the camera answers no call and needs a replug, at an open or while it streams; a code of `WEDGE_CODES` of `failure_codes.py` [YR30 3] | as on Windows: the state `dead` [W 8.1] and what it allows [W 8.3], the stall rule [W 9.5], and the hold of a camera whose detection hung until a replug [W 7.6 items 16 to 19]. SkellyCam makes no call to it by itself. After the replug it opens again on native capture. | the replug message of Windows |
  | `first-frame-timeout`: no first frame alone is not a wedge [YR30 3] | `failed` with its error; a new try at the next open | of today |
  | A failed exposure set at the open [YR30 4] | `failed` with `control-failed`, as on Windows | of today |
  | A failed focus or gain set [YR30 4] | the camera goes on; the warning `control_change_failed` | of today |
  | `rate-low` in `MANUAL`, `too_slow` in `AUTO` [YR30 7] | as on Windows | "Camera is slow. Try adding more light" |
  | `rate-high` [YR30 7] | as on Windows | its own text of [req 1.5a] |
  | A 60 fps request that the camera cannot hold [YR30 10] | the camera fails; the other cameras run at 60 fps | "Only 29.7 of 60 fps. Add light or pick a lower fps." |
  | `no-native-jpeg`, `no-manual-exposure` (4.5 item 3) | `failed` with its error; a new try at each open | the text of the table of app texts |
  | Each other failure, for example `usb-bandwidth`, `no-mode`, `open-failed`, `stream-error`, `format-changed`, `not-ready`, `camera-in-use` [YR30 4] | `failed` with the error of today; a new try at each open | of today |

  [req 2.4] builds rule 10 of YR30: no group goes to 30 fps by itself.

  On Linux and macOS the source reads the "before" values only after the first frame (4.3.2 step 11, 4.4.2). Thus a
  close after `first-frame-timeout` has no "before" value and writes no control.
- **A model that failed a certify check:** it is in a local row with `turn_on` `fail`, or on the `failing_models`
  list of a shipped row. It gets its try at each open. The UI shows that it failed the camera check (the reading of
  the supervisor in YR30) [FS8V 1]. A probe of [cert 10.9] that hangs a camera after its model passed the gate is
  only a fact of the report: the model keeps its pass [YR30 5].
- **What the UI gets [FS8V 9].** The status gets `native_capture`: `{"state": "on" | "off", "reason": <reason of
  the table>, "level": "full" | "quick" | null (the level of the run that gave the reason), "source": "native" |
  "opencv", "failed_check_models": [<device>, ...]}`; `null` on Windows. Each camera gets `backend`.
- **The app texts [owner question].** The owner reads each text in this table.

  | When | Text |
  |---|---|
  | reason `setting` | "Native capture is set by a setting. Remove the setting to let SkellyCam choose." |
  | reason `unchecked` | "Native capture is not checked on this system yet. Run the full camera check and send the report?" |
  | reason `quick-needed` | "Native capture is verified for this system. Run the quick camera check to turn it on here?" |
  | reason `failed-locally`, `level` `full` | "Native capture is off on this system: the last full camera check failed. SkellyCam uses OpenCV capture. Send the report. Run the full camera check again after a change (an update or another USB port)." |
  | reason `failed-locally`, `level` `quick` | "Native capture is off on this system: a system check of the last quick camera check failed. SkellyCam uses OpenCV capture. Send the report, and run the camera check again after a change (an update or another USB port)." |
  | reason `known-bad` | "Native capture does not work on this system version. SkellyCam uses OpenCV capture." |
  | reason `no-model-passed`, `level` `full` | "No camera passed the full camera check on this system. SkellyCam uses OpenCV capture. Send the report. A camera that the full check did not test can pass the quick camera check." |
  | reason `no-model-passed`, `level` `quick` or null | "No tested camera passed the camera check on this system. SkellyCam uses OpenCV capture. Send the report, or run the camera check with another camera." |
  | `no-native-jpeg` | "This camera does not send JPEG frames on this system, so native capture cannot use it. Use another camera, or turn on "Use OpenCV for all cameras"." |
  | `no-manual-exposure` | "This camera has no manual exposure control on this system, so native capture cannot use it. Use another camera, or turn on "Use OpenCV for all cameras"." |
  | a camera in `failed_check_models` | "This camera failed the camera check on this system. SkellyCam still tries it." |

- **Controls.** A failed gain or focus check does not block native capture [U]. No native source runs without its
  exposure control [YR30 6]: a model with no working exposure route fails the turn-on [cert 11.3], and outside
  certify its camera fails at the open with `no-manual-exposure` (4.5 item 3). A gain or focus control whose
  routes all have the result `no` is absent in the UI. A control with an `unproven` route is offered [cert 2.5]
  [ADR-FC1C](../decisions/entries/FC1C-choices-of-the-spec-integration.md).
- **The record of checked models.** Certify writes `camera_checks.json`; the main process only reads it. The
  reader and the writer are in `camera_checks.py`. The certify spec owns its file, rows, key and levels [cert 2.5]
  [U]. A missing file, a file that cannot be read and a file that does not parse count as no rows;
  `camera_checks.py` logs that one time.
- Inside certify the source tries each control again [cert 2.5].
- The detection is native only when the source of the machine is native, and inside certify (4.2 item 7).

### 4.10 Main-process stall watch [U]

The signal and the watch [ADR-AC5B](../decisions/entries/AC5B-choices-of-the-third-consistency-check.md):

- The signal: a shared counter `alive_count` (`multiprocessing.Value("q", 0, lock=False)`) in `CameraStatus`.
  The main process creates it with the status. The shared camera loop adds one at the start of each
  loop pass (`CameraLoop._pass`). While frames arrive, a pass takes at most about 50 ms, also when the
  camera is paused (a sleep of 50 ms), waits at the gate (1 ms) or is `waiting`. Thus the counter
  works for each source (OpenCV, the fake source, Media Foundation, V4L2, AVFoundation) with no change
  to a source. The capture thread or the callback of a push source MAY also add one.
- No step of the loop in a watched state runs longer than the trip of the watch (2.5 s, below) outside a pass
  ([ADR-N2VE](../decisions/entries/N2VE-decisions-of-the-user-on-the-ci-triage-and-the-stall-watch-code.md) item 5, Q891):
  - The exposure search [req 1.3] and the check of [W 10.2] run inside the passes.
  - A wait of the loop in the recorder (`CameraTakeWriter.give` with a full queue, `end`, `abandon`)
    adds one to `alive_count` at least each 0.5 s: each blocking attempt of its wait is at most
    0.5 s. The stall rule of [recorder.md](recorder.md) 5.3 owns that wait (`disk-stall`), not this
    watch.
  - A reopen ([W 11.2]) sets `starting` before it stops the control thread, and again after it, before
    it closes the source, so the watch is off during that close.
  - The record start opens the files of the take on the loop thread while the group is paused; the
    loop adds one before and after that open, and the watch is off while `should_pause` is set.
  - The loop sets `closing` at the start of each close (also a close that the group flags start), so
    the watch is off during the close.
- When a driver call or PyObjC holds the GIL of a camera process, the counter stops: that is the
  signal (M-8).
- The watch: `CameraGroup._watch_camera`, in the watch thread (each 0.1 s). It trips when
  `alive_count` did not change for 2.5 s while the camera process is alive, the state is `waiting`,
  `adjusting`, `checking`, `too_slow` or `ready` (also `ready` with a recording), the camera reported
  no failure, and none of `should_pause`, `should_close` and `closing` is set. It is off in `starting`
  (the ready limit of [W 9.3] applies) and during the close (the bounded steps of [W 6.6, 6.9] apply).
  The limit is 2 s, the limit of the in-process rule of [W 9.5] (item 14 of
  [ADR-22EJ](../decisions/entries/22EJ-decisions-of-the-user-for-linux-and-macos-native-capture.md); Q850 of
  [ADR-88HQ](../decisions/entries/88HQ-decisions-of-the-user-on-q842-to-q856.md) replaces the 3 s of ADR-Q2NY
  item 1), plus a head start of 0.5 s for the in-process rule.
- The order of the two rules (Q863 of [ADR-3RJJ](../decisions/entries/3RJJ-decision-of-the-user-on-the-order-of-the-two-stall-rules.md)): when frames stop, the in-process rule decides, not
  the watch. The watch counts from the later of the last loop pass and the last frame arrival. The last loop pass
  is never the earlier one: the loop adds to the counter at the start of each pass, after the arrival and the waits
  of the pass before. The first pass in `waiting` after an open (also the open of a reopen, which runs inside a
  pass) attaches the rings and starts the clock of the in-process rule at that attach (`last_arrival`); the loop
  then adds one more to the counter, before its read, so this path keeps the order too ([ADR-N2VE](../decisions/entries/N2VE-decisions-of-the-user-on-the-ci-triage-and-the-stall-watch-code.md) item 5, Q891).
  Thus the watch counts from the first round (each 0.1 s) that sees the last change of the counter. The in-process rule ends a read 2 s after the later of the last arrival and the last wait of the loop,
  thus at most 2 s after that change. The watch waits 0.5 s more, the head start (Q874 of
  [ADR-EQ3K](../decisions/entries/EQ3K-decisions-of-the-user-on-the-head-start-of-the-stall-watch.md)). In the head start
  the camera process wakes from its read and reports the failure in this order: one write of `failure` into
  `info` (from then on the watch is off), one put on the queue of the setup failures (the main process reads that
  queue only to empty it), then the state `dead` ([ADR-N2VE](../decisions/entries/N2VE-decisions-of-the-user-on-the-ci-triage-and-the-stall-watch-code.md) item 5, Q891). The `info` lock waits no more than one read or one
  write of another holder, because each holder of a live camera holds it only that long. A camera process that
  cannot do this in 0.5 s is a stalled camera for the watch.
- In a take, one pass can hold the first lock wait of a frame decision (1.5 s), the read (one frame period) and
  the first attempt of `give` with a full queue (0.5 s; the next attempts add to the counter): about 2.03 s at
  30 fps with no new count, about 0.47 s before the trip. A first wait of 0.5 s for the lock of a status array on
  top would pass the trip. It is not expected in a live camera process: each camera process gets new arrays, and
  the main process holds such a lock only for one read or one write ([ADR-N2VE](../decisions/entries/N2VE-decisions-of-the-user-on-the-ci-triage-and-the-stall-watch-code.md) item 5, Q891, which corrects item 5 of
  ADR-EQ3K).
- A loop that makes no pass (a hung call, a suspended process) is `stalled` at most 2.6 s after its last pass:
  at most 0.1 s until a round of the watch sees the change, then 2.5 s. Its process ends at most 1 s later (the
  `kill`).
- The two rules give `dead` with the code `stalled`, and neither restores the controls: `stalled` is a wedge
  code (4.7). Only the reason text differs. When the watch trips, it also ends the process: on Windows `terminate` ends it at once, so the
  camera does not finish its take files (the take level completes them, [recorder.md](recorder.md) 7.4) and its
  close diagnostics are lost; on POSIX the SIGTERM handler only sets the stop flag, so the loop can still fail and
  end as usual, and the `kill` after 1 s cuts off only an end that takes longer. The counter has no lock: a process
  stopped inside its add keeps the lock. Each other scalar of `CameraStatus` has no lock too. A process
  that ends while it holds a lock keeps it for ever. Thus, for the lock of each JSON array of
  `CameraStatus`, the first call of a stretch with no lock waits at most 0.5 s and logs one line; the
  next calls try with no wait until the lock comes again. A later call of that stretch that finds the
  camera process ended logs one more line [ADR-NYT6](../decisions/entries/NYT6-choices-of-fix-lane-2.md). A call with no lock goes on with no lock. The
  main process stops the tries for a status only when the camera process of that status has ended.
  "Apply again" always gives the new camera process new arrays. The arrays go by name, not by object.
  Each read tolerates torn JSON: it reads again up to 3 times, then gives the last good value. A
  main-process write of `info` with no lock stays in the main process until a write with the lock. The
  heartbeat value (its one writer: the heartbeat thread), the global kill flag, the shutdown flag of the
  group and the first frame of a take (their writers: the main process only) have no lock either. The
  last frame of a take is read and written with no lock (one aligned 8-byte value), except in three
  places. The read of each frame decision keeps the lock, because the end of a take holds it from its
  read of the gate count to its write: its first wait in a stretch with no lock is at most 1.5 s, and
  the next reads try with no wait until the lock comes again. A frame decision outside a take (the first
  frame of the take is -1) reads no last frame and takes no lock, so a new camera process does not wait
  at its first frame [ADR-NYT6](../decisions/entries/NYT6-choices-of-fix-lane-2.md). After a camera
  process is killed while it holds that lock, each later take of the group ends with the error below
  until the cameras are closed and opened again. The two check-then-set blocks wait at most
  0.5 s for the lock: the end of a take then ends with the `take_error` "no lock of the last frame of the
  take in 0.5 s", and a camera that ends with no take level ends its part of the take alone with the
  error "camera `<id>`: no lock of the last frame of the take in 0.5 s"; a write error that `abandon()`
  gives replaces that text [ADR-NYT6](../decisions/entries/NYT6-choices-of-fix-lane-2.md). A failed read of the app state is
  logged, and the websocket sends the state at the next tick; it sets no kill flag
  [ADR-QJH6](../decisions/entries/QJH6-choices-of-the-fix-lane.md).
- The setting `SKELLYCAM_STALL_WATCH=0` turns the watch off. The group reads it when it is made, and logs
  at its start that the watch is off [ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md).
- When it trips, the main process removes the camera from the gate, marks it `dead` with the failure
  `{stage: "streaming", reason: "no loop pass for 2.5 s", code: "stalled"}` (Q875: the text stays; the stable key
  is the code `stalled`), clears
  `recording_in_progress` and marks the stop as intended (so the end of the process waits for no save of
  a take, and the registry logs no crash), and ends its process (`terminate`, then `kill` after 1 s) [U].
  The `camera_dead` warning of a take gives that reason ([recorder.md](recorder.md) 7.4).
- A pull source whose `read_frame` blocks for more than 2.5 s in a watched state is a stalled camera.
  This is by design: the OpenCV source holds one lock across `grab()`, `retrieve()` and `set_controls`,
  so a read or a control call that blocks longer than the limit ends the camera [ADR-Q2NY](../decisions/entries/Q2NY-choices-of-code-step-2.md).
  When `read_frame` returns, the in-process stall rule of [W 9.5] (`no frame for 2 s`) comes first, by the
  head start above (Q863). The camera is then `dead`, and the watch is off. This watch also catches a
  `read_frame` that never returns (for example an OpenCV `grab()` that blocks), which the in-process
  rule cannot see.

### 4.11 CI

- The shards `capture` and `capture-linux` of `test.yml` (Windows and Linux) and the job `capture-macos` run the new fake-layer tests
  [ADR-JV30](../decisions/entries/JV30-ci-shards-and-no-full-local-run-before-a-push.md) [ADR-KVP0](../decisions/entries/KVP0-a-shard-for-the-longest-v4l2-tests.md).
- The timing tests (T-UNX-18, T-UNX-45, T-UNX-75, T-UNX-79) have the marker `capture_timing`, which the macOS
  job runs in its own step (capture.yml) [A].
- The Linux job of the shard `capture` also runs `capture_linux_runner` tests (6.3). One step runs `sudo modprobe vivid ||
  true`; the `v4l2_vivid` tests skip without a vivid node. Whether a hosted runner can load vivid is
  not known [K23] [NV]; no done item depends on it.
- `capture-macos` also runs `capture_macos_runner` tests; `uv sync` installs PyObjC through its markers.
- The build workflow runs T-UNX-88 on its macOS jobs.
- `test.yml` and the recorder workflow set `SKELLYCAM_NO_SKIP` to `skellycam/tests/take_recorder/test_connection.py`:
  a skipped test of that file fails the run (`skellycam/tests/conftest.py`). The guard reads the run
  reports and the collect reports, so it also catches a skip of the whole module (`pytestmark`,
  `pytest.skip(..., allow_module_level=True)`, `pytest.importorskip`). Before, a module skip of
  that file (the connection tests before the connection commit) made the run green on each system,
  and the first run of these tests on Linux came three days after the code [ADR-HQE5](../decisions/entries/HQE5-choices-of-fix-lane-4.md).
  Since [ADR-JV30](../decisions/entries/JV30-ci-shards-and-no-full-local-run-before-a-push.md), `test.yml` runs the capture and recorder tests on each push to the product branch `dom/native-jpeg`
  [ADR-V7TV](../decisions/entries/V7TV-decisions-of-the-user-on-the-name-of-the-product-branch.md).

### 4.12 The start method of a camera process [A]

- The user decided the route on 2026-11-23 (Q651) [ADR-T34M](../decisions/entries/T34M-decision-of-the-user-on-the-start-method-of-camera-processes.md); the agent chose the details
  [ADR-HQE5](../decisions/entries/HQE5-choices-of-fix-lane-4.md).
- The library does not set the start method: `import skellycam` changes nothing, and a host program can
  call `set_start_method` after the import.
- The program entry point of skellycam (`skellycam/__main__.py`, also the entry of the frozen app and of
  `entry_point`) sets the start method `spawn` as its first action, before any `multiprocessing`
  object exists, on each system. Where `spawn` is the default (Windows, macOS) this changes nothing.
  The test session does the same in the root `conftest.py`, so the tests run as the app runs.
- A host program owns the start method of its process. FreeMoCap on Linux must set `spawn`. The user
  decided this on 2026-12-09 (Q1400 of
  [ADR-2BWG](../decisions/entries/2BWG-decisions-of-the-user-of-2026-12-09-q1382-to-q1403.md)). The change is
  in FreeMoCap ([`open-work.md`](../decisions/open-work.md)).
- The start of a camera process refuses the method `fork`. The user decided the refusal on Linux; the
  agent applies it on each system (with `fork` on macOS a fork of a process with threads is not safe
  either). The camera does not start:
  it becomes `failed` with the code `start-method-fork`, the stage `open` and the reason "the host
  program must call multiprocessing.set_start_method('spawn') before it creates a multiprocessing
  object". The apply request answers at once with that failure, not after the limit of 30 s. Reason:
  with `fork` the known result is a camera process that never answers (below). `spawn` and
  `forkserver` start. The server of `forkserver` is a new interpreter that `multiprocessing` starts by
  exec (at the first start, whenever that comes), not a fork of the main process: it holds no PyAV
  object and no thread of the main process, and each argument goes to its child by pickle, as with
  `spawn` (a check under Linux: 43 threads in the main process after PyAV, 1 in the server, and the
  child ran). The limit: the server imports the main module of the host (`__main__` is loaded first by
  default), so a main module that starts threads at its import gives those threads to the server. The
  default of Python 3.14 on Linux is `forkserver`.
- Not chosen: a `spawn` context object inside skellycam for each object that it shares with a camera
  process. The host makes some of these objects in its own context and gives them to skellycam: the
  kill flag (a `Value` with a lock, through `WorkerRegistry` and `CameraGroupIPC`), the log queue of
  `skellylogs` (`LogsTopic.publication`), and the queues, values, events and pipes of the workers of
  FreeMoCap that start through `ManagedWorker`. A lock of the `fork` context cannot go to a `spawn`
  child (`RuntimeError`), so this needs a change of the API across the two repositories.
- Not chosen: the method `spawn` set at `import skellycam`. A host that made a `multiprocessing` object
  before the import (FreeMoCap makes its log queue first) has `fork` already, and a host can no longer
  set the method after the import.
- Reason (CI run 45214740615, reproduced on Linux): a forked camera process of a main process that
  had decoded a video with PyAV (T-REC-31 before T-REC-44; in the app, the player) freed a PyAV
  `VideoReformatter` right after the fork. `sws_freeContext` waited for the FFmpeg slice threads,
  which the fork does not copy. The camera process never answered, and the group gave it
  `open-failed` after 30 s. A fork of a process with threads can deadlock in this way in each library
  with threads; Python 3.13 warns about it.
- skellycam needs the start method `spawn` or `forkserver` for its camera processes on each system. A
  host that sets `fork` gets `start-method-fork` for each camera.
- What `spawn` asks: each argument of a camera process pickles (Windows asks the same today); each
  shared object comes from the default context, which is then `spawn`; the `parent_process()` guards
  work as on Windows. A camera process opens each shared lock and array by its name while it starts,
  so the main process keeps the arrays of the last two replacements (`CameraStatus.retired`): another
  camera process can still start with an old array. Older ones are freed.
- Cost: on Linux each camera process imports the package again (as on Windows), so its start takes
  longer. The stagger of the starts stays a Windows rule (`_SPAWN_STAGGER_SECONDS`).
- Certify on Linux: before, its session child (a `spawn` child) got the kill flag of the fork
  context, and each run stopped with a `RuntimeError` at its start. With `spawn` as the default it
  runs. Its session object tells a live child by the sentinel of the process, not by `is_alive()`:
  `kill_tree` reaps the child with psutil, and on POSIX `is_alive()` of a child that another call
  reaped stays true, so the run never ended after a cancel.

### 4.13 Exclusive access of a camera (lands with phase 7)

Status: accepted by the user on 2026-11-25, with the choices of the agent (Q813, [ADR-5PAR](../decisions/entries/5PAR-decisions-of-the-user-on-the-control-read-the-holder-and-the-exclusive-access-drafts.md)). It lands with phase 7. The rules
come from the decisions of the user of 2026-11-25
([ADR-AA4X](../decisions/entries/AA4X-decisions-of-the-user-on-exclusive-access-of-a-camera.md)). The details
that the user did not decide are choices of the agent
([ADR-FR2J](../decisions/entries/FR2J-choices-of-the-exclusive-access-and-overlap-specs.md)). Marks:
**[Qn]** is decision Qn of ADR-AA4X; **[X n]** is item n of ADR-FR2J; **[S n]** is a source of the research in
[the evidence of ADR-AA4X](../decisions/evidence/AA4X-exclusive-access-research.md).

The Linux source holds 4.13.1 items 1, 2 and 8. Items 3 and 4 are not built (10.2).

The rule is [W 21.1] and [W 21.2]: skellycam needs exclusive control of each camera (Q771); it holds the strongest
lock of the OS (Q781); only the processes of the same camera group are own processes (Q796); a camera that it
does not hold so is `camera-in-use` and is not used for a take; a loss during a take keeps the take, warns, and
marks the interval and the control changes (Q783) with the take marks of [W 21.7]; the warnings and the line
before a take are those of [W 21.8].

#### 4.13.1 Linux [Q786]

1. **Buffer ownership.** It stays as A-14: the first file handle that allocates buffers owns the stream, and each
   other handle gets `EBUSY` at `REQBUFS`, `CREATE_BUFS`, `STREAMON`, `S_FMT` or `S_PARM` [S9, S10].
2. **The RECORD priority.** At step 7a of 4.3.2, the source calls `VIDIOC_S_PRIORITY` with
   `V4L2_PRIORITY_RECORD` on the video node. "Only one file descriptor can have this priority, it blocks any other fd
   from changing device properties" [S11]. The source holds it until the camera closes, also in the preview (Q58)
   [YJ9T 1].
   - The V4L2 core then returns `EBUSY` to each other handle for `S_CTRL`, `S_EXT_CTRLS`, `S_FMT`, `S_PARM`, `REQBUFS`,
     `STREAMON`, `STREAMOFF` and `S_PRIORITY` [S12]
     ([the check](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/v4l2-core/v4l2-ioctl.c#L3119-L3123)).
   - uvcvideo keeps the priority for each video chain, and the video node and the metadata node of a camera have
     [the same chain](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_driver.c#L2051).
     Thus the call comes after the `STREAMON` of the metadata node, and that node keeps its time stamps. After it, the
     source sends only `QBUF`, `DQBUF` and `poll` to the metadata node, and the core does not check them. The close of
     4.3.7 closes the video node, and thus ends the priority, before the `STREAMOFF` of the metadata node.
   - `EBUSY` means that another handle holds RECORD: code `camera-in-use`, stage `open`, `busy_call` `s-priority`. A hang
     is a hang of the open. Each other error gives one log line, and the open goes on with no lock [YJ9T 3].
   - The source does not take it from a driver other than `uvcvideo`, or on a USB device with more than one VideoStreaming
     interface. There, the lock of one stream would refuse the open of the other stream [YJ9T 2]. One log line gives the
     reason. An `ENODEV` of `S_PRIORITY` (an unplug) fails the open.
   - The log line of an open with no lock is: "Camera <id>: another program can change its settings while SkellyCam uses it. Close
     other camera programs. (<reason>)" [ADR-V39H](../decisions/entries/V39H-the-start-text-follows-the-code-usb-bandwidth.md).
   - The kernel ends the priority at the last release of the file: at the close, at a failed open, and when the camera
     process ends for any reason. After a hang, the lock stays until the camera process ends.
3. **Control events** (not built: the user decided on 2026-12-23 to have no control events, Q52 [YJ9T 6]).
   After `STREAMON`, the source subscribes to `V4L2_EVENT_CTRL` for each control that
   `QUERY_EXT_CTRL` lists, one `VIDIOC_SUBSCRIBE_EVENT` for each control id (Q786) [X 32]. The capture thread also
   waits for `POLLPRI` in its `poll` (4.3.3 step 1) and reads each event with `VIDIOC_DQEVENT`. uvcvideo sends more
   events than the changes of other handles [S14, `uvc_ctrl.c`]: an event that only changes the flags also reaches
   the handle that made the change; a change of a master control (for example `V4L2_CID_EXPOSURE_AUTO`) sends events
   with the flags and the value of its dependent controls (it sets the flag `inactive` of
   `V4L2_CID_EXPOSURE_ABSOLUTE`); and a change that the device makes itself (auto update, an asynchronous status
   event) reaches each subscriber. Thus the source counts an event as a change by another process only when:
   - its `changes` field has `V4L2_EVENT_CTRL_CH_VALUE` (an event with only the flags change is ignored);
   - the control is not in auto (a value event of a control in auto is the camera at work);
   - it is not a dependent control within 1 s of an own set of its master [X 31].

   Such an event gives the warning `control_changed_by_other` and, during a take, a take mark
   `camera_control_changed` at the row of the next frame [W 21.6, 21.7]. Under the RECORD priority each other handle
   gets `EBUSY` at `S_CTRL` and `S_EXT_CTRLS` [S12], so such events are expected to be zero. The ones that remain come
   from the gap of item 5, or from a fact that is not verified [NV]. The source does not set
   `V4L2_EVENT_SUB_FL_ALLOW_FEEDBACK` [S15, NV: the meaning of the flag is cited from memory].
4. **Names** (`v4l2/holders.py`, [ADR-02X7](../decisions/entries/02X7-the-name-of-the-program-that-uses-a-camera-on-the-screen-only.md)). The screen shows the name of the program that uses the camera. The name never goes into
   a log, a recording or a report (Q53).
   - **The way of the name.** After a failure with the code `camera-in-use`, the UI asks `GET /skellycam/camera/holders` one time. The
     answer is `{"programs": {"<camera_id>": "<name>"}}`. The server keeps no name and logs none. The name is not in the failure
     object, a status, a warning, `app_state` or a URL. The reason stays "in use by another program". The UI keeps the name in
     the state of a component, not in its store ([`camera-requests.md`](camera-requests.md) 1.8c item 6). The start text has no name,
     because it goes into the log.
   - **Who can ask.** The CORS rule of the server lets each web page read an answer. Thus this route gives names only to port
     7777 of this computer (the dev server of the UI), and to a request with no `Origin` whose `Host` is this computer. The packaged
     UI is a `file://` page of Electron, and it sends no `Origin` (measured with Electron 45.3.4 on Linux). A page whose host name leads to
     this computer sends no `Origin` too, but it has its own name in `Host`. Each other request gets
     `{"programs": {}}`, also the origin `null`, which a sandboxed web page and a file in a browser have. The answer has
     `Cache-Control: no-store`, so that the browser part of the app writes no file.
   - **When.** The server looks only for a camera whose failure now is an `EBUSY` of 4.3.6, never before an open or in the detection
     (Q768) [X 14]. The `camera-in-use` failure of a camera mode that changed during the start gives no look. A recording gives none.
   - **What it reads.** The node comes from sysfs, with the same memory and pins as the detection (A-2) [4T9Q]. The server reads each link of `/proc/<pid>/fd`. For a link into `/dev/` it
     compares the device number. It does not follow another link: a file of a network folder that does not answer would hold it. It opens no camera node. This works only for the processes of the same user: the entries of other users need a
     `PTRACE_MODE_READ_FSCREDS` check [S13].
   - **Who uses the camera.** A program that holds the node open and has it in `/proc/<pid>/maps`, because a stream maps its
     buffers. A program that only holds the node open gives no name. Two different names give none. `pipewire` and `wireplumber`
     give none: a person does not close them.
   - **The name for a person** (`v4l2/desktop_names.py`, Q97). When exactly one name of the visible desktop entries belongs to the
     program, the screen shows it: "OBS Studio" for `obs`. The program is the name of the system (next item), else the file name of
     `/proc/<pid>/exe`, which finds a helper process. The program of an entry is the file name in `Exec`, after `env` and its
     variables, or `--command` of `flatpak`. The case of the letters must be the same. An entry whose `Exec` has a file as an
     argument (`python3 viewer.py`) does not count, and no entry with `--app-id=` or `--app=`: it is a web page in a browser. An entry is not visible with `NoDisplay`, `Hidden` or a `TryExec` that is not
     there. The folders are `XDG_DATA_HOME` and `XDG_DATA_DIRS`; an entry hides one with its file name in a later folder. The name
     is the plain `Name`, not a translation. A file above 65536 characters is not read. Nothing of an entry runs. With no entry,
     two names or the end of the limit, the name of the system stays as it is.
   - **The name of the system.** `/proc/<pid>/comm`. The kernel cuts it at 15 bytes. Then the name is the file name of `/proc/<pid>/exe`, if that
     starts with `comm`. A process of another SkellyCam is "SkellyCam" (FreeMoCap: "FreeMoCap"). The server compares the whole
     name of the program, the script or the module of the command line, also of its parents while they are Python or SkellyCam. It
     never shows a command line. A process of this server gives no name: "close SkellyCam" does not help inside SkellyCam.
     The server knows itself by its process ID, because a host can have any name.
   - **A camera process whose server ended** (Q99), for example after a crash of the server and a new start. The answer has `null` in
     place of a name, and the screen shows "Still closing from before. Wait a moment, then retry." Such a process maps a frame ring, and
     the name of a ring has the process ID of its server ([`frame-ring.md`](frame-ring.md)). The process closes when no process has
     this ID. The parent process is no sign, because a process with no parent can go to a user service. When the server lives, it is
     another SkellyCam, and it keeps its name. In another space of process IDs (a container) the ID says nothing, so the program keeps
     its name. A process that has no ring yet also keeps its name.
     - "Wait a moment" is true: the process ends by itself. It sees no heartbeat for 10 s ([`recorder.md`](recorder.md) 9). Then it
       finishes its take, which stops after 10 s with no progress of the writer ([`recorder.md`](recorder.md) 5.3). Then it closes the camera with
       bounded calls, and a hang ends the process ([W 6.6]). A long take makes the wait longer.
     - An older process of this server gives no name. A retry ends it first, or fails with `previous-process-alive`.
   - Characters that do not print go out. The name has at most 40 characters.
   - **Limits.** One pass takes at most 1 s for all cameras (`SCAN_LIMIT_S`). The read of the desktop entries is a bounded call of its own
     with 0.5 s (`ENTRIES_LIMIT_S`): after it, the name of the system stays. The look is a bounded call with a limit of 3 s, not in a
     camera process. One look runs at a time, and the next one waits for it at most 1 s. A process that ends in the middle is passed over. After an error or a limit there
     is no name.
5. **The gap** (Q786). The raw extension-unit call `UVCIOC_CTRL_QUERY` gets no priority check [S10], and it gives no
   `V4L2_EVENT_CTRL` event [NV: inferred]. Thus a vendor tool can change an extension-unit control during a take,
   and skellycam does not see it.
6. **Mid-take.** No other handle can start a second stream while the source owns the queue [S9]. Thus on Linux only
   a control change can happen during a take.
7. Diagnostics keys [X 15]: `priority_record` (true when `S_PRIORITY` RECORD succeeded, false when the open goes on with no
   lock or gets `EBUSY`, null before step 7a and on a device with more than one video stream). Not built, with item 3: `ctrl_events_other` (the
   count of control events from other handles). The names of item 4 have no key.
8. **The camera time stamps come first** [37MS 11]. When the source has no RECORD priority and the open goes on, the camera
   is not `camera-in-use`. The app then only warns when another program changes the exposure, the gain or the focus
   [YJ9T 4]. No other control is read, so a change of the white balance, for example, gives no warning.
   - The source gives `priority_record` to the loop ([W 4.1]). The loop warns only when it is false.
   - It is null on a device with more than one video stream, and such a device gives no warning. The streams can share
     their controls, so the loop cannot tell a set of the app for one camera from a change by another program.
   - The loop compares each read of [W 11.4] (one time each second) with the read before it. It compares the auto flag
     always, and the value only when the control is in manual in the two reads. It compares the gain only when the exposure
     is also in manual in the two reads, because the auto exposure of a camera can move the gain.
   - A read that failed is not compared: the read of the value, or the read of an auto control that the camera lists. The
     loop keeps the read before it, and compares the next good read with that.
   - A set of the app removes the last read of its control. A set of the exposure also removes the last read of the gain.
     After it, the loop keeps no gain until a read also has the exposure. Thus an own set gives no warning.
   - The first change of a control gives the warning `control_changed_by_other` ([req 1.5]) and one log line. The later
     changes of that control give nothing more, until the app sets it or the camera opens again. The app does not set the
     value back. There is no take mark (10.2).

#### 4.13.2 macOS [Q787] (this reverses M-11)

M-11 allowed sharing: "the source never fails for sharing alone". Q787 reverses it:

1. **Refuse a camera in use.** Before step 3 of 4.4.2, the source reads `isInUseByAnotherApplication` of the
   device [S17]. True: code `camera-in-use`, stage `open`, reason "in use by another program". macOS does not name
   the other program [S17, S18].
2. **Hold the configuration lock.** The source takes `lockForConfiguration` before `startRunning` (4.4.2 step 5)
   and holds it to the close (Q787) [X 16], also through the variant restart of 4.4.3 item 2. Apple's docs advise to hold it only when needed [S16]. skellycam needs
   settings that do not change. Another process then gets
   `AVErrorDeviceLockedForConfigurationByAnotherProcess` (-11817) [S20]. When the source itself cannot take the
   lock for that reason, the code is `camera-in-use`, stage `open`, `busy_call` `lock-config` [X 33]. The close
   (4.4.7) unlocks after the restore of 4.7.
3. **Watch the flag.** The source observes `isInUseByAnotherApplication` with key-value observing from the first
   frame to the close [S17]. A change to true gives the warning `camera_shared` (with no name) and, during a take,
   starts the take mark `camera_shared` [W 21.5, 21.7] (Q783). A change to false ends the interval. `by=` is
   `another program`.
4. `format-changed` stays: another app can change the active format [NV]. It is a failure, stage `streaming`, as
   in 4.4.8.
5. **Hog mode** (Q787). CoreMediaIO has `kCMIODevicePropertyHogMode`: "the process that currently owns exclusive
   access" [S18]. [NV] whether a UVC camera lets a client set it. The certify probe `probe:<model>:hog-mode`
   ([cert 20.4]) checks it. If the probe passes on the models of the shipped file, phase 7 sets hog mode at the
   open, and an open whose hog mode another process holds is `camera-in-use`. Until then the source does not set
   it.
6. **The gap.** Neither lock covers raw UVC requests on endpoint 0 through IOKit [NV: inferred]. Vendor tools and the
   probes A5 and A6 of [cert 10.7] use them.
7. Diagnostics keys [X 15]: `config_locked` (true while the source holds the lock), `in_use_flag_changes` (a
   count).

#### 4.13.3 What changes in the sections above

- A-14 and 4.3.2: the `S_PRIORITY` call is step 7a; `s-priority` is a new call name of 4.6.3 [X 15].
- M-11 is replaced by 4.13.2. Its certify line becomes `<label>:in-use` with `refused` as the only pass [cert 20.2].
- 4.4.2 step 5 and 4.4.7: the configuration lock is held from the start to the close.
- Table 4.4.8: `AVErrorDeviceLockedForConfigurationByAnotherProcess` at the open gives `camera-in-use`.

### 4.14 Features of the product after draft 2 [J83M 13] [FS8V 13]

Draft 2 came before these features of the product and of the Windows spec. This table gives, for each one, the
rule on Linux and macOS: the same rule, a Linux or macOS form, or later. The Windows text is the rule; this table
gives only the differences.

| Feature | Rule | Linux | macOS |
|---|---|---|---|
| The restore record of version 2 with `ask` ([W 11.5.3] item 5, 4.7, 4.7.1) | shared code: `ControlRestore` and `restore_store.py` | same; the key input is the port text of A-2, the serial text and the model hash (4.7.1) | same; the key input is `uniqueID` (4.7.1) |
| Focus and gain: auto off at the open (focus only for a focus value of the config, ADR-GXE9), restore at the last close, kept across a reopen, one write rule at each open, the clamp, no rate check after a live change of focus ([W 11.5]) | phase 7 | the form of 4.3.5 | the form of 4.4.6 |
| `control_ranges()` and `takes_focus_gain` ([W 11.5.1]) | members that each source states ([W 4.1], [ADR-8ZPD](../decisions/entries/8ZPD-choices-of-the-camera-loop-review-lane.md)) | yes: `takes_focus_gain` true, `control_ranges()` of 4.3.5 | yes: the ranges of 4.4.6 |
| Exclusive access ([W 21], 4.13) | phase 7 | the RECORD priority and the `EBUSY` rules (4.13.1) | the refusal of a camera in use, the configuration lock, the watch of the flag (4.13.2 items 1 to 4); hog mode only after its probe (item 5) |
| A hung camera: the mode read of a detection hangs ([W 7.6] items 16 to 19, `hung_camera_ids`) | shared code of the detection | same rule; the hang is in the detection child (A-13, T-UNX-09). The form of the release: the product does not use the device notifications of Linux (udev) and macOS (`AVCaptureDeviceWasDisconnectedNotification`) yet, so a Detect whose listing no longer has the camera (the sysfs node and its USB device are gone) releases it, as the removal notification does on Windows | the same; the listing is the discovery session (M-1) |
| Device notifications and the automatic rescan ([W 7.6]) | Windows | later: Detect stays the only rescan (Q1059 of [W 7.6]) | later |
| The capture timings ([`capture-timings.md`](capture-timings.md) 5.4) | the steps of the Media Foundation source | same; `camera_sample_copy` is the copy of 4.3.3 step 3 | same; `camera_sample_copy` is the copy of 4.4.4 step 3 |
| The host API: `CameraGroup.ring_snapshot()`, `FrameRingReader.first_group_frame` ([`host-api.md`](host-api.md)) | shared code of the loop, the gate and the ring | same: a source supplies nothing more than `CapturedFrame` | same |
| The Quick Sync check, the YUY2 and NV12 encode ([W 13], [W 22]) | Windows | n/a in phase 7: MJPG only (1.3) | n/a |

The base of this draft (`6d53ec5ff`) does not hold the step-3c backend: `restore_store.py` has `VERSION = 1`, and no
source has `takes_focus_gain` or `control_ranges()`. The spec of step 3c states them. They land with the code lanes
of step 3c, before phase 7 [J83M 1]. The lanes L6 and L7 of 4.15 need them.

### 4.15 Build order and code lanes [J83M 12] [YR30 6] [FS8V 14]

All code of both systems, the frame path and the control path, is written against fakes on Windows before the
first visit [J83M 12] [YR30 6]. The product turns native capture on in one step [YR30 6]. A system uses native
capture only when a full run passed the frames and the controls (4.9, [cert 11.3]). No native source runs without
its exposure control.

The lanes merge in the order below. Nothing turns on in the product between them. The product dispatch to a native
source lands in lane L9, after each other lane: only then does the main process give a native source to the camera
processes of an open (the handoff of 4.9), or `select_capture_source` return it by the setting. Before L9, a native
source runs only in its fake tests and in certify, and each group of the product uses OpenCV (4.9, the handoff).

Before the first visit, the certify lane builds the three sign-off checks of [cert 3.6.4] and tests them on Windows
[J83M 9]. A lane marked "camera safety" keeps the full review process (a design review before the build, the
mutation runs); each other lane has the short process of the lane rules.

| Lane | Files | Fakes | Tests first | Camera safety |
|---|---|---|---|---|
| L0 sign-off checks | `skellycam/core/certify/` (`<label>:cycles`, `group:cycles`, `group:take-30`, `group:contention`, `group:open`) | the fake sources of the certify tests | the T-CERT rows of [cert 3.6.11] for these checks | yes: the cycles open a camera many times |
| L1 shared selection | `camera_checks.py` (`system_state`, the passing models), `capture_choice.json` and its reader, `failure_codes.py` (the code `no-manual-exposure`; `WEDGE_CODES` stays as it is), the status fields, the D-5 keys. `capture/bounded.py` is already in place at the base. | fake rows and files; the fake source, marked native through the `source_factory` of the tests | T-UNX-62, 64, 67, 70, 113, 115, 120, 123, 125 | yes: the source of a group decides each open |
| L2 Linux frame path | `v4l2/abi.py`, `device.py`, `detect.py`, `errors.py`, `source.py`. `V4L2Source` takes the parameters `memory` (`mmap`, the default, or `userptr`) and `buffer_count` (default: the count of A-11). The first build has no such parameter. Only certify sets them, so that the probes of [cert 10.9] run the code path of the product [C 5.6 item 3]. | `FakeV4L2System` | T-UNX-01 to 03 and 30 first; then 04 to 20, 26, 28, 29, 102, 104 | yes |
| L3 macOS frame path | `avfoundation/layer.py`, `detect.py`, `errors.py`, `source.py`; the pins of 7.2 | `FakeAVLayer` | T-UNX-63 first; then 31 to 39, 41 to 46, 50, 52 to 58, 105 to 107 | yes |
| L4 certify | `skellycam/core/certify/`: the native detection on Linux and macOS, `turn_on` and `turn_on_utc` in the record, the turn-on lists of [cert 11.3], phase P, the probes of [cert 10.7] and [cert 10.9], `details.native`, `report_utc` in `tools/camera_evidence.py` | the fake layers of L2 and L3 | T-CERT-224 to 235; the items of [ADR-13BB](../decisions/entries/13BB-decisions-of-the-user-on-the-dark-rule-the-light-data-and-the-phase-7-items.md) rule 3 | yes: the endpoint-0 probes and the alternatives |
| L5 runners and build | the CI markers of 4.11 | none: real runners | T-UNX-80 to 88 | no |
| L6 Linux controls | `v4l2/controls.py`, `exposure_units.py`, the control events | `FakeV4L2System` | T-UNX-21 to 25, 27, 65, 103, 119 | yes |
| L7 macOS controls | `avfoundation/controls.py`, `exposure_units.py` | `FakeAVLayer` | T-UNX-40, 47 to 49, 51, 59, 60, 90, 108, 119 | yes |
| L8 UI texts | `skellycam-ui/`: the texts of 4.9 and the prompts of [cert 11.4], from the status fields of 4.9; the setting "Use OpenCV for all cameras" [YR30 1], with `capture_choice.json` and its route in the server (4.9) | the status fixtures of the UI tests | T-UNX-121 | no |
| L9 dispatch | `camera_group.py` and `camera_manager.py` (the main process gives the source of the open to each worker, with the config or `source_factory`); `camera_worker.py` (`create_capture_source` builds only the given source, which is required on Linux and macOS; `select_capture_source` keeps only the setting); the detection choice of 4.2 item 7 | the fake layers | T-UNX-61, 66, 73, 117, 122, 124 | yes: it turns the native sources on in the product |
| L10 full camera block and system checks | `skellycam/core/certify/`: the checks that the turn-on of [cert 11.3] or the fix from a report needs, and that `catalog.py` marks as not built (the table below) | the fake sources of the certify tests | the T-CERT rows of these checks in [cert 17] | yes: the checks set controls and hold a camera |

The first build of Linux [5F7E 1 to 3] changes this order for Linux only. L2 and L6 are built now, on Linux,
tests first against `FakeV4L2System`, and tried on real cameras. With them comes one part of L9: the setting
`SKELLYCAM_LINUX_CAPTURE` (4.9). Each other lane keeps its place, and no certify row turns the source on before L4
and L10. The parts of L2 and L6 that the first build leaves out are in 10.2. Section 4.15.1 gives the order of the
rest of the Linux work.

Order of the lanes:

- L0 starts first. L1 fixes the shared interfaces (the D-5 keys, the status fields, the record fields).
- After L1, L2 and L3 run in parallel, and L8 can start.
- L10 comes after L0, because both change `skellycam/core/certify/`.
- L4 needs the fakes of L2 and L3 (`FakeV4L2System`, `FakeAVLayer`) and the control code of L6 and L7 (the D-4
  values of T-CERT-227, the exposure part of the turn-on, the control probes of [cert 10.7]). Thus it starts after
  L6 and L7 merged. L0, L10 and L4 change `skellycam/core/certify/`, so L4 starts from the merged L10.
- L6 comes after L2 and L7 after L3, on the same fakes. L6 and L7 also need the step-3c backend (4.14), which is
  not in the base.
- L5 comes after L2 and L3.
- L9 comes last, after each other lane.
- Rule 10 of YR30 is built ([req 2.4]) [ADR-2GYZ](../decisions/entries/2GYZ-decisions-of-the-user-on-rates-above-30-fps.md). It is not a lane of this spec.

The checks that `catalog.py` marks as not built at the base, and their lane. Each check that the turn-on of
[cert 11.3] needs is in a lane before the first visit:

| Check | Why | Lane |
|---|---|---|
| `<label>:cycles`, `group:cycles`, `group:take-30:finished`, `group:take-30:rate`, `group:contention`, `group:open`, `<label>:group-open` | the sign-off checks: `<model>:gate`, `pipeline:gate` and the system checks | L0 |
| `<label>:exposure:<base>`, `<label>:exposure:<base>:readback` | the exposure part of the turn-on | L10 |
| `system:recording-space`, `system:disk`, `group:restore-after-kill` | system checks of the turn-on | L10 |
| `<label>:records:mkv-opens` | the quick list and `pipeline:gate` | L10 |
| `<label>:controls`, `<label>:controls:exposure-scale`, `<label>:control:gain`, `<label>:control:focus`, `<label>:auto-off:ae`, `<label>:auto-off:af`, `<label>:auto-off:ae-stays`, `<label>:settings-stick:each-open` | the `controls` field of the record and the fix of the control path | L10 |
| `<label>:auto-exposure:searched:<base>`, `<label>:auto-exposure:holds-rate:<base>` | the rate rule in `AUTO` [YR30 7] | L10 |
| `<label>:identity:stable`, `<label>:identity:unique`, `<label>:timestamps`, `<label>:in-use` | the fix of `camera_id` (A-2, M-2), of the clock and of exclusive access (4.13) | L10 |
| `<label>:usb3-trial`, `system:usb`, `system:kernel`, `system:video-effects`, `system:camera-access` | facts of Linux and macOS only | L4 |
| `<label>:bursts`, `group:in-step`, `system:memory`, `system:power`, `system:timer`, `group:take-again`, `group:preview-during-take`, `report:rules`, the self-checks of section 7 of certify, `group:take-60:*` | can wait: no turn-on rule needs them, and the gate is at `<base>` only; each one gives `not-run` `not-built` | none |
| `system:camera-apps` | Windows only | none |

All code is complete before the first visit [J83M 12]. The first visit gives the reports; the fixes that they ask
for land before the second visit [J83M 11]. The stage ends with one full run of the test suite on the merged branch
and one push, on the word of the user [J83M 2]. For the Linux branch, 4.15.1 gives the end of the work.

#### 4.15.1 The Linux work before the merge [37MS]

The user decided this order and this gate on 2026-12-23
([ADR-37MS](../decisions/entries/37MS-linux-work-before-the-merge.md)). They replace the order of the lanes of 4.15
for Linux only. The Linux work is on the branch `dom/linux-v4l2-source`.

**The build order** [37MS 2]. Each step is on the branch before the merge:

1. The reserved bandwidth in the "USB connections" pop-up ([req 3.8]). Built on 2026-12-23
   ([ADR-K3Q5](../decisions/entries/K3Q5-choices-of-the-reserved-usb-bandwidth-in-the-usb-connections.md)).
2. Removed: the start order of a group by USB reservation (4.3.10 item 4). The user wanted it only if the hub test shows that the
   order changes how many cameras run. The test shows no such change (10.2) [KR28 2]. The merge gate does not ask for it.
3. The UI texts (lane L8), with the start text for `usb-bandwidth` [KR28 3]. A text that needs a result of a certify run comes with step 5.
   The start texts ([req 1.5]), the texts of the camera row ([req 1.8c] item 6) and two log lines (4.3.2 step 7, 4.13.1 item 2) are
   built on 2026-12-24 (Q86, [ADR-V39H](../decisions/entries/V39H-the-start-text-follows-the-code-usb-bandwidth.md)).
4. The exclusive access (4.13.1). The RECORD priority is built on 2026-12-23 ([ADR-YJ9T](../decisions/entries/YJ9T-the-record-priority-of-the-linux-v4l2-source.md)).
   The names of the programs on the screen (Q53) are built on 2026-12-24 ([ADR-02X7](../decisions/entries/02X7-the-name-of-the-program-that-uses-a-camera-on-the-screen-only.md)). The checks on a real camera (10.3) are not done.
5. The certify work, with the switch that turns Linux capture on after a passed run: the lanes L0, L1, L4 and L10,
   and the rest of L9. The user: "do the certify tests last, once we've figured out what works and what doesn't and
   what we want to actually certify." The user decides at the start of this step what certify checks on Linux
   [37MS 3].

**The camera runs** [37MS 6 to 8]. The reason is the two hard stops of the laptop with no known cause (10.3).

- A run at 30 fps can use any number of cameras.
- A run at 60 fps or more uses one camera at a time. The agent must ask the user before a run of two or more cameras
  at 60 fps or more, for example T-UNX-138 with `largest@60`.
- Only one agent uses the cameras at a time [37MS 12].
- The Razer Kiyo Pro stays closed. It gets one open, as the last camera and alone, at 1280x720 and 30 fps, when the
  user says that they are at the laptop.
- The hub test (T-UNX-142) uses the cameras at USB 2 speed behind one hub, at 1280x720 and 30 fps. The rule named the
  OV9281 and two AR0234 cameras. The user then plugged in another hub, a USB 3 hub, so the test takes the cameras that
  it finds [GS8Q 2]. A camera at USB 3 speed on that hub uses none of its USB 2 bandwidth. The generic camera and the
  Kiyo Pro are not in the test. If all cameras fit, the agent must ask before it tries 60 fps.

**The merge gate** [37MS 1, 4, 5]. The user: "keep everything on the v4l2 branch for now. I want this to be fully
tested and end-to-end reviewed before merging". The branch merges into `dom/native-jpeg-next` only after each item
of this list, and the user then decides:

1. Each step of the build order is on the branch, but for the removed step 2.
2. The tests:
   - macOS is green in CI. Before the merge, a push of `dom/linux-v4l2-source` to the fork is allowed while macOS is red, when Linux
     and Windows are green (Q63) [KR28 8]. This is for that branch only.
   - The full CI set and the local set of `AGENTS.md` are green.
   - The hub test and the one open of the Kiyo Pro are done.
   - A recording of 30 minutes at 1280x720 and 30 fps, with each camera that starts, is done. The agent reads this
     as: without the Kiyo Pro, because that camera gets one open only.
     It ran on 2026-12-24 with seven cameras
     ([the evidence](../decisions/evidence/HW6T-the-night-on-the-real-cameras.md)).
   - A recording at 1280x720 and 30 fps with the processor fully loaded is done (Q62) [HW6T 1]. It ran on the same day with seven
     cameras for 5 minutes.
   - A replug of a camera during the preview and a replug during a recording are done.
   - A certify run on the Windows computer of the user is done, because the recorder change is also for Windows.
   - A real recording opens in the player.
3. The end-to-end review. Separate read-only reviewers read four parts: the capture and the controls; the detection
   and USB; the recording; the UI and the app path. A fix of a serious finding gets a new review.
4. The pin of the format test (T-REC-37) is at a skellyspecs commit that allows the bits `camera_time` and `driver_time`
   ([recorder.md](recorder.md) 7.8, 12.3 and 15.2 item 8). The agent added this item
   on 2026-12-23: it is not a decision of the user [37MS 15]. This item is met: the pin is at commit `08f259e8`, which
   allows the two bits ([ADR-SR04](../decisions/entries/SR04-the-pin-of-skellyspecs-with-the-kind-of-the-sample-time.md)).
5. The user tries the app with real cameras. This is the last step before the question about the merge.

The generic camera is not in the list. The user: "the generic camera never hits 30 fps, it's a known issue. It's
always ~25fps." The app refuses it, as on Windows.

## 5. Parity with the Windows spec

States: **same**; **differs** (how); **n/a** (why); **unknown** (certify must show it).

### 5.1 Decisions and answers of the Windows spec

| IDs | Linux | macOS |
|---|---|---|
| D1 (pure Python, no compiled extension, no Rust) | same: standard library | same: PyObjC |
| D2, D19 (3a, 3b, 3c; YUY2 and NV12) | differs: MJPG only in 7a | differs: MJPG only in 7b |
| D3, D47, D48 | same: section 6 | same |
| D4, U8 (no H.264) | same | same |
| D5 (phase order) | differs: phase 7 moves before phase 0 [U] | the same |
| D6 | same: `V4L2Source` | same: `AVFoundationSource` |
| D7 (comtypes) | n/a: no dependency | differs: PyObjC (7.2) [U] |
| D8, U1, T-CAP-43, T-CAP-76, T-CAP-88, T-CAP-179 | differs: `SKELLYCAM_LINUX_CAPTURE`; OpenCV until a certify report of the system passes [cert 11.3], and while native capture does not work there at all (4.9) [J83M 4 to 8] [YR30 1, 2] | differs: `SKELLYCAM_MACOS_CAPTURE`; the same |
| D9 | n/a | n/a |
| D10, U12, U16 | same: A-13 | same if M-8 holds |
| D11, D12, D13, W6 | same: A-1, A-2, A-14 | same: M-1, M-2; in use differs (M-11) |
| D14, U11 | same | same |
| D15, D16, D17, D18, U7, U10, U15 | same | same |
| D20, D21, D22, D23, D24 | same | same |
| D25 (slow text) | differs: the texts of [req 1.5a] on each source [U] | the same |
| D26, D27 | same | same |
| D28 | same; `sample_ns` from 4.3.9 (the stamp of the camera, or the buffer time of A-9) | same; `sample_ns` from M-9 (unknown until certified) |
| D29, D35 (exposure modes, unit) | differs: [req 1] on each source [U]; unit map A-18 | differs: [req 1]; the chosen CoreMediaIO route and its scale (4.4.6) [U] |
| D30, D31, D32, D33, D36 | same; `adjusting` added [req 1.3b] | same |
| D37 | differs: never fires for exposure (no camera auto) | the same |
| D34 | differs: also from `sequence` gaps (A-10) | differs: from drops and sequence numbers (M-10) |
| D38, D39, U6 | same (4.3.8) | same (4.4.9) |
| D40, U9 | differs: adds `code` [U] | the same |
| D41 | same | same |
| D42, T-CAP-50 | n/a [W 16.7 (g)] | n/a |
| D43, D44 | same: 4.3.5 | differs: through CoreMediaIO only; else absent |
| D45 | differs: the USB link is in this step [U] | the same |
| D46, W2, U23 | same while OpenCV is the fallback | same |
| D49 | differs: certify checks (6.7) | the same |
| U2, U13, U14, U17 | same | same |
| U3 | differs: certify `group:take-30` | the same |
| U4, U5 | n/a | n/a |
| U18 | differs: the package runs on Linux only; its tests run on each OS [Q 1] | the same |
| U19 to U22, W1, W3 to W5, W7, W8 | same | same |

### 5.2 Rules of the body of the Windows spec

| Rule | Linux | macOS |
|---|---|---|
| 4.2 `CapturedFrame`; `NO_SAMPLE_NS` rule | same | same |
| 4.3 threads, waiting place, error marker | same | same |
| 6.1 process set-up | n/a | differs: `PyObjCLayer` loads the frameworks and sets the CMIO run loop |
| 6.2 enumerate at each open, match by `camera_id` | same | same |
| 6.3 read-back of the mode | same (A-5, A-6) | same (M-6) |
| 6.4 first frame in 5 s | same | same |
| 6.5 callback steps | same as 4.3.3 | same as 4.4.4 |
| 6.6 bounded calls, hard end | differs: 11 s for probe-and-commit ioctls (A-13) | same if M-8 holds |
| 6.7 in use, removed, stall | differs: table 4.3.6 | differs: table 4.4.8 |
| 6.8 controls in one bounded call | same | same |
| 6.9 close order | differs: 4.3.7 | differs: 4.4.7 |
| 7.1 detection child | same | same |
| 7.2 `camera_id` hash | same function, new input (A-2) | same function, new input (M-2) |
| 9.5 stall watch | same | same |
| 11.1 search | differs: replaced by [req 1.3] | the same, on the chosen route |
| 12 stage names | same; adds codes | same |
| 13 uncompressed modes | n/a in this step | n/a in this step |
| 14.1 forced auto exposure on Linux | differs: ends for the native source [U] | n/a |
| 15 CI | same jobs, more tests | same |

### 5.3 Tests of the Windows spec

| T-CAP IDs | Linux | macOS |
|---|---|---|
| 01 to 17, 19 to 21, 25 to 33, 35 to 40, 44, 61 to 67, 70 to 75, 80 to 87, 89 to 91, 99 to 103, 105 to 113 (fake source and OpenCV fake) | same: they run in CI today [W 16.7] | same |
| 18, 34, 41, 42, 104 (exposure and slow text) | differs: changed by [req 1]; the camera requests spec owns the list of edits, applied in [W 16.2] | the same |
| 22 (HRESULT map) | differs: T-UNX-12 | differs: T-UNX-32 |
| 23 (duplicates refused) | differs: T-UNX-08 | differs: T-UNX-42 |
| 24, 106 (`camera_id` input) | differs: T-UNX-07 | differs: T-UNX-41 |
| 43, 76, 179 (Windows setting) | differs: T-UNX-61 | differs: T-UNX-61 |
| 45 (pin of comtypes) | differs: T-UNX-63 | differs: T-UNX-63 |
| 46 (module on the runner) | differs: T-UNX-80, T-UNX-81 | differs: T-UNX-84 to T-UNX-87 |
| 47 (no compiled extension) | same | same |
| 48 (detection hang) | differs: T-UNX-09 | differs: T-UNX-43 |
| 49 (idle CPU, local) | differs: T-UNX-79 on the runners (not calibrated) | the same |
| 51 | differs: certify `detect` while a session streams: unknown | the same |
| 52 | differs: certify `<label>:opens`, `<label>:native-jpeg:*` | differs: the same (M-5): unknown |
| 53, 94 | differs: certify `<label>:rate` | the same |
| 54, 93 | differs: certify `<label>:rate:<mode>` | the same |
| 55, 96 | differs: certify light rule [cert 4.6] | the same |
| 56 | differs: certify `<label>:in-use` | the same (M-11) |
| 57, 97 | differs: certify `<label>:exposure:<base>` | differs: the same, if M-15 holds |
| 58, 95 | n/a: no hot-unplug test [U] | n/a |
| 59 | differs: certify `<label>:clock:*` | the same |
| 60, 98 | differs: certify `group:take-30` | the same |
| 68, 69 | n/a in this step | n/a in this step |
| 77 | n/a: no camera auto mode (4.5) | n/a |
| 78 | differs: certify `<label>:control:*` | differs: the same, CoreMediaIO |
| 79 | differs: certify `<label>:detect`, `<label>:modes:granted:*` | the same |
| 88 | n/a | n/a |
| 92 to 98 | retired: OpenCV needs no test [U] (item 10 of ADR-22EJ) | retired |

## 6. Test list

### 6.1 Kinds and markers

- **fake**: a test with `FakeV4L2System`, `FakeAVLayer` or the fake source. It runs on Windows, Linux
  and macOS, and in the three CI jobs [U].
- **windows**: a Windows-only test of `media_foundation/` [W U18], for what this spec adds there.
- **linux-runner**: real Linux kernel, no camera. Marker `capture_linux_runner`.
- **macos-runner**: real macOS and PyObjC, no camera. Marker `capture_macos_runner`.
- **vivid**: needs a vivid node. Marker `v4l2_vivid`.
- **build**: the build workflow on the frozen app.
- **ui**: a unit test of `skellycam-ui/` (`tests/unit/`).
- **certify**: a check of a certify run on a real system [cert 10.2]. These are the hardware tests of
  the Linux and macOS sources [U], and T-CAP-92 to T-CAP-98 are retired [U]. Section 6.7 maps them.
- Timing tests carry `capture_timing` (4.11).

The pass thresholds that this list adds are [A]. They can change when the tests are written.

### 6.2 The seams

- `V4L2System` (`v4l2/device.py`): `open(path, flags)`, `ioctl(handle, request, struct)` (mutates the
  struct, raises `OSError` with an errno), `mmap(handle, length, offset)`, `poll(handles, timeout_ms)` (the video node and the metadata node in one call),
  `close(handle)`, `listdir(path)`, `read_text(path)`, `exists(path)`, `realpath(path)`,
  `abi()` (an ABI description: pointer size, `long` size, 64-bit alignment, and `x32`), `getgroups()`, `geteuid()`, `video_group_id()`, `kernel_release()`. Each real method is one
  standard-library call. Paths are under `dev_root` (default `/dev`) and `sys_root` (default `/sys`).
- `FakeV4L2System` scripts: nodes with `QUERYCAP` data; a sysfs tree with USB devices, VideoControl
  and VideoStreaming interfaces and module parameters; formats, sizes and intervals; `S_FMT` and
  `S_PARM` adjustments; buffers with bytes, `sequence`, timestamp and flags; an errno or a hang at a
  given call and count; `poll` events; a node that disappears. It checks each ioctl number and struct
  size that the source sends.
- `AVLayer` (`avfoundation/layer.py`): `macos_version()`, `authorization_status()`, `devices()`,
  `open_device(unique_id)`, `configure(format_index, duration, variant)` (the order of M-6),
  `start(callback)`, `stop()`, `close()`, `to_host_ns(pts)`, `sync_clock_is_host()`, `cmio_objects()`,
  `cmio_get(object, form)`, `cmio_set(object, form, value)`, `avf_modes()`, `set_avf_mode()`,
  `responds_to(selector)`, `formats()`, `available_pixel_formats()`, `available_codec_types()`,
  `effects()`, and a notification callback (4.4.10).
- `FakeAVLayer` scripts: devices with `uniqueID`, `modelID`, transport and formats (fixed and ranged
  rates); a permission status; samples (a JPEG block, a decoded array, or none), PTS, a sync clock that
  is or is not the host clock, sequence numbers, drops; errors and notifications at a given time; a
  hang at a given call; CoreMediaIO controls that are present, absent, in seconds or in another unit,
  ignored or failing. It records the call order.
- Clock: each source and fake reads the time through the module name `perf_counter_ns`; a test gives
  a virtual clock, as `camera_loop.py` allows today (ADR-HP7D item 12) [A].

### 6.3 Linux fake tests (step 7a)

| ID | What it does | Pass criterion |
|---|---|---|
| T-UNX-01 | Size, offset and alignment of each struct of `abi.py`, built with LP64 types. | Each equals the reference values of linuxlib, for example `v4l2_buffer` 88 bytes, `timestamp` at 24, `sequence` at 56; each struct is 1024 bytes or less (A-13). |
| T-UNX-02 | Compute each ioctl number with `_IOC` from the LP64 struct sizes. | Each equals the reference of linuxlib, for example `VIDIOC_DQBUF` 0xC0585611, `VIDIOC_S_EXT_CTRLS` 0xC0205648. |
| T-UNX-03 | Pack a `v4l2_buffer`, a `v4l2_format` with MJPG 1280x720 and a `v4l2_ext_controls` with two controls. | The bytes equal golden bytes in the test. |
| T-UNX-04 | Detection on a fake tree: a C922 (serial), two identical cameras with no serial on two ports, a metadata node per camera, a v4l2loopback node, a node with `EACCES`. | Five cameras; metadata nodes skipped; the loopback `virtual: true`; the `EACCES` camera with `modes_read: false`; `id_source` `serial` and `id-path`; `has_serial` set; no serial or path in `diagnostics()`. |
| T-UNX-05 | Mode lists: discrete 1/30, 1/60, 1/15, 1001/30000; a stepwise range 1/60 to 1/5; YUYV formats; a size with only 15 fps. | `supported_modes` is the JSON of [W 7.3]: MJPG only, 29.97, 30.0 and 60.0, no 15; the stepwise range gives 29.97, 30 and 60 only. |
| T-UNX-06 | Detection with a fake USB link lookup of [req 3.4] (the lookup has its own tests, T-REQ-50). | `CameraDeviceInfo.usb_link` is the lookup value (`"USB 2"`); the source gives only `usb_alt`. |
| T-UNX-07 | `camera_id` inputs: a serial camera; a serial-less camera; the same serial-less model on two ports; the serial camera detected alone and with others. | The inputs of A-2; three different IDs; the serial camera has one ID alone and with others; the hash function is that of today. |
| T-UNX-08 | Two cameras with the same serial; then a forced collision. | Both fall back to the port input, with a log line; the forced collision is refused with an error that names both nodes [W D13]. |
| T-UNX-09 | Detection where `QUERYCAP` of one node hangs. | The detection child ends; the call returns within 5 s + 2 s with `hung`; the main process runs on. |
| T-UNX-10 | Open steps against the fake; spy the call order. | `open`, `REQBUFS(0)`, `S_FMT`, `G_FMT`, `S_PARM`, `G_PARM`, the metadata set-up of 4.3.2 step 7, `REQBUFS(8)`, `QUERYBUF` and `mmap` x8, `QBUF` x8, `STREAMON`; the flags hold `O_NONBLOCK` and `O_CLOEXEC`; the controls are read before any set. |
| T-UNX-11 | `S_FMT` returns 640x480 for 1280x720; `G_PARM` returns 1/15 for 1/30; `G_PARM` returns 1001/30000 for a chosen 30000/1001; `G_PARM` returns 1/30 for a chosen 30000/1001. | `no-mode` for the first two and the fourth; the third opens; the close runs after each failure; the `granted_*` keys hold the granted values. |
| T-UNX-12 | Each errno and call of table 4.3.6. | The code, the stage and the reason of the table; `native_code` is the errno, `native_domain` `errno`, `call` the name of 4.6.3. |
| T-UNX-13 | `EBUSY` at `REQBUFS(0)`; then at `S_FMT`. | `camera-in-use`, "in use by another program"; `busy_call` `reqbufs`, then `s-fmt`; in the first case no `S_FMT` was sent. |
| T-UNX-14 | `STREAMON` gives `EIO`, `ENOSPC`, `ENOMEM`, `EFBIG`, `EINVAL`. | `usb-bandwidth` for the first four with the errno name in the reason; `open-failed` for `EINVAL`. |
| T-UNX-15 | 300 frames with `sequence` 0, 1, 2, 4, 5 ...; one with `V4L2_BUF_FLAG_ERROR`; one with `bytesused` 0. | `source_frame_number` has no gap; the frame after the gap has `discontinuity`; `sequence_gaps` 1, `sequence_lost` 1; the flagged and the empty frames have `driver_error`; the shared loop flags their slots `CAPTURE_ERROR`; `error_flag_frames` 1, `zero_bytes` 1. |
| T-UNX-16 | A camera with no metadata node. Timestamps: monotonic flags with times 5 ms before arrival; then one 1 ms after arrival; then one earlier than the window of A-9; a second open with stamps near `time.time_ns()`; a third with the type `UNKNOWN`. | `sample_ns = tv_sec × 10^9 + tv_usec × 1000` while valid; `NO_SAMPLE_NS` for the rest of the open after the late frame; `later_than_arrival` 1 and still counted after the rule switched; the percentiles from the raw differences; `clock` `monotonic`, `realtime`, `unknown`. |
| T-UNX-17 | The first buffer and the frames 0 to 4 arrive before the first `read_frame`. | As T-CAP-02: frame 4, `replaced_count` 4. |
| T-UNX-18 | `capture_timing`. Through the shared loop, in real time: the fake gives no more frames after the camera was `ready`. | `dead` 2.0 to 2.25 s after the last arrival [W 9.5]. (The CPU rule is T-UNX-79, on a real clock.) |
| T-UNX-19 | Removal: `ENODEV` at `DQBUF`; `ENODEV` at `QBUF`; `EIO` with the sysfs node gone; `EIO` three times with the node present. | `device-removed` (dead at once) for the first three; `stream-error` for the fourth. |
| T-UNX-20 | `DQBUF` raises `InterruptedError` once at each of 10 frames. | 10 frames delivered; no failure. |
| T-UNX-21 | Exposure: set -7; -12 with a minimum of 3; -5; a camera with only menu items 1 and 3. | One `S_EXT_CTRLS` per set with the menu item 1 first, then 78, 3 and 313; the read-back compares native values; status -7, -12, -5; `exposure_native_at_m7` 78. |
| T-UNX-22 | The fake returns `EACCES` for an absolute value sent alone while the menu is 3. | The source never triggers it; a forced lone absolute set gives `control-failed`, and the camera stays in its earlier state [W U14]. |
| T-UNX-23 | A camera in Auto through `V4L2Source` and the search of [req 1.3] (the camera requests spec owns the tests of the search), with a brightness model in the fake; then a close with the camera in aperture priority (3) before the open. | Each value of the search is one `S_EXT_CTRLS` with the menu MANUAL first; `V4L2_CID_EXPOSURE_AUTO` is never set to 0 or 3 during the open; the restore at the close sets 3 again. |
| T-UNX-24 | Gain, focus, focus auto; a camera with no focus; white balance and power line values; a gain control with the flag `inactive`. | Set and read back; auto focus off and the focus value in two calls; focus absent gives `present: false` and the text of [W 11.5]; white balance and power line get no set call; the inactive control gives `control-failed`. |
| T-UNX-153 | A fake camera that refuses a focus value while its auto focus is on, with the order of the driver [K26]. (1) A focus value while auto focus is on, live and at the open through the app. (2) The second call fails, with auto focus on, off and not readable before the set; the mode also fails to go back. (3) The second call hangs. (4) Manual focus before the open, auto focus on, the close; and a restore whose second call fails. (5) The first call fails. (6) The limit of the set ends before auto focus goes back. (7) A kill before and after each set and each write of the record, also with a failed value, a failed way back and in the restore; then a new open and its close. (8) The text of a focus that fails at the open. | (1) Two calls; the value and auto off are read back, and no warning. (2) `control-failed`; auto focus is as before the set, and else the reason says "auto focus is off now". (3) `hung`, with no third call. (4) The value of before the open with auto off; with the failure, `restore_ok` is false and auto focus stays off. (5) `control-failed` and no other call. (6) `hung`, and no call for the mode. (7) The focus mode of before the first open is back, with its value when it was manual, and the record is empty. (8) The text has "Auto focus can still be on." only when the reason does not have "auto focus is off now". |
| T-UNX-25 | A control ioctl hangs on the control thread while two fake cameras are `ready`. | As T-CAP-82: stage `streaming`, code `hung`, hard end; the other camera has no gap above 100 ms. |
| T-UNX-26 | `STREAMOFF` hangs at the close; `S_FMT` takes 8 s (a slow camera); `S_FMT` hangs. | `hung`, stage `close`, hard end within 5 s + 2 s; the slow `S_FMT` passes (limit 11 s); the hung `S_FMT` gives `hung` at 11 s. |
| T-UNX-27 | The close order; with the restore on (default) and with `SKELLYCAM_RESTORE_CONTROLS=0`; a restore set that fails. | Stop, join (under 1 s), restore (each changed control set back to its "before" value and auto flag, and read back; the exposure menu back to an auto mode when it was so before the open), `STREAMOFF`, `munmap` x8, `REQBUFS(0)`, `close`, then the metadata node; with the setting 0 no restore; a failed restore gives `restore_ok` false and `restore_failed` 1, is logged, and the close goes on. |
| T-UNX-28 | `diagnostics()` after 100 frames, with fake groups, euid and module parameters: (1) user in `video`; (2) not in `video`, access works; (3) euid 0; (4) `EACCES`. VideoStreaming sibling with alternate setting 3 after `STREAMON`. | Every key of 4.6.2 is present with its type; `access` `video-group`, `seat-acl`, `root`, `none`; `usb_alt` 3 (from the VideoStreaming interface, not the VideoControl one); `nodrop_param`, `clock_param`, `hwtimestamps_param` from the fake files; `frame_log` 64 rows; no value matches a path, a serial or a name of the fake. |
| T-UNX-29 | `capture_timing`. Three `V4L2Source` cameras over the fake through the shared loop, 30 s of real time at 30 fps, with the frames of the cameras 7 ms apart. | Ring frame counts that differ by at most one [W 2.1]; payload bytes equal the fake bytes; the rules of T-CAP-05 on the gaps and `replaced_count`. |
| T-UNX-126 | `meta.py`: a buffer with blocks that have a PTS and an SCR, a PTS only, neither; three blocks with `ns` values some microseconds apart, then two blocks 4 ms later; a buffer that ends inside a block; an empty buffer. | The values of each block; the clock pair is the last block of the first group; the blocks before the cut; no error. |
| T-UNX-127 | `clock.py`: pairs of a clock of 48 MHz with a delay of 0 to 4 ms; a wrap of the 32-bit counter; fewer than 30 pairs; a span under 1 s; a new fit each second. | Not ready before 30 pairs and 1 s; the rate within 50 ppm after 10 s; a converted stamp within 0.5 ms of the true time and never later than a pair of the window; the wrap gives no step; at most 2048 pairs; a pair 50 ms before the line is not used and is counted, and 30 such pairs start the model again. |
| T-UNX-128 | `V4L2Source` over a fake camera with a metadata node: the PTS of the first block is that of the frame before; 120 frames. | The kind `camera`; `NO_SAMPLE_NS` before the first fit; then `sample_ns` from the last PTS of the frame, joined by `sequence`; one frame with a PTS earlier than the window gets `NO_SAMPLE_NS` and `pts_out_of_window` 1, a frame with no metadata buffer gets `pts_missing` 1, and the next frame has a stamp; a clock of 300 MHz, whose counter wraps each 14.3 s, for 600 frames: each frame after the first fit has its stamp; a metadata buffer with the error flag counts in `meta_flagged`, and its frame gets `NO_SAMPLE_NS`; the keys of 4.3.9 item 7. |
| T-UNX-129 | The kind `driver`: no metadata node; `EBUSY` at the `S_FMT` of the metadata node; no block in the buffers; one block for each frame, with the PTS of the frame before (`pts-one-block`, and no frame gets a camera stamp), also after one good frame; each buffer with the error flag (`meta-flagged`); 5 fps (`no-fit`); a restart of the stream before the decision (the 5 s start again); a PTS in milliseconds with an SCR at 30 MHz; the same with the SCR 0.4 s before its wrap at the first fit. | The camera opens in each case; `ts_kind` `driver` with the reason of 4.3.9; `sample_ns` is the buffer time; no frame has a converted stamp. Only the `EBUSY` gives the log line of 4.3.2 step 7. |
| T-UNX-130 | The first buffer of each start, with the error flag and a `sequence` of 0; then a close and a second open. | The first buffer of each start is not delivered; `source_frame_number` 0 is the second buffer; no `sequence` gap is counted for it; `first_frames_dropped` 1 in each open. A later buffer with a lower `sequence` is dropped too, the next frame has no `discontinuity`, and the sample time stays. |
| T-UNX-131 | `exposure_dynamic_framerate`: listed with the value 1; listed with 0; not listed; the set fails. | One set to 0 after the first frame and after the first control read, in the first case only; no set at the close; a failed set does not fail the open, and `dynamic_framerate_off` is false. |
| T-UNX-132 | A gain of -5 and a gain above the maximum given to `set_controls`; a read-back that gives the old value one time. | `control-failed` and no `S_EXT_CTRLS` for the two values; one more read after 50 ms, and its value is the result; a read-back that agrees gets no second read. |
| T-UNX-133 | The VideoStreaming interface keeps the alternate setting 11 after `STREAMOFF`: it goes to 0 at the second try; it never goes to 0; it is 11 before an open; a device with two VideoStreaming interfaces. | The tries at the times of 4.3.10 item 2 (virtual clock) with its calls; the close ends in each case; `usb_alt_left` 0, then 11; the open goes on after at most 1 s; no try and `usb_alt_left` null with two interfaces; no try at the close after a `STREAMON` that failed (T-UNX-14), after a close with no restore, after a `stream-error`, on a camera that gave no frame (the value is still read), when a frame came after the first-frame timeout, after a failed `STREAMOFF`, or after a failed restore; an error of a try that is not `usb-bandwidth` ends the tries at that call; a `REQBUFS` of a try that returns after its limit is the last call, and a call that the worker refuses after its limit is a hang, also for the set of the dynamic frame rate and for the metadata node at the close; `EBUSY` at the first call of a try ends the tries, with `usb_alt_left` null and no warning. |
| T-UNX-136 | Review cases of the first build. (1) An open while `open` and `QUERYCAP` of another camera hang. (2) A camera in manual exposure 100, then in SHUTTER_PRIORITY; a set of -6; the close. (3) `EBUSY` at `S_FMT` of the open, then `EIO` at the `REQBUFS(0)` of the close. (4) Two capture nodes of one device (`index` 0 and 2; `index` 0 and 1). (5) A scan with no open against a scan with opens, also with a node with no access and a held camera. (6) A record gives the "before" exposure. (7) `EIO` at `STREAMOFF` after a first-frame timeout. (8) The node after the camera has no `V4L2_CAP_META_CAPTURE`. (9) A held camera with and without a row of the last result, and another model on its port. (10) `QUERYCAP` of a metadata node hangs. (11) Case 2 with a kill between the two calls of the restore, then a new open and its close. | (1) The open passes, and no call goes to a node of the other camera. (2) The camera has 100 and its menu item again; `restore_ok` true. (3) `fail_code` `camera-in-use`, `fail_stage` `set mode`, `failed_calls` 2. (4) Two cameras, the second input ends in `:2` or `:1`; the open finds each by its `camera_id`. (5) The same `camera_id`, `id_source` and metadata node; no call. (6) The restore writes the log2 value of the record. (7) `fail_code` `first-frame-timeout`. (8) `open`, `QUERYCAP`, `close` on that node and no other call; `meta-setup-failed`. (9) The row with its modes; else `modes_read` false and `needs_detect`. (10) `hung_camera_id` is the camera of that node. (11) The camera has 100 in MANUAL (4.7). |
| T-UNX-138 | `camera_hardware`, Linux only. The guard of `camera_guard.py` lets it open only the cameras that are plugged in at its start and not held [GS8Q 2]. A held name that matches no camera refuses the run. It does not start when `SKELLYCAM_HARDWARE_OPEN_KIYO_PRO` is set: only T-UNX-135 opens the Razer Kiyo Pro. The bandwidth test [73SV 7]: each real camera that is plugged in and not held starts in one group through the app with `SKELLYCAM_LINUX_CAPTURE=v4l2`, 10 s of frames, then the close of the group. `SKELLYCAM_HARDWARE_MODES` gives the modes: `720p30` (the default) or `largest@<fps>`, the largest size of each camera at that frame rate, with 720 lines or more and a width of 1280 or more. A camera with no such mode is not in the group: a group has one frame rate. | Each camera is `ready` or `too_slow`, or it is `failed` with the code `usb-bandwidth` or `rate-low`. No camera is `dead`. After the close, `usb_alt_left` is 0 for each camera that gives it, and the alternate setting of each camera in sysfs is 0. The test records the state, the code, the measured rate and `usb_alt` of each camera. |
| T-UNX-140 | fake, real time, a real camera process. One camera through the app that keeps the alternate setting 11 after each `STREAMOFF`; then the close of the group [GS8Q 1]. | The camera process ends on its own: the main process does not terminate it, its exit code is 0, and the memory of the closed group has no `camera-close-cut`. `usb_alt_left` is 11. |
| T-UNX-141 | fake, through the app. Three cameras in one group; the first `STREAMON` of one gives `ENOSPC`. Then a retry that names that camera. | The two others are `ready`. The third is `failed` with the code `usb-bandwidth` and the stage `start stream`. It gets exactly one `STREAMON` before the retry. The retry gives `ready`, and the two others keep their camera process. |
| T-UNX-142 | `camera_hardware`, Linux only. The hub test [37MS 8] [GS8Q 2]: each camera at speed 480 behind one USB hub, at 1280x720 and 30 fps in manual exposure, through the app. The hub is the one with the most such cameras, or the port in `SKELLYCAM_HUB_PORT`. Each part is one test, and one pytest call runs one part: A1 to A6 (one camera alone, 3 times), B1 and B2 (all at once, 5 times each), C1 to C6 (one order each, by joins, 2 times), D1 and D2 (after a refusal, unselect a running camera and retry the refused one, in one request and in two, 2 times), E1 (all at once and the close, 3 times), F1 (the USB 3 camera of the hub alone, 5 times, 6 s each). C and D need three cameras. With `SKELLYCAM_HUB_USB3=1`, B also starts the cameras behind the USB 3 half of the same hub. F1 needs this setting. The app gets a check at each open of a node, in the detection child and in each camera process: only a camera of the test passes. A dry part runs the same code on the fake with a hub that has a budget, with no camera. | It does not start, and it opens no camera, when `SKELLYCAM_HARDWARE_OPEN_KIYO_PRO` is set; when the call has two parts; when the results or the log are not on a disk or are in a git repository; when another run holds the results file; when an earlier part in the results stopped and no person cleared it; when the hub has fewer than two cameras of the test (F1: no camera at USB 3 speed) or an unknown model; when a held name matches no camera; when a camera at speed 480 behind the hub has an alternate setting that is not 0; or when a program has a camera of the test open. With two cameras, C and D are skipped with the reason. The Razer Kiyo Pro, the generic camera and each camera that is not in the test stay closed, also one that comes later. A refusal of the bus is `usb-bandwidth` with `ENOSPC`. A `rate-high` failure is a problem of the part, and the part goes on. A part stops at a `dead` camera, at each failure that is not such a refusal, `rate-low` or `rate-high`, at a `camera-close-cut`, at a restore that failed or gave no result (also at an unselect, and for a camera that failed its rate check), and at an alternate setting that is not 0 at 5 s after a close. A USB 3 camera of B runs and has no `sequence` gap. It records for each camera the state, the `errno`, the times, the alternate setting and its Mbit/s, the Mbit/s that it sent, the order of the grants (sysfs, each 5 ms), the counters of the running cameras, the rows of `frame_log` around each corrupt buffer and around each buffer whose time or arrival is less than half a period after that of the one before it (numbers only; the camera process of the test keeps 256 rows), the tries of the close, the time until the alternate setting is 0, and the kernel lines about USB bandwidth. The log has a line on the disk before each open. A camera has a letter by its USB port and its model: the results hold no serial, no `camera_id` and no host name. No camera process stays after a failure. |
| T-UNX-160 | `camera_hardware`, Linux only. The run for the cause of the corrupt images [V9AG 1]: one AR0234 at 1280x720 through the app, in 14 steps with their own command. A person moves the plugs between two steps. The arms: A the camera alone on the hub (seven times), B with two USB 2 cameras of the hub (two times), C with a second USB 3 camera (two times), F with another cable, J straight in the port of the laptop where the hub was, E at each higher rate up to 120 fps. | No pass or fail of the cause: the summary compares the share of corrupt images of each arm with A. A step fails when a camera is not in its place, when no start gave images (with the reason), when the record of the buffers has a hole, or by the stop rule of T-UNX-142. It does not start with `SKELLYCAM_HARDWARE_HOLD` set. The Razer Kiyo Pro stays closed. |
| T-UNX-161 | Linux only, as T-UNX-162 to T-UNX-165: on Windows, two cameras that add lines to one file write over each other's lines. fake sysfs: the check of the places before each step of T-UNX-160. The right places of each arm; no name, two cameras with the name, the camera at another socket, straight in the laptop, or at USB 2 speed; two cameras of one model in B; the Kiyo Pro in place of the second camera of C; F and the step after it with no replug; a cable with USB 2 only, two times, then a good one; the other AR0234 moved in place of the camera; J before A; the command that finds the camera when a person unplugs it; a camera that streams or that another program has open; a stop with no line that clears it. | Each wrong case is refused with a text that names the cameras and their ports, with the names of the two AR0234. With the USB 2 cable, the text says so, and the step can start again. No node is opened. |
| T-UNX-162 | fake, pure: the counts of T-UNX-160 from the marks, the flag and the PTS. Split in 2 and 3, cut, no start mark, only the flag, buffers before the first image; the open case of 10.1 one time and two times in a row; the PTS over its 32-bit wrap; one image with two numbers; packets that lost their header (10.1). | Each image has one kind. The open case counts as an image of its own here, but the app gives it no number. An image with no number and a number too many show against the PTS. The PTS of a lost header, and the old PTS of an image whose first data packet lost its header, count for nothing. |
| T-UNX-163 | fake: the record of the buffers of T-UNX-160 on `V4L2Source`. A split image, and an image with no end followed by one with no start; a second open; a disk where each `fsync` takes 0.4 s. | A line for each buffer that has the flag or lacks a mark, and for the 3 buffers on each side, with the header flags and the PTS. Of an image, only the first and the last 16 bytes are in the file. Only the thread of the record writes, and the capture thread does not wait for the disk. |
| T-UNX-164 | fake, pure: the summary of T-UNX-160. Shares with a factor of 1.5, equal, near 0 and too few; A steps that differ more than chance; two A steps; a start with a camera down; the table of predictions; a session with missing arms; no session. Simulated sessions with corrupt images in groups, and with starts that differ. | "same" only when the 95 % interval of the ratio leaves out a factor of 1.5; else "more", "less" or "unclear". The chances of [V9AG 2] hold, and a true overload is denied in at most 1 of 100 sessions. An unclear arm denies no prediction. The share of each start is in the table. The text names each missing and each unclear arm, and never says which part is broken. |
| T-UNX-165 | `capture_timing`, through the app: all steps in their order; a start that fails with `rate-high`, and a step in which each start fails; a record that stops; a camera at 60 fps beside another one, and a mode below 720 lines; Ctrl-C with a real camera process, with the USB reservation of the same hub, and in a close; a camera that stalls, then the next step. | Each step opens only its cameras, and E opens 60 and 120 fps but not 200. The false "too fast" counts, and one more start replaces it. The limits stop the step before the open. Ctrl-C ends the camera process, the controls are back, and the next step runs. A second close after a Ctrl-C still has the result of the restore. After a stall, no step starts until a person clears it, and the comparison leaves that start out. |
| T-UNX-170 | `camera_hardware`, Linux only. The night on the real cameras with no person at the computer [HW6T 1], at 1280x720 and 30 fps through the app, in 6 steps with their own command. N1: a recording of 30 s with each camera that starts. N2: 5 min with the two AR0234, one of them on the hub. N3: 30 s of the C922 with its metadata node hidden. N4: 30 min with each camera that starts. N5: 120 starts of the AR0234 on the hub, alone and with small and large reads of a USB stick in the same hub. N6: 5 starts and 5 min of recording with each processor busy. | In each recording: equal counts of rows; the time bit 32 or 64 in each row (N3: 64); each `sample_ns` 0 to 200 ms before its arrival; one black row for each corrupt image and for no other; the count of the stop answer; no gap that the log does not name; the controls back; the reader of the player and, for N1 and N3, the checks of skellyspecs. N2: each camera time near a corrupt image within 2 ms, and enough images to check it. N4: at most 100 MB more memory in the last 5 minutes than in the first. N5 has no pass or fail of the cause. A camera that fails is out for the night, or stops it [HW6T 2, 3]. |
| T-UNX-171 | Linux only, as T-UNX-172 to T-UNX-175: on Windows, the paths of sysfs and the parent of a process are different. fake sysfs: the check before each step of T-UNX-170. The cameras of each step; a held camera; a camera that is absent, at USB 2 speed or not on the hub; an unknown step; no temperature; a full disk; a stream of a camera that stays closed; a stop that no person cleared; a stick that is mounted for writing or is in another hub. | Each wrong case is refused, and no node is opened. The Razer Kiyo Pro and the generic camera are never in the set. |
| T-UNX-172 | pure: the checks of T-UNX-170. Camera times with an error of 62, 3 and 1 ms, and a clock model that runs away; the memory; the arms of N5 with a block that is not whole; no checkout of skellyspecs. | A missing checkout is a problem. The errors of 62 and 3 ms count. The arms are compared only in whole blocks. |
| T-UNX-173 | `capture_timing`, fake, through the app: each step of T-UNX-170 with a short recording. The bus refuses a camera; a camera fails one time and each time; split and cut images; no metadata node, with a real camera process; a wrong count in the stop answer, more memory and a full disk in the recording; an error of the checks; a camera that fails with `usb-bandwidth` (`EIO`, `ENOMEM`), `open-failed` or `first-frame-timeout`; such a camera with no good restore, no result of its close or a kept reservation, or with a code of a hang or a forced close; a record request that fails; a stick that hangs; a camera that stalls; Ctrl-C in the recording under load; two SIGTERM with a real camera process; a machine that stands still five times for 0.1 s (SIGSTOP), also with an image on its way to the app; an app that does not take the images for 1 s, also with the GIL held; the format checks of skellyspecs, which skip with no checkout. No other case needs the checkout. | The other cameras go on, and the results name the one that is out. A camera that fails opens one time in the night. Each wrong thing is a problem of the step. After a stall, Ctrl-C and SIGTERM, the recording and the load end and the cameras close. After the stall and after a failed camera with no good close, no step starts. A machine that stands still costs no row, because the fake cameras stand still too and the recording is longer by that time. A witness process tells if the machine stood still. An app that is too slow gets no such help, also when it holds the GIL, and its missing rows are a problem of the step. |
| T-UNX-174 | the load of T-UNX-170: a processor at 97 C, no temperature, a short heat, a board sensor within 5 C of its critical trip, an error in the step. | The load ends in each case but the short heat, and no process stays. The result names the zone. |
| T-UNX-175 | Linux only: the reader of the USB stick on a folder. | The file is open for reading only and with `O_DIRECT`. No file changes, and no text has a file name. |
| T-UNX-176 | pure: the text of [req 1.5] for `usb-bandwidth`, with the failure of each errno of 4.3.6 at `STREAMON` and with the failure of Windows for `0x800718CF`, also at another stage. Two refused cameras. A refused camera with a camera that sends no frames, with one whose rate check failed, and with a USB reset. `camera-in-use` at `STREAMON`. | The two texts to the character, with each refused camera one time, and nothing about another program. The text of the other camera or of the reset comes after them, unchanged. The rate check adds nothing. `camera-in-use` keeps the "no frames" text. |
| T-UNX-177 | fake, through the app: as T-UNX-141, the first `STREAMON` of one of three cameras gives `ENOSPC`; then the retry. | The answer of the apply has one `start_failure` item for that camera, with the text of T-UNX-176. The status of that camera has the same text, and the two others have none. After the retry the item is gone. |
| T-UNX-178 | pure: the start texts of [req 1.5] for `no-access` and `first-frame-timeout`, on Linux; for one and for two cameras; together with `usb-bandwidth`, with a camera of another failure and with a USB reset. `first-frame-timeout` on Windows. | The texts to the character, in the order of the table, and nothing about another program. The other text comes after them, unchanged. Windows keeps the "no frames" text. |
| T-UNX-179 | Linux only, as T-UNX-180 and T-UNX-181: two cameras add lines to one file. fake sysfs: the check before T-UNX-220. A camera that is absent, in another port, another model or at USB 2 speed; a stream of another camera; a stop; a results file with a session. | Each wrong case is refused, and no node is opened. |
| T-UNX-180 | pure: the order and the analysis of T-UNX-220. A clear effect in each direction, none, a drift, too few blocks; a start with a camera that did not run, or with a second camera that streamed at the wrong time. | The order is balanced and mixed. A drift gives an effect in at most 7 of 100 sessions. A block with a wrong start does not count, and the summary names why. |
| T-UNX-181 | `capture_timing`, fake, through the app: a block of T-UNX-220, also with real camera processes; the time limit; a false "too fast" one time and each time; a stall of each camera; Ctrl-C with both cameras. | In B, the second camera streams before the open and after the close of the camera under test. No other camera is opened. After a stall, both cameras close and no session starts. |
| T-UNX-183 | Linux only, fake: the real `V4L2Source`. Each node is also a plain file, with real file numbers and real maps. The process is killed (SIGKILL) after each call at which the two streams run: in the open, while the camera streams, and in the two bandwidth tries of the close. `inotify` shows the release order. Then the same with two wrong variants: maps with `trackfd=False`, and a metadata node that is mapped after the video. | The video is released before the metadata node (4.3.7). The one exception is the `STREAMON` of each bandwidth try, with the reason of 10.1. Each wrong variant gives the wrong order at each kill, so the test finds it. |
| T-UNX-184 | Linux only, fake: the kills of T-UNX-183, with the file numbers of `/proc/<pid>/fd` just before each kill. | While the camera streams, the highest number of the video is above the highest number of the metadata node. In each variant, the node with the highest number is released first. |
| T-UNX-197 | fake sysfs with the folders of a laptop: a camera at a root port, behind a hub, on the USB 3 half, with a serial, and with a second capture node. T-UNX-197 to 202 and 230 are in `test_v4l2_identity.py`. | The inputs of A-2 to the character; five IDs. |
| T-UNX-198 | fake sysfs: two controllers whose USB bus numbers swap, and other PCI bus numbers behind a bridge. | Each camera keeps its ID. One port chain on two controllers gives two IDs. |
| T-UNX-199 | fake sysfs: controllers that are platform devices, also with a PCI bridge above; `vhci_hcd`; a folder name that only starts like a PCI address. | The names stay in the text, and no two are equal. No log line. |
| T-UNX-200 | fake sysfs: one port chain on both halves, with and without `peer` links; `speed` of the root hub from `1.5` to `20000`, also as `480.0`. | Two IDs, and the links change nothing. `usb3` from 5000. |
| T-UNX-201 | fake sysfs: no `speed` of the root hub, or no number; a bus that is not that of the root hub; a longer name; no root hub. | The text with the name of the interface folder and the model; one log line for the camera with the reason. |
| T-UNX-202 | fake sysfs. (1) Two equal cameras are plugged in again in the other order, and a group starts with no new detection. (2) The scan, the scan with no open and `find`. (3) A camera that is not on USB. (4) A row that stays from the last detection. | (1) Each camera gets the record of its own port. (2) One port text, no node opened by the last two, and the text is not in the row that is sent. (3) No port text and no restore key. (4) It has the port text of this scan. |
| T-UNX-203 | fake sysfs, no camera (`test_v4l2_record_owner.py`, with T-UNX-234 and 235). A restore record in memory, then the same camera, an equal camera on another port with the same `camera_id`, or no row; at a create, a retry and a select in a running group. An open that finds another device than the row. A camera process that disowns its record. | Only the device that left the record gets it. The start has the key of the file of its own device. The disowned record is not used, not written and not removed from the disk. A running camera is not touched. |
| T-UNX-204 | fake, virtual clock: the warning `corrupt_images` of [req 1.5] after an open with a hub depth of 0, `None`, 1 and 2 [ADR-F654](../decisions/entries/F654-a-corrupt-image-text-for-a-camera-behind-a-usb-hub.md). | 0 and `None`: the text of before, with no key `behind_hub`. 1 and 2: the text about the hub, with `behind_hub` true. The log has the same text one time. |
| T-UNX-205 | fake, virtual clock: a camera behind a hub, then a new open on a port of the computer. | Each warning has the text of its open. The place is read one time at each open, and no time while the loop runs. |
| T-UNX-206 | fake: the open of a source whose `corrupt_images` is `None`. | No read of the place. |
| T-UNX-207 | fake: `usb_place` with the data of Linux (a sysfs tree; not on Windows), Windows (device instance IDs) and macOS (location IDs), each with 0, 1 and 2 hubs. | The text about the hub only with 1 and 2 hubs: the root hub does not count. |
| T-UNX-208 | `capture_timing`, fake, through the app: two cameras with split images, only the second one behind a hub; a record start and a stop. | The live state, the start answer and the stop answer give each camera its own text and `behind_hub`. The recorder gets the number of the hub of each camera. The start is not refused. |
| T-UNX-209 | fake: a read of the USB place that hangs, in the loop and in a process of its own. | The open does not fail, and the text of before stays. The camera is not hung, `abandoned()` does not change, and the close restores while the read still hangs. The process ends with the exit code 0. |
| T-UNX-210 | A made `/proc` and files as nodes: a program that holds and maps the node beside one that only holds it; only an idle holder, and an old mapping of a closed node; `pipewire` and `wireplumber`; two programs, and two processes of one program. | The program that maps the node has the name. An idle holder, an old mapping, a service and two different programs give none. |
| T-UNX-211 | The same: a process that ended, one with no `maps`, one with a link to nothing, one of another user; a node that is gone; an open file outside `/dev/`. | Each is passed over, with no error. The name of the readable program is found, else none. The file outside `/dev/` is not followed. |
| T-UNX-212 | The same: 2000 processes with a clock that moves; a read that hangs; a second question during a look. | The pass ends at `SCAN_LIMIT_S`. The hang gives no name after the limit, and a second look does not read. The second question also gets its answer. |
| T-UNX-213 | The same: a cut `comm`, a deleted program, a script, control characters, bytes that are no UTF-8, a text direction mark, markup, a very long name. | The name is whole, has only characters that print, and has at most 40 characters. No such character left: no name. |
| T-UNX-214 | The same: SkellyCam as a program, a script and a module, a camera process below it, FreeMoCap, this server, also with another name; a program with `skellycam` in an argument or a folder, or at the start of its name; a program that SkellyCam started. A camera process, from source and packaged, whose ring has the ID of a server that ended, that lives, or of another space of IDs; other rings and no ring; the ring name of the product; an own process that closes beside a program that streams; the route. | "SkellyCam", "FreeMoCap"; a process of this server gives none; each other one has its own name. `null` only when the server of the ring ended. Beside an own process, the program has its name. |
| T-UNX-215 | fake, through the app: `camera-in-use` with each of its two reasons, two other codes, no group, a recording, another system; the origins of the UI, other origins, `null`, and no origin with this computer or another host in `Host`. | A look only for the reason "in use by another program", and only when the route is called: none in the detection and the start. Each other case gives `{"programs": {}}`, also each origin that is not of the UI. The answer has `no-store`. |
| T-UNX-216 | fake, through the app with a made `/proc`: a program with a name that is nowhere else; an error whose text has the name; the code of the package. | The name is in the answer of the route. It is in no log line of any level, no `app_state`, status, apply, start or stop answer, and no file of a recording. An error logs only its type. Only the route uses the look, so certify and a crash report have no name. |
| T-UNX-217 | The real `/proc` with two other processes: one maps a file and one only holds a file open. No camera. | The first has its name, the second none. After their end, none. |
| T-UNX-218 | A made `/proc` and made folders of desktop entries: `Exec` with a path, quotes, `env`, options, `flatpak`; a helper process; a script as the program; a symbolic link; an entry for a script; another case; two entries for one program; a web page of a browser; a user entry over a system entry; `NoDisplay`, `Hidden`, `TryExec`, another `Type`. | The `Name` of the one visible entry of the program, never a translation or the name of an action. In each other case the name of the system, unchanged. "SkellyCam" stays. |
| T-UNX-219 | The same: a pipe, a folder, a broken link, bytes that are no UTF-8, a very long file, `Exec` with shell commands, a name with control characters; 300 entries with a limit; a read that hangs, two times; an error; a program that only holds the node open. | No wait and no command that runs. The name is clean and has at most 40 characters. At the limit, after a hang and after an error the name of the system stays. No second read starts during a hang. The entries are read only for the program that is shown. |
| T-UNX-220 | `camera_hardware`, Linux only. The test with the second camera [YJR8]: is the share of corrupt images of the AR0234 on the hub lower while the other AR0234 streams straight in the laptop? 12 blocks of 4 starts of 10 s in about 20 min, each camera at 1280x720 and 30 fps. | No pass or fail of the cause. The docstring of `second_camera_run.py` states the analysis before the run: "lower", "higher", "not shown" or "too few blocks". A dead camera, a kept reservation or a control that is not back stops the run. |
| T-UNX-221 | `camera_hardware`, Linux only. The long fast runs [Y9XC]: recordings of up to 30 min of the OV9281, the AR0234 DCXIN, the Global Shutter and the AR0234 DECXIN, straight in the laptop ports 1 to 4 in this order, at 60 and 120 fps at 720p and at 1080p, and with the Global Shutter at 200 fps in an app of its own. A trial of 60 s comes before each one. The step C4 [ADR-8G0Z](../decisions/entries/8G0Z-does-saving-to-disk-cause-the-corrupt-images.md) has the cameras and the modes of the 1080p120 run, in 8 parts of up to 12 min: with a recording and with none, in turn. The step C5 has a small process in place of none: it writes to the disk what a recording writes. The step C6 has a recording in memory in place of none. The step C7 has 9 parts with a recording: as now, with an early write of each image, and with no `fsync` each second, in turn. The result of the four runs of one night (this laptop): corrupt images of all four cameras at one moment came in 11 of 15 parts with a recording as now, and in none of the 18 other parts. The entry gives the numbers and the limits. | The docstring of `fast_run.py` states what "reliable" means before the run. A loss is a result. After its checks a recording is deleted and its timing files stay. A run that the disk cannot hold for 15 min has two parts, "not continuous". |
| T-UNX-222 | Linux only, as T-UNX-223 and T-UNX-224: the run reads sysfs. fake sysfs: the check before each step of T-UNX-221. A camera that is absent, in another port or at USB 2 speed; no trial; a full or a slow disk; a stream of another camera; a stop, also in the results of the other app; the two apps. | Each wrong case is refused, and no node is opened. The length keeps 25 GB free. Under 15 min the run has two parts, and under 7.5 min each it is refused. |
| T-UNX-223 | the checks of T-UNX-221 on rows and folders of the test: late and lost images, images with no time, a camera that stands still for less than 2 s, the steps of a slow pass of the loop, each reason for "not reliable", skipped images with and without another rate, black, broken and repeated images, the time of the heat, the copy of the timing files and of the images with a fault, the delete. | The delete takes only a folder that the run made, straight in the folder of the results and with no link in it. A copy that is not equal deletes nothing. |
| T-UNX-224 | `capture_timing`, fake, through the app: a trial, also with real camera processes; lost images; one or two refusals for bandwidth; the modes of each step; heat; a fault of the checks; corrupt images; a black image; a wrong rate; a loss before and in the recording; a long run with the length that the check of its step gives; a recording that is judged later, and what cannot be judged; two parts; the two apps, also when one ends early; a camera that is slow in one step of the loop; an error of the first app; Ctrl-C, also in the checks; a stall; a machine that stands still, with real camera processes, as in T-UNX-173. | A refusal takes the next smaller set. An unexpected fault, Ctrl-C and a stall keep the recording. Of a black image, only this image and the ones beside it stay. No app records before the cameras of both stream. The slow passes name the camera and the step. The clock data has one row for each buffer. The later judging has the facts and the verdict of the run, names each fact that is not from the live run, and deletes nothing. |
| T-UNX-225 | `test_v4l2_corrupt_cause.py`, Linux only. Fake sysfs and rows of the test: the check before the step C4 of T-UNX-221, the moments with two or more cameras, the chances, the rule of the result, the counters of the disk, the USB lines of the kernel. `capture_timing`, fake, through the app: four parts, whose recordings run on for 0.3 s after the time of the part; heat, low space, Ctrl-C and a stall in a part of each arm; a USB line of the kernel; a camera that does not start; a fault of the checks. | The arms take turns. A part with no recording makes no recording folder and deletes nothing. The delete takes only the recordings of this run. Both arms have the error flag of each buffer from the same source. A part counts each buffer with the error flag in its time, and no other. The black frames of a recording are exactly its buffers with the error flag. Each stop ends the step, and no later part starts. The data of a part is on the disk after its close. Of the images, only the bytes of each buffer with the error flag and of the good one before it stay, outside the repository. |
| T-UNX-226 | `test_run_platform.py`, with T-UNX-227 to T-UNX-229: the hardware suite on more than one system and machine ([`windows-capture.md`](windows-capture.md) 16.9). A new Python process blocks `fcntl` and the V4L2 modules, and imports each shared file of the suite. With `fcntl` blocked, the test files of the steps C4 to C7 load. | Each import works, and these test files have the mark to skip on each system but Linux. |
| T-UNX-227 | the interface of the part of a system, on `run_linux.py` and `run_windows.py`; a system with no part. | Linux and Windows have a part. Each name of the interface is there, and the table of `run_platform.py` names each one. A system with no part is refused with a text. |
| T-UNX-228 | the profile of a machine: the laptop; a profile file; wrong files. Linux only, fake sysfs: the check before a step with one and with six cameras. | The steps of the laptop have the cameras, the sizes, the rates and the texts that they had. The Kiyo Pro, a small mode, a rate under 30 fps, and a label or a port that is there two times are refused. The free space that a trial needs grows with the cameras. |
| T-UNX-229 | the estimate of lost images from the stamps; null values with and with no entry in `NOT_MEASURED`; the warnings of the decoder for a cut image. `capture_timing`, Linux only, fake, through the app: a trial with the diagnostics and the rows that Media Foundation gives. | A null value that is not measured is no fault, and each other one is. The verdict is "NO FAULT FOUND" with the names. The comparison has each camera of both files. |
| T-UNX-242 | fakes, on each system (`test_run_windows.py`): the Windows part of the hardware suite. The ports behind hubs, the proposed profile, the cameras that can open, the events of the system log, the rows of the clock data. | The Kiyo Pro is in no profile and in no set that can open. Each other camera is in `hold` of a detection. No serial and no computer name in a line of the log. |
| T-UNX-243 | Windows only, with no camera: the lock, the flush of files, the memory, the power, the thermal zones, the clock limit, the system log, the screen state. The hooks on the real source object. | Each call works or tells that the value is not known. |
| T-UNX-244 | the heat rule. `capture_timing`, Linux only, fake, through the app: a throttled processor on a system that does not measure the heat; sensors that fail in a long run and in a trial. | With no heat stop, or with a sensor that did not change, only the T steps start. A throttle that stays ends the recording, and a short one does not. Sensors that fail end a long run, and no trial. On Linux each step needs the temperature, as before. |
| T-UNX-245 | `fast_session.py` with small programs as the step processes: a second start, the file `STOP`, Ctrl-C, the time limit, a process that does not end and that has a child, a step that crashes and leaves a child, a process that stays after the end by force and holds its output file, a session whose state the system does not show, a stop of a camera, the tree check, a computer with no git, a recording that stays, and one that the reader of the player cannot read. | Each step runs one time. The session ends with the step, and no later step starts. After the end by force, the step and its child are gone, and the text names the step and each process that still runs. A child of a crashed step gets time to end by itself, then it is ended by force, and the session ends. A process of another program stays. |
| T-UNX-246 | P0 and the profile on a fake Windows; the check of the tools with no Node.js, no git, a decoder that ends, a package that is missing or does not load, and an output of Node.js that is no JSON; a camera name with letters that the code page of a pipe does not have; the whole command and one step process on a fake sysfs; the command `p0` with the real tools and the real calls of the system, with no camera opened; a system with no part, for example macOS; a step whose session is gone; the start method of the processes in a real step process, with no pytest. | P0 proposes the profile, and no step starts before it is confirmed. P0 tells in words that no long run can start. It names each tool that does not work, and the session then does not start. A refused start runs nothing. A system with no part is refused with a text, and no folder is made. |
| T-UNX-247 | `restore_run.py`: small programs as the step processes, and the run itself on fake cameras: a run died and left a restore file; another results folder; a camera that stopped; a camera that cannot open; a small mode only; a damaged file; a camera that holds other values. | The restore comes before each step, in each results folder, and also after a part with no end. It opens only the cameras with a file, and the values of before are back. A camera whose controls are not back opens in no step, and the other cameras run. A dropped record does not count as back. With a stop that no person cleared, no step runs. |
| T-UNX-248 | the line `session` and the exit code: a folder of another system, machine, commit or profile; old results with no such line; a refused step; a step with no recording, because no camera started. | A folder with other values is refused, and the text names a folder to use. Old results stay readable. A step that did not do its work gives the exit code 1. |
| T-UNX-249 | `capture_timing`, Linux only, fake, through the app: a code that means "in use" or "no bandwidth"; a camera with no mode for the step, with and without the field `lacks` of the profile; a camera whose controls are not back. | A smaller set starts, and the next step tries the camera again. With `lacks`, the verdict names the camera, and it is no reason against the run. Else the run is not reliable. A camera that stayed closed because its controls are not back is a reason against the run, also in the long run after such a trial. |
| T-UNX-230 | fake sysfs: another model in the same socket (another product, another vendor, no readable vendor). | Another ID and another restore key. |
| T-UNX-231 | fake: a scan with a `usb_unit` in `hold`, then after a replug; a device with two capture nodes. The real detection child with a hang at the capture node and at the metadata node. T-UNX-231 to 233 are in `test_v4l2_hold.py`. Second part (`test_v4l2_stuck_device.py`): one of three cameras whose texts do not return (step 10), at the first scan, at a later one while another camera streams, at an open, after a hang, and in the real child; three such cameras; a text that cannot be read; the USB tree of a detection, and that of `GET /camera/usb` (`test_usb_tree.py`); another device with the same folder and `devnum`. | Neither node of the held camera is opened; after the replug they are; the other capture node is not held. The failure has the `camera_id` and the `usb_unit` of the camera. Second part: the other two cameras are listed with their IDs. The stuck one is not listed and not opened when it is not known, else it keeps its ID and no text is read. One limit for all. The tree shows each other name. Another inode number is another `usb_unit`: its texts are read. |
| T-UNX-232 | fake, the Detect endpoint with a real manager. (1) A camera with a shared serial hangs alone; an equal camera comes, then goes; then the camera is unplugged and comes back. (2) The equal camera comes between the hang and the second pass. (3) A released camera whose ID changes. A Detect of the user and a rescan. | (1) No detection opens it, its row is `hung` under each ID, and the set of the manager stays the same object; the replug releases it. (2) The second pass does not open it. (3) No rescan opens it; the Detect button does, and then nothing is held. |
| T-UNX-233 | fake, as T-UNX-232: a camera in the memory of failed cameras; an equal camera comes, then goes; then a real replug, also with the row of the last detection kept. | No rescan opens it or tries again; no mark of a replug before the real one; the kept row has the new `usb_unit`. |
| T-UNX-234 | fake, as T-UNX-232: a wedged camera of a closed group; an equal camera comes, then goes. The new `camera_id` already has an entry, which blocks or not. | It blocks under its new ID only, and an apply with a carry keeps it closed. The entry that blocks wins. The dict of the manager stays the same object. |
| T-UNX-235 | fake sysfs: two cameras of one model with their own serial change sockets after a kill of the server, then change back. | No camera gets the record of the other one. Back in its socket, it gets its own. The serial is in no file name, file, log, answer or `repr`. |
| T-UNX-236 | fake sysfs with `descriptors`. T-UNX-236 to 239 are in `test_v4l2_model.py`. Cameras with no serial or a version as serial, on four ports, also with other lengths, intervals and endpoints; each field changed by itself; a real serial; a name that the kernel could not read; no or bad descriptors. | One ID on each port, and another ID for each changed field. A camera with a real serial has only its serial text. With a missing name or no descriptors: the port text. |
| T-UNX-237 | fake sysfs: two equal cameras together and alone, with and with no memory; a shared serial on two variants and on two equal cameras; a camera with a pin. | Together, and alone with the memory: the port text. The shared serial goes to the model text, then to the port text. The pin keeps the ID, and the equal camera does not get it. One log line. |
| T-UNX-238 | fake, a real manager and the open of `V4L2Source`. A is open under its model ID; the equal camera B comes; A is unplugged; a person clicks Retry of A, with and with no new detection. A reopen in one camera process. The close of the group. The UI unit test of the stored settings. | B never opens as A. A reopen finds only the device that the process opened. The look for the program that uses a camera (4.13.1 item 4) finds the node of A or of B, not of the other one (`test_camera_holders.py`). A keeps its ID until the close; then its row has `previous_camera_id` with the reason, and the UI moves the settings. The note of Q101 comes one time: not during a recording, not after it is closed, not at the next detection, not after a restart, and not for another change of an ID (`stored-settings.test.ts`, `fake-host.spec.ts`). Each detection gets the memory and the pins. |
| T-UNX-239 | the memory of equal cameras in a temporary folder. | One empty file for each text, the modes 0700 and 0600, and a second server reads it. One warning when the folder cannot be read or written. Only the server of the app has the folder. No hash in an answer or a `repr`. |
| T-UNX-240 | `capture_timing`, not on Windows. (1) A real camera process with a fake source and a console that stops for good gets SIGTERM. (2) A process with a full console pipe gets SIGTERM while it waits for a thread that saves a take ([W 4.5] item 5c). | (1) The camera closes one time, and the process ends by itself with exit code 0. (2) The process ends by itself with exit code 0 after that thread. |
| T-UNX-241 | `capture_timing`. T-UNX-140 with a console that stops for good before the close ([W 4.5] item 5). | As T-UNX-140: the tries of 0.5 s and 1.5 s and the wait for the log fit in the 3.0 s of the main process. |
| T-UNX-250 | `test_v4l2_corrupt_cause.py`, Linux only. The writer of the step C5 of T-UNX-221: its rate, the growth of its files, its `fsync` calls, its stop and its delete by the parent, a closed pipe, SIGTERM, SIGKILL, low space, its time limit, an error and the death of the parent, also after its stop; the rule of the result. `capture_timing`, fake, through the app: four parts; a part that has no room; a writer that is too slow; a writer that ends too early, Ctrl-C and a stall in a part with the writer. | The writer writes only to its own new folder. Its files grow until the stop, and their bytes do not compress. They stay after the stop and go after the row of the part. After each other end no file of it is there, and no file of someone else is deleted. It runs only in its parts, at the MB/s of the recording before. A part whose writer ends too early or is too slow keeps its row, and it does not count in the result. After a stall the cameras close before the files go. |
| T-UNX-251 | `test_v4l2_corrupt_cause.py`, Linux only. The recording in memory of the step C6 of T-UNX-221, in /dev/shm. The helper process on growing files: the free of memory, its limits, a link and a file of someone else, its end by the parent, a closed pipe, SIGTERM, SIGKILL, a hang (SIGSTOP), its time limit and the death of the parent; the rows of the recorder against the buffers of the driver; the rule of the result. `capture_timing`, fake, through the app: four parts with real recordings of the fake cameras; a limit, a helper that dies or hangs, Ctrl-C and a stall in a part in memory; a recorder that skipped images. | The memory of the image files goes behind the write position. Their size, their first and their last bytes stay. No other file changes. Each limit ends the part. After each end the folder in memory is gone. The run looks at the limits itself, and a helper with no sign of life for 3 s ends the part. Each row of the recorder is a buffer of the driver, and nothing of the recording is on the disk but its rows. A part that is no copy keeps its row, and it does not count. |
| T-UNX-252 | `test_v4l2_fsync_cause.py`, Linux only. The step C7 of T-UNX-221: is the `fsync` of the recorder the cause of the corrupt images? The change of the writer for each arm on a real writer; the proof of each arm; the late stamps, their clock near 1 s and near 5 s, the kinds of corrupt images and the `fsync` times on made-up data; the rule of the result. `capture_timing`, fake, through the app: one part of each arm. | Each arm calls `fsync` and `sync_file_range` as it must, and the recording keeps each image. An error of `sync_file_range` is counted, and the recording goes on. A part whose writer did not work as its arm does not count. A known clock is found, and random times give none. Each part has the checks of its images and the delete. |
| T-UNX-253 | `test_run_platform.py`, `test_run_windows.py` and `test_fast_session.py`: the session with the option `--dark` ([`windows-capture.md`](windows-capture.md) 16.9 item 16). The state of the screen of one recording. Fakes: the calls that keep Windows and Linux awake, the setting of the time of the screen, `dpms`. The command on a fake sysfs. The length of each long run with the free space of now. `capture_timing`, Linux only, fake, through the app: a screen that goes off in a recording. | With `--dark`, no call asks for the screen. A state that is not known at one time gives "not known", never "off". The summary has one table for each state, and an older file prints as before. The session is refused in the folder of a usual session, when the setting is "never" or over 5 minutes, and when the system tells no state. |
| T-UNX-254 | `late_images.py` of the hardware suite, on calculated rows at 120 fps: lost images with and with no gap in the number, late images, a gap that is not a whole number of periods, 40 late images in a row, rows with no stamp, the times with the screen on and off, a recording that stays. | The corrected numbers are the true ones, and only the images that came late count. A camera whose numbers are not certain is left out, with the reason. One recording that nobody can read does not stop the table. |
| T-UNX-147 | fake, pure: `corrupt.py` (4.3.3 step 6) [D1VF 1]. The size patterns of the corrupt images of two runs on a USB hub, with the marks set by hand; an image in 2, 3 and 5 pieces; a flagged whole image; an image with no end, with no start, with neither; an empty buffer and a buffer of fill bytes, each with and with no open image; two whole images 1 ms apart. The last 10 s of the counts. | 12 and 38 corrupt images. One number for each image, none for a piece. The fill bytes get none; an empty buffer with no open image gets one. An image with no end and directly after it one with no start get one number: this is the known limit (10.1), not a wish. |
| T-UNX-148 | fake, pure, fixed seed: a fuzz of `corrupt.py`. The faults are on USB packets, and a small model of the kernel makes the buffers: split images, and lost packets in groups of 1, 8 and 40; `nodrop` 1 and 0; 30, 60, 120 and 200 fps. | No image has two numbers. An image with a buffer and no number is only the known limit of 10.1. With no fault, also with `sequence` gaps, each buffer has its number. |
| T-UNX-149 | fake: `V4L2Source` with split images. (1) The pieces of the first image come 1604 ms after it, at the open and after a resume. (2) No start mark ever. (3) Images in 3 pieces and in 5. (4) A gap at a piece. (5) A gap among the late pieces of the first image. (6) 20 split images with metadata for each piece. | (1) They are dropped and count in `first_frames_dropped`. (2) `first-frame-timeout`. (3) One frame with one number for each image, no false gap, the two counts, and each piece in `frame_log`; a piece makes no interval. (4) The next delivered frame has the `discontinuity`, and only that one. (5) `sequence_gaps` stays 0. (6) Each frame has its stamp, and no piece is in `pts_frames` or `pts_missing`. |
| T-UNX-151 | `capture_timing`, `alone`: two cameras through the app and a recording, at 30 and 120 fps. One camera has a split image, a cut image, two split images, a split and a cut one; then a camera that is behind gets a split image; then an image that the driver dropped (`nodrop=0`); then a camera that is 1 % fast. | One corrupt image is one `missing` row, and the good rows of the two cameras keep their distance in images. A camera that is behind loses at most one good image and is not further behind. The recorded JPEG names its image. At 120 fps, an image that a busy machine replaced does not count: its number tells it. At 30 fps, no image may be replaced for this reason. When the camera with no fault lost an image after the first 10 rows at 30 fps, the machine was late. The test does not judge that take and makes a new one, at most 3 in all. With no such take, it fails. It judges a take with no such loss one time. For the same reason, the test checks "at most one good image" only at 30 fps, not at 120 fps. A dropped image moves the camera by one row: this is the known behaviour, not a wish. The 1 % fast camera stays within two periods. A row where the other camera lost an image, because the machine was late, does not count. |
| T-UNX-152 | `capture_timing`: one camera at 30 fps with 10 % split images, in Manual and in Auto. | The start-up check and the opening check pass: it is not refused as too fast. |
| T-UNX-155 | fake, `alone`, real processes ([cert 9.3.2] rule 4). The main process of a quick check is killed: in the take, when the video file has images; before the open; in the open, between the start of the metadata node and the RECORD priority; and in the start, after the set of the exposure. In the last three cases the camera process waits until the session child is gone. In the last case the exposure was manual before the open. | The session child ends within 3 s. The camera process ends by itself, with a normal exit. Its camera closes less than 9 s after the kill, so the kill flag ended it and not the heartbeat. Before the open: no node is opened. Else the controls are as before the open, no node streams, no handle is open, and another program can take the RECORD priority. In the take: the camera process ends its files first, and the CSV file has its `# end` line. On Linux the camera process has its own descriptor of the shared values after the end of the session child. |
| T-UNX-156 | fake: a stop that comes while the loop makes its source, before the open ([cert 9.3.2] rule 4). The stop is the kill flag, the flag of the group, the flag of the camera, or a lost heartbeat. | The V4L2 source sends no call to a node, also not in its close. The loop ends. Only the lost heartbeat gives a failure, with its reason. Without the read of the stop just before the open, this test fails. |
| T-UNX-157 | fake: a stop in a reopen of the V4L2 source, after focus 60 and a manual gain ([W 11.5.3] item 6). The stop comes before the close of the old stream, at the end of that close, or in the new open. | Before the close, and at its end: no node is opened again. Before the close, and in the new open: the exposure mode, auto focus and auto gain are as before the first open, and the record is empty. At the end of the close: auto focus and auto gain stay off, and the record names both. No handle stays open. |
| T-UNX-166 | fake, pure, fixed seed: `corrupt.py`, `stamps.py` and `clock.py` with random PTS and SCR values in corrupt buffers (4.3.9 item 3) [56DX]. (1) 3, 30 and 86 of 1000 images, at 30 and 120 fps, with and with no flagged buffers (`nodrop=0`). (2) The saved pattern of one start behind the hub: 63 of 750 images. (3) Each form of a corrupt image before the first fit. (4) A camera with no end mark in each image. (5) More than half of the images with the error flag, and a split image whose later piece has it. (6) A full metadata buffer of a good image. | (1) to (3) and (5) After the first fit, each good image has a stamp, 1 ms or less from the truth; the first fit is late only by the corrupt images before it; no random pair comes to the model. (4) The pairs and the stamps are the same as for a camera with the end marks. (6) Its pair feeds the model. |
| T-UNX-167 | fake, pure, fixed seed: `clock.py`, the limit for late pairs (4.3.9 item 3) [56DX]. (1) 86 of 1000 pairs random after the first fit, for 70 s at 30 and 120 fps. (2) A pair 1 ms below and above the limit. (3) The clock of the camera jumps by 3 s and by 60 ms, to each side. (4) Early and late pairs in turn. (5) The machine stops for 0.9 s. (6) A wrong pair before the first fit. | (1) and (5) Each stamp is 1 ms or less from the truth. (2) Used, and not used. (3) and (4) After 30 pairs the model starts again; after a jump it then gives right stamps. (6) Right stamps after 4 s. |
| T-UNX-168 | fake: `V4L2Source` with flagged images, split images and cut images with no flag, each with random PTS and SCR values, before and after the first fit; a camera with no end mark in each image, whose first image has the flag [56DX]. | The kind `camera`; `clock_pairs_rejected` 0; each good image after the first fit has its stamp within 1 ms; an image with the flag has no time. |
| T-UNX-139 | fake: the V4L2 source, and a take through the app with a scripted source. The kind of time in a recording ([recorder.md](recorder.md) 7.8) [ADR-D4FK](../decisions/entries/D4FK-the-kind-of-time-of-a-frame-goes-with-the-frame.md): an open with metadata, an open with no metadata node, and a take whose frames have the kind `camera`, `driver`, no sample time, or a sample time with no kind. | Each frame has the `ts_kind` of its time in `sample_source`: None before the decision, then `camera` or `driver`. Each row of the sidecar has the flag 32 for `camera`, 64 for `driver`, and neither for no sample time and for a time with no kind. No line `# sample_time`. |
| T-UNX-137 | `camera_hardware`, Linux only. The guard of `camera_guard.py` lets it open only the cameras that are plugged in at its start and not held [GS8Q 2]. A held name that matches no camera refuses the run. It does not start when `SKELLYCAM_HARDWARE_OPEN_KIYO_PRO` is set: only T-UNX-135 opens the Razer Kiyo Pro. The recording proof [73SV 6]: each real camera that is plugged in and not held, in one group through the app with `SKELLYCAM_LINUX_CAPTURE=v4l2`, at 1280x720 and 30 fps. A camera that is not `ready` is recorded in the result; the group is then closed and applied again with the cameras that were `ready`. Then a recording of 60 s (`SKELLYCAM_HARDWARE_RECORD_S`) into the folder `SKELLYCAM_HARDWARE_RECORD_DIR`, the stop, and the close of the group. | Each camera of the recording is `recording` to the stop. Its sidecar has no `missing` row, and its diagnostics have no `sequence` gap. The gaps of `source_frame_number` in its sidecar are not more than its `replaced_count` [W 2.1]: the gate of the group takes the frames at the rate of the slowest camera, so a faster camera has replaced frames. With the kind `camera`, each row has a `sample_ns`, but for at most `pts_missing` + `pts_out_of_window` rows. With the kind `driver`, the reason is one of 4.3.9 and each row has a `sample_ns`. Each row with a `sample_ns` has the flag of the `ts_kind` of the camera (32 or 64, [recorder.md](recorder.md) 7.8), and each other row has neither. The restore passed, and `usb_alt_left` is 0. The test records the result of each camera. |
| T-UNX-135 | `camera_hardware`, Linux only. The guard of `camera_guard.py` lets it open only the cameras that are plugged in at its start and not held [GS8Q 2]. A held name that matches no camera refuses the run. With `SKELLYCAM_HARDWARE_OPEN_KIYO_PRO` (its USB id), it opens the Razer Kiyo Pro only, at 1280x720 and 30 fps [37MS 7]. One real camera through the app with `SKELLYCAM_LINUX_CAPTURE=v4l2`: the native detection, an apply at the first mode, 3 s of frames. | `backend` `v4l2`; the state `ready` or `too_slow`; the format MJPG with no JPEG encoder; the exposure control present and manual. It records the status. |
| T-UNX-134 | `select_capture_source()` on Linux: no setting; `opencv`; `v4l2`; another value; the same on Windows. | `opencv`, `opencv`, `v4l2`; an error that names the allowed values; Windows ignores the setting. With `v4l2`, `create_capture_source` builds a `V4L2Source`, and `detect_available_cameras` calls the native detection. |
| T-UNX-30 | `abi.py` built from the ABI descriptions of 32-bit arm (pointer and `long` 4 bytes, 64-bit alignment 8) and i386 (alignment 4); detection with `abi()` `x32`; ILP32 with `kernel_release()` 5.4 and 5.6. | `v4l2_buffer` 80 and 76 bytes, `VIDIOC_DQBUF` 0xC0505611 and 0xC04C5611, `timestamp` two 64-bit integers; x32 and ILP32 on 5.4: `backend-missing` and the OpenCV source; ILP32 on 5.6: native. |

### 6.4 macOS fake tests (step 7b)

| ID | Counterpart | What it does | Pass criterion |
|---|---|---|---|
| T-UNX-31 | T-UNX-04 | Detection: a C922, two identical cameras on two ports, a built-in camera, a virtual camera, a camera with `'420v'` formats only. | Five cameras; the virtual one `virtual: true`; VID and PID parsed; two different `camera_id` values for the identical cameras; the `'420v'` camera with `supported_modes = []` and `modes_read: true`; `id_source` `unique-id`. |
| T-UNX-32 | T-UNX-12 | Each event of table 4.4.8, by AVError name. | The code, the stage and the reason of the table; `native_code` the `NSError` code, `native_domain` `nserror`. |
| T-UNX-33 | — | Permission `notDetermined`, `denied`, `restricted`, `authorized`. | `no-permission` with the status for the first three, before any device call; `tcc` `not-determined`, `denied`, `restricted`, `granted`; no `requestAccess` call. |
| T-UNX-34 | T-UNX-10 | Open: spy the call order. | `beginConfiguration`, `addInput`, `addOutput`, lock, `activeFormat`, both durations, `commitConfiguration`, `startRunning`, unlock; controls read before any set. |
| T-UNX-35 | T-UNX-05, T-UNX-11 | Mode lists and read-backs: fixed ranges 1/30, 1001/30000, 1/60; a range 1 to 60 fps; a read-back of the duration that differs. | Exact `fps_num`/`fps_den`; the 1 to 60 fps range offers 29.97, 30 and 60, and a 30 request sets the duration 1/30; the differing read-back gives `no-mode`. |
| T-UNX-36 | — | Variants: (1) `empty` gives JPEG blocks; (2) `empty` gives decoded, `dmb1` gives JPEG; (3) both decoded. | (1) `delivered` `jpeg`, `video_settings` `empty`; (2) `jpeg`, `dmb1`, and the restart takes the lock again across `startRunning`; (3) `no-native-jpeg`, stage `start stream`. |
| T-UNX-37 | T-UNX-16 | 300 samples with PTS on the host clock 3 ms before arrival; then a sync clock that is not the host clock; then one sample 1 ms after arrival. | `sample_ns` from `to_host_ns`; with the other clock the PTS goes through `CMSyncConvertTime` and is kept, `clock` `device`; `later_than_arrival` 1, then `NO_SAMPLE_NS`. |
| T-UNX-38 | T-UNX-15 | A drop callback at sample 100; a sequence gap at sample 200; a layer with no sequence numbers. | The next frames have `discontinuity`; `drops_reported` 1; `sequence_gaps` 1; with no numbers `sequence_available` false. |
| T-UNX-39 | — | The format of the samples changes to 640x480 at sample 50. | `format-changed`, stage `streaming`; `format_changes` 1. |
| T-UNX-40 | T-UNX-21, T-UNX-22 | Routes with no evidence: A1 present and settable; A1 absent, A3 present; only A2 in EV; only A2 in seconds; none; a set that is ignored; lock supported and not supported. | A1, A3 and A2 used in that order, each marked unproven; EV: 8 evenly spaced points, -7 sets the sixth; seconds: -7 sets `2^-7` s; none: no exposure control, warning `no_manual_exposure`, no search, the camera opens inside certify [U] (outside certify: T-UNX-119); ignored: `control-failed`, the camera keeps its state; the AVFoundation mode is locked only when supported. |
| T-UNX-41 | T-UNX-07 | `camera_id` inputs: `uniqueID` in mixed case; two identical cameras on two ports. | `avf:` plus the lower-case `uniqueID`; two IDs; the hash function of today. |
| T-UNX-42 | T-UNX-08 | A forced duplicate `camera_id`. | Refused with an error that names both devices [W D13]. |
| T-UNX-43 | T-UNX-09 | Detection where `devices()` hangs. | The detection child ends within 5 s + 2 s with `hung`; the main process runs on. |
| T-UNX-44 | T-UNX-17 | Samples 0 to 4 arrive before the first `read_frame`. | Frame 4; `replaced_count` 4. |
| T-UNX-45 | T-UNX-18 | `capture_timing`. No sample for 6 s after 10 samples (virtual clock). | `dead` 2.0 to 2.25 s after the last arrival. |
| T-UNX-46 | T-UNX-19 | The removal notification at sample 50; an `AVErrorDeviceNotConnected` runtime error. | `dead` at once, `device-removed`, both cases. |
| T-UNX-47 | T-UNX-23 | A camera in Auto through `AVFoundationSource` and the search of [req 1.3], on route A1 and on route A2 in EV, a brightness model; then a close with exposure `fcam` 1 before the open. | Each value of the search is a manual set on the route, on its scale; `fcam` = 1 for exposure is never set during the open; the restore at the close sets it again. |
| T-UNX-48 | T-UNX-24 | Gain, focus, focus auto through CoreMediaIO; a camera with no focus; white balance and power line read. | Set and read back; focus absent gives `present: false` and the text of [W 11.5]; white balance and power line get no set call. |
| T-UNX-49 | T-UNX-25 | A CoreMediaIO call hangs on the control thread while two fake cameras are `ready`. | Stage `streaming`, `hung`, hard end; the other camera has no gap above 100 ms. |
| T-UNX-50 | T-UNX-26 | `stopRunning` hangs at the close; `startRunning` hangs at the open. | `hung`, stages `close` and `start stream`; hard end within 5 s + 2 s. |
| T-UNX-51 | T-UNX-27 | The close order with the restore on (default) and off; a failed restore. | Observers removed, delegate nil, restore (each changed control back on its route, read back), `stopRunning`, input and output removed; setting 0: no restore; a failed restore gives `restore_ok` false and `restore_failed` 1, is logged, and the close goes on. |
| T-UNX-52 | T-UNX-28 | `diagnostics()` after 100 samples, with effect flags set. | Every key of 4.6.2 with its type; `tcc`, the effect keys, `edge_light` null, `sync_clock_is_host`; no value matches a `uniqueID` or a name. |
| T-UNX-53 | T-UNX-29 | Three `AVFoundationSource` cameras over the fake through the shared loop, 30 s of virtual time. | As T-UNX-29. |
| T-UNX-54 | T-UNX-06 | Detection with a fake USB link lookup of [req 3.4] (its own tests: T-REQ-51). | `CameraDeviceInfo.usb_link` is the lookup value; `usb_alt` is null. |
| T-UNX-55 | — | The delegate raises inside the copy. | The error marker; `read_frame` raises `CaptureFailure` with `stream-error`; nothing raises into the layer. |
| T-UNX-56 | T-UNX-30 | Detection with `macos_version()` 12.2. | The native backend is missing; the OpenCV source is chosen [U]. |
| T-UNX-57 | — | `PyObjCLayer` construction order with a stand-in of the frameworks. | `kCMIOHardwarePropertyRunLoop` is set to NULL before any other CoreMediaIO call (M-7). |
| T-UNX-58 | T-UNX-20 | Permission `authorized`, but no sample ever arrives. | `first-frame-timeout`; `tcc` `granted`; the diagnostics show `t_first_frame_ms` null. |
| T-UNX-59 | — | `PyObjCLayer` parameters with the fake: each `videoSettings` variant of 4.4.10 and each CoreMediaIO form (`native`, `absolute`, `native-data`, `tune`, `mode`). | The layer accepts each one and records its call; `AVFoundationSource` passes only `empty`, `dmb1`, the form of the chosen route of each control, `mode` and the lock; never `tune`. |
| T-UNX-60 | T-UNX-21 | Routes with evidence: a local full row says `cmio-native-data` `works` for exposure while the shipped file says `cmio-native` works on three models; only shipped rows where `cmio-native` works on three models and `cmio-absolute` on one; a row where each route of exposure is `no`; a row where the only route is `unproven`; a row whose native values are proven 100 µs; inside certify with the same rows. | The local row wins (`cmio-native-data`); else the route of most models (`cmio-native`); each route `no`: the control is absent; `unproven` only: the control is offered on that route; proven 100 µs: the map of A-18 (-7 sets 78) and `exposure_unit` `100us`; inside certify: the fixed order A1, A3, A2, whatever the rows say. |

Parity [U]: Linux has 30 fake tests and macOS 31 (with T-UNX-90 of 6.6). T-UNX-01 to T-UNX-03 (the
binary layout) and T-UNX-20 (`EINTR`) have no macOS counterpart: macOS has no ioctl layer. T-UNX-33,
T-UNX-36, T-UNX-39, T-UNX-55, T-UNX-57, T-UNX-59 and T-UNX-90 have no Linux counterpart: they test
facts of macOS only.

### 6.5 Shared and Windows tests (step 7s)

| ID | Kind | What it does | Pass criterion |
|---|---|---|---|
| T-UNX-61 | fake | The source of an open in the main process (L9) for each `sys.platform` with the settings unset, valid and wrong; inside certify; a system that is on and a system that is off; on a system that is on: a group of models with no row, a group with a camera of a model with `turn_on` `fail`, a model whose exposure route is `unproven`; `select_capture_source()` in a camera process. | The table of states of 4.9; a system that is off gives OpenCV for each camera; on a system that is on, each camera is native, the model with no row [J83M 8] and the model with `fail` included [YR30 1, 2]; the `unproven` route is native with the exposure control; certify always gets the native source; a wrong setting gives an error that names the values; `select_capture_source()` reads only the setting and opens no file; Windows unchanged. |
| T-UNX-62 | fake | `camera_checks.py` with a fake file of the form of [cert 2.5] (certify owns the writer and its tests, T-CERT-41); a broken file; a file with an unknown field; a row with `turn_on` `not-run`. | The main process reads `turn_on`, `turn_on_utc` and the routes of each row, and the `systems` rows, `state` and `report_utc` of the shipped file; the `not-run` row changes no result; a broken file reads as no row with a log line; no camera process reads the file; nothing writes it. |
| T-UNX-63 | fake | Read `pyproject.toml` and `uv.lock`. | The PyObjC pins of 7.2 with `==` and the marker `sys_platform == "darwin"` [U]; no new Linux dependency; locked at the same versions. |
| T-UNX-64 | fake | `CaptureFailure` across a process boundary; each code of 4.6.3; each row of the two code tables of 4.6.3 that a fake can reach (the loop sites, `modes.py`, `opencv_source.py`, `_give_up`, `_mark_ended`, the stuck writer); a failure with no code at each stage. | `code` survives pickling; the failure object has `code`; each site gives the code of its row; no code gives `open-failed` before streaming and `stream-error` after. |
| T-UNX-65 | fake | `exposure_units` for each v from -14 to -2 with ranges (3, 2047, 1) and (1, 5000, 1); the macOS scales of 4.4.6: seconds, proven 100 µs, EV over (-4, 4), native over (1, 1000). | The table of A-18; the clamp; the read-back; `floor(x + 0.5)`; seconds `2^v`; EV and native: 8 ordered points, -12 at the low end. |
| T-UNX-66 | fake | `no-native-jpeg` at a native open in a group of two cameras on a system that is on; the next open of the group; the same with the setting; inside certify. | System on: that camera `failed` with `no-native-jpeg`, no OpenCV open of it, the other camera stays native and `ready`, no row [YR30 2, 3]; the next open tries it native again; setting and certify: `failed`, no row. |
| T-UNX-67 | fake | On a system that is on (4.9): a shipped `cameras` row `known-bad` for a model and the native backend, with a camera of that model selected. | Each camera of the group is native; the camera of that model gets its try and shows its limits [YR30 1, 2]. |
| T-UNX-68 | fake | "Apply again" for a camera whose old process is still alive. | `previous-process-alive`, stage `open`; no open of the camera. |
| T-UNX-69 | fake | The source parts of 4.5 (the camera requests spec owns the tests of the search, T-REQ-01, 06, 12, 19, 41): a native camera with no manual exposure at open inside certify; a changed config for a camera in `adjusting`; a start-up rate failure of a camera in Manual. | The camera with no manual exposure opens with the warning `no_manual_exposure` and never enters `adjusting`; the changed config gets 409; the reason has the form of [req 1.5a], with `declared_fps` and `measured_fps`. |
| T-UNX-70 | fake | A fake source and the OpenCV fake in real camera processes: `CameraStatus.serialize()`, the `app_state` message, `CameraGroup.diagnostics(camera_id)` and `CameraGroupManager.diagnostics()`; a fake whose dict has 64 `frame_log` rows and 60 hash keys; a fake whose dict is over 32 KiB. | A new dict comes each second through the topic `TopicTypes.DIAGNOSTICS` (4.2 item 2); `serialize()` and `app_state` hold only the counter subset, with no `frame_log` and no hash key; the accessors return the full newest dict; the 64-row dict is under 32 KiB and arrives whole; the dict over the limit is not sent and gives one log line; `CameraStatus.info` holds no diagnostics; no diagnostics message goes into `finished`; the OpenCV dict has `backend` `opencv` and null for every other source key. |
| T-UNX-71 | fake | MJPG passthrough with the fake source; the OpenCV fake (re-encode); a BGR ring on. | `encoded_by_skellycam` 0 and the frame count; `decoded_by_skellycam` counts the decode stage. The test reads the close dict, which holds the decode count after the stop of the decode stage (T-UNX-111). |
| T-UNX-72 | fake | D-11: a camera reaches `ready`, gets a live change that ends in `ready` again, then records; one camera sends no DHT. | 30 hashes after the first `ready` with their `source_frame_number`; the live change does not replace them; a new set at the record start; each hash equals the SHA-256 of the ring slot and of the MKV block of that frame; no warm-up frame is hashed; `dht_inserted` counts the DHT camera. |
| T-UNX-73 | fake | Inside certify: the OpenCV block of [cert 10.8] on Linux with a native detection result, on macOS with a device order; outside certify: a system that is `off`, and the setting `opencv`. | Inside certify: Linux `cv2.VideoCapture('/dev/videoN', CAP_V4L2)` of the detected node, macOS the index of the matching `uniqueID`; outside certify: no native detection runs, the OpenCV detection, the open and the `camera_id` of today, and the native fields of `CameraDeviceInfo` are null (4.2 items 7 to 9). |
| T-UNX-74 | fake | Detection with an evidence file and a local record, on a system that is `on`. | `evidence`, `checked`, `id_source`, `has_serial`, `backend`, `usb_link` in `CameraDeviceInfo`; `system_evidence` in the status. |
| T-UNX-75 | fake | `capture_timing`. Three fake cameras (pull sources, as the OpenCV source) in real camera processes: the process of one is suspended with `psutil` `suspend()` (it cannot run a loop pass then); a second camera is `waiting`; then the group is in the internal pause of a record start; then a take whose writer of one camera is held for 4 s with progress and then for 4 s with no progress (scaled stall limit); then a reopen by a size change whose close takes 3 s; then the OpenCV fake streams for 10 s. | The main process removes the suspended camera from the gate and ends it 2.5 to 3.0 s after its last loop pass, `dead` with `stalled`; the `waiting` camera, the internal pause, the writer waits, the slow close of the reopen and the OpenCV fake trip nothing; the held writer ends by the rule of recorder.md 5.3, not by this watch; the third camera has no gap longer than 3.0 s (4.10). |
| T-UNX-109 | fake | `capture_timing`. The order of the two stall rules with a real camera loop (a THREAD worker on the virtual clock), Q892 [ADR-N2VE](../decisions/entries/N2VE-decisions-of-the-user-on-the-ci-triage-and-the-stall-watch-code.md): one fake camera `ready`; a reopen by a size change; the fake stops its frames at the first read in `waiting` after that open, the pass that attaches the new rings; the attach takes 0.6 s of clock time, so the count after it (4PPS item 10) decides; the watch of the group runs a round each 0.1 s of the same clock and reads that clock [ADR-CM9S](../decisions/entries/CM9S-choices-of-the-clean-ups-lane.md) 3. | The camera ends `dead` with `{stage: "streaming", reason: "no frame for 2 s", code: "stalled"}`, the in-process rule, not the watch; the watch made at least 15 rounds in the 2 s after the stop (4.10). |
| T-UNX-110 | fake | `capture_timing`. F1, F5 of the review of 2026-11-20, Q1002 [ADR-QM1F](../decisions/entries/QM1F-decision-of-the-user-on-the-bound-of-the-trip-during-a-take.md): two fake cameras in real camera processes record; the process of one is suspended with `psutil` `suspend()`; 1.5 s after it ended, the take stops. Two cases: a normal writer; the writer thread of each camera waits 0.1 s before each item (a slow disk), so the drain of the live camera takes seconds. | The watch ends the suspended process within 1.5 s of the trip. The stop returns 200. Its bounds measure the part of the dead camera only, not the drain of the live writer: each of three parts is less than 1 s (the grace of [recorder.md](recorder.md) 8.1 step 4) plus a margin: the stop start to the return of the dead join; the stop start to the result of the live camera, minus its `end_ms` (the drain); the later of that result and the dead join to the return of the stop; the margin is 1.5 s ([ADR-JY8E](../decisions/entries/JY8E-choices-of-the-bound-of-the-trip-during-a-take.md)). The test writes the 1 s as a number, not as `GIVE_UP_AFTER_EXIT_S`: a change of that constant fails it only when the grace becomes longer than a bound. A failure gives the stop time, the three parts, and the queue high-water and `end_ms` of the live writer. The rows of the dead camera after its last frame are `missing` to the stop; one `camera_dead` warning gives the reason of the watch. In the slow case the result of the live camera comes more than 2 s after the stop starts; that check needs the fake camera at about 25 frames a second or more. |
| T-UNX-111 | fake | Q1176 [ADR-0TSX](../decisions/entries/0TSX-decision-of-the-user-on-the-order-of-the-close-dict-q1176.md): one fake camera with a BGR ring; the decode stage holds a frame that it took, through the failure dict and the close of the source; only the start of `DecodeStage.stop` releases it; then a stall. | The close dict (`t_close_ms` set) has `decoded_by_skellycam` equal to the count of the `cv2.imdecode` spy. |
| T-UNX-112 | fake | Q1176 [ADR-0TSX](../decisions/entries/0TSX-decision-of-the-user-on-the-order-of-the-close-dict-q1176.md): two fake cameras record; one has a BGR ring and stalls during the take (D38); then the take stops. Two cases: no hold; the decode stage of that camera holds a frame until the start of `DecodeStage.stop`. Also a hand-built loop whose `source.close` raises a hung failure. | In the camera that stalled, in this order: `RECORDING_FINISHED` is published, `source.close` returns, `DecodeStage.stop` starts, the close dict is published. The sidecar of each camera has the frame count of the take. The hung close: no close dict; the order is the close, the failure, the end state, the stop of the decode stage, `hard_end`. |
| T-UNX-113 | fake | `camera_checks.system_state` [J83M 4 to 6] [YR30 1, 8] [FS8V 1]: each row of the table of states of 4.9 with fake rows: inside certify with the setting `opencv`; the environment setting, the UI setting (`capture_choice.json`), both, a damaged `capture_choice.json`; a shipped `known-bad` row alone, and with a local full pass; a newest judged quick `pipeline` row with `fail` beside an older full pass, then a newer quick pass; a full `pipeline` row with `turn_on` `fail`, then a newer quick pass; a full run whose system checks pass and whose `pipeline:gate` is `fail`, then a newer quick pass; a full run with no model that passed, then a quick pass of a model that it did not include, with and without a shipped `verified` row, and a quick pass of a model that it included; a full run where one of four models fails; a later `pipeline` row with `not-run`; a shipped `verified` row with a quick run whose only camera fails, with and without an earlier passing model; a shipped `no-model-passed` row; a shipped `verified` row with no local run; no row; another OS key, ABI or backend; rows of OS key 6.8 on kernel 6.11. | The reason, the state and the `level` of 4.9 for each case; certify is `on` with the setting; the environment setting wins over the UI setting; the damaged file counts as off with one log line; the local full pass wins over `known-bad`; the quick pass ends the quick `failed-locally` but not the full one; the `pipeline:gate` `fail` gives `failed-locally` until a full pass; the quick pass of the new model gives `verified-and-quick` with the `verified` row and leaves `no-model-passed` without it; the quick pass of an included model leaves `no-model-passed`; one failing model of four leaves `local-full`; the `not-run` row changes nothing; the quick run with the only camera failing gives `no-model-passed`, and with an earlier passing model `verified-and-quick`; another key gives `unchecked`; kernel 6.11 ignores the 6.8 rows. |
| T-UNX-114 | - | Retired in round 4 of [FS8V 1]: the records of failing models are gone [YR30 3]. | - |
| T-UNX-115 | fake | What a camera failure does [YR30 2 to 4, 7]: in a native group of three fake cameras (the fake source marked native, through the `source_factory` of the test), one camera fails before `ready` with each code of the failure table of 4.9; a failed exposure set at the open; a failed focus set. | Each row gives its result and its text; no OpenCV open; the other two cameras stay native and `ready`; the exposure failure fails the camera with `control-failed`; the focus failure gives only the warning `control_change_failed`; no failure writes a file. The 60 fps case of YR30 rule 10 is a test of the lane of YR30 rule 11. |
| T-UNX-116 | - | Retired in round 4 of [FS8V 1]: no failing model changes the source of a group [YR30 2]. | - |
| T-UNX-117 | fake | A later run [J83M 4] [YR30 1]: a system that is on, a group open; then a newer local quick `pipeline` row with `turn_on` `fail`; in a second case a newer quick row where only a model fails. | The open group keeps its native sources; the first case gives `{"state": "off", "reason": "failed-locally"}` and OpenCV for each camera at the next group creation; the second case leaves the system `on` and each camera native. |
| T-UNX-118 | - | Retired in round 6 of [FS8V 1]: no failure of a camera is recorded [YR30 3]. | - |
| T-UNX-119 | fake | The exposure control [YR30 6]: a `V4L2Source` and an `AVFoundationSource` over the fakes, with an exposure control, and with none, outside certify and inside certify. | With the control: `searches` true, `takes_focus_gain` true, `exposure_range()` given; with none outside certify: `failed` with `no-manual-exposure`, stage `set controls`, no row; with none inside certify: the camera opens with the warning `no_manual_exposure`. |
| T-UNX-120 | fake | A wedge while the camera streams [YR30 3]: a native camera that stalls during a recording; a second stall of the same model in a later recording; a `disk-stall` after the start. | Each stall: `dead` as on Windows [W 8.1, 9.5], the replug message of Windows each time, nothing written; `disk-stall` as on Windows. |
| T-UNX-121 | ui | The app texts of 4.9 and the prompts of [cert 11.4] [J83M 4, 8] [YR30 1]; the UI setting "Use OpenCV for all cameras" (L8): a status with `native_capture` for each reason and each `level`; a camera in `failed_check_models`; a camera that failed with `no-native-jpeg` and with `no-manual-exposure`; a status with `native_capture` null; the setting, then a restart of the server. | Each text of the table of app texts of 4.9 for its case; the setting reaches the server, the state becomes `off`, reason `setting`, and it is still on after the restart; no text for `on` with source `native`, and for null. |
| T-UNX-122 | fake | A wedge as on Windows [YR30 3], on `V4L2Source` and `AVFoundationSource` over the fakes, in the way of the Windows tests of the hold until a replug (T-CAP-265 to T-CAP-268): a camera that hangs at an open; one that stalls while it streams; then a request that names it in `retry_camera_ids` before a replug; a replug; a restart of the app with no replug. Also `first-frame-timeout` alone. | The wedged camera is `dead` with the replug message, and SkellyCam makes no call to it by itself; the retry and the hold follow the Windows rules [W 7.6 items 16 to 19, W 8.3]; after the replug it opens native; after the restart nothing holds it (the hold ends with the server process [W 7.6 item 16]), so the next open tries it; nothing is written to a file. `first-frame-timeout`: `failed` with its error, not `dead`, no control write (no "before" value), and a new try at the next open. |
| T-UNX-123 | fake | The rate at an open [YR30 7]: a native camera in `MANUAL` with `rate-low`; a camera in `AUTO` whose search finds a value; one whose search ends in `too_slow`; one with `rate-high`. | As on Windows: the text "Camera is slow. Try adding more light" for `rate-low` and `too_slow`, the `rate-high` text of [req 1.5a] for `rate-high`; no row in each case; the next open tries each camera again. |
| T-UNX-124 | fake | The handoff of the source (4.9) [FS8V 1], with three fake cameras on a system that is on: (1) a `pipeline` row with `fail` written into the file after the first camera process of a group creation started and before the third; (2) a reopen by a size change, a join and a retry after the state changed; (3) a camera process on Linux and macOS with no given source. | (1) Each camera of that group creation gets the source that the main process chose at its start, and no camera process reads a file; (2) the reopen, the join and the retry use the source of the group creation; the new state applies from the next group creation; (3) the camera process raises an error and makes no choice of its own. |
| T-UNX-125 | fake | A model that failed a certify check [FS8V 1]: a local `full` model row with `turn_on` `fail`; a shipped `failing_models` item. | Both open native at each open and are in `failed_check_models`. |
| T-UNX-76 | windows | `MediaFoundationSource.diagnostics()` with the stand-in interfaces of the Windows tests; a second case with one interval of 150 ms at 30 fps. | Every key of 4.6.2; `id_source` `mf-link`; `native_domain` `hresult`; `clock` `unknown`; `t_*_ms` filled; the second case counts at least one `long_intervals` [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md). |
| T-UNX-77 | windows | Map the HRESULTs of [W 6.7] and `0x800718CF` to codes. | In-use codes give `camera-in-use`; removal codes give `device-removed`; `0x800718CF` gives `usb-bandwidth`; `0x80004005` gives `open-failed` at open and `stream-error` in streaming. |
| T-UNX-78 | windows | The restore of the Media Foundation source at the close, with stand-in control interfaces. | Each changed control is set back to its "before" value and flags before the flush, and read back; on by default. |
| T-UNX-150 | windows | `MediaFoundationSource` with stand-ins that give a frame with no end mark and a frame with no start mark (4.6.2) [D1VF 4]. | `corrupt_images` 2 and `corrupt_pieces` 1. Each frame keeps its number, and `corrupt` of each frame is false. `test_corrupt.py` checks the same counts with no COM on each system. |
| T-UNX-91 | fake | A fake camera that keeps its controls between opens, auto -6 before the first open; it opens in `MANUAL -7`, and its loop fails (no restore); then "apply again", and in a second case a group close and a new group; in a third case the camera rounds: after a reopen it reads manual -6 (one step from -7). | The camera holds manual -7 after the failure and after the group close; the next open has `exposure_before` auto -6, and its close restores auto -6, `restore_ok` true (4.7) [ADR-NYT6](../decisions/entries/NYT6-choices-of-fix-lane-2.md); the camera that rounds also gets auto -6 back; a fourth case: the camera that rounds is slow (25 fps) at that open, which still runs the normal rate check, fails with `rate-low` and restores auto -6 [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md). |
| T-UNX-92 | fake | `ControlRestore` with a record: open 1 sets manual -7 and gets no restore; (a) the camera still holds -7; (b) another program set manual -3; (c) a record whose `before` has a control that is not in `names`; (d) the camera reads one step from -7 (-6 or -8) with the step 1, and with no step; (e) it reads two steps from -7. | (a) The close of open 2 restores auto -6; (b) it restores -3; the record is empty after each; (c) that control keeps the value that the camera reads; (d) with the step: auto -6, with no step: the value that the camera reads; (e) the value that the camera reads (4.7) [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md). |
| T-UNX-93 | fake | A frame decision with no take (first frame -1) while another thread holds the lock of the last frame. | It returns "no record, no finish" in under 0.2 s and starts no stretch with no lock (4.10). |
| T-UNX-94 | fake | `CameraManager.close()` with a camera process that cannot be killed and a camera with a restore record. | The close raises; `restore_records` holds the record of that camera (4.7). |
| T-UNX-95 | fake | A camera whose exposure the open set and whose loop then fails: with `rate-low` (the start-up rate check), with `not-ready`, and with `stalled` (the stall rule of [W 9.5]). | `rate-low` and `not-ready`: the close restores the "before" values, `restore_ok` true; `stalled`: no set at the close, `restore_ok` null (4.7) [ADR-Z7F3](../decisions/entries/Z7F3-choices-of-fix-lane-3.md). |
| T-UNX-96 | fake | A camera in auto -6 opens in MANUAL -7 with a restore folder; it stalls (no restore); its server goes (a new `CameraGroupManager` with the same folder and the same camera); the new server opens it and closes it. | The file `<key>.json` exists after the first set, with `version` 1, the USB IDs and no path; the second close restores auto -6; the file is gone (4.7.1) [ADR-HQE5](../decisions/entries/HQE5-choices-of-fix-lane-4.md). |
| T-UNX-97 | fake | The file of a camera holds bytes that are not JSON; JSON of another `version`; a record of the right shape with a wrong type (`"set": {"exposure": [false, "-4"]}`), an unknown control name, and a "before" value outside the range of the camera; a file of a later `version`. | The open and the close have no error, and the camera is `ready`; one log line; a damaged file is removed and a later version stays; no restore of a value of the file (4.7.1). |
| T-UNX-98 | fake | Two cameras of one model (the same USB IDs), each with its own entry of other "before" values; a new server opens both and closes them. An entry whose USB IDs differ from the camera with its key. The identity input of a Linux camera with and without a port text, and of a camera with no stable input. | Each camera restores its own "before" values; the entry with other USB IDs is dropped; the Linux input is the `restore_text` of the detection, never `/dev/video<n>`; a camera with no stable input has no file (4.7.1). |
| T-UNX-99 | fake | A camera whose entry is used; its close restores with no failure. | The file is gone after the close; a later group creates no file before a set (4.7.1). |
| T-UNX-100 | fake | The camera reads a manual value two steps from the value of the entry at the open of the new server. | The entry is dropped: the file is gone, and the close does not set the "before" value of the entry (4.7, 4.7.1). |
| T-UNX-101 | fake | The salt, the folder and the camera process: a salt that is missing or damaged; a temporary file of a process that does not run; a folder that cannot be written; the folder that the server of the app gets; a camera process (PROCESS workers) that writes its file and is then killed. | A new salt and no old entry used; the temporary file is removed; the open is `ready` with one log line; `get_or_create_camera_group_manager` gives `default_folder()`; the file of the killed process stays with the values of before (4.7.1). |
| T-UNX-79 | fake | `capture_timing`. A paused camera process with `V4L2Source` and with `AVFoundationSource` over the fakes, 10 s. | Process CPU under 2 % of one core (the rule of T-CAP-49). Not calibrated on a hosted runner: a failure is recorded and the user decides [A]. |

### 6.6 Runner and build tests

| ID | Kind | What it does | Pass criterion |
|---|---|---|---|
| T-UNX-80 | linux-runner | Import `v4l2`; detection with the real `V4L2System`. | A list (empty with no camera); no exception. |
| T-UNX-81 | linux-runner | `VIDIOC_QUERYCAP` on `/dev/null`. | `OSError` with `ENOTTY`; the map gives `open-failed` with "querycap: ENOTTY". |
| T-UNX-82 | linux-runner | `perf_counter_ns()` against `time.clock_gettime_ns(time.CLOCK_MONOTONIC)`, 1,000 pairs. | Each difference under 1 ms (A-9). |
| T-UNX-83 | vivid | The first vivid capture node with the real system: 60 frames of a format that vivid offers, with the MJPG check off [A]. | Frames arrive; flags monotonic; `sequence` increments by 1; `sample_ns` on the base of T-UNX-82; the close returns. Skipped without vivid. |
| T-UNX-84 | macos-runner | A worker thread calls `NSThread.sleepForTimeInterval_(0.5)`; the main thread counts. | The main thread counts on during the sleep (M-8). |
| T-UNX-85 | macos-runner | `PyObjCLayer()`: frameworks, `macos_version()`, `authorization_status()`, `devices()`. | The status is one of the four values; the list is empty or has no USB camera; no exception. |
| T-UNX-86 | macos-runner | `CMClockGetTime(CMClockGetHostTimeClock())` through `to_host_ns`, against `perf_counter_ns()`, 1,000 pairs. | Each difference under 1 ms (M-9). |
| T-UNX-87 | macos-runner | The CoreMediaIO constants of 4.4.6 and M-7, `CMIOObjectGetPropertyData`, `CMSyncConvertTime`. | Each name exists; setting `kCMIOHardwarePropertyRunLoop` to NULL returns no error. |
| T-UNX-88 | build | On the macOS build jobs: the frozen server runs the native detection only (no camera). | The layer loads; detection returns a list; no missing module. |
| T-UNX-89 | fake | Import each module of `v4l2/` and `avfoundation/` on Windows, Linux and macOS. | Each import passes; no module imports `fcntl`, `mmap`, `objc` or a PyObjC framework at module level (Q 1). |
| T-UNX-90 | fake | macOS: the variant restart of 4.4.3 (`empty` decoded, then `dmb1`), with gain and exposure set before the restart. | After the second `startRunning`, the source sets each control again, in the order of the first start; the read-back follows. |


### 6.7 Certify checks: the hardware tests

The certify spec owns these names; a split of a check there (one row for each test) changes only the
names here.

The hardware validation is a certify run [U]. This table gives the parity with the Windows hardware
tests; it does not repeat the certify spec.

| Assumptions | Certify check [cert 4, 5, 8, 10.2] | Windows test it mirrors |
|---|---|---|
| A-1, A-4, M-1, M-4 | `detect`, `<label>:detect`, `<label>:modes:granted:*` | T-CAP-51, T-CAP-79 |
| A-2, M-2 | `<label>:identity:*` | T-CAP-24, T-CAP-106 |
| A-3, M-3 | `detect` (its count `virtual`) | T-CAP-105 |
| A-5, A-6, A-11, A-12, M-6, M-7 | `<label>:opens`, `<label>:rate`, `<label>:modes:granted:*` | T-CAP-52 |
| A-7, A-8, M-5 | `<label>:native-jpeg:*` | T-CAP-52 |
| A-9, M-9 | `<label>:clock:*` | T-CAP-59 |
| A-10, M-10 | `<label>:sequence`, `<label>:time-gaps` | none (new) |
| A-13, M-8 | `self:hang-100ms:gap` and `self:hang-100ms:hard-end` | T-CAP-82 |
| A-14, M-11, M-12, 4.13 | `<label>:in-use`, `<label>:in-use:other-program`, `<label>:in-use-mid-take`, `probe:camera-holders`, `probe:<model>:hog-mode` (macOS) [cert 20] | T-CAP-56, T-CAP-130 to T-CAP-145 |
| A-15, A-22, M-13 | `group:open`, `group:contention` | none (new) |
| A-16, M-14 | `system:camera-access` | none (new) |
| A-17, A-18, M-15 | `<label>:controls`, `<label>:controls:exposure-scale`, `<label>:auto-off:*`, `<label>:settings-stick:*`, `<label>:exposure:<base>`, `<label>:auto-exposure:*`, `<label>:control:*`, and on macOS the probes `probe:<model>:a1-cmio-native:<control>` to `a10-avf-custom:exposure` [cert 10.7] | T-CAP-57, T-CAP-78 |
| A-19, A-20 | `<label>:settings-stick:*` | T-CAP-57 |
| A-21, M-17 | `<label>:cycles` (it holds the open and close times), `system:kernel` | T-CAP-54 |
| A-22, M-18 | `system:usb` | none (new) |
| A-23, M-19, M-20 | `detect` (`backend-missing`) | T-CAP-46 |
| M-16 | `system:video-effects` | none |
| rates, the generic camera | `<label>:rate`, `<label>:rate:<mode>` | T-CAP-53, T-CAP-54 |
| the group take | `group:take-30` | T-CAP-60 |

### 6.8 Counts

| Kind | Linux | macOS | Each OS or Windows |
|---|---|---|---|
| fake | 88 (T-UNX-01 to 30, 126 to 134, 136, 139 to 141, 147 to 149, 151 to 153, 155 to 157, 161 to 168, 171 to 178, 183, 184, 204 to 219, 240, 241) | 31 (T-UNX-31 to 60, 90) | 41 shared (61 to 75, 79, 89, 91 to 101, 109 to 113, 115, 117, 119, 120, 122 to 125), on Windows, Linux and macOS |
| camera_hardware | 6 (T-UNX-135, 137, 138, 142, 160, 170) | — | — |
| windows | — | — | 4 (76 to 78, 150) |
| ui | — | — | 1 (121), on Windows, Linux and macOS |
| runner, vivid | 4 (80 to 83) | 4 (84 to 87) | — |
| build | — | 1 (88) | — |
| certify | 6.7 | 6.7 | — |

The counts do not hold T-UNX-114, 116 and 118 (retired) and T-UNX-102 to 108 and 143 to 146 (6.9). T-UNX-113, 115, 117, 119 to 125
are not built yet. T-UNX-101 runs on each system, but its case of the POSIX mode bits does not run on Windows
([ADR-F6Y6](../decisions/entries/F6Y6-decisions-of-the-user-on-the-counts-and-the-check-of-windows-capture-and-the-log-clean-up-q1355-to-q1363.md),
Q1360).

### 6.9 Tests of exclusive access (4.13, lands with phase 7)

Accepted on 2026-11-25, with 4.13 (Q813). The counts of 6.8 do not hold these tests yet.

| ID | Kind | What it does | Pass criterion |
|---|---|---|---|
| T-UNX-102 | fake | Linux: an open with and with no metadata node. Another program takes RECORD before the open, or just before step 7a; it has buffers before the open; it changes the size or the rate just before step 7a. `S_PRIORITY` hangs. | One `S_PRIORITY` on the video node, after the `STREAMON` of the metadata node and before `REQBUFS(n)`, then `G_FMT` and `G_PARM`; `priority_record` true; `ts_kind` `camera` with the metadata node. RECORD of another program just before step 7a: `camera-in-use`, stage `open`, `busy_call` `s-priority`, also after the `REQBUFS(0)` of the close gets `EBUSY`. RECORD or buffers of another program before the open: `camera-in-use`, `busy_call` `reqbufs`, and no `S_FMT`. A changed mode: the failure of step 7a. A hang: `hung`. No `STREAMON` of the video node in each failure, and each handle is closed. |
| T-UNX-143 | fake | Linux: the lock while the camera is open, and its end. Another handle on each node sends each call with a priority check; the source sets its controls. A close with and with no bandwidth tries, a failed open, a hang of the close, and a killed process; then an open again. | Each call of the other handles gets `EBUSY`, also for a control that SkellyCam does not offer, and no value changes. The own sets, the read of each second, the camera stamps, the restore and the tries work. The lock ends at the close, at the failed open and at the end of the process. After a hang it stays until the process ends. The next open passes. |
| T-UNX-144 | fake | Linux: `S_PRIORITY` gives `ENOTTY` or `EINVAL`; a driver that is not `uvcvideo`; a USB device with two video streams, and an open of the two; an unplug at `S_PRIORITY`. | The open passes with no failure and with the metadata node; `priority_record` false, and null for the two streams; one log line of 4.13.1 item 2 with the reason. No `S_PRIORITY` for the other driver and for the two streams, and the two streams run at the same time. The unplug fails the open, with no line about the lock. |
| T-UNX-145 | fake | The warning with no lock (4.13.1 item 8), on the loop: changes of the value and of the auto flag; own sets, also one that fails; a failed read; a value that moves at each of 100 reads; then through the app, with `priority_record` false, true and null, an exposure search, and a reopen after a change. | One `control_changed_by_other` and one log line for each control that another program changes. None for a value in auto, for a gain in auto exposure, for an own set, for the search, for a failed read and the good read after it, after the reopen, and with `priority_record` true or null. |
| T-UNX-146 | fake, through the app | Linux: one camera with the lock, and one whose `S_PRIORITY` gives `ENOTTY`. Another handle sets the gain of each. Then a live change of the exposure. | With the lock: `EBUSY`, the gain stays, and no warning. With no lock: the value changes, and the status has one `control_changed_by_other` for the gain. The live change passes in the two cases, and each camera stays `ready`. |
| T-UNX-103 | fake | Not built (Q52). Linux: a take of 10 s. At 4 s the fake gives a value event of `V4L2_CID_EXPOSURE_ABSOLUTE` (manual) as from another handle. Also: a flags-only event of gain after an own set of gain; an own set of `V4L2_CID_EXPOSURE_AUTO`, with the value and flags event on `V4L2_CID_EXPOSURE_ABSOLUTE` 50 ms later; a value event of focus while focus is in auto (a device auto update). | One subscription for each listed control, after `STREAMON`, with no `ALLOW_FEEDBACK` flag; one `control_changed_by_other` warning and one `camera_control_changed` mark at the row after 4 s; the other three events give no warning and no mark; `ctrl_events_other` is 1. |
| T-UNX-104 | fake | Replaced by T-UNX-210 to 219: the reason has no name (Q53) [ADR-02X7](../decisions/entries/02X7-the-name-of-the-program-that-uses-a-camera-on-the-screen-only.md). | - |
| T-UNX-105 | fake | macOS: `isInUseByAnotherApplication` is true before the open. | `camera-in-use`, stage `open`; no `deviceInputWithDevice_error_` call. |
| T-UNX-106 | fake | macOS: the configuration lock: (1) the source opens, streams 5 s and closes; (2) `lockForConfiguration` fails with -11817. | (1) one `lockForConfiguration` before `startRunning`, no `unlockForConfiguration` until the close, then the unlock after the restore; `config_locked` true while open. (2) `camera-in-use`, `busy_call` `lock-config`. |
| T-UNX-107 | fake | macOS: a take of 10 s; the in-use flag goes true at 3 s and false at 6 s. | The take records to the stop; one `camera_shared` warning; one `camera_shared` mark with the rows of 3 s to 6 s and `by=another program`; `in_use_flag_changes` is 2. |
| T-UNX-108 | fake | macOS: the source with no hog-mode evidence, and with a shipped row that says hog mode works for the model. | With no evidence: no set of `kCMIODevicePropertyHogMode`. With the row: the set at the open; a hog mode that another process id holds gives `camera-in-use`. |

The certify checks of [cert 20] are the hardware tests of these rules.

## 7. Dependencies, risks

Each new dependency must be justified [U]. Sections 7.1 and 7.2 justify the dependencies of Linux and macOS.

### 7.1 Linux: no new dependency [A]

| Option | Cost | Choice |
|---|---|---|
| Standard library: `fcntl.ioctl`, `mmap`, `select.poll`, `ctypes` structs (port of linuxlib, 723 lines, with its reference values) | No install, no PyInstaller change, no CI time. About 400 lines of ABI code [NV estimate]. | **Chosen** |
| linuxpy 0.25.0 (GPL-3.0-or-later [K22]) | A dependency that the research never tested, for code the research already has | Rejected |
| v4l2py, pyv4l2 | "Do not take" [R xplat §2.4] | Rejected |

### 7.2 macOS: PyObjC, pinned exactly [U]

```toml
"pyobjc-core==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-Cocoa==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-Quartz==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-CoreAudio==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-CoreMedia==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-AVFoundation==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-CoreMediaIO==13.0; sys_platform == \"darwin\"",
"pyobjc-framework-libdispatch==13.0; sys_platform == \"darwin\"",
```

Quartz and CoreAudio are listed because AVFoundation 13.0 requires them [K21].

| Option | Cost | Choice |
|---|---|---|
| PyObjC 13.0 | cp313 universal2 wheels, about 7.5 MB together [K21]. The frozen app grows by about 8 to 12 MB [NV]. CI install: seconds from the uv cache [NV]. | **Chosen** [U] |
| `ctypes` to the Objective-C runtime | No dependency, but a delegate class made at run time, blocks by hand, and struct returns of `objc_msgSend` per architecture: several hundred lines that nobody tested | Rejected |
| rubicon-objc | A dependency too, with less coverage of CoreMedia and CoreMediaIO [NV] | Rejected |

Whether PyInstaller 6.22.3 collects PyObjC is [NV]; T-UNX-88 finds a gap.

### 7.3 Risks, ranked

1. **No native JPEG through AVFoundation (M-5).** Plan: the camera fails with `no-native-jpeg`; outside
   certify it fails at each open, and the other cameras stay native; only when no tested model passes is the
   system `off`, with OpenCV for each camera (4.9) [YR30 1, 2]; after step 3b the source could encode the decoded samples; the plan of
   2026-11-17 already says "If it does not, macOS stays on decode then re-encode" [R plan §3].
2. **No working control route on macOS (M-15).** Plan: the widest working route of A1, A2 and A3 in
   any unit (4.4.6) [U]; with none, the model fails the turn-on, and outside certify the camera fails with
   `no-manual-exposure` (4.5 item 3) [YR30 6]; certify shows the facts; the endpoint-0 probes show whether a route
   works.
3. **Timestamps not on a usable clock (A-9, M-9).** The 200 ms rule gives `NO_SAMPLE_NS`, and the
   recorder keeps `arrival_ns` [W D28]. Low on Linux, medium on macOS.
4. **PyObjC holds the GIL (M-8).** Plan: the stall watch of 4.10 [U]; T-UNX-84 shows it in CI.
5. **No real system before certify.** Each struct, ioctl number and PyObjC call comes from documents
   and research code. Plan: the reference-value tests; the first certify run gives every diagnostic;
   OpenCV stays until a certify report of the system passes [cert 11.3] [J83M 4].
6. **A stuck kernel wait on Linux (A-13).** Plan: the main process does not wait;
   `previous-process-alive`.
7. **A slow camera at the 5 s control timeout (A-13).** Plan: 11 s for the probe-and-commit ioctls.
8. **Bandwidth codes (A-15, M-13).** The reason names the errno; certify records it.
9. **Identity (A-2, M-2).** A port move gives a camera with no serial a new `camera_id` on Linux and each
   camera a new one on macOS, as Windows does for serial-less cameras [W 7.2].

## 8. Choices of the agent

[ADR-AT04](../decisions/entries/AT04-choices-of-the-linux-and-macos-capture-spec.md) holds them.

1. The `camera_id` inputs of A-2 and M-2; the port fallback only for duplicate serials. (Changed: the port text, A-2 [4T9Q].)
2. Discrete intervals and fixed ranges give exact fractions; a stepwise interval or a rate range gives
   only 29.97, 30 and 60.
3. Four mmap buffers; two or more accepted. (Changed: the count of A-11 [4WZX 1].)
4. `O_NONBLOCK` with a `poll` timeout of 100 ms; `EIO` or `POLLERR` checks the sysfs node; three `EIO`
   with the node present end the stream.
5. `REQBUFS(0)` before `S_FMT`.
6. `EIO`, `ENOSPC`, `ENOMEM` and `EFBIG` at `STREAMON` give `usb-bandwidth`.
7. A node without access is listed from sysfs with `modes_read: false`; `access` adds `root`.
8. The menu MANUAL in the same `S_EXT_CTRLS`; `V4L2_CID_EXPOSURE_AUTO_PRIORITY` read, never set. (Changed: the open
   sets it to 0, A-17 [5F7E 6].)
9. The exposure map `floor(2^v × 10000 + 0.5)`, clamped; read-back in native units; the macOS route
   scales of 4.4.6 (EV evenly spaced, other native values log-spaced).
10. A bounded-call limit of 11 s for `S_FMT`, `S_PARM` and `STREAMON`.
11. The usb_alt read from the VideoStreaming sibling interface.
12. The macOS JPEG variants `empty`, then `dmb1`, with the lock taken again.
13. `dqt_sha256` to show byte-true JPEG against the same model on another OS.
14. The source never calls `requestAccess`.
15. `format-changed` for a format change during streaming.
16. The AVError map by PyObjC names.
17. `CMSyncConvertTime` for a sync clock that is not the host clock; no `masterClock` fallback.
18. The CoreMediaIO run loop set to NULL at the layer start.
19. Fake-testable modules that import only the standard library at module level [Q 1].
20. The generic bounded call in `capture/bounded.py`.
21. The diagnostic keys that certify does not name (4.6.2), `frame_log` of 64 rows, and the D-11
    trigger and frame numbers.
22. The setting `SKELLYCAM_RESTORE_CONTROLS=0` for debug runs.
23. The settings `SKELLYCAM_LINUX_CAPTURE` and `SKELLYCAM_MACOS_CAPTURE`; the source only reads
    `camera_checks.json`.
24. `previous-process-alive`.
25. Detection in a short-lived child on Linux and macOS.
26. The OpenCV source on macOS finds its index by `uniqueID`.
27. `declared_fps` and `measured_fps` as numbers in the failure object, beside the reason of
    [req 1.5a]; the shared counter `alive_count` of the stall watch.
28. The virtual clock seam of the sources.
29. No new CI job; the markers; the optional vivid step; T-UNX-88.
30. The pass thresholds of section 6.
31. The ABI description of A-23 and the kernel 5.6 floor on ILP32.
32. The D-11 hashes re-armed only at the first `ready` of an open and at a record start; `frame_log`
    and the hashes kept out of the `app_state` message.

## 9. Questions for the user

Questions 1 to 3 are proposed. Their recommendations are choices of
[ADR-AT04](../decisions/entries/AT04-choices-of-the-linux-and-macos-capture-spec.md), which is still `proposed`.
Rule 13 of
[ADR-J83M](../decisions/entries/J83M-decisions-of-the-user-on-the-order-of-work-and-on-native-capture-on-linux-and-macos.md)
makes draft 2 with these choices the base of this spec, and it asks for a design review before any code. It does
not answer the questions one by one. Question 4 was decided before. Each question is worded so that "yes" accepts
the recommendation, and the spec is written to that recommendation. The user accepted the seven other recommendations of draft 2
on 2026-11-20 ([ADR-22EJ](../decisions/entries/22EJ-decisions-of-the-user-for-linux-and-macos-native-capture.md), item 14).
Question 5 of the earlier commit is superseded by the route ruling
([ADR-SC3Y](../decisions/entries/SC3Y-later-rulings-of-the-user-for-native-capture-on-linux-and-macos.md)).

1. Proposed (AT04). The folders `v4l2/` and `avfoundation/` run only on their OS, but their modules import only the
   standard library at module level, so that their fake tests run on Windows, Linux and macOS
   (T-UNX-89 checks it). Yes?
2. Proposed (AT04). The counters of 4.6.2 go into the camera status each second, also in the `app_state` message;
   `frame_log` and the 30 frame hashes stay only in the status that certify reads in its own process. Yes?
3. Proposed (AT04). CI adds no new job: the fake tests join the three capture jobs, the Linux job tries
   `modprobe vivid` without failing, and the macOS build jobs run T-UNX-88. Yes?
4. Decided: item 15 of ADR-22EJ computes the layout for the host, 32-bit included (A-23). The x32 ABI
   and a 32-bit userspace on a kernel older than 5.6 keep the OpenCV source (choice 31).

## 10. Not built, not verified, weak points

This section holds open work that moved from [`decisions/open-work.md`](../decisions/open-work.md). Each item is word
for word.

### 10.1 Weak points

- **Fix lane 5 follow-ups** ([ADR-DC43](../decisions/entries/DC43-choices-of-fix-lane-5.md)): `stop_after_frame=200`
  tests that wait for `ready` have the risk of T-UNX-95.
- **The line of the camera clock steps** (4.3.9 item 3): each new fit can move the line by a part of a millisecond,
  so `sample_ns` can step between two frames. [M] [Y81B]: the largest step was 0.68 ms (99 % of the 8,673 fits: 0.14 ms or less), and the
  largest error of a stamp was 0.83 ms (99.9 %: 0.52 ms). These are numbers of one night: 30 minutes at 30 fps, five cameras. The reference is
  the arrival times, so a constant error is not in them. Other rates and long runs of other models are [NV]. A line with no steps had the
  same largest error, so the line stays. A reader that needs frame intervals to 0.01 ms needs the raw PTS,
  which the product does not keep. A camera whose first USB transfer of a frame has one block gives a pair
  with a delay of 0 to 4 ms, so its line is less exact. Which models do this is [NV].
- **A wrong clock value in a buffer that looks good** (4.3.9 item 3) [56DX]. None was in the block of the
  clock pair of the 5,870 saved good images near a corrupt one, of 70,274 good images behind the hub. Four of them had a random header in
  another block. Before the first line, the model cannot see a wrong pair. The line is then wrong for
  up to about 4 s, and for 10 s when the pair is wrong by less than about 0.6 s. After the first line, a wrong pair passes when it
  is in the 42 ms of the limits: 0.12 % of random values at 124.69 MHz.
- **A wrong PTS in the last block of a buffer with no error flag** (4.3.9 item 2) [56DX] gives a wrong time when it is in the
  window of item 5. The chance for a random PTS at 124.69 MHz is 1.4 % at 30 fps (a window of 467 ms) and 0.9 % at 120 fps (300 ms). At
  48 MHz it is 0.5 % and 0.3 %. [M]: 3 of 71,404 images of one camera behind the hub had such a PTS. Each was a cut image, and
  none was a good one. Such an image near the decision of item 4 can also give the kind `driver` for the open.
- **A camera with more than 5 s of corrupt images** starts its clock model again at the next good image [56DX], so the good images
  of the next second have no time. The same is true for a camera that has the error flag on most images in its first 5 s: it can
  get the kind `driver` (`no-fit`).
- **A camera that starts to cut its images late in an open** (no error flag, only a fault of the marks) gives its clock model no pair
  until such images are as many as the good ones of the open [56DX]. Those images lose their time.
- **A stamp that is one frame early can still pass** (4.3.9 item 2) when each block of a buffer holds the PTS of
  the frame before. [NV]: no camera of [M] did this. A camera that gives two or more blocks only for some frames
  gets the kind `camera` with a stamp only on those frames.
- **An equal camera that was never seen beside its twin** (A-2) [4T9Q] has the same ID as the twin. It takes the settings and
  the `camera_key` of the twin, and so its calibration. This is true for a camera with no serial, and for a serial text that
  several units share, for example `20200316`. The user accepts this for the C930e (Q98). When the two are first seen
  together, each gets a new ID one time, at the latest at the close of its group. A calibration that names the old key then
  fits none of them. No detection and no apply opens a hung camera or a failed camera of a closed group then (4.3.1
  step 9). When the server ends, or the camera is plugged in again, between the close and the
  next detection, the UI does not move the settings: they are lost. This is accepted. There is no note [U Q101] then either, because
  the new server does not know the ID before: for example, the twin is plugged in while the app is closed.
- **The Retry of a camera that is gone** (4.3.2 step 1) [4T9Q] opens an equal camera when no detection saw the two together: they
  have one ID then. For the OV9281, this lasts until the first detection with both.
- **One change of the IDs** (A-2) [4T9Q]. With this version, each camera with no serial, and each camera with a version or only
  zeros as its serial (the AR0234, also with no twin), gets a new ID one time. Its settings go back to the defaults, and an
  earlier calibration does not match it.
- **A firmware update** (A-2) [4T9Q] can change the fields of the model text. The camera then has a new ID and the default
  settings one time.
- **Two cameras that are only seen as equal by mistake** (A-2) [4T9Q] are known by their ports from then on. This is the safe
  side: no file is removed from the memory. To clear the memory, a person must close the app, delete the folder
  `camera_identity`, and start the app: a running server also has the memory in RAM.
- **`camera_id` has 16 bits** (4.2 item 9). For 7 cameras, the chance that two have one ID is about 1 in 3000. Detection then
  refuses the whole list.
- **Two equal cameras with no serial that change sockets** (A-2) [4T9Q] change their IDs too. Each gets the settings and the
  `camera_key` of the other socket ([`recorder.md`](recorder.md) 6.2), so a calibration that names the key is then of the
  other camera. Nothing in the USB data tells the two apart. [M]: the two OV9281 gave the same identity and equal values in all 26
  controls of their extension units (`calbench identify` 0.1.0a1, 3 reads of each camera, GET requests only).
- **A USB 3 camera that comes up at USB 2 speed** (A-2) [4T9Q]: the fields of the model text are not verified at that speed
  [NV]. When one is different, the camera has another ID and the default settings. A camera that is known by its port has
  another ID there.
- **An old restore file** (4.7.1) [4T9Q]: the port text is a new input of the key, so no camera uses a file that an older version
  wrote. The file stays until the salt changes.
- **The scan reads `serial` in sysfs for each camera** (A-2), also at the open of one camera. That read takes the
  lock of the USB device (read in the kernel source). How long a camera that resets holds it is [NV]. A device that the
  manager does not know can thus be missing in a list, and a scan then takes 2 s more (4.3.1 step 10) [4T9Q]. A known camera
  whose device is stuck is in the list, and a Detect opens its node: that call can hang, and the rules of step 8 hold the camera.
- **With capture nodes at `index` 0 and 1 of one device** (no metadata node), the open of the first sends `open`,
  `QUERYCAP` and `close` to the second (4.3.2 step 7), which is another camera. [NV]: no camera of [M] has this
  layout.
- **A hang in the bandwidth release of the close** replaces an earlier failure in `fail_code` (4.3.10).
- **After a hung call** (4.3.7) the capture thread still makes `DQBUF` and `QBUF`, and a worker that returns late
  can still read a control, unmap a buffer and close the metadata node. A `STREAMON` that returns late leaves the
  stream on until the camera process ends. A second `open()` on the same source object after a hang opens the
  node and does not close it; the loop makes a new source object for each open.
- **The tries at the open have no such rule** (4.3.2 step 6): an open after a failed open makes up to three tries
  before its own `STREAMON`. The open starts the stream of that camera in each case.
- **A camera that stopped to give frames less than 2 s before the close** has no error yet (4.3.3), so the close can
  make its tries on it.
- **`EIO` at the `STREAMON` of a try** has the code `usb-bandwidth` (4.3.6), so the tries go on, also when the cause
  is a device error.
- **A camera of `known` that is not held is opened again** by each detection with modes. On Windows a known camera
  is not activated again [W 7.6 item 13].
- **A camera with one block for each frame gets no camera stamp** (4.3.9 item 2). Its PTS can be right, but the
  source cannot tell. Which models do this is [NV]. A list of models whose one block is known to be right needs a
  measurement and a decision first.
- **A stop of a stream can damage a frame of another camera.** [M]: when a camera stopped, each running camera had
  one corrupt frame in 7 to 57 % of the stops. The source does nothing against it. A camera that fails in a take
  closes while the others record, and each try of 4.3.10 is one more start and stop.
- **The tries of 4.3.10 cost time.** While a camera with a large reservation streams, each close of another camera
  takes 1.5 s more, and each open 1 s more.
- **A reservation that is free only later than 1.5 s after the `STREAMOFF`** stays until the next open of that camera
  frees it (4.3.2 step 6) [GS8Q 1]. Until then another camera on the same USB port can get `usb-bandwidth`. [M]: each
  camera was free 0.11 to 0.27 s after the last frame of the camera with the large reservation. That was up to 3.5 s
  after its own stop, because that test made the stops apart. A close of the group stops all cameras at about the same
  time, so the try at 1.5 s is enough when they stop within about 1.2 s [NV]. An unselect of one camera while the large
  one streams does not free it.
- **After the app ends, nothing in SkellyCam frees a reservation that is left** [GS8Q 1]. The next start and stop
  of a stream of that camera frees it. That it stays until then, and that a replug frees it, is [NV].
- **A slow close of a healthy camera can still pass the 3.0 s of the main process** (4.3.7) [GS8Q 3]. The waits of the
  close are about 2.8 s at most: 0.1 s for the capture thread, 0.05 s for the second read-back of each restored control,
  1.5 s for the tries and 1 s for the last diagnostics. The usual sum with the tries is 1.6 s. But one call of the close
  can take up to its limit of 5 s, or 11 s for a try, and it is no hang before that. The process is then ended by force
  after 3.0 s.
- **A close during an open** (4.3.2) [GS8Q 3]: the source does not read the stop in `open()`. The process first ends the
  open: up to 1 s for its tries and up to 5 s for the first frame. The close comes after that. A healthy camera with
  a slow first frame can then get `camera-close-cut`.
  - The loop reads the stop just before `open()` ([cert 9.3.2] rule 4). The first step of `open()` is the device list, which
    opens no node. A stop that comes in that step does not prevent the open of the node. The step has a limit of 5 s
    (A-13).
  - At a quick close of the app during a check, no process ends the camera process by force. It ends its open, restores
    the controls and closes the camera (T-UNX-155).
- **A disk that never returns a write in a take**: the writer thread of a take is no daemon thread. The camera process can
  then stay after its camera is closed, and no limit ends it when the main process is gone.
- **The second read-back of 4.3.5** adds 50 ms to each set on a camera whose read-back differs, also in the
  exposure search.
- **The RECORD priority** (4.13.1) [YJ9T 1]:
  - Another program can still change a control between the open of the node and step 7a. The source reads the "before"
    values after step 7a, so it takes such a value as the value of the person.
  - The raw extension-unit call `UVCIOC_CTRL_QUERY` has no priority check (4.13.1 item 5).
  - A camera process that hangs keeps the lock until the main process ends it.
  - A tool of this repository that sets a control from a second handle gets `EBUSY` while the app has the camera open.
  - Two SkellyCams that start at the same time: one can own the buffers of the metadata node while the other gets the
    lock. The camera then runs with the kind `driver`, and `ts_kind_reason` shows it.
  - A device with more than one video stream has no lock and no warning (4.13.1 items 2 and 8). uvcvideo makes one capture
    node for each VideoStreaming interface
    ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_driver.c#L168-L180)),
    so the count of these interfaces finds each such device.
- **A killed process can release the metadata node before the video** (4.3.7) [A3FW]. The fault of the driver is then
  possible. No crash was seen. The cases:
  - After the metadata maps and before the video maps, as many lower file numbers become free as the video has buffers (at
    least 8). The video maps then take these numbers.
  - An error that is no `CaptureFailure` ends the close after the end of the capture thread and before the `STREAMOFF`. The
    two streams then still run, and Python can free the video maps before the process ends.
  - A kill in a bandwidth try of the close (4.3.10). The video maps are closed there. By reading of the kernel source this does
    no harm. The `STREAMOFF` before the try
    [ends each video transfer](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1849-L1873),
    and such an end
    [empties the metadata queue](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1708-L1717).
    The capture thread has ended, so no `QBUF` fills it again. The driver then has no metadata buffer to use in a try. The queue
    stays full only when all five transfers wait for their copy work at the moment of the `STREAMOFF` [NV].
- **The controls after a USB reset at the open** (A-20) [A3FW]. When the write of uvcvideo after the reset fails, `S_FMT` still
  passes
  ([the code](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/usb/core/driver.c#L1576-L1577)).
  uvcvideo then answers a read of the exposure mode, the gain, auto focus and the dynamic frame rate from its memory, unless
  the camera declares that the control changes by itself. Thus a second read does not find the fault. The exposure is safe,
  because each open writes its mode and its value. The gain, auto focus and the dynamic frame rate are written only when the
  read differs, so they can stay wrong. No failed write was seen.
- **The record of a focus set** (4.7): auto focus can move the lens by more than one step between the read of the source and
  the first call. A kill after that call and before the next write of the record then leaves auto focus off for good.
- **The warning with no lock** (4.13.1 item 8) [YJ9T 4]: only the exposure, the gain and the
  focus are read. A change within one step of the exposure scale is not seen. A
  change and its change back within 1 s are not seen. A camera that changes a manual value by itself, for example after a
  slow set, gives a false warning.

- **An image that lost its end, and directly after it an image that lost its start** (4.3.3 step 6) [D1VF 2]. The two
  get one number, because the second looks like a piece of the first. The camera is then one row further ahead of the
  others, and the count is one too low. The user accepted this for now (Q75). `frame_log` holds the marks,
  the size, the flag and the `sequence` of each buffer, so a reader can find such a case. It did not come in the 66,951
  images of the AR0234 behind one hub [M]
  ([the evidence](../decisions/evidence/V9AG-corrupt-images-on-the-usb-hub.md)). By a model with a group of about 40 lost
  packets in 1 % of the images: 42 of 100,000 images at 30 fps, and 455 to 615 at 200 fps. After an image that lost its end, each later image that has neither mark is also a piece. It
  gives no frame. When no buffer has a start mark or an end mark for 2 s, the camera ends as `stalled` [W 9.5]. The rule
  stays for now.
- **A packet can come with no UVC header** [M]
  ([the evidence](../decisions/evidence/V9AG-corrupt-images-on-the-usb-hub.md)). The driver then reads image bytes as the
  header. Thus the flags, the PTS and the SCR of that packet are wrong, and the image is split, cut or only flagged. When
  the first packet with image data loses its header, the first buffer of the image has the PTS of the image before.
- **The count of corrupt images can be one too high** (4.3.3 step 6), on a kernel without the commit f078966ca1fb (A-10).
  The kernel sets the error flag before its check of
  the frame bit
  ([the code](https://github.com/gregkh/linux/blob/458c6079fc1d41d564c37679c8ace02cd83ee817/drivers/media/usb/uvc/uvc_video.c#L1194)).
  Thus the rest of a cut image can mark the buffer of the next image, which is whole. That image is not
  saved, as before.
- **OpenCV on macOS saves a corrupt image as a good one** [KR28 5]. OpenCV decodes each image and the product encodes it again, so
  nothing shows the fault, and no warning comes. The user accepts this as a known limit. It ends with the AVFoundation
  source (4.4).
- **A corrupt image can replace a good image that waits** in the waiting place [W 4.3], when the camera is behind. The
  first piece of a split image comes early, so this is more frequent there. At most one good image is lost.
- **A stop of the test machine of more than 200 ms** can still fail a dry test of T-UNX-173 or T-UNX-224. The check that each `sample_ns` is 0 to 200 ms
  before its arrival then sees an image that was on its way to the app. The clock of the fake takes such a stop out of the arrival time. With two stops of
  0.25 s, 1 of 40 runs with six cameras in one process still failed. In that run, the fake was slow after the stop. A change against this is in the
  fake, and its effect on such stops is [NV]. The check stays strict.

### 10.2 Not built

- **Work on corrupt images** [D1VF 5]: a count of the images that the driver dropped in the "too slow" check with `nodrop=0`;
  a gap in `sequence` or the PTS as a sign for the first weak point of a split image (10.1); a `missing` row for
  each image that `nodrop=0` drops; the join on Windows (first the counts of the certify report); the first piece held
  back until the image is complete; a count of corrupt images in the recording files.

- **The restore after a kill of a camera process during a check** (4.7.1). A certify run gives no folder to its
  `CameraGroupManager`, so its restore record is only in memory. When the camera process of a check is killed or hangs, and
  the app closes, the changed controls of that camera stay changed. No notice names the camera, and the next open does not
  repair it ([cert 9.3.2] rule 6). [ADR-3SRH](../decisions/entries/3SRH-a-restore-record-on-disk-for-a-certify-run.md) proposes a
  record on disk. Its test T-CERT-598 is not written.

The first build of the Linux source [5F7E 3] [4WZX 14] leaves these out:

- **One part of the exclusive access on Linux**: the control events (4.13.1 item 3; the user wants none, Q52) [YJ9T 6].
- **Weak points of the names** (4.13.1 item 4) [ADR-02X7](../decisions/entries/02X7-the-name-of-the-program-that-uses-a-camera-on-the-screen-only.md). A program of another user gives no name. A program that reads frames with no
  mapping (`read()` or DMABUF) gives none, and also a program that gets the camera through PipeWire. A Python program has the name
  of its interpreter. [NV]: a real camera that a real program streams.
- **The take mark `camera_control_changed`** for a change that 4.13.1 item 8 finds during a take. The warning is there.
- **The start order of a group by USB reservation** (4.3.10 item 4) [KR28 2]. The user wanted it only if the hub test shows that the
  order changes how many cameras run. [M]: with two OV9281 and one C922 behind one hub, two cameras ran in each of the six
  orders [P1J7 3]. Thus it is not built. An open can fail with `usb-bandwidth` while a camera with a large reservation
  streams. The next open tries again.
- **Backlight compensation.** [M]: on one model, the value 1 slowed 30 fps to about 10 fps, and the values 2 to 4
  stopped the frames, with no error; the value 0 brought them back. The source does not read or set this control,
  so such a camera gives `first-frame-timeout` with no reason.
- **The HDR mode of the Razer Kiyo Pro.** [M]: with HDR on, a manual exposure did not set the brightness, and the
  60 fps mode gave 30 fps. A vendor command turns it off until the next replug. The source does not send it.
- **A control that a camera lists but does not have.** [M]: four models list a focus control that does nothing.
  The source offers it.
- **The steps and the merge gate of 4.15.1** [37MS]. Step 1 of the build order is built. No other step is complete. Of the merge
  gate, item 4 and the two recordings of item 2 (30 minutes, and full load) are met.
- **Control faults of [M] that the source does not handle.** In auto exposure the gain reads 255 on one model and
  0 on another, so the "before" gain is no manual value; the second model gives black frames at gain 0 in manual
  exposure. Two models have one USB id and different control ranges, which matters for a match by USB id (4.7.1).
  On the Razer Kiyo Pro the exposure value 3 acts as a long exposure (A-18 maps -12 to 3), and frames have the
  error flag after a control change.
- **The selection part of T-UNX-30**: `backend-missing` and then the OpenCV source. It needs the selection of the lane
  L1.
- **The lanes L0, L1, L4, L5, L8 and L10, and the rest of L9** (4.15), and each macOS lane.
- **The 32-bit layouts of A-23 on real hardware**, and the certify probes that set `memory` and `buffer_count`.

### 10.3 Not verified

- **The marks of the pieces of a split image** (4.3.3 step 6) [D1VF 1]. In the 599 split images of one AR0234 behind one
  hub, and in 608 more of the same camera [HW6T], no later piece had a start mark, and no piece before the last had an end mark [M]
  ([the evidence](../decisions/evidence/V9AG-corrupt-images-on-the-usb-hub.md)). This is [NV] on each other camera and hub.
- **The clock model with corrupt images** (4.3.9 item 3) [56DX]. On one AR0234 behind one hub, each camera time near a corrupt image was right
  within 0.15 ms [M] ([the evidence](../decisions/evidence/HW6T-the-night-on-the-real-cameras.md)). This is [NV] on each other camera. How late a
  pair is on a machine with a heavy load is [NV].
- **The rate windows and the warning of corrupt images on a real camera**
  ([ADR-86DB](../decisions/entries/86DB-choices-of-the-rate-windows-and-the-warning-of-corrupt-images.md)). T-CAP-350, T-CAP-351 and
  T-REC-61 use a fake. The warning and the count of the stop answer were right on one AR0234 behind a hub [M] [HW6T]. A split image in the
  rate check of an opening above 30 fps is [NV].
- **The RECORD priority on a real camera** [YJ9T]. The rules of the fake come from the kernel source. On one C922 at 1280x720
  and 30 fps, the parts a to f of `decisions/scripts/check_v4l2_record_priority.py` passed in 2 runs: the metadata node
  streams under the lock, another process gets `EBUSY`, the lock ends at the close and at a forced kill, and with no lock no
  false warning came in 60 s of auto and 60 s of manual
  ([the evidence](../decisions/evidence/YJ9T-lock-check-on-a-real-camera.md)). [NV]: each other model; what a browser
  (Chromium) shows while the app has the camera (Q54).
- **The quick close of the app during a check** ([cert 9.3.2]). T-UNX-155 and T-UNX-156 ran on the V4L2 fake, on Linux only.
  [NV]: a real camera, and macOS.
- **The two calls of a focus set** (A-17). The source with the two calls set a manual focus on one C922 while its auto focus
  was on, and the restore gave auto focus back. [NV]: whether each other model refuses a focus value while its auto focus
  is on; how a camera answers when auto focus goes back after a failed value; a kill between the two calls (4.7), which
  ran on the fake only.
- **The exposure restore in SHUTTER_PRIORITY** (A-17) is from the kernel source only: [NV] on each
  camera.
- Each [M] fact is a fact of one laptop: Ubuntu 26.04, kernel 7.0, one Intel xHCI controller, uvcvideo with
  `nodrop` 1. It is [NV] on each other system, kernel and USB controller.
- [NV] also on that laptop: a long recording with the Kiyo Pro; the cause of the frames that all cameras lost about 8 s into a burst of
  full CPU load (5 minutes of full load with seven cameras lost none [M] [HW6T]); whether
  another USB 3 camera at a high rate also keeps the reservations of 4.3.10; whether a try of 4.3.10 that the
  controller refuses disturbs another camera; a stream that the driver starts again after a suspend (4.3.3 step 4).
- The V4L2 source ran on eight real cameras only: the built-in webcam, the AR0234 mono, the AR0234 colour, two
  OV9281, the C922, the C930e and a generic camera
  ([the evidence of ADR-4WZX](../decisions/evidence/4WZX-linux-usb-camera-measurements.md) and
  [of ADR-HW6T](../decisions/evidence/HW6T-the-night-on-the-real-cameras.md)). Up to seven ran together. In the runs of ADR-4WZX, the metadata buffer of each frame came before its video buffer (4.3.9
  item 2): each frame with `pts_missing` had the error flag. The generic camera sends no PTS and got the kind
  `driver`. The pair rule of 4.3.9 item 3 was measured on the five cameras with a PTS. The source, that rule and
  that order are [NV] on each other model and with eight or more cameras. The C930e got the kind `driver` with the reason
  `pts-one-block`: whether it can have the camera time is [NV]. With two or more cameras, each mode
  that is not 1280x720 at 30 fps is [NV].
- The bandwidth test [73SV 7] is T-UNX-138. No test forces a smaller USB reservation: that needs a driver setting
  change. In that test, the bus refused no camera: six cameras at 1280x720 and 30 fps, and three cameras at 120
  fps with two of them at 1920x1200
  ([the evidence](../decisions/evidence/73SV-bandwidth-test-of-the-linux-v4l2-source.md)).
- The hub test T-UNX-142 ran on real cameras on 2026-12-23, with two OV9281 and one C922 behind one hub. B2 stopped in its last
  round. The bus refused one OV9281 with `usb-bandwidth`, in each order of the starts. A retry passed when the rest fitted [M] [P1J7].
  [NV]: each other hub, controller and set of cameras; the exact limit of a USB 2 port, which is between 311 and 369 Mbit/s here.
- **The cause of the corrupt images** [V9AG]. T-UNX-160 ran one time, with one AR0234 and one hub. It shows that packets lose
  their header. Reads of a USB stick in the hub did not stop it, so the idea of a hub link that sleeps is not supported [HW6T]. These are
  [NV]: which part loses it and why; whether another camera at USB 3 speed that streams lowers the share, as the runs suggest;
  each other camera and hub. The C930e, straight in the laptop, had 2 corrupt images in a row in two of three recordings: the
  cause is [NV].
- In B2, the AR0234 at USB 3 speed gave more frames than its mode rate in 4 of 5 starts, and one start failed with
  `rate-high`. It also had corrupt frames, and no `sequence` gap in the 4 rounds that were read. The cause is [NV]. Part
  F1 records the rows of these buffers.
- The tries of the close at 0.5 s and 1.5 s [GS8Q 1]: no close of the hub test needed one. In the night, 22 of the 187 closes of a
  camera made one try, and no reservation stayed [M] [P1J7]. The second try is [NV] on a real camera. T-UNX-138 must run again with
  the tries.
- A recording through the app (T-UNX-137) ran with five cameras for 60 s, two times
  ([the evidence](../decisions/evidence/73SV-recording-proof-of-the-linux-v4l2-source.md)). T-UNX-170 recorded seven cameras for 30
  minutes, the C922 with its metadata node hidden (`no-meta-node`) and the C930e (`pts-one-block`), both with the driver time [M] [HW6T].
  [NV]: a recording in another mode, and a camera with no PTS: the rate check refuses the one model. A recording stays outside the
  repository until the user says to delete it.
- The modes above 30 fps with 720 lines or more ran on four models, one camera at a time: the C922, the OV9281,
  the AR0234 colour and the AR0234 mono, 23 modes up to 1920x1200 at 120 fps
  ([the evidence of ADR-73SV](../decisions/evidence/73SV-fast-modes-of-the-linux-cameras.md)). No frame had fewer
  than 2 blocks with a PTS: the blocks of a frame follow the frame rate, about 8000 each second. Thus the one-block
  rule of 4.3.9 had no case there.
- The user gave the scope of the modes: "we only care about 720p and 30fps and higher modes" [73SV 3]. No test and
  no measurement runs a mode with fewer than 720 lines or below 30 fps. Each such mode stays [NV].
- The laptop of the measurements stopped (a hard lockup, no kernel message) one time on 2026-12-22, during a
  measurement of another program on the OV9281: two `v4l2-ctl` processes, one for each node, in seven modes one
  after the other, up to 640 fps. The V4L2 source had no camera open at that time. Its later runs of the modes above
  30 fps gave no fault. The laptop stopped a second time at 23:48 on that day, with no kernel message. No camera
  run is known at that time: the last one ended 50 minutes before, and the browser tests of the UI ran. The cause of
  each stop is not known. Thus the first stop is no proof of a fault of a camera, of `v4l2-ctl` or of a mode. The two
  stops are the reason for the limits of the camera runs (4.15.1) [37MS 6].
- The pauses of the loop passes under load (4.10) [37MS 9] were waits of the measuring thread for the GIL. With
  PROCESS workers the camera loops did not pause
  ([ADR-ETS3](../decisions/entries/ETS3-the-pause-of-the-loop-passes-under-load-is-a-measuring-effect.md)). The `pace`
  test `test_the_loop_passes_have_no_pause_above_1_s_under_load` now measures from a process with no load, and its bound
  of 1 s is for PROCESS workers only ([`windows-capture.md`](windows-capture.md) 16.1 and 16.2). That measurement ran on
  Linux only: Windows and macOS are [NV].
- [NV] on macOS: the timers of the packaged app when App Nap applies to it, for example with its window hidden.
  macOS then can end a timed wait late, as it does for the processes of the CI runner: about 44 ms late for a wait of
  33 ms ([ADR-P5JT](../decisions/entries/P5JT-turn-the-timer-coalescing-off-on-the-macos-runner.md)). The waits of the
  camera loop and of the preview would then be late. No code of the product asks macOS for exact timers. The certify
  check `system:timer` ([`certify.md`](certify.md) 3.6.12) shows it: compare `sleep_1ms_p50_ms` and
  `sleep_1ms_p99_ms` of a `full` run with the window of the app visible and of one with it hidden.

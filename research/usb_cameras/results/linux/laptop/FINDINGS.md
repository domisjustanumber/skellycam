# USB cameras on the Linux laptop: findings

Work in progress, 2026-12-21. Laptop: Ubuntu 26.04, kernel 7.0, one Intel USB controller (8086:a36d).
Cameras so far: the built-in webcam (0bda:5521), two DECXIN OV9281 (1bcf:2cd1, "DECXIN" below), a DECXIN AR0234 mono and an AR0234
colour (both 1bcf:2d50), a Global Shutter (32e4:5234), a C922 (046d:085c), a C930e (046d:0843), a generic camera (4c4a:4a55)
and a Razer Kiyo Pro (1532:0e05).
**Uncertain** marks a result that rests on one run. Another kernel or laptop can give other results.

## 1. UVC timestamps

**Each camera but the generic one gives a valid hardware timestamp for each frame after the first, with no root and no driver change.**
The stamp (PTS) comes from the camera's own clock. The driver gives it on the camera's second video node (the metadata
node), with pairs of camera time and laptop time (SCR) that convert it to laptop time.

The generic camera sends no hardware timestamp at all. The Kiyo Pro
counts its PTS in milliseconds and not in the 30 MHz that it declares: it is usable to 1 ms after a correction by 30,000
(`timestamps_kiyo_1`, one run, **uncertain**). Results: `timestamps_1`, `timestamps_2`; one run (**uncertain**):
`timestamps_logitech_1` (C922, C930e) and `timestamps_ar0234_1` (AR0234, generic). 15 s for
each camera, alone, 1280x720 at 30 fps.

| Camera | Camera clock, declared / measured | Frame interval | Jitter of PTS | Jitter of the driver's time | Jitter of the arrival |
|---|---|---|---|---|---|
| Webcam | 15 / 15.000 MHz | 33.502 ms | < 0.0001 ms | 1.90 ms | 2.2 to 2.4 ms |
| DECXIN (both) | 48 / 48.000 MHz | 33.238 ms | < 0.0001 ms | 1.8 ms | 2.1 to 2.2 ms |
| Global Shutter | 48 / **124.69** MHz | 33.339 ms | < 0.0001 ms | 1.8 ms | 2.2 to 2.6 ms |
| C922 | - / 300.00 MHz | 33.334 ms | 0.13 ms | - | - |
| C930e | - / 30.00 MHz | 33.240 ms | 0.001 ms | - | - |
| AR0234 (both) | - / 124.69 MHz | 33.394 ms | < 0.0001 ms | 1.8 to 1.9 ms | - |
| Kiyo Pro | SCR 30.00 MHz, PTS 1 kHz | see below | - | 3.1 ms | - |

Jitter is the standard deviation of the frame interval. The driver's time and the arrival move in steps of about 4 ms.

All four cameras at once, in their fast modes (webcam 30 fps, DECXIN 120, Global Shutter 200): 717 to 3606 frames for
each camera, each with a stamp, and the same steady intervals (8.3231 ms, 4.9933 ms). **Uncertain**: one run of about 20 s,
with no saved result folder.

### What a reader must do

1. **Take the PTS from the last packet of the frame.** The first packet has the PTS of the *previous* frame: always on
   the DECXIN and the AR0234, on 255 of 442 frames on the Global Shutter at 30 fps, never on the webcam.
2. **Measure the speed of the camera clock** from the SCR pairs. The Global Shutter declares a wrong speed.
3. **Drop the stamp of the first frame after each open.** It is 0 on the DECXIN and the Global Shutter. On the webcam, only
   the first packet has 0.
4. Join a stamp to its frame by the sequence number, and handle the wrap of the 32-bit counter (14 s at 300 MHz).

5. The USB frame count of the laptop wraps at 2048 here, as that of the camera does (`long_trial_2`, 33,884 frames). On another USB
   controller it can wrap earlier: another project on a small ARM board (EHCI, kernel 6.1) reports 512. Not measured here.

### What the stamp does not tell

- **It is not known to be the time of the exposure.** On four cameras it is near the time when the camera starts to send the
  frame. On the two Logitech cameras it is about one frame earlier, so it can be nearer to the exposure:

  | Camera | PTS against the first packet of the frame |
  |---|---|
  | Webcam | 1.5 ms before |
  | DECXIN | 1.5 ms after at 30 fps, 0.4 ms after at 120 fps |
  | Global Shutter | 0.0 ms at 30 fps, 0.2 ms before at 200 fps |
  | C922 | 33.1 ms before |
  | C930e | 30.4 ms before |
  | AR0234 (both) | 2.1 ms after |

  The delay from the exposure to the stamp is not known. A light flash that all cameras see would measure it.
- The accuracy of a comparison between cameras is not measured. One SCR pair is good to about 2 ms; a fit over many pairs
  is much better, but it can keep a constant error.
- The two DECXIN clocks agree to a few parts in a million. 15 s is too short to give their drift.

### The driver option `hwtimestamps`

With `hwtimestamps=1` the driver does this conversion itself and puts the result in the normal frame time. It is off by
default. Not tested here, because it needs root; this is from the source of kernel 7.0 (`uvc_video.c`).

| For | Against |
|---|---|
| Each program gets the better time, with no change to the program | Needs root, and is one setting for all UVC cameras of the computer |
| No second video node to read | Changes frame times for every other program too |
| Uses the PTS of the last packet and measures the clock speed, so points 1 and 2 above are no problem | Without 0.25 s of clock samples it leaves the ordinary time and gives no sign, so one recording can mix both kinds |
| | The raw stamps and the quality of the conversion are not visible |

Recommendation: read the metadata node, and leave the option off.

### Use in SkellyCam (proposal, nothing is changed)

- A V4L2 source is necessary: SkellyCam uses OpenCV on Linux, which does not give the PTS.
- `sample_ns` already goes from the capture to the ring and the recorder. Put the converted PTS there, and keep
  `arrival_ns` as it is. Use `NO_SAMPLE_NS` until the conversion is stable, or when a camera gives no valid stamp.
- Uses: the true rate and the lost frames of a recording, matching of frames between cameras, and the clock drift between
  cameras in a long recording.
- Record with each file which kind of time it has. The specs keep the PTS out of the product today
  (`unix-capture.md`, `windows-capture.md`: "tier 0"), so this needs a decision.

Windows was not measured. SkellyCam reads one sample time there, and its base is not known.

## 2. Camera controls

Results: `controls_1`, `controls_live_1` to `_3` (30 fps), `controls_live_fast_1` and `_2` (120 and 200 fps),
`controls_probe_1`. The runs before `controls_live_3` and `controls_live_fast_2` have faults of the test, corrected since:
lost frames (too few buffers) and late changes (lamp flicker).

| Check | Result |
|---|---|
| Exposure and gain while the camera streams | Each value taken, read back and seen in the image, alone and all at once |
| Set directly after the first frame | Held in 8 of 8 opens on each camera (`controls_probe_1`) |
| Frames until a change shows | 0 to 4 (limit: 9) |
| Rate at each exposure | Within 3 % |
| Restore | Correct in each run |
| Close, then open again | 8 of 8 on each camera; close in 0.15 s or less |
| Program killed while it streams | The next open works. The camera keeps the manual values, so the next open must restore them. **Uncertain**: one try for each camera |

### Behaviour that SkellyCam must handle

1. **DECXIN: an exposure set before the stream is ignored, but reads back as set** (22 of 22). Set it after the first
   frame. A gain set before the stream works.
2. **Global Shutter: focus is listed but does nothing.** Sharpness is 0.0125 to 0.0126 at five positions over the range.
3. **The driver changes a value outside the range and reports no error.** A gain of -5 becomes the *maximum* gain on all four
   cameras. SkellyCam must limit values itself.
4. **Setting controls takes time**: up to 44 ms for a restore. With 4 buffers, 2 or 3 frames were lost at 120 fps in each
   of 12 tries; with 8 or 16 buffers, none.
5. **The exposure value is not a true time on the DECXIN and the Global Shutter.** They take "31 ms" at 120 and 200 fps
   and keep their rate.
6. **Some cameras may lower their rate in dim light** (`exposure_dynamic_framerate`, "Low Light Compensation" on Windows). It
   was on, as found, on the webcam, the C922 and the C930e. The Global Shutter lists it and it was off; the DECXIN does not have it. Decision of the
   user, 2026-12-21: SkellyCam must turn it off. SkellyCam does not write it today, on Linux or in the Media Foundation
   source, although `decisions/open-work.md` says that the product turns it off. Its effect does not need a measurement.
7. **Focus works on the C922 and the C930e.** A C922 is sharp at 0 (0.0133) and blurred at 125 and 250 (0.0001); a C930e is sharp
   at 60 (0.043) and blurred at 130 and 255 (0.0001). `controls_live_logitech_1`, `controls_probe_logitech_1`.
8. **C922 at 60 fps: a dark image halves the rate**, also in manual exposure and with the slow-down setting off. The limit is
   sharp: 29.7 fps at a mean brightness of 86 of 255 or less, 52 to 59.5 fps at 87.5 or more (mean of the whole image; 50 steps of
   exposure and gain in two orders, and a gain ramp up and down; `c922_rate_1`). Only the brightness counts: 1 ms with gain 255
   (97 to 101) kept the fast rate, 2 ms with gain 64 (78 to 79) did not. **Uncertain**: one scene; the camera can weigh parts of
   the image in another way. Above the limit, single frames still come late (0 to 13 % of the intervals). An exposure longer than
   the frame time also lowers the rate. For SkellyCam: keep the C922 above about 110, and raise the gain before the exposure is
   refused. `camera-requests.md` 1.3 has the same pattern on Windows, and there the search measures the rate for each exposure.
   No other camera did this: webcam and C930e at 30 fps, DECXIN at 120 and Global Shutter at 200 kept their rate in dark images.
9. **C930e**: an exposure set before the stream was not in the image in 4 of 5 tries (as on the DECXIN). In auto exposure, its gain
   reads the camera's own value (255), and manual starts at gain 0: read the "before" gain in manual. Two read-backs gave
   the old value just after the set, although the image changed.
10. **AR0234 mono and colour have the same USB id and different controls.** Gain is 0 to 48 (default 48) on the mono and 0 to 1023
   (default 0) on the colour. Read the range from each camera. Both list a focus that does nothing (sharpness 0.0133 to 0.0135 at
   five positions on the mono, 0.0581 to 0.0583 at three on the colour).
11. **AR0234 mono**: an exposure set before the stream is not in the image (3 of 3 runs). The colour takes it (3 of 3).
12. **AR0234 colour**: the default gain of 0 gives an almost black image in manual exposure (brightness 1 at 3.9 ms). The gain works
   from 0 to about 192 and changes nothing above. In auto exposure its gain reads 0, although the image is bright.
13. **Generic camera**: 25.77 fps in each mode tried (640x480, 1280x720, 1920x1080), in auto and in manual exposure. Windows
   measured the same (25.76). Its gain is listed and does nothing (brightness 54 at each value). Its shortest exposure is 80
   (nominally 8 ms); if that is the true time is not known.
14. **A poor USB 3 connection looks like a camera fault.** The AR0234 mono dropped out again and again (error -71) until its cable was
   exchanged with the other AR0234; then no dropout in 10 minutes. The other AR0234 failed to start once in that time.

15. **Kiyo Pro: no stop and no USB error** in three runs and two probes, also with 20 exposure changes 200 ms apart. Kernel 7.0 has
   its USB power mode (LPM) off (`quirks` 0x400).
16. **Kiyo Pro: HDR must be off.** As found, manual exposure did not set the brightness: each value read back, but the camera corrected
   the image after one frame (144 to 167 for 0.3 to 125 ms at gain 0), with backlight compensation on or off, and the 60 fps mode gave 30 fps. After the HDR-off
   command of the vendor (unit 6, selector 1, `ff 02 00 00 00 00 00 00`, not saved in the camera) the brightness at exposures 5, 10, 20, 39, 78 and 156
   is 118, 135, 150, 205, 216 and 224, and the 60 fps mode gives 60 fps, also after a close and 5 s. No standard control shows
   HDR, and the state cannot be read with a known command. **A replug turns HDR on again**: 30 fps in the 60 fps mode, and the
   brightness stays between 153 and 167. So the command must go out at each connection. On, off and on again gave the same two
   behaviours, so HDR is the cause (`controls_probe_kiyo_hdr_1`).
17. **Kiyo Pro, other rates.** At 60 fps an exposure of 156 (15.6 ms) or more gives 30 fps. The lowest value, 3, acts like a long
   exposure, with HDR on and off: use 5 or more. With HDR on, 156 gave 28.7 to 28.8 fps in the 30 fps rate, as on Windows (28.7 at -6).
18. **Kiyo Pro: gain and focus work.** Gain 0 to 255 gives brightness 167 to 217. Sharpness is 0.0049, 0.0154 and 0.0062 at
   focus 0, 300 and 600.
19. **Kiyo Pro: single frames are marked damaged after some changes** (3 in each of 4 runs, at nearly the same steps). No frame lost.

20. **White balance, backlight, mains frequency and zoom** (Kiyo Pro with HDR off, and the webcam; one run, `controls_probe_standard_1`, **uncertain**).
   Each set is taken and all values came back.
   - Kiyo Pro: auto white balance off jumps to the stored value and not to the colour of the moment (red/blue 1.14 to 2.18). Set a value with it.
   - Kiyo Pro: mains frequency 50 Hz lowers the rate from 30 to 25 fps in auto exposure. 60 Hz and off keep 30.
   - Webcam: backlight compensation changes the brightness in auto exposure from 71 (0) to 151 (3). Kiyo Pro: no visible effect.
   - Kiyo Pro: zoom changes the image (100 to 200) and comes back.

Runs of the Kiyo Pro: `controls_live_kiyo_1`, `controls_live_kiyo_fast_1`, `controls_probe_kiyo_1`, `timestamps_kiyo_1`. In these runs
the webcam failed three brightness checks that it passed before; the scene in front of it probably changed (**uncertain**).

Runs of the AR0234 and the generic camera: `controls_live_ar0234_1`, `controls_live_ar0234_fast_1` (AR0234 at 120 fps),
`controls_live_ar0234_mono_2`, `controls_probe_ar0234_1`. No lost frame; the damaged frames came when a camera stopped.

Last runs with the Logitech cameras: `controls_live_logitech_2` (30 fps) and `controls_live_logitech_fast_2`. What still fails there:
points 8 and 9, the frame that is damaged when another camera stops (section 3), and brightness checks at two moments when the
light or the scene changed (in `_2`, three or more cameras got brighter at once; the webcam sees the person at the laptop).
The slow-down setting went off on each camera that lists it, and stayed off after a close and a sleep.

### Open

- **Damaged frames at three moments, cause not known.** One of two fast runs (`controls_live_fast_2`) had damaged frames on
  all four cameras at 12:01:12, 12:01:14 and 12:01:17, with no camera start or stop. The laptop was probably locked with its
  screen off: it locks after 5 minutes without input, the kernel log shows power changes of the Intel graphics chip (only
  possible with the screen off) at 12:00:00 and at least 32 more before 12:21:13, and it was unlocked at 12:23:26.
  Tried since, on all four cameras in their fast modes, with no damaged or lost frame until the first camera stopped:

  | Tried | Times | Results |
  |---|---|---|
  | Constant control changes (during the same locked period) | 45 s | not saved |
  | Screen off and on | 9 | `screen_probe_1`, `graphics_probe_1` |
  | Intel graphics chip sleeps and wakes | 2 | `graphics_probe_1` |
  | NVIDIA graphics chip wakes and sleeps | 2 | `graphics_probe_1` |

  When a graphics chip woke, some frames came 1 to 4 ms late, and none was damaged. Two tries of each are few: a rare
  effect is still possible. Not tried: the dimming and the lock.

### The other settings of the Global Shutter and the OV9281 (`controls_probe_standard_2`)

- **OV9281: backlight compensation must stay at 0.** Both cameras: value 1 slows 30 fps to about 10 fps. Values 2, 3 and 4 stop the images,
  also in a new stream. The driver reports no error, and the camera answers all other commands. Value 0 brings the images back at once,
  with no replug. In `long_trial_1` both cameras were in this state: 0 of 9 modes gave a frame.
- OV9281: white balance does nothing (a mono camera), the mains frequency changed little, zoom fails with `EIO`.
- Global Shutter: white balance works. Backlight compensation is a brightness control in auto exposure (0, 72, 160: brightness 29, 112, 179).
  Mains frequency and zoom changed nothing that can be seen. `privacy` is listed, but each read fails with `EPIPE`.
- One run of each setting: **uncertain**, except the backlight of the OV9281 (two cameras, two runs).
- **Global Shutter in room light: a short manual exposure is almost black.** 4 ms with gain 128: brightness 9, 21 KB for each frame. Auto
  exposure: 130 and 83 KB, still 200 fps (0 of 8,652 lost, `long_trial_3`). The rate and long tests use auto exposure for this camera
  since then. In `long_trial_1` and `_2` its images were dark, so its data rate there (4 MB/s) is too low; it is 16 MB/s in `long_trial_3`.

## 3. Opening and closing

- **While the Global Shutter runs at 200 fps, the USB controller refuses to change the bandwidth of the other cameras.**
  Opening one fails with `ENOSPC`. Closing one leaves its bandwidth reserved. Start this camera last and stop it first.
- **A camera that stops can damage one frame of each camera that still runs, 2 to 25 ms later (`stops_1`).** 48 rounds with the webcam, both
  OV9281s and the Global Shutter at 720p; the cameras stop one after another. The camera that stops has no damage of its own.

  | Setup | Stops seen by a running camera | With one damaged frame |
  |---|---|---|
  | all cameras at 30 fps | 92 | 6 (7 %) |
  | OV9281s and Global Shutter at 120 fps, webcam at 30 fps | 96 | 47 (49 %) |
  | as before, Global Shutter at 200 fps | 96 | 55 (57 %) |

  - The rate of the camera that stops counts, not only the rate of the camera that runs: an OV9281 that stops did damage in 0 of 60 cases at
    30 fps and in 78 of 124 at 120 fps. The webcam always runs at 30 fps: 0 of 16 with slow neighbours, 21 of 32 with fast ones.
  - **No frame was damaged before the first camera stopped, in all 48 rounds** (76 s with all cameras, 0 lost). So: end all recordings
    first, stop the cameras after that.
  - All 108 damaged frames have a good start and end marker. Only the driver's flag shows them.
  - Few stops of the Global Shutter were seen (4, no damage): **uncertain** for that camera.
  - The 13 group recordings of the control tests agree: 18 of 66 stops did damage, up to two frames, up to 45 ms later. 0 of 67 recordings
    of one camera alone had damage in the last three frames.
- **Kiyo Pro: a change of a setting can damage one frame, within about 110 ms.** Each of its 4 recordings (`controls_live_kiyo_1`,
  `controls_live_kiyo_fast_1`) has 3 damaged frames, at nearly the same steps of the 41. No other camera shows this pattern.
- 50 of 55 damaged frames of all runs have a good start and end marker. Only the driver's flag (`V4L2_BUF_FLAG_ERROR`) shows them.
- 21 of the 25 damaged frames around the end of the group recordings came after the first camera stopped. An end of all recordings at one
  moment, before the first camera stops, leaves them out. The other 4 are part of the event of `controls_live_fast_2` with no known cause.
- SkellyCam (nothing changed): the recorder puts a placeholder in place of a flagged frame. The OpenCV source and the Media Foundation source
  always give `driver_error=False`, and the V4L2 code of OpenCV 5.1.0 does not read the flag. So on Linux a damaged frame is decoded, encoded
  again and recorded as a good one.
- The driver's time of the first frame is 0.15 to 1.7 s too early. Do not measure a rate from it.
- `smoke_1` is not valid: another program used two of the cameras.

## 4. Cables

Measured on 2026-12-21 with the Global Shutter (ELP AR0234, 32e4:5234) and three USB-C to USB-C cables, mostly on a LuckFox Aura board (RV1126B, kernel 6.1.141) in a parallel test; not on this laptop unless stated. Each result rests on one check: uncertain.

| Cable | Link speed | Frames |
|---|---|---|
| 1 | 480 Mbit/s on the Aura (both plug orientations) and on this laptop: USB 2.0 data only | still 0 of about 71,600 lost at 1080p120 in 10 min, in a dim scene (about 59 KB per frame) |
| 2 | 5000 Mbit/s on both | on the Aura 28 gaps in 1,800 frames at 1080p120 and 28 in 2,400 at 720p200, in both orientations, also at 1080p60 and 720p120; the camera left the bus once and was reset. Not streamed on this laptop |
| 3 | 5000 Mbit/s | 0 gaps in the same 1,800 + 2,400 frames |

- Link speed found only one of the two bad cables. A cable that links at 5000 Mbit/s can still lose frames.
- A USB 2.0 cable is not always a failure: the camera fell back to USB 2 and kept its rate when frames were small. A brighter scene makes bigger frames and could then exceed USB 2.
- On the Aura the driver option `nodrop` was 0: the driver threw damaged frames away itself, no buffer had the error flag, and only gaps in the frame sequence number showed the loss. The driver's statistics reported 0 errors; the cause ("USB isochronous frame lost (-71)") showed only in the driver trace. On this laptop `nodrop` is 1 (read, not changed), so a damaged frame is delivered with the error flag, as in section 3. A program must count both: flagged frames and sequence gaps.
- Check for each camera, cable and port before a long recording: (1) the camera's `speed` in sysfs is 5000 for a USB 3 camera (the camera list of `run_laptop.py` now warns when a USB 3 camera runs at USB 2 speed); (2) about 15 s at the fastest mode with 0 sequence gaps; (3) with gaps, change the cable before suspecting the camera.
- On this laptop the Global Shutter ran at 5000 Mbit/s in `long_trial_3` with 0 of 8,652 frames lost at 720p200.

## 5. Setup 1: both OV9281s and the Global Shutter, direct to the laptop

All three cameras and the built-in webcam recorded together. Each result here rests on one run: uncertain.

### Two-hour recording (`setup1_long_20261222T000307Z`)

| | OV9281, port 1 | OV9281, port 2 | Global Shutter | Built-in webcam |
|---|---|---|---|---|
| Mode (MJPEG), the fastest of each | 1280x800@120 | 1280x800@120 | 1280x720@200 | 1280x720@30 |
| Reached 7,200 s | yes | yes | yes | yes |
| Average fps | 120.147 | 120.147 | 200.267 | 30.070 |
| Lowest minute, fps | 120.141 | 120.141 | 200.263 | 30.069 |
| Frames | 865,063 | 865,063 | 1,441,924 | 216,506 |
| Sequence gaps | 0 | 0 | 0 | 0 |
| Damaged frames (error flag) | 0 | 0 | 1 | 1 |
| Longest gap, ms | 12.1 | 12.3 | 8.3 | 36.2 |
| Frames not written | 0 | 0 | 0 | 0 |
| CPU, % of one core | 3.3 | 2.9 | 3.9 | 1.2 |

- The two damaged frames lie in the last 2.5 s, while the cameras were stopped one after another: the stop effect of section 3.
- Whole-machine CPU 1 to 7 %; temperature 51 to 68 deg C; on mains; screen on and unlocked for the whole time.
- Free disk fell from 127 GB to the 20 GB limit after about 60 min; from then on the writer deleted its own oldest video, and no frame was left unwritten.
- Every frame has the camera's stamp and the laptop's time (3.4 million rows).
- The quick check of every mode before the recording (L-RATE) passed for all cameras. In the two shorter runs of the same day one OV9281 lost 1 of 92 frames in a 3 s check of a 30 fps mode (`long_trial_2`, `load_trial_1`); cause not known.

### Frames arrive in steps of 4 ms (`long_trial_4`, and the recording above)

The camera stamps of the Global Shutter are 4.993 ms apart on every frame, but the driver's time and the arrival time are 4 ms apart mostly and 8 ms about one time in four (358,074 of 1,441,924 frames more than 1.5 frame times after the frame before). The OV9281 frames arrive 8 or 12 ms apart. So the laptop hands frames over in steps of 4 ms: an arrival time is up to 4 ms late, the camera stamp is not. The test's count of late frames says nothing at 200 fps; it is not part of a pass limit.

### Camera clocks over two hours (same recording)

One straight line from camera stamp to laptop time, fitted to the earliest arrival of each 2,000 frames:

| Camera | Rate against nominal | Spread around the line |
|---|---|---|
| OV9281, port 1 and port 2 | -0.49 ppm of 48 MHz, both; they differ by 0.002 ppm | -0.1 to +0.4 ms |
| Global Shutter | 124,691,424 ticks/s; nominal not known | -0.3 to +0.6 ms |
| Built-in webcam | -17 ppm of 15 MHz | -2.5 to +1.4 ms |

The first frame after opening has a wrong stamp: 43 ms off on both OV9281s, 19 s off on the Global Shutter. No other frame is more than 20 ms off the line.

### Port swap (`setup1_identity_before_20261221T234357Z`, `setup1_identity_swapped_20261221T234440Z`)

- Both OV9281s report the same serial text, so `/dev/v4l/by-id` has one name for the two and only one camera gets it. Only the port tells them apart (`by-path`, or the sysfs port path).
- After the swap each port key pointed at the other physical camera. Nothing on Linux showed that the two had changed places.
- The Global Shutter has its own serial and kept its key.
- `/dev/videoN` numbers follow the order of plugging in, not the port: after the swap video0 was on port 2 and video4 on port 1; after a restart the numbers had changed again.
- Restart with no plug moved (`setup1_identity_rebooted_20261222T125149Z`): every key was the same as before the restart, the port keys of both OV9281s and the serial key of the Global Shutter; the `by-path` names too. 20 of 20 repeated listings agreed in each run.
- The one `by-id` name of the OV9281s went to the camera with the higher video number in all three runs: port 2 before the swap, port 1 after it, port 2 after the restart. It names neither a camera nor a port reliably.

### Main tests (`setup1_main_20261221T234444Z`)

50 open and close cycles passed with each method (raw V4L2, PyAV in one process and in a process per cycle, OpenCV). The other ratings repeat sections 1 and 2. The desktop check could not read the PipeWire list, a fault of the test (output cut at 20,000 characters), fixed and repeated in `desk_check_1`.

### Ten minutes while another program compiled (`load_trial_1`)

- Whole-machine CPU 4 to 70 % by minute, temperature up to 100 deg C. All four cameras kept their rate (lowest minutes 120.141, 120.141, 200.263, 30.069 fps), no sequence gap, no frame unwritten.
- One damaged frame on each of the four cameras within the same 8 ms, about 3 min in. The cameras are on two USB buses of one xHCI controller, and no camera was being stopped, so this comes from the laptop, not from a camera or cable. The compile load had ended about 40 s before; at that moment the other program downloaded files over Wi-Fi. No kernel message. Cause not known; one event.
- For three of the four frames the error flag was the only sign: they have a complete JPEG start and end. The webcam's frame also lacks its JPEG end.

### A stopped camera can keep its USB bandwidth ("Not enough bandwidth" at a stop)

From the result files of `setup1_long_20261222T000307Z` and `load_trial_1` (same numbers in both) and the kernel log:

- When a USB 2 camera stops while the Global Shutter still streams, the controller refuses the camera's change back to its idle setting ("Not enough bandwidth for altsetting 0"). The stop itself reports no error. The camera no longer streams but still holds its reservation (alt 11 for an OV9281, alt 7 for the webcam).
- The suite checks for this after each stop and tries a start and stop every 0.25 s. Each try is refused (ENOSPC) and logs about four kernel lines; that is where the 114 to 230 lines come from. The reservation was freed after 1.9 s (webcam), 2.5 s and 3.0 s (OV9281s), 8 to 12 tries: when the Global Shutter had stopped.
- A program that only stops would leave the reservation in place until the camera's next start and stop. A camera that starts in that state can get damaged first frames (seen earlier in these tests, which is why the check exists).
- It needs the Global Shutter to be streaming (`bandwidth_stops_1`, 9 rounds of each case, all four cameras at 30/120/120/200 fps, stops 0.7 s apart):

| Case | USB 2 cameras that kept their reservation | Until | Kernel lines per round |
|---|---|---|---|
| Global Shutter stops last | all three, in 9 of 9 rounds | the Global Shutter stopped (2.1 to 3.5 s) | 130 to 134 |
| Global Shutter stops first | only the camera that stops next, in 9 of 9 rounds | 0.62 to 0.65 s later | 10 |
| Global Shutter does not run | none | - | 0 |

- So: stop the camera with the largest reservation first, and check the reservation after a stop (sysfs: the alternate setting of the streaming interface is not 0) before starting another stream. In every round the retries freed it; no camera failed to open.
- Not known: why the first camera after the Global Shutter is still refused for 0.6 s, and whether another USB 3 camera at a high rate does the same.

### What costs frames: quiet, Wi-Fi, disk and CPU load (night of 2026-12-21, all four cameras, same modes)

| Run | Load | Frames lost or damaged |
|---|---|---|
| `quiet_trial_1`, 2 h 42 min | none | 1 sequence gap of the Global Shutter at 85 min (1 of 1,946,597); no damaged frame |
| `cause_trial_1`, four quiet phases of 20 min | none | 1 sequence gap of the Global Shutter; two pairs of damaged webcam frames |
| `cause_trial_1`, downloads | 60 downloads over Wi-Fi, 3.1 GB, 40 of them written to disk and hashed | none |
| `cause_trial_1`, disk | 20 writes of 1 GB with fsync | none |
| `cause_trial_1`, CPU | 20 bursts of 20 s, a busy loop on each of the 12 threads | 3 sequence gaps of the Global Shutter, in 2 bursts |
| `cause_trial_1`, CPU then downloads | 20 bursts, each followed by 2 downloads | about 14 frames on all four cameras, all in the CPU part; in one burst all four cameras within 0.8 s |

- All cameras kept their rate in every minute (lowest: 200.18, 120.13, 120.14, 30.07 fps) and no frame was left unwritten. The script and its log of actions are in the folder (`disturb.py`, `events.jsonl`).
- Under full CPU load the losses are sequence gaps, not flagged frames, on the OV9281s and the Global Shutter, and they come with arrival gaps of 16 to 33 ms. Most fall 7.4 to 8.9 s after the start of a burst, some at 2 to 3 s. The reason for that time is not known.
- It is not heat: in `throttle_check_1` (4 bursts of the same load, no camera, sampled every 0.1 s) the processor reached 85 to 90 deg C, stayed at 4.0 GHz and did not throttle once. The package power limit has a time window of 28 s.
- Wi-Fi and disk activity cost nothing. The event of `load_trial_1` (one flagged frame on all four cameras in 8 ms) was not reproduced as such; the closest is the one burst that hit all four cameras.
- Compiling on all cores (`load_trial_1`) cost far less than busy loops on all 12 threads. One run of each: uncertain.

### First frame of an OV9281 (`ov9281_starts_1`)

300 starts of 3 s, one camera at a time (two cameras, 1280x800@30, 1280x720@30, 1280x800@120, 50 each): in 16 starts (5 %) the first frame was damaged, in no start any other frame, and no sequence gap. This explains the "1 of 92 lost" of the quick mode checks. Together with the wrong stamp of the first frame: drop the first frame after every start.

## 6. USB bandwidth: reserved against needed

Full tables and the reasoning are in `research/usb_cameras/bandwidth/linux/MJPEG_BANDWIDTH_NOTE.md`. Source of the figures: `L-RATE.json` in `setup1_long_20261222T000307Z`; one run, so uncertain. "Needed" is the largest frame of a 3 s check times the frame rate and depends on the scene.

| Camera | Mode (MJPEG) | Reserved, MB/s | Needed, MB/s |
|---|---|---|---|
| OV9281 | 1024x768@30 | 15.9 | 1.6 to 1.7 |
| OV9281 | 1280x720@30, 1280x800@30 | 23.0 | 1.9 to 2.3 |
| OV9281 | every mode at 60 or 120 fps | 24.5 | 3.2 to 15.4 |
| Built-in webcam | 1280x720@30 | 24.5 | 3.9 |
| Global Shutter | every size at 30 fps | 81.9 | 1.2 to 2.9 |
| Global Shutter | every size at 60 fps | 131.1 | 2.5 to 5.7 |
| Global Shutter | 80 to 150 fps | 196.6 | 3.3 to 11.2 |
| Global Shutter | 1280x720@200 | 393.2 | 8.2 |

- 24.5 MB/s is the largest reservation USB 2 allows one pipe, 393.2 MB/s the largest USB 3 allows. The cameras reserve 1.6 to 66 times what they send.
- Highest rates in longer recordings: OV9281 15.3 MB/s at 1280x800@120, Global Shutter 16.2 MB/s at 1280x720@200 in a bright scene.
- The driver option `quirks=0x80` (fix bandwidth) cannot help MJPEG: in the kernel 7.0 source of `uvcvideo` it is applied only to uncompressed formats. Read in the source, not tested here. Its effect on YUYV is not tested.
- The two AR0234s, the Logitech cameras and the Kiyo Pro are not measured for this.
- A viewer that shows the live data rate of each camera is in `research/usb_cameras/suite/linux/helpers/focus_view.py` (guide: `FOCUS_VIEW.md`). Its overlay is not yet tried on the test cameras.

## 7. Not done yet

- Setup 2 (AR0234 mono, AR0234 colour, C922), setup 3 with SkellyCam's own capture, and setup 4 with the hub: on hold since 2026-12-22, while a bandwidth stress-test setup is planned.
- What a bandwidth refusal looks like at a camera start through a hub, and a test of `quirks=0x10080` with MJPEG and YUYV.
- The cause of the frames lost about 8 s into a CPU burst (section 5).

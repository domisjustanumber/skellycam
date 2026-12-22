# Research note: USB bandwidth that MJPEG cameras reserve, and how many cameras fit

Date: 2026-12-22. Status: a note, not a plan. Nothing here is built. Direction: if the figures hold, patch the driver for measured cameras. That needs the patch and, first, the safe maximum of each camera (last section).

## The problem

A UVC camera sends video over an isochronous USB pipe. Before it streams, the host reserves a fixed share of the bus for it. The camera states the share it wants, and Linux (`uvcvideo`) picks the smallest of the camera's alternate settings that covers it. For MJPEG the cameras we measured ask for far more than they send. When the reservations no longer fit, the next camera is refused ("Not enough bandwidth", ENOSPC), although the data itself would fit easily.

## What the cameras reserve and what they send (measured)

One Ubuntu laptop, kernel 7.0, each camera on its own port of an Intel xHCI controller, MJPEG. "Needed" is the largest frame of a 3 s check times the frame rate, so it depends on the scene. Source: `L-RATE.json` in `results/linux/laptop/setup1_long_20261222T000307Z`; one run.

| Camera | Link | Mode | Reserved, MB/s | Needed, MB/s | Reserved / needed |
|---|---|---|---|---|---|
| DECXIN OV9281 (1bcf:2cd1) | USB 2 | 1024x768@30 | 15.9 | 1.6 to 1.7 | 9 to 10 |
| | | 1280x720@30, 1280x800@30 | 23.0 | 1.9 to 2.3 | 10 to 12 |
| | | every mode at 60 or 120 fps | 24.5 | 3.2 to 15.4 | 1.6 to 7.6 |
| Built-in webcam (0bda:5521) | USB 2 | 1280x720@30 | 24.5 | 3.9 | 6 |
| ELP AR0234 "Global Shutter" (32e4:5234) | USB 3, 5 Gbit/s | every size at 30 fps | 81.9 | 1.2 to 2.9 | 29 to 66 |
| | | every size at 60 fps | 131.1 | 2.5 to 5.7 | 23 to 53 |
| | | 80 to 150 fps | 196.6 | 3.3 to 11.2 | 17 to 60 |
| | | 1280x720@200 | 393.2 | 8.2 | 48 |

- 24.5 MB/s is the largest reservation USB 2 allows one pipe (3 x 1020 bytes in each of 8,000 microframes per second). 393.2 MB/s is the largest USB 3 allows one pipe (48 x 1024 bytes per interval).
- The highest rates seen in longer recordings: OV9281 15.3 MB/s at 1280x800@120, Global Shutter 16.2 MB/s at 1280x720@200 in a bright scene.
- The two DECXIN AR0234 cameras (1bcf:2d50), the Logitech cameras and the Kiyo Pro are not measured for this yet.

## How many cameras fit on one USB bus, if the reservation counts

This is arithmetic, not a measurement. Budget = data rate of the link times the share that a host gives to reserved transfers (80 % on USB 2, 90 % on USB 3; the Linux xHCI figures, from memory). Packet overhead is left out, so a count marked * uses more than 95 % of the budget and can be one too high. Controllers can have further limits of their own.

"One bus" means: one USB 2 port of an xHCI controller with everything behind it, or the upstream link of a USB 3 hub. On this laptop each port is a bus of its own; three USB 2 cameras with a full reservation each ran together on three ports.

| Bus | Budget, MB/s | OV9281, 24.5 | OV9281 at 30 fps, 23.0 | OV9281 1024x768@30, 15.9 | Global Shutter at 30 fps, 81.9 | at 60 fps, 131.1 | at 80 to 150 fps, 196.6 | at 720p200, 393.2 |
|---|---|---|---|---|---|---|---|---|
| USB 2.0, 480 Mbit/s | 48 | 1 | 2 * | 3 * | - | - | - | - |
| USB 3.2 Gen 1, 5 Gbit/s | 450 | - | - | - | 5 | 3 | 2 | 1 |
| USB 3.2 Gen 2, 10 Gbit/s | 1,091 | - | - | - | 13 * | 8 * | 5 | 2 |
| USB 3.2 Gen 2x2, 20 Gbit/s | 2,182 | - | - | - | 26 * | 16 * | 11 * | 5 |

- A USB 2 camera uses the USB 2 wires of any port or hub. A USB 3 hub or a faster USB 3 port gives it nothing: all USB 2 cameras behind one hub share 48 MB/s.
- The Global Shutter has a 5 Gbit/s link. The 10 and 20 Gbit/s rows apply to several such cameras behind one hub with that upstream link.
- Through a USB 2 cable the Global Shutter runs as a USB 2 camera. Its reservations in that case are not measured.
- Not tested: two USB 3 cameras together, and any hub. The hub step of the laptop tests (setup 4) measures the USB 2 case.

## The same reservations over Ethernet

If a link had to carry the reserved rate of each camera (1 MB/s = 8 Mbit/s). "Planned" keeps the link at 80 % or less, for packet overhead and bursts; this share is an assumption.

| Reservation | Mbit/s | 1 Gbit/s: full | planned | 2.5 Gbit/s: full | planned |
|---|---|---|---|---|---|
| OV9281, 60 or 120 fps; webcam | 196 | 5 * | 4 | 12 | 10 |
| OV9281, 1280x720@30 or 1280x800@30 | 184 | 5 | 4 | 13 * | 10 |
| OV9281, 1024x768@30 | 127 | 7 | 6 | 19 * | 15 |
| Global Shutter, 30 fps | 655 | 1 | 1 | 3 | 3 |
| Global Shutter, 60 fps | 1,049 | 0 | 0 | 2 | 1 |
| Global Shutter, 80 to 150 fps | 1,573 | 0 | 0 | 1 | 1 |
| Global Shutter, 1280x720@200 | 3,146 | 0 | 0 | 0 | 0 |

For comparison, the rate that the cameras really sent. A network carries what is sent, not what USB reserved:

| Camera and mode | Highest seen, Mbit/s | 1 Gbit/s: full | planned | 2.5 Gbit/s: full | planned |
|---|---|---|---|---|---|
| OV9281, 1280x800@120 | 123 | 8 * | 6 | 20 * | 16 |
| OV9281, 1280x720@30 | 16 | 61 * | 49 | 154 * | 123 |
| Global Shutter, 1280x720@200 | 129 | 7 | 6 | 19 * | 15 |
| Global Shutter, 1920x1200@120 | 90 | 11 * | 8 | 27 * | 22 |

These depend on scene, light, focus and exposure. The same OV9281 model sent 6.4 and 13.9 MB/s in one recording, pointed at different things.

## Can the reservation be cut to what the camera sends?

Not with a setting.

- The driver's `quirks` flag `UVC_QUIRK_FIX_BANDWIDTH` (0x80) replaces the camera's request with an estimate from frame size and rate, but only for uncompressed formats. The condition in `uvc_fixup_video_ctrl` (`drivers/media/usb/uvc/uvc_video.c`, Linux v7.0) starts with `!(format->flags & UVC_FMT_FLAG_COMPRESSED)`. MJPEG is skipped. Not yet confirmed by a measurement here.
- User space cannot choose the alternate setting of a camera that the kernel driver holds.

Three ways it could be done:

| Way | What changes | Keeps V4L2, controls, timestamps | Cost on each machine |
|---|---|---|---|
| Patch `uvcvideo`: for listed cameras and modes, replace the requested payload size with a measured cap | a few lines and a table of caps | yes | a patched module (DKMS); with Secure Boot a signing key must be enrolled |
| A driver in user space (libusb, libuvc) that picks the alternate setting itself | the whole capture path | no | one udev rule |
| The same patch accepted into Linux | as the first | yes | none, once distributions ship it |

What a cap would gain, from the table above: much at 30 fps (an OV9281 needs about 2 MB/s and reserves 23), little at 120 fps (it needs up to 15.4 and the next smaller setting is 15.9). For the Global Shutter the smallest setting that fits is 17 to 66 times smaller than the one it gets.

Risks that a test would have to cover for each camera model and firmware:

- Some cameras may truncate, drop or stall when a frame does not fit the smaller setting.
- The cap must cover the largest frame (a sharp, bright, detailed scene) plus packet headers and a margin, not the average.
- Windows makes the same reservations with its own driver; a Linux patch gives no gain there.

## Without changing drivers

- One camera per port, no shared hub, where each port is its own bus.
- Modes for which the camera asks for less (see the first table; the Global Shutter asks for a fifth at 30 fps of what it asks at 200).
- Stop the camera with the largest reservation first, and check that a stopped camera has given its reservation back (see FINDINGS.md of the laptop results, section 5).
- More buses: a PCIe card with several independent controllers.
- Cameras that use bulk transfers reserve nothing; none of the tested cameras does.
- Several small computers that each read a few cameras and send the frames over Ethernet.

## Finding the safe maximum of a camera (proposal, not built)

A cap is only safe if no scene makes the camera send more. So the test must look for the largest frame a camera can produce in each mode, and for what the camera does when a frame does not fit.

What is known:

- The size the camera declares is no help: all four cameras declare 1,843,200 bytes per frame for 1280x720 MJPEG (two bytes per pixel), which at 120 fps is nine times what USB 2 can carry.
- A JPEG is largest when every pixel differs from its neighbours at full contrast (noise), in sharp focus, at a middle brightness. Flat, dark, clipped or blurred pictures are small. Sensor noise at high gain counts too.
- In one 3 s recording the Global Shutter used two different JPEG headers and the OV9281s one. A changing header can mean that the camera adapts its compression to the frame size. Not examined yet.

Proposed setup: a screen that the test controls, one camera at a time in front of it.

1. The test shows a pattern, reads the size of the compressed frames, and changes the pattern to make them larger: size of the noise blocks (1 to 8 screen pixels), contrast, mean brightness, grey or colour noise.
2. It does the same with the camera's own settings: gain, exposure, sharpness, contrast, gamma.
3. Focus by the same number: the largest frame is the sharpest picture.
4. For each mode it records the largest frame, the largest rate over one second, and whether the JPEG header changed.
5. Where the largest frame times the frame rate comes near the reservation the camera has today, it records what the camera does: lost frames, cut frames, a lower rate, or a stop. A cap that is too small would cause the same behaviour, so this is the most important result.

The screen:

- It must fill the camera's view, and show at least as many pixels as the camera mode has across that view; twice as many is better, so that a noise block can be matched to one camera pixel. For 1280x800 a 1920x1080 screen is enough. For 1920x1200 a 3840x2160 screen is wanted.
- Size follows from the lens: a screen of width w fills a view of angle a from the distance w / (2 tan(a/2)). A 27 inch screen (60 cm wide) fills a 90 degree lens from 30 cm; the lens must focus that near.
- An LCD at full brightness, so that the backlight does not flicker in exposures of a few milliseconds. A still pattern needs no fast refresh.

Cross-checks that need no screen: the lens cap off in a bright detailed scene at the highest gain; a printed noise chart under a strong lamp (no pixel grid, no refresh).

Limits of the method: the lens blurs detail at the scale of one pixel, so a screen can fall short of the true maximum; the result holds for one firmware, one lens and the settings tried. A margin on top of the measured maximum is needed, and SkellyCam must detect a frame that did not fit (error flag, or a missing JPEG end).

## Starting points for planning the test setup

- Branch `dom/linux-camera-tests`. This note, `FOCUS_VIEW.md` and `helpers/focus_view.py` in `suite/linux/` are on the branch. The laptop results under `results/linux/laptop/` are not committed yet and exist only on the test laptop.
- `suite/linux/helpers/focus_view.py` already shows the compressed frame size of each camera live, with its peak (see `suite/linux/FOCUS_VIEW.md`). It reads the frames as the camera sent them, so it is a base for the pattern search.
- `suite/linux/linuxlib/camworker.py` reads cameras through V4L2 and logs, for every frame, its size, the driver's error flag, the JPEG start and end, and a hash of the JPEG header. The quick mode check (`tests/l_rate.py`) already writes reserved against needed bandwidth per mode.
- The laptop's own screen is 1920x1080: enough for a first try with an OV9281 (up to 1280x800), not for the 1920x1200 cameras.
- Cameras at hand: two DECXIN OV9281 (USB 2, mono), DECXIN AR0234 mono and colour (1bcf:2d50), ELP AR0234 "Global Shutter" (USB 3), Logitech C922 and C930e, a generic camera, Razer Kiyo Pro. All but the Logitech cameras and the Kiyo Pro have manual lenses; the Global Shutter lists focus controls that do nothing.
- Open questions for the plan: does each camera adapt its compression (changing JPEG header) or not; what does it do when a frame does not fit; how near can each lens focus; which margin over the measured peak; how to repeat the test for a new firmware.
- Rules of the laptop tests that still apply: no sudo, no driver settings, no unbind or reset of a USB device without the user's say; camera images and recordings stay outside the repository.

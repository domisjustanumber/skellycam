# Camera tests on the Ubuntu laptop

This text uses ASD-STE100 Simplified Technical English.

The tests measure how USB cameras operate on one Ubuntu laptop. They answer these questions:

- How fast does each camera really run, and for how long is it stable?
- How much USB bandwidth does the driver reserve, and how much do the frames need?
- What happens when the cameras ask for too much bandwidth? Does the driver flag `quirks` help?
- Which name of a camera stays the same after a new port or a restart?
- Do the formats, the controls, the timestamps, and the open and close cycles work?

## Before you start

1. Connect the power supply. Keep the lid open.
2. Switch automatic suspend off in the power settings.
3. Log in to the desktop. Open a terminal there. Do not use SSH.
4. Close each program that uses a camera.
5. Point the cameras at a lit scene with detail. Keep the light on during the long recordings.
6. Get the branch:

```sh
git clone --branch dom/linux-camera-tests https://github.com/domisjustanumber/skellycam.git
cd skellycam
python3 research/usb_cameras/suite/linux/run_laptop.py check
```

`check` opens no camera. It shows the cameras, the free disk space and the power state.
The first test run installs `uv` for your user only. It then gets Python and the packages.

## The steps

Run each step with `python3 research/usb_cameras/suite/linux/run_laptop.py <step>`.
Each step tells you which cameras to connect. The built-in camera takes part in each step.

| Step | Cameras | What you do | Time |
|---|---|---|---|
| `1` | 2 x DECXIN 2cd1, Global Shutter | Swap the two DECXIN plugs once. Then you can leave. | about 2 h 40 min |
| `reboot` | The same. Restart the laptop first. Do not move a plug. | Nothing | 1 min |
| `2` | 2 x DECXIN 2d50, C922 | Swap the two DECXIN plugs once. Then you can leave. | about 2 h 40 min |
| `3` | C930e, generic camera, Kiyo Pro | You can leave immediately. | about 2 h 40 min |
| `4` | C922, C930e, generic camera, all on one USB 2.0 hub | Give the `sudo` password. Replug the hub three times. | about 15 min |
| `app` | The cameras of step `3` or `4` | Nothing | about 5 min |
| `finish` | None | Read the summary. Answer `y` to commit and push. | 1 min |

The times are estimates. No step ran on a real camera before this branch was made.

- To make the long recording shorter, add `--hours 0.5`.
- To stop a step, press Ctrl+C. You can run each step again. Each run has its own folder.
- `app` installs SkellyCam with `uv` first. This is a large download.

**If the Kiyo Pro stops, do nothing.** Let the step end. The tests leave the camera alone after that. Then unplug it
and connect it again before the next step.

## The long recording

Short trials find the fastest modes that all cameras of the setup hold together. The recording then writes the JPEG
frames of the cameras to the disk for 2 hours. When less than 20 GB is free, it deletes its own oldest files and goes
on. It deletes no other file. The generic camera takes no part, because it reaches only 25 fps.

## The driver flag

Only step `4` changes the driver, and only this step uses `sudo`. It writes two parameters of `uvcvideo`:

- `trace=0x400`: the driver writes the bandwidth that it reserves to the kernel log.
- `quirks=0x10080`: the driver calculates the bandwidth from the image size (bit `0x80`). The bit `0x10000` keeps the
  fix that the driver already has for the C922.

The step puts the old values back, also after Ctrl+C. A restart also removes them.
In the kernel source, the calculation applies only to uncompressed formats. Thus the step tests MJPEG and YUYV.

## The results

- The text results go to `research/usb_cameras/results/linux/laptop/`. `finish` writes `SUMMARY.md` there.
- `finish` removes the host name, the user name, the home path, IP addresses, email addresses and camera serials.
  It commits only when `git config user.email` is a GitHub noreply address.
- The camera images stay on the laptop in `~/skellycam-raw/`. Git never gets them. Delete that folder when you do not
  need it.

## What can be different on another system

The results are facts about this laptop, its kernel and these cameras. These parts depend on the kernel:

| Kernel | Difference |
|---|---|
| Before 6.14 | The driver drops a damaged frame and does not report it. From 6.14 it marks the frame. |
| 6.16 and later | The camera gets power only when a program needs it. The time to open a camera can change. |
| 7.0 and later, and some older kernels with the fix | The driver switches a USB power mode (LPM) off for the Kiyo Pro. |

The USB controller of the laptop sets how many cameras fit on one port. The distribution sets the desktop services and
the packages, but not the driver.

## Choices for these runs

| ID | Choice |
|---|---|
| LQ1 | The tests read the cameras directly through V4L2. SkellyCam itself gets one short run. |
| LQ2 | One script can use `sudo` for `quirks` and `trace`. No script unbinds or replaces a driver. |
| LQ3 | The four setups above, with one swap of the equal cameras and one restart. |
| LQ4 | One recording of 2 hours for each of the setups 1 to 3, without the generic camera. |
| LQ5 | The recording deletes its own oldest files and leaves 20 GB free. |
| LQ6 | The tests use only the kernel that is on the laptop. |
| LQ7 | The branch holds only the Linux tests and the text results. |

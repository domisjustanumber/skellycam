# Focus view: aim, focus, and see the data rate of each camera

`helpers/focus_view.py` shows a live picture of every connected USB camera with numbers on top. Use it to point and focus the cameras before a test, and to see how much data each camera sends for the scene in front of it.

It works on Linux only. It does not show a built-in webcam or a Razer Kiyo Pro.

## Run it

1. Connect the cameras. Close every other program that uses them.
2. From the repository folder, run:

   ```
   uv run research/usb_cameras/suite/linux/helpers/focus_view.py
   ```

   `uv` installs what the tool needs on the first run.
3. Press `q` or `Esc` in the window to close it. The terminal then prints the best sharpness and the frame size of each camera.

To close it by itself after some seconds, add the number: `... focus_view.py 60`.

## What the lines mean

Each camera has five lines. The view always runs at 1280x720, 30 frames per second, MJPEG.

| Line | Meaning |
|---|---|
| `port 1-2  1bcf:2cd1  sharp 412  best 530` | USB port and USB id of the camera. `sharp` is the sharpness of the picture now and `best` is the highest value so far. Turn the lens until `sharp` is as close to `best` as it gets. The number only compares one camera with itself in one scene. |
| `95 KB per frame (peak 118) at 1280x720` | Size of the compressed frames that the camera sends, averaged over the last frames, and the largest value so far. |
| `MB/s at 30/60/120 fps: 2.9 / 5.7 / 11.4` | The data rate in megabytes per second if the camera sent frames of this size at these frame rates. A camera on a USB 3 link also gets 200 fps. |
| `USB 2 limit 24.5 MB/s: 47 % at 120 fps` | How much of what one USB 2 camera can send at most. Red above 20 MB/s. A camera on a USB 3 link shows `USB 3 link` here. |
| `Mbit/s at 30/60/120 fps: 23 / 46 / 91` | The same rates in megabits per second, for a network. |

## How to read the data rate

- The cameras compress each frame, so the rate follows the picture. A sharp picture with fine detail gives large frames; a blurred, dark or plain picture gives small ones. Point the camera at the real scene, in the real light, in focus.
- The rates at 60, 120 and 200 fps assume that the frame size stays the same. Only 30 fps is measured.
- A mode with more pixels needs more: 1280x800 has about 11 % more pixels than 1280x720.
- The view uses the exposure that the camera has at that moment. A test or a recording that sets the exposure by hand can give other frame sizes.
- The figures are what the camera sends. A USB 2 camera still reserves its full share of the USB bus, whatever it sends.

# The trials and the limits of the long fast runs

This file is the evidence of [ADR-Y9XC](../entries/Y9XC-the-long-fast-runs.md). "Item" is an item of its Decision section.

## The trials

The long runs have not started. The trials ran one time each, at 769f835e, on 2026-12-24 [M]. All four cameras ran in each mode. The
driver lost no image. No image was corrupt, black, broken or repeated.

| Trial | MB/s | Skipped images that the rates do not explain, of all | Verdict |
|---|---|---|---|
| T1: 720p60 | 31 | 0 | reliable |
| T2: 720p120 | 64 | 0 | reliable |
| T3: 1080p60 | 56 | 0 | reliable |
| T4: 1080p120, with the clock data | 115 | 22 to 23 of 7,200 for each camera (0.3 %) | not reliable |
| T4 again, with no clock data | 116 | 5 to 6 of 7,200 for each camera (0.08 %) | not reliable |
| T5A: 720p120, 3 cameras | 57 | 1 to 2.2 of 8,400 for each camera (0.03 %) | not reliable |
| T5B: 720p200, the Global Shutter | 10 | 4 of 12,000 (0.03 %) | not reliable |

- The clock data can cost images at 115 MB/s. One pair of trials does not prove it [NV]. The long F4 and F5 run with no clock data.
- The limit of 2 images does not change with the length, so it is strict for a long run. The summary also gives the share.
- The transfers of the USB driver take a part of the time. A transfer has [at most 32
  packets](https://github.com/torvalds/linux/blob/028ef9c96e96197026887c0f092424679298aae8/drivers/media/usb/uvc/uvc_video.c#L1807-L1813)
  (`UVC_MAX_PACKETS`), and these cameras have one packet each 125 µs (`bInterval` 1). So the app gets data each 4 ms. In the trials 92
  to 99 % of the times between two arrivals are within 0.25 ms of a multiple of 4 ms (the script below) [M]. At 200 fps, images thus arrive 4 or 8 ms
  apart, not 5.

## The limits

The limits [M], from saved runs of 2026-12-21 to 2026-12-24, Python 3.13.18, script
[`rates_of_the_fast_run_cameras.py`](../scripts/rates_of_the_fast_run_cameras.py):

| Runs | Result |
|---|---|
| N4 of T-UNX-170: 7 cameras, 1800 s at 30 fps, no image lost by the driver | 0 to 252 images skipped, -1.3 to 0 not explained by the rates |
| N1, N2, N3 and N6: 1 to 7 cameras, 30 to 300 s | 0 to 41 skipped, -2.4 to 0 not explained |
| Both AR0234 in N1, N2, N4 and N6 | 0.9982 to 0.9983 of the asked 30 fps |
| Global Shutter, 162 runs of 3 to 60 s at 60 to 200 fps, 720p and larger | 0.9949 to 1.0018 of the asked rate |
| OV9281, 74 runs of 3 to 60 s at 60 and 120 fps, 720p and larger | 1.0000 to 1.0027 of the asked rate |

In N1 to N6 the longest time between two images is 48.6 ms at 30 fps, by the stamps [M]. This is 15 ms late. The lateness can be
the same at a faster rate, so the limit is at least one period and 25 ms: 50 ms at 60 fps, 33.3 ms at 120 and 30 ms at 200. The check
uses the stamps: they tell when the camera gave the image. The arrival also has the wait of the USB transfer and of the computer. In
the trials the longest time is 1.05 periods by the stamps, and 25.7 ms at 120 fps and 15.5 ms at 200 fps by the arrival [M].

The timers of item 12 cost 2.0 to 2.1 µs for each image, and 4.4 to 4.6 µs with a row (100,000 and 20,000 calls, 3 times, an
empty loop, the same script) [M].

The largest difference is 0.51 %, and the limit is two times that. In the trials both AR0234 gave 59.94 fps of 60 and 120.08 fps of
120 (0.9990 to 1.0007) [M], so the limit is also good for them.

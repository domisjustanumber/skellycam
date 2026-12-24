# Evidence of V9AG: the corrupt images on the USB hub

The run of rule 1 of [ADR-V9AG](../entries/V9AG-the-run-for-the-cause-of-the-corrupt-images.md).

Tool: the hardware test T-UNX-160 of `specs/unix-capture.md` 6.3 (`skellycam/tests/capture/test_v4l2_hub_corrupt.py`), with
the code of the commit `fdc2822e` (Python 3.13.18). Command of each step: see the docstring of that file. Summary:
`uv run python -m skellycam.tests.capture.hub_corrupt_run <results>.jsonl`. The sections "The lost headers" and "The time of the
camera": `uv run python decisions/scripts/analyse_corrupt_run.py <results>.jsonl`. Date: 2026-12-23. System: the laptop of
[the evidence of ADR-4WZX](4WZX-linux-usb-camera-measurements.md), kernel 7.0.0-48. The hub: `05e3:0626` at USB 3 speed, in the
port 2 of the laptop. The camera under test: the AR0234 with the name `DCXIN Camera` (`1bcf:2d50`). Runs: 1 session, with 6
starts for each camera setting. The Razer Kiyo Pro was closed. The raw lines are not in git.

- The length and the kind of the cable of 10-F were not written down.
- No step stopped, and none ran again.
- Lines of the kernel log in the steps: `Failed to resubmit video URB (-1)` 4 times, one each in 02-B, 06-B, 08-C and 14-E.

## The corrupt images

| Step | Camera | fps | Images | Corrupt | for 1000 images | in each start | for each GB | Split | Cut | Only the flag | Sent Mbit/s | Reserved Mbit/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 01-A | main-AR0234 | 30 | 4465 | 139 | 31.13 | 20.2, 17.5, 22.8, 60.5, 40.3, 25.5 | 246.36 | 81 | 29 | 29 | 30.3 | 655.4 |
| 02-B | a-OV9281 | 30 | 4722 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 16.4 | 184.3 |
| 02-B | b-C922 | 30 | 4719 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 34.4 | 127.0 |
| 02-B | main-AR0234 | 30 | 4455 | 127 | 28.51 | 41.7, 24.2, 48.5, 20.2, 14.8, 21.6 | 225.73 | 63 | 35 | 29 | 30.3 | 655.4 |
| 03-A | main-AR0234 | 30 | 4453 | 92 | 20.66 | 13.5, 5.4, 10.8, 16.2, 40.4, 37.7 | 163.15 | 46 | 21 | 25 | 30.3 | 655.4 |
| 04-C | main-AR0234 | 30 | 4466 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 30.4 | 655.4 |
| 04-C | second-AR0234 | 30 | 4455 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 34.9 | 1966.1 |
| 05-A | main-AR0234 | 30 | 4458 | 178 | 39.93 | 56.6, 14.8, 41.8, 33.6, 48.5, 44.4 | 315.48 | 100 | 45 | 33 | 30.3 | 655.4 |
| 06-B | a-OV9281 | 30 | 4727 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 16.4 | 184.3 |
| 06-B | b-C922 | 30 | 4724 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 31.3 | 127.0 |
| 06-B | main-AR0234 | 30 | 4455 | 71 | 15.94 | 4.0, 2.7, 33.7, 9.4, 16.2, 29.6 | 126.05 | 38 | 23 | 10 | 30.3 | 655.4 |
| 07-A | main-AR0234 | 30 | 4459 | 274 | 61.45 | 52.5, 43.0, 71.2, 40.4, 75.5, 86.1 | 487.46 | 131 | 76 | 67 | 30.2 | 655.4 |
| 08-C | main-AR0234 | 30 | 4467 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 30.4 | 655.4 |
| 08-C | second-AR0234 | 30 | 4453 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 35.0 | 1966.1 |
| 09-A | main-AR0234 | 30 | 4452 | 55 | 12.35 | 2.7, 20.2, 0.0, 20.2, 14.8, 16.2 | 97.53 | 25 | 16 | 14 | 30.4 | 655.4 |
| 10-F | main-AR0234 | 30 | 4452 | 63 | 14.15 | 25.6, 14.8, 5.4, 10.8, 2.7, 25.6 | 121.84 | 36 | 17 | 10 | 27.8 | 655.4 |
| 11-A | main-AR0234 | 30 | 4453 | 90 | 20.21 | 26.8, 27.0, 12.1, 18.9, 18.9, 17.5 | 183.17 | 50 | 21 | 19 | 26.4 | 655.4 |
| 12-J | main-AR0234 | 30 | 4453 | 0 | 0.0 | 0.0, 0.0, 0.0, 0.0, 0.0, 0.0 | 0.0 | 0 | 0 | 0 | 26.4 | 655.4 |
| 13-A | main-AR0234 | 30 | 4453 | 15 | 3.37 | 0.0, 2.7, 14.8, 0.0, 1.3, 1.3 | 30.64 | 8 | 3 | 4 | 26.3 | 655.4 |
| 14-E | main-AR0234 | 60 | 4478 | 19 | 4.24 | 1.3, 0.0, 9.4, 0.0, 12.0, 2.7 | 38.48 | 9 | 4 | 6 | 52.9 | 1048.6 |
| 14-E | main-AR0234 | 90 | 4477 | 5 | 1.12 | 0.0, 2.7, 0.0, 0.0, 2.7, 1.3 | 10.12 | 3 | 0 | 2 | 79.3 | 1572.9 |
| 14-E | main-AR0234 | 120 | 4508 | 2 | 0.44 | 1.3, 0.0, 0.0, 1.3, 0.0, 0.0 | 4.0 | 0 | 1 | 1 | 106.4 | 1572.9 |

Each arm against A: "unclear", because the A steps differ 61.3 times as much as independent images would. Missing arms: D, G, H,
I, K and L. Overload: not decided. Cable, plug or signal: not decided.

With the second AR0234 streaming (04-C and 08-C), 0 of 8933 images of the camera under test were corrupt. The lowest A step
would give about 30. That second camera was in the hub, and did not stream, in each A step. With no hub (12-J), 0 of 4453 were
corrupt, and the lowest A step would give about 15. The rates of 14-E ran directly after an A step with 3.37 for 1000 images, so
the session does not show that a higher rate changes the share.

## The count of the images

The camera under test. The last column is without each PTS of a lost header.

| Step | fps | Starts | False "too fast" | Warning on / off | No start mark | Most buffers | Flagged | with bit 0x40 | Numbers too many / images with no number |
|---|---|---|---|---|---|---|---|---|---|
| 01-A | 30 | 6 | 0 | 6 / 0 | 4 | 5 | 116 | 77 | 0 / 0 |
| 02-B | 30 | 6 | 0 | 6 / 0 | 3 | 3 | 104 | 59 | 1 / 1 |
| 03-A | 30 | 6 | 0 | 5 / 0 | 0 | 5 | 77 | 49 | 0 / 0 |
| 04-C | 30 | 6 | 0 | 0 / 0 | 0 | 1 | 0 | 0 | 0 / 0 |
| 05-A | 30 | 6 | 0 | 6 / 0 | 4 | 3 | 145 | 89 | 0 / 0 |
| 06-B | 30 | 6 | 0 | 5 / 0 | 1 | 3 | 60 | 28 | 0 / 0 |
| 07-A | 30 | 6 | 0 | 6 / 0 | 8 | 5 | 229 | 137 | 0 / 0 |
| 08-C | 30 | 6 | 0 | 0 / 0 | 0 | 1 | 0 | 0 | 0 / 0 |
| 09-A | 30 | 6 | 0 | 5 / 0 | 3 | 3 | 47 | 27 | 0 / 0 |
| 10-F | 30 | 6 | 0 | 7 / 2 | 3 | 3 | 50 | 29 | 0 / 0 |
| 11-A | 30 | 6 | 0 | 6 / 0 | 1 | 5 | 82 | 43 | 0 / 0 |
| 12-J | 30 | 6 | 0 | 0 / 0 | 0 | 1 | 0 | 0 | 0 / 0 |
| 13-A | 30 | 6 | 0 | 2 / 1 | 0 | 3 | 13 | 10 | 0 / 0 |
| 14-E | 60 | 6 | 0 | 3 / 0 | 0 | 3 | 19 | 9 | 0 / 0 |
| 14-E | 90 | 6 | 0 | 2 / 0 | 0 | 3 | 5 | 2 | 0 / 0 |
| 14-E | 120 | 6 | 0 | 0 / 0 | 1 | 1 | 2 | 1 | 0 / 0 |

- The numbers of the app were right: no image had two numbers, and no image had no number. The one pair in 02-B is a lost
  header whose false PTS was near the right one by chance.
- The run itself printed up to 9761 numbers too many, and as many images with no number, in one step. 119 false PTS made
  these. It also printed 11 open cases. All 11 are false: in 9 the first data packet had no header, and in 2 a PTS was false.
- In the 599 split images, no later piece had a start mark, and no piece before the last had an end mark. In 9 split images the
  first piece had no start mark, and in 1 the last piece had no end mark.
- 560 of 949 flagged buffers had the bit 0x40 in a header of the metadata.

## The lost headers

- The camera sends a packet each 125 µs through the whole image: 267 at 30 fps, 133 at 60, 89 at 90 and 67 at 120.
- 634 packets had a header that is image data. In 159 of them the second byte was `ff`, and in all 159 a restart marker of the
  JPEG came directly after it. In 18 the header was `ff d8`, the start of the JPEG. Thus the 12 bytes of the UVC header were
  absent, and the data was there.
- A split image with such a packet has as many packets as a good image. When no wrong header shows, one packet is absent from
  the metadata: probably its false flags had no SCR bit.
- The lost headers are in each part of the image. Of 619 at 30 fps, 17 were in the first packet with image data, and an equal
  spread gives 2 to 3.
- They do not come in groups in time. A corrupt image came directly after a corrupt one 45 times, and 43 times by chance. In
  1 s, the variance of the count is 0.99 times the mean. But the starts differ much: 0 to 86 for 1000 images.

## The time of the camera

5509 good images are in the lines near a corrupt one. The clock model of the product was more than 5 ms wrong for 3183 of them.
For 421 of these, the time was inside the window of 200 ms, so the source gives it as `sample_ns`: 10 % were more than 133 ms
early, half more than 62 ms, and 90 % more than 11 ms. The code of the run gave the SCR of a lost header to the clock model. The
lines hold the time of the model, not `sample_ns` itself.
[ADR-56DX](../entries/56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md) corrects this: only a good image feeds the model.
In [the night of ADR-HW6T](HW6T-the-night-on-the-real-cameras.md), the corrected model was at most 0.15 ms wrong for 171 such images.

## The reads of a USB stick in the hub

Step N5 of [the night of ADR-HW6T](HW6T-the-night-on-the-real-cameras.md) had 40 starts for each row, with the camera alone:

| Reads of the stick | Images | Corrupt | for 1000 | Chance of the difference |
|---|---|---|---|---|
| none | 15711 | 382 | 24.3 | |
| 4 kB each 2 ms, 2 MB/s | 15695 | 414 | 26.4 | 0.42 |
| 64 kB each 2 ms, 33 MB/s | 15695 | 323 | 20.6 | 0.09 |

Thus ordinary traffic through the hub does not stop the corrupt images. A small effect of the large reads is not excluded.

## Guesses

These are not shown:

- The camera loses the header when it makes the packet. For it: the data is whole, and a bad cable should lose whole packets.
- An idle USB 3 link of the hub that sleeps and wakes starts the fault. **This is not supported.** The reads of the stick
  kept the link busy and changed nothing clear. In the night, the second AR0234 was not on the hub, and the share was low too. There is
  no long gap between two images. The reads came each 2 ms, so a sleep between two reads is not excluded.
- **An open lead: another camera at USB 3 speed that streams lowers the share**, on the hub or not. The hub AR0234:

  | What streams | Starts | Images | Corrupt | for 1000 |
  |---|---|---|---|---|
  | it alone (N5, no reads) | 40 | 15711 | 382 | 24.3 |
  | it and the straight AR0234 (N2, all five starts) | 5 | 11425 | 32 | 2.8 |
  | the same, only the recording of N2 | 1 | 8985 | 29 | 3.2 |
  | seven cameras (N4) | 1 | 53903 | 16 | 0.3 |
  | seven cameras (N1) | 1 | 899 | 0 | 0 |
  | seven cameras and full load (the recording of N6) | 1 | 8986 | 0 | 0 |
  | it and the other AR0234 on the hub (04-C and 08-C) | 12 | 8933 | 0 | 0 |

  - For it: each of the 120 starts of N5 had a corrupt image in about 393 images. With the straight AR0234, four of the five starts of
    N2 had none in about 485.
  - The order of the time does not explain it. The low steps N1, N2 and N4 came before N5, and N6 came after it. The breaks before and
    after N5 were 15 s. In N5, the share fell only from about 33 to 19 from the first 10 blocks to the last 10.
  - The time in a start does not explain it: in N5 the share is the same in each part of a start.
  - Two cameras at USB 2 speed did not lower it (02-B and 06-B: 28.5 and 15.9). Thus the count of the cameras alone is not the cause.
  - Against it, or not clear: the starts differ much, and N1, N4 and N6 have one counted start each. In N4, 15 of the 16 corrupt images came in
    326 s of the 30 min. Thus the steps from 2.8 to 0.3 and to 0 show nothing about more cameras or the load.
  - The run that decides it: starts of the hub AR0234 alone and with the straight AR0234, in turn, as in N5.

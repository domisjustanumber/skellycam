# 0DNG — The waiting place keeps the images of one delivery of Windows

**Status:** proposed, 2026-12-25 (the user asked for a fix of the skipped images in Windows; the way is the choice of the agent).

## Decision

1. **The waiting place of `MediaFoundationSource` keeps each image of one delivery of Windows.** A new image replaces a waiting image
   only when that one arrived 8 ms or more before it (`DELIVERY_NS`, half of the 16 ms between two deliveries).
2. **The camera loop takes the oldest waiting image first.**
3. **The other sources do not change:** at most one image waits.
4. **The matching between the cameras does not change.** The gate counts, as
   [ADR-KR28](KR28-answers-of-the-user-of-2026-12-23-on-the-linux-camera-work.md) item 6 says.
   [ADR-00WR](00WR-pair-the-waiting-frames-by-time.md) stays `proposed`.

The rules are in [`specs/windows-capture.md`](../../specs/windows-capture.md) 4.3 and 5.2.

## Reason

- Windows gives the images of a USB camera about each 16 ms. At 120 fps two images arrive less than 2 ms apart, at 200 fps about
  three. With room for one image, the second one replaced the first one when the loop did not wait for an image at that moment.
- The loop often does not wait then: it works on the image before, or the gate waits for the work of another camera. Then each
  camera of the group skips an image.

## Consequences

- An image can wait up to 8 ms longer for the loop.
- The images of a group frame are farther apart in time than before with four cameras at 120 fps: 13 to 15 ms on average,
  not 8 to 12 ms. The tables give the numbers.
- A camera that is behind by a full delivery still loses images.
- A take can start with the first image of a delivery, and not with the last one.

## Evidence

Windows 11, one laptop, 2026-12-25, four cameras (three on USB 3, the OV9281 on USB 2). The runs "now" had the
screen off. The tool is `skellycam.tests.capture.fast_session`. "Skipped" is for each camera, without the images that the rates of the cameras explain.
"Apart" is the time between the first and the last arrival of a group frame.

| Trial of 60 s | Skipped before | Skipped now | Mean apart before | Mean apart now |
|---|---|---|---|---|
| T2: four cameras, 720p at 120 fps | 184, 247 | 0 | 10.8, 10.7 ms | 13.7 ms |
| T4: four cameras, 1080p at 120 fps | 304, 120 | 4, 0 | 9.7, 11.1 ms | 10.4, 14.2 ms |
| T5A: three cameras at 120 fps beside T5B | 482 | 2 | not read | 9.0 ms |
| T5B: one camera at 200 fps | 655 | 0 | one camera | one camera |
| T1 and T3: four cameras at 60 fps | 0, 1 | 0 | not read | T3: 24.0 ms |

The long runs, 14 to 28 minutes each. "Before" gives the run with the screen on, then the run with the screen off.

| Run | Skipped before | Skipped now | Mean apart before | Mean apart now |
|---|---|---|---|---|
| F2: four cameras, 720p at 120 fps | 7,335 (3.7 %), 9,564 (4.7 %) | 10 (0.005 %) | 11.0, 9.8 ms | 13.1 ms |
| F4, part 1: four cameras, 1080p at 120 fps | 5,369 (5.1 %), 3,583 (3.5 %) | 26 (0.03 %) | 8.3, 10.9 ms | 14.2 ms |
| F4, part 2 | 2,570 (2.4 %), 4,258 (4.1 %) | 9 (0.009 %) | 11.6, 9.1 ms | 15.3 ms |
| F5A: three cameras at 120 fps beside F5B | 289 (0.1 %), 7,030 (3.6 %) | 234 (0.13 %) | 10.0, 7.5 ms | 8.8 ms |
| F5B: one camera at 200 fps | 15,109 (4.5 %), 14,427 (4.5 %) | 74 (0.02 %) | one camera | one camera |

- The skips of F5A and F5B go up during the run: F5A has 0 to 5 each minute at the start, and 10 to 27 near the end. The cause is not known.
- In F5A the OV9281 still gives corrupt images: 2,504 now, 2,304 and 2,249 before. This change does not touch them.
- The 99th percentile of "apart" is 22 to 27 ms now. Before, it was 13 to 25 ms.

## Alternatives rejected

- **A shorter sleep at the gate** (0.3 ms, not 1 ms). A sleep of 1 ms takes about 2.2 ms on this laptop. A trial with the shorter
  sleep still skipped 141 to 436 images for each camera in 60 s at T2 and T4.
- **A longer waiting place with no time limit.** A replay of the arrivals of the long runs put the cameras 13 to 16 ms apart,
  and 5 to 7 ms with the limit. The real runs with the limit gave 9 to 15 ms, so the replay gives this number too low. No trial with
  cameras ran for this way.
- **Pairs by time** ([ADR-00WR](00WR-pair-the-waiting-frames-by-time.md)). In the same replay it lost the least and had the images nearest
  in time. But the user keeps a change of the matching for a session of its own.

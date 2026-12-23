# 00WR — Replay of the gate of today and of the skip rule

The evidence of [ADR-00WR](../entries/00WR-pair-the-waiting-frames-by-time.md).

`decisions/scripts/replay_gate_arrivals.py` and `decisions/scripts/replay_time_gate.py`, 2026-12-18, one Windows 11 computer.
Cameras: Global Shutter Camera MJPG 1920x1080 (USB 3), DECXIN 2CD1 MJPG 1280x800 (USB 2), and at 30 fps also DECXIN 2D50 MJPG
1920x1080. Manual exposure. 8 runs of 10 s at 120 fps, 3 at 60 fps, 2 at 30 fps. The first script keeps the arrival of each frame
with no gate. The second replays them with the live clock of item 3 of the entry. "Apart" is the time between the first and the last
frame of a group frame, from the arrival and sample times of Windows. Results after the first 3 s.

| Real cameras | Frames left out, for each camera and run | Mean apart, each run | Highest 99th percentile |
|---|---|---|---|
| 120 fps, two, the gate of today | 0 to 21 | 2.6 to 8.9 ms | 14.5 ms |
| 120 fps, two, a longer place only | 0 to 4 | 13.4 to 25.8 ms | 31.2 ms |
| 120 fps, two, this design | 0 to 4 | 2.0 to 2.2 ms | 4.6 ms |
| 60 fps, two, the gate of today | 0 to 3 | 14.3 to 18.9 ms | 26.8 ms |
| 60 fps, two, this design | 0 to 4 | 4.1 to 4.4 ms | 9.2 ms |
| 30 fps, three, the gate of today | 0 to 1 | 40.4 to 40.5 ms | 60.8 ms |
| 30 fps, three, this design | 0 to 2 | 11.4 to 11.5 ms | 29.7 ms |

The mean time that a frame waits for the gate is 0.6 ms or less with this design.

Three made-up cameras (40 s, all delivered at the same moment, which is the worst case), this design:

| Rate | No fault: mean apart, 99th percentile | One camera loses one frame in 157 | One camera stalls for 1 s |
|---|---|---|---|
| 30 fps | 12.3, 29.2 ms | 15.7, 46.6 ms | 20.4, 64.5 ms |
| 60 fps | 6.9, 14.8 ms | 10.4, 24.9 ms | 8.3, 31.9 ms |
| 120 fps | 3.5, 7.1 ms | 5.7, 11.4 ms | 3.9, 14.9 ms |
| 200 fps | 2.1, 4.8 ms | 7.1, 11.9 ms | 2.4, 13.0 ms |

A pause of 96 ms, as before a take, changes the mean by 0.1 ms or less. After a lost USB frame, the pairs are about one period
off until the clock finds it, about 1 s. The product showed the two kinds of run of today: takes of 10 s at 120 fps lost 0/5,
0/4 and 35/40 frames.

## Nine cameras

2026-12-18, the same computer, 1280x720 MJPG, manual exposure, runs of 11 s: 2 at 30 fps with eight cameras and 1 with nine, 2 at
60 fps with six and 1 with seven, 3 at 120 fps with five. The models: Global Shutter Camera, two DECXIN 2CD1, two DECXIN 2D50, a
generic camera, C922, C930e, and the Kiyo Pro in the runs with one more camera. The runs have no gate and no opening
check. "Apart" is by arrival time. Each group frame of about 8 s counts.

| Real cameras | Frames not in the recording, for each camera and run | Mean apart, each run | Highest 99th percentile |
|---|---|---|---|
| 120 fps, five, the gate of today | 14 to 40 | 7.0 to 9.2 ms | 18.4 ms |
| 120 fps, five, a longer place only | 0 | 14.4 to 16.7 ms | 17.0 ms |
| 120 fps, five, this design | 0 to 1 | 4.0 to 5.4 ms | 8.1 ms |
| 60 fps, five and six, the gate of today | 0 to 2 | 14.1 to 24.7 ms | 32.8 ms |
| 60 fps, five and six, this design | 0 to 3 | 8.5 to 9.5 ms | 24.0 ms |
| 30 fps, seven and eight, the gate of today | 0 to 1 | 40.0 to 51.5 ms | 60.2 ms |
| 30 fps, seven and eight, this design | 0 to 3 | 20.7 to 24.6 ms | 40.1 ms |

By the sample time of Windows, the mean at 30 fps is 51.1 to 61.2 ms with the gate of today and 40.0 to 47.8 ms with this design.
With a clock that reads the sample time, it is 21.9 to 25.4 ms by sample time and 44.4 to 48.0 ms by arrival.

Two cameras did not have the rate from the first second: the generic camera gave 25.8 fps at 30 fps, and the C922 gave 30 fps in
its 60 fps mode. The opening check of the product refuses both. With one of them in the group, the first version of the rule was worse than
the gate of today: 154 to 165 group frames and not 203 or 204 at 30 fps, and 138 to 140 and not 235 at 60 fps (the second script,
with `rate_good` always true). With the rate guard, the result is that of
today. In such a group the gate of today drops about 34 of 237 frames of each other camera at 30 fps, and 242 of 478 at 60 fps.

The guard has a cost: after a stall of 1 s of one made-up camera, the group uses the gate of today for about 2 s more. That
loses about 55 more frames of a camera at 120 fps and 156 at 200 fps.

Not measured: the changed product; two real cameras at 200 fps (one connected camera has this rate); the real time between
the images; other computers and other systems.

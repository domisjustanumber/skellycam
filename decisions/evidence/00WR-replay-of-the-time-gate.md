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

Not measured: the changed product; two real cameras at 200 fps (one connected camera has this rate); the real time between
the images; other computers and other systems.

# Y81B: the runs and their references

The evidence of [ADR-Y81B](../entries/Y81B-the-line-of-the-camera-clock-stays.md). Python 3.13.18, one laptop. The commands and the scripts are in the entry.
The words in code marks are the parts of `measure_camera_clock_line.py`. Errors and steps are in us.

- **R15** (`r15`): 15 takes of 15 s at 30 fps of 5 camera models, with the real SCR pairs. The reference is the highest line under all saved pairs of the
  take. It uses the pairs of the model too, but also up to 64 pairs of each image and the later ones.
- **N30** (`n30`): 30 minutes at 30 fps, five cameras of a recording with seven, one night, 269,509 stamps of the product and 8,673 fits. Error of
  today's line: median 17 us, 99 % 293 us, largest 833 us. The reference is the arrival times, which the model never uses. They give no
  absolute offset, so the median error is 0 by construction, and they have a noise of 14 to 31 us. The run saved no pairs. Thus only (a) could be put on
  its lines. The other candidates change only a first line or a new start, and there was no new start.
- **S30** (`s30`): N30 with made pairs. The lateness of each pair is that of the real arrival over the 4 ms grid of the USB transfers, times
  0.35. That factor gives steps of about the real size. The largest errors are larger than the real ones.
- **The jumps** (`jump`) are made; the lateness is real. **The corrupt runs** (`hub`, `lines`): 188 starts, 106,426 images, with the 487 real wrong
  values. (b) built no line from the real, random or constant wrong values. It built one from a wrong value that counts evenly.
- `first`, `cost`, `backward` and `kept` give the other numbers.

| Data | Model | Error: 50 % / 99 % / 99.9 % / largest | Step at a new fit: 50 % / 99 % / 99.9 % / largest |
|---|---|---|---|
| R15 | today | 20.4 / 110.4 / 131.7 / 145.2 | 6.2 / 81.8 / 95.3 / 95.3 |
| R15 | (a) | 22.6 / 116.5 / 142.8 / 147.5 | 0.2 / 3.6 / 3.9 / 3.9 |
| R15 | (a2) | 21.2 / 110.4 / 131.7 / 145.2 | 1.4 / 81.8 / 95.3 / 95.3 |
| R15 | (b) | 20.4 / 110.4 / 131.7 / 145.2 | 6.2 / 81.8 / 95.3 / 95.3 |
| R15 | (b2) | 20.4 / 110.4 / 131.7 / 145.2 | 6.2 / 81.8 / 95.3 / 95.3 |
| R15 | (b3) | 20.4 / 110.4 / 131.7 / 145.2 | 6.2 / 81.8 / 95.3 / 95.3 |
| R15 | (c) | 20.1 / 107.6 / 127.8 / 140.6 | 6.2 / 81.8 / 90.7 / 90.7 |
| R15 | (c2) | 21.1 / 124.7 / 288.2 / 321.8 | 5.9 / 179.1 / 307.8 / 307.8 |
| R15 | a window of 60 s | 20.8 / 110.4 / 131.7 / 145.2 | 5.8 / 81.8 / 95.3 / 95.3 |
| N30 | today | 16.9 / 292.8 / 521.5 / 833.0 | 3.4 / 142.1 / 436.7 / 682.4 |
| N30 | (a) | 17.0 / 299.4 / 516.5 / 833.0 | 0.2 / 10.7 / 25.5 / 50.4 |
| S30 | today | 9.8 / 401.3 / 1058.3 / 1892.9 | 4.9 / 212.2 / 570.7 / 926.3 |
| S30 | (a) | 10.3 / 424.7 / 1096.6 / 1898.5 | 0.1 / 3.3 / 11.1 / 18.9 |
| S30 | (a2) | 10.3 / 424.7 / 1096.6 / 1898.5 | 0.1 / 4.5 / 19.3 / 88.0 |
| S30 | (b) | 9.8 / 401.3 / 1058.3 / 1892.9 | 4.9 / 212.2 / 570.7 / 926.3 |
| S30 | (b2) | 9.8 / 401.3 / 1058.3 / 1892.9 | 4.9 / 212.2 / 570.7 / 926.3 |
| S30 | (c) | 9.8 / 401.3 / 1058.3 / 1892.9 | 4.9 / 212.2 / 570.7 / 926.3 |
| S30 | (c2) | 9.8 / 401.3 / 1058.3 / 1892.9 | 4.9 / 212.2 / 570.7 / 926.3 |
| S30 | a window of 60 s | 15.4 / 273.3 / 641.5 / 713.6 | 0.9 / 40.5 / 102.0 / 381.8 |

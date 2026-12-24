# Evidence of ADR-G01A — the H.264 codec checks

Back to [ADR-G01A](../entries/G01A-choices-of-the-h264-codec-checks.md).

## 1. The probe of the wheel

- **Machine.** The development machine: Windows 11, Intel Core i7-14700K with UHD Graphics 770, NVIDIA GeForce
  RTX 3070. No AMD GPU.
- **Tool.** PyAV 19.0.2 with FFmpeg 9.0.2, Python 3.13.
- **Command.** `uv run python decisions/scripts/probe_h264_routes.py`, under the exclusive test lock. 1 run on
  2026-12-21. An earlier run of the same probe, not tracked, gave the same names and the same answers.
- **Script.** [`scripts/probe_h264_routes.py`](../scripts/probe_h264_routes.py).

### 1.1 The names in the wheel

| Kind | Names |
|---|---|
| H.264 encoders | `h264_amf`, `h264_d3d12va`, `h264_mf`, `h264_nvenc`, `h264_qsv`, `libx264`, `libx264rgb` |
| H.264 decoders | `h264`, `h264_amf`, `h264_cuvid`, `h264_qsv` |
| `hwdevices_available()` | `cuda`, `dxva2`, `qsv`, `d3d11va`, `d3d12va`, `amf` |
| Device types of the configurations of `h264` | `cuda`, `d3d11va`, `d3d12va`, `dxva2` |

`libx264rgb` takes RGB input only, so it is not a candidate (3.6.2).

### 1.2 The all-intra encode of 30 frames at 1080p

The frames of the probe are one ramp with one noise of 8 in all frames, not the frames of the product (3.6.2).

The settings of the table of 3.6.2. The time holds the open, the encode and the flush.

| Encoder | Device | Time | Packets | Key frames | Held | Decoded |
|---|---|---|---|---|---|---|
| `libx264` | none | 0.14 s | 30 | 30 | 1 | 30 |
| `h264_nvenc` | none | 0.31 s | 30 | 30 | 2 | 30 |
| `h264_qsv` | none | 0.66 s | 30 | 30 | 4 | 30 |
| `h264_mf` | none | 0.47 s | 30 | 30 | 0 | 30 |
| `h264_d3d12va` | `d3d12va` | 0.37 s | 30 | 30 | 1 | 30 |
| `h264_d3d12va` | none | `ArgumentError` at the first frame | | | | |
| `h264_amf` | none | `UnknownError` at the open (no AMD GPU) | | | | |

`h264_mf` held 16 frames in the run that was not tracked, and 0 in this run. Thus `held` of `h264_mf` is not
stable between runs.

### 1.3 The decode of a clip of 60 frames (`libx264`, `gop_size` 30)

The clip of the probe is made of the frames of 1.2.

| Route | `is_hwaccel` | Frames | Frames that differ from `software` |
|---|---|---|---|
| `software` | false | 60 | 0 |
| `cuda`, `dxva2`, `d3d11va`, `d3d12va` | true | 60 | 0 |
| `qsv`, `amf` as a hwaccel | false: PyAV used the software decoder | 60 | 0 |
| `h264_cuvid`, `h264_qsv` (decoders) | false | 60 | 0 |
| `h264_amf` (decoder) | `UnknownError` at the open | | |

The hwaccel `qsv` and `amf` are not in the configurations of `h264`. PyAV then drops the device with no error.
Thus a hwaccel route must give `is_hwaccel` (3.6.2), and the routes are only the device types of the configurations.

### 1.4 Other facts

- An option that the encoder does not have (`libx264` with an unknown name) gives no error.
- The frames of all threads of one process, 60 frames per thread, all-intra:

| Encoder | 1 thread | 4 threads | 8 threads |
|---|---|---|---|
| `h264_nvenc` | 190 frames/s | 188 frames/s | 183 frames/s |
| `h264_qsv` | 304 frames/s | 373 frames/s | 439 frames/s |

  The run that was not tracked gave 86, 86 and 84 for `h264_nvenc` and 89, 172 and 127 for `h264_qsv`. The values
  change between runs, but NVENC does not gain from more threads in either run. Thus the stream test uses one
  process for each stream.

## 2. The noise of the frames

- **Command.** `uv run python decisions/scripts/measure_h264_noise.py`, under the exclusive test lock, 2026-12-21.
  The [script](../scripts/measure_h264_noise.py) uses the product encoder `codec_check.open_h264_encoder`: 120
  all-intra 1080p frames, one encoder at a time, one process.
- **Runs.** 1 run of the script. An earlier run of the same code for 8, 4, 2, 1 and then 3 and 2.5 (not
  tracked) gave values within 2 % for NVENC and Quick Sync (for example NVENC at 8: 181.2 and 184.4 frames/s; at
  3: 431.7 and 428.8).

| Noise (standard deviation) | `h264_nvenc` | `h264_qsv` | `h264_mf` | `libx264` |
|---|---|---|---|---|
| 8 | 184 frames/s, 669 KiB | 297, 692 KiB | 256, 654 KiB | 230, 266 KiB |
| 4 | 282, 286 KiB | 544, 324 KiB | 296, 208 KiB | 248, 167 KiB |
| 3 | 429, 135 KiB | 601, 171 KiB | 305, 87 KiB | 277, 85 KiB |
| 2.5 | 543, 68 KiB | 603, 93 KiB | 291, 44 KiB | 287, 70 KiB |
| 2 | 624, 23 KiB | 619, 36 KiB | 309, 17 KiB | 297, 49 KiB |
| 1 | 624, 6 KiB | 622, 9 KiB | 295, 11 KiB | 334, 16 KiB |

The speed of NVENC and Quick Sync falls when the frames are large: the encoders are limited by the bit rate. At 3,
NVENC gives about 430 frames/s. The study found about 420 frames/s for NVENC at 1080p60 with frames of a camera.
Thus the checks use 3.

## 3. The runs of the rows through the product

- **Command.** `uv run python decisions/scripts/run_h264_rows.py`, under the exclusive test lock, 2026-12-21. The
  [script](../scripts/run_h264_rows.py) calls the product function `run._h264` with the candidates of the wheel. The
  numbers below are the rows before the report writes a failure as a reason (3.6.2).
- **Runs.** 2 runs at commit 7a8b73b86 (the code of the review fixes: a new noise in each frame, the `held` of each
  stream child, the search of the streams). The table gives run 4, then run 5 after a slash where they differ. 3
  earlier runs of this round, on the code before the last two changes of the search, took 80.9, 107.9 and 112.5 s.
  The CPU rows of run 1 were about two times faster than in runs 2 to 5 (for example the post-hoc `libx264` intra
  6.4 s/min against 11.7 to 12.4); the cause is not known. The run of the first round (65.3 s, one noise in all
  frames, no search) is not used.
- **Time.** 103.4 s and 109.6 s: the encode child 14.5 s; the stream tests of `h264_d3d12va`, `h264_mf`,
  `h264_nvenc`, `h264_qsv` and `libx264` about 11, 11 to 13, 10 to 12, 12 and 14 s; the decode child 32 to 34 s.

| Encoder | Held | Post-hoc s/min intra, long-GOP (KiB a frame) | Sessions | `@30` kept, sustained | `@60` kept, sustained, `fps_out` |
|---|---|---|---|---|---|
| `h264_amf` | `UnknownError` at the open | not run | not run | not run | not run |
| `h264_d3d12va` | 1 | 7.2/6.2 (137), 7.7/6.9 (27) | 12 of 16 (`ArgumentError`) | 12 of 12, 12 | 0 of 12, 7/8, 477/480 |
| `h264_mf` | 0 | 8.5 (87), 8.6 (9) | 12 of 16 (`ExternalError`) | 12 of 12, 12 | 0 of 12, 9/6, 717/716 |
| `h264_nvenc` | 2 | 6.4/5.6 (135), 6.2/5.1 (32) | 12 of 16 (`ExternalError`) | 12/11 of 12, 12/9 | 0 of 12/1 of 9, 7/6, 477/466 |
| `h264_qsv` | 4 | 4.5/5.1 (171), 10.6/10.2 (170) | 16 of 16 | 16 of 16, 16 | 0 of 16, 12, 776/758 |
| `libx264` | 1 | 11.7/12.1 (88), 14.8/14.2 (24) | 16 of 16 | 0 of 16, 9, 14.4 cores | 0 of 9, 4/3 |

| Route | Decode fps | Step: streams at 30, at 60 (of 16) |
|---|---|---|
| `software` | 584/548 | 16, 8 |
| `dxva2`, `d3d11va`, `d3d12va` | 260 to 300 | 8, 4 |
| `cuda` | 270 | 4/8, 4 |
| `h264_cuvid` | 300/324 | 8, 4 |
| `h264_qsv` | 58 | 4, 2/1 |
| `h264_amf` | `UnknownError` at the open | not run |

Each route that works gives 60 frames, each equal to the software decode.

### 3.1 The comparison with the study

- NVENC: 12 sessions, as the study (the 13th fails with `ExternalError`). At 1080p30, 12 streams keep up in one run
  and 9 in the other (one stream had late frames in the window of 12). At 1080p60, 7 and 6 sustained streams; the
  study found 7 (420 frames/s). `fps_out` with 12 streams at 60 fps is 466 to 477.
- Quick Sync: 16 streams keep up at 1080p30 (the cap; the study found 21). At 1080p60, 12 sustained streams in both
  runs; the study found 11 (630 to 660 frames/s). The windows are 1 s and 2 s, not 10 s and 20 s: a backlog that
  grows slowly can stay hidden [NV].
- `h264_mf` and `h264_d3d12va` also stop at 12 sessions. This agrees with the finding that they use the RTX 3070 on
  this machine; the rows do not prove it.
- With a new noise in each frame, the software decode gives 548 to 584 frames/s, not 944, and the long-GOP stream of
  `h264_qsv` is as large as its all-intra stream (170 KiB a frame) and slower. The `held` that each stream child
  measured agrees with the encode row in each run.
- The search of `h264_mf` at 1080p60: 12 streams give 716 frames/s but up to 2 streams keep up; the latency p95 is
  21 to 23 ms, more than one period of 16.7 ms. Thus `fps_out / rate` alone does not find its count, and the search
  also takes at most 3/4 of the streams before.

### 3.2 The run after the second review

- **Run.** 1 run (run 6) at commit 6fed03b02, with the same command and lock: the H.264 rows run last, and an idle
  stream child polls each 20 ms, not 2 ms. The candidates are the same as in runs 4 and 5.
- **Time.** 109.2 s, in the range of runs 4 and 5 (103.4 and 109.6 s).
- **Same as runs 4 and 5.** Sessions 12, 12, 12, 16 and 16 for `h264_d3d12va`, `h264_mf`, `h264_nvenc`, `h264_qsv`
  and `libx264`. Sustained at 1080p30: 12, 12, 12, 16 and 9. Sustained at 1080p60: 7, 6, 7, 12 and 5 (runs 4 and 5:
  7/8, 9/6, 7/6, 12 and 4/3). The decode step of `software`, `d3d11va`, `d3d12va` and `h264_cuvid` is the same.
- **Different.** The decode step of `h264_qsv` gave 8 streams at 30 and at 60 fps (runs 4 and 5: 4, and 2/1). It
  stopped at 8 because the step took more than 2 s, so 16 was not tried. Its decode row gave 41.6 frames/s (runs 4 and
  5: 58). `dxva2` gave 2 streams at 60 fps (runs 4 and 5: 4). The cause is not known; the run count is 1.

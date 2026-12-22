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

## 3. The run of the rows through the product

- **Command.** `uv run python decisions/scripts/run_h264_rows.py`, under the exclusive test lock, 2026-12-21, at the
  code of the lane with the warm-up, the noise 3 and the open decoders of the ladder. The
  [script](../scripts/run_h264_rows.py) calls the product function `run._h264` with the candidates of the wheel.
- **Runs.** 1 run. No spread is known. Two earlier runs, before the warm-up and with the noise 8, are not used.
- **Time.** 65.3 s in all: the encode child 7.6 s; the stream tests of `h264_d3d12va`, `h264_mf`, `h264_nvenc`,
  `h264_qsv` and `libx264` 6.9, 6.5, 6.4, 7.4 and 5.0 s; the decode child 25.5 s.

| Encoder | Encode | Post-hoc s/min intra, long-GOP | Sessions | `@30` kept, `fps_out`, latency p95 | `@60` kept, `fps_out` |
|---|---|---|---|---|---|
| `h264_amf` | `UnknownError` | not run | not run | not run | not run |
| `h264_d3d12va` | works, held 1, upload | 4.6, 4.1 | 12 of 16 (`ArgumentError`) | 12 of 12, 360, 47 ms | 0 of 12, 483 |
| `h264_mf` | works, held 0 | 6.0, 6.8 | 12 of 16 (`ExternalError`) | 12 of 12, 361, 24 ms | 0 of 12, 718 |
| `h264_nvenc` | works, held 2 | 4.2, 4.1 | 12 of 16 (`ExternalError`) | 12 of 12, 361, 76 ms | 0 of 12, 482 |
| `h264_qsv` | works, held 4 | 3.0, 7.7 | 16 of 16 | 16 of 16, 480, 144 ms | 0 of 16, 789 |
| `libx264` | works, held 1 | 6.4, 6.3 | 16 of 16 | 16 of 16, 476, 58 ms, 16.9 cores | 0 of 16, 838 |

| Route | Decode | fps | Step: streams at 30, at 60 (of 16) |
|---|---|---|---|
| `software` | works, 0 differ | 944 | 16, 16 |
| `dxva2`, `d3d11va`, `d3d12va`, `cuda` | works, 0 differ | 350 to 400 | 8, 4 |
| `h264_cuvid` | works, 0 differ | 374 | 8, 4 |
| `h264_qsv` | works, 0 differ | 114 | 16, 8 |
| `h264_amf` | `UnknownError` | | not run |

### 3.1 The comparison with the study

- NVENC: 12 sessions, as the study (the 13th fails with `ExternalError`). 12 streams keep up at 1080p30, as the
  study. At 1080p60 no stream keeps up with 12 streams; `fps_out` 482 gives about 8 streams. The study found 7 (420
  frames/s). The frames differ (a ramp with noise, not a camera), and the window is 2 s, not 10 s and 20 s.
- Quick Sync: 16 streams keep up at 1080p30 (the cap; the study found 21). At 1080p60 `fps_out` 789 gives about 13
  streams; the study found 11 (630 to 660 frames/s). The cause is not known. A short window can hide a backlog
  that grows slowly [NV].
- `h264_mf` and `h264_d3d12va` also stop at 12 sessions. This agrees with the finding that they use the RTX 3070 on
  this machine; the rows do not prove it.

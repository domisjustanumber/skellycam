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

## 2. The run of the rows through the product

This section follows when the code of the lane is built.

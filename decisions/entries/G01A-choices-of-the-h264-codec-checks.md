# G01A — Choices of the H.264 codec checks of certify

**Status:** proposed, 2026-12-21 (agent, lane "codec checks", from the question of the user of 2026-12-21 on the
H.264 encode and decode of each system).

## Decision

The rules are in [`specs/certify.md` 3.6.2](../../specs/certify.md#362-the-check-catalogue-for-each-level), the
paragraph "Full, each system: the H.264 codec checks". The user asked for codec checks in certify (3.6.12) and on
2026-12-21 asked for this lane. Each other rule of that paragraph is a choice of the agent:

1. **The names.** Eight row kinds in the colon style of `specs/certify-checks.yaml`, not the dotted names of the
   study: `system:h264-encode:<encoder>`, `system:h264-posthoc:<encoder>:intra`,
   `system:h264-posthoc:<encoder>:long-gop`, `system:h264-sessions:<encoder>`,
   `system:h264-realtime:<encoder>@30`, `system:h264-realtime:<encoder>@60`, `system:h264-decode:<route>` and
   `system:h264-decode-step:<route>`.
2. **The level.** `full` only. Quick has no H.264 row.
3. **The results.** Each row is `record-only`, or `not-run` with a reason; no pass rule, no gate, no summary item,
   no `module`. The new code `codec-not-working` (a note for the team) marks a row whose encoder or route did not work
   in its first row.
4. **The candidates.** The encoders and the decode routes come from the PyAV wheel at run time
   (`codec_check.h264_encoders()`, `codec_check.h264_decode_routes()`), with no list for each OS. The plan and the
   run ask the wheel the same way, so `total` stays exact.
5. **The settings.** The table of 3.6.2: all-intra and constant-quality options for each encoder, `max_b_frames` 0,
   the long-GOP mode with `gop_size` 30, `libx264` at `preset` `veryfast` and `crf` 23, frames through a device only
   for an encoder with no `nv12` input.
6. **The sizes and the caps.** 1080p only. The noise of the frames is 3, not 8: NVENC slows with the bit rate.
   5 warm-up frames before each window. 30 frames for the encode row, 60 for each post-hoc mode and each window,
   16 stream children (`STREAM_CAP`), at most 1 late frame for a stream that keeps up (`h264_late_max`), the decode
   ladder 1, 2, 4, 8, 16 with 20 timed ticks and a stop after 2 s.
7. **The stream test.** One process for each stream, the windows `@30` and `@60` from the same children (a new
   encoder for `@60`), a common start from two `multiprocessing` events of the `spawn` context. The sessions row
   comes from the same children. No search for the largest N: the row gives `fps_out`, and the text tells how to
   read it.
8. **The children.** All children are `bounded.in_child` of the product. The encode child and the decode child send
   the results so far in an `alive` message after each item; a hang or a crash marks that item, and a new child
   goes on with the next one. The per-message limit is 20 s (`H264_LIMIT_S`).
9. **The device.** A row names the encoder or the route, not the GPU (no `host.gpus`).
10. **The time.** The plan adds `H264_START_SECONDS` once, `H264_ENCODER_SECONDS` for each encoder and
    `H264_ROUTE_SECONDS` for each route (the values are in `catalog.py`, from the run in the evidence file).
11. **The code place.** `skellycam/core/camera/capture/codec_check.py`, beside `encoder.py` of the Quick Sync check.
    It imports only `numpy`, `av` and `bounded`, so that each of the 16 stream children starts fast.

## Reason

- Item 2: the user gave skellycam 30 s of the 2 minutes of quick (4.1). The product uses no H.264 code, so a quick
  run gains nothing from the rows, and the check of a new camera model (a quick run) would take longer.
- Item 3: the rows measure routes that the product does not use. A `fail` would block nothing and would mislead.
  `prior-check-failed` names a camera in its text for the person, so it does not fit.
- Item 4: the user asked for the capabilities of each platform and GPU. A fixed list for each OS goes out of date
  with each wheel.
- Item 6: the brief asked for 30 to 60 s added to full; the rows took 65 s (Evidence). A search for the largest N as
  in the study takes minutes. With the noise 8, NVENC gave 184 frames/s and kept only about 6 streams at 1080p30.
  Without the warm-up, each stream started with a backlog.
- Item 7: NVENC gave no more frames with more threads of one process (Evidence). skellycam runs one process for
  each camera.
- Item 8: one hang must not lose the answers of the other encoders (Q938).
- Item 9: `host.gpus` is not written by skellycam (3.10 item 5).

## Evidence

The [evidence file](../evidence/G01A-h264-codec-checks-evidence.md) holds the probes of the wheel
([`scripts/probe_h264_routes.py`](../scripts/probe_h264_routes.py)) and the run of the rows through the product.

## Alternatives rejected

- The encode rows in quick (the recommendation of the supervisor): item 2.
- A row for each GPU: no `host.gpus`, and an OS route does not tell which GPU it used.
- Threads in place of stream processes: item 7.
- The FFmpeg command line: not a dependency; PyAV 19.0.2 is.

## Open work

See [open-work.md](../open-work.md).

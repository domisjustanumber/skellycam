# G01A — Choices of the H.264 codec checks of certify

**Status:** proposed, 2026-12-21 (agent, lane "codec checks", from the question of the user of 2026-12-21 on the
H.264 encode and decode of each system).

## Decision

The rules are in [`specs/certify.md` 3.6.2](../../specs/certify.md#362-the-check-catalogue-for-each-level), the
paragraph "Full, each system: the H.264 codec checks". The user asked for codec checks in certify (3.6.12) and on
2026-12-21 asked for this lane. On 2026-12-22 the supervisor asked: "Should I have the lane narrow the exclusion
that way before the merge, or merge with the full exclusion and do it after?", where "that way" was: "allow the VA
routes when the VA driver is a known GPU driver (`LIBVA_DRIVER_NAME` unset, or one of `iHD`, `i965`, `radeonsi`,
`nvidia`), and skip them otherwise." The user answered: "narrow the exclusion". That is a decision of the user on
that one point. On 2026-12-22 the user also decided the record after a cancel in the rows (item 9, Q1670) and
accepted the time (item 12, Q1671), [ADR-7KYE](7KYE-decisions-of-the-user-on-a-cancel-and-an-interrupt-in-the-h264-rows-q1670-to-q1675.md). Each other rule of that paragraph is a choice of the agent:

1. **The names.** Eight row kinds in the colon style of `specs/certify-checks.yaml`: `system:h264-encode:<encoder>`,
   `system:h264-posthoc:<encoder>:intra`, `...:long-gop`, `system:h264-sessions:<encoder>`,
   `system:h264-realtime:<encoder>@30`, `...@60`, `system:h264-decode:<route>`, `system:h264-decode-step:<route>`.
2. **The level.** `full` only.
3. **The results.** `record-only`, or `not-run` with a reason; no pass rule, gate, summary item or `module`.
4. **The candidates.** From the PyAV wheel at run time, and only names on the lists of 3.6.2 (`SETTINGS`,
   `DECODE_DEVICES`, `OTHER_DECODERS`): never `h264_v4l2m2m`, `drm` or `v4l2request`. Off Windows `vaapi`,
   `h264_vaapi` and `h264_qsv` only when the VA driver rule of 3.6.2 holds: not in secure mode, and a listed
   `LIBVA_DRIVER_NAME`, or no name and each render node of `i915`, `xe`, `amdgpu` or `radeon` by sysfs; `vdpau`
   only by a listed name. Else their rows are `not-run` `va-driver-not-known`. The sysfs part and the secure
   mode are choices of the supervisor.
5. **The settings.** The table of 3.6.2; `max_b_frames` 0; long-GOP `gop_size` 30; `libx264` with `sc_threshold` 0.
6. **The frames and the caps.** 1080p only. A new noise of 3 in each frame. 30 frames for the encode row, 60 for each
   post-hoc mode, window and clip; 16 stream children; at most 1 late frame; the decode ladder 1 to 16.
7. **The stream test.** One process for each stream. Each child measures its own `held` in a warm-up of 5 to 32
   frames. A search of at most 4 windows for each rate gives `streams_sustained`.
8. **The children.** `bounded.in_child` of the product, 20 s for each message. The run kills each child at a stop,
   at a raise and at the end of the rows, and does not wait for it; the items that a child ended keep their rows.
9. **The place in the run.** The last rows: after phase G and the gate rows, before the record. A raise in them
   gives `not-run` `raised`; a cancel keeps the camera and gate rows. A cancel that the run sees first in the
   rows writes the record; an abandon writes none ([ADR-7KYE](7KYE-decisions-of-the-user-on-a-cancel-and-an-interrupt-in-the-h264-rows-q1670-to-q1675.md) item 1).
10. **The time limit.** 180 s for all H.264 rows (`H264_TOTAL_SECONDS`); after it, `timed-out` and `codec-time-up`.
11. **The reasons.** A failure is the reason of its row, with `error` or `exit_code` as a fact; the new codes of the
    package are `codec-not-working`, `codec-time-up`, `wrong-output`, `software-fallback` and
    `va-driver-not-known`.
12. **The device and the time.** A row names the encoder or the route, not the GPU. The plan adds
    `H264_START_SECONDS` once, `H264_ENCODER_SECONDS` for each encoder and `H264_ROUTE_SECONDS` for each route.
13. **The code place.** `skellycam/core/camera/capture/codec_check.py`, beside `encoder.py`.

## Reason

- Item 2: quick has 30 s for the cameras (4.1), and the product uses no H.264 code.
- Item 3: a `fail` of a route that the product does not use would block nothing and would mislead.
- Item 4: a fixed list for each OS goes out of date with each wheel. The open of V4L2 M2M opens each
  `/dev/video*` node, cameras too (3.6.2); a name that no one showed safe is not opened. Off Windows libva loads a
  VA driver that can open a video node (3.6.2); Quick Sync and `libvdpau-va-gl` there go through libva. The list
  holds the names of the DRM map of libva whose comment names a GPU driver (3.6.2). With no name, libva takes the
  name of the kernel driver, so the sysfs part allows only kernel drivers whose DRM name and bus name the kernel
  source shows equal, and whose map names are on the list. A not-run row tells a report
  why a route is missing.
- Item 6: with one noise in all frames each P-frame was a copy, and the decode and long-GOP numbers were too good.
  With a noise of 8, NVENC was limited by the bit rate (Evidence 2).
- Item 7: NVENC gained nothing from more threads of one process (Evidence 1.4). `h264_mf` held 0 frames in one run
  and 16 in another, so the `held` of the encode row could make each frame of a stream late. Without a search, the
  rows at 60 fps gave 0 streams where about 8 NVENC streams keep up.
- Items 8 to 10: a review found that a raise or a stop in the rows could delay the restore of the cameras. A
  review of the lane found that the rows used up the time of the camera session (report-format 5.6
  rule 5), and that the children lived on after a cancel.
- Item 11: report-format 5.8 rules 3 and 9 of 1.13.0-alpha.3.

## Evidence

The [evidence file](../evidence/G01A-h264-codec-checks-evidence.md): the probes of the wheel and the runs of the rows
through the product.

## Alternatives rejected

- The encode rows in quick: item 2.
- A row for each GPU: no `host.gpus`, and an OS route does not tell which GPU it used.
- Threads in place of stream processes: item 7.
- A full search of the largest N as in the study: it takes minutes.
- The FFmpeg command line: not a dependency; PyAV 19.0.2 is.

## Open work

See [open-work.md](../open-work.md).

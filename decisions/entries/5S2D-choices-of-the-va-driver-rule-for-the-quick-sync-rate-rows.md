# 5S2D — Choices of the VA driver rule for the Quick Sync rate rows

**Status:** absorbed into
[`specs/certify.md#362-the-check-catalogue-for-each-level`](../../specs/certify.md#362-the-check-catalogue-for-each-level),
[`specs/certify.md#15-reason-codes-proposed-skellycamreason_codesmd-a`](../../specs/certify.md#15-reason-codes-proposed-skellycamreason_codesmd-a),
[`specs/certify.md#17-test-list-of-the-certify-code`](../../specs/certify.md#17-test-list-of-the-certify-code),
2026-12-23 (commit to dom/recheck-ready-after-load; was accepted, 2026-12-23 (user, Q1685)).

## Decision

The user decided that the Quick Sync JPEG rows use the VA driver rule of `specs/certify.md` 3.6.2, with `not-run`
`va-driver-not-known` when it does not hold (Q1674, item 5 of
[ADR-7KYE](7KYE-decisions-of-the-user-on-a-cancel-and-an-interrupt-in-the-h264-rows-q1670-to-q1675.md)). The rules
are in `specs/certify.md` 3.6.2 ("Full, each system: the Quick Sync throughput" and "The VA driver rule"). These are
the choices of the agent:

1. **Only the twelve rows `system:quick-sync-rate:...` change.** The question of Q1674 says that `system:quick-sync`
   opens `mjpeg_qsv` on each system. This is not correct: that row is in the plan only on the Media Foundation
   source, that is, Windows (`planned_checks` of `catalog.py`; `specs/certify.md` 3.6.2 "Linux and macOS: no row").
   Off Windows only the rate rows open `mjpeg_qsv`, and only in `full`. Thus quick does not change, and Windows does
   not change.
2. **The rule applies where `_va_split` of `codec_check.py` applies it to the H.264 names.** `mjpeg_qsv` joins
   `VA_NAMES`. The new call `quick_sync_va_skipped()` of `codec_check.py` is true when the PyAV wheel lists
   `mjpeg_qsv` (`av.codecs_available`) and `_va_split` drops it. On Windows `_va_split` drops no QSV name, so the
   rows run as before. Off Windows, macOS included, the rule decides, as for `h264_qsv`. A wheel with no `mjpeg_qsv`
   does not ask the rule, and its rows stay `not-run` `no-quick-sync` from the open, as before. The macOS wheels of
   PyAV 19.0.2 have no QSV name (a string search of the wheel, not a run) [NV], so macOS does not change.
3. **The first element of the answer applies.** `mjpeg_qsv` goes to libva as `h264_qsv` does, with the VAAPI child
   device and the driver `iHD`. The second element is for `vdpau` only.
4. **The rate rows take their own answer of `va_rule()`.** The run asks the rule once, in `_quick_sync_rate` of
   `run.py`, before the first rate child. The names of the rate rows do not depend on the rule, so the plan and
   `total` cannot split. The H.264 rows keep their one answer of `_h264_candidates`, which keeps their three lists
   and the plan in step. A separate answer is the smaller change (no new return value of `_h264_candidates`), and it
   is read nearer to the open of `mjpeg_qsv`.
5. **No child.** When the rule drops `mjpeg_qsv`, each of the twelve rows is `not-run` `va-driver-not-known` with no
   number and no fact, and the run calls no `check_quick_sync_rate`. The plan keeps its 25 s
   (`QUICK_SYNC_RATE_SECONDS`): an estimate that is too long by 25 s on such a system is safe. An `Exception` of
   `quick_sync_va_skipped()` gives each of the twelve rows `not-run` `raised` with the class name, as the H.264 rows
   do, and starts no child. The run then goes on to the cameras: a raise there must not end the run before the
   cameras, with no report and each selected camera marked as never to open again.
6. **The texts of `va-driver-not-known`.** `skellycam/REASON_CODES.md`, `certify-templates.toml` and the reason table
   of `specs/certify.md` 15 name the Quick Sync JPEG encoder and the rate rows too. The text for the person stays the
   mark: a note for the team, no row.
7. **Tests.** T-CERT-575 (the run), T-CERT-576 (the call `quick_sync_va_skipped()`) and T-CERT-577 (a raise of the
   call). The certify `conftest.py` and `ctrl_c_child.py` fake the call to false, so that each other test runs the
   rate rows on each system, as before. `ctrl_c_child.py` also fakes the H.264 lists, as `conftest.py` does, so that
   its `full` run starts no real encoder session.

## Reason

- The user wants the same guard as for the H.264 rows, because these rows run before the cameras (Q1674).
- Item 2 keeps one place for the VA names and one place for the Windows rule (`_va_split`), so the code has no
  second copy of the rule.
- The path of `mjpeg_qsv` to libva, from the source of FFmpeg at the commit of `@ffmpegQsv`: `qsv_enc_init` of
  `libavcodec/qsvenc_jpeg.c` calls `ff_qsv_enc_init`; with no device of the caller (`open_quick_sync_encoder` of
  `encoder.py` gives none), `qsvenc_init_session` of `libavcodec/qsvenc.c` calls `ff_qsv_init_internal_session`;
  under `AVCODEC_QSV_LINUX_SESSION_HANDLE` (`CONFIG_VAAPI` and not `_WIN32`, `libavcodec/qsv_internal.h`) it calls
  `ff_qsv_set_display_handle` of `libavcodec/qsv.c`, which makes a VAAPI device with `vendor_id` `0x8086` and
  `driver` `iHD`. This is the path of `h264_qsv` (`specs/certify.md` 3.6.2 "The VA driver rule" item 6). That the
  FFmpeg of the Linux wheel has `CONFIG_VAAPI` is [NV]; without it the VPL runtime makes its own VA display [NV].
- The Linux x86_64 wheel of PyAV 19.0.2 holds the name `mjpeg_qsv`, and the macOS wheels hold no QSV name. This
  comes from a static text search of the wheel files on the development machine, not from a run [NV].

## Alternatives rejected

- **Apply the rule on each system that is not Windows, with no look at the wheel.** macOS would change from
  `no-quick-sync` to `va-driver-not-known`, a reason that is not true there when the wheel has no QSV.
- **Leave macOS out by name.** The H.264 rows do not leave macOS out. A test of the platform name would be a second
  copy of the Windows rule of `_va_split`.
- **One answer of `va_rule()` for the rate rows and the H.264 rows.** It needs a new return value of
  `_h264_candidates` and of the plan path, and it gives no more safety: the rate rows run first.

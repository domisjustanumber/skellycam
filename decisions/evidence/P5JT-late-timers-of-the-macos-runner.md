# The late timers of the macOS runner

The evidence of [ADR-P5JT](../entries/P5JT-turn-the-timer-coalescing-off-on-the-macos-runner.md).

## The lateness

The numbers come from the logs of `test.yml` (macOS runs 49789826253, 49804371552, 49893661266, 50422180091, 51172644692,
51185956719, 51368167372 and 51391789815) and `tools/timer_lateness.py` (1000 waits of 33 ms in each run).

| System | Runs | p50 ms | p95 ms | Maximum ms |
|---|---|---|---|---|
| `macos-15` | 3 | 42.5 to 44.2 | 75.1 to 75.3 | 85.5 to 93.6 |
| `ubuntu-24.04` | 8 | 0.09 to 0.15 | 0.12 to 0.22 | 0.17 to 0.52 |
| `windows-2025` | 8 | 12.3 to 12.9 | 14.6 to 14.9 | 15.2 to 19.3 |

## The failures up to run 51391789815

Failures on macOS (failed / ran). For each, the cause is a conclusion that the first run with the step must confirm:

| Test | Failed / ran | Value |
|---|---|---|
| T-CERT-256 [sigint] | 4 / 4 | 12.83, 11.29, 10.76, 13.1 fps |
| T-CERT-552 | 1 / 1 | 108 late frames of 180; each packet came |
| `test_the_stop_costs_no_source_frame_before_the_last_rows` | 3 / 3 | 1 or 2 rows with a gap |
| `test_a_busy_main_process_does_not_look_dead` | 3 / 3 | 118 rows in the one run whose log has the count; more than 150 needed |
| T-REC-44 hang | 3 / 3 | a gap of 167 ms, limit 100 ms |
| `test_d1_the_scaled_10_s_stall_case` | 3 / 3 | a wait of 0.24 s, 0.28 s and none, 0.7 s expected |
| T-REC-21 | 2 / 3 | 1.110 s and 1.117 s, limit 1.1 s |
| `test_blocking_behavior` | 1 / 3 | 0.269 s, limit 0.25 s |
| `test_a_slow_stop_has_a_gap_only_on_the_last_row` (`pace`) | 18 / 18 | gaps in early rows |
| T-PRV-05 share (`pace`) | 1 / 2 | 15 of 46 frames |

T-CERT-218 and T-CERT-305 to T-CERT-310 passed on macOS and Linux in run 51391789815.

## T-CERT-276

In run 51172644692 the case `ctrl-c-handler` failed (1 of 5 runs on macOS): the restore of the close came
2.5 ms after the start of the close, and before the time when the caller read `closing`.
On Linux, on 2026-12-23, with the read of `closing` made 50 ms late: the four cases of that test were red with the old
code and green with the new code, one run of each. A new test holds this case with no session.

## The 17 failures of the shard `capture`

Run 51397163839 of `test.yml`, attempt 2, head 08e5ce33, job "macos-15, capture", 2026-12-23. The same shard passed on
`ubuntu-24.04` and `windows-2025` in that run. Phase 1 passed (1354 tests). Phase 2 had 16 failures, and the `pace` step
had 1. The shard has no lateness step, so the lateness comes from the frame log that
`test_t_unx_142_dry_a_camera_alone` prints. It holds the 54 rows of one camera:

| Fact of the 54 rows | Value |
|---|---|
| The time that the fake gave each frame | exactly one period of 33.3 ms apart |
| Frame numbers | 0 to 53, no gap |
| Arrival after that time | 6.9 to 146.3 ms, p50 39.6 ms |
| Arrivals less than half a period after the frame before | 29 of 53 |

The start-up check of these tests measures 14 intervals, also in a camera process (`warm_up_frames` 20, frames 6 to 20).
Its limit is 3 %, thus about 14 ms. The rate from the arrivals of the 54 rows, for each window of 14 intervals (40 windows), is 25.34 to
36.59 fps, and 17 of the 40 windows are outside 3 %. The failed cameras of the 16 other tests measured 24.19 to 37.16 fps.
So the same lateness gives `rate-low` and also `rate-high`: a late first frame makes the window shorter, and a late last
frame makes it longer. A processor that is only slow gives no `rate-high`. The p50 of 39.6 ms is near the 42.5 to 44.2 ms
of an idle runner, so the load of the tests is not the main cause. T-UNX-23 has a camera in Auto, and its check has 59
intervals: 28.56 fps there is a last frame about 99 ms late.

| Tests | What the log shows | Late timers explain it |
|---|---|---|
| `test_v4l2_hub.py`, `test_t_unx_142_dry_`: `all_at_once_with_a_refusal`, `the_usb_3_camera_of_the_hub`, `the_usb_3_camera_alone`, `an_order_by_joins`, `a_retry_after_a_refusal` [D1] and [D2], `a_restore_that_failed_at_the_unselect_ends_the_run` [D1], `no_dict_at_the_unselect_ends_the_run`, `a_dict_of_an_earlier_round_is_not_used`, `no_refusal_and_a_late_reservation` (10) | One or more cameras fail the rate check. The test then counts too many failed cameras, or the part ends before the step that the test waits for. The planned refusals (`ENOSPC`) came as in the script. | yes |
| `test_v4l2_hub.py`, `test_t_unx_142_dry_a_camera_alone` (1) | The camera is `ready`. The test wants no rows of close arrivals, and 29 frames came less than half a period after the frame before. | yes |
| `test_v4l2_shared_loop.py`: T-UNX-18, T-UNX-23, T-UNX-25 (2 tests), T-UNX-29, T-UNX-141 (6) | One or more cameras fail the rate check before the subject of the test starts. | yes |

"Yes" is a conclusion from the log, not a test: no run without the late timers exists. A second fault behind the rate check
can show only after the rate check passes, because these tests did not reach their subject.

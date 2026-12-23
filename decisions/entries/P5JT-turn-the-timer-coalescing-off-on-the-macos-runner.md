# P5JT — Turn the timer coalescing off on the macOS runner, and send the time with `closing`

**Status:** proposed, 2026-12-23 (lane `macos-ci-timers`; the supervisor gave the task).

## Decision

1. **The step.** `test.yml` turns the timer coalescing of macOS off: `sudo -n sysctl -w kern.timer.coalescing_enabled=0`.
   The step runs only on `macos-15`, before the timer lateness step and before each pytest step. It prints the value
   before and after, also in the step summary. When the value is not 0 after it, it gives a warning. It never fails the
   job. No bound, limit or window of a test changes.
2. **What a macOS run must show.** The timer lateness step (shard `rest`) must give a p50 near 1 ms, not 44 ms. In
   each other shard, the line of the step must end with `after '0'`. Until then the effect of the step is [NV].
3. **`closing` has a time.** The session child of certify sends the fact `closing` with the wall time of the send.
   T-CERT-276 compares the focus sets of the fake with that time. Before, it used the time when the caller read the
   fact. The caller itself uses only its own clock, as before.
4. **Not in this entry.** T-RING-45 ([ADR-9MA0](9MA0-decisions-of-the-user-on-the-opencv-threads-of-a-camera-process.md)), and T-RING-26 and
   T-RING-27 (after the first run with the step).

## Reason

- The runner is not slow. Its timers are late. The lateness step runs on an idle runner. The p95 of 75 ms is the limit
  of one timer class of the kernel, and three runs gave the same value.
- In that class the kernel can delay a timer by 4 times its wait, up to 75 ms
  ([`arm_timer.c`](https://github.com/apple-oss-distributions/xnu/blob/43a90889846e00bfb5cf1d255cdc0a701a1e05a4/osfmk/arm/arm_timer.c#L276-L301),
  [`timer_call_slop`](https://github.com/apple-oss-distributions/xnu/blob/43a90889846e00bfb5cf1d255cdc0a701a1e05a4/osfmk/kern/timer_call.c#L1919-L1944)).
  A normal thread has a limit of 1 ms. The threads of the classes "utility" and "background" get the late class
  ([`thread_policy.c`](https://github.com/apple-oss-distributions/xnu/blob/43a90889846e00bfb5cf1d255cdc0a701a1e05a4/osfmk/kern/thread_policy.c#L116-L122)).
  That the processes of the runner are in that class is a conclusion from the numbers. No run read the class [NV].
- The kernel has one switch for all classes, and it can be written
  ([`kern_sysctl.c`](https://github.com/apple-oss-distributions/xnu/blob/43a90889846e00bfb5cf1d255cdc0a701a1e05a4/bsd/kern/kern_sysctl.c#L3224-L3226)).
- A frame period of 33 ms and a delay of 44 ms make 77 ms, thus 13.0 fps. T-CERT-256 measured 10.76 to 13.1 fps.
- `alone` does not help: most of these tests ran in phase 2, in one process, and failed there.

## Evidence

The numbers come from the logs of `test.yml` (macOS runs 49789826253, 49804371552, 49893661266, 50422180091, 51172644692,
51185956719, 51368167372 and 51391789815) and `tools/timer_lateness.py` (1000 waits of 33 ms in each run).

| System | Runs | p50 ms | p95 ms | Maximum ms |
|---|---|---|---|---|
| `macos-15` | 3 | 42.5 to 44.2 | 75.1 to 75.3 | 85.5 to 93.6 |
| `ubuntu-24.04` | 8 | 0.09 to 0.15 | 0.12 to 0.22 | 0.17 to 0.52 |
| `windows-2025` | 8 | 12.3 to 12.9 | 14.6 to 14.9 | 15.2 to 19.3 |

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

**T-CERT-276.** In run 51172644692 the case `ctrl-c-handler` failed 1 of 5 times on macOS: the restore of the close came
2.5 ms after the start of the close, and before the time when the caller read `closing`.
On Linux, on 2026-12-23, with the read of `closing` made 50 ms late: the four cases of that test were red with the old
code and green with the new code, one run of each. A new test holds this case with no session.

## Alternatives rejected

- A looser bound for each test: Q912 needs the user, and the bounds are right on a normal timer.
- The marker `alone`: the tests fail alone too.

## If the step has no effect

This is a plan, not a decision. Each statement about macOS is [NV].

1. `taskpolicy -l 0 <program>` starts a program in latency tier 0 ([man page](https://github.com/apple-oss-distributions/system_cmds/blob/15832a892bdd86cf3e3f2fde9265142f714437c8/taskpolicy/taskpolicy.8)),
   whose limit is 1 ms.
2. It goes directly before Python: `taskpolicy -l 0 .venv/bin/python -m pytest ...` in the pytest steps of `macos-15`, and
   `taskpolicy -l 0 .venv/bin/python tools/timer_lateness.py` in the lateness step. Not before `uv run`: uv starts Python
   as a child.
3. The man page says that each child inherits the policy. The kernel code that makes a child does not copy this override
   ([`task_policy_create`](https://github.com/apple-oss-distributions/xnu/blob/43a90889846e00bfb5cf1d255cdc0a701a1e05a4/osfmk/kern/task_policy.c#L733-L746)).
   So first measure the lateness in a child process. The pytest workers, the session child and the camera processes are
   children.
4. If a child is late, each process must set its own tier: `taskpolicy -l 0 -p <pid>`.

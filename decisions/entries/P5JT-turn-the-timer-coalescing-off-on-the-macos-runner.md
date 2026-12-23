# P5JT — Turn the timer coalescing off on the macOS runner, and send the time with `closing`

**Status:** proposed, 2026-12-23 (lane `macos-ci-timers`; the supervisor gave the task).

## Decision

1. **The step.** `test.yml`, `capture.yml` and `recorder.yml` turn the timer coalescing of macOS off with one step of the
   same text: `sudo -n sysctl -w kern.timer.coalescing_enabled=0`. The step runs only on macOS, before the timer
   lateness step and before each pytest step. The job `player-macos` of `player.yml` does not have it. It prints the value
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

- The timers of the runner are late, also when it is idle. The p95 of 75 ms is the limit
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

[The numbers](../evidence/P5JT-late-timers-of-the-macos-runner.md): the lateness of each system, the failures of the runs up to
51391789815, the red and green runs of T-CERT-276, and the 17 failures of the shard `capture`. In short:

- A wait of 33 ms ends 42.5 to 44.2 ms late at p50 on `macos-15`, and 0.09 to 0.15 ms late on `ubuntu-24.04`.
- Run 51397163839, attempt 2 (head 08e5ce33), is the first macOS run of the V4L2 tests. 17 of them failed: 11 of
  `test_v4l2_hub.py` and 6 of `test_v4l2_shared_loop.py`. The log agrees with late timers for all 17: 16 have a camera that
  failed the rate check of a fake with the right schedule, and one got frames in bursts. No other cause shows in the log.
  That the step fixes them is [NV].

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

Another option for the V4L2 tests, which needs the yes of the user: run `test_v4l2_hub.py` and `test_v4l2_shared_loop.py`
only on Linux and Windows. The V4L2 source runs only on Linux. This is not decided.

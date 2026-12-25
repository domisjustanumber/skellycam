# KVP0 — A shard for the longest V4L2 tests

**Status:** proposed, 2026-12-24 (agent).

## Decision

This entry changes item 1 of "Choices of the lane" of
[ADR-JV30](JV30-ci-shards-and-no-full-local-run-before-a-push.md). It follows item 1 of
[ADR-9NRJ](9NRJ-time-limits-of-the-quick-tests-and-the-ci-jobs.md): "When a shard comes near it, split the shard".

1. **A new shard.** The full tier of `test.yml` has the shard `capture-linux`. It holds `test_v4l2_fast.py`,
   `test_v4l2_hub.py`, `test_v4l2_hub_corrupt.py`, `test_v4l2_night.py`, `test_v4l2_quick_close.py` and
   `test_v4l2_second_camera.py` of `skellycam/tests/capture/`. The shard `capture` holds each other file of that folder and
   of `skellycam/tests/preview/`, so a new file goes into `capture`.
2. **macOS has no job for it.** Its shard `capture` runs all of these files, as before. Few of its runners exist
   ([ADR-N14T](N14T-decisions-of-the-user-on-the-ci-review-of-2026-11-25.md)).
3. **The limits stay:** 25 min for each job, and 30 s for a quick test.

## Reason

The new V4L2 tests run in phase 2, in one process. Most of them run only on Linux. So the Linux job of `capture` came to its
limit. No test failed.

## Evidence

Run of `test.yml` on the push of `465a2d3a`, 2026-12-24. The times are the differences of the time stamps of the log. In phase 2,
the stamp of a line is the end of its test.

| Phase 2 | Linux | Windows |
|---|---|---|
| All of `capture`, as it ran | 1281 s | 757 s |
| The six files of `capture-linux` | 715 s | 125 s |
| Each other file | 566 s | 632 s |

- Phase 1 of the shard took 100 s on Linux and 165 s on Windows. The six files have less than 5 s of it.
- The five cases of `test_t_unx_224_the_slow_passes_name_the_camera_and_the_step` took 58 s on Linux. They are now one recording
  with the five steps one after the other: 17 to 18 s on the development machine (Linux, 5 runs).
- `capture-linux` on the development machine, with these changes: phase 1 took 8 s and phase 2 took 721 s. The time on a Linux
  runner is not measured [NV].

## Alternatives rejected

- A higher time limit of the job: a run would take longer for each person who waits for it.
- All `test_v4l2_*.py` files in the new shard: with `test_v4l2_shared_loop.py`, its phase 2 takes 872 s on Linux.

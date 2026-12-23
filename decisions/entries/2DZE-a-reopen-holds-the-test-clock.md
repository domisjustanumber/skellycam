# 2DZE — A reopen holds the virtual test clock from the begin of its start-up

**Status:** proposed, 2026-12-23 (agent).

## Decision

`capture_session.install_loop_clock` also wraps `CameraLoop._start_up`. It calls `VirtualClock.expect` for the camera
loop thread before each start-up, thus also before the start-up of a reopen. This extends the clock rules of
[ADR-F4N7](F4N7-decisions-of-the-user-on-the-pace-tests-of-fix-lane-6.md) (Q673) and
[ADR-R394](R394-choices-of-fix-lane-7.md) (item 3), which cover only the start of the thread.
[`windows-capture.md` 16.1](../../specs/windows-capture.md#161-kinds) states the rule. No product code, no limit and no
bound of an old test changes.

## Reason

- `test_t_cap_311_a_resolution_change_before_the_window_of_a_check[result in the stop]` failed one time in phase 1 of
  CI on Linux: "not ready in 15 s".
- The close of the fake (`FakeSource.close`) leaves the clock. `CameraLoop._start_up` then reads the start of its 15 s.
  The loop waits on the clock again only in the open of the fake. Between these two points, the stall watch of the
  test was the only participant. It moved the time 0.1 s in each round, with no wait.
- The warm-up takes 3 s. Thus 12 s or more of that time fail the camera.
- The product has no such fault: a real camera loop reads the real clock.

## Evidence

pytest 9.2.0, Linux, on 08e5ce33, 2026-12-23, one process:

| Run | Without the fix | With the fix |
|---|---|---|
| `test_a_reopen_holds_the_time_until_its_open_waits_on_the_clock` (`test_helpers.py`): the loop sleeps 0.1 s after it read the start of its 15 s | failed 2 of 2; the time moved 4505 s and 4513 s | passed |
| `taskset -c 0 uv run pytest skellycam/tests/capture/test_states.py -k t_cap_311`, 12 runs of 3 tests | 9 of 36 failed | 0 of 36 failed |

## Alternatives rejected

- The marker `alone`. The failure also comes with one process on one core.
- A longer ready limit in the test. It hides the jump of the time.
- No `leave` in the close of the fake. The last close of a loop must leave the clock, because the loop then does work
  with no wait on the clock.

## Not repeated

- Between the close and the start-up, the other participants can still move the time. The 15 s do not count there.

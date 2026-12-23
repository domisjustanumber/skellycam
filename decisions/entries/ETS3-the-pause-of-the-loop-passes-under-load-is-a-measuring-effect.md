# ETS3 — The pause of the loop passes under load is a measuring effect: the test measures from a process with no load

**Status:** absorbed into [`specs/windows-capture.md#161-kinds`](../../specs/windows-capture.md#161-kinds),
[`specs/windows-capture.md#162-test-list`](../../specs/windows-capture.md#162-test-list),
2026-12-23 (commit to dom/pause-test-answers; was accepted, 2026-12-23 (user; the coordinator asked the questions and relayed the answers)).

## Decision

The words of the user, 2026-12-23: "Q59-62 yes". This entry records two of them:

- **Q59.** "Thread mode in the pause test: Remove only its 1-second check, since the app never runs cameras that way?"
  Yes. The recommendation was "Yes. The separate-process check stays."
- **Q60.** "accept the written finding that the pauses came from the test's timer" (this entry). Yes.

1. `test_the_loop_passes_have_no_pause_above_1_s_under_load` of `skellycam/tests/capture/test_stall_watch.py` measures
   the pause of the loop passes from a process with no load (`OutsideWatcher`), not from a thread of the loaded test
   process. The bound (1 s) and the window (12 s of load and 0.5 s after it) do not change.
2. A stop of the counter that goes on to the end of the window counts as a pause. The old watcher counted only a
   pause that ended.
3. Only PROCESS workers have the bound of 1 s (Q59). With THREAD workers the pause is real, and that case failed in
   about half of the runs on the development laptop, but the product runs camera loops as processes only. The other
   THREAD tests stay, also the check that no camera ends. This changes the THREAD half of Q672
   ([ADR-F4N7](F4N7-decisions-of-the-user-on-the-pace-tests-of-fix-lane-6.md) item 4), not the PROCESS half (Q721).
4. `AliveWatcher` stays for T-UNX-75, where the test process has no load.

## Reason

1. With PROCESS workers, the camera loop does not pause. By its own notes, the longest time between two passes was
   0.034 s to 0.042 s in 11 runs. The old watcher gave 0.912 s to 1.875 s in the same runs.
2. In the longest pause that the old watcher saw, the loop made 20 to 707 passes.
3. The old watcher is a thread of the test process. Four threads there run Python with no pause, and the watcher
   waits for the GIL. Its longest time between two polls is the pause that it gives. It made 78 to 246 polls in 12 s.
   With no load it made about 5,100.
4. The old measurement also missed a real pause: in 1 of 3 runs with a real stop of 1.2 s it gave 0.967 s for that
   camera, which is under the bound.

## Consequences

- The main-process watch (`CameraGroup._watch_passes`) is also a thread of the main process, so a load delays its
  rounds. It ends a camera only when two of its rounds read the same count. A loop that makes a pass each 0.05 s or
  less gives a new count in each round, so a late round alone ends no healthy camera. No camera ended in the runs.
  A load can make the watch end a stalled camera later than 2.6 s after its last pass. This was not measured.
- The new watcher ran on Linux only. Windows and macOS: not verified `[NV]`.

## Evidence

Tool: [`measure_pause_under_load.py`](../scripts/measure_pause_under_load.py), Python 3.13.18, Linux 7.0.0, a laptop with
6 cores (i7-9750H), fake cameras only, 2026-12-23. One run is 12 s of load. Each value is the larger one of the two
cameras, in s. `loop`: the notes of the camera loop itself. `outside`: a process with no load. `inside`: the old
watcher. The command of a row is
`uv run python decisions/scripts/measure_pause_under_load.py --out <folder> --workers <kind>` with the options of the row.

| Runs | Options | `loop` min / median / max | `outside` min / median / max | `inside` min / median / max | `inside` at 1 s or more |
|---|---|---|---|---|---|
| 11 | `process` | 0.034 / 0.034 / 0.042 | 0.035 / 0.036 / 0.042 | 0.912 / 1.057 / 1.875 | 7 of 11 |
| 12 | `thread` | 0.667 / 1.022 / 1.615 | 0.666 / 1.021 / 1.616 | 0.783 / 1.020 / 1.618 | 7 of 12 (`loop`: 6 of 12) |
| 3 | `process --load 0` | 0.034 / 0.035 / 0.035 | 0.035 / 0.036 / 0.036 | 0.036 / 0.036 / 0.042 | 0 of 3 |
| 1 | `thread --load 0` | 0.036 | 0.037 | 0.036 | 0 of 1 |
| 3 | `process --switch-ms 0.5` | 0.034 / 0.037 / 0.040 | 0.035 / 0.035 / 0.041 | 0.070 / 0.074 / 0.075 | 0 of 3 |
| 3 | `process --suspend 1.2` | 1.216 / 1.217 / 1.233 | 1.216 / 1.217 / 1.234 | 0.972 / 1.231 / 1.234 | 2 of 3 |

- `--switch-ms 0.5` changes only how fast a thread of the main process gets the GIL (5 ms by default). The pause of
  the old watcher fell to 0.075 s or less. Thus the wait for the GIL makes the pause, and not the camera process or the scheduler.
- `--suspend 1.2` stops one camera process for 1.2 s. The outside process sees that real pause in each run.
- The longest time between two polls of the outside process was 0.002 s to 0.011 s.
- One more `thread` run is not in the table: test suites of another lane ran at the same time. Its longest pause
  was 0.385 s. Other agents ran short test runs during some of the last 13 runs. The load average at the start of
  a run was 0.34 to 3.87.

The 11 runs with `process`:

| Load average | `loop` | `outside` | `inside` | Passes of each loop in the pause of `inside` |
|---|---|---|---|---|
| 0.34 | 0.034 | 0.035 | 1.875 | 57, 104 |
| 0.68 | 0.034 | 0.035 | 1.472 | 45, 288 |
| 0.70 | 0.034 | 0.036 | 1.057 | 125, 28 |
| 1.46 | 0.034 | 0.036 | 0.922 | 28, 106 |
| 1.73 | 0.034 | 0.035 | 1.026 | 20, 707 |
| 1.74 | 0.038 | 0.037 | 0.985 | 183, 29 |
| 2.27 | 0.035 | 0.035 | 1.064 | 29, 462 |
| 1.94 | 0.038 | 0.039 | 0.919 | 25, 81 |
| 1.65 | 0.034 | 0.036 | 1.222 | 37, 183 |
| 1.41 | 0.042 | 0.042 | 1.409 | 209, 42 |
| 1.32 | 0.034 | 0.035 | 0.912 | 25, 270 |

## Alternatives rejected

1. A looser bound or a shorter window: Q912 forbids it without the user, and it keeps a wrong measurement.
2. Notes of the camera loop in the test: a patch of the product loop in the camera process. The outside process gives
   the same value to within 0.002 s with no patch.
3. A shorter switch interval in the test process: it makes the load of the main process weaker.

## Not repeated

- Do not measure a time from a thread of a process that the test loads. The thread measures its own wait for the GIL.

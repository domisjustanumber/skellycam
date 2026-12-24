# M1X6 — A log line of a camera process never holds up the camera loop

**Status:** proposed, 2026-12-24 (the lane `dom/log-lines-off-the-camera-loop`; the supervisor chose the general way after an
independent review. The rest is the choice of the agent).

## Decision

1. **One log thread in each camera process** owns the handlers of skellylogs: the log file, the log queue of the app and the
   console. Each other thread puts its finished line in a queue in memory and goes on. skellylogs does not change.
2. **Only camera processes** have it. The main process, the THREAD workers and the QuickCheck process stay as they are.
3. **The queue has a limit and never waits:** 1000 lines for DEBUG and INFO, 2000 for WARNING and above. One line gives the count of
   the lines left out.
4. **The end takes no more time.** The last messages and the last log lines share the 1.0 s that the close dict had
   (`DIAGNOSTICS_FLUSH_S`). When lines still wait then, the process waits for the results of its take and ends with `os._exit` and
   the same exit code. The camera closes before all of this.
5. **After a hang**, the process waits at most 1.0 s for its log lines, then ends hard.
6. **The handlers never go back** to the other threads, also not at the end.

The rules in full are in [`specs/windows-capture.md`](../../specs/windows-capture.md) 4.5.

## Reason

- The loop thread wrote its own lines, so a slow output stopped the camera. The waiting place holds one image, and the gate waits
  for all cameras. Thus one slow line in one camera skips images in each camera.
- The stall watch ends a camera whose loop makes no pass for 2.5 s. Thus any line at a stuck console can end a camera, not only
  the line that was measured.

## Consequences

- Lines can be lost: at a native crash or a kill, and when the 1.0 s runs out. On a busy disk that can be seconds of lines. No line
  tells of the loss. The main process logs the exit code only when it is not 0 and no close of the camera runs.
- One stuck handler stops all three. A console that stopped for good loses each line after the one that it holds, also in the log
  file and in the log panel. A log thread of its own for the console is a later step
  ([`specs/windows-capture.md`](../../specs/windows-capture.md) 23.3).
- In the log panel, `msg` is the finished text and a traceback is only in `exc_text`. A log call with arguments that do not fit
  gives a normal line, not an error on stderr.
- The end uses the private call `multiprocessing.util._exit_function()`. Check it at each change of the Python version.
- The matching of images between cameras, the count of the skipped images and the levels do not change.

## Evidence

**Measured with real cameras, the cause** (Linux, four cameras at 1080p and 120 fps, 2026-12-24, with the code before this change). The tool is
`skellycam/tests/capture/fast_run.py` of the branch `dom/hub-corrupt-run`; this branch does not have it.

- In one take, the step `log` of the loop took 92.5 ms and 52.8 ms in one camera, and 22.7 ms in another. Each camera skipped 13
  images in that take. The standard output went to a file on the disk that also took the video. The log files were in memory.
- The images that each camera skipped and that its rate does not explain:

| Standard output | Takes | Skipped images for each camera |
|---|---|---|
| On the disk of the video | one minute each | 22 and 6 in the first two takes; 13 in one of two later takes, 0 in the other |
| In memory | 25 min, in two halves | 0 in one half, at most 1 in the other |

- Other skips of that day came from the dark screen of the laptop, another subject.

**Measured with real cameras, this change** (Linux, 2026-12-24, 16:04 to 16:12). Four sessions of the step T4, with the code
before and after this change in turn. A take has 60 s: three cameras at 1080p and one at 720p, at 120 fps, 116 MB/s.
The standard output and the log file of the app were on the disk of the video. The screen was off. A first take that is not
reliable gets a second one. The numbers come from
[`compare_log_step_on_cameras.py`](../scripts/compare_log_step_on_cameras.py), which gives the commands.

| Take | Code | Skipped images for each camera that its rate does not explain | Longest step `log` of a slow pass |
|---|---|---|---|
| 1 | before | 0 | 0.5 ms |
| 2 | after | at most 1 | 0.15 ms |
| 3, first take | before | 4 | 41.3 ms in one camera, 27.8 ms in another |
| 3, second take | before | 10 to 11 | 97.5 ms in one camera, 43.0 ms in another |
| 4 | after | 0 | 0.33 ms |

- No take had a corrupt image or an image that the driver lost.
- These are few takes: three before and two after. One take before the change also had no stall, so the two good takes alone do
  not prove the change. The tests with a stuck console support it.

**Measured with fake cameras** (Linux, `skellycam/tests/capture/test_log_thread.py`, 2026-12-24, one run of each test):

| Stuck console | Without the log thread | With it |
|---|---|---|
| In a recording of two cameras (T-CAP-353) | Both are `dead`: "no loop pass for 2.5 s" | Both record on |
| At a close in a recording (T-CAP-359) | The main process ends both processes by force | Both end by themselves, and the files are complete |
| At a close that keeps its USB reservation (T-UNX-241) | 6.02 s, ended by force, `camera-close-cut` | Ends by itself, no `camera-close-cut` |

**Supposed, not measured:** the log file in the home folder can cause the same stall in normal use, when the disk is busy.

**Not verified:** more and longer takes with real cameras; Windows and macOS; a console that stops because a person selects text in it.

## Alternatives rejected

- Only the line of the dropped frames goes another way, or comes less often: it removes the measured stall, but each other line of the
  loop and of the close can still wait at a stuck console.
- `QueueHandler` and `QueueListener` of Python: the end of the listener waits with no limit for a stuck handler, and the text of a
  line is made under the lock of the handler.
- The handlers go back to the root logger at the end: a line of a take writer can then wait for good, before it closes its files.

# 9MA0 — Decisions of the user on the OpenCV threads of a camera process

**Status:** absorbed into [`specs/frame-ring.md#82-the-decode-stage`](../../specs/frame-ring.md#82-the-decode-stage),
[`specs/frame-ring.md#12-test-list`](../../specs/frame-ring.md#12-test-list),
[`specs/frame-ring.md#131-weak-points-and-work-not-built-in-phase-2`](../../specs/frame-ring.md#131-weak-points-and-work-not-built-in-phase-2),
2026-12-23 (commit to dom/macos-ci-timers; was accepted, 2026-12-23 (user; the coordinator relayed the words)).

## Decision

The words of the user, 2026-12-23: "ok so make an open work item to test the impact of threaded opencv calls. It feels like
it's something we can build a rule around - e.g use up to x% of the cores, with a max of y. But for now keep it at 1
thread and fix the test on macos".

1. Each camera process keeps `cv2.setNumThreads(1)` at its start. The product does not change.
2. The effect of more OpenCV threads is open work: `specs/frame-ring.md` 13.1 gives the full item. x and y are not decided.
3. On macOS, T-RING-45 checks that the product calls `cv2.setNumThreads(1)`, and no other number (Q65, yes). Linux and
   Windows keep the check `cv2.getNumThreads() == 1`.

## Reason

- On macOS, OpenCV 5.1.0 has the GCD backend. There, `cv2.setNumThreads` gives the number to no thread pool
  ([`setNumThreads`](https://github.com/opencv/opencv/blob/e4f78fbcf1a773fbed69e14500e8b734963eb585/modules/core/src/parallel.cpp#L759-L762)), and `cv2.getNumThreads()` gives the number of CPUs
  ([`getNumThreads`](https://github.com/opencv/opencv/blob/e4f78fbcf1a773fbed69e14500e8b734963eb585/modules/core/src/parallel.cpp#L683-L685)). Thus the old check cannot pass on a Mac with more than one CPU.
- The call still has an effect there: with the number 1, OpenCV starts no parallel loop
  ([`parallel_for_impl`](https://github.com/opencv/opencv/blob/e4f78fbcf1a773fbed69e14500e8b734963eb585/modules/core/src/parallel.cpp#L566-L569)).

## Evidence

The macOS check ran on Linux, on 2026-12-23, with the real camera worker and a fake camera (one run of each case):

| Product line | macOS check | Linux check |
|---|---|---|
| removed | red: calls `[]` | red: 4 threads |
| `cv2.setNumThreads(2)` | red: calls `[2]` | red: 2 threads |
| `cv2.setNumThreads(1)` | green | green |

The result on macOS is [NV] until a CI run.

## Open work

`specs/frame-ring.md` 13.1.

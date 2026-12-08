# F4TX — Evidence: mutation runs of lane L7

The mutation runs of [ADR-F4TX](../entries/F4TX-lane-l7-shorter-fake-waits-of-the-capture-tests.md), on Windows, pytest of `uv.lock`, one mutant at a time under the exclusive test lock of the machine.

Mutation runs at 82c71b883, on the changed tests only. The mutants were in the working tree only, and were not
committed. These mutants fail their tests:

- `hard_end` returns before `os._exit(1)`: T-CAP-82 and T-CAP-110 fail.
- `time.sleep(2.5)` in `hard_end`: the T-CAP-40 `pace` test fails (bound 3.5 s; the old bound was 7 s).
- The periodic control read on the loop thread: T-CAP-82 fails.
- `starting` in `GATE_STATES`: T-CAP-40 fails.
- `time.sleep(0.3)` in `_fail`: T-CAP-80 fails. `FIRST_FRAME_TIMEOUT_S = 4.0`: T-CAP-80 fails.
- The dead reason "hang" changed, or no `missing` rows from `complete_pair`: T-CAP-110 fails.
- The watch on in a close (no `closing` check): F9 fails.
- One changed byte of the payload of `OpenCVSource.read_frame`: `test_capture_reads.py` fails.

These mutants pass T-CAP-110, with the 2 s take and with the old test (10 s take, 5 s hang) of 1b52275b8:
`mkv.py` without `cluster_size_limit`, and `mkv.py` without `flush_packets`. The reading of the lane, not
verified: the Matroska muxer starts a cluster at each keyframe over 4 KB, and each MJPEG frame of the fake is such
a keyframe. Without `flush_packets`, the buffer of the writer loses only the last frame or so, and
`last >= armed_row` allows a loss after the arm (Q671).

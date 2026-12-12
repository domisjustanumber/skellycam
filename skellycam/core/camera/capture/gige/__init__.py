"""GigE Vision capture from the SkellyVision bridge (specs/gige-capture.md, ADR-6DBD).

The broker of the server process holds GVCP control of each device (`broker`). Each source of a device is one camera
of skellycam: its camera process has a `GigESource` that receives the stream (`source`). `clock_sync` maps device time
to `perf_counter_ns`; `chunks` reads the chunk data of a frame.
"""

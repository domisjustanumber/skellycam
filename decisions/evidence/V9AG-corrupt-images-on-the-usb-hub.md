# Evidence of V9AG: the corrupt images on the USB hub

**Not run yet.** This is the form for the result of rule 1 of
[ADR-V9AG](../entries/V9AG-the-run-for-the-cause-of-the-corrupt-images.md). Fill each `<...>`, and delete this paragraph.

Tool: the hardware test T-UNX-160 of `specs/unix-capture.md` 6.3
(`skellycam/tests/capture/test_v4l2_hub_corrupt.py`), with the product code of the commit `<commit>` (Python 3.13.18).
Command of each step: see the docstring of that file. Summary:
`uv run python -m skellycam.tests.capture.hub_corrupt_run <results>.jsonl`. Date: `<date>`. System: the laptop of
[the evidence of ADR-4WZX](4WZX-linux-usb-camera-measurements.md), with the kernel `<release>`. The hub: `<model>`, in the
port `<port>`. The camera under test: the AR0234 `<colour or mono>`. The cable of step 06-F: `<length and kind>`. Runs: 1
session, with 2 starts for each camera setting. The Razer Kiyo Pro was closed.

- What a person did in another way than the plug list: `<none, or what>`.
- Steps that stopped or ran again, and why: `<none, or which>`.
- Lines of the kernel log about USB in the run: `<none, or how many of each>`.

`<The output of the summary: the corrupt images, the count of the images, the predictions and the missing arms.>`

Answers from the lines of the buffers:

- The start mark is only in the first piece of a split image, and the end mark only in the last: `<yes, or the exceptions>`.
- The PTS shows the open case of [10.1](../../specs/unix-capture.md#101-weak-points): `<yes or no; how many>`.
- The corrupt buffers with the error bit 0x40 in a header: `<count of all>`. This is weak proof: a packet with the bit can be
  absent from the metadata.

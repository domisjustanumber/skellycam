# SR04 — One pin of skellyspecs, with the kind of the sample time

**Status:** proposed, 2026-12-23 (an agent chose the details).
**Depends on:** skellyspecs 8G5Y (absorbed on 2026-12-23),
[permalink](https://github.com/domisjustanumber/skellyspecs/blob/08f259e8eccb67a7dff1ff673811e318188dedf5/recording-files/decisions/entries/8G5Y-the-kind-of-the-sample-time-in-the-row-flags.md)

## Decision

1. **One pin.** `[tool.skellyspecs]` has the default pin `08f259e8eccb67a7dff1ff673811e318188dedf5`. The suite
   `recording-files` has no pin of its own. This replaces that part of item 1 of
   [ADR-TE47](TE47-conformance-suites-of-skellyspecs-in-pyproject.md), and the first item of its open work.
2. **The adapter** gives the kind of `sample_ns` to the recorder (`sample_kind` of `write_frame`). This replaces item 9 of
   [ADR-D4FK](D4FK-the-kind-of-time-of-a-frame-goes-with-the-frame.md). `test_sft_780_kind_of_each_row` must pass.

## Reason

- The format has the bits 32 and 64 since this commit (SFF-907, SFF-908), so the recorder and the pin agree.
- The suite `certify-reports` has the same tests at both commits. Thus no suite needs an older pin.

## Consequences

- `format_version` stays `2.0.0-alpha.1`. The recorder writes the same bytes as before.

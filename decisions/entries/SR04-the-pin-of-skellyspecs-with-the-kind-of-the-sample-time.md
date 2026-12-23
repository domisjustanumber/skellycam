# SR04 — One pin of skellyspecs, with the kind of the sample time

**Status:** proposed, 2026-12-23 (an agent chose items 1 and 2; the user approved item 3).
**Depends on:** skellyspecs 8G5Y (absorbed on 2026-12-23),
[permalink](https://github.com/domisjustanumber/skellyspecs/blob/08f259e8eccb67a7dff1ff673811e318188dedf5/recording-files/decisions/entries/8G5Y-the-kind-of-the-sample-time-in-the-row-flags.md)

## Decision

1. **One pin.** `[tool.skellyspecs]` has the default pin `08f259e8eccb67a7dff1ff673811e318188dedf5`. The suite
   `recording-files` has no pin of its own. This replaces that part of item 1 of
   [ADR-TE47](TE47-conformance-suites-of-skellyspecs-in-pyproject.md), and the first item of its open work.
2. **The adapter** gives the kind of `sample_ns` to the recorder (`sample_kind` of `write_frame`). This replaces item 9 of
   [ADR-D4FK](D4FK-the-kind-of-time-of-a-frame-goes-with-the-frame.md). `test_sft_780_kind_of_each_row` must pass.
3. **Two rows that are not a pass** in `sff_expected.toml`: `test_sft_780_repair` fails, because the adapter has no
   `repair_take` (5c). `test_sft_742_golden_part[*]` is skipped, because freemocap writes the annotated videos.
   The user approved these two rows for now, 2026-12-23: "Q77 yes". The question: "Do you approve recording these two
   exceptions in SkellyCam's shared format tests for now: the crash repair test as "expected to fail", and the
   annotated video test as "skipped"?" (Q77) is the number in that session, not a Q number of this log. A row goes when
   its reason goes.

## Reason

- The format has the bits 32 and 64 since this commit (SFF-907, SFF-908), so the recorder and the pin agree.
- The suite `certify-reports` has the same tests at both commits. Thus no suite needs an older pin.

## Consequences

- `format_version` stays `2.0.0-alpha.1`. The recorder writes the same bytes as before.

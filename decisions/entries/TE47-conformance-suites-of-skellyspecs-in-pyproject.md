# TE47 — The conformance suites of skellyspecs run from `pyproject.toml`

**Status:** proposed, 2026-12-23 (the user approved the direction; an agent chose the details). It
carries out skellyspecs ADR-GWF3, which is also proposed.

## Decision

1. **The pins** are in `[tool.skellyspecs]` of `pyproject.toml`: one default pin, and the own pin
   `cf6dcc23` of the suite `recording-files`. The pins in `sff_expected.py`, `test.yml`, `recorder.yml` and
   `certify-templates.yml` go. This replaces item 1 of [ADR-XCX0](XCX0-choices-of-the-format-sync-to-skellyspecs.md).
   The commit that `specs/recorder.md` and `specs/player.md` cite as their source does not change.
2. **T-REC-37** is the suite `recording-files` of `test_skellyspecs.py`. The adapter and `sff_select.py`
   stay. `sff_expected.toml` replaces `sff_expected.py`.
3. **The template file.** The suite `certify-reports` replaces the workflow `certify-templates.yml`.
   `skellycam/tests/certify/skellyspecs_adapter.py` reads the codes from `REASON_CODES.md`.
4. **CI.** `test.yml` (the shard `rest` and the quick tier) and `recorder.yml` get the pinned commit with
   `test_skellyspecs.py fetch`. When this step fails, the job fails. Before, T-REC-37 was skipped.
5. **Declarations.** `[[tool.skellyspecs.format]]` gives the versions of the certify report and of the
   template file. The recording files have none: the writer gives `format_version` 2.0 and
   `format_prerelease` 1, and the format now has one version string (skellyspecs ADR-P3HY).

## Reason

- The pins were in four files. A test that is skipped in CI finds nothing.
- Each repository that implements a spec now runs the same tests in the same way.

## Consequences

- The certify templates are checked in the shard `rest` and in the quick tier, not on each push to
  each branch.

## Evidence

The suites ran on the program at `1d2c3c1c2`, Windows, Python 3.13.18. At `cf6dcc23`, the results of the
recording suite were the table of `specs/recorder.md` 12.3. At `1e971bf9`,
`test_sft_771_missing_rows_and_placeholder` fails, because of the version fields of item 5.

## Open work

- Change the writer to the one version string. Then move the pin of the suite `recording-files` and add its
  declaration.
- The reader of the player (TypeScript) has no adapter.

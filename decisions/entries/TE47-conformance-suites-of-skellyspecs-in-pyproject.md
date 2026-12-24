# TE47 — The conformance suites of skellyspecs run from `pyproject.toml`

**Status:** absorbed into
[`specs/recorder.md#123-conformance-check-against-skellyspecs`](../../specs/recorder.md#123-conformance-check-against-skellyspecs),
[`specs/certify.md#310-the-new-certification-checks-format-1130-alpha3-u-new-checks-q2-to-q10-p`](../../specs/certify.md#310-the-new-certification-checks-format-1130-alpha3-u-new-checks-q2-to-q10-p),
[`specs/recorder.md#0-how-to-read-this-spec`](../../specs/recorder.md#0-how-to-read-this-spec),
[`specs/player.md#0-how-to-read-this-spec`](../../specs/player.md#0-how-to-read-this-spec),
[`pyproject.toml`](../../pyproject.toml),
[`skellycam/tests/take_recorder/test_skellyspecs.py`](../../skellycam/tests/take_recorder/test_skellyspecs.py),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user, Q1699 of
[ADR-WK9X](WK9X-decisions-of-the-user-on-q1694-to-q1699.md))). It carries out skellyspecs ADR-GWF3.

## Decision

1. **The pins** are in `[tool.skellyspecs]` of `pyproject.toml`: one default pin, and
   an older pin of its own for the suite `recording-files`. The pins in `sff_expected.py`, `test.yml`, `recorder.yml` and
   `certify-templates.yml` go. This replaces item 1 of [ADR-XCX0](XCX0-choices-of-the-format-sync-to-skellyspecs.md).
   `specs/recorder.md` and `specs/player.md` cite `cf6dcc23` as their source, and `1e971bf9` for the version rules.
2. **T-REC-37** is the suite `recording-files` of `test_skellyspecs.py`. The adapter and `sff_select.py`
   stay. `sff_expected.toml` replaces `sff_expected.py`. It also has a row for each test that passes, so a passing
   test that goes from the suite is a failure.
3. **The template file.** The suite `certify-reports` replaces the workflow `certify-templates.yml`.
   `skellycam/tests/certify/skellyspecs_adapter.py` reads the codes from `REASON_CODES.md`.
   Its `certify_reports()` gives a quick report and a full report. The real run code makes them with the fake cameras of
   the certify tests.
4. **CI.** `test.yml` (the shard `rest` and the quick tier) and `recorder.yml` get the pinned commit with
   `test_skellyspecs.py fetch`. When this step fails, the job fails. Before, T-REC-37 was skipped.
5. **Declarations.** `[[tool.skellyspecs.format]]` gives the versions of the certify report, of the
   template file and of the recording files. The recording files have `writes` `2.0.0-alpha.1` and `reads` `[2]`
   ([ADR-945Z](945Z-one-format-version-in-the-recorder-and-the-player.md)). The certify report has `reads` `[1]`: the
   report store takes each version of major 1 and refuses each other major. The template file has no `reads`.

## Reason

- The pins were in four files. A test that is skipped in CI finds nothing.
- Each repository that implements a spec now runs the same tests in the same way.

## Consequences

- The certify templates are checked in the shard `rest` and in the quick tier, not on each push to
  each branch.

## Evidence

One run of each suite on Windows, Python 3.13.18.

- At the default pin `5112d65a6c1eafff2fb9f2dc4b4eb25e87d36314` and the pin `e18a3c1a8acbe77be899f20a7914cda1cb08363d` of
  `recording-files`, `test_skellyspecs.py` passes: 3 tests, 2026-12-23. `fetch` got the two commits from GitHub.
  Suite `recording-files`: 9 pass, 20 fail and 5 skip, each as `sff_expected.toml` expects. Suite `certify-reports`: 2 pass.
  The check of the declarations of item 5: no fault.

Before the commit `e18a3c1a`, `tools/run_conformance.py --project` ran with the working tree of skellyspecs: `1e971bf9` and
changes with no commit.

- Suite `recording-files`, the recorder at `728f3db30` with the old version fields: one difference from
  `sff_expected.toml`, `test_sft_771_missing_rows_and_placeholder` fails.
- Suite `recording-files`, the recorder at `72a3aede6` with the version of item 5: no difference.

## Open work

- The suite `recording-files` stays at its older pin. At `5112d65a`, the 4 tests `test_sft_742_golden_part` of the
  annotated videos are skipped, because FreeMoCap writes these files and skellycam does not. A move of this pin needs
  a row with the outcome `skip` in `sff_expected.toml`, or a change of `sff_select.py`.
- No tracked test opens a take of the real recorder in the real player reader. The planned TypeScript adapter must close it.
- `template_texts()` reads the template files of other packages and does not check their version. It must refuse
  each major other than 1. Then add `reads = [1]`.

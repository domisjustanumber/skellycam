# SE6K — A "When to run" table in AGENTS.md

**Status:** proposed, 2026-12-08 (agent: the docs lane of the test speed review).

## Decision

Section 3 of [`AGENTS.md`](../../AGENTS.md#when-to-run) gets the heading "When to run". It replaces the rule
"Run `uv run pytest`. These tests must pass."

1. A change runs the tests of each row that its files match. Each change also runs `uv run pytest tools/tests`.
2. Before a push, these run one time: the full `uv run pytest` with no marker filter, the four UI suites and the
   two type checks.
3. The rows:
   - Only docs, `decisions/`, `specs/` or `tools/`: `uv run pytest tools/tests`.
   - `skellycam-ui/**`: the four npm scripts `test:cameras`, `test:player:unit`, `test:recording-shutdown` and
     `test:player:browser`, which can run at the same time; `npx tsc --noEmit` and
     `npx tsc -p tsconfig.tests.json --noEmit` (the two steps of the CI job `frontend-typecheck`); and the two Python
     tests that read `skellycam-ui/` files, `skellycam/tests/preview/test_camera_message_fixture.py` and
     `skellycam/tests/preview/test_old_format_deleted.py`.
   - A Python path that the UI suites use: also `test:player:unit` and `test:player:browser`. The list of paths is
     in the table.
   - Only test files: those files with no marker filter, so that their timed tests also run.
   - A `conftest.py`, `skellycam/tests/mocks/**`, a shared test helper, `pyproject.toml` or `uv.lock`: the quick
     set.
   - Python product code: the quick set, and the test files of the changed code with no marker filter.
4. The quick set is the marker filter
   `not pace and not capture_timing and not capture_local and not ring_slow and not recorder_slow and not sample_data and not real_data`.

The choices of this lane:

- A. `tools/` is in the first row. The tests of a tool are in `tools/tests/`, and no file in `tools/` imports the
  product.
- B. "Each change also runs `uv run pytest tools/tests`" is one sentence, not a part of each row. The quick set
  includes `tools/tests` through `testpaths` of `pyproject.toml`.
- C. `skellycam/tests/capture_timings/summary_fixture.json` is the fixture of `capture_timings.py` in the list of
  UI paths. `timings.test.ts` of `test:player:unit` reads it.
- D. A row for a test-only change runs the changed files with no marker filter. This runs their timed tests. The
  text does not use the term "timed test".
- E. The CI lane of the test speed review moves the job `frontend-typecheck` from `.github/workflows/test.yml` to
  its own workflow `.github/workflows/frontend-typecheck.yml`. `test.yml` then ignores a push that changes only
  `skellycam-ui/`, and its main pytest step leaves out `sample_data` (item 1 of part 1 of
  [ADR-J0T5](J0T5-decisions-of-the-user-on-the-test-speed-review.md)). This lane changes the text of
  [`windows-capture.md` 15](../../specs/windows-capture.md#15-ci-d47) to agree with that CI change. The CI lane
  also adds `skellycam/__init__.py`, `skellycam/api/**`, `skellycam/core/**`, `skellycam/utilities/**`,
  `pyproject.toml` and `uv.lock` to the push and pull request triggers of `.github/workflows/player.yml`. This lane
  adds those paths to the trigger text of `player.yml` in [`player.md`](../../specs/player.md) and in
  [`preview-4b.md` 7.8](../../specs/preview-4b.md#78-counts-and-ci-agent-12).

## Reason

The old rule made each change run the full suite, about 36 min, also a change of only UI files. The UI suites were
not named. Section 4 of the review of 2026-12-08 gives the trigger lists of each UI suite. The full run
before a push stays the safety net. Phase 3 of
[ADR-J0T5](J0T5-decisions-of-the-user-on-the-test-speed-review.md) adds a tool that gives the rows for a change.

## Alternatives rejected

- `pytest-testmon`: it traces only the pytest process. It does not see the spawned camera and session children.
- A row for each UI suite: the four suites take about 52 s at the same time. A finer row saves little.

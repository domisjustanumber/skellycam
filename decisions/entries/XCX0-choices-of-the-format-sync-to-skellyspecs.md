# XCX0 — Choices of the format sync to skellyspecs

**Status:** rejected, 2026-12-09 (commit to dom/old-name-takes: the choices about the old name are void after Q1409
and Q1410 of [ADR-H606](H606-decision-of-the-user-on-takes-with-the-old-name-q1395.md), and `specs/recorder.md`
12.3 and its file table state the other choices; was proposed, 2026-12-09 (agent; waits for the user)).

## Decision

1. **The pin and the checkout.** T-REC-37 finds the format in `SKELLYSPECS_DIR` or `../skellyspecs`,
   and exports `pyproject.toml` and `recording-files/tests/conformance/`. `recorder.yml` checks out
   `domisjustanumber/skellyspecs` at `SKELLYSPECS_COMMIT`. T-REC-37 also checks that the workflow
   pin is the pin of `sff_expected.py`.
2. **The expected results of T-REC-37.** One new row: `test_sft_712_jpeg_bytes[raw_source_nv12]`
   fails, as `[raw_source]` does: the recorder takes JPEG only. skellyspecs ADR-KJ91 (`NV12` in
   `capture_format`) needs no code: the writer writes `NV12` since Q808.
3. **One name.** `FORMAT_FIELD` of `folder_files.py` holds `skellyspecs`. The manifest, the capture
   info and the sidecar header use it.
4. **A take with the old name.** First a reader that refused it, with a message that named a
   converter, and the converter. Then, after Q1395, a reader that accepted the old name file by file,
   with the converter, `open_error`, `RENAMED_TAKE` and `openRoute` deleted.
5. **Not changed.** The pin of `specs/player-legacy.md` stays `fd41818e4`: that commit is on the
   format branch `dom/v1-player-rules`, not in `cf6dcc2`. The example path `../skellyfileformat/spec/`
   of `AGENTS.md` and `kit.toml` stays: it is kit text, and a change of its value needs a kit pull.

## Reason

- Items 1 and 2: T-REC-37 must run the tests of the pinned commit through the paths of that commit.
- Item 3: one constant for the name.
- Item 4: the rules of the user of that time (Q1124, then Q1395).

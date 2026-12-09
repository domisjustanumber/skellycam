# XCX0 — Choices of the format sync to skellyspecs

**Status:** accepted, 2026-12-09 (user, Q1395; items 1 to 3 and 6 are the choices of the lane of Q1123 and Q1124 of
[ADR-CY2V](CY2V-decisions-of-the-user-on-the-format-sync-to-skellyspecs.md), branch `dom/format-sync-2`).

## Decision

1. **The pin and the checkout.** T-REC-37 finds the format in `SKELLYSPECS_DIR` or `../skellyspecs`,
   and exports `pyproject.toml` and `recording-files/tests/conformance/`. `recorder.yml` checks out
   `domisjustanumber/skellyspecs` at `SKELLYSPECS_COMMIT`. T-REC-37 also checks that the workflow
   pin is the pin of `sff_expected.py`.
2. **The expected results of T-REC-37.** One new row: `test_sft_712_jpeg_bytes[raw_source_nv12]`
   fails, as `[raw_source]` does: the recorder takes JPEG only. skellyspecs ADR-KJ91 (`NV12` in
   `capture_format`) needs no code: the writer writes `NV12` since Q808.
3. **One name.** `FORMAT_FIELD` of `folder_files.py` holds `skellyspecs`. The manifest, the capture
   info and the sidecar header use it. The tests write a take with the old name through the old code
   path: they set it to `skellyfileformat`.
4. **A take with the old name opens as it is (Q1395).** The user wrote: "do not convert name change
   only takes, just open them without complaining." A take that differs from the format of today only
   by the name opens and plays as a take of the new name. "Only by the name" is: the first member name
   `skellyfileformat` of the manifest and of the capture info, the first sidecar line
   `# skellyfileformat=video_timing`, and the manifest `sha256` of the capture info that follows from
   these bytes. The TypeScript reader accepts the two names, file by file; in a sidecar only on the
   first line. Each check of the reader stays, also the row CRCs. The backend lists such a take as a
   take of the new name, with the same HTTP 409 for the old video endpoints. No code changes the
   files of such a take. No message tells the user about the name. A take that is old in another way
   gets the result of today. The writer writes only `skellyspecs`.
5. **No converter.** The module `convert_old_name.py`, its tests, the `open_error` member of the
   playback list, `RENAMED_TAKE` and `openRoute` are deleted. T-REC-54 to T-REC-58 and T-PLAY-100 are
   retired.
6. **Not changed.** The pin of `specs/player-legacy.md` stays `fd41818e4`: that commit is on the
   format branch `dom/v1-player-rules`, not in `cf6dcc2`. The example path `../skellyfileformat/spec/`
   of `AGENTS.md` and `kit.toml` stays: it is kit text, and a change of its value needs a kit pull.
   The sentences of section 18 of `recorder.md` keep the old name: they record decisions of that time.

## Reason

- Items 1 and 2: T-REC-37 must run the tests of the pinned commit through the paths of that commit.
- Item 3: one constant makes the old take with the code that wrote it, not a copy of that code.
- Items 4 and 5: the rules of the user: keep reading all old recording formats as they are, and play
  old recordings as they are, with no conversion. The converter changed the files of the user in
  place. The checksum needs no change: no code changes the files, so the `sha256` of the manifest
  stays the hash of the bytes on disk, and a row CRC does not cover the header [SFF-744].

## Consequences

- skellycam differs from SFF-864 and skellyspecs ADR-6PNN: they say that a reader does not accept
  `skellyfileformat`. The format repository does not record Q1395.

## Alternatives rejected

- A reader that refuses the old name, with a message that names a one-line converter, and a converter
  that rewrites the names and the manifest `sha256` in place (Q1124, the first form of this entry):
  rejected by the user (Q1395).
- A converter that writes the JSON again with `json.dumps`: it can change bytes other than the name.

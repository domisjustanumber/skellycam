# XCX0 — Choices of the format sync to skellyspecs

**Status:** proposed, 2026-12-09 (agent; waits for the user. Items 1 to 3 and 7 are the choices of the lane of
Q1123 and Q1124 of [ADR-CY2V](CY2V-decisions-of-the-user-on-the-format-sync-to-skellyspecs.md), branch
`dom/format-sync-2`, 2026-12-02. Items 4 to 6 are the choices of the lane that built the rule of
[ADR-H606](H606-decision-of-the-user-on-takes-with-the-old-name-q1395.md), branch `dom/old-name-takes`.)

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
4. **"Differs only by the name" in the bytes.** These differences, and no other: the member
   `skellyfileformat` in place of `skellyspecs` in the manifest and in the capture info; the first
   sidecar line `# skellyfileformat=video_timing`; and the manifest `sha256` of the capture info that
   follows from these bytes. These are the bytes that the writer makes with `FORMAT_FIELD` set to the
   old name.
5. **File by file.** The reader accepts the two names in each file on its own. A take with the old
   name in some files and the new name in others opens. In a JSON file the member can be at any
   position, as for `skellyspecs`. In a sidecar the old name counts only on the first line. Each check
   of the reader stays, also the row CRCs. No code checks the manifest `sha256` today; because no code
   changes the files, it stays the hash of the bytes on disk.
6. **Deleted.** The converter `convert_old_name.py` and its tests, the `open_error` member of the
   playback list, `RENAMED_TAKE` and `openRoute`. T-REC-54 to T-REC-58 and T-PLAY-100 are retired. The
   backend lists a take with the old name as a take of the new name, with the same HTTP 409 for the old
   video endpoints.
7. **Not changed.** The pin of `specs/player-legacy.md` stays `fd41818e4`: that commit is on the
   format branch `dom/v1-player-rules`, not in `cf6dcc2`. The example path `../skellyfileformat/spec/`
   of `AGENTS.md` and `kit.toml` stays: it is kit text, and a change of its value needs a kit pull.
   The sentences of section 18 of `recorder.md` keep the old name: they record decisions of that time.

## Reason

- Items 1 and 2: T-REC-37 must run the tests of the pinned commit through the paths of that commit.
- Item 3: one constant makes the old take with the code that wrote it, not a copy of that code.
- Items 4 and 5: the smallest reader change that opens each take that the old writer wrote. A take
  that a converter run stopped in the middle also opens.
- Item 6: after [ADR-H606](H606-decision-of-the-user-on-takes-with-the-old-name-q1395.md) nothing
  uses them. The converter changed the files of the user in place.

## Alternatives rejected

- A reader that refuses the old name, with a message that names a one-line converter, and a converter
  that rewrites the names and the manifest `sha256` in place (the first form of this entry): the user
  rejected it (Q1395, [ADR-H606](H606-decision-of-the-user-on-takes-with-the-old-name-q1395.md)).
- A converter that writes the JSON again with `json.dumps`: it can change bytes other than the name.

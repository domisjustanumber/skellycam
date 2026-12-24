# 945Z — One `format_version` in the recorder and the player

**Status:** absorbed into
[`specs/recorder.md#65-the-timing-sidecar-csv`](../../specs/recorder.md#65-the-timing-sidecar-csv),
[`specs/recorder.md#66-the-manifest`](../../specs/recorder.md#66-the-manifest),
[`specs/recorder.md#67-the-capture-info-json`](../../specs/recorder.md#67-the-capture-info-json),
[`specs/player.md#62-the-manifest`](../../specs/player.md#62-the-manifest),
[`specs/player.md#63-no-manifest-or-a-manifest-that-the-reader-cannot-use`](../../specs/player.md#63-no-manifest-or-a-manifest-that-the-reader-cannot-use),
[`specs/player.md#65-the-sidecar-header-and-the-column-line`](../../specs/player.md#65-the-sidecar-header-and-the-column-line),
[`specs/player.md#84-the-label-and-the-overlay-e6-agent-24`](../../specs/player.md#84-the-label-and-the-overlay-e6-agent-24),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user, Q1698 and Q1699 of
[ADR-WK9X](WK9X-decisions-of-the-user-on-q1694-to-q1699.md))).

## Decision

This entry carries out
[skellyspecs ADR-P3HY](https://github.com/domisjustanumber/skellyspecs/blob/1e971bf9a5eb1920d55557f20016cc67285690be/recording-files/decisions/entries/P3HY-one-semver-format-version-and-no-inner-versions.md).

1. **The recorder** writes `format_version` `2.0.0-alpha.1` in the manifest, in each timing sidecar and in the
   capture info. It writes no `format_prerelease`.
2. **The player** reads each version of major 2. A sidecar of another major is `unsupported_version`. A sidecar
   with another form of the text is `invalid` with `bad_metadata` (SFF-748).
3. **No old takes** (the user, 2026-12-23): the player does not read a take with `format_version` `2.0` and
   `format_prerelease`. This does not change the recordings of FreeMoCap v1 (`specs/player-legacy.md`).
4. **The manifest and the capture info** (a choice of an agent; the format gives no result for this case in the
   player). The player does not use such a file of another major or with a wrong version text. For the manifest,
   it rebuilds the links by a scan, as for each manifest that it cannot use. For the capture info, each camera
   shows its `camera_label`.
5. **The warning `prerelease`** comes from the tag `alpha.N`. It stays only in the state of the player.

## Reason

- The user, in words: "nothing has shipped with the old spec, so don't worry about backwards compatibility."
- SFF-708 makes a reader refuse a file with a major that it does not know, also a manifest.

## Consequences

- The player refuses a take that skellycam recorded before this change. Its media files do not change.
- FreeMoCap writes `format_version` `2.0` into the sidecar of an annotated video. The player does not open
  annotated videos yet (`specs/player.md` 4.5). When it does, it refuses that sidecar until FreeMoCap writes the
  new text.

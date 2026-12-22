# H.264 camera files: the file rule, the take compressor and the player route

Status: **proposed, revision 1, 2026-12-21.** The tests come before the code. The decisions of the
user are in [ADR-9DM8](../decisions/entries/9DM8-decisions-of-the-user-on-h264-camera-files.md)
(section 2). The choices of the agent are in
[ADR-23XP](../decisions/entries/23XP-choices-of-the-h264-camera-files-spec.md) (proposed, section 13).
The user has not accepted them.

**Build state.** Nothing of this spec is built. The order of the work is:

1. skellyspecs takes the format request of section 4. skellycam cannot change the format.
2. The tests of section 9 are written, and they fail.
3. Step H1: the take compressor (section 5).
4. Step H2: the player route (section 6). It needs the WebCodecs route of
   [`player-legacy.md`](player-legacy.md) 3.3, which is not built.
5. The live cases (section 7) wait for the interface of the skellyvision work.

## 0. How to read this spec

Marks:

- **[U n]**: item n of [ADR-9DM8](../decisions/entries/9DM8-decisions-of-the-user-on-h264-camera-files.md),
  a decision of the user of 2026-12-21. The entry holds the words of the user.
- **[agent n]**: an agent filled a gap. Section 13, item n, and item n of
  [ADR-23XP](../decisions/entries/23XP-choices-of-the-h264-camera-files-spec.md) give it.
- **[SFF-nnn]**: a rule of the recording format, `../skellyspecs/recording-files/SPEC.md`, at commit
  `1e971bf9a5eb1920d55557f20016cc67285690be` of skellyspecs.
- **[S n]**: the H.264 study, part A, `research/h264_study/part_a/NOTES.md`, section n, on branch
  `dom/h264-scrub-study` at commit 71caa2d0b. **[S RT]** is its `RESULTS_TABLE.md`. **[S BC]** is `research/h264_study/part_bc/README.md` on
  branch `dom/h264-encode-study` at commit af142c161. The study ran on one Windows 11 machine (RTX 3070,
  Electron 45.3.4, FFmpeg 9.0.2, PyAV 19.0.2). Each time marked "shared machine" is rough.
- **[L n.m]**: section n.m of [`player-legacy.md`](player-legacy.md). **6a n.m**: section n.m of
  [`player.md`](player.md). **[R n.m]**: section n.m of [`recorder.md`](recorder.md).
- **[NV]**: not verified. No evidence proves it. Section 12.2 lists each one.
- **later**: a part that this spec names but does not design.

This spec uses British spelling.

## 1. Purpose, scope, non-goals, terms

### 1.1 Purpose

A camera file of a take holds camera JPEGs today [SFF-732]. This spec adds H.264 as a second codec of
a camera file. It gives:

- the H.264 camera file (section 3) and the request to skellyspecs that adds it to the format
  (section 4);
- the take compressor, which makes H.264 camera files from the JPEG camera files of a finished take
  (section 5);
- the player route for an H.264 camera file (section 6);
- the constraints on a live H.264 source (section 7).

### 1.2 The four cases of the user [U 1]

| Case | Camera file | Made | This spec |
|---|---|---|---|
| 1 | Camera JPEG in MKV | live | No change. It stays the default, and the only format that skellycam writes live now [U 6]. |
| 2 | All-intra H.264 in MKV | live, for example by a single-board computer with a hardware encoder | The file rule (section 3). The live H.264 format [U 6]. The writer is later (section 7). |
| 3 | Inter-frame H.264 in MKV | live or after the take | The file rule (section 3), with the key interval of rule H5 (section 14, item 1). Live only when the link cannot carry all-intra [U 6]. The writer is later (section 7). |
| 4 | Inter-frame H.264 in MKV that plays and seeks well | after the take | The file rule (section 3), the compressor (section 5) and the player route (section 6). skellycam builds this case first [U 6]. |

One file rule covers the cases 2, 3 and 4 [U 6]. The cases differ only in the writer and in the
distance between key frames.

### 1.3 Scope

| Step | Delivers |
|---|---|
| H1 | The take compressor as a Python function, with its tests (section 5, T-H264-01 to T-H264-29 and T-H264-42 to T-H264-46). |
| H2 | The player route for an H.264 camera file, with its tests (section 6, T-H264-30 to T-H264-41). |

### 1.4 What waits

- The HTTP route and the dialog of the compressor. The user decides their look [agent 22].
- A hardware encoder in the compressor [agent 11].
- A live H.264 writer (section 7).
- The certify checks (section 8).

### 1.5 Non-goals

- A change of the JPEG capture, of the recorder or of the JPEG player path.
- A B-frame in a camera file [U 3].
- A decode on the server. The page decodes each frame
  ([ADR-X5MZ](../decisions/entries/X5MZ-rules-of-the-owner-for-the-playback-of-freemocap-v1-recordings.md)).
- A change or a copy of an old recording. The compressor reads only a take of the new format. An old
  recording plays as it is
  ([ADR-X5MZ](../decisions/entries/X5MZ-rules-of-the-owner-for-the-playback-of-freemocap-v1-recordings.md)).
- A change of the audio file, of an annotated video or of a timing value.

### 1.6 Decided elsewhere

| Subject | Where | This spec |
|---|---|---|
| H.264 is 8-bit 4:2:0. The page decodes it with WebCodecs. The WASM `h264` decoder is the fallback of one tile. | [ADR-VHD3](../decisions/entries/VHD3-answers-of-the-owner-q694-q717-q718.md), [L 19] | Sections 3 and 6. |
| The WebCodecs route, the fallback conditions F1 to F6 and the locked rule of play | [L 3.3], [L 3.4], [L 6.5] | Section 6 applies them and gives only the differences. |
| The take folder, the sidecar and the reader rules | `../skellyspecs/recording-files/SPEC.md` | Section 4 is a request. Until skellyspecs holds it, the format text applies. |
| The master clock, the frame choice and the tile | 6a 7 and 6a 8 | No change. |

### 1.7 Terms

| Term | Meaning |
|---|---|
| take, take folder, camera file, timing sidecar, device pair, position, row, `missing` row | As in section 1 of the format spec and in 6a 1.6. |
| H.264 camera file | A camera file whose video track holds H.264 (section 3). |
| JPEG camera file | A camera file of today: one `V_MJPEG` track [SFF-732]. |
| key frame | A frame that a decoder can decode with no other frame. In an H.264 camera file it is an IDR picture (rule H4). |
| key row | A row whose block holds a key frame. It has the flag `key` (rule H9). |
| key interval | The number of positions from one key frame to the next. |
| all-intra | Each frame is a key frame. The key interval is 1. |
| G(k) | The key row with the highest position that is not above k. |
| source take | The take that the compressor reads. |
| compressed take | The take that the compressor writes. |
| quality level | `standard` or `high` (5.4) [U 5]. |

## 2. Decisions of the user

[ADR-9DM8](../decisions/entries/9DM8-decisions-of-the-user-on-h264-camera-files.md) holds the words of
the user. The rules are:

1. **[U 1] Four cases of supported files.** The table of 1.2 gives them. Case 2 comes from the
   skellyvision work: a single-board computer encodes a raw camera sensor to H.264 and streams it over
   a network.
2. **[U 2] Replace or keep.** A compressed take can replace the JPEG take, or it can be beside the JPEG
   take. The person who starts the compressor chooses.
3. **[U 3] No B-frames.** An H.264 camera file has no B-frame.
4. **[U 4] Key interval.** An H.264 camera file has a key frame at least every 15 frames.
5. **[U 5] Quality.** The quality bar is a fixed x264 CRF, not an SSIM target. The default is CRF 23.
   The high level is CRF 18.
6. **[U 6] The recommendations that the user accepted.**
   1. One H.264 file rule covers the cases 2, 3 and 4. All-intra is a key interval of 1.
   2. Case 1 stays the default and the only format that skellycam writes live now.
   3. Case 2 is the live H.264 format.
   4. Case 3 is used live only when the link cannot carry all-intra. It then has P-frames only and a
      short key interval.
   5. skellycam builds case 4 first.

## 3. The H.264 camera file

These are the rules that skellycam needs. Section 4 gives them to skellyspecs as a request. The names
H1 to H14 are references of this spec.

- **H1 Codec.** The camera file has one video track with CodecID `V_MPEG4/ISO/AVC`. Its `CodecPrivate`
  holds the AVC decoder configuration record (the body of an `avcC` box). Each block payload holds the
  NAL units of one frame, each with a length before it [agent 2] [NV].
- **H2 Picture.** The stream is 8-bit 4:2:0 and progressive
  ([ADR-VHD3](../decisions/entries/VHD3-answers-of-the-owner-q694-q717-q718.md)). The frame size does not
  change in a file. The stream signals its colour range.
- **H3 Order.** Each block holds one frame in one `SimpleBlock`. No block is laced. The blocks are in
  position order, as in a JPEG camera file [SFF-733]. The stream has no B-frame [U 3], so the decode
  order is the position order.
- **H4 Key frame.** A key frame is an IDR picture, and only an IDR picture [agent 3]. The `SimpleBlock`
  of a key frame has the keyframe flag. No other block has it. An IDR picture ends each reference to
  an earlier frame, so each group of frames is closed.
- **H5 Key interval.** The first block holds a key frame. For each block at position k, a key frame is
  at a position from k − 14 to k [U 4].
- **H6 All-intra.** A file in which each block holds a key frame is valid. It is case 2 [U 6].
- **H7 Parameter sets.** The parameter sets of `CodecPrivate` apply to each frame of the file. A key
  frame can repeat them. A repeat does not differ from `CodecPrivate` [agent 2].
- **H8 A `missing` row.** A `missing` row with a block holds a coded black frame of the stream. It is a
  frame of the stream as each other frame: a later frame can refer to it [agent 6]. A `missing` row
  after the last block of a short file has no block, as today [SFF-754].
- **H9 The flag `key`.** Bit 5 (32) of `flags` of a row is `key`: the block of the row holds a key
  frame [agent 4]. A reader of an unfinished file thus finds G(k) with no Cues element. The bit has a
  meaning only in the sidecar of an H.264 camera file. In the sidecar of a JPEG camera file it is 0.
- **H10 The sidecar says what the file holds.** The header of the sidecar of an H.264 camera file
  holds `video_codec` with the value `h264`. A sidecar with no `video_codec` is the sidecar of a JPEG
  camera file: the recorder does not write the key, and no take of today changes. The sidecar of a
  compressed camera file also holds `compressed_from`, `encoder` and `encoder_settings` (5.5)
  [agent 5]. A reader thus knows that the file is a lossy copy, and how it was made.
- **H11 Byte fields.** `byte_offset` and `byte_size` of a row give the block payload of the row, as
  today [SFF-757].
- **H12 Rows and blocks.** Row k belongs to block k, as today [SFF-740]. This holds because the stream
  has no B-frame. The rules of an unfinished file and of the repair that cuts [SFF-740, SFF-759,
  SFF-795] thus do not change. The tail repair of SFF-795 is the exception: it appends black JPEG
  placeholders, so a program does not run it on an H.264 camera file. A frame of an unfinished file is usable when its row is usable and each block from G(k) to
  k is complete. In position order this is true for each usable frame.
- **H13 Mixed takes.** Each camera file of a take has its own codec. A take can hold JPEG camera files
  and H.264 camera files [agent 7].
- **H14 The same as today.** The container times [SFF-736], the orientation [SFF-735], the ban on
  timing data in a frame [SFF-737] and the names of the files [SFF-716] do not change.

## 4. The format request to skellyspecs

Status of 2026-12-21: not sent. The format holds none of these changes. skellycam writes no H.264
camera file before the format holds them.

| Change | Format requirement of today | Requested change |
|---|---|---|
| FH-1 | SFF-732: one `V_MJPEG` track | Allow a second form: one `V_MPEG4/ISO/AVC` track by the rules H1, H2 and H7. Each camera file of a take has its own codec (H13). |
| FH-2 | SFF-733: each block holds one JPEG image with the keyframe flag | For H.264: the rules H3, H4, H5 and H6. |
| FH-3 | SFF-734: a capture writer does not capture H.264 and refuses the request | Name two more writers: a compression writer, which encodes the frames of a finished take (section 5), and a capture writer that stores the H.264 frames of a source (section 7). Until the live writer is specified, the refusal can stay for a capture writer. |
| FH-4 | SFF-756: the flag bits 0 to 4; the placeholder is a black JPEG | Add bit 5 `key` (H9). Give the placeholder of an H.264 camera file (H8). `encode_skip` names "the encoder", not "the JPEG encoder", and `filled` names "the frame", not "the JPEG". |
| FH-5 | SFF-757 and section 8: `byte_offset` and `byte_size` are "of the JPEG payload" | Say "of the block payload" (H11). Add the header keys of H10. |
| FH-6 | SFF-740, SFF-754, SFF-759, SFF-795: rows, blocks and the repair | State that they apply to an H.264 camera file (H12). State that a program does not run the tail repair of SFF-795 on an H.264 camera file: that repair appends black JPEG placeholders. |
| FH-7 | "stored JPEG" in the capture info JSON (`stored_px`), the calibration TOML (`size`), the Parquet (SFF-829) and the link check `dimensions` (SFF-872) | Say "stored frame". The values do not change: the compressor keeps the frame size. |
| FH-8 | The reader result (section 23) | Add the codec of each camera file. |
| FH-9 | The version rules [SFF-709, SFF-714] | A reader cannot ignore a codec that it does not know. Thus put the change in the 2.0.0 draft before the release, not in a later minor version [agent 24]. |
| FH-10 | `conformance.md`, the golden folders and the reference reader | New tests, one golden take with H.264 camera files, and a reference reader that reads the frame size of an H.264 stream. |
| FH-11 | SFF-717, SFF-786, SFF-789: no rename of a file in a take folder; a whole-file write goes through `<name>.tmp` in the same folder; the lock covers the whole-file writes, and a reader ignores it | Say how a compression writer replaces a camera pair. This spec replaces each file by one rename from a folder beside the take folder, with no change of a name, and it holds the lock during the swap and the manifest write (5.7). The lock does not keep a reader away from a camera file during the swap: the format decides whether more is necessary. |
| FH-12 | Section 1, the terms: a camera file has "one JPEG video track"; the placeholder is "the black JPEG"; a conversion writer makes files from other files, and "skellycam converts no recording" | Change the terms "camera file" and "placeholder". Name the compression writer as a third kind of writer: it reads only a take of this format, so it converts no old recording. |

Points that the format must decide, and that this spec does not fix:

- The names of the flag and of the header keys of H9 and H10.
- The identity of a compressed take that is beside its source take: this spec keeps `take_uuid` and
  `<rec>` (5.2).
- Which rule covers the manifest write of the compressor in replace mode (SFF-724 is for the capture
  writer, SFF-725 for freemocap).
- Whether a `# repair` line of the source sidecar goes into the sidecar of the compressed file. This
  spec keeps it (5.5).
- Whether an annotated video (section 18.2 of the format) can also be H.264. This spec does not ask
  for it.

## 5. The take compressor (step H1)

### 5.1 What it does

The compressor reads a finished take with JPEG camera files. For each camera, it decodes each JPEG and
encodes it to H.264. It writes one H.264 camera file and its sidecar for each camera. Each row of the
source has a row in the result, with the same times.

### 5.2 The two modes [U 2]

- **`copy`**: the compressor writes a new take folder beside the source take. The source take does not
  change. The new folder is a full copy of the source take folder, in which the camera files and
  their sidecars are the compressed ones. The lock file is not copied. The name of the new folder is
  the name of the source folder with `_h264` after it. `<rec>`, the file names and `take_uuid` are the
  same as in the source [agent 8].
- **`replace`**: the compressed camera files and their sidecars replace the JPEG camera files and their
  sidecars in the take folder. The camera JPEGs are then gone.

The caller gives the mode in each call. The mode has no default [agent 9]: the loss of the camera
JPEGs must be a choice.

### 5.3 The checks before the work

The compressor refuses a take, with a reason, in each of these cases. It then changes no file.

| Reason | Case |
|---|---|
| `not_a_take` | The folder has no manifest of the format, or it is an old recording. |
| `unsupported_version` | A file has a `major` that the compressor does not know [SFF-708]. |
| `unfinished` | The `state` of the manifest is not `finished`. |
| `invalid` | A camera pair fails a pair check of 5.8. A repaired pair [SFF-795] passes. |
| `no_frames` | A camera file has no block [SFF-754] [agent 7]. |
| `already_h264` | A camera file is an H.264 camera file. The compressor does not encode a lossy file again [agent 7]. |
| `locked` | Another compressor works on the take, or another program holds `.processing.lock` for longer than `LOCK_WAIT_S` (5.7) [SFF-789]. |
| `exists` | Mode `copy`: the new folder exists. |
| `no_space` | The free space of the volume is below the size of the source camera files, plus, in mode `copy`, the size of the other files [agent 16]. |

The compressor does not check the audio pair. It accepts each state of it.

### 5.4 The encode

- **Encoder.** `libx264` through PyAV, at the version of `pyproject.toml`. The study lists it in the
  PyAV wheel of each system, as a desk note that it did not measure [S BC]. A hardware encoder is
  later: its quality scale is not the CRF scale [agent 11].
- **Quality levels** [U 5] [agent 12]:

  | Level | CRF | Use |
  |---|---|---|
  | `standard` | 23 | The default. |
  | `high` | 18 | The high level. |

- **Settings.** Preset `medium`. `keyint=15` and `scenecut=0`: a key frame at each position that is a
  multiple of 15, and at no other position. `bframes=0` [U 3]. Pixel format 8-bit 4:2:0. The study
  made its files with these options and `min-keyint=15`, with a key interval of 13 and 15 [S 13.1].
  x264 limits `min-keyint` to half of `keyint` plus 1, and with `scenecut=0` it has no effect, so the
  compressor does not give it [agent 11].
- **Colour.** A camera with 4:2:2 JPEGs is converted to 4:2:0. The colour range of the JPEG stays, and
  the stream signals it. The study kept the full range in this way [S 9.1] [agent 13].
- **Frames.** Output block j is the encode of source block j, for each row with byte fields, in
  position order. The compressor drops no frame and makes no frame twice. A placeholder of the source
  is encoded as each other frame (H8).
- **Pixels.** The compressor does not rotate or scale a frame [SFF-735]. The frame size is the size of
  the source frames.
- **One camera at a time** [agent 11]. One x264 encode used 14 to 20 cores in the study [S BC].
- **Container.** As [R 6.3]: one block in each Cluster, and the times of SFF-736.

### 5.5 The sidecar of a compressed camera file

- **Header.** Each key of the source header keeps its value, with two exceptions: `writer` is the
  writer string of the compressor, and `format_version` is the version that the compressor implements.
  The new keys come after the keys of the source, in the order of this table [agent 5]:

  | Key | Value |
  |---|---|
  | `video_codec` | `h264` |
  | `compressed_from` | `mjpeg` |
  | `encoder` | The encoder name and its version, for example `libx264 <version>` |
  | `encoder_settings` | The CRF, the preset, the key interval and the number of B-frames, for example `crf=23 preset=medium keyint=15 bframes=0` |

- **Rows.** `frame`, `source_frame_number`, `arrival_ns` and `sample_ns` are the values of the source
  row. The bits 0 to 4 of `flags` are the bits of the source row. Bit 5 is `key` (H9). `byte_offset`
  and `byte_size` give the new block. A row with no block in the source has no block in the result.
  `crc32` is the row CRC of the new row [SFF-744].
- **Footer.** The `# fit` and `# fit_segment` lines are the lines of the source: they depend only on
  the times. A `# repair` line of the source stays as it is, so a repaired pair stays `repaired`
  [SFF-795]. Its `cut_bytes` and `media_cut_bytes` are then the bytes that the repair cut from the
  source files. The counts of the `# end` line are computed again [SFF-758]. They are equal to the
  counts of the source [agent 5].

### 5.6 The other files

- Mode `copy`: each other file of the new folder is a byte-equal copy of the file of the source
  (5.2).
- Mode `replace`: the compressor reads the manifest, sets `writer` to its own writer string, and
  writes the manifest whole [SFF-786] while it holds the lock [SFF-789]. It keeps each other member.
  It changes no path: the names of the camera files do not change [SFF-716]. It changes no other
  file [agent 14].
- The audio pair, the capture info JSON, the calibration, the tracking data and the annotated videos
  do not change in either mode.

### 5.7 A safe write [agent 14]

The compressor must never leave a take in which a camera has no usable file.

- **Work folder.** The compressor writes each new file into a work folder. The work folder is beside
  the take folder, on the same volume, with the name of the take folder and `.compress-<8 hex>` after
  it. No new file is in the take folder before the swap [SFF-716, SFF-719].
- **Compress lock.** The work folder holds the file `compress.lock`. The compressor holds the file
  lock of the operating system on it from the start to the end of the run, in the form of SFF-789
  (`take_lock` of `skellycam/core/take_recorder/folder_files.py`). It stops a second compressor and
  a recovery while a run is live.
- **The lock of the take.** The compressor holds `.processing.lock` of the take [SFF-789] only for
  these steps: the read of the manifest at the start; in mode `copy`, the copy of the other files; in
  mode `replace`, the swap and the manifest write. It does not hold it during the encode: that lock
  covers only the whole-file writes, and a long hold stops the whole-file writes of freemocap. When
  another program holds it, the compressor waits at most `LOCK_WAIT_S` (30 s, a constant of the
  module). Then, at the start, it refuses with `locked`. At the swap, it fails with the stage `swap`,
  and the take is not changed. The compressor never deletes `.processing.lock`: the lock is the file
  lock, not the file [SFF-789].
- **State file.** The work folder holds `compress_state.json`, with the mode, the `take_uuid` and the
  phase. The compressor writes it whole, as SFF-786 gives, before each phase starts.

  | Phase | The take folder | The recovery |
  |---|---|---|
  | `encoding` | Not changed | Deletes the work folder. `action` is `deleted`. |
  | `swapping` | Mode `replace` only. Each new file is complete and verified. It is in the work folder or in the take folder. | Completes the swap and the manifest write, then deletes the work folder. `action` is `completed`. |
  | `done` | Each camera has the new files. The manifest is written. | Deletes the work folder. `action` is `deleted`. |
  | no state file that parses | Not known | Deletes a work folder that holds no file other than `compress.lock`: `action` is `deleted`. Else it changes nothing: `action` is `none`. `phase` is `unknown` in both cases. |

- **The source check.** At the start, the compressor records the size and the modification time of
  each source camera file and sidecar. Before the swap, and before the commit of mode `copy`, it
  compares them, while it holds the lock of the take. A difference fails the run with the stage
  `swap`, and the compressor changes no file of the take.
- **The swap** (mode `replace`). The compressor writes the phase `swapping`. Then, for each camera, it
  replaces the camera file, then the sidecar. Each replace is one rename on one volume, from the work
  folder onto the old file. The old file is then gone. After the last camera it writes the manifest
  (5.6), writes the phase `done`, and deletes the work folder.
- **A crash or a failure in the phase `swapping` goes forward, not back.** Each new file passed the
  verify step before the phase started, so the recovery completes the swap. When a rename fails, for
  example because another program has the file open on Windows, the compressor raises
  `CompressFailed` with the stage `swap`. The work folder and the phase stay, and the recovery
  completes the swap later.
- **The end of mode `copy`.** The compressor builds the new folder as `take/` in the work folder.
  After the verify step and the source check, it renames `take/` to the final name. That one rename
  is the commit. Then it deletes the work folder.
- **Recovery.** `recover_compress` looks at each folder beside the take folder whose name ends in
  `.compress-<8 hex>`. It uses the folder whose state file holds the `take_uuid` of the take, so a
  rename of the take folder [SFF-717] does not hide it. With no state file that parses, it uses the
  folder whose name starts with the name of the take folder. When it cannot take the compress lock,
  a run is live, and it raises `CompressRefused` with `locked`. `compress_take` runs the recovery
  first, then makes the checks of 5.3. After a completed swap, those checks refuse with
  `already_h264`. A player does not run the recovery. A player changes no file of a take folder.
- **Cancel.** A cancel before the phase `swapping` stops the encoder and deletes the work folder. The
  take folder is not changed. The phase `swapping` has no cancel: the run goes to its end.

### 5.8 The verify step

The product has no Python reader of the format: the reader of skellycam is the player. The compressor
thus makes its checks itself [agent 15].

**The pair checks.** The compressor makes them on each source camera pair (5.3) and on each new pair:

- the sidecar has a header, rows with a correct `crc32` [SFF-744], and an `# end` line as its last
  line [SFF-758];
- the number of blocks is the number of rows with byte fields [SFF-759];
- a walk of the blocks finds the payload of each row at `byte_offset`, with the length `byte_size`
  [SFF-739].

**The verify step.** Before the swap, and before the commit of mode `copy`, the compressor checks each
new pair. One failure stops the run with `CompressFailed` and the stage `verify`, and the source take
is not changed.

1. The pair passes the pair checks.
2. The CodecID is `V_MPEG4/ISO/AVC`, and `video_codec` is `h264`.
3. The columns `frame`, `source_frame_number`, `arrival_ns`, `sample_ns` and the bits 0 to 4 of `flags`
   are equal to the source, row by row.
4. A decode of the whole camera file gives one frame for each block. No frame is a B-frame.
5. The key rows obey the rules H4 and H5.

### 5.9 The interface [agent 10]

The module is `skellycam/core/take_compressor/`. Its tests are in `skellycam/tests/take_compressor/`.

```python
def compress_take(
    take_folder: Path,
    *,
    mode: Literal["copy", "replace"],
    quality: Literal["standard", "high"] = "standard",
    progress: Callable[[CompressProgress], None] | None = None,
    cancel: threading.Event | None = None,
) -> CompressResult: ...

def recover_compress(take_folder: Path) -> RecoverResult: ...
```

- `CompressRefused(reason)`: a check of 5.3 failed. `reason` is a value of the table of 5.3.
  `recover_compress` raises it with `locked` when a run is live (5.7).
- `CompressFailed(stage, camera_label, detail)`: `stage` is `decode`, `encode`, `verify`, `swap` or
  `manifest`. `camera_label` is None when the failure belongs to no camera.
- `CompressCancelled`: the cancel event was set.
- `CompressProgress`: `camera_label`, `frames_done`, `frames_total`. `frames_done` never goes down.
- `CompressResult`: `mode`, `quality`, `take_folder` (the folder of the compressed take), and for each
  camera `camera_label`, `frames`, `key_frames`, `source_bytes`, `output_bytes` and `seconds`.
- `RecoverResult`: `found` (a work folder existed), `phase` (a phase of 5.7, `unknown`, or None with
  no work folder) and `action` (`none`, `deleted`, `completed`).

Test seams. The compressor calls two functions of the module, and a test can replace them:

- `_checkpoint(name)` does nothing in the product. The compressor calls it with these names, in this
  order: `camera_encoded` after the encode of each camera; `verified` after the verify step;
  `swapping` after the write of that phase; `file_swapped` after each rename of the swap;
  `manifest_written`; `done` after the write of that phase. A test makes it raise, or end the
  process, at a call that it chooses.
- `_open_encoder(...)` makes the encoder of one camera. Its result has the methods `encode(frame)`,
  which returns the packets of the frame, and `close()`, which returns the last packets. A test wraps
  it to count the open encoders or to drop a packet.

The module imports no other app (`AGENTS.md` section 4).

### 5.10 Time of the encode

Revision 1 sets no target. The benchmark T-H264-29 records the time. The study measured x264 with a
key interval of 250: 4.0 to 9.9 s of wall time for each minute of video, on 14 to 20 cores [S BC]. The
time with a key interval of 15 and no B-frame is [NV].

## 6. The player route for an H.264 camera file (step H2)

The rules of 6a apply, unless this section gives a different rule. The WebCodecs route [L 3.3], its
fallback [L 3.4] and the locked rule [L 6.5] apply, with the differences below.

### 6.1 Route by codec

The reader reads the CodecID of the video track from the head of the camera file (6a 6.9).

| CodecID | Route |
|---|---|
| `V_MJPEG` | The JPEG path of 6a. No change. |
| `V_MPEG4/ISO/AVC` | This section. |
| each other value | Refused. The tile shows "camera file not playable: codec <CodecID> is not supported", as the mark of [L 3.1]. The other cameras play [agent 17]. |

The route is chosen for each camera. A take with both codecs plays (H13). This closes, for H.264, the
open case "a camera file whose track is not `V_MJPEG`" of 6a 14.2.

### 6.2 The sample list [agent 17]

The rows give the sample list. No MP4 reader and no frame table are needed.

- Sample k is the block payload of row k (`byte_offset`, `byte_size`). A row with no block gives no
  sample.
- The chunk `type` is `key` for a key row, else `delta`.
- The chunk `timestamp` is k. Each value is thus unique, and the fallback condition F5 [L 3.4] cannot
  occur.
- The decode order is the position order (H3).
- The sample of a `missing` row with a block is decoded, because a later frame can refer to it (H8).
  The player never shows it (6a 7.3).

### 6.3 The decoder configuration

- `codec` is `avc1.PPCCLL`, from the profile, the profile compatibility and the level bytes of
  `CodecPrivate`. `description` is the bytes of `CodecPrivate`. `codedWidth` and `codedHeight` are
  `PixelWidth` and `PixelHeight` of the track.
- `hardwareAcceleration` is `no-preference`, and `optimizeForLatency` is true [L 3.3].
- The player does not check the key interval. It finds G(k) from the flags, so a file with a longer
  interval plays, more slowly [agent 17].
- The route sends no chunk before a `key` chunk after a configure or a reset: a first `delta` chunk
  makes `decode()` throw, which is the fallback condition F2 [L 3.4]. When the first row with byte
  fields is not a key row, the route thus sends no chunk of the rows before the first key row, and
  each such frame k has the mark "damaged at frame k" (6.6).

### 6.4 Read, seek and step

- **Read.** For frame k, the reader reads one range to the end of the payload of row k. The range
  starts at the end of the payload of the row with byte fields before G(k), or at the first Cluster
  when G(k) is the first row with byte fields, as 6a 6.10. When the reader holds later blocks, the
  range starts at the end of the last block that it holds. It checks each block header of the range
  as 6a 6.10. A seek thus reads at most 15 blocks of a file that obeys rule H5 [agent 17].
- **Seek.** The route sends the chunks from G(k) to k after a reset, or from the next decode position
  in a continue [L 3.3]. It shows only the output whose `timestamp` is k.
- **Step.** A forward step uses a kept frame or continues. A backward step resets and decodes from
  G(k − 1) [L 3.3].
- **Play.** As [L 3.3], with the prefetch of 6a 9.1 and the locked rule [L 6.5].

### 6.5 The fallback

The conditions F1, F2, F3, F4 and F6 switch one tile to the WASM `h264` decoder [L 3.4]. The tile
worker of [L 7.1] opens an MP4 file with the demuxer of FFmpeg. For an MKV camera file, the page
gives the worker the same sample bytes that the WebCodecs route reads, and the worker runs only the
decoder [agent 18]. The decoder build of [L 9.2] thus needs no Matroska demuxer. This part of the
worker is not designed in [L 7.1] [NV]. The component test of the fallback route waits for that
design (12.1).

### 6.6 Damage [agent 19]

The table of [L 8.2] applies as it is, with the position k as the frame. A decoder fault on the
WebCodecs route is a fallback condition [L 3.4], and the table applies after the switch. This spec
adds one case: a frame k before the first key row of a file has the mark "damaged at frame k", and no
route decodes it (6.3). An unfinished camera file shows its usable frames (H12, 6a 6.11).

### 6.7 Measured, and targets

Measured in the study: six tiles, a key interval of 15, no B-frame, CRF 23, H.264 in MP4, GPU decoder,
30 fps, shared machine, two runs [S 13.2] [S RT]:

| Size | Seek p50 / p95 ms | Backward step p50 / p95 ms | Refreshes behind the clock in play |
|---|---|---|---|
| 720p | 81 to 90 / 137 to 145 | 100 to 118 / 161 to 165 | 0 % |
| 1080p | 147 to 156 / 225 to 236 | 167 to 175 / 251 to 269 | 0 % |

Each seek and step of those runs showed the exact frame, on the GPU decoder, on the software decoder
of WebCodecs and on the WASM decoder [S 13.2].

The WebCodecs rows of the study used its seek mode `flush`: each seek and each forward step decodes
again from the key frame. The route of this spec continues the decoder for a forward step [L 3.3]. The
study did not run that mode on these files [S 13].

Targets [agent 20]. The benchmark T-H264-41 verifies them on the Windows test machine, with a GPU
decoder, six tiles, at 30 fps and CRF 23. A benchmark that misses its target goes to the user.

| Size | Seek p50 / p95 | Backward step p50 |
|---|---|---|
| 720p | ≤ 150 ms / ≤ 250 ms | ≤ 200 ms |
| 1080p | ≤ 250 ms / ≤ 400 ms | ≤ 300 ms |

- Play: no refresh on which two tiles show different frames, and less than 1 % of the refreshes behind
  the clock.
- No target, results recorded for the user: 60 fps, the level `high`, the software decoder, the WASM
  fallback and a forward step.
- The level `high` at 1080p with six cameras needs a GPU decoder: with the software decoder of
  WebCodecs, play was behind the clock on 99 to 100 % of the refreshes, and the six files need 84 to
  101 Mbit/s [S 13.2]. The condition F6 then switches each late tile [L 3.4].

## 7. A live H.264 source (cases 2 and 3): constraints, not a design

- **Case 2 is the live H.264 format** [U 6]. A source sends all-intra H.264, and a capture writer
  stores its frames, as it stores the JPEG bytes of a camera today [SFF-734]. The file obeys section 3
  with a key interval of 1.
- **Case 3 is for a link that cannot carry all-intra** [U 6]. The file obeys section 3: P-frames only,
  and a key frame at least every 15 frames [U 3, U 4].
- **The recorder refuses H.264 capture today** ([R 1.3], T-REC-02, SFF-734). That does not change
  before a spec designs the live writer.
- A design of the live writer must give at least: how the source marks a key frame; how the writer
  checks the rules H4 and H5 for each frame; what the writer stores for a lost frame of an
  inter-frame stream, and how it asks the source for a key frame; the placeholder of a `missing` row;
  the value of `capture_format`; and whether the writer changes the framing of the NAL units.
- The source sets the quality of a live stream. This spec sets none [agent 23].

## 8. Certify: proposed checks

These checks are not in `specs/certify.md` and not in `specs/certify-checks.yaml`. No script can use
their names before they are there
([ADR-K3BX](../decisions/entries/K3BX-certify-check-names-must-be-in-the-certify-spec.md)). They go in
with the build of each step [agent 21].

| Name | What it proves | With step |
|---|---|---|
| `h264-take-decode` | The page decodes a bundled H.264 take frame by frame, on this system. It reports the route, the output format and the late share, as `player-legacy-decode` of [L 10.5]. | H2 |
| `h264-compress` | The installed PyAV has `libx264`, and it encodes 30 frames by the settings of 5.4. It reports the time for each frame. | H1 |

Linux, macOS and a machine with no GPU decoder are tested only through these checks (`AGENTS.md`
section 4).

## 9. Tests

### 9.1 Kinds and media

- **unit**: `pytest`, in `skellycam/tests/take_compressor/`. No marker.
- **process**: `pytest`, with a child process that the test kills.
- **ui-unit**: the Node test runner, in a folder `tests/unit/` of `skellycam-ui`. The decoder is a
  test double.
- **component**: Electron with Playwright, in a folder `tests/browser/` of `skellycam-ui`.
- **benchmark**: by hand on the Windows test machine. Not in CI.

Media. No test uses a camera or a tracked recording. "Own" means a take that the test writes: JPEG
camera files of synthetic frames, 320x240, in which each frame shows its position as 8 bars (as
`write_numbered_bframes` of `skellycam/tests/playback/browser_stream_server.py`), with noise. "Own
H.264" means the result of `compress_take` on such a take. "None" means bytes that the test builds
with no codec data.

A **valid compressed take** is a take in which the `state` of the manifest is `finished`, the file
names are the names of the source take, and each camera pair passes the checks of the verify step
(5.8) that need no source file. The tests make these checks with their own code: the helpers
`ebml.py` and `sidecar_check.py` of `skellycam/tests/take_recorder/` import no product code.
`sidecar_check.py` needs the header keys of 5.5 and the flag `key`.

Each unit, process, ui-unit and component test runs on Windows, Linux and macOS.

### 9.2 The compressor (step H1)

| ID | Kind | Media | Input | Pass |
|---|---|---|---|---|
| T-H264-01 | unit | Own | `compress_take`, mode `copy`, 2 cameras, 45 frames. | Each new camera file has one video track with CodecID `V_MPEG4/ISO/AVC`, a `CodecPrivate` that parses as an AVC decoder configuration record, 45 `SimpleBlock`s, one in each Cluster, and no laced block (H1, H3, 5.4). |
| T-H264-02 | unit | Own | The result of T-H264-01. | The blocks 0, 15 and 30 have the keyframe flag and hold an IDR picture. No other block has the flag or holds an IDR picture. The rows 0, 15 and 30 have the flag `key`, and no other row has it. Each parameter set in a block is byte-equal to a parameter set of `CodecPrivate` (H4, H5, H7, H9). |
| T-H264-03 | unit | Own | A PyAV decode of each new camera file. | Each frame is an I-frame or a P-frame. The frames come out in block order (H3) [U 3]. |
| T-H264-04 | unit | Own | A source with 4:2:2 JPEGs, and a source with 4:2:0 JPEGs. | Each result is 8-bit 4:2:0. The profile is not a 4:2:2 profile. The colour range is the range of the source (H2). |
| T-H264-05 | unit | Own | A decode of each new camera file. | Frame k shows the number k, for each k. The frame count is the block count of the source. |
| T-H264-06 | unit | Own | The sidecars of the source and of the result. | `frame`, `source_frame_number`, `arrival_ns`, `sample_ns` and the bits 0 to 4 of `flags` are equal in each row. Each `crc32` is correct. The `# fit` lines are equal. The counts of the `# end` line are equal (5.5). |
| T-H264-07 | unit | Own | A walk of the blocks of each new camera file. | `byte_offset` and `byte_size` of each row give the payload of its block (H11). |
| T-H264-08 | unit | Own | The header of each new sidecar. | The take keys are equal to the source. `writer` is the writer string of the compressor. `video_codec` is `h264`, `compressed_from` is `mjpeg`, `encoder` names `libx264`, and `encoder_settings` holds `keyint=15` and `bframes=0`. The four new keys are the last keys, in the order of the table of 5.5. |
| T-H264-09 | unit | Own | One source, the levels `standard` and `high`. | `encoder_settings` holds `crf=23` and `crf=18`. The camera files of `high` are larger [U 5]. |
| T-H264-10 | unit | Own | The nominal rates 30/1, 30000/1001 and 60/1. | The container times and `DefaultDuration` obey SFF-736. The key rows are the multiples of 15 at each rate. |
| T-H264-11 | unit | Own | A source in which the rows 20 to 22 are `missing` with a placeholder. | The result has a block for each row. The flags `missing` stay. The mean luma of each of the decoded frames 20 to 22 is at most 24 of 255. Frame 23 shows 23 (H8). |
| T-H264-12 | unit | Own | A source in which one camera file ends after 30 blocks, and its rows 30 to 44 are `missing` with no block. | That camera has 30 blocks in the result, and its rows 30 to 44 have empty byte fields. The pair checks of 5.8 pass for the source and for the result, each with 30 rows with byte fields. |
| T-H264-13 | unit | Own | Mode `copy`. | Each file of the source take is byte-equal after the run. The new folder has the name of the source with `_h264`. Each other file in it is byte-equal to the source. It holds no lock file. It is a valid compressed take (9.1). No work folder stays (5.2, 5.7). |
| T-H264-14 | unit | Own | Mode `replace`. | The take folder holds the same file names. Each camera file is an H.264 camera file. Each other file is byte-equal, except the manifest. The manifest has the `writer` of the compressor and the same paths. The take is a valid compressed take (9.1). No work folder stays (5.2, 5.6, 5.7). |
| T-H264-15 | unit | Own, None | Each case of the table of 5.3, with a fake of the free space for `no_space`, and with `LOCK_WAIT_S` set to 0.2 for `locked`. | Each raises `CompressRefused` with the reason of the table. No file changes and no work folder stays. |
| T-H264-16 | unit | None | A call with no `mode`. | It raises `TypeError` (5.2). |
| T-H264-17 | unit | Own | Mode `replace`, with a wrap of `_open_encoder` that drops one packet (5.9). | `CompressFailed` with the stage `verify`. Each file of the take is byte-equal to the source. No work folder stays (5.8). |
| T-H264-18 | unit | Own | Mode `replace`, 2 cameras. `_checkpoint` raises at one of these calls: the first `camera_encoded`; `verified`; `swapping`; the first, the second and the last `file_swapped`; `manifest_written`; `done`. Then `recover_compress`. One case for each call. | Before `swapping`: each file of the take is byte-equal to the source, and `action` is `deleted`. From `swapping` on: the take is a valid compressed take (9.1), and `action` is `completed`, or `deleted` after `done`. No work folder stays (5.7). |
| T-H264-19 | process | Own | A child runs `compress_take` in mode `replace`. It ends its own process with `os._exit` in `_checkpoint`, at 5 different calls, of which 3 are `file_swapped` calls. Then `recover_compress` in the test process. | Each time, the take is byte-equal to the source take, or it is a valid compressed take. No camera has a camera file of one codec and a sidecar of the other. |
| T-H264-20 | unit | Own | The cancel event is set during the encode of the second camera, in each mode. Then a run in mode `replace` in which `_checkpoint` sets it at the first `file_swapped`. | The first runs: `CompressCancelled`. Each file of the source take is byte-equal. No work folder and no new folder stay. The last run ends with no exception, and the take is a valid compressed take (5.7). |
| T-H264-21 | process | Own | Mode `replace`. A child process tries to take the file lock of `.processing.lock` [SFF-789] at the checkpoints `camera_encoded` and `file_swapped`, and after a run that ends, a run that fails and a run that is cancelled. | It gets the lock at `camera_encoded` and after each run. It does not get it at `file_swapped`. The file `.processing.lock` exists after each run (5.7). |
| T-H264-22 | unit | Own | A progress callback. | For each camera, `frames_done` never goes down, and it ends at `frames_total` (5.9). |
| T-H264-23 | unit | Own | A wrap of `_open_encoder` that counts the open encoders (5.9). | The count is never above 1 (5.4). |
| T-H264-24 | unit | Own | The `CompressResult` of a run. | `frames`, `key_frames`, `source_bytes` and `output_bytes` of each camera are the values of the files (5.9). |
| T-H264-25 | unit | Own | A take with an audio pair, in each mode. | The audio file and its sidecar are byte-equal to the source (5.6). |
| T-H264-26 | unit | Own H.264 | `compress_take` on a compressed take, and on a take with one JPEG camera file and one H.264 camera file. | `CompressRefused` with `already_h264`. No file changes (5.3). |
| T-H264-27 | unit | Own | A source with `display_rotation` 90. | `display_rotation` is 90 in the result. The frame size of the result is the frame size of the source (5.4). |
| T-H264-28 | unit | Own | Mode `copy`, then the source take is deleted. | The new folder is a valid compressed take (9.1): it needs no file of the source. |
| T-H264-29 | benchmark | by hand | Takes of 60 s at 720p and 1080p, 30 and 60 fps, the levels `standard` and `high`. | Record only: the seconds for each minute of video, the cores and the size (5.10). |
| T-H264-42 | unit | Own | `recover_compress` on a take with no work folder. | `found` is false, `phase` is None and `action` is `none`. No file changes (5.9). |
| T-H264-43 | unit | Own | A source in which the sidecar of one camera has a `# repair` line [SFF-795]. Each mode. | The run ends. The new sidecar holds the same `# repair` line, before its `# end` line (5.5). |
| T-H264-44 | unit | Own | `_checkpoint` appends one byte to a source sidecar at `verified`, in each mode. | `CompressFailed` with the stage `swap`. Each other file of the take is byte-equal to the source. No new folder and no work folder stay (5.7). |
| T-H264-45 | process | Own | A child runs `compress_take` and waits in `_checkpoint` at `camera_encoded`. The test calls `compress_take` and `recover_compress` on the same take. | Each call raises `CompressRefused` with `locked`. The work folder of the child stays, and the child then ends its run (5.7). |
| T-H264-46 | unit | Own | Mode `replace`. `_checkpoint` raises at the first `file_swapped`. The test renames the take folder, and calls `recover_compress` with the new path. Also: a work folder whose state file does not parse and that holds a camera file. | The first case: `action` is `completed`, and the take is a valid compressed take. The second case: `phase` is `unknown`, `action` is `none`, and no file changes (5.7). |

The recorder tests do not change: T-REC-02 still refuses H.264 capture (section 7).

### 9.3 The player route (step H2)

| ID | Kind | Media | Input | Pass |
|---|---|---|---|---|
| T-H264-30 | ui-unit | None | Camera file heads with the CodecID `V_MJPEG`, `V_MPEG4/ISO/AVC` and `V_VP9`. | The JPEG path, the H.264 route, and the refusal text of 6.1 with the CodecID. |
| T-H264-31 | ui-unit | None | Rows with the key rows 0, 15 and 30, one row with no block, and one `missing` row with a block. | The chunk types are `key` for the key rows and `delta` for the others. The `timestamp` of chunk k is k. The row with no block gives no chunk. The `missing` row gives a chunk, and its frame is never shown (6.2). |
| T-H264-32 | ui-unit | None | A seek to each k from 0 to 44 after a reset, with a fake decoder. | The route sends the chunks from G(k) to k, at most 15, and the first is a `key` chunk. It shows only the output with the `timestamp` k (6.4). |
| T-H264-33 | ui-unit | None | A seek, a flush, then a forward step. | The first chunk after the flush is a `key` chunk [L 3.3]. |
| T-H264-34 | ui-unit | None | A `CodecPrivate` of a High profile stream of level 4.0, with a track of 1920x1080. | `codec` is `avc1.640028`. `description` is the bytes of `CodecPrivate`. The coded size is 1920x1080. `hardwareAcceleration` is `no-preference` (6.3). |
| T-H264-35 | ui-unit | None | A fake decoder that gives each of the conditions F1, F2, F3, F4 and F6. | The tile switches to the worker, and the worker gets the sample bytes from G(k) (6.5). No input gives F5. |
| T-H264-36 | ui-unit | None | On the WASM route, a fake decoder reports an error on frame 20. Then: two fatal faults at frame 20. | The first case: the tile keeps its last image with the mark "damaged at frame 20", and frame 21 shows. The second case: the frames 20 to 29 have the mark "damaged at frame 20", and the decode starts again at frame 30 ([L 8.2], 6.6). |
| T-H264-37 | ui-unit | None | A take with one JPEG camera file and one H.264 camera file. | Each camera uses its own route. Both tiles show the same frame number at each step [L 6.5]. |
| T-H264-38 | ui-unit | None | A file whose first row with byte fields is not a key row, and a file with key rows 0 and 40. | The route sends no chunk of a row before the first key row, and each such frame k has the mark "damaged at frame k". The tile does not switch to the fallback. The second file shows each frame (6.3, 6.6). |
| T-H264-39 | component | Own H.264 | Six tiles: 30 random seeks, the first and the last frame, each key row with the row before and after it, and 24 forward and 24 backward steps across a key row. On the WebCodecs route. | Each tile shows the bars of the requested frame, each time. |
| T-H264-40 | component | Own H.264 | 10 s of play of six tiles, and of a mixed take. | No refresh on which two tiles show different frames. The frame number of a tile never goes down. |
| T-H264-41 | benchmark | by hand | Compressed takes of real cameras at 720p and 1080p, 30 and 60 fps, both levels. | The targets of 6.7 at 30 fps and `standard`. The other results are recorded. |

### 9.4 Rules to tests

| Rule | Tests |
|---|---|
| [U 2] replace or keep | T-H264-13, 14, 16, 28 |
| [U 3] no B-frames | T-H264-03 |
| [U 4] key interval | T-H264-02, 10, 32 |
| [U 5] quality levels | T-H264-09 |
| H1 to H5, H7, H9, H11 | T-H264-01 to 07 |
| H8, H12 | T-H264-11, 12, 31 |
| H13 | T-H264-37, 40 |
| No take with a camera that has no usable file (5.7) | T-H264-17 to 21, 42, 44 to 46 |
| A repaired source (5.5) | T-H264-43 |
| The exact frame on each seek and step (6.4) | T-H264-32, 39 |

## 10. Measurements

| Fact | Used by | State |
|---|---|---|
| Seek, step and play with a key interval of 13 and 15, with and without B-frames, in MP4, 30 fps | 6.7 | Measured [S 13.2]. Shared machine. |
| H.264 in MKV through the Matroska reader and WebCodecs | Section 6 | [NV]. [L 19] says the same. |
| The same at 60 fps | 6.7 | [NV] |
| The size at CRF 23 and 18 from camera JPEGs, with a key interval of 15 and no B-frame | A size estimate for the person who compresses; the link budget | [NV]. The study encoded an H.264 source [S 13.3]. From that source: 2.2 and 6.2 Mbit/s for each file at 720p, 5.4 and 16.6 Mbit/s at 1080p [S 13.2]. |
| The time of the encode | 5.10 | [NV] for these settings |
| The picture at CRF 23 and 18 | The quality levels | Nobody looked at the frames [S BC]. |

One run on new takes of real cameras gives each [NV] row above: encode camera JPEG takes by 5.4 at
both levels, at 30 and 60 fps, measure the time and the size, and run the seek and play script of the
study through an MKV reader. The MP4 reader of the study harness refuses MKV [S 4], so it needs an MKV
reader first. The run also gives frames of both levels for the user to compare.

## 11. Edits in other specs

This revision makes three pointer edits:

- [`player.md`](player.md) 1.3: a row for step H2.
- [`player-legacy.md`](player-legacy.md) 19: the last item names this spec.
- [`recorder.md`](recorder.md) 1.3: the item "H.264 capture" names section 7.

At the build of step H2, 6a 6.9, 6a 6.10 and 6a 8.1 get the route of section 6, and 6a 14.2 loses the
open case of 6.1.

## 12. Not built, not verified, weak points

### 12.1 Not built

- Each part of this spec.
- The HTTP route and the dialog of the compressor (1.4).
- A hardware encoder in the compressor (5.4).
- The live H.264 writer (section 7).
- The certify checks (section 8).
- The format request is not sent (section 4).
- The component test of the fallback route with real frames: it needs the worker of 6.5.

### 12.2 Not verified

- The Matroska form of H1: the CodecID, the content of `CodecPrivate` and the framing of the NAL
  units. They are written from the memory of the agent. No source was read.
- That PyAV 19.0.2 writes H.264 into MKV in the form of H1, with one block in each Cluster.
- That `VideoDecoder` accepts `CodecPrivate` as `description` and the block payloads as chunks.
- The option string of 5.4 in PyAV: the study gave these options to the FFmpeg CLI [S 13.1].
- The scaler that converts 4:2:2 to 4:2:0, and that the range flag stays in PyAV.
- Each [NV] row of section 10.
- Each system other than Windows, and a machine with no GPU decoder.
- The worker with samples from the page (6.5).
- That a rename of a file and of a folder is atomic on each file system that a take can be on, and
  that a state file is on the disk after its write.
- That x264 with `keyint=15` and `scenecut=0` puts an IDR picture at each multiple of 15, and at no
  other position.

### 12.3 Weak points

- **A compress is lossy, and mode `replace` cannot be undone.** After it, tracking data of the take
  that was made from the JPEGs no longer matches the stored pixels exactly. The effect on tracking is
  not measured.
- **The crash safety of mode `replace` rests on the work folder.** After a crash in the phase
  `swapping`, the take is a mixed take until a recovery runs, and one camera can have a camera file
  of one codec and a sidecar of the other. Nothing runs the recovery by itself: `compress_take` and
  `recover_compress` run it, and the later HTTP route must offer it. When a person deletes the work
  folder in that state, the new sidecar of that one camera is lost with its times.
- **A reader is not kept away during the swap.** A reader ignores the lock [SFF-789]. On Windows, a
  program that has a camera file open can make the rename fail. The run then fails with the stage
  `swap`, and the take stays mixed until a recovery completes it. On Linux and macOS such a program
  goes on reading the old file.
- **The recovery finds a work folder only beside the take folder.** When a person moves the take
  folder to another folder after a crash, the recovery does not find the work folder.
- **Two folders with one `take_uuid`.** After mode `copy`, the source take and the new take have the
  same `take_uuid` and `<rec>`. A program that keeps an index by `take_uuid` sees two takes with one
  identity.
- **A take with a camera file that has no block is refused** (`no_frames`). It cannot be compressed.
- **The free-space rule is an upper bound**, not an estimate. It can refuse a run that would fit.
- **The targets of 6.7 come from H.264 in MP4 on a shared machine.**
- **The key interval counts frames, not time.** At 60 fps a key interval of 15 is 0.25 s, so a file
  has two times as many key frames for each second as at 30 fps. The effect on the size is not
  measured.

## 13. Choices of the agent

[ADR-23XP](../decisions/entries/23XP-choices-of-the-h264-camera-files-spec.md) (proposed) holds each
item with its reason.

1. One spec for the file rule, the compressor and the player route; the name of this file; the test
   prefix `T-H264`.
2. The Matroska form of H1 and the parameter set rule H7.
3. A key frame is an IDR picture only (H4).
4. The flag `key` is bit 5 of `flags` (H9).
5. The header keys `video_codec`, `compressed_from`, `encoder` and `encoder_settings`, and the footer
   lines that stay (H10, 5.5).
6. A `missing` row with a block holds a coded black frame (H8).
7. A take can hold both codecs (H13). The compressor refuses a take that holds an H.264 camera file
   or a camera file with no block (5.3).
8. "Beside" is a full copy of the take folder, with `_h264` after its name, and the same `<rec>` and
   `take_uuid` (5.2).
9. The mode has no default (5.2).
10. The module, the function names, the exceptions, the result and the test seams (5.9).
11. The encoder is `libx264` only, with the preset `medium`, a fixed key interval of 15 and one camera
    at a time (5.4).
12. The level names `standard` and `high` (5.4).
13. The colour range stays; 4:2:2 becomes 4:2:0 (5.4).
14. The work folder, the two locks, the state file, the phases, the source check, the manifest write
    and the recovery that completes a swap (5.6, 5.7).
15. The pair checks and the verify step, in the product (5.8).
16. The free-space rule (5.3).
17. The sample list from the rows, the `timestamp` k, no check of the key interval in the player, the
    refusal text and the read rule (6.1 to 6.4).
18. The fallback worker gets the samples from the page (6.5).
19. The damage rules are the rules of [L 8.2], with one more case for a frame before the first key
    row (6.6).
20. The targets of 6.7.
21. The names of the certify checks (section 8).
22. The HTTP route and the dialog are later. A suggestion for the dialog, not a rule: it preselects
    the level `high` when the mode is `replace`, because the result is then the only copy.
23. Section 7 gives constraints only. The source sets the quality of a live stream.
24. The format change goes into the 2.0.0 draft (FH-9).

## 14. Open questions for the user

None blocks the tests. The user accepts or rejects the items of section 13 with the review of this
spec. Four points change what a person sees or can lose, so they need the word of the user before the
build of the part that they name:

1. Case 3 and the key interval. The user said "yes every 15 frames max" to a question that named no
   case. This spec applies rule H5 to each H.264 camera file. A file of case 3 with a longer key
   interval is thus not a file that skellycam writes. The player plays such a file, more slowly (6.3).
2. Item 8 of section 13: the content and the name of the folder of mode `copy`.
3. Item 14 of section 13: a crash in the swap of mode `replace` goes forward to the compressed take,
   not back to the JPEG take.
4. Item 22 of section 13: the route and the dialog.

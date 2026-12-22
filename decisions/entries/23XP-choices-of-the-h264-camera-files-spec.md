# 23XP — Choices of the H.264 camera files spec

**Status:** proposed, 2026-12-21 (agent).

## Decision

The choices of the agent in revision 1 of `specs/h264-camera-files.md`. The numbers are the marks
[agent n] of that spec. The user decided none of them. Entry 9DM8 holds the decisions of the user.

1. One spec holds the file rule, the compressor and the player route. Test prefix `T-H264`.
2. H1, H7: CodecID `V_MPEG4/ISO/AVC`, the decoder configuration record in `CodecPrivate`, NAL units
   with a length. A repeat of the parameter sets does not differ.
3. H4: a key frame is an IDR picture only. Each group of frames is then closed.
4. H9: the flag `key` is bit 5 of `flags`. An old reader ignores an unknown bit (SFF-709).
5. H10, 5.5: the header keys `video_codec`, `compressed_from`, `encoder`, `encoder_settings`. They are
   in the sidecar, not in the manifest: a manifest rebuild keeps them. A sidecar with no
   `video_codec` is a JPEG sidecar. The footer lines of the source stay, also a `# repair` line.
6. H8: a `missing` row with a block holds a coded black frame, as a frame of the stream.
7. H13: a take can hold both codecs. The compressor refuses a take with an H.264 camera file: no
   second lossy encode. It also refuses a take with a camera file that has no block.
8. 5.2: "beside" is a full copy of the take folder, named with `_h264`, with the same `<rec>` and
   `take_uuid`. Each link of the manifest stays valid.
9. 5.2: the mode has no default. The loss of the camera JPEGs must be a choice.
10. 5.9: the module `skellycam/core/take_compressor/`, `compress_take`, `recover_compress`, the three
    exceptions, the results and the two test seams.
11. 5.4: `libx264` only, preset `medium`, a key frame at each multiple of 15, one camera at a time. A
    fixed interval lets a test name the key rows.
12. 5.4: the level names `standard` and `high`.
13. 5.4: the colour range stays. 4:2:2 becomes 4:2:0 (ADR-VHD3).
14. 5.6, 5.7: a work folder beside the take folder with its own lock, the lock of the take only for
    the copy, the swap and the manifest write, a state file with three phases, a check that the
    source did not change, and a recovery that completes a started swap. Each new file is verified
    before the swap, so forward is safe, and no second copy of the old files is necessary.
15. 5.8: the pair checks and the verify step before each change of the take folder. The product
    makes them: skellycam has no Python reader of the format.
16. 5.3: refuse when the free space is below the size of the source camera files.
17. 6.1 to 6.4: the rows are the sample list, the `timestamp` is the position, and the player does
    not check the key interval. Reliable play comes first. Also the refusal text and the read rule.
18. 6.5: the fallback worker gets the sample bytes from the page. The decoder build needs no Matroska
    demuxer.
19. 6.6: the damage rules of `specs/player-legacy.md` 8.2 apply. A frame before the first key row
    has the mark.
20. 6.7: the targets, about 1.6 to 2 times the times of the study.
21. Section 8: the check names `h264-take-decode` and `h264-compress`. They go into the certify spec
    with each build step.
22. 1.4: the HTTP route and the dialog are later. A suggestion: the dialog preselects `high` for the
    mode `replace`.
23. Section 7: constraints only for a live source. The source sets its quality.
24. FH-9: the format change goes into the 2.0.0 draft, because a reader cannot ignore an unknown codec.

## Reason

Each item fills a gap that the decisions of the user leave open. The items keep the rules of the
format as they are where that is possible: with no B-frame, row k is block k (SFF-740), so the rules
of an unfinished file and of the repair do not change.

## Consequences

The items 8, 14 and 22 change what a person sees or can lose. They need the word of the user before
the build of their part. The spec also asks the user whether the key interval of 9DM8 item 4
applies to case 3 (section 14). The format request (section 4 of the spec) holds the items 2 to 7 and 24.
skellyspecs can change them.

## Alternatives rejected

- B-frames in a file made after the take: a file with no B-frame has 14 to 34 % more bits at a key
  interval of 15, but with B-frames row k is not block k. The user decided against them (9DM8 item 3).
- A second camera file beside the JPEG file in one take folder: each reader would have to choose a
  file.
- An SSIM target with a search: several encodes for each take, and a result that follows the noise of
  the camera (9DM8 item 5).
- A recovery that restores the JPEG files after a crash in the swap: it keeps the old files beside
  the new files, and a crash between the manifest write and the last phase leaves a take that is
  neither the source nor the result.
- The lock of the take for the whole run: it stops the whole-file writes of freemocap during the
  encode (SFF-789 of skellyspecs).

## Open work

[open-work.md](../open-work.md).

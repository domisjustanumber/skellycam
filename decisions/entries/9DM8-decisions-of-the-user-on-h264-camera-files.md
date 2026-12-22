# 9DM8 — Decisions of the user on H.264 camera files: four cases, no B-frames, a key frame every 15 frames, replace or keep, CRF 23 and 18

**Status:** absorbed into
[`specs/h264-camera-files.md#2-decisions-of-the-user`](../../specs/h264-camera-files.md#2-decisions-of-the-user),
2026-12-21 (commit to dom/h264-camera-files; was accepted, 2026-12-21 (user)).

## Decision

The words of the user on 2026-12-21, in one session with the agent. The numbers are the marks [U n] of
`specs/h264-camera-files.md`. The questions had no global number.

1. **Four cases of supported files.** "There are a few scenarios I'm thinking of as officially
   supported files: 1. our v2 mkv + jpeg files with raw jpegs from cameras 2. same, but all-intra h.264
   that can be encoded live 3. v2 mkv + long-gop h.264 that can be encoded live or post-hoc 4. v2 mkv +
   long-gop h.264 that can be encoded post-hoc and still plays and seeks reasonably well". On case 2:
   "Scenario 2 comes from the skellyvision work of live encode from a raw camera sensor, as SBCs can
   compress h.264 faster, at higher quality, and lower bitrate, than jpeg to then stream live over a
   network."
2. **Replace or keep.** The agent asked: "Does a compressed take replace the JPEG take or sit beside
   it?" The user: "Either is permitted - it's the user's choice which to do".
3. **No B-frames.** The agent asked: "No B-frames to start: yes or no?" The user: "No B-frames".
4. **Key interval.** The agent asked: "Key frame at least every 15 frames: yes or no?" The user: "yes
   every 15 frames max". The question named no case. The spec applies the answer to each H.264
   camera file, and asks the user to confirm it for case 3 (section 14 of the spec).
5. **Quality.** The agent proposed a fixed x264 quality setting (CRF), not an SSIM target, with CRF 23
   as the default and CRF 18 as the high level. The user: "CRF 23 default and 18 high is fine."
6. **The recommendations.** The user: "ok so let's say we want to go with your recommendations, what
   would we need to do to update the spec?" Later: "ok, write the specs and open the PR for them. I'll
   work on the tests in another session based on info in the spec PR". Context added by the agent, not
   in the quotes. The recommendations at that point were:
   1. One H.264 file rule covers the cases 2, 3 and 4: 8-bit 4:2:0, and a key frame at least every
      15 frames. All-intra is a key interval of 1.
   2. Case 1 stays the default and the only format that skellycam writes live now.
   3. Case 2 is the live H.264 format.
   4. Case 3 is used live only when the link cannot carry all-intra, then with P-frames only and a
      short key interval.
   5. skellycam builds case 4 first.

The user decided nothing else. Each other rule of the spec is a choice of the agent, in entry 23XP.

## Reason

The answers of the user. The reasons that the agent gave before the answers:

- No B-frames: a B-frame stores frames out of position order. Then row k of the sidecar is not
  block k of the camera file, and the rules of an unfinished file and of the repair do not hold
  (SFF-733 and SFF-740 of skellyspecs).
- 15 frames: in the H.264 study, six tiles with a key interval of 13 to 15 took 76 to 160 ms for a
  seek, against 0.5 to 1.3 s with a key interval of 250, for 6 to 38 % more bits with B-frames and 28
  to 63 % more with none.
- A fixed CRF: in the study, one SSIM bar of 0.98 gave CRF 18 for one camera and CRF 42 for another.
  Six 1080p files at CRF 23 played on each decode route. At CRF 18 the software decoder was late.

## Consequences

A compress is lossy. With "replace", the camera JPEGs of a take are gone. No keypoint test measured
the effect of CRF 23 or CRF 18 on tracking.

## Evidence

This entry adds no measurement. The numbers above are from the H.264 study:
`research/h264_study/part_a/NOTES.md` section 13 on branch `dom/h264-scrub-study` at commit 71caa2d0b,
and `research/h264_study/part_bc/README.md` on branch `dom/h264-encode-study` at commit af142c161.
`specs/h264-camera-files.md` 6.7 and 10 give the numbers that the spec uses.

## Open work

[open-work.md](../open-work.md).

# WK9X — Decisions of the user on Q1694 to Q1699

**Status:** absorbed into
[`specs/certify.md#932-the-close-of-the-app-during-a-check-u-adr-dh4a`](../../specs/certify.md#932-the-close-of-the-app-during-a-check-u-adr-dh4a),
[`specs/certify.md#83-phase-g-re-check-u-a`](../../specs/certify.md#83-phase-g-re-check-u-a),
[`specs/unix-capture.md#471-the-restore-record-on-disk-u-q608`](../../specs/unix-capture.md#471-the-restore-record-on-disk-u-q608),
[`specs/player.md#63-no-manifest-or-a-manifest-that-the-reader-cannot-use`](../../specs/player.md#63-no-manifest-or-a-manifest-that-the-reader-cannot-use),
[`specs/player.md#84-the-label-and-the-overlay-e6-agent-24`](../../specs/player.md#84-the-label-and-the-overlay-e6-agent-24),
[`specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4`](../../specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4),
[`specs/recorder.md#123-conformance-check-against-skellyspecs`](../../specs/recorder.md#123-conformance-check-against-skellyspecs),
[`specs/certify.md#231-not-built`](../../specs/certify.md#231-not-built),
2026-12-23 (commit to dom/fix-batch; was accepted, 2026-12-23 (user: "Q1694-1699 yes"))).

## Decision

The questions and the recommended answers, word for word. The supervisor worded each question so that "yes" accepts the
recommendation. The answer of the user, word for word: "Q1694-1699 yes".

1. **Q1694, "What counts as closing the app?"** "You said closing the app must kill a camera check at once. "Stop
   server", a restart and a backend crash now do the same. The check's own Cancel button is different: it still waits
   until the cameras have their settings back. With simulated cameras that took 2 to 11 seconds, and it gives up after
   about 3 minutes." Recommendation: "Yes, keep both. After a cancel you're still using the app, so your cameras should
   be back to normal first."
2. **Q1695, "Test recordings left behind."** "Closing the app during a check can leave short test recordings from your
   cameras on disk, about 3 seconds each. SkellyCam deletes them about a minute after its next start. If you never open
   it again, they stay." Recommendation: "Yes, accept that. Deleting them at close would mean waiting for the cameras to
   finish."
3. **Q1696, "Messages about a camera that wasn't restored."** "They still say "a setting was not put back after the
   check", or tell you to press Auto or replug the camera. On Windows, SkellyCam now also repairs this the next time you
   use the camera, but the messages don't mention it." Recommendation: "Yes, leave them for now. They're still true, and
   nobody has seen the repair work on a real camera yet. I'd reword them after that test."
4. **Q1697, "Which saved settings to trust."** "If the app's memory and the file on disk disagree, the file wins. A
   setting whose original value is unknown is never touched, and the file is deleted after a successful repair. The
   downside is that if saving the file fails, for example on a full disk, and the camera then also gets stuck, an older
   value could be restored." Recommendation: "Yes. Trusting the memory lost settings in a more likely case: a camera that
   gets stuck in the app, then again in the check."
5. **Q1698, "Recordings with an unreadable index file."** "If a recording's index file comes from a different major
   format version, the player ignores it and finds the videos by scanning the folder. If only the camera details file is
   from another version, the videos play with basic camera labels. Video timing files from another major version are
   still refused." Recommendation: "Yes. You can still watch the videos, and nothing in the recording is changed."
6. **Q1699, "The purely technical rest, as one group."** "These are internal choices about how helper processes start
   and stop, and how the shared format tests are set up. Two have effects you might notice: CI fails if it can't download
   the shared format tests. Before, it silently skipped them. Two unused leftovers stay in the code until FreeMoCap
   catches up, because it still reads them." Recommendation: "Yes to the whole group. The code for both the quick close
   and the settings repair has been independently reviewed."

Thus the user accepts:

- items 1 and 8 of [ADR-T66A](T66A-choices-of-the-quick-close-of-the-app-during-a-check.md) (Q1694, Q1695) and its other
  items (Q1699). This ends the sentence of [ADR-2XFK](2XFK-decisions-of-the-user-on-q1686-to-q1693.md) that they stay
  proposed;
- [ADR-WZB7](WZB7-choices-of-the-restore-record-of-a-certify-run.md): item 4 (Q1696) and items 1 to 3 (Q1697);
- [ADR-945Z](945Z-one-format-version-in-the-recorder-and-the-player.md): item 4 (Q1698) and its other items (Q1699);
- all of [ADR-TE47](TE47-conformance-suites-of-skellyspecs-in-pyproject.md) and
  [ADR-NN2K](NN2K-choices-of-the-start-limit-of-the-phase-g-child.md) (Q1699).

## Reason

The reasons are in the recommendations above.

## Consequences

- Q1694: the Cancel button has no fixed limit of 3 minutes in the code. The limits of the certify run end it: at most
  52.5 s and 29.5 s for each camera (`specs/certify.md` 9.3), so 170.5 s for four cameras.
- The last consequence of ADR-945Z is out of date. FreeMoCap now writes `2.0.0-alpha.1` into the sidecar of an annotated
  video (`FORMAT_VERSION` in `annotated_take_video.py`, read on 2026-12-23).
- ADR-T66A and ADR-WZB7 say that a camera keeps a changed control until its next use. This is true only on Windows with
  Media Foundation. The OpenCV source keeps no restore record, so nothing restores the camera on Linux and macOS
  (`specs/certify.md` 9.3.1 rule 13).
- Q1699: the two leftovers are `camera_close_seconds` and `CAMERA_CANCEL_GRACE_SECONDS`. `CheckJob.end()` still uses the
  second one after a result.

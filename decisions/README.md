# Decision log

This log records the technical decisions of SkellyCam, with their reasons and evidence. Read this
file and [open-work.md](open-work.md) before you change the code, the CI or the agent instructions. The
[Rules](#rules) tell you which entries to read
([ADR-0001](entries/0001-decision-log-agents-md-and-private-data.md)).

Each entry gives the decision, its reason, the evidence (when there is evidence), the alternatives
rejected and a "Not repeated" section for pitfalls already found. When a decision changes, add a new
entry that supersedes the old entry in full. The body of a decided entry changes only by the edits
that the skill [`change-decision-log`](../.claude/skills/change-decision-log/SKILL.md) allows. To write an entry,
load that skill and use [template.md](template.md).

## Index

### Active

These entries are `accepted`.

| # | Decision | Status |
|---|----------|--------|
| [9G2W](entries/9G2W-python-api-of-the-frame-ring-as-the-2a-tests-assume-it.md) | Python API of the frame ring, as the 2a tests assume it; clarifications, corrections and decisions on the 2a code (items 52 to 67) | accepted |
| [5MYA](entries/5MYA-python-api-of-the-bgr-ring-and-the-decode-stage-as-the-2b-tests-assume-it.md) | Python API of the BGR ring and the decode stage, as the 2b tests assume it | accepted |
| [E817](entries/E817-choices-of-the-2b-code.md) | Choices of the 2b code: `bgr` on the JPEG creator, `set_skipped_count`, `None` payload for a flagged BGR frame, no libjpeg limit on Windows until phase 3 | accepted |
| [HP7D](entries/HP7D-python-api-of-capture-as-the-3a-tests-assume-it.md) | Python API of capture, as the 3a tests assume it: names, seams for fake sources and a virtual clock, log line forms | accepted |
| [2GS1](entries/2GS1-step-3a-choices-of-the-capture-code-and-its-fixes.md) | Supersedes S6HT, MA22, 6EKB, 037V, BM73, R60B, FTC3: step 3a choices; virtual by link; macOS timing step; loop, source, review and CI fixes | accepted |
| [68JT](entries/68JT-step-4a-choices-of-the-preview-sender.md) | Supersedes 162X, 24FZ, MZ02: step 4a choices of the preview sender; spec section 13 items, Python API of the 4a tests, code choices | accepted |
| [70WD](entries/70WD-failing-tests-of-step-4b-and-the-names-they-assume.md) | The failing tests of step 4b (T-PRV-25 to 53, T-PLAY-37, T-PLAY-44): the TypeScript names they assume, the split of T-PRV-26, the helpers | accepted |
| [P98T](entries/P98T-step-5a-choices-of-the-recorder-and-its-connection.md) | Supersedes Q03C, QEQ8, T24F, YNM2, P5VE: step 5a recorder and connection choices; F-1 to F-10 as one request; 15 s writer limit | accepted |
| [4D94](entries/4D94-step-6a-choices-of-the-canvas-player.md) | Supersedes 4K7V, 4MJ4, 1ACK, 5FBS: step 6a player choices; picked folders only for the app run, no list file; test names; review fixes | accepted |
| [16ZV](entries/16ZV-decisions-of-the-user-on-the-clean-up-of-the-decision-log-q1225-to-q1231.md) | Q1225 to Q1231, the clean-up of the log: a skill `supervise-lanes`; a complete one-off action needs no absorb text; the Proposed table gets its own file | accepted |
| [JHK0](entries/JHK0-decisions-of-the-user-of-2026-12-08-q1243-q1252-and-q1261.md) | Q1243, Q1252, Q1261: the test changes of J0T5 stand; the main folder gets the callback; a paused player shows row k of each camera | accepted |
| [J0T5](entries/J0T5-decisions-of-the-user-on-the-test-speed-review.md) | Test speed review: Q912 answers for the Phase 2 test lanes (three trade-offs in, three out; five ticked options); the Phase 3 test classifier | accepted |
| [WAD0](entries/WAD0-decision-of-the-user-on-the-short-camera-label-on-the-tiles-q1368.md) | Tile labels are `Cam <n> · <name>`; error texts and recording panel keep `Camera <n>` (Q1368) | accepted |
| [NXJ2](entries/NXJ2-decisions-of-the-user-of-2026-12-09-q1370-to-q1381.md) | Q1370 to Q1381: Kiyo Pro in each hardware run, last, replug at a wedge; `SEARCH_WAIT_LIMIT_S` 40 s; order of work; player, put-back and Ctrl-C choices | accepted |
| [Z7F3](entries/Z7F3-choices-of-fix-lane-3.md) | Choices of fix lane 3: restore record within one step, retry list, restore after a failure, one group creation, Media Foundation clock, median rate | accepted |
| [13D4](entries/13D4-choices-of-the-hot-plug-lane.md) | Choices of the hot-plug lane: `cfgmgr32` seam, camera class, 1 s quiet time, two counts in the state, `new_only` detection, hold of failed cameras, one retry | accepted |
| [K9S3](entries/K9S3-choices-of-the-hung-camera-design-lane.md) | Choices of the hung-camera lane: field `hung`, two extra passes at most, replug by removal link or list, `released_camera_ids`, apply order, lock scope | accepted |
| [31CX](entries/31CX-choices-of-the-first-build-review-of-the-hung-camera.md) | Hung camera, build review: `user_act` on Detect (default holds), a cancelled rescan keeps its hang, certify `system:camera-links`, apply order | accepted |
| [D2P6](entries/D2P6-choices-of-the-tile-controls-lane.md) | Tile controls of 2026-12-08: search box in `adjusting`, Retry as "Update Cameras" for one camera, X and Close as an untick, rate text bottom right | accepted |
| [G46F](entries/G46F-choices-of-the-tile-style-lane.md) | Tile style of 2026-12-08: X in the hover header, Inter, button insets, capital states, no Ready label, Paused text, rate-low rates as data | accepted |
| [590X](entries/590X-choices-of-the-ui-messages-lane.md) | Choices of the UI messages lane (Q925, Q927): native boxes, 10 s from the quit, the bind-error rule, no retry, `isRunning` after the exit, texts via the menu | accepted |
| [VV21](entries/VV21-choices-of-the-ring-warning-and-bundled-font-lane.md) | Choices of the UI follow-up lane: `ring_not_closed` in the warning line and its words; Inter bundled from `@fontsource-variable/inter` 5.3.0, OFL file, 694 KiB | accepted |
| [AV1N](entries/AV1N-choices-of-the-preview-group-frame-lane.md) | Preview group frame of 2026-12-08: camera message version 2 adds `group_frame` at offset 48; the tile label shows it; -1 shows no frame part | accepted |
| [241P](entries/241P-choices-of-the-design-of-the-first-public-api-lane.md) | Design of the first public-API lane: `first_group_frame` in the ring header (layout 2), ring generation, probe pattern, close result | accepted |
| [SE4P](entries/SE4P-choices-of-the-upstream-development-merge-lane.md) | Choices of the upstream merge lane: `-s ours`, the 23 files of the real delta, the forms of the two ports, the OpenCV exposure order, UTF-8 | accepted |
| [5PZ6](entries/5PZ6-choices-of-the-design-of-the-unseen-camera-processes.md) | Design of Q1218: a lookup by parent pid at each stop, Windows identity rules, `_ppid_map`, test seam; Linux and macOS method open | accepted |
| [HQE5](entries/HQE5-choices-of-fix-lane-4.md) | Choices of fix lane 4: spawn on Linux, skip guard, slow-stop gap, pace steps, restore file by hashed key, take rate sum over sum | accepted |
| [9GHT](entries/9GHT-choices-of-the-answers-lane-of-q929-to-q955.md) | Choices of the answers lane of Q929 to Q955: the Q931 split, the Q932 tolerance, the split of WP77, log facts | accepted |
| [4PPS](entries/4PPS-choices-of-the-answers-lane-of-q842-to-q856.md) | Choices of the answers lane that wait: the Q852 sentences (item 5) and the time of the control-read check (item 7) | accepted |
| [2BWG](entries/2BWG-decisions-of-the-user-of-2026-12-09-q1382-to-q1403.md) | Q1382 to Q1403: the open-work limit is a hard limit; no focus or gain on Linux and macOS before phase 7; gain compare only with auto exposure off | accepted |
| [GXE9](entries/GXE9-decisions-of-the-user-auto-focus-stays-on-at-the-open-q1418-to-q1420.md) | Supersedes 4RBJ, AP5N: no focus write at an open without a focus value; the row shows "Auto"; T-CAP-77 is a measurement; Kiyo Pro read not true | accepted |
| [KMJ3](entries/KMJ3-player-module-for-freemocap-q1443-to-q1450.md) | Q1443 to Q1450: FreeMoCap takes the player module by path from `../skellycam`; `cameras/` and `preview/` in it; order of the code steps | accepted |
| [3SRX](entries/3SRX-choices-of-the-kit-sync-pilot.md) | Choices of the kit sync pilot: open-work clean-up, markers, `--replace`, Q655 value, other-systems values, uv pins in round 3, LF line ends | accepted |
| [4E3A](entries/4E3A-decisions-of-the-user-of-2026-12-09-q1404-to-q1461.md) | Q1404 to Q1461: no `research/` module log; the certify auto focus check passes when it measures; certify inside FreeMoCap is FreeMoCap's | accepted |

### Proposed

These entries wait for a decision of the user. Section is the section or area of the change, or
`none`.

| # | Decision | Section | Status |
|---|----------|---------|--------|
| [AT04](entries/AT04-choices-of-the-linux-and-macos-capture-spec.md) | Spec `specs/unix-capture.md`, tests T-UNX: stdlib V4L2, PyObjC 13.0, identity, exposure map, controls, JPEG fallback, failure codes, diagnostics | `skellycam.core.camera.capture` | proposed |
| [FC1C](entries/FC1C-choices-of-the-spec-integration.md) | Spec integration choices: hash set, route results, no record in certify, model turn-on, waits, steps, quick order, take error state | none | proposed |
| [Q2NY](entries/Q2NY-choices-of-code-step-2.md) | Choices of code step 2: stall watch at 3 s (Q850: 2 s) and off in the pause, diagnostics topic and close dict, no OpenCV restore, no restore after a failure | none | proposed |
| [XCX0](entries/XCX0-choices-of-the-format-sync-to-skellyspecs.md) | Format sync choices: checkout paths, NV12 row, `FORMAT_FIELD`; converter deleted; the old-name choices are void (H606) | `recorder` | proposed |
| [0XH1](entries/0XH1-the-ui-offers-no-60-fps-for-now.md) | The UI offers no 60 fps for now: one switch `OFFER_60`, 30 fps in each request, no reason text; the server keeps 60 fps | `skellycam_ui` | proposed |
| [HS5Q](entries/HS5Q-speed-settings-of-the-fake-hang-s-and-warm-up-frames.md) | Speed settings of the fake: `hang_s` per script (1.5 s floor at a 1 s gap bound, seven tests keep 5 s), `warm_up_frames` set only in a child or by `capture_app` | none | proposed |
| [8KWZ](entries/8KWZ-choices-of-the-step-3c-focus-and-gain-spec.md) | Choices of the step 3c spec: auto focus off at the open and restored at the close, manual focus, gain in the search and the UI | `skellycam.core.camera.capture` | proposed |
| [FS8V](entries/FS8V-choices-of-the-phase-7-spec-update.md) | Phase 7 spec: system turn-on, failures, quick list, full-run alternatives (phase P), build order | `skellycam.core.camera.capture` | proposed |
| [Y1NP](entries/Y1NP-choices-of-the-test-selector-tool.md) | Test selector `tools/select_tests.py`: "When to run" rows as data, a drift test; docs and test files in a mix add their row; direct-import search | none | proposed |
| [9H8G](entries/9H8G-choices-of-the-standalone-certify-command.md) | Command `skellycam certify <level>`: options, console, consent, Ctrl-C as cancel, JSON file, exit codes | `certify` | proposed |
| [BRH4](entries/BRH4-ctrl-c-and-the-child-processes-of-a-certify-run.md) | Ctrl-C in certify: the children that hold a camera ignore it, phase G starts again, the caller keeps its handlers | `certify` | proposed |
| [M90G](entries/M90G-choices-of-the-kit-pull-to-087eb97.md) | Kit pull to 087eb97: `--replace CITATIONS.md`, old reference test deleted, `references.bib` repairs, no `SECRET_SCAN_BRANCHES` | none | proposed |
| [TGD0](entries/TGD0-choices-of-the-format-1-11-0-lane.md) | Format 1.11.0: kit 4e67134, the check list `specs/certify-checks.yaml`, calls 1a and 1b, `tree_check`, `tree_rule` as sha256, `tree-not-checked`, MiB, `setups` | `certify` | proposed |
| [T34V](entries/T34V-choices-of-the-auto-focus-stays-on-spec.md) | Auto focus stays on: config holds only a user value, `focus: "auto"` back to auto, the "Auto" row, old stored focus dropped, no D37 item | `skellycam.core.camera.capture` | proposed |
| [SW0V](entries/SW0V-choices-of-the-apply-at-once-lane.md) | Apply at once: the box is the only settings UI, release triggers, one lock, no queue, a lost server ends the lock, Reset keeps ticks and rate | `skellycam_ui` | proposed |
| [01TC](entries/01TC-t-cap-78-goes-back-to-auto-focus-for-a-camera-opened-with-auto-focus-on.md) | T-CAP-78: a camera opened with auto focus on gets the focus minimum, then `"auto"`; the guard compares with the config, not the read | none | proposed |
| [YA3T](entries/YA3T-choices-of-the-kit-pull-to-d2c1daf.md) | Kit pull to d2c1daf: "Way of work" in `AGENTS.md` (lanes, permanent worktrees, camera-safety work), local "Worktrees" section out | none | proposed |

The entries that are `rejected`, `superseded by XXXX`, `absorbed into <path>#<anchor>`,
`evidence; used by XXXX`, `evidence; replaced by XXXX` or `done` are in [historical.md](historical.md).
The entries that are `evidence` are in [evidence.md](evidence.md).

## Open work

The open work is in [open-work.md](open-work.md).

## Rules

<!-- kit:reading-rules -->
- Read the Active entries that apply to your task. Then you do not repeat a settled question. Before
  you make a measurement, scan the rows of `evidence.md` of each log, and read the entries that
  apply. Then you do not repeat a completed measurement. `evidence.md` and its entries are not in
  the read path. Read a Proposed entry only for work in its section, or when a skill
  tells you to. Read an entry of [historical.md](historical.md) only to find the reason for a
  decision.
- A decision that a document or code refers to must be in an entry. "This log" in an older entry or
  in the Rules means all logs.
- Delete an open-work item when the work is done. Put a dated fact in `open-work.md` or in an
  entry, not in `AGENTS.md`.
- Before you add or change an entry, a status or a row of a table, load the skill
  [`change-decision-log`](../.claude/skills/change-decision-log/SKILL.md). It gives the rules for
  each change to a log.
<!-- /kit -->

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
| [E817](entries/E817-choices-of-the-2b-code.md) | Choices of the 2b code: `bgr` on the JPEG creator, `set_skipped_count`, `None` payload for a flagged BGR frame, no libjpeg limit on Windows until phase 3 | accepted |
| [HP7D](entries/HP7D-python-api-of-capture-as-the-3a-tests-assume-it.md) | Python API of capture, as the 3a tests assume it: names, seams for fake sources and a virtual clock, log line forms | accepted |
| [2GS1](entries/2GS1-step-3a-choices-of-the-capture-code-and-its-fixes.md) | Supersedes S6HT, MA22, 6EKB, 037V, BM73, R60B, FTC3: step 3a choices; virtual by link; macOS timing step; loop, source, review and CI fixes | accepted |
| [68JT](entries/68JT-step-4a-choices-of-the-preview-sender.md) | Supersedes 162X, 24FZ, MZ02: step 4a choices of the preview sender; spec section 13 items, Python API of the 4a tests, code choices | accepted |
| [70WD](entries/70WD-failing-tests-of-step-4b-and-the-names-they-assume.md) | The failing tests of step 4b (T-PRV-25 to 53, T-PLAY-37, T-PLAY-44): the TypeScript names they assume, the split of T-PRV-26, the helpers | accepted |
| [P98T](entries/P98T-step-5a-choices-of-the-recorder-and-its-connection.md) | Supersedes Q03C, QEQ8, T24F, YNM2, P5VE: step 5a recorder and connection choices; F-1 to F-10 as one request; 15 s writer limit | accepted |
| [4D94](entries/4D94-step-6a-choices-of-the-canvas-player.md) | Supersedes 4K7V, 4MJ4, 1ACK, 5FBS: step 6a player choices; picked folders only for the app run, no list file; test names; review fixes | accepted |
| [JHK0](entries/JHK0-decisions-of-the-user-of-2026-12-08-q1243-q1252-and-q1261.md) | Q1243, Q1252, Q1261: the test changes of J0T5 stand; the main folder gets the callback; a paused player shows row k of each camera | accepted |
| [J0T5](entries/J0T5-decisions-of-the-user-on-the-test-speed-review.md) | Test speed review: Q912 answers for the Phase 2 test lanes (three trade-offs in, three out; five ticked options); the Phase 3 test classifier | accepted |
| [Z7F3](entries/Z7F3-choices-of-fix-lane-3.md) | Choices of fix lane 3: restore record within one step, retry list, restore after a failure, one group creation, Media Foundation clock, median rate | accepted |
| [VV21](entries/VV21-choices-of-the-ring-warning-and-bundled-font-lane.md) | Choices of the UI follow-up lane: `ring_not_closed` in the warning line and its words; Inter bundled from `@fontsource-variable/inter` 5.3.0, OFL file, 694 KiB | accepted |
| [9GHT](entries/9GHT-choices-of-the-answers-lane-of-q929-to-q955.md) | Choices of the answers lane of Q929 to Q955: the Q931 split, the Q932 tolerance, the split of WP77, log facts | accepted |
| [2BWG](entries/2BWG-decisions-of-the-user-of-2026-12-09-q1382-to-q1403.md) | Q1382 to Q1403: the open-work limit is a hard limit; no focus or gain on Linux and macOS before phase 7; gain compare only with auto exposure off | accepted |
| [3SRX](entries/3SRX-choices-of-the-kit-sync-pilot.md) | Choices of the kit sync pilot: open-work clean-up, markers, `--replace`, Q655 value, other-systems values, uv pins in round 3, LF line ends | accepted |
| [4E3A](entries/4E3A-decisions-of-the-user-of-2026-12-09-q1404-to-q1461.md) | Q1404 to Q1461: no `research/` module log; the certify auto focus check passes when it measures; certify inside FreeMoCap is FreeMoCap's | accepted |
| [T34V](entries/T34V-choices-of-the-auto-focus-stays-on-spec.md) | Auto focus stays on: config holds only a user value, `focus: "auto"` back to auto, the "Auto" row, old stored focus dropped, no D37 item | accepted |
| [HS5Q](entries/HS5Q-speed-settings-of-the-fake-hang-s-and-warm-up-frames.md) | Speed settings of the fake: `hang_s` per script (1.5 s floor at a 1 s gap bound, seven tests keep 5 s), `warm_up_frames` set only in a child or by `capture_app` | accepted |
| [XCX0](entries/XCX0-choices-of-the-format-sync-to-skellyspecs.md) | Format sync choices: checkout paths, NV12 row, `FORMAT_FIELD`; converter deleted; the old-name choices are void (H606) | accepted |
| [Y1NP](entries/Y1NP-choices-of-the-test-selector-tool.md) | Test selector `tools/select_tests.py`: "When to run" rows as data, a drift test; docs and test files in a mix add their row; direct-import search | accepted |
| [M778](entries/M778-decisions-of-the-user-of-2026-12-10-q1499-to-q1512.md) | Supersedes TGD0, 6KDS: Q1499 to Q1512: C8GP, 6NQA accepted; `built: false` for each check that the code does not write; the fixed size list stays | accepted |
| [4H48](entries/4H48-pace-the-mock-camera-by-an-absolute-deadline.md) | Q1632, Q1646: `MockVideoCapture` paces by an absolute deadline (27.02 fps at 30 under load today, 30.00 so); no limit change; the `alone` markers stay | accepted |
| [8YD2](entries/8YD2-decisions-of-the-user-on-the-shared-packages.md) | SkellyCam owns four UI packages (style, player, cameras, certify) that FreeMoCap imports by path, and the certify server code; Q1648 to Q1651 | accepted |
| [7KYE](entries/7KYE-decisions-of-the-user-on-a-cancel-and-an-interrupt-in-the-h264-rows-q1670-to-q1675.md) | Q1670 to Q1675: a cancel only in the H.264 rows writes the record; no camera mark after a raise past the restore; the 180 s accepted | accepted |
| [5F7E](entries/5F7E-decisions-of-the-user-on-the-first-build-of-the-linux-v4l2-source.md) | First build of the Linux V4L2 source: only with `SKELLYCAM_LINUX_CAPTURE=v4l2`; camera time stamps from the metadata node; rules for real cameras | accepted |
| [37MS](entries/37MS-linux-work-before-the-merge.md) | Linux work before the merge: build order (certify last), tests and review as the merge gate, limits of camera runs, camera time stamps win; supersedes 73SV | accepted |

### Proposed

These entries wait for a decision of the user. Section is the section or area of the change, or
`none`.

| # | Decision | Section | Status |
|---|----------|---------|--------|
| [61VF](entries/61VF-the-settings-of-an-absent-camera-stay.md) | The stored settings of an absent camera stay (Q116): at most 50 cameras, the oldest go first; the USB model in each entry | `skellycam_ui` | proposed |
| [PYJ0](entries/PYJ0-the-screen-stays-on-during-a-recording.md) | The screen stays on and does not lock during a recording (Q102, Q103): `powerSaveBlocker` of the Electron app, from the live state; no block for the API alone | `skellycam_ui` | proposed |
| [02X7](entries/02X7-the-name-of-the-program-that-uses-a-camera-on-the-screen-only.md) | The name of the program that uses a camera is on the screen only (Q53, Q85): its own route, no log, no file; built for Linux | `skellycam.core.camera.capture.v4l2` | proposed |
| [M1X6](entries/M1X6-log-lines-off-the-camera-loop.md) | One log thread in each camera process owns the log handlers; a slow or stuck output never holds up the camera loop or the close | `skellycam.core.ipc` | proposed |
| [SR04](entries/SR04-the-pin-of-skellyspecs-with-the-kind-of-the-sample-time.md) | One pin of skellyspecs for all suites, at the commit that allows the flag bits 32 and 64; the adapter gives the kind of `sample_ns` | none | proposed |
| [945Z](entries/945Z-one-format-version-in-the-recorder-and-the-player.md) | One `format_version` `2.0.0-alpha.1` in the recorder; the player reads major 2, also in the manifest and the capture info, and no take with `2.0` | none | proposed |
| [TE47](entries/TE47-conformance-suites-of-skellyspecs-in-pyproject.md) | Suites of skellyspecs through adapters, the pins in `pyproject.toml`; `certify-templates.yml` goes; T-REC-37 fails in CI with no pinned commit | none | proposed |
| [AT04](entries/AT04-choices-of-the-linux-and-macos-capture-spec.md) | Spec `specs/unix-capture.md`, tests T-UNX: stdlib V4L2, PyObjC 13.0, identity, exposure map, controls, JPEG fallback, failure codes, diagnostics | `skellycam.core.camera.capture` | proposed |
| [FS8V](entries/FS8V-choices-of-the-phase-7-spec-update.md) | Phase 7 spec: system turn-on, failures, quick list, full-run alternatives (phase P), build order | `skellycam.core.camera.capture` | proposed |
| [EK6H](entries/EK6H-choices-of-the-second-ui-clean-up-lane.md) | Second UI clean-up: ten unreached files and six i18n keys deleted; `ResizableCameraView`, icons, types and configs stay | `skellycam_ui` | proposed |
| [FMD7](entries/FMD7-choices-of-the-kit-pull-to-29cd542.md) | Kit pull to 29cd542: block `tests` in `AGENTS.md`, the lists of the open-work move-out named, rule 6 of 16ZV in the skill, 16ZV and YJB5 absorbed | none | proposed |
| [PAV7](entries/PAV7-choices-of-the-camera-model-by-usb-id-and-product-text.md) | Certify camera model: USB id and product text, the label mark `-<h>`, the known list key, the record and evidence `product`, schema 1.13.0-alpha.1; Q1552, Q1553 | `certify` | proposed |
| [X9DC](entries/X9DC-choices-of-the-collect-of-the-ended-certify-children.md) | Certify collects each ended child: limit, no blocking `join`, place in `stop()`, the pid after it; Linux CI: one browser worker, signal 0 on POSIX only | `certify` | proposed |
| [9K4F](entries/9K4F-a-reopen-ends-the-rate-check.md) | A reopen ends the rate check after a live change: each open clears the old check and drops an unread live change result | `skellycam.core.camera.capture` | proposed |
| [FM2D](entries/FM2D-ci-tiers-quick-on-a-pull-request-into-the-product-branch.md) | CI tiers: the quick tier on a PR into `dom/native-jpeg`, no PR path filter, gates `Tests gate` and `Player gate`, no nightly run | `ci` | proposed |
| [G42F](entries/G42F-the-server-transcode-stays-for-freemocap.md) | `browser_stream.py` stays, because FreeMoCap's route uses it (Q1574); T-LEG-82 (B-frame start) and T-LEG-83 (MSE play in Electron) | `skellycam.core.recorders` | proposed |
| [728X](entries/728X-choices-of-the-certify-ui-lane.md) | Certify UI lane: lock on an unseen platform [U Q1597], camera condition, refuse Run in the live view [U Q1598, Q1602], no own pop-up [U Q1599], `end_check` | `certify` | proposed |
| [29WR](entries/29WR-the-20-frame-warm-up-in-the-certify-capture-and-server-tests.md) | Q1586: 20-frame warm-up in real-clock certify, capture, server tests; 90 for T-CERT-151, 12, 92, 293, N1, F10; `hang_s` 1.5 in T-CERT-272/274 | none | proposed |
| [H6PK](entries/H6PK-the-fake-counts-a-live-change-from-the-warm-up-that-is-set.md) | Q1596: the fake counts a live change from the warm-up that is set (`rate_check.WARM_UP_FRAMES`), not from 90; 11 `live_set_delays` tests get 20 frames | none | proposed |
| [GN2W](entries/GN2W-choices-of-the-memory-of-failed-cameras.md) | The memory of failed cameras: the close copies at its end, cut entries, `blocks`, the clear after the carry, `wedged_camera_ids` (Q1601) | `skellycam.core.camera_group` | proposed |
| [2RTC](entries/2RTC-the-ring-sweep-skips-a-ring-that-is-being-created.md) | Q1612: the ring sweep skips a ring being created, a torn header, a ring of another user or one unlinked first; T-RING-58 to 60; T-RING-28 `alone` | `skellycam.core.ipc.frame_ring` | proposed |
| [6M27](entries/6M27-the-gate-of-an-unchecked-model-not-now-and-the-held-cameras-of-a-check.md) | The gate of an unchecked model, "Not now", `wedged_out` of certify, `hold_hung` and the Detect hold (Q1603, Q1604, Q1614 to Q1617) | `certify` | proposed |
| [JV30](entries/JV30-ci-shards-and-no-full-local-run-before-a-push.md) | `test.yml` in four shards; `capture.yml`, `recorder.yml` macOS by hand only; no pace step on a push; before a push the selected tests, not the full run | `ci` | proposed |
| [KVP0](entries/KVP0-a-shard-for-the-longest-v4l2-tests.md) | `test.yml` has a fifth shard, `capture-linux`, with the six longest V4L2 test files; none on macOS | `ci` | proposed |
| [9NRJ](entries/9NRJ-time-limits-of-the-quick-tests-and-the-ci-jobs.md) | Time limits: 25 min for each test job of `test.yml`; 30 s in CI for a test with no slow marker; kit request on the tests before a push | `ci` | proposed |
| [F0RK](entries/F0RK-choices-of-the-lane-that-turns-on-the-gate-in-the-skellycam-app.md) | The gate on in the SkellyCam app (Q1628), "Run quick checks" only the unchecked models (Q1629), the pop-up glue, the hook; Q1637 to Q1642 | `certify` | proposed |
| [7K7K](entries/7K7K-choices-of-the-design-of-the-shared-packages.md) | Design of the shared packages: `skellycam-ui/packages/<name>`, `file:` links, exact peer pins, `preserveSymlinks`, the cameras host object and texts | `skellycam_ui` | proposed |
| [GHX0](entries/GHX0-choices-of-step-2-of-the-shared-packages.md) | Step 2 of the shared packages: Node tests load the player without `--preserve-symlinks`; T-PKG-1 and T-PKG-4 take the checks of T-PLAY-35 | `skellycam_ui` | proposed |
| [9SG6](entries/9SG6-choices-of-the-fixes-of-the-replug-retest.md) | Replug retest: number check skips an unretried `dead` camera; a held camera keeps its modes while unplugged; `rowEnd` by the gear; `.message-stack` | `skellycam.core.camera_group` | proposed |
| [H3MQ](entries/H3MQ-choices-of-the-spec-step-of-step-4-certify.md) | Spec of step 4 of the shared packages: the exports of `@skellycam/certify`, its tests from FreeMoCap, and `SKELLYCAM_CERTIFY_VALUES` for the values of the host | `skellycam_ui` | proposed |
| [V4KB](entries/V4KB-choices-of-the-ui-half-of-step-4-certify.md) | UI half of step 4 of the shared packages: the button text with reporting off, `npm run test:certify`, the harness page, the shared clean-note cases | `skellycam_ui` | proposed |
| [AZ3J](entries/AZ3J-choices-of-the-spec-step-of-step-3-cameras.md) | Spec of step 3 of the shared packages: the cameras host object with action matchers and hooks, one cell slot, exact peer pins | `skellycam_ui` | proposed |
| [CCQ2](entries/CCQ2-the-ci-gates-list-the-good-results.md) | Q1659: `Tests gate` and `Player gate` read each leg from the API and list the good results; a leg that no runner took passed the old gate | `ci` | proposed |
| [KK62](entries/KK62-choices-of-the-macos-fake-delivery-lane.md) | The real-clock fake reader delivers due frames (Q1657); one browser worker on macOS CI (Q1658); a timer step (Q1660); T-CERT-256 at 10 fps blocked | `ci` | proposed |
| [7HHJ](entries/7HHJ-choices-of-the-new-certification-checks.md) | New certify checks: USB controller item rule, no Quick Sync codec item, `disk-full`, log window scope, quick 34 s, copy-script marks, `raised` | `certify` | proposed |
| [G01A](entries/G01A-choices-of-the-h264-codec-checks.md) | H.264 codec checks: eight full-only `record-only` row kinds from a safe list of the wheel, the last rows, a 180 s limit, a stream search, a child kill | `certify` | proposed |
| [HP1T](entries/HP1T-choices-of-the-design-of-a-cancel-and-an-interrupt-in-the-h264-rows.md) | Design of 7KYE: one more stop read at the end of the camera part, the flag `restored`, the mark rule after a raise, no contract request | `certify` | proposed |
| [793T](entries/793T-choices-of-the-live-view-work.md) | Choices of the live view work: no `auto_control` for `CAMERA`, 1 s for the slow flag, no hub request in a detection, the copy at once, an upright camera | none | proposed |
| [G4C0](entries/G4C0-choices-of-the-build-of-rates-above-30-fps.md) | Choices of the build of rates above 30 fps: class tolerance, the count of open changes in the opening check, the exposure limit, one request for a pick | `skellycam.core.camera.capture` | proposed |
| [0DNG](entries/0DNG-the-waiting-place-keeps-one-delivery-of-windows.md) | The waiting place of `MediaFoundationSource` keeps the images of one delivery of Windows; the matching does not change | `skellycam.core.camera.capture` | proposed |
| [00WR](entries/00WR-pair-the-waiting-frames-by-time.md) | Keep the count gate, and let a late camera skip a frame so that the pairs are near in time (design) | `skellycam.core.camera.capture` | proposed |
| [8DAM](entries/8DAM-tell-identical-cameras-apart-by-usb-port.md) | Tell identical cameras apart by the USB port when their serial numbers are equal | `skellycam.core.device_detection` | proposed |
| [K3Q5](entries/K3Q5-choices-of-the-reserved-usb-bandwidth-in-the-usb-connections.md) | The USB connections of Linux show the reserved bandwidth of each camera and PC port, now and at most; the limit is about 330 Mbit/s at USB 2, not measured | `skellycam.core.device_detection` | proposed |
| [GS8Q](entries/GS8Q-two-bandwidth-tries-at-the-close-and-the-hub-test.md) | Two bandwidth tries at the close of a V4L2 camera (0.5 s, 1.5 s), so that a healthy camera is not cut; the hub test T-UNX-142 | `skellycam.core.camera.capture` | proposed |
| [YJ9T](entries/YJ9T-the-record-priority-of-the-linux-v4l2-source.md) | The Linux V4L2 source holds the RECORD priority while a camera is open, so no other program can change its settings; with no lock, a warning | `skellycam.core.camera.capture` | proposed |
| [D1VF](entries/D1VF-a-split-camera-image-is-one-image.md) | A camera image that comes in several buffers is one image, one number and one row (Linux V4L2); corrupt images are counted | `skellycam.core.camera.capture` | proposed |
| [86DB](entries/86DB-choices-of-the-rate-windows-and-the-warning-of-corrupt-images.md) | A corrupt image does not start or end a rate window: the last good frame ends it. The warning `corrupt_images`, and the start and stop answers | `skellycam.core.camera.capture` | proposed |
| [V9AG](entries/V9AG-the-run-for-the-cause-of-the-corrupt-images.md) | The run on the real USB hub for the cause of the corrupt images: 14 steps with plug moves, 3900 images each (T-UNX-160) | `skellycam.tests.capture` | proposed |
| [HW6T](entries/HW6T-choices-of-the-night-session-on-the-real-cameras.md) | The night on the real cameras with no person: 5 recordings and 120 starts with reads of a USB stick (T-UNX-170) | `skellycam.tests.capture` | proposed |
| [YJR8](entries/YJR8-the-test-with-a-second-usb-3-camera.md) | The test on the real cameras: does a second USB 3 camera lower the corrupt images of the one on the hub (T-UNX-220) | `skellycam.tests.capture` | proposed |
| [Y9XC](entries/Y9XC-the-long-fast-runs.md) | Long recordings at 60, 120 and 200 fps with up to four cameras (T-UNX-221) | `skellycam.tests.capture` | proposed |
| [8G0Z](entries/8G0Z-does-saving-to-disk-cause-the-corrupt-images.md) | The test on the real cameras: does saving to disk cause the corrupt images of all cameras at 1080p120 (step C4 of T-UNX-221) | `skellycam.tests.capture` | proposed |
| [V8VS](entries/V8VS-one-text-for-a-fault-of-all-cameras-at-one-moment.md) | One text when all cameras, or all of one USB hub, get a corrupt image at the same moment, and one when all skip images (Q104 to Q111, Q114) | `skellycam.core.camera.capture` | proposed |
| [2DZE](entries/2DZE-a-reopen-holds-the-test-clock.md) | A reopen holds the virtual test clock from the begin of its start-up, as the first start does (T-CAP-311) | `skellycam.core.camera.capture` | proposed |
| [P5JT](entries/P5JT-turn-the-timer-coalescing-off-on-the-macos-runner.md) | macOS CI: a step turns the timer coalescing off (timed waits end 44 ms late); certify sends the time with `closing` | `ci` | proposed |
| [3SRH](entries/3SRH-a-restore-record-on-disk-for-a-certify-run.md) | A certify run keeps the restore record of its session cameras on disk; it waits for the user (Q1686) and changes Q1468 | `certify` | proposed |
| [T66A](entries/T66A-choices-of-the-quick-close-of-the-app-during-a-check.md) | Design of DH4A: kill only the main process, the session child ends at once, `end_with_caller`, a daemon refresh, the work folder pass of the server | `certify` | proposed |
| [NN2K](entries/NN2K-choices-of-the-start-limit-of-the-phase-g-child.md) | Design of AF6J item 7: one start limit per camera, `not-restored` before `ready`, the late `ready`, a Ctrl-C before `ready`, the sentinel read first | `certify` | proposed |
| [56DX](entries/56DX-corrupt-buffers-do-not-feed-the-camera-clock-model.md) | Corrupt buffers do not feed the camera clock model of V4L2; a pair more than 40 ms late is not used | `skellycam.core.camera.capture` | proposed |
| [A3FW](entries/A3FW-no-change-of-the-open-order-for-a-killed-camera-process.md) | Q87, Q90: no change of the open order: a killed process already releases the video first (T-UNX-183, T-UNX-184); no second check of the controls | `skellycam.core.camera.capture` | proposed |
| [4T9Q](entries/4T9Q-the-usb-port-text-of-a-linux-camera.md) | A Linux camera is known by its serial, else its model, else its USB port with no bus number; a memory of equal cameras; restore key and hold follow (Q88, Q98) | `skellycam.core.camera.capture` | proposed |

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

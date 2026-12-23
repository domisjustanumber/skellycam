# 2GYZ — Decisions of the user on rates above 30 fps

**Status:** accepted, 2026-12-18 (user); absorbed into [`specs/camera-requests.md#24-the-real-60-fps-check-and-the-fall-back`](../../specs/camera-requests.md#24-the-real-60-fps-check-and-the-fall-back), [`specs/camera-requests.md#the-exposure-limit`](../../specs/camera-requests.md#the-exposure-limit), [`specs/camera-requests.md#25-when-the-ui-offers-60-fps`](../../specs/camera-requests.md#25-when-the-ui-offers-60-fps), [`specs/camera-requests.md#26-the-one-rate-rule-and-the-warning-mixed_rate`](../../specs/camera-requests.md#26-the-one-rate-rule-and-the-warning-mixed_rate), [`specs/camera-requests.md#18c-the-live-view-of-2026-12-18`](../../specs/camera-requests.md#18c-the-live-view-of-2026-12-18), [`specs/camera-requests.md#91-not-built`](../../specs/camera-requests.md#91-not-built), 2026-12-18.

## Decision

The user enables the rates above 30 fps in SkellyCam. The answers have the numbers Q1 to Q25 of that session.

1. **No fall back.** The group never goes to 30 fps by itself. A camera that cannot hold the rate at its open fails, and the other cameras run at the rate. The app never changes the rate by itself (Q18).
2. **The opening check.** A change of exposure or gain, or "Search again", stops the opening check and starts it again after the change. A refused change starts it again at the old settings. The camera then fails when it is more than 3 % too slow or too fast (Q15). A change of focus or rotation does not stop the check.
3. **A camera that becomes slow after its opening check stays open**, with the slow message (Q3). The user looks at this again after tests with real cameras, also with 59.94 and 60 in one group.
4. **"Camera decides" on a camera without an auto mode** becomes `AUTO`, not `MANUAL`.
5. **The exposure limit.** The slider and the search stop at the longest exposure that fits into one frame: -5 at 30 fps, -6 at 60, -7 at 120, -8 at 200 (Q4). A longer manual value moves to the limit, with the message "Exposure -5 not supported. Set to -6.", and stays there at a lower rate (Q17).
6. **One rate class.** 29.97 and 30 are one rate in a group, as are 59.94 and 60, and 119.88 and 120 (Q1). The UI shows the true rate of each camera, with no decimals on a whole rate (Q14).
7. **The selector** lists each rate of 30 or more that a connected camera has at 1280x720 or more (Q13), with the number of cameras that can use it (Q5).
8. **A camera that cannot use the rate** closes. Its row is grey with the reason. It gets its tick back at a rate that it has. No confirmation (Q5).
9. **The resolution.** "Auto" is the default: the largest size at the rate that fits inside 1920x1080 (Q6). A size that the user picked never changes by itself. A camera that lacks the rate at that size is grey (Q8). Its settings stay open (Q16).
10. **Stored sizes.** A stored 1280x720 becomes "Auto". Each other stored size is a pick of the user (Q7).
11. **The resolution menu** lists each size of the camera with its top rate. A size without the rate is grey, and one note under the list tells the user to select a lower rate (Q9, Q23).
12. **"Copy to N others"** does not copy a size to a camera that lacks the rate at that size. The other settings copy (Q22). The user looks at this again later.
13. **The row** shows `1080p` or `720p`, else the numbers of the size. It shows `AE` for `AUTO`. It shows a rate only when the rate of the camera differs from the rate of the group.
14. **The lockstep gate stays** (Q2). Linux and macOS offer 30 fps only, until the native capture is built (Q10). No field for another rate until the trigger support (Q11). Certify above 30 fps is a later job (Q21).

## Reason

The user wants a higher rate for fast movement. A group that goes to a lower rate by itself gives a recording that the user did not ask for. Thus a camera that cannot do the rate must fail with a clear message.

## Consequences

- This replaces the fall back of 2.4 (Q9, Q10 and H4 of [ADR-JK79](JK79-exposure-search-at-each-open-and-camera-requests.md), A14 of [ADR-Y6F6](Y6F6-camera-request-choices.md), [ADR-15CJ](15CJ-decision-of-the-user-the-fall-back-watch-restarts-no-camera.md)), Q14 on 59.94 and 60, Q1053 of [ADR-H6MG](H6MG-decisions-of-the-user-on-the-second-ui-review-findings.md), and the switch of [ADR-0XH1](0XH1-the-ui-offers-no-60-fps-for-now.md). It builds rule 10 of [ADR-YR30](YR30-decisions-of-the-user-after-the-design-review-of-the-phase-7-spec-q1293-to-q1304.md).
- The limits that other repositories count in frames act faster at a higher rate. The list is in [`specs/camera-requests.md`](../../specs/camera-requests.md#91-not-built).

## Evidence

Measured on 2026-12-18 on Windows with the product code and the fall back removed, 12 s each, manual exposure, one run each when no other number is given. The Global Shutter camera gave 199.75 fps at 1280x720 in its 200 fps mode and 119.74 fps at 1920x1080 in its 120 fps mode. The DECXIN camera gave 119.99 fps at 1280x800 in its 120 fps mode. Both together gave 119.65 and 119.66 fps. The C922 gave 29.66 fps in its 60 fps mode in 3 of 3 runs. The script and the raw results are in the local research worktree and are not tracked, so a later decision on these numbers must measure them again.

## Open work

[`specs/camera-requests.md`](../../specs/camera-requests.md#91-not-built)

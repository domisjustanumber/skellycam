# DH4A — A close of the app kills the check at once

**Status:** absorbed into
[`specs/certify.md#932-the-close-of-the-app-during-a-check-u-adr-dh4a`](../../specs/certify.md#932-the-close-of-the-app-during-a-check-u-adr-dh4a),
[`specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4`](../../specs/certify.md#931-ctrl-c-and-the-child-processes-of-a-run-brh4),
[`specs/certify.md#223-the-server-p`](../../specs/certify.md#223-the-server-p),
2026-12-23 (commit to dom/recheck-ready-after-load; was accepted, 2026-12-23 (user: the words below)).

## Decision

The words of the user: "closing the app during a camera check must kill the check as quickly as possible. Nobody is
waiting more than a few seconds for something to come back to life after an app close."

1. A close of the app during a check kills the check at once. The app does not wait for the cameras.
2. This replaces the wait of `CAMERA_CANCEL_GRACE_SECONDS` (169 s) at a close of the app, and what these texts say
   about it: rule 10 of 9.3.1 ([ADR-BRH4](BRH4-ctrl-c-and-the-child-processes-of-a-certify-run.md)), the last
   consequence of [ADR-BE76](BE76-a-certify-cancel-waits-for-the-next-check-and-closes-the-cameras.md), item 6 of
   [ADR-728X](728X-choices-of-the-certify-ui-lane.md) and item 7 of `specs/certify.md` 22.3.

The user spoke only about a close of the app.
[ADR-T66A](T66A-choices-of-the-quick-close-of-the-app-during-a-check.md) holds how the agent reads these words for a
restart, a death of the backend and a cancel, and each choice of the design.

## Consequences

- The entries CK2N and D5NG of freemocap (`freemocap ADR-CK2N`, `freemocap ADR-D5NG`) also decide this wait. They need
  a change in that repository. This entry changes nothing there.

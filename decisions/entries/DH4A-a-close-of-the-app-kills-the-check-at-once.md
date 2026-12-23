# DH4A — A close of the app kills the check at once

**Status:** accepted, 2026-12-23 (user: the words below). Not absorbed: [`specs/certify.md`](../../specs/certify.md) 9.3.2
states the rules as a design that is not built.

## Decision

The words of the user: "closing the app during a camera check must kill the check as quickly as possible. Nobody is
waiting more than a few seconds for something to come back to life after an app close."

1. A close of the app during a check kills the check at once. The app does not wait for the cameras.
2. The second sentence also holds for a restart of the app: the cameras must be free again in a few seconds.
3. This replaces the wait of `CAMERA_CANCEL_GRACE_SECONDS` (169 s) at a close of the app, and what these texts say
   about it: rule 10 of 9.3.1 ([ADR-BRH4](BRH4-ctrl-c-and-the-child-processes-of-a-certify-run.md)), the last
   consequence of [ADR-BE76](BE76-a-certify-cancel-waits-for-the-next-check-and-closes-the-cameras.md), item 6 of
   [ADR-728X](728X-choices-of-the-certify-ui-lane.md) and item 7 of `specs/certify.md` 22.3.
4. A cancel by the person in the running app does not change. It waits for the restore of the cameras.

[ADR-T66A](T66A-choices-of-the-quick-close-of-the-app-during-a-check.md) holds the choices of the agent.

## Consequences

- The entries CK2N and D5NG of freemocap (`freemocap ADR-CK2N`, `freemocap ADR-D5NG`) also decide this wait. They need
  a change in that repository. This entry changes nothing there.

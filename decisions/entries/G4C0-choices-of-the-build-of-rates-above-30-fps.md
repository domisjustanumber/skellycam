# G4C0 — Choices of the build of rates above 30 fps

**Status:** proposed, 2026-12-18 (filled by an agent; waits for the user).

## Decision

1. **The class tolerance is 0.11 %.** The pairs of 29.97 and 30 differ by 0.10 %. The text of a true rate is the rate with at most two decimals.
2. **The opening check counts the changes that have no answer.** A count of changes of exposure and gain goes up when a change goes to the control thread. Each answer, also a refusal or an error, makes it go down. The check starts only at zero, and it counts only frames that come after that. A request that waits when the check decides also stops it.
3. **One guard for each state of the gate.** No thread sets such a state on a camera that failed or that the main process closes. The loop reads the answer of a change before it compares the next request.
4. **The exposure limit has no table.** A function computes it from the rate. The server and the UI each have the function, and one test on each side has the same values.
5. **The server clamps by the rate of the request**, and the camera process clamps the first value of a search again by the rate that the camera granted.
6. **The UI sends one request for a pick of a rate.** The cameras that close, the cameras that come back and the new rate are in it. It also opens again each camera of the group that failed its rate check or has no mode at the old rate (`retry_camera_ids`). A failed request gives back the ticks, the sizes and the rate.
7. **A tick that the rate took is stored as a tick.** After a restart of the app, the camera gets it back at a rate that it can use.
8. **A camera with no mode list that is not virtual offers 30 fps only.** A virtual camera has no mode list. It can use each rate, and it adds no option.
9. **The option list of the dropdown** can show a detail and can disable an option. It is in the shared package `@skellycam/style`.
10. **The nominal rate of a take is a small fraction.** Some cameras give 120 fps as 10000000/83333. The recording format takes numbers to 2^20 only, so the record start refused these cameras. The take now gets 120/1.

## Reason

Each item is a point that [ADR-2GYZ](2GYZ-decisions-of-the-user-on-rates-above-30-fps.md) leaves open. Items 2 and 3 come from the camera-safety review of the design. They keep a camera from a failure for a setting that it no longer has, and keep a slow camera from the gate of the others.

## Consequences

- A fast series of slider moves keeps the opening check stopped until the last answer. The group then runs at the rate of a slow camera for that time.

## Open work

Frames that a group loses at 120 fps: [`specs/camera-requests.md`](../../specs/camera-requests.md#91-not-built).

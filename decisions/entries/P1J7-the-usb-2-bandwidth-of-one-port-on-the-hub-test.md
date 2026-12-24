# P1J7 — The USB 2 bandwidth of one port, from the hub test

**Status:** evidence, 2026-12-24 (agent; commit to dom/record-user-decisions).

## Decision

This entry records measurements. It decides nothing.

1. **The limit of one USB 2 port of the laptop is between 311 and 369 Mbit/s** of reserved bandwidth. Two cameras with 311.3 Mbit/s
   together ran in each start. Two cameras with 368.6 Mbit/s together never ran: the bus refused the second one.
2. **The limit is for each port of the computer**, not for all USB 2 cameras. In the night of
   [ADR-HW6T](HW6T-choices-of-the-night-session-on-the-real-cameras.md), five USB 2 cameras ran together with 888 Mbit/s. They were on
   four ports, and no port had more than 311.3 Mbit/s. Thus the night does not make the range of item 1 smaller.
3. **The order of the starts did not change how many cameras ran.** Two of the three cameras ran in each of the six orders.
4. **A refused camera runs after a retry when the rest fits.** One OV9281 was refused. After an unselect of the C922 its retry was
   refused again, because the other OV9281 streamed. After an unselect of the other OV9281 its retry passed.
5. **A refusal** is `ENOSPC` at the start of the stream, with the code `usb-bandwidth`. The two other cameras ran on.

## Consequences

- The figure of 330 Mbit/s of [ADR-K3Q5](K3Q5-choices-of-the-reserved-usb-bandwidth-in-the-usb-connections.md) agrees with item 1. The
  table of the kernel in that entry does not: it refuses an OV9281 beside a C922, and this controller accepts them.
- These are facts of one laptop, one USB controller and one hub. They are [NV] on each other system.

## Evidence

Tool: the hub test T-UNX-142 of [`specs/unix-capture.md`](../../specs/unix-capture.md#63-linux-fake-tests-step-7a) 6.3, parts A1 to F1,
2026-12-23, Python 3.13.18, on the laptop of [the evidence of ADR-4WZX](../evidence/4WZX-linux-usb-camera-measurements.md), kernel 7.0.
Two OV9281 and one C922 at USB 2 speed behind one USB 3 hub, 1280x720 at 30 fps. The part B2 also started an AR0234 on the USB 3 half
of the hub. It stopped in its last round, because the AR0234 gave too many frames. The part F1 has only that camera. The night is
T-UNX-170. The numbers come from
`uv run python decisions/scripts/read_usb_reservations.py <results>.jsonl`
([the script](../scripts/read_usb_reservations.py)). The raw files are not in git.

The reservation of a camera was the same in each start: OV9281 184.3 Mbit/s (alternate setting 10), C922 127.0 Mbit/s (9). In the
night, the C930e had 196.6 Mbit/s and the camera in the laptop 195.8 Mbit/s, each on a port of its own.

| USB 2 cameras behind the hub | Mbit/s together | Hub test: requests | Night: starts |
|---|---|---|---|
| OV9281 and C922 | 311.3 | 39 of 39 ran | 8 of 8 ran, one for 30 min and one for 5 min |
| Two OV9281 | 368.6 | 0 of 6 ran: `ENOSPC` for the second | not tried |
| Two OV9281 and the C922 | 495.6 | 0 of 25 ran: `ENOSPC` for one OV9281 | not tried |

- "39 requests" counts each request that ended with the two cameras running, also when it asked for the third camera.
- The orders: C1 to C6, two rounds each. Two cameras ran at the end of each of the 12 rounds. The refused camera was the second
  OV9281 of the order.
- The closes: no close of the hub test needed a try of
  [4.3.10](../../specs/unix-capture.md#4310-usb-bandwidth-that-a-stopped-camera-keeps-4wzx-11). In the night, 22 of the 187 closes of a
  camera made one try, and none made two. No reservation stayed.

## Not repeated

- Do not take the sum of all USB 2 cameras of the computer for the limit. Group them by the port of the computer first.

# 02X7 — The name of the program that uses a camera, on the screen only

**Status:** proposed, 2026-12-24 (the lane `dom/linux-ui-texts`). The user decided the rule of item 1 (Q53, 2026-12-23, and Q85,
2026-12-24) and the text of item 3 (Q97, 2026-12-24: "Q97 yes. It would be nice to capitalize the process name correctly, but if we
only get the lowercase name from the os, ok"), and the text of item 11 (Q99, 2026-12-24). The supervisor relayed the answers. The rest is the choice of the agent.

## Decision

1. **Linux and Windows** show the name of the program that uses a camera on the screen only. The name never goes into a log, a recording
   or a report (Q53, Q85).
2. **Linux is built.** Windows is not built. macOS does not change.
3. **The text** of the camera row, the tile and the USB pop-up: "In use by {{program}}. Close that program, then retry." With no name,
   the text of before stays.
4. **The name takes its own way.** The screen asks `GET /skellycam/camera/holders` when a camera fails as `camera-in-use`, and
   after each retry. The
   server looks, answers and keeps nothing. The name is in no failure object, status, queue, `app_state`, log line, URL or file. The UI
   keeps it in the state of a component, not in the store.
5. **The start text has no name.** Each place of that text is a log, the log panel or an API answer that repeats a log line.
6. **Only an `EBUSY` gives a look.** The other failure with the code `camera-in-use` (the camera mode changed during the start) gives none.
   A recording gives none.
7. **A program has a name only when it holds the node open and maps it.** A stream maps its buffers. A program that only holds the
   node open does not use the camera. PipeWire and WirePlumber give no name, because a person does not close them.
8. **SkellyCam and FreeMoCap** get their own names, also for their camera processes, which are Python processes. A process of this
   server gives no name.
9. **The name** is the `Name` of the one visible desktop entry that starts the program, as the user wishes (Q97): "OBS Studio" for
   `obs`. Else it is `comm`, or the file name of the program when the kernel cut `comm`, with no change of the case. Characters that do not print go out, and the limit
   is 40 characters.
10. **Only our own screen and a local program get an answer.** The CORS rule of the server lets each web page read it. The route checks
    `Origin` and `Host`. The origin `null` gets no name, because a sandboxed web page has it.
11. **A camera process whose SkellyCam server ended** gives the text "Still closing from before. Wait a moment, then retry." The name
    of the frame ring that it maps has the process ID of its server. It ends by itself after the lost heartbeat (10 s) and the end
    of its take. Another SkellyCam that lives keeps "In use by SkellyCam. Close that program, then retry."
12. **Certify** (`probe:camera-holders`) reports only yes or no to "a system camera service holds the camera", never a name.

The rules in full are in [`specs/unix-capture.md`](../../specs/unix-capture.md) 4.13.1 item 4.

## Reason

- A name that never enters a failure needs no filter at each log, file and report. One forgotten filter is a leak.
- The look does not make the failure late: the text shows at once, and the name comes after it.
- A wrong name makes a person close the wrong program. No name is better than a guess.

## Consequences

- A program of another user, a program that reads frames with no mapping (`read()` or DMABUF), and a camera that a program uses through
  PipeWire give no name.
- A Python program has the name of its interpreter, for example "python3".
- A host of `@skellycam/cameras` must give `cameraHolders` to show a name. FreeMoCap does not give it yet.

## Evidence

- T-UNX-210 to T-UNX-219, T-REQ-280 and T-REQ-281. T-UNX-217 finds a real second process that maps a file.
- `[NV]`: a camera that a real program streams.

## Alternatives rejected

- The name in the reason of the failure: the reason goes into the log, `app_state`, the manifest and the certify report.
- The name in a field of the status: a later change can write the status to a file.
- Each program that holds the node open: a desktop program can hold a node with no use.
- A table of program names in the code: it is never complete, and it becomes old.
- A capital letter at the start of each name: a guess gives "Obs".
- The command line as the name: it can hold a path or private text.
- The parent process as the sign of item 11: a process with no parent can go to a user service, not only to process 1.

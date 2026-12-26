# PYJ0 — The screen stays on during a recording

**Status:** proposed, 2026-12-24 (the lane `dom/screen-on-while-recording`). The user decided the rule of item 1 (Q102,
2026-12-24: "Q102 yes") and the text of item 7 (Q103, 2026-12-24: "yes"). The supervisor relayed the answers. The rest is the
choice of the agent.

## Decision

1. **During a recording, SkellyCam keeps the screen on and the computer unlocked.** After the recording, the settings of the
   person apply again (Q102).
2. **The Electron app does it**, with `powerSaveBlocker` and the type `prevent-display-sleep`. The Python server does not.
3. **The live state of the server starts and ends the block**, not only the record button.
4. **A crash of the page, a close of the window and a lost connection end the block.** A dropped connection ends it at the
   first retry that fails. A later connect starts it again. When the store and the last live state differ for about 3 s,
   the store takes the value of the live state.
5. **The function is in `@skellycam/cameras/main`**, so that FreeMoCap can import it. It takes the blocker as a parameter.
6. **The app shows no text**: no warning for a lock by the person, a closed lid, a screen that is off at the start, or a
   preview.
7. **The docs page "Beginner Tutorial" says** (Q103): "While SkellyCam records, the screen stays on and the computer does not lock by
   itself. If you lock it yourself or close the lid, images can arrive late." The three translations do not have the text yet.

The rules in full are in [`specs/recorder.md`](../../specs/recorder.md) 9.5.

## Reason

- Images came late in all cameras at one moment while the screen was off (Evidence).
- Electron has the block for Windows, macOS and Linux. The server would need its own code for each system.
- The live state also shows a recording that the API or another client started.

## Consequences

- The computer stays unlocked during a long recording. The user accepted this (Q102).
- A recording through the API alone has no block, and FreeMoCap has none until it uses the export.
- When a page hangs without a crash at the end of a recording, the block stays until the page answers or the window closes. The
  main process does not get the live state. The block also stays while a server is frozen with its socket open.
- Electron does not report a refused block:
  [`start` returns a number and `isStarted` reads its own list](https://github.com/electron/electron/blob/f3d1a2f654d6e7ccdbc5ccdd022b147fa05f064e/shell/browser/api/electron_api_power_save_blocker.cc#L124-L139).

## Evidence

- **Measured** on 2026-12-24 on one laptop ([ADR-Y9XC](Y9XC-the-long-fast-runs.md)): images came late in at least three cameras at one
  moment only in the time with the screen off. In one recording there were 96 such moments in 14 minutes with the screen off, and none
  in the 7 minutes after it came on. In another there were none in 3 minutes with the screen on, and 10 in the 9.5 minutes after it
  went off. The numbers and the script are in [the evidence of Y9XC](../evidence/Y9XC-long-runs.md#the-screen-of-the-laptop).
- **Measured, the real block** on 2026-12-24, on the same laptop (Ubuntu, GNOME on Wayland; the screen goes off after 900 s without
  input, and the computer then locks at once), at the commit `82b767a7`. One run of 18 min: four cameras at 720p30, the recording
  started through the API, the window of the app connected. `IsInhibited(8)` of the session manager was false before the start, true
  2 s after the start, and false 1 s after the stop. The screen stayed on, at the same brightness and unlocked, with up to 1211 s
  without input. After the recording, with no input, the computer locked at 911 s and the screen went off at 916 s of idle time.
  The scripts are [`watch_screen_in_recording.sh`](../scripts/watch_screen_in_recording.sh) and
  [`screen_check_api.py`](../scripts/screen_check_api.py).
- **Supposed, not measured:** the computer saves more power while the screen is off.
- **GNOME, code reading.** Chromium 156.0.8078.100, which Electron 45.3.4 uses, asks the session manager of GNOME for
  ["the session is not idle"](https://github.com/chromium/chromium/blob/46876a0c2df3492ed67a8846950ba6d37170b58c/services/device/wake_lock/power_save_blocker/power_save_blocker_linux.cc#L94-L101).
  GNOME then [removes its timers for the dimming and the sleep](https://github.com/GNOME/gnome-settings-daemon/blob/ec681847221cf44e658363b9d8137b4cbae7b321/plugins/power/gsd-power-manager.c#L2050-L2065),
  and [the session does not become idle](https://github.com/GNOME/gnome-session/blob/cd403186acf6f0ca866d014fd76f6456b4f46884/gnome-session/gsm-manager.c#L757-L765).
  The [fade and the lock start only from "idle"](https://github.com/GNOME/gnome-shell/blob/e0fdc4c13250e9a9b8ea9594c83925274f4a5dca/js/ui/screenShield.js#L242-L274).
  After the block, [the idle time starts from zero](https://github.com/GNOME/mutter/blob/8e9bb806da4a6a4fc87aa4a481b228dba6735cbd/src/backends/meta-idle-monitor.c#L168-L178).
- **Windows:** the display stays on with no input of the person [@powerSetRequest]. The page says nothing about the automatic lock.
- **macOS:** the block
  ["prevents the display from dimming automatically"](https://github.com/apple-oss-distributions/IOKitUser/blob/323ead896d04424f87184d8f6ff0cce811aab106/pwr_mgt.subproj/IOPMLib.h#L295-L314).
  A closed lid still turns it off.
- **Windows 11, one run, 2026-12-25:** `createKeepScreenOn` with the real `powerSaveBlocker` of Electron 45.3.4. A second process
  read the execution state of the system with `CallNtPowerInformation`. The display request came at `true` and went at `false`. The run
  did not wait for the screen time-out.
- `[NV]`: the automatic lock of Windows. macOS. Other Linux desktops.
- T-APP-07 to T-APP-11, with fake blockers.

## Alternatives rejected

- The Python server holds the block: it covers the API alone, but it needs its own code for each system.
- Only the record button starts the block: a recording of another client then has none.
- The main process reads the state of the server itself, to end the block when the page hangs: a second reader of the server
  for a rare case.

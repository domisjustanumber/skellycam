# 51AH — Choices of the camera-name filter lane

**Status:** proposed, 2026-12-04 (agent of the lane `dom/name-filter`, Q1197).

## Decision

The user decided Q1197 ([ADR-XM55](XM55-decision-of-the-user-build-the-camera-name-filter-next.md)). The rule of
[`specs/certify.md`](../../specs/certify.md) 9.4 is built. The agent chose these points:

1. **Step 8 also reads the text after step 2.** Step 3 turns `<`, `\`, `@` and `~` into spaces, so the patterns of
   the contract cannot find a path, an email or `<` in the result. T-CERT-94 needs `Cam <x>` refused, and
   [ADR-M7JC](M7JC-choices-of-the-any-language-camera-name-and-the-usb-capability.md) item 2 says that the pattern
   tests refuse each path and email form.
2. **More patterns in step 8:** a device path (`/dev/`, `/mnt/`, `/media/`, `/Volumes/`, `/users/`, `/run/`,
   `/tmp/`, `/var/`, `/private/`, `/proc/`, `/sys/`, any case), a Windows device instance id (`USB\`, `PCI\`, `HID\`,
   `SWD\`, `ROOT\`, `ACPI\`, `USBSTOR\`, `VID_vvvv`) and a location path (`PCIROOT(`, `USBROOT(`, `ACPI(`).
3. **The spaces are joined again** and removed at the ends after steps 5, 6 and 7.
4. **A word of steps 9 and 10** is a run of letters, marks and numbers. Rule 2 keeps its word (a run of letters or a
   run of digits). Thus `HD Camera A1` keeps the user name `a` out, as T-CERT-94 needs.
5. **The firmware text.** Windows: `DEVPKEY_Device_BusReportedDeviceDesc` of the USB device; for an interface of a
   composite device (`&MI_` in the link) the node is its parent. Linux: the file `product` of the first folder above
   the video interface that has `idProduct`. macOS: `USB Product Name` of the `IOUSBHostDevice` with the location ID
   of the unique ID. A text that cannot be read gives `Camera vvvv:pppp`. The code is
   `usb_connection.usb_product_text`, beside `usb_link`.
6. **One place.** `catalog.camera_name` gives each name. The OpenCV block first tests the Apple words in the name of
   the detection (10.8), then applies the same rules. `kind` `phone` comes from the class text of the name.
7. **The record key** is the raw display name (2.5). All cameras with no USB id are one model
   (`nousb-nousb`), so the record writes one row for each raw name, each with the item of that model (T-CERT-127).
8. **The test seam** is `catalog.firmware_text`. An autouse fixture of the certify tests gives the detection name of
   a fake as its firmware text, so no test reads a real device.
9. **The list of known cameras** loads one time. Its checker is in the test (T-CERT-100). `pyproject.toml` ships the
   file as package data.
10. **Not built:** `name_usb` and `details.cameras` (T-CERT-95), which are the rest of step 8 of 3.6.7, and
    T-CERT-146, which needs the file of the contract in the tests.

## Reason

1. The literal order lets `C:\Users\<name>`, `<name>@example.com` and `\\?\usb#...` text through as plain words.
2. 9.4 forbids a device path, a device instance id and a location path in the report; the patterns of the contract
   miss these forms.
3. A name has no double space and no space at an end.
4. The rule of 9.4 needs `A1` to be one word for the user name `a`.
5. The iProduct string is on the USB device, not on its interface.
6. One function cannot give two names for one camera.
7. The fixed text `Camera (no USB id)` would put each such camera in one row (2.5).
8. The conftest already fakes each other read of the system.
9. Without package data, setuptools does not ship a JSON file.
10. `details.cameras` is a separate, larger build.

## Consequences

- A row of an earlier run keyed `nousb:<cleaned name>` matches only when the cleaned name was the raw name. Else
  that camera counts as unchecked one time. 2.5 has no migration, and the old row stays in the file.
- Limits of 9.4 that stay: the name of a person who is not the user of the run; a serial under 8 characters or with
  a separator; a user name of 1 or 2 code points inside a run of a script with no spaces; a possessive with `’`
  (step 3 makes it a space before step 5). A Japanese text that mixes kana and kanji in one word is refused.
- The firmware text is not verified on a camera: the lane opened no camera and read no real device [NV].

## Alternatives rejected

- The filter on the display name of the OS: 9.4 forbids it.
- A refusal of a separated serial: 9.4 step 6 defines the serial, and the rule would remove model names.

## Open work

[open-work.md](../open-work.md)

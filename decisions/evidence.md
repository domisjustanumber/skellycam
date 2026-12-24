# Decision log: evidence entries

<!-- kit:evidence-intro -->
These entries are `evidence`: measurements. They are not in the read path. Scan these rows before
you make a measurement, and read the entries that apply ([Rules](README.md#rules)). An entry that an
accepted entry uses, or that a later measurement replaces, is in [historical.md](historical.md).
<!-- /kit -->

### Evidence

| # | Decision | Status |
|---|----------|--------|
| [ETJ1](entries/ETJ1-measurements-m5-to-m7-of-the-bgr-ring.md) | Measurements M5 to M7 of the BGR ring: CRC-32 cost, decode thread CPU and skip rate, capture jitter and the GIL (Windows) | evidence |
| [953T](entries/953T-r11-measurements-after-the-review-fixes.md) | R11 measurements again after the review fixes and D1; the kill window that loses a second frame | evidence |
| [P1J7](entries/P1J7-the-usb-2-bandwidth-of-one-port-on-the-hub-test.md) | One USB 2 port of the laptop holds 311 and refuses 369 Mbit/s of reserved bandwidth; the start order does not change how many cameras run | evidence |
| [Y81B](entries/Y81B-the-line-of-the-camera-clock-stays.md) | The line of the camera clock on Linux stays (Q89): a blend, a line from refused pairs, a robust first line and a backward check were not better on saved runs | evidence |

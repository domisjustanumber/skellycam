# GigE Vision capture specification (SkellyVision bridge)

Status: draft 2, 2026-12-23. The decisions of the user that bind it are in
[ADR-6DBD](../decisions/entries/6DBD-decisions-of-the-user-for-gige-capture.md). Draft 2 follows the newer bridge spec ([ADR-XD5D](../decisions/entries/XD5D-choices-of-the-gige-receiver-update.md),
proposed). The interface of the bridge is
section 10 of the bridge spec `specs/phase1-bridge.md` and the receiver brief `docs/skellycam-receiver-brief.md` of
the repository `domisjustanumber/skellyvision`. When this spec and the bridge spec do not agree, the bridge spec is
correct, and the difference goes to the user.

## 0. How to read this spec

Marks:

- **[U n]**: item n of [ADR-6DBD](../decisions/entries/6DBD-decisions-of-the-user-for-gige-capture.md), a decision
  of the user.
- **[A]**: a choice of the agent in this draft. Section 12.4 lists each one.
- **[ring x.y]**: section x.y of [`frame-ring.md`](frame-ring.md). **[W x.y]**: section x.y of
  [`windows-capture.md`](windows-capture.md). **[req x.y]**: section x.y of
  [`camera-requests.md`](camera-requests.md).
- **[NV]**: a fact that is not verified on a real bridge or a real network. Section 12.2 lists each one.

Terms:

- **Device**: one GigE Vision device on one IPv4 address. The bridge is one device.
- **Source**: one camera of a device. Source i sends on stream channel i [U 2].
- **Broker**: the part of the server process that holds the control channel of each device (section 3).
- **GigE source**: the `CaptureSource` of one source, in its camera process (section 5).
- **Tick**: one unit of the device clock. `GevTimestampTickFrequency` gives the ticks in one second.

## 1. Scope

### 1.1 In scope (first PR) [U 9]

1. Discovery of devices, opt-in, and a device at an IP address that the user types [U 7].
2. One camera in the camera list for each source of a device.
3. The broker: control privilege, heartbeat, the configuration of each source, the packet size test, the
   destination of each stream channel, the clock sync and the release of control.
4. The GigE source: reception of JPEG frames with resend of lost packets, the chunk data of each frame, the time
   stamps, the counts of lost frames, and the reconnect of a lost source.
5. Mode, exposure and gain of each source, with the controls that USB cameras use.
6. Ring layout version 3: the exposure time and the time stamp source of each frame [U 4, U 5, U 6].
7. Windows, Linux and macOS [U 12]. On macOS, the library has no wheel yet [ADR-4MG4](../decisions/entries/4MG4-decision-of-the-user-on-the-release-of-the-gige-library.md).

### 1.2 Not in scope

- A statistics panel in the UI. It comes in the second PR [U 9]. The first PR gives the counts in the diagnostics.
- H.264 (phase 3 of the bridge). Section 9 keeps the path open.
- Hardware triggers by action commands (phase 2 of the bridge).
- Cameras that send uncompressed pixel formats. Section 9 keeps the path open.
- PTP, multicast and the event channel of the device. The receiver works without them.

## 2. Library

1. SkellyCam uses viva-genicam (Python package `viva_genicam`) for GVCP, GenICam and GVSP [U 13]. It uses the fork of
   the user, branch `agent/jpeg-multistream`, with these additions: JPEG payloads (0x0006 and 0x4006), the choice of
   the stream channel, `listen_stream()`, the control port of a device, and the packet of 3.6 (ADR-0037 of that fork).
2. GitHub Actions of the fork builds the wheels for each system and attaches them to a release of the fork, with
   the SHA-256 of each file. `pyproject.toml` of SkellyCam pins each wheel by its URL, and
   `uv.lock` holds its hash [U 14]. The release has wheels for Windows (x86-64) and Linux (x86-64 and ARM64). It has none
   for macOS: there, `uv sync` installs no library [ADR-4MG4](../decisions/entries/4MG4-decision-of-the-user-on-the-release-of-the-gige-library.md).
3. Each import of `viva_genicam` is inside the GigE modules. A system with no wheel can still run SkellyCam with
   USB cameras. Then the GigE discovery reports that the library is not available, and it shows no camera [A].
4. A PR to the upstream viva-genicam comes only after the replay tests pass and the user says yes [U 16].

## 3. Broker

### 3.1 Place and life

1. The broker lives in the server process [U 2]. It starts at the first discovery or at the first manual address.
   It ends at the shutdown of the server.
2. The broker holds one `viva_genicam.Camera` for each device that a camera group uses. It opens it with exclusive
   control. Its heartbeat keeps the control.
3. The camera processes talk to the broker over a `multiprocessing.connection.Listener` on `127.0.0.1`, on a port
   that the system chooses, with a random key of 32 bytes [A]. The server puts the address and the key in the
   environment of each camera process that it starts (`SKELLYCAM_GIGE_BROKER`). `SKELLYCAM_GIGE_CAMERAS` gives the
   camera ID of each source that a detection found. An ID stays in it until the broker ends, also after its device is
   lost [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).
4. Each call to the broker has a time limit of 5 s, as `BOUNDED_CALL_LIMIT_S` [A]. The connection with its key
   exchange has the same limit. The broker does each key exchange in the thread of its connection, so a client that
   does not answer holds no other client [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

### 3.2 Calls

| Call | From | Does |
|---|---|---|
| `open(camera_id, request)` | GigE source | sets the mode, the controls and the chunks of the source; runs the packet size test; answers the opened mode, the packet size, the tick frequency and the chunk map |
| `start(camera_id, stream_port)` | GigE source | writes the destination of the stream channel; starts the acquisition of the source; answers the clock fit |
| `set_controls(camera_id, changes)` | GigE source | sets exposure and gain (section 7); answers the control state |
| `fit(camera_id)` | GigE source | answers the newest clock fit of the device (section 6) |
| `status(camera_id)` | GigE source | answers `streaming`, `lost` or `device-lost` (section 5.3) |
| `close(camera_id)` | GigE source | stops the acquisition of the source; writes port 0 to its stream channel |
| `diagnostics(camera_id)` | GigE source | answers the broker keys of section 10 |

`fit` and `diagnostics` ask the device nothing and wait for no other call. A lost control packet holds each other call
of the device for up to some seconds [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

A failure of a call answers a `CaptureFailure` with a stage, a reason and a code of unix-capture.md 4.6.3: `not-found`
(no source has the camera ID), `camera-in-use` (the device refused control), `no-mode` (the device refused the mode),
`control-failed`, `open-failed`, `device-removed` and `hung` (no answer in the time limit) [A].

### 3.3 Configuration of a source at open

The broker does these steps in this order. Each step selects the source first with `SourceSelector` [A].

1. Mode: when the device has `BridgeVideoMode`, set the entry that has the width, height and frame rate of the
   request. Else set `Width`, `Height` and `AcquisitionFrameRate`. A mode that the device refuses gives the failure
   `no-mode`.
2. Exposure and gain: section 7.
3. Chunks: `ChunkModeActive` true, then `ChunkEnable` true for each of `ChunkTimestamp`, `ChunkExposureTime`,
   `ChunkGain` and `ChunkBridgeTimestampSource` that the XML has. A chunk that the XML does not have is left out.
4. Packet size: section 3.4. The call `open` ends here. The GigE source binds its socket with this packet size and
   calls `start`, which does steps 5 and 6 [A].
5. Destination: `GevStreamChannelSelector` i, then `GevSCDA` (the host address that reaches the device),
   `GevSCPHostPort` (the port of the GigE source) and `GevSCPD` 0.
6. `AcquisitionStart` for the source.

The chunk map: the broker reads the XML of the device one time. For each chunk feature, it keeps the chunk ID of its
port, its address, its length, its kind (integer or float) and its byte order. The GigE source reads the values of
the chunk data of each frame with this map. The receiver does not hard-code a chunk ID [A].

### 3.4 Packet size test

1. The broker uses the packet size test of viva-genicam (`auto_packet_size`). It starts at the largest packet that
   the MTU of the host interface allows. The device sends test packets with the do-not-fragment bit set, and the
   test lowers the size by bisection until a test packet arrives. The test runs on a short stream of the same channel
   in the broker, before the destination of step 5 is written.
2. The packet size of each source is in the diagnostics (`gige_packet_size`).
3. The test holds each other control call of the device for up to 3.3 s. So the broker does it one time while it holds
   control of the device, at the open of the first source. It writes the result to the channel of each later source
   [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md). A test that gives an error runs again at the next open, and then a source that streams can lose
   frames.

### 3.5 Release

1. At the close of the last source of a device, the broker stops the heartbeat and releases control. A source counts as
   open from its `open`, before its `start`.
2. At the shutdown of the server, after the close of the camera groups, the broker stops each acquisition and releases
   each device. The shutdown waits for this for 3 s at the most [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).
3. When the server ends hard, the device drops the control after its heartbeat time-out.
4. When the connection of a camera process ends with no `close`, the broker closes each source that this connection
   opened. A source that a newer connection opened again stays open, also after a late `start` or `close` of the old one [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

### 3.6 Packet that opens the firewall

A stateful firewall on the receiver drops a stream that no program on it asked for. So the receiver first sends one UDP
packet from each stream socket to the port in `GevSCSP`, the port that the channel sends from [ADR-XD5D](../decisions/entries/XD5D-choices-of-the-gige-receiver-update.md).

1. The packet size test (3.4): viva-genicam sends the packet before the first test packet.
2. The stream: the broker reads `GevSCSP` at the open and gives it to the GigE source, which gives it to
   `listen_stream`. The packet goes out when the socket opens, before `start`.
3. A device that has no `GevSCSP`, or gives 0, gets no packet.

## 4. Discovery and identity

### 4.1 Discovery [U 7]

1. Discovery of GigE devices is off by default. A setting turns it on. When it is on, each camera detection also
   sends a GVCP discovery on each interface.
2. The user can type the IPv4 address of a device. The server keeps the list of typed addresses. Each detection asks
   each address with a unicast discovery.
3. Discovery of a device reads `SourceCount` and, for each source, its mode list. Each source becomes one
   `CameraDeviceInfo`. A source whose `BridgeCameraStatus` is `Absent` gives no camera: the bridge keeps the channel
   of a missing camera, and the next detection after its return shows it [ADR-XD5D](../decisions/entries/XD5D-choices-of-the-gige-receiver-update.md).
4. The settings: the environment variable `SKELLYCAM_GIGE_DISCOVERY` (`1`, `true`, `yes` or `on`) turns the
   discovery on. `SKELLYCAM_GIGE_ADDRESSES` gives the typed addresses, as `ip` or `ip:port`, with a comma between
   them. The port is the GVCP port of the device, 3956 when it is not given. `GET /camera/gige/settings` answers the
   settings and whether the library is available. `POST /camera/gige/settings` turns the discovery on or off and adds
   or removes typed addresses. The server does not keep a change after it stops [A].
5. A detection asks each typed address and, when the discovery is on, sends the broadcast. A device that does not
   answer in 500 ms gives no camera. A device whose sources cannot be read gives no camera, and the other devices
   still give theirs [A]. A detection of a known device and an open of its sources wait for each other: the detection
   takes the control of an idle device for a short time.
6. Certify does not use the GigE discovery: certify checks USB cameras only [A].
7. A camera process makes a GigE source when `SKELLYCAM_GIGE_CAMERAS` (3.1) holds its camera ID, and else a USB source.
   So a USB camera never waits for the broker. A GigE camera whose broker does not answer fails at its open. It never
   opens as a USB camera [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

### 4.2 Camera of a source [U 8]

| Field | Value |
|---|---|
| `backend` | `"gige"` |
| `path` | `gige/<serial>/<i>`: the serial number of the device and the number of the source |
| `camera_id` | the 4-hex digest of `path`, as for each other camera with a path |
| `name` | the model name of the device and `source <i>` |
| `id_source` | `"serial"` |
| `supported_modes` | the modes of the mode list of the source (section 4.3) |
| `usb_link` | `"unknown"` |
| `index` | 1000 and up, in the order of the detection: a GigE camera has no OpenCV index [A] |

A device with no serial number uses its MAC address in the path [A].

The `start_failure` text ([`camera-requests.md`](camera-requests.md) 1.5) is about USB, and the device list that it reads
has no GigE camera. Thus it leaves out each GigE camera, also a failed one, whose failure keeps its own reason
[ADR-XD5D](../decisions/entries/XD5D-choices-of-the-gige-receiver-update.md).

### 4.3 Modes

The bridge gives the modes of a source in `BridgeModeList`, as `WxH@fps,fps;WxH@fps`. Each pair of a size and a
frame rate becomes one mode with the format `MJPG`. A device with no `BridgeModeList` gives one mode: the current
`Width`, `Height` and `AcquisitionFrameRate` [A].

## 5. GigE source

### 5.1 Open

1. The GigE source calls `open` of the broker. The answer has the opened mode and the packet size.
2. It binds its stream socket with `viva_genicam.listen_stream()`: the packet size of step 1, port 0, the address of
   the device as the only source of datagrams, resend on, the stream channel of the source, and the control port of
   the device. The receiver puts each packet at its place in the frame with the packet size, so the size must be the
   size of the device [A].
3. On Windows it asks for a receive buffer of 64 MiB [U 12]. On Linux and macOS it asks for 16 MiB. The OS can give
   less. The size that the OS gave is in the diagnostics [A] [NV].
4. It calls `start` of the broker with the port of its socket. It answers the opened mode of step 1.

### 5.2 Read

A thread of the GigE source takes each frame from the stream. For each frame:

1. `arrival_ns` is `perf_counter_ns()` when the frame comes out of the stream.
2. `payload` is the JPEG bytes. `format` is `MJPG`.
3. `source_frame_number` is the block ID.
4. `discontinuity` is true when the block ID is not the block ID of the frame before plus one. The difference minus
   one adds to `gige_frames_lost`.
5. `sample_ns`, `exposure_us` and `ts_source`: section 6.4.
6. The frame goes to the waiting place [W 4.3].
7. A frame whose payload type is not JPEG ends the camera with the failure `no-native-jpeg` (section 9).
8. An error in the thread ends the camera with a failure that gives the error.

This thread and the camera loop call the broker for nothing while the camera streams. A second thread with its own
connection asks for the fit, the diagnostics and the status [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

The stream gives only complete frames. A frame that is not complete after the resends is lost, and it shows as a gap
of the block IDs.

### 5.3 Lost source and reconnect

1. When no frame comes for 1 s, the GigE source asks the broker for the status of the source (`BridgeCameraStatus` when
   the XML has it), and again each 0.5 s, because the bridge can start its camera again. At 2 s with no frame it gives the failure, before the camera loop gives its `stalled` [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).
2. A source that the bridge reports as lost gives the failure `device-removed` with the fact `gige_lost: "source"`. The
   camera process then follows the reconnect of each other camera [W 11]. The other sources of the device continue.
3. A device that does not answer, or has not answered at 2 s, gives the failure `device-removed` with the fact
   `gige_lost: "device"`. The broker drops the device. The next detection finds it again. A broker that is gone gives
   the same failure.
   An open that waits for a dropped device, or for a broker that stops, fails and takes no control.
4. A source that the bridge reports as `Streaming` or `Ready`, with no frame, gives the `stalled` of the camera loop. The
   bridge reports `Ready` until its camera started.
5. When the source is `Ready`, the broker also writes a value of the stream channel that is there already. A refused
   write shows that the control is lost, for example after a restart of the bridge. The broker then releases the device
   and keeps it, so the next open takes the control again. The failure is as in item 3.
6. An error of the status of one source, from a device that answers, gives item 2 for this source only.

## 6. Time

### 6.1 Clock

Each time stamp of a GigE frame is on the clock of `time.perf_counter_ns()`, as for each other camera [U 3], [U 15].

### 6.2 Latch samples

1. One sample: `t0 = perf_counter_ns()`; execute `TimestampLatch` (or `GevTimestampControlLatch`); `t1 =
   perf_counter_ns()` at the acknowledge; read `TimestampLatchValue` (or `GevTimestampValue`).
2. The sample is the pair (device ticks, `(t0 + t1) / 2`) with the round trip `t1 - t0`.
3. A burst is 20 samples, 5 ms apart. The broker keeps the 5 samples of the burst with the shortest round trip [A].
4. The broker takes one burst at the first open of a source of the device, and then one burst each 2 s [A].
5. The first latch that fails ends its burst. One thread takes the bursts of all devices, so a silent device must not
   hold it [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

### 6.3 Fit

1. The broker fits `host_ns = y0 + b x (device_ns - x0)` by least squares over the samples that it kept in the last
   60 s [A]. `device_ns` is the ticks converted with the tick frequency. `x0` and `y0` are the means of the window.
2. While the kept samples span less than 10 s of host time, `b` is 1 [A]. Over a short span the jitter of the
   round trips moves a free slope more than the drift of a crystal does.
3. Each fit has its residuals (the median and the largest absolute value, in ns) and the round trips of its samples
   (the median and the largest). They are in the diagnostics (section 10).
4. The GigE source asks for the newest fit each 1 s. A fit is a small tuple of numbers.
5. A burst shows a jump of the device clock when its median distance from the fit is more than 1 ms, plus the median
   round trips of the burst and of the fit, plus 500 ppm of the time since the last sample. Then the broker forgets the
   older samples, starts a new fit, writes a warning to the log and counts the jump (`gige_clock_jumps`). A burst with a
   jump inside it is not used [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

### 6.4 Time stamps of a frame

1. `sample_ns` is the device time stamp of the frame (the chunk `ChunkTimestamp`, else the time stamp of the leader)
   converted with the fit: the start of the exposure [U 3].
2. `exposure_us` is the value of the chunk `ChunkExposureTime`, rounded to a whole µs. It is 0 when the frame has no such
   chunk, or a value that is not a number, is negative or does not fit in the u32 of the ring.
3. `ts_source` is the time stamp source of the frame for the ring (section 8.2). It is the chunk
   `ChunkBridgeTimestampSource` plus one, or 1 when the frame has a device time stamp and no such chunk [A]. A chunk
   value that 8.2 does not know gives 0.
4. Mid-exposure is `sample_ns + exposure_us x 500`. A reader computes it from the ring (section 8).
5. A frame that comes before the first fit gives `sample_ns` = `NO_SAMPLE_NS` [ring 3.4].
6. A `sample_ns` more than 5 ms after the arrival of the frame, or more than 2 s before it, cannot be true. The frame
   gives `NO_SAMPLE_NS`, and `gige_samples_rejected` counts it [ADR-W85D](../decisions/entries/W85D-choices-of-the-gige-receiver-review-fixes.md).

### 6.5 Record of the sync

1. The sync method is `timestamp-latch`, also when the device has PTP. The broker takes the bursts while a source of
   the device is open.
2. The estimated error is half of the median round trip plus the median residual of the fit. The latch is at an unknown
   place in the round trip, so half of it is the largest error of one sample [ADR-XD5D](../decisions/entries/XD5D-choices-of-the-gige-receiver-update.md).
3. When the XML has `PtpDataSetLatch`, `PtpStatus` and `PtpServoStatus`, the broker reads them after each burst. It
   executes `PtpDataSetLatch` first. It keeps the host time of each change of `PtpServoStatus` from `Locked` to another
   value, and it sees a loss at most one burst period late.
4. The broker never writes `PtpEnable`.

## 7. Exposure and gain

1. `CameraConfig.exposure` is an integer on a log2 scale of seconds, as for each other camera [req 1.3]. The GigE
   source sets `ExposureTime` to `round(1e6 x 2^exposure)` µs. It reads it back the same way, rounded to the nearest
   integer of the scale [A].
2. `exposure_range()` gives the range of `ExposureTime` on this scale: the ceiling of the log2 of the minimum, the
   floor of the log2 of the maximum, and a step of 1.
3. Auto exposure maps to `ExposureAuto` `Continuous`. A manual value sets `ExposureAuto` `Off` first.
4. `CameraConfig.gain` maps to `Gain`, rounded to an integer.
5. Focus and white balance are not present. `takes_focus_gain` is true. The control state gives `present` false
   for each control that the XML does not have.
6. The broker changes no control of a source at its close, and it saves no value to restore [A]. The bridge keeps no
   setting after it restarts.

## 8. Ring and recorder

### 8.1 Slot header (layout version 3) [U 4, U 6]

Bytes 56 to 59 of the slot header become `exposure_us`, u32: the exposure time of the frame in µs, or 0 when it is not
known. `layout_version` becomes 3 [ring 3.9]. A BGR slot copies it from its JPEG frame.

### 8.2 Time stamp source flags [U 5]

Bits 6 to 8 of `flags` hold `ts_source`, a 3-bit field. It is not an error. [U 5] gave two bits; the bridge then added
the source 3, "CSI frame start", which needs a third bit [ADR-XD5D](../decisions/entries/XD5D-choices-of-the-gige-receiver-update.md).

| Value | Meaning |
|---|---|
| 0 | not given: each camera that is not GigE |
| 1 | the device recovered the time stamp from the clock of the camera |
| 2 | the device used the time of the first packet of the camera frame (less accurate) |
| 3 | auto exposure was on: the time stamp is as for 1, and `exposure_us` is the last value that the device set |
| 4 | the frame start of a CSI camera |

A BGR slot copies the field from its JPEG frame.

### 8.3 Sidecar column

The decision adds a column `mid_exposure_ns` to the sidecar CSV of a recording [U 6]. The format of the sidecar
belongs to skellyspecs. The column waits for a new version of that format (section 12.1). Until then, a reader
computes mid-exposure from `sample_ns` and the ring.

## 9. Paths kept open

1. H.264: the GigE source takes the format of the frame from the payload type. A frame of payload type 0x0008 has
   the format `H264`. Until phase 3, item 2 refuses it.
2. Uncompressed formats: a source whose `ImageCompressionMode` is not JPEG gives frames of payload type 0x0001. The
   GigE source can give them as an array with the format of their pixel format. The first PR refuses each frame that is
   not JPEG with the failure `no-native-jpeg`.
3. Triggers: the broker holds the only control channel of the device, so action commands go through it.

## 10. Diagnostics

The GigE source fills the source keys of [W 4.6] that apply (`backend` is `gige`; `granted_*`, `frames`,
`sequence_gaps`, `sequence_lost`, `discontinuity_flags`, `t_open_ms`, `t_first_frame_ms`). It adds these keys:

| Key | Meaning |
|---|---|
| `gige_device` | model name and serial number |
| `gige_source` | number of the source |
| `gige_packet_size` | packet size after the test |
| `gige_rcvbuf_bytes` | receive buffer that the OS gave |
| `gige_frames_lost` | the sum of the gaps of the block IDs |
| `gige_resend_requested`, `gige_resend_recovered`, `gige_frames_incomplete` | from the stream statistics |
| `gige_ts_source_counts` | the count of frames for each value of `ts_source` |
| `gige_fit_residual_p50_ns`, `gige_fit_residual_max_ns` | section 6.3 |
| `gige_rtt_p50_ns`, `gige_rtt_max_ns` | section 6.3 |
| `gige_sync_method`, `gige_sync_error_ns` | section 6.5 |
| `gige_clock_jumps` | section 6.3 item 5 |
| `gige_samples_rejected` | section 6.4 item 6 |
| `gige_ptp_status`, `gige_ptp_locked`, `gige_ptp_losses`, `gige_ptp_lost_ns` | section 6.5 item 3, only for a device with PTP. The last one holds the newest 100 host times |
| `gige_bridge_frames_dropped` | `BridgeFramesDropped` of the source at the last burst, when the XML has it |

## 11. Tests

The tests use a fake GigE device in Python (`skellycam/tests/gige/fake_bridge.py`). It answers GVCP on a port that
the system chooses, on `127.0.0.1`, and sends GVSP JPEG frames with the leader, the chunks and the block IDs of the
bridge. Its registers follow the bridge, and its XML (`skellycam/tests/gige/data/bridge.xml`) is the output of
`gige-bridge xml` for two sources. Its clock is the host clock with an offset that the test sets [A]. A test can
leave out packets or blocks and set the camera status of a source.

| ID | Test |
|---|---|
| T-GIGE-1 | the fit of a set of samples with a known offset and drift gives them back within 1 µs |
| T-GIGE-2 | the fit keeps the 5 samples of shortest round trip of a burst |
| T-GIGE-3 | the chunk map from the XML of the fake gives the chunk ID, address, length and kind of each chunk |
| T-GIGE-4 | the chunk values of a frame read with the map are the values that the fake sent |
| T-GIGE-5 | the mode list `WxH@fps,fps;WxH@fps` gives the modes |
| T-GIGE-6 | the camera of a source has the path, camera ID and backend of 4.2 |
| T-GIGE-7 | a GigE source opens a source of the fake, and the frames have the block IDs as `source_frame_number` |
| T-GIGE-8 | `sample_ns` of each frame is the device time of the fake mapped to the host clock, within 1 ms |
| T-GIGE-9 | `exposure_us` and `ts_source` come from the chunks |
| T-GIGE-10 | a block ID gap gives `discontinuity` and adds to `gige_frames_lost` |
| T-GIGE-11 | two sources of one device stream at the same time, each on its own channel |
| T-GIGE-12 | exposure and gain on the log2 scale set and read back the values of section 7 |
| T-GIGE-13 | the close of a source stops its acquisition and writes port 0; the close of the last source releases control |
| T-GIGE-14 | a ring of layout version 3 keeps `exposure_us` and `ts_source`; the reader refuses a ring of version 2 |
| T-GIGE-15 | discovery is off by default; a typed address finds the fake |
| T-GIGE-16 (local) | the replay program of the bridge sends two sources, and the receiver loses no frame (only on a machine of the user: marker `gige_local`, and `SKELLYCAM_GIGE_BRIDGE` names the program) [A] |
| T-GIGE-17 | a payload packet that the first send leaves out comes back with a packet resend, and no frame is lost |
| T-GIGE-18 | a source that stops with its camera status not Streaming gives `device-removed` with `gige_lost` "source" after 2 s, through the camera loop |
| T-GIGE-19 | the diagnostics give the sync method and the estimated error |
| T-GIGE-20 | a source with the status `Absent` gives no camera, and the other source keeps its number |
| T-GIGE-22 | one packet from the socket of the packet size test and one from the stream socket reach the port in `GevSCSP` |
| T-GIGE-21 | the broker latches the PTP data before each read, never writes `PtpEnable`, and keeps the time of each loss |
| T-GIGE-23 | the close of one source leaves a source that is between `open` and `start` |
| T-GIGE-24 | the end of a connection with no `close` stops its source and releases the device; it leaves a source that a newer connection opened |
| T-GIGE-25 | the stop of the broker, and the shutdown of the server after its camera groups, release the device |
| T-GIGE-26 | on a path that drops large packets, the open of a second source does not stop the first; two opens at the same time both pass |
| T-GIGE-27 | a control call that waits costs no frame and does not hold the diagnostics |
| T-GIGE-28 | a silent device gives `device-removed` with `gige_lost` "device" through the camera loop, and the broker drops it |
| T-GIGE-29 | an exposure that is not a number, negative or too large gives 0; an error in the read thread reaches the camera loop |
| T-GIGE-30 | a frame that is not JPEG gives `no-native-jpeg` |
| T-GIGE-31 | a jump of the device clock starts a new fit; no frame gets a time of the old clock; drift and slow answers are no jump |
| T-GIGE-32 | a silent client holds no other client; a broker that does not answer fails the open in the limit |
| T-GIGE-33 | 24 camera processes can connect at the same time |
| T-GIGE-34 | the settings endpoints change the discovery and refuse a bad address with 422 |
| T-GIGE-35 | the detection of the user and of an apply give the GigE cameras; a take of two of them in real camera processes has `exposure_us` and `ts_source` in the ring |
| T-GIGE-37 | an open that waits for a dropped device or a stopped broker takes no control; a late drop leaves a device that was found again |
| T-GIGE-38 | a lost control gives `gige_lost` "device", and the camera opens again; `Ready` with the control is not lost; an error of one source leaves the others |
| T-GIGE-39 | a detection does not disturb an open |
| T-GIGE-36 | a USB camera never asks the broker; a GigE camera never opens as a USB camera |

## 12. Not built, not verified, weak points

### 12.1 Not built

1. The sidecar column `mid_exposure_ns` (8.3): it waits for a change of the format in skellyspecs.
2. The statistics panel (second PR) [U 9].
3. The bench of 2 x 720p120 and 1 x 1080p120, and the acceptance tests of the brief, section 6: they need the bridge
   and real cameras.
4. The sync record of 6.5 in the files of a take: it is only in the diagnostics.
5. A UI for the discovery settings, and a store that keeps them after a restart (4.1 item 4).
6. The wheel of the library for macOS [ADR-4MG4](../decisions/entries/4MG4-decision-of-the-user-on-the-release-of-the-gige-library.md).

### 12.2 Not verified

1. The receive buffer that Windows and macOS give for a request of 64 MiB and 16 MiB [NV].
2. The accuracy of the clock sync on a real network [NV].
3. The packet size test through a real switch with and without jumbo frames [NV].
4. The wheels of viva-genicam on each system: they come from the CI of the fork [NV].

### 12.3 Weak points

1. One broker in the server process: a hang of a GVCP call blocks each other control call of that device for up to 5 s.
   The frames continue.
2. The GigE source takes the clock fit every 1 s. A frame between two fits uses the older fit.
3. A jump of the device clock back by less than 2 s, or on by less than the age of a frame plus 5 ms, gives wrong times
   until the next fit, for up to 3 s. The jump is then in the log and in the diagnostics.
4. A camera process that starts before a detection found its device opens the camera ID as a USB camera, which fails.
5. The packet size of a device stays while a source of it is open. When the path then changes to a smaller packet,
   frames get lost until each source is closed.
6. On a path that drops large packets, two opens at the same time took 3.5 s in a probe on the loopback, and 4.8 s with
   4 ms for each control command. A slower network can go over the limit of 5 s.
7. A dropped device stays in the camera list of the user interface. An open then gives `not-found` until the next
   detection.

### 12.4 Choices of the agent

Each mark [A] above is a choice of the agent in this draft: the connection of the broker (3.1), the time limit
(3.1), the selection of the source (3.3), the chunk map from the XML (3.3), the identity
with a MAC address (4.2), the default mode (4.3), the buffer sizes (5.1), the status check (5.3), the burst and
window sizes (6.2, 6.3), the `ts_source` default (6.4), the exposure rounding (7), no restore (7), the fake device
(11) and the import rule (2).

"""T-GIGE-14 (specs/gige-capture.md 8; specs/frame-ring.md 3.4, 3.9 and 4; ADR-6DBD).

Layout version 3 keeps the exposure time of each frame in the slot header field `exposure_us` (bytes 56 to 59) and
the source of its time stamp in the flag bits 6 to 8 (`ts_source`). A reader refuses a ring of version 2.
"""
import dataclasses
import struct
import time
import zlib

import cv2
import numpy as np
import pytest

from skellycam.tests.frame_ring.ring_spec import (
    MAGIC,
    TABLE_OFFSET,
    WAIT_TIMEOUT_S,
    decode_input,
    new_ring,
    open_raw,
    parse_slot_header,
    slot_header_bytes,
    start_stage,
    synthetic_payload,
    write_kwargs,
)

TS_SOURCE_SHIFT = 6  # table 4: flag bits 6 to 8
TS_SOURCE_MASK = 0x1C0


@pytest.mark.ring_portable
@pytest.mark.parametrize("ts_source", [0, 1, 2, 3, 4])
def test_t_gige_14_exposure_and_ts_source_round_trip(cleanup, ts_source):
    """T-GIGE-14, 3.4 and 4: the writer stores `exposure_us` at bytes 56 to 59 and the time-stamp source in bits 6
    to 8; the header CRC covers both; the reader gives both back."""
    fr, creator, writer, reader = new_ring(cleanup)
    flags = fr.ts_source_flags(ts_source)
    assert flags == ts_source << TS_SOURCE_SHIFT
    payload = synthetic_payload(1, 2_000)
    writer.write(payload, **{**write_kwargs(0, flags), "exposure_us": 8_333})
    shm = cleanup.handle(open_raw(creator.name))
    s = parse_slot_header(shm.buf, 0)
    assert s["exposure_us"] == 8_333
    assert (s["flags"] & TS_SOURCE_MASK) >> TS_SOURCE_SHIFT == ts_source
    assert s["header_crc32"] == zlib.crc32(slot_header_bytes(shm.buf, 0)[:60])
    read = reader.read(0)
    assert read.result is fr.ReadResult.OK
    assert read.exposure_us == 8_333
    assert fr.ts_source_of(read.flags) == ts_source
    assert not read.flags & fr.ERROR_FLAGS  # the time-stamp bits are not error bits


@pytest.mark.ring_portable
def test_t_gige_14_exposure_is_0_when_not_known(cleanup):
    """T-GIGE-14, 3.4: a writer that gives no exposure time writes 0, and the reader gives 0."""
    fr, _, writer, reader = new_ring(cleanup)
    writer.write(synthetic_payload(2, 500), **write_kwargs(0))
    read = reader.read(0)
    assert read.exposure_us == 0
    assert fr.ts_source_of(read.flags) == 0


@pytest.mark.ring_portable
@pytest.mark.parametrize("bad", [-1, 8])
def test_t_gige_14_a_ts_source_outside_0_to_7_is_an_error(bad):
    """T-GIGE-14, 4: three bits hold the time-stamp source, so only 0 to 7 are values."""
    from skellycam.core.ipc import frame_ring as fr
    with pytest.raises(ValueError):
        fr.ts_source_flags(bad)


@pytest.mark.ring_portable
def test_t_gige_14_a_corrupt_exposure_fails_the_header_crc(cleanup):
    """T-GIGE-14, 3.4: a change to bytes 56 to 59 after the write makes the header CRC fail."""
    fr, creator, writer, reader = new_ring(cleanup)
    writer.write(synthetic_payload(3, 500), **{**write_kwargs(0), "exposure_us": 1_000})
    shm = cleanup.handle(open_raw(creator.name))
    struct.pack_into("<I", shm.buf, TABLE_OFFSET + 56, 2_000)  # the test edits a slot that no one writes now
    assert reader.read(0).result is not fr.ReadResult.OK


def test_t_gige_14_the_bgr_ring_copies_the_exposure_time(cleanup, stages):
    """T-GIGE-14, 8.6: the decode thread copies `exposure_us` and the time-stamp bits to the BGR frame."""
    fr, _, _, _ = new_ring(cleanup, width=64, height=48)
    _, _, bgr_writer, bgr_reader = new_ring(cleanup, width=64, height=48, camera_index=1, bgr=True)
    jpeg = cv2.imencode(".jpg", np.full((48, 64, 3), 90, np.uint8))[1].tobytes()
    payload, flags = fr.check_jpeg(jpeg, delivered_len=len(jpeg), driver_error=False)
    flags |= fr.ts_source_flags(1)
    stage = start_stage(stages, bgr_writer)
    stage.waiting_place.put(dataclasses.replace(decode_input(payload, "JPEG", 0, flags), exposure_us=4_167))
    deadline = time.monotonic() + WAIT_TIMEOUT_S
    while (read := bgr_reader.read_newest()).result is not fr.ReadResult.OK:
        assert time.monotonic() < deadline, "no decoded frame"
        time.sleep(0.005)
    assert read.exposure_us == 4_167
    assert fr.ts_source_of(read.flags) == 1


@pytest.mark.ring_portable
def test_t_gige_14_the_reader_refuses_a_ring_of_version_2(cleanup):
    """T-GIGE-14, 3.9: the reader refuses a block whose header says version 2, with an error that names the magic
    and both versions."""
    fr, creator, _, _ = new_ring(cleanup)
    shm = cleanup.handle(open_raw(creator.name))
    struct.pack_into("<I", shm.buf, 4, 2)  # the test edits the header of a ring that no one writes
    try:
        reader = fr.FrameRingReader.attach(creator.name)
    except ValueError as error:
        text = str(error)
    else:
        reader.close()
        pytest.fail("the reader attached a ring of version 2")
    assert repr(MAGIC) in text and "2" in text and "3" in text, text

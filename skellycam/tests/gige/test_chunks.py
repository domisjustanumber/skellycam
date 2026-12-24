"""The chunk map of the bridge XML (specs/gige-capture.md 5.2). No device."""

import struct

from skellycam.core.camera.capture.gige.chunks import chunk_map, chunk_values, from_wire, to_wire
from skellycam.tests.gige import fake_bridge


def _map():
    return chunk_map(fake_bridge.XML_PATH.read_text(encoding="utf-8"))


def test_the_chunk_map_of_the_xml():
    """T-GIGE-3."""
    fields = _map()
    assert set(fields) == {"ChunkTimestamp", "ChunkExposureTime", "ChunkGain", "ChunkBridgeTimestampSource"}
    timestamp = fields["ChunkTimestamp"]
    assert (timestamp.chunk_id, timestamp.address, timestamp.length, timestamp.value_type) == (
        fake_bridge.CHUNK_TIMESTAMP, 0, 8, "int")
    assert timestamp.big_endian and not timestamp.signed
    exposure = fields["ChunkExposureTime"]
    assert (exposure.chunk_id, exposure.length, exposure.value_type) == (fake_bridge.CHUNK_EXPOSURE, 8, "float")
    assert fields["ChunkGain"].chunk_id == fake_bridge.CHUNK_GAIN
    source = fields["ChunkBridgeTimestampSource"]
    assert (source.chunk_id, source.length, source.value_type) == (fake_bridge.CHUNK_TS_SOURCE, 4, "int")


def test_the_chunk_values_are_the_values_that_the_fake_sent():
    """T-GIGE-4."""
    chunks = {
        fake_bridge.CHUNK_TIMESTAMP: struct.pack(">Q", 2**62 + 17),
        fake_bridge.CHUNK_EXPOSURE: struct.pack(">d", 8333.25),
        fake_bridge.CHUNK_GAIN: struct.pack(">d", 12.5),
        fake_bridge.CHUNK_TS_SOURCE: struct.pack(">I", 2),
    }
    values = chunk_values(chunks, _map())
    assert values == {
        "ChunkTimestamp": 2**62 + 17,
        "ChunkExposureTime": 8333.25,
        "ChunkGain": 12.5,
        "ChunkBridgeTimestampSource": 2,
    }


def test_a_missing_or_short_chunk_gives_no_value():
    chunks = {fake_bridge.CHUNK_TIMESTAMP: b"\0\0\0", fake_bridge.CHUNK_GAIN: struct.pack(">d", 1.0)}
    assert chunk_values(chunks, _map()) == {"ChunkGain": 1.0}


def test_the_map_goes_over_the_connection():
    fields = _map()
    assert from_wire(to_wire(fields)) == fields

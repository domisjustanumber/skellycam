"""The chunk map of a device and the chunk values of a frame (specs/gige-capture.md 3.3).

The broker reads the XML of the device one time and makes the map. The GigE source reads the chunk values of each
frame with it. No chunk ID is hard-coded: the IDs come from the `Port` nodes of the XML.
"""
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass

CHUNK_FEATURES = ("ChunkTimestamp", "ChunkExposureTime", "ChunkGain", "ChunkBridgeTimestampSource")


@dataclass(frozen=True)
class ChunkField:
    chunk_id: int
    address: int
    length: int
    value_type: str  # "int" or "float"
    big_endian: bool
    signed: bool

    def read(self, data: bytes) -> int | float | None:
        """The value in the chunk data, or None when the data is too short."""
        piece = data[self.address:self.address + self.length]
        if len(piece) != self.length:
            return None
        order = "big" if self.big_endian else "little"
        if self.value_type == "float":
            code = {4: "f", 8: "d"}.get(self.length)
            if code is None:
                return None
            return struct.unpack((">" if self.big_endian else "<") + code, piece)[0]
        return int.from_bytes(piece, order, signed=self.signed)


ChunkMap = dict[str, ChunkField]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(node: ET.Element, child: str) -> str | None:
    for item in node:
        if _local(item.tag) == child:
            return (item.text or "").strip()
    return None


def _number(text: str) -> int:
    return int(text, 16) if text.lower().startswith("0x") else int(text)


def chunk_map(xml: str, names: tuple[str, ...] = CHUNK_FEATURES) -> ChunkMap:
    """The map of each name in `names` that the XML has as an IntReg or a FloatReg on a chunk port. A name that
    the XML does not have, or that is not a direct register on a chunk port, is not in the map."""
    root = ET.fromstring(xml)
    nodes = {node.get("Name"): node for node in root.iter() if node.get("Name")}
    out: ChunkMap = {}
    for name in names:
        node = nodes.get(name)
        if node is None or _local(node.tag) not in ("IntReg", "FloatReg"):
            continue
        port = nodes.get(_text(node, "pPort") or "")
        chunk_id = _text(port, "ChunkID") if port is not None else None
        address, length = _text(node, "Address"), _text(node, "Length")
        if not chunk_id or address is None or length is None:
            continue
        out[name] = ChunkField(
            chunk_id=int(chunk_id, 16), address=_number(address), length=_number(length),
            value_type="float" if _local(node.tag) == "FloatReg" else "int",
            big_endian=(_text(node, "Endianess") or "LittleEndian") == "BigEndian",
            signed=(_text(node, "Sign") or "Unsigned") == "Signed")
    return out


def chunk_values(chunks: dict[int, bytes], fields: ChunkMap) -> dict[str, int | float]:
    """The value of each field whose chunk is in the frame."""
    out = {}
    for name, field in fields.items():
        data = chunks.get(field.chunk_id)
        if data is None:
            continue
        value = field.read(data)
        if value is not None:
            out[name] = value
    return out


def to_wire(fields: ChunkMap) -> dict:
    """Plain values for the broker connection."""
    return {name: (f.chunk_id, f.address, f.length, f.value_type, f.big_endian, f.signed) for name, f in fields.items()}


def from_wire(values: dict) -> ChunkMap:
    return {name: ChunkField(*v) for name, v in values.items()}

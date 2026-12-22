"""
casfile.py
Logical cassette files and their clean ``.txt`` representation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

from .blocks import MAX_DATA_BYTES, DataBlock, HeaderBlock

HEADER_MARKER = 0xA5
HEADER_SIZE = 17
NAME_SIZE = 8
HEADER_LINE_SHAPE = (1, 8, 1, 2, 2, 2, 1)
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def _parse_header_byte(token: str) -> int:
    if not token.startswith("0x"):
        raise ValueError(f"header token must start with 0x: {token!r}")
    digits = token[2:]
    if not 1 <= len(digits) <= 2 or any(ch not in _HEX_DIGITS for ch in digits):
        raise ValueError(f"invalid header byte token: {token!r}")
    return int(digits, 16)


class FileType(IntEnum):
    """Encoding style of a cassette file."""

    DATA = 0x00
    MEMORY = 0x01
    PROTECTED = 0x20
    ASCII = 0x40
    BASIC = 0x80


@dataclass(frozen=True)
class Header:
    """Header block from a cassette file."""

    name: str
    kind: FileType
    size: int
    load_seg: int
    load_offset: int
    reserved: int = 0

    @classmethod
    def from_bytes(cls, raw: bytes) -> Header:
        if len(raw) != HEADER_SIZE:
            raise ValueError(
                f"header must be exactly {HEADER_SIZE} bytes, got {len(raw)}"
            )
        if raw[0] != HEADER_MARKER:
            raise ValueError("header must start with 0xa5")

        name = raw[1:1 + NAME_SIZE].decode("ascii").rstrip(" ")
        kind = FileType(raw[9])
        size = int.from_bytes(raw[10:12], "little")
        load_seg = int.from_bytes(raw[12:14], "little")
        load_offset = int.from_bytes(raw[14:16], "little")
        reserved = raw[16]

        return cls(name, kind, size, load_seg, load_offset, reserved)

    def to_bytes(self) -> bytes:
        if not isinstance(self.kind, FileType):
            raise ValueError(f"kind must be a FileType, got {self.kind!r}")
        name = self.name.encode("ascii")
        if len(name) > NAME_SIZE:
            raise ValueError(f"name is {len(name)} bytes, max is {NAME_SIZE}")
        if not 0 <= self.size <= 0xFFFF:
            raise ValueError("size must fit in 2 bytes")
        if not 0 <= self.load_seg <= 0xFFFF:
            raise ValueError("load_seg must fit in 2 bytes")
        if not 0 <= self.load_offset <= 0xFFFF:
            raise ValueError("load_offset must fit in 2 bytes")
        if not 0 <= self.reserved <= 0xFF:
            raise ValueError("reserved must fit in 1 byte")

        return b"".join([
            bytes([HEADER_MARKER]),
            name.ljust(NAME_SIZE, b" "),
            int(self.kind).to_bytes(1, "big"),
            self.size.to_bytes(2, "little"),
            self.load_seg.to_bytes(2, "little"),
            self.load_offset.to_bytes(2, "little"),
            self.reserved.to_bytes(1, "big"),
        ])


def _parse_header(hdr: str) -> Header:
    lines = hdr.split("\n")
    if len(lines) != len(HEADER_LINE_SHAPE):
        raise ValueError(
            f".txt header must have {len(HEADER_LINE_SHAPE)} lines, got {len(lines)}"
        )

    raw = bytearray()
    for line, expected in zip(lines, HEADER_LINE_SHAPE):
        tokens = line.split()
        if len(tokens) != expected:
            raise ValueError(
                f".txt header line must have {expected} tokens, got {len(tokens)}"
            )
        raw.extend(_parse_header_byte(token) for token in tokens)
    return Header.from_bytes(bytes(raw))


@dataclass(frozen=True)
class Record:
    """Data block from a cassette file."""

    data: bytes
    last: bool


def _records_for_payload(payload: bytes) -> tuple[Record, ...]:
    """Split a payload into 255-byte records with an empty final terminator."""
    chunks = [
        payload[offset:offset + MAX_DATA_BYTES]
        for offset in range(0, len(payload), MAX_DATA_BYTES)
    ]
    if not chunks or len(chunks[-1]) == MAX_DATA_BYTES:
        chunks.append(b"")
    return tuple(
        Record(chunk, index == len(chunks) - 1)
        for index, chunk in enumerate(chunks)
    )


@dataclass(frozen=True)
class CasFile:
    """One complete unit of cassette storage."""

    header: Header
    records: tuple[Record, ...]

    def _validated_records(self) -> tuple[Record, ...]:
        if not self.records:
            raise ValueError("CasFile must contain at least 1 record")
        for record in self.records[:-1]:
            if record.last:
                raise ValueError("only the final record may be marked last")
            if len(record.data) != MAX_DATA_BYTES:
                raise ValueError("non-final record must be 255 bytes")
        final = self.records[-1]
        if final.last is not True:
            raise ValueError("final record must be marked last")
        if len(final.data) >= MAX_DATA_BYTES:
            raise ValueError("final record must be shorter than 255 bytes")
        return self.records

    def to_blocks(self) -> list[HeaderBlock | DataBlock]:
        """Return the logical header and data blocks for this file."""
        records = self._validated_records()
        return [
            HeaderBlock(self.header.to_bytes()),
            *(DataBlock(record.data) for record in records),
        ]

    @classmethod
    def from_blocks(cls, blocks: Sequence[HeaderBlock | DataBlock]) -> CasFile:
        """Build a CasFile from a header block followed by data blocks."""
        if len(blocks) < 2:
            raise ValueError("CasFile must contain a header and at least 1 data block")
        header_block, data_blocks = blocks[0], blocks[1:]
        if not isinstance(header_block, HeaderBlock):
            raise ValueError("First block must be HeaderBlock")
        if any(not isinstance(block, DataBlock) for block in data_blocks):
            raise ValueError("Remaining blocks must be DataBlock")

        records = tuple(
            Record(block.data, index == len(data_blocks) - 1)
            for index, block in enumerate(data_blocks)
        )
        cas = cls(Header.from_bytes(header_block.data), records)
        cas._validated_records()
        return cas

    def render_header(self) -> str:
        wire = self.header.to_bytes()
        lines = []
        offset = 0
        for count in HEADER_LINE_SHAPE:
            line_bytes = wire[offset:offset + count]
            lines.append(" ".join(f"0x{byte:x}" for byte in line_bytes))
            offset += count
        return "\n".join(lines)

    def to_txt(self) -> str:
        """Render the clean LF-only ``.txt`` form."""
        records = self._validated_records()
        payload_bytes = b"".join(record.data for record in records)
        if not payload_bytes:
            return self.render_header() + "\n\n"

        try:
            payload = payload_bytes.decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("record data must be ASCII") from exc
        if "\n" in payload:
            raise ValueError("record data must use CR line endings")
        if not payload.endswith("\r"):
            raise ValueError("record data must end with CR")

        return self.render_header() + "\n\n" + payload.replace("\r", "\n")

    @classmethod
    def from_txt(cls, text: str) -> CasFile:
        """Parse the clean LF-only ``.txt`` form."""
        if "\r" in text:
            raise ValueError(".txt must use LF line endings")

        hdr, sep, data = text.partition("\n\n")
        if not sep:
            raise ValueError("missing blank line between header and payload")

        header = _parse_header(hdr)
        if not data:
            payload = b""
        else:
            if not data.endswith("\n"):
                raise ValueError("payload must end with LF")
            try:
                payload = data.replace("\n", "\r").encode("ascii")
            except UnicodeEncodeError as exc:
                raise ValueError("payload must be ASCII") from exc

        return cls(header, _records_for_payload(payload))

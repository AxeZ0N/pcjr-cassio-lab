"""
casfile.py
Logical cassette files and their clean ``.txt`` representation.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum

from .blocks import DataBlock, HeaderBlock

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


@dataclass(frozen=True)
class CasFile:
    """One complete unit of cassette storage."""

    header: Header
    records: tuple[Record, ...]

    def _single_record(self) -> Record:
        if len(self.records) != 1:
            raise ValueError("CasFile must have exactly 1 record")
        record = self.records[0]
        if not record.data:
            raise ValueError("record data must not be empty")
        if record.last is not True:
            raise ValueError("record must be marked last")
        if self.header.size != len(record.data):
            raise ValueError("header size does not match payload")
        return record

    def to_blocks(self) -> list[HeaderBlock | DataBlock]:
        """Return the logical header and data blocks for this file."""
        record = self._single_record()
        return [HeaderBlock(self.header.to_bytes()), DataBlock(record.data)]

    @classmethod
    def from_blocks(cls, blocks: Sequence[HeaderBlock | DataBlock]) -> CasFile:
        """Build a CasFile from a header block followed by data blocks."""
        if len(blocks) != 2:
            raise ValueError("CasFile must contain exactly 2 blocks")
        header_block, data_block = blocks
        if not isinstance(header_block, HeaderBlock):
            raise ValueError("First block must be HeaderBlock")
        if not isinstance(data_block, DataBlock):
            raise ValueError("Second block must be DataBlock")
        if not data_block.data:
            raise ValueError("DataBlock cannot be empty")

        header = Header.from_bytes(header_block.data)
        if header.size != len(data_block.data):
            raise ValueError("header size does not match payload")

        return cls(header, (Record(data_block.data, True),))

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
        record = self._single_record()
        try:
            payload = record.data.decode("ascii")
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
            raise ValueError("payload must not be empty")
        if not data.endswith("\n"):
            raise ValueError("payload must end with LF")

        try:
            payload = data.replace("\n", "\r").encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("payload must be ASCII") from exc
        if header.size != len(payload):
            raise ValueError("header size does not match payload")

        return cls(header, (Record(payload, True),))


# TEMPORARY compatibility path: CLI encode/decode still use these until CLI
# composition migrates them. Delete after that move.


def render_container(file: CasFile) -> str:
    """Temporary old ``.txt`` renderer; replaced by CasFile.to_txt()."""
    return file.to_txt()


def parse_container(text: str) -> CasFile:
    """Temporary legacy ``.txt`` parser used by the old CLI encode path."""
    # Strict slice: exactly one header and one record, LF text.
    # Lenient parsing and multi-record chaining wait for the fixture matrix.
    if '\r' in text:
        raise ValueError("normalize line endings to LF first")

    parts = text.split('\n\n')
    if len(parts) != 2:
        raise ValueError("expected exactly one header section and one record")

    hdr, data = parts

    tokens = hdr.split()
    if len(tokens) != 19 or not all(t.startswith('0x') for t in tokens):
        raise ValueError("header must be 19 0x tokens")

    hdr_bytes = bytes(int(t, 16) for t in tokens)
    if hdr_bytes[0] != HEADER_MARKER:
        raise ValueError("header must start with 0xa5")

    if not data.endswith('\n'):
        raise ValueError("record must end with a line ending")

    payload = data.replace('\n', '\r').encode('ascii')
    header = Header.from_bytes(hdr_bytes[:HEADER_SIZE])
    if header.size != len(payload):
        raise ValueError("header size does not match payload")

    return CasFile(header, (Record(payload, True),))

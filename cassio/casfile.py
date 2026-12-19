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

    def to_blocks(self) -> list[HeaderBlock | DataBlock]:
        """Return the logical header and data blocks for this file."""
        raise NotImplementedError("casfile.CasFile.to_blocks")

    @classmethod
    def from_blocks(cls, blocks: Sequence[HeaderBlock | DataBlock]) -> CasFile:
        """Build a CasFile from a header block followed by data blocks."""
        raise NotImplementedError("casfile.CasFile.from_blocks")

    def to_txt(self) -> str:
        """Render the clean LF-only ``.txt`` form."""
        raise NotImplementedError("casfile.CasFile.to_txt")

    @classmethod
    def from_txt(cls, text: str) -> CasFile:
        """Parse the clean LF-only ``.txt`` form."""
        raise NotImplementedError("casfile.CasFile.from_txt")


# TEMPORARY compatibility path: CLI encode/decode still use these until CLI
# migrates in step 6. Delete after that move.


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

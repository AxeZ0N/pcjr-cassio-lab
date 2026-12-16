"""
container.py
Definitions for various structures of cassio formats.
Also handles rendering to ASCII
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum


class FileType(IntEnum):
    """
    Encoding style of a given cassio transmission
    """
    DATA = 0x00
    MEMORY = 0x01
    PROTECTED = 0x20
    ASCII = 0x40
    BASIC = 0x80

@dataclass(frozen=True)
class Header:
    """
    Header block from a cassio transmission
    """
    version: bytes
    raw_name: bytes
    kind: FileType
    size: bytes
    load_seg: bytes
    load_offset: bytes
    reserved: bytes = bytes([0])

    @property
    def name(self) -> str:
        return self.raw_name.decode("ascii", errors="replace")

    @classmethod
    def from_bytes(cls, raw_bytes) -> Header:
        fields = [
                raw_bytes[0:1],              # version 1 byte
                raw_bytes[1:9],                 # raw_name 8 bytes
                FileType(raw_bytes[9]),         # kind 1 byte
                raw_bytes[11:9:-1],    # data size 2 bytes
                raw_bytes[13:11:-1],   # load seg 2 bytes
                raw_bytes[15:13:-1],   # load offset 2 bytes
                raw_bytes[16:17],
                #raw_bytes[18:20],               # CRC 2 bytes, unused
                ]
        return Header(*fields)

    def to_bytes(self) -> bytes:
        return b"".join([
            self.version,
            self.raw_name,
            self.kind.to_bytes(),
            self.size[::-1],
            self.load_seg[::-1],
            self.load_offset[::-1],
            self.reserved,
        ])

@dataclass(frozen=True)
class Record:
    """
    Data block from a cassio transmission
    """
    data: bytes
    last: bool

@dataclass(frozen=True)
class CasFile:
    """
    One complete unit of cassio storage
    """
    header: Header
    records: tuple[Record, ...]

    def to_string(self,):
        """
        Pulls file data from Header and records
        Header:
            Encoding
            File Type
            File Name
            Data Length
            Data Offset
            Data Segment
            CRC
            Data
        Data:
            Data Length
            CRC
            Data
        """
        raise NotImplementedError("to_string is not implemented")


def render_container(file: CasFile) -> bytes:
    """
    Turns a CasFile into a normal text file:
        {TBD}
    """
    raise NotImplementedError("render to .txt is not implemented")


def parse_container(text: str) -> CasFile:
    """
    Parses a given input to produce a CasFile:
        Split header/record
        Build Header from bytes
        Build the single Record
        Build + Return CasFile
    """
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
    if hdr_bytes[0] != 0xa5:
        raise ValueError("header must start with 0xa5")

    if not data.endswith('\n'):
        raise ValueError("record must end with a line ending")

    payload = data.replace('\n', '\r').encode('ascii')
    header = Header.from_bytes(hdr_bytes)
    if int.from_bytes(header.size) != len(payload):
        raise ValueError("header size does not match payload")

    return CasFile(header, (Record(payload, True),))

"""
container.py
Definitions for various structures of cassio formats.
Also handles rendering to ASCII
"""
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
    name: str
    kind: FileType
    size: int
    load_seg: int
    load_offset: int
    reserved: int = 0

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
        pass

def render_container(file: CasFile) -> bytes:
    """
    Turns a CasFile into a normal text file:
        {TBD}
    """
    pass

def parse_container(text: bytes) -> CasFile:
    """
    Validates a given input to produce a CasFile:
        {TBD}
    """
    pass

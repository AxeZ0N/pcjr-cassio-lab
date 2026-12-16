"""
container.py
Definitions for various structures of cassio formats.
Also handles rendering to ASCII
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum
import logging, struct

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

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
        pass

def render_container(blocks) -> bytes:
    """
    Turns a CasFile into a normal text file:
        {TBD}
    """

def parse_container(text: bytes) -> CasFile:
    """
    Parses a given input to produce a CasFile:
        Split header/data
        Build Header from bytes
        Split data into last block and other blocks
        Build Records from data blocks
        Add the last Record with last=True
        Build + Return CasFile
    """
    import re

    hdr_blk, *data_blks = text.split('\n\n')

    delim = r"[\n ]"
    hdr_blk = re.split(delim, hdr_blk)
    hdr_blk = bytes(int(x,16) for x in hdr_blk)

    header = Header.from_bytes(hdr_blk)

    *blocks, last_block = data_blks

    records = [
        Record(block.replace("\n", "\r").encode("ascii"), False)
        for block in blocks
    ]
    records.append(
        Record(last_block.replace("\n", "\r").encode("ascii"), True)
    )

    casfile = CasFile(header, records)

    records_actual = sum([len(rec.data) for rec in casfile.records])
    header_claimed = int.from_bytes(casfile.header.size)
    # I don't think this is valid for n > 1 records anyway.
    if header_claimed != records_actual:
        logger.error(
                f"File size (header) and computed size do not match!\n"
                f"\t{header_claimed} != {records_actual}"
                )

    return casfile


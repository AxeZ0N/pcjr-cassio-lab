"""
container.py
Definitions for various structures of cassio formats.
Also handles rendering to ASCII
"""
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
    version: int
    raw_name: bytes
    kind: FileType
    size: int
    load_seg: int
    load_offset: int
    reserved: int = 0

    @property
    def name(self) -> str:
        return self.raw_name.decode("ascii", errors="replace")

    @classmethod
    def from_bytes(cls, raw_bytes):
        fields = [
                hex(raw_bytes[0]),              # version 1 byte
                raw_bytes[1:9],                 # raw_name 8 bytes
                FileType(raw_bytes[9]),         # kind 1 byte
                raw_bytes[11:9:-1].hex(' '),    # data size 2 bytes
                raw_bytes[13:11:-1].hex(' '),   # load seg 2 bytes
                raw_bytes[15:13:-1].hex(' '),   # load offset 2 bytes
                raw_bytes[16],                  # reserved 1 byte
                #raw_bytes[18:20],               # CRC 2 bytes, unused
                ]
        return Header(*fields)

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
    import re

    hdr_blk, *data_blks = text.split('\n\n')

    delim = r"[\n ]"
    hdr_blk = re.split(delim, hdr_blk) # Ignore the CRC bytes
    hdr_blk = bytes(int(x,16) for x in hdr_blk)

    header = Header.from_bytes(hdr_blk)

    *blocks, last_block = data_blks
    records = [Record(block.replace('\n','\r'), False) for block in blocks]
    records += [Record(last_block.replace('\n','\r'), True)]

    print(header)
    print(records)
    exit()


    padding = 1
    data_padding = header + [hex(padding)] * (256-len(header))
    return casfile


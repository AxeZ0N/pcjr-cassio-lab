"""
blocks.py
Handles the structure and translation of different blocks, mainly header and data
"""
from .container import CasFile, Header, Record
from dataclasses import dataclass

@dataclass(frozen=True)
class Block: 
    """
    Base class for blocks
    Each block is [sync byte + 256 bytes + CRC]
    BREAKING CHANGE! 
    SYNC BIT: '0' MUST NOW BE PREPENDED BEFORE TX!
    """
    data: bytes
    crc: bytes
    sync: int = 0x16
    pass

    def render(self):
        return '0 ' + ' '.join([hex(self.sync)] + [hex(b) for b in self.data + self.crc])

    @classmethod
    def parse(cls, raw: str):
        tokens = raw.split()
        sync = int(tokens[1], 16)
        data = bytes(int(t, 16) for t in tokens[2:-2])
        crc = bytes(int(t, 16) for t in tokens[-2:])

        return Block(data, crc, sync)
        

def pad_crc(data, padding=0):
    """
    Pads data to 256, calculates and appends the CRC
    """
    from .crc import update_crc
    if len(data) > 256:
        raise ValueError(f"payload is {len(data)} bytes, max is 256")
    padded = data + bytes([padding]) * (256-len(data))

    rem = 0xFFFF
    for bits in padded:
        rem = update_crc(rem, bits)

    crc_bytes = (~rem & 0xFFFF).to_bytes(2, 'big')

    return padded, crc_bytes

def encode_blocks(file: CasFile) -> list[Block]:
    """
    Purpose: Prep a .cas file for transmission. Includes padding to 256, 
        adding sync byte, and calculating and appending the CRC
    Input: Some kind of .cas file
    Output: Header block followed by 1 or more data blocks
    """

    blocks = []

    for cas_data in [file.header, *file.records]:
        match cas_data:
            case Header():
                p = 1
                payload = cas_data.to_bytes()
            case Record():
                p = 0
                size = bytes([len(cas_data.data)+1])
                payload =  size + cas_data.data

        pad, crc = pad_crc(payload, padding=p)
        blocks.append(
                Block(pad, crc)
                )

    return blocks

def decode_blocks(blocks: list[Block]) -> CasFile:
    """
    Purpose: Turn a list of padded and formatted Blocks
        into a normal .cas file
    Input: A list of Blocks, starting with a header followed 
        by one or more data blocks
    Output: CasFile with the data extracted from input Blocks
    """
    pass

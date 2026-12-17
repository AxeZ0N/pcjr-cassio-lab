"""
blocks.py
Handles the structure and translation of different blocks, mainly header and data
"""
from __future__ import annotations

from .container import CasFile
from .crc import update_crc
from dataclasses import dataclass


def crc_bytes(data: bytes) -> bytes:
    """CRC-16-CCITT over data, complemented and big-endian."""
    rem = 0xFFFF
    for byte in data:
        rem = update_crc(rem, byte)
    return (~rem & 0xFFFF).to_bytes(2, "big")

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

    def __post_init__(self):
        if (len(self.data), len(self.crc), self.sync) != (256, 2, 0x16):
            raise ValueError("block must be 256 data bytes, 2 CRC bytes, sync 0x16")
        expected = crc_bytes(self.data)
        if self.crc != expected:
            raise ValueError(
                    f"block CRC mismatch: expected {expected.hex()}, got {self.crc.hex()}"
                    )

    def render(self) -> str:
        """Always use Block.render() for transforms"""
        return '0 ' + ' '.join([hex(self.sync)] + [hex(b) for b in self.data + self.crc])

    @classmethod
    def parse(cls, raw: str) -> Block:
        tokens = raw.split()
        if tokens[0:2] != ['0', '0x16']:
            raise ValueError("All TX blocks must begin with the sync bits: '0 0x16'")
        if len(tokens) != 260:
            raise ValueError("All TX blocks must be exactly 259 bytes + 1 bit")

        sync = int(tokens[1], 16)
        data = bytes(int(t, 16) for t in tokens[2:-2])
        crc = bytes(int(t, 16) for t in tokens[-2:])

        return Block(data, crc, sync)

    def to_bits(self) -> str:
        return "0" + f"{self.sync:08b}" + "".join(
                f"{byte:08b}" for byte in self.data + self.crc
                )       

def pad_crc(data, padding=0):
    """
    Pads data to 256, calculates and appends the CRC
    """
    if len(data) > 256:
        raise ValueError(f"payload is {len(data)} bytes, max is 256")
    padded = data + bytes([padding]) * (256-len(data))
    return padded, crc_bytes(padded)


def encode_blocks(file: CasFile) -> list[Block]:
    """
    Purpose: Prep a .cas file for transmission. Includes padding to 256, 
        adding sync byte, and calculating and appending the CRC
    Input: A CasFile with exactly one non-empty record
    Output: Header block followed by one data block
    """
    if len(file.records) != 1:
        raise ValueError("this slice: exactly one record")

    record = file.records[0]
    if record.last is not True:
        raise ValueError("this slice: record must be marked last")
    if not record.data:
        raise ValueError("this slice: non-empty payload")
    if len(record.data) > 254:
        raise ValueError("this slice: record is at most 254 bytes")

    header_payload = file.header.to_bytes()
    if len(header_payload) != 17:
        raise ValueError("header must be 17 bytes")

    data_payload = bytes([len(record.data) + 1]) + record.data

    header_pad, header_crc = pad_crc(header_payload, padding=1)
    data_pad, data_crc = pad_crc(data_payload, padding=0)

    return [Block(header_pad, header_crc), Block(data_pad, data_crc)]


def decode_blocks(blocks: list[Block]) -> CasFile:
    """
    Purpose: Turn a list of padded and formatted Blocks
        into a normal .cas file
    Input: A list of Blocks, starting with a header followed 
        by one or more data blocks
    Output: CasFile with the data extracted from input Blocks
    """
    raise NotImplementedError("decode slice")

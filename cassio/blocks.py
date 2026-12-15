"""
blocks.py
Handles the structure and translation of different blocks, mainly header and data
"""
from .container import CasFile

class Block: 
    """
    Base class for blocks
    Each block is [sync byte + 256 bytes + CRC]
    BREAKING CHANGE! 
    SYNC BIT: '0' MUST NOW BE PREPENDED BEFORE TX!
    """
    sync: int = 0x16
    data: bytes = None
    crc: bytes = None
    pass

def encode_blocks(file: CasFile) -> list[Block]:
    """
    Purpose: Prep a .cas file for transmission. Includes padding to 256, 
        adding sync byte, and calculating and appending the CRC
    Input: Some kind of .cas file
    Output: Header block followed by 1 or more data blocks
    """
    from .crc import update_crc

    padding = 1
    data_padding = header + [hex(padding)] * (256-len(header))

    rem = 0xFFFF
    for bits in data_padding:
        rem = update_crc(rem, int(bits, 16))

    crc_bytes = (~rem & 0xFFFF).to_bytes(2, 'big')
    crc = [hex(b) for b in crc_bytes]

    print(crc)

    pass

def decode_blocks(blocks: list[Block]) -> CasFile:
    """
    Purpose: Turn a list of padded and formatted Blocks
        into a normal .cas file
    Input: A list of Blocks, starting with a header followed 
        by one or more data blocks
    Output: CasFile with the data extracted from input Blocks
    """
    pass

"""
blocks.py
Handles the structure and translation of different blocks, mainly header and data
"""
from .container import CasFile
from .crc import update_crc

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

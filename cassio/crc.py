"""
crc.py
Handles CRC updates
"""

def update_crc(rem: int, byte: int) -> int:
    """
    CRC-16-CCITT
    Do some bit math to calculate running CRC
    Input:
        rem_in: int - Previous remainder
        byte_in: int - Byte to treat
    Output:
        rem_out: int - Updated remainder
    """
    m = ((rem >> 8) ^ byte) & 0xFF
    m ^= m >> 4
    rem_out = ((rem << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF
    return rem_out

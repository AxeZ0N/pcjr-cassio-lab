"""
crc.py
CRC-16-CCITT primitive for cassette blocks.
"""


def _update_crc(rem: int, byte: int) -> int:
    """CRC-16-CCITT running-remainder step."""
    m = ((rem >> 8) ^ byte) & 0xFF
    m ^= m >> 4
    return ((rem << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF


def crc16(data: bytes) -> bytes:
    """Return the complemented, big-endian CRC-16-CCITT of data."""
    rem = 0xFFFF
    for byte in data:
        m = ((rem >> 8) ^ int(byte,16)) & 0xFF
        m ^= m >> 4
        rem = ((rem << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF
    return (~rem & 0xFFFF).to_bytes(2, "big")

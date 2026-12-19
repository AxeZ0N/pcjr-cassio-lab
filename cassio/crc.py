"""
crc.py
CRC-16-CCITT primitive for cassette blocks.
"""
def crc16(data: bytes) -> bytes:
    """Return the complemented, big-endian CRC-16-CCITT of data."""
    rem = 0xFFFF
    for byte in data:
        m = ((rem >> 8) ^ int(byte,16)) & 0xFF
        m ^= m >> 4
        rem = ((rem << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF
    return (~rem & 0xFFFF).to_bytes(2, "big")

import logging

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

def to_text(block, debug=False):
    header, block = block.split('0',1)
    sync_byte, block = block[:8], block[8:]
    file_id, block = block[:8], block[:]
    footer, block = block[-32:], block[:-32]
    crc, block = block[-16:], block[:]

    bytes_out = ''

    def update_crc(rem_in: int, byte_in: int) -> int:
        m = ((rem_in >> 8) ^ byte_in) & 0xFF
        m ^= m >> 4
        return ((rem_in << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF

    
    rem = 0xFFFF
    for i in range(0, len(block), 8):
        byte = int(block[i:i+8],2)
        #if 1 < byte < 128:
        if i > 7 and i < 2032:
            bytes_out += chr(byte)
        #else: print('foo!')

            if i % (8*8) == 0: print()
        #input()

        rem = update_crc(rem, byte)

    checksum = hex(rem)

    if debug:
        logger.debug(f"Sync:")
        logger.debug(f" sync byte == 0x16: {hex(int(sync_byte,2)) == '0x16'}")
        logger.debug(f" file id == 0xa5: {hex(int(file_id,2))}")
        logger.debug(f"Footer:")
        logger.debug(f" len = 32: {len(footer) == 32}")
        logger.debug(f" all 1s: {not ('0' in footer)}")
        logger.debug(f"CRC:")
        logger.debug(f" CRC == 0x1d0f: {checksum == '0x1d0f'}")

    return bytes_out[:-2]

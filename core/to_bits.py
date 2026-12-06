import logging

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

def to_bits(timestamps, **kwargs):
    # Artifacts
    diffs = []
    bit_register = ''
    bits = ''

    debug = kwargs.get('debug',False)

    # Idle low, TX starts with LOW -> HIGH
    if timestamps[0] != '1': timestamps = timestamps[1:]

    line_no = 0
    # The last bit gets cut off, it's always a 1
    # Don't need to read the final timestamp
    while len(timestamps) > 1:
        # Pop first value
        t0, l0 = timestamps.pop(0) 
        t0, l0 = int(t0), int(l0)

        # Compare to next edge
        t1, l1 = timestamps[0]
        t1, l1 = int(t1), int(l1)
        line_no += 1

        # Categorize half bit by duration
        edge_duration = t1-t0

        packet = {
            "t0":(t0,l0),
            "t1":(t1,l1),
            "line":line_no, 
            "edge_duration":edge_duration,
            }

        diffs.append(edge_duration)
        
        # Nominal half bit 1 = 500 uS
        if 400 < edge_duration < 600:
            if len(bit_register) < 2: bit_register += '1'
            else: raise DecodeError(
                    f"Bit register did not get flushed (1)! {packet}"
                )

        # Nominal half bit 0 = 250 uS
        elif 150 < edge_duration < 350:
            if len(bit_register) < 2: bit_register += '0'
            else: raise DecodeError(
                    f"Bit register did not get flushed (0)! {packet}"
                )

        # Tape header break = ~40 mS
        elif edge_duration > 10000:
            bits += '11\n'
            bit_register = '1'

        # Once the register fills, try to flush
        # Fails if parity does not match
        if len(bit_register) == 2:
            if '11' in bit_register:
                bits += '1'
                bit_register = ''

            elif '00' in bit_register:
                bits += '0'
                bit_register = ''

            else:
                if debug:
                    logger.debug(f"Last 10 diffs: {diffs[-10:]}")
                    logger.debug(f"Last 5 bits: {bits[-5:]}")
                    logger.debug(f"Bit register: {bit_register}")
                raise DecodeError(f"Mismatched half bits! {packet}")


        if debug:
            logger.debug(f"t0: {t0}, l0: {l0}")
            logger.debug(f"t1: {t1}, l1: {l1}")
            logger.debug(f"Edge duration: {edge_duration}")
            logger.debug(f"Len bits: {len(bits)}")

    bits += '1'

    return bits


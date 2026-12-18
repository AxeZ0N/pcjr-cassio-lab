class DecodeError(Exception): pass

def _import_lines(lines):
    events = [tuple(line.strip().split(',')) for line in lines]
    events = [(int(a),'0' if int(b) == 1 else '1') for a,b in events]
    return events

def import_file(file):
    if hasattr(file, 'read'):
        return _import_lines(file)
    with open(file, 'r') as f:
        return _import_lines(f)

def to_diffs(ts):
    from itertools import pairwise
    diffs = [(last[0] - nxt[0]) for nxt, last in pairwise(ts)]
    return diffs

def split_blocks(diffs):
    blocks = []

    i = 0
    while diffs:
        while i < len(diffs) and diffs[i] < 1e4: i += 1
        blocks += [diffs[:i]]
        diffs = diffs[i+1:]
    if diffs:
        blocks += [diffs[:]]

    return blocks

def sync_header(diffs):
    i=0
    while diffs[i] > 350: i+=1
    header, block_1 = diffs[:i], diffs[i:]
    header = decode(header[::-1])

    if header != "1"*2048:
        raise DecodeError(f"Dirty header! {header}")

    sync_bit = decode([block_1.pop(0) for _ in range(2)])

    if sync_bit != '0':
        raise DecodeError(f"Sync bit not '0'!")

    sync_byte = decode([block_1.pop(0) for _ in range(16)])
    if sync_byte != '00010110':
        raise DecodeError(f"Sync byte not '0x16'!")
    return block_1

def classify(time):
    if time <= 100:
        raise DecodeError
    elif 400 < time < 600:
        return '1'
    elif 150 < time < 350:
        return '0'
    elif time > 30000:
        return '-1'

def shift(bit_reg, bits):
    if bit_reg in ('11','00'):
        return '', bits + bit_reg[0]
    elif len(bit_reg) < 2:
        return bit_reg, bits
    raise DecodeError(f"Bit reg mismatch: {bit_reg}")

def decode(diffs):
    bit_reg = ''
    bits = ''
    while diffs:
        bit_reg += classify(diffs.pop(0))
        bit_reg, bits = shift(bit_reg, bits)
    return bits

def to_bytes(block):
    b1 = decode(block)
    bytes_1 = [b1[i:i+8] for i in range(0, len(b1), 8)]
    return bytes_1

def update_crc(rem_in: int, byte_in: int) -> int:
    """
    Do some bit math to calculate running CRC
    Input:
        rem_in: int - Previous remainder
        byte_in: int - Byte to treat
    Output:
        rem_out: int - Updated remainder
        
    """
    m = ((rem_in >> 8) ^ byte_in) & 0xFF
    m ^= m >> 4
    rem_out = ((rem_in << 8) ^ (m << 12) ^ (m << 5) ^ m) & 0xFFFF
    return rem_out

def footer_crc(bytes_block):
    footer, bytes_block = bytes_block[-4:], bytes_block[:-4]
    def to_hex(bits):
        if isinstance(bits, str):
            return hex(int(bits,2))
        if isinstance(bits, list):
            return [hex(int(b,2)) for b in bits]

    rem = 0xFFFF
    for bits in bytes_block:
        rem = update_crc(rem, int(bits,2))

    crc = hex(rem)
    if crc != '0x1d0f':
        raise DecodeError(f"CRC failed! {crc}")

    foot = len(''.join(footer))
    if foot < 30:
        raise DecodeError(f"Short footer! {foot}")

def parse_header_bytes(block):
    info = {
            'file_encoding': 1,
            'file_name': 8,
            'file_type': 1,
            'file_size': 2,
            'load_seg': 2,
            'load_offset': 2,
            'reserved': 1,
            }

    info2 = {}
    for k,v in info.items():
        data = [block.pop(0) for _ in range(v)]
        info2[k] = data

    def to_hex(bits):
        if isinstance(bits, str):
            return hex(int(bits,2))
        if isinstance(bits, list):
            return [hex(int(b,2)) for b in bits]

    
    for k,v in info2.items():
        info2[k] = to_hex(v)

    info2['crc'] = [to_hex(b) for b in block[-6:-4]]

    return info2

if __name__ == "__main__":
    import sys

    usage = "usage: decoder.py [CAPTURE.raw|-] [diffs|blocks|bytes|header|data|crc]"
    args = sys.argv[1:]
    if args and args[0] in ('-h', '--help'):
        print(usage)
        raise SystemExit(0)

    source = args[0] if args else '-'
    operation = args[1] if len(args) > 1 else None

    if source == '-':
        if sys.stdin.isatty():
            raise SystemExit(usage)
        events = import_file(sys.stdin)
    else:
        events = import_file(source)

    diffs = to_diffs(events)
    if operation == 'diffs':
        out = ' '.join([str(d) for d in diffs])
        print(out)
        exit()

    header_block, *other_blocks = split_blocks(diffs)
    header_block, *other_blocks = sync_header(header_block), [sync_header(b) for b in other_blocks]
    if operation == 'blocks':
        out = ' '.join([str(h) for h in header_block])
        print(out)
        for block in other_blocks:
            out = ' '.join([str(b) for b in block])
            print(out)
        print(f"Total block len: {(len(header_block)+len(other_blocks))//8}")
        exit()

    header_bytes, *other_bytes = to_bytes(header_block), [to_bytes(*b) for b in other_blocks][0]
    if operation == 'bytes':
        out = ' '.join([str(hex(int(h,2))) for h in header_bytes[:-4]])
        print(out)
        for block in other_bytes:
            out = ' '.join([str(hex(int(b,2))) for b in block[:-4]])
            print(out)
        print(f"Total bytes: {len(header_bytes)+len(other_bytes)}")
        exit()
        
    footer_crc(header_bytes)
    header_info = parse_header_bytes(header_bytes)
    if operation == 'header':
        out = '\n'.join([str(' '.join(h)) for h in header_info.values()])
        print(out)
        exit()

    data = []
    for b in other_bytes:
        footer_crc(b)
        size_d = int(b.pop(0),2)

        d = [chr(int(x,2)) for x in b]
        data += [''.join(d[:size_d-1])]

    if operation == 'data':
        for i in range(len(data)):
            print(data[i])
            if i > 0: print()
        exit()

    crc_list = [header_info['crc']]
    for b in other_bytes:
        crc1 = b[-6:-5][0]
        crc2 = b[-5:-4][0]
        crc_list.append([hex(int(crc1,2)), hex(int(crc2,2))])

    if operation == 'crc':
        print(f"Header: {crc_list[0]}")
        for crc in crc_list[1:]:
            print(f"Data: {crc}")
        exit()

    out = '\n'.join([str(' '.join(h)) for h in header_info.values()])
    print(out)
    print()
    for i in range(len(data)):
        if i > 0: print()
        print(data[i])
    exit()

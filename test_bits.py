import pdb
from itertools import pairwise

def to_bits(timestamps, **kwargs):
    events = timestamps
    print(len(events))

    i = 0
    bit_reg = ''
    edge_count = 0
    bits = ''

    thresh = 9e99
    while i <= len(events) - 1:

        diff = int(events[i][0]) - int(events[i-1][0])
        #if '\n' in bits: print(f"diff: {diff}, {events[i-1][1]} -> {events[i][1]}, line: {i}")
        if diff > 30000:
            bits += '\n'
            #bit_reg = ''
            edge_count = 0
            i += 0
            input()
        elif diff > 150 and diff < 350:
            bit_reg += '0'
        elif diff > 400 and diff < 600:
            bit_reg += '1'

        if len(bit_reg) == 2:
            if bit_reg == '11':
                bits+='1'
                bit_reg=''
            elif bit_reg == '00':
                bits+='0'
                bit_reg=''
            else:
                print("Bit reg mismatch!")
                print(f"line: {i}, edge: {edge_count}")
                exit()
            #if '\n' in bits: print(f"Bits: {bits}")

        #input()
        if i > thresh:
            print(f"diff: {diff}, {events[i-1][1]} -> {events[i][1]}, line: {i}")
            print(f"Edge count: {edge_count}")
            print(f"Bit reg: {bit_reg}")
            input()
        #if '\n' in bits: input()

    bits+=''
    head, data =  bits.split('\n')
    print(head.index('0'))
    print(data.index('0'))
    print(head[-32:])
    print(data[-32:])
    print(head[2048:2048+9])
    print(data[2048:2048+9])

    print(len(head[2048+9:-32-16]))
    print(len(data[2048+9:-32-16]))
    return bits

class DecodeError(Exception): pass

def to_diffs(ts):
    diffs = [(last[0] - nxt[0]) for nxt, last in pairwise(ts)]
    return diffs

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

def to_bytes(block):
    b1 = decode(block)
    bytes_1 = [b1[i:i+8] for i in range(0, len(b1), 8)]
    return bytes_1

def parse_header_bytes(block):
    info = {
            'file_encoding': 1,
            'file_name': 8,
            'file_type': 1,
            'file_size': 2,
            'load_offset': 2,
            'load_seg': 2,
            'reserved': 1,
            }

    info2 = {}
    for k,v in info.items():
        data = [block.pop(0) for _ in range(v)]
        print(k, data)
        info2[k] = data

    info2['file_size'] = ''.join([x[::-1] for x in info2['file_size']][::-1])
    info2['load_offset'] = ''.join([x[::-1] for x in info2['load_offset']][::-1])
    info2['load_seg'] = ''.join([x[::-1] for x in info2['load_seg']][::-1])

    return info2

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

    rem = 0xFFFF
    for bits in bytes_block:
        rem = update_crc(rem, int(bits,2))

    crc = hex(rem)
    if crc != '0x1d0f':
        raise DecodeError(f"CRC failed! {crc}")

    foot = len(''.join(footer))
    if foot < 30:
        raise DecodeError(f"Short footer! {foot}")

def more_bits(ts):
    diffs = to_diffs(ts)

    i = 0
    while diffs[i] < 1e4: i += 1
    block_1, *blocks = split_blocks(diffs)

    block_1, *blocks = sync_header(block_1), [sync_header(b) for b in blocks]

    bytes_1, *byte_blocks = to_bytes(block_1), [to_bytes(*b) for b in blocks][0]
    print(len(byte_blocks))

    footer_crc(bytes_1)

    header_info = parse_header_bytes(bytes_1)

    print()
    print(f"Header info:")
    print(header_info)
    for k,v in header_info.items():
        print(k)
        if isinstance(v, list):
            print(len(v))
            for x in v:
                print(hex(int(x,2)))
        else:
            print(hex(int(v,2)))
    print()

    data = []
    for b in byte_blocks:
        footer_crc(b)
        size_d = int(b.pop(0),2)

        d = [chr(int(x,2)) for x in b]
        data += [''.join(d[:size_d-1])]

    print(data)

if __name__ == "__main__":
    with open('hi.raw','r') as f:
        events = [tuple(line.strip().split(',')) for line in f]
        events = [(int(a),'0' if int(b) == 1 else '1') for a,b in events]
    more_bits(events)


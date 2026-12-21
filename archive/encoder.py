
class EncodeError(Exception):
    pass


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


def split_header_info(text):
    if not text.startswith('0xa5'):
        raise EncodeError(f"Header doesn't start with a5!")

    text = text.split('\n')

    info = {
        'file_encoding': 1,
        'file_name': 8,
        'file_type': 1,
        'file_size': 2,
        'load_seg': 2,
        'load_offset': 2,
        'reserved': 1,
        'crc': 2,
    }

    file_encoding = text[0].split(' ')
    file_name = text[1].split(' ')
    file_type = text[2].split(' ')
    file_size = text[3].split(' ')
    load_seg = text[4].split(' ')
    load_offset = text[5].split(' ')
    reserved = text[6].split(' ')

    from itertools import chain
    header_base = list(chain(
        *[file_encoding,
          file_name,
          file_type,
          file_size,
          load_seg,
          load_offset,
          reserved,]
    ))

    return header_base


def split_data_info(text):
    data = [hex(ord(c)) for c in text]
    data = [hex(len(data) + 1)] + data
    return data


def splice_crc(data, padding=1):
    front_padding = ['0 0x16']
    data_padding = data + [hex(padding)] * (256-len(data))

    rem = 0xFFFF
    for bits in data_padding:
        rem = update_crc(rem, int(bits, 16))

        crc_bytes = (~rem & 0xFFFF).to_bytes(2, 'big')
        crc = [hex(b) for b in crc_bytes]

    return front_padding + data_padding + crc


if __name__ == "__main__":
    import sys

    usage = "usage: encoder.py [CONTAINER.txt|-]"
    args = sys.argv[1:]
    if args and args[0] in ('-h', '--help'):
        print(usage)
        raise SystemExit(0)

    source = args[0] if args else '-'
    if source == '-':
        if sys.stdin.isatty():
            raise SystemExit(usage)
        lines = sys.stdin.read()
    else:
        with open(source, "r") as f:
            lines = f.read()

    lines = lines.replace('\r\n', '\n').replace('\r', '\n')
    header_text, data_text = lines.split('\n\n')

    if data_text.endswith('\n'):
        data_text = data_text.replace('\n', '\r').replace('\n\r', '\r')

    header_bits = split_header_info(header_text)
    header_and_crc = splice_crc(header_bits, padding=1)

    data_bits = split_data_info(data_text)
    data_and_crc = splice_crc(data_bits, padding=0)

    out = ' '.join([x for x in header_and_crc])
    print(out)
    out = ' '.join([x for x in data_and_crc])
    print(out)

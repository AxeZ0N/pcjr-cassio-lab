
def test_crc(infile, expected):
    with open(infile, 'r') as f:
        lines = f.read().strip().splitlines()
    header,data = lines
    tokens = header.split()
    data_bytes = tokens[2:-2]

    from cassio.crc import crc16
    final = crc16(data_bytes)
    assert final == expected, f"{final} != {expected}"

if __name__ == "__main__":
    test_crc("hi.hex", bytes([0x31,0x8e]))

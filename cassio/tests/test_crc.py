from cassio.crc import crc16

def test_crc(infile, expected):
    with open(infile, 'r') as f:
        blocks = f.read().strip().splitlines()
    tokens = [b.split() for b in blocks]

    for bb in tokens:
        final = crc16(bytes([int(x,16) for x in bb[2:-2]]))
        file = bytes([int(b,16) for b in bb[-2:]])
        print(f"Final: {final.hex()}, File: {file.hex()}")
        assert final == file

if __name__ == "__main__":
    test_crc("hi.hex", bytes([0x31,0x8e]))

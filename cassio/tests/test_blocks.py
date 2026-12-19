from cassio.blocks import HeaderBlock, DataBlock, PaddedBlock

def test_blocks(infile):
    with open(infile, 'r') as f:
        blocks = f.read().strip().splitlines()
    tokens = [b.split() for b in blocks]

    hdr_ref = [int(x,16) for x in tokens[0]]
    data_ref = [int(x,16) for x in tokens[1]]

    h_size, d_size = 17, int(tokens[1][2],16)-1
    h_bytes = bytes([int(x,16) for x in tokens[0][2:h_size+2]])
    d_bytes = bytes([int(x,16) for x in tokens[1][3:d_size+3]])

    h, d = HeaderBlock(h_bytes), DataBlock(d_bytes)
    print(f"Header:\n{h.data.hex(' ')}\nLen: {len(h.data)}")
    print(f"Data:\n{d.data.hex(' ')}\nLen: {len(d.data)}")
    print(f"Data str:\n{[chr(x) for x in d_bytes]}")


    hp, dp = h.pad(), d.pad()
    assert bytes(hdr_ref[1:]) == hp.data, f"{bytes(hdr_ref[1:])}, {hp.data}"
    assert bytes(data_ref[1:]) == dp.data, f"{bytes(data_ref[1:])}, {dp.data}"

    hup, dup = hp.unpad_header(), dp.unpad_data()
    assert h.data ==  hup.data, f"{h.data}, {hup.data}"
    assert d.data == dup.data, f"{d.data}, {dup.data}"

    hfh, dfh = hp.from_hex(blocks[0]), dp.from_hex(blocks[1])
    assert hp.data ==  hfh.data, f"{hp.data}, {hfh.data}"
    assert dp.data == dfh.data, f"{dp.data}, {dfh.data}"

    hth, dth = hp.to_hex(), dp.to_hex()
    assert blocks[0] ==  hth, f"{blocks[0]}, {hth}"
    assert blocks[1] == dth, f"{blocks[1]}, {dth}"

if __name__ == "__main__":
    test_blocks("hi.hex")

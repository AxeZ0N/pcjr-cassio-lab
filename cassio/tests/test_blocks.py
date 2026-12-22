import unittest
from pathlib import Path

from cassio.blocks import (
    DATA_BYTES,
    HEADER_BYTES,
    MAX_DATA_BYTES,
    SYNC_BYTE,
    WIRE_BYTES,
    DataBlock,
    HeaderBlock,
    PaddedBlock,
)
from cassio.crc import crc16


HEX_PATH = Path(__file__).resolve().parents[2] / "golden" / "hi.hex"
GOLDEN_HEADER = bytes.fromhex("a548492020202020204011006000fc1200")
GOLDEN_DATA = b'1 PRINT "Hello!"\r'


def golden_lines() -> list[str]:
    return HEX_PATH.read_text(encoding="ascii").splitlines()


def wire_with(data: bytes, crc: bytes | None = None) -> bytes:
    if crc is None:
        crc = crc16(data)
    return bytes([SYNC_BYTE]) + data + crc


class GoldenBlockTests(unittest.TestCase):
    def test_hex_roundtrip(self) -> None:
        for line in golden_lines():
            with self.subTest(line=line[:16]):
                block = PaddedBlock.from_hex(line)
                self.assertEqual(len(block.wire), WIRE_BYTES)
                self.assertEqual(block.to_hex(), line)

    def test_header_roundtrip(self) -> None:
        wire = PaddedBlock.from_hex(golden_lines()[0])
        header = wire.unpad_header()

        self.assertEqual(header.data, GOLDEN_HEADER)
        self.assertEqual(header.pad().wire, wire.wire)

    def test_data_roundtrip(self) -> None:
        wire = PaddedBlock.from_hex(golden_lines()[1])
        data = wire.unpad_data()

        self.assertEqual(data.data, GOLDEN_DATA)
        self.assertEqual(data.pad().wire, wire.wire)

    def test_header_padding(self) -> None:
        wire = PaddedBlock.from_hex(golden_lines()[0]).wire

        self.assertEqual(wire[1:1 + HEADER_BYTES], GOLDEN_HEADER)
        self.assertEqual(wire[1 + HEADER_BYTES:1 + DATA_BYTES], b"\x01" * 239)

    def test_data_padding(self) -> None:
        wire = PaddedBlock.from_hex(golden_lines()[1]).wire
        length = len(GOLDEN_DATA) + 1

        self.assertEqual(wire[1], length)
        self.assertEqual(wire[2:2 + len(GOLDEN_DATA)], GOLDEN_DATA)
        self.assertEqual(
            wire[2 + len(GOLDEN_DATA):1 + DATA_BYTES],
            b"\x00" * (DATA_BYTES - length),
        )


class HeaderBlockTests(unittest.TestCase):
    def test_requires_seventeen_bytes(self) -> None:
        for size in (0, 16, 18):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    HeaderBlock(b"\x00" * size)

    def test_pad(self) -> None:
        block = HeaderBlock(GOLDEN_HEADER).pad()

        self.assertEqual(len(block.wire), WIRE_BYTES)
        self.assertEqual(block.wire[0], SYNC_BYTE)
        self.assertEqual(block.wire[1:1 + HEADER_BYTES], GOLDEN_HEADER)
        self.assertEqual(block.wire[1 + HEADER_BYTES:1 + DATA_BYTES], b"\x01" * 239)
        self.assertEqual(block.unpad_header().data, GOLDEN_HEADER)


class DataBlockTests(unittest.TestCase):
    def test_accepts_empty_payload(self) -> None:
        block = DataBlock(b"").pad()

        self.assertEqual(block.wire[1], 1)
        self.assertEqual(block.wire[2:1 + DATA_BYTES], b"\x00" * 255)
        self.assertEqual(block.unpad_data().data, b"")

    def test_accepts_max_payload(self) -> None:
        payload = bytes(range(MAX_DATA_BYTES))
        block = DataBlock(payload).pad()

        self.assertEqual(block.wire[1], 0)
        self.assertEqual(block.wire[2:2 + MAX_DATA_BYTES], payload)
        self.assertEqual(block.wire[2 + MAX_DATA_BYTES:1 + DATA_BYTES], b"")
        self.assertEqual(block.unpad_data().data, payload)

    def test_length_byte_boundaries(self) -> None:
        for size in (0, 1, 2, MAX_DATA_BYTES - 1, MAX_DATA_BYTES):
            with self.subTest(size=size):
                payload = bytes(range(size))
                block = DataBlock(payload).pad()
                expected_length = 0 if size == MAX_DATA_BYTES else size + 1

                self.assertEqual(block.wire[1], expected_length)
                self.assertEqual(block.unpad_data().data, payload)

    def test_rejects_oversize_payload(self) -> None:
        with self.assertRaises(ValueError):
            DataBlock(b"\x00" * (MAX_DATA_BYTES + 1))


class PaddedBlockTests(unittest.TestCase):
    def test_valid_wire_block(self) -> None:
        block = PaddedBlock(wire_with(bytes(range(DATA_BYTES))))

        self.assertEqual(len(block.wire), WIRE_BYTES)

    def test_rejects_wrong_length(self) -> None:
        for size in (0, WIRE_BYTES - 1, WIRE_BYTES + 1):
            with self.subTest(size=size):
                with self.assertRaises(ValueError):
                    PaddedBlock(b"\x16" * size)

    def test_rejects_wrong_sync_byte(self) -> None:
        data = bytes(DATA_BYTES)
        with self.assertRaises(ValueError):
            PaddedBlock(bytes([0x17]) + data + crc16(data))

    def test_rejects_wrong_crc(self) -> None:
        data = bytes(DATA_BYTES)
        with self.assertRaises(ValueError):
            PaddedBlock(wire_with(data, b"\x00\x00"))

    def test_rejects_bad_header_padding(self) -> None:
        data = bytearray(PaddedBlock.from_hex(golden_lines()[0]).wire[1:1 + DATA_BYTES])
        data[HEADER_BYTES] = 0x02

        with self.assertRaises(ValueError):
            PaddedBlock(wire_with(bytes(data))).unpad_header()

    def test_zero_length_byte_means_full_payload(self) -> None:
        payload = bytes(range(MAX_DATA_BYTES))
        data = bytes([0]) + payload

        block = PaddedBlock(wire_with(data))

        self.assertEqual(block.unpad_data().data, payload)

    def test_ignores_nonzero_data_fill(self) -> None:
        golden = bytearray(
            PaddedBlock.from_hex(golden_lines()[1]).wire[1:1 + DATA_BYTES]
        )
        fill_start = 1 + len(GOLDEN_DATA)

        for fill in (b"\x49", b"\x31\x0a\x68"):
            with self.subTest(fill=fill):
                data = bytearray(golden)
                for offset in range(fill_start, len(data)):
                    data[offset] = fill[(offset - fill_start) % len(fill)]

                block = PaddedBlock(wire_with(bytes(data)))

                self.assertEqual(block.unpad_data().data, GOLDEN_DATA)

    def test_writer_uses_canonical_zero_fill(self) -> None:
        wire = DataBlock(GOLDEN_DATA).pad().wire
        fill_start = 2 + len(GOLDEN_DATA)

        self.assertEqual(
            wire[fill_start:1 + DATA_BYTES],
            b"\x00" * (DATA_BYTES - (1 + len(GOLDEN_DATA))),
        )


class HexCodecTests(unittest.TestCase):
    def test_rejects_nonzero_sync_bit(self) -> None:
        tokens = golden_lines()[0].split()
        tokens[0] = "1"

        with self.assertRaises(ValueError):
            PaddedBlock.from_hex(" ".join(tokens))

    def test_rejects_wrong_token_count(self) -> None:
        line = golden_lines()[0]

        with self.assertRaises(ValueError):
            PaddedBlock.from_hex(line + " 0x00")
        with self.assertRaises(ValueError):
            PaddedBlock.from_hex(" ".join(line.split()[:-1]))

    def test_rejects_invalid_byte_token(self) -> None:
        line = golden_lines()[0]
        for token in ("0x100", "a5", "0x0a5", "0xa_5", "+0xa5"):
            tokens = line.split()
            tokens[2] = token
            with self.subTest(token=token):
                with self.assertRaises(ValueError):
                    PaddedBlock.from_hex(" ".join(tokens))

    def test_rejects_bad_crc(self) -> None:
        tokens = golden_lines()[0].split()
        tokens[-1] = "0x00"

        with self.assertRaises(ValueError):
            PaddedBlock.from_hex(" ".join(tokens))

    def test_rejects_empty_line(self) -> None:
        with self.assertRaises(ValueError):
            PaddedBlock.from_hex("")


if __name__ == "__main__":
    unittest.main()

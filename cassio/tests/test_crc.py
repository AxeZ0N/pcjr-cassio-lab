import unittest
from pathlib import Path

from cassio.crc import crc16


HEX_PATH = Path(__file__).resolve().parents[2] / "golden" / "hi.hex"


def golden_lines() -> list[str]:
    return HEX_PATH.read_text(encoding="ascii").splitlines()


class Crc16Tests(unittest.TestCase):
    def test_empty_input(self) -> None:
        self.assertEqual(crc16(b""), b"\x00\x00")

    def test_known_vector(self) -> None:
        self.assertEqual(crc16(b"123456789"), bytes.fromhex("d64e"))

    def test_golden_blocks(self) -> None:
        for line in golden_lines():
            tokens = line.split()
            data = bytes(int(token, 16) for token in tokens[2:-2])
            expected = bytes(int(token, 16) for token in tokens[-2:])
            with self.subTest(crc=expected.hex()):
                self.assertEqual(crc16(data), expected)

    def test_result_is_two_bytes(self) -> None:
        self.assertEqual(len(crc16(bytes(range(256)))), 2)


if __name__ == "__main__":
    unittest.main()

import unittest
from pathlib import Path

from cassio import inspect

ROOT = Path(__file__).resolve().parents[2]
GOLDEN_HEX = (ROOT / "hi.hex").read_text(encoding="ascii")
GOLDEN_TXT = (ROOT / "hi.txt").read_text(encoding="ascii")
GOLDEN_RAW = (ROOT / "hi.raw").read_text(encoding="ascii")


class InspectTests(unittest.TestCase):
    HEADER_LINES = [
        "name: 'HI'",
        "type: ASCII (0x40)",
        "size: 17",
        "load: 0060:12fc",
        "reserved: 0x00",
    ]

    def test_hex_view(self) -> None:
        text = inspect.render(GOLDEN_HEX, "hex")
        self.assertIn("hex wire blocks: 2\n", text)
        for line in self.HEADER_LINES:
            self.assertIn(f"    {line}\n", text)
        self.assertIn("  data: 17 bytes\n", text)
        self.assertIn("  payload: b'1 PRINT \"Hello!\"\\r'\n", text)

    def test_txt_view(self) -> None:
        text = inspect.render(GOLDEN_TXT, "txt")
        self.assertTrue(text.startswith("clean CasFile text\nheader:\n"))
        for line in self.HEADER_LINES:
            self.assertIn(f"  {line}\n", text)
        self.assertIn("payload: 17 bytes\n", text)
        self.assertIn("  b'1 PRINT \"Hello!\"\\r'\n", text)

    def test_raw_view(self) -> None:
        text = inspect.render(GOLDEN_RAW, "raw")
        self.assertTrue(text.startswith("raw capture\nticks: 16608\n"))
        self.assertIn("block gaps: 1\n", text)

    def test_sniffs_unknown_paths(self) -> None:
        for text, expected in (
            (GOLDEN_HEX, "hex"),
            (GOLDEN_TXT, "txt"),
            (GOLDEN_RAW, "raw"),
        ):
            self.assertEqual(inspect.detect_format("stdin", text), expected)

    def test_prefers_known_suffix(self) -> None:
        self.assertEqual(inspect.detect_format("capture.HEX", "0,0\n"), "hex")

    def test_rejects_unknown_format(self) -> None:
        with self.assertRaises(ValueError):
            inspect.detect_format("unknown.dat", "hello\n")

    def test_rejects_unknown_kind(self) -> None:
        with self.assertRaises(ValueError):
            inspect.render("", "cas")


if __name__ == "__main__":
    unittest.main()

import unittest
from pathlib import Path

from cassio import inspect

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "golden"
GOLDEN_HEX = (GOLDEN / "hi.hex").read_text(encoding="ascii")
GOLDEN_TXT = (GOLDEN / "hi.txt").read_text(encoding="ascii")
GOLDEN_RAW = (GOLDEN / "hi.raw").read_text(encoding="ascii")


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

    def test_txt_view_multi_record(self) -> None:
        header = GOLDEN_TXT.split("\n\n")[0]
        text = header + "\n\n" + "A" * 255 + "B\n"

        view = inspect.render(text, "txt")

        self.assertIn("records: 2\n", view)
        self.assertIn("payload: 257 bytes\n", view)

    def test_raw_view(self) -> None:
        self.assertEqual(
            inspect.render(GOLDEN_RAW, "raw"),
            "raw capture\n"
            "ticks: 16608\n"
            "first tick: 0\n"
            "last tick: 6829928\n"
            "normalized durations: 16606\n"
            "zero halves (150..350 us): count 7612, 209..290 us, avg 248.1 us\n"
            "one halves (400..600 us): count 8993, 455..535 us, avg 496.2 us\n"
            "block gaps (>=450000 us): count 1, 479181 us\n"
            "other durations: count 0\n",
        )

    def test_raw_view_classifies_other_durations(self) -> None:
        ticks = [0, 1000, 1250, 1750, 1950, 2320, 452320]
        text = "".join(
            f"{tick},{index % 2}\n" for index, tick in enumerate(ticks)
        )
        self.assertEqual(
            inspect.render(text, "raw"),
            "raw capture\n"
            "ticks: 7\n"
            "first tick: 0\n"
            "last tick: 452320\n"
            "normalized durations: 5\n"
            "zero halves (150..350 us): count 2, 200..250 us, avg 225.0 us\n"
            "one halves (400..600 us): count 1, 500 us, avg 500.0 us\n"
            "block gaps (>=450000 us): count 1, 450000 us\n"
            "other durations: count 1, 370 us, avg 370.0 us\n",
        )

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

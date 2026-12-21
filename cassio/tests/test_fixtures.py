import unittest
from pathlib import Path

from cassio import framing, raw
from cassio.blocks import PaddedBlock

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


class FixtureTests(unittest.TestCase):
    """Step 6 fixture gates; skip until the capture artifacts exist."""

    def fixture_paths(self, name: str) -> tuple[Path, Path, Path]:
        directory = FIXTURES / name
        paths = (
            directory / f"{name}.raw",
            directory / f"{name}.txt",
            directory / f"{name}.hex",
        )
        missing = [
            str(path.relative_to(FIXTURES))
            for path in paths
            if not path.is_file()
        ]
        if missing:
            self.skipTest(f"{name} fixture pending: missing {', '.join(missing)}")
        return paths

    def assert_wire_roundtrip(self, name: str) -> None:
        raw_path, _txt_path, hex_path = self.fixture_paths(name)
        with raw_path.open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        decoded = list(framing.unframe(raw.durations_from_ticks(ticks)))
        expected = [
            PaddedBlock.from_hex(line)
            for line in hex_path.read_text(encoding="ascii").splitlines()
        ]
        self.assertEqual(decoded, expected)

    # Gate assertions beyond the wire roundtrip wait for fixture evidence.
    def test_fix_01_empty(self) -> None:
        self.assert_wire_roundtrip("empty")

    def test_fix_02_full(self) -> None:
        self.assert_wire_roundtrip("full")

    def test_fix_03_full_plus_one(self) -> None:
        self.assert_wire_roundtrip("full+1")

    def test_fix_04_multi(self) -> None:
        self.assert_wire_roundtrip("multi")


if __name__ == "__main__":
    unittest.main()

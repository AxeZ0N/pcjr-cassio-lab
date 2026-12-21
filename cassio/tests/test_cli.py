import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from cassio import cli

ROOT = Path(__file__).resolve().parents[2]
GOLDEN_HEX = (ROOT / "hi.hex").read_text(encoding="ascii")
GOLDEN_TXT = (ROOT / "hi.txt").read_text(encoding="ascii")
LEGACY_TXT = (ROOT / "hi.legacy.txt").read_text(encoding="ascii")


class EncodeDecodeCliTests(unittest.TestCase):
    def test_encode_golden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            cli.encode_py(str(ROOT / "hi.txt"), str(outfile))

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)

    def test_decode_golden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.txt")
            cli.decode_py(str(ROOT / "hi.hex"), str(outfile))

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_TXT)

    def test_encode_rejects_legacy_txt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            infile = Path(directory, "hi.legacy.txt")
            infile.write_text(LEGACY_TXT, encoding="ascii")
            with self.assertRaises(ValueError):
                cli.encode_py(str(infile), str(Path(directory, "out.hex")))

    def test_encode_decode_stdio_roundtrip(self) -> None:
        encoded = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(GOLDEN_TXT)), \
                redirect_stdout(encoded):
            cli.encode_py(cli.STDIN, cli.STDOUT)

        decoded = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(encoded.getvalue())), \
                redirect_stdout(decoded):
            cli.decode_py(cli.STDIN, cli.STDOUT)

        self.assertEqual(encoded.getvalue(), GOLDEN_HEX)
        self.assertEqual(decoded.getvalue(), GOLDEN_TXT)


if __name__ == "__main__":
    unittest.main()

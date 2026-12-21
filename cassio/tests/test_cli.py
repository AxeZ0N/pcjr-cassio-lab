import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from cassio import cli, raw
from cassio.framing import DecodeError
from cassio.transport import FakeTransport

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


class FrameUnframeCliTests(unittest.TestCase):
    def test_frame_writes_canonical_ticks_and_unframes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            raw_path = Path(directory, "hi.raw")
            out_path = Path(directory, "roundtrip.hex")
            cli.frame_py(str(ROOT / "hi.hex"), str(raw_path))

            with raw_path.open(encoding="ascii") as stream:
                ticks = raw.read_raw(stream)
            self.assertEqual(ticks[:2], [0, 1])

            cli.unframe_py(str(raw_path), str(out_path))
            self.assertEqual(out_path.read_text(encoding="ascii"), GOLDEN_HEX)

    def test_unframe_golden_hi_raw(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            cli.unframe_py(str(ROOT / "hi.raw"), str(outfile))

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)

    def test_frame_unframe_stdio_roundtrip(self) -> None:
        framed = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(GOLDEN_HEX)), \
                redirect_stdout(framed):
            cli.frame_py(cli.STDIN, cli.STDOUT)

        unframed = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(framed.getvalue())), \
                redirect_stdout(unframed):
            cli.unframe_py(cli.STDIN, cli.STDOUT)

        self.assertEqual(unframed.getvalue(), GOLDEN_HEX)

    def test_unframe_rejects_invalid_raw(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            infile = Path(directory, "bad.raw")
            infile.write_text("not,raw\n", encoding="ascii")
            with self.assertRaises(ValueError):
                cli.unframe_py(str(infile), str(Path(directory, "out.hex")))


class SaveCliTests(unittest.TestCase):
    def test_save_golden_with_raw(self) -> None:
        with (ROOT / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)

        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            raw_outfile = Path(directory, "hi.raw")
            cli.save_py(
                "CAS1:HI", str(outfile), transport, mode="B",
                raw_outfile=str(raw_outfile),
            )

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)
            self.assertEqual(
                raw_outfile.read_text(encoding="ascii"),
                (ROOT / "hi.raw").read_text(encoding="ascii"),
            )
        self.assertEqual(transport.capture_calls, [("CAS1:HI", "B")])

    def test_save_writes_raw_before_unframe_failure(self) -> None:
        transport = FakeTransport(ticks=[0, 1, 1001])
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "bad.hex")
            raw_outfile = Path(directory, "bad.raw")
            with self.assertRaises(DecodeError):
                cli.save_py(
                    "CAS1:BAD", str(outfile), transport,
                    raw_outfile=str(raw_outfile),
                )

            self.assertFalse(outfile.exists())
            self.assertEqual(
                raw_outfile.read_text(encoding="ascii"),
                "0,0\n1,1\n1001,0\n",
            )

    def test_main_save_wires_options(self) -> None:
        with (ROOT / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            raw_outfile = Path(directory, "hi.raw")
            argv = [
                "cassio", "save", "CAS1:HI",
                "-o", str(outfile),
                "--raw", str(raw_outfile),
                "--mode", "B",
            ]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(
                        cli, "PigpioTransport", return_value=transport
                    ):
                cli.main()

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)
            self.assertTrue(raw_outfile.is_file())
        self.assertEqual(transport.capture_calls, [("CAS1:HI", "B")])



class InspectCliTests(unittest.TestCase):
    HEADER_LINES = [
        "name: 'HI'",
        "type: ASCII (0x40)",
        "size: 17",
        "load: 0060:12fc",
        "reserved: 0x00",
    ]

    def inspect(self, path: Path) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            cli.inspect_py(str(path))
        return out.getvalue()

    def test_inspect_hex(self) -> None:
        text = self.inspect(ROOT / "hi.hex")
        self.assertIn("hex wire blocks: 2\n", text)
        for line in self.HEADER_LINES:
            self.assertIn(f"    {line}\n", text)
        self.assertIn("  data: 17 bytes\n", text)
        self.assertIn("  payload: b'1 PRINT \"Hello!\"\\r'\n", text)

    def test_inspect_txt(self) -> None:
        text = self.inspect(ROOT / "hi.txt")
        self.assertTrue(text.startswith("clean CasFile text\nheader:\n"))
        for line in self.HEADER_LINES:
            self.assertIn(f"  {line}\n", text)
        self.assertIn("payload: 17 bytes\n", text)
        self.assertIn("  b'1 PRINT \"Hello!\"\\r'\n", text)

    def test_inspect_raw(self) -> None:
        text = self.inspect(ROOT / "hi.raw")
        self.assertTrue(text.startswith("raw capture\nticks: 16608\n"))
        self.assertIn("block gaps: 1\n", text)

    def test_inspect_sniffs_stdin(self) -> None:
        for text, expected in (
            (GOLDEN_HEX, "hex wire blocks: 2"),
            (GOLDEN_TXT, "clean CasFile text"),
            ((ROOT / "hi.raw").read_text(encoding="ascii"), "raw capture"),
        ):
            out = io.StringIO()
            with mock.patch.object(sys, "stdin", io.StringIO(text)), \
                    redirect_stdout(out):
                cli.inspect_py(cli.STDIN, cli.STDOUT)
            self.assertIn(expected, out.getvalue())

    def test_inspect_rejects_unknown_format(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            infile = Path(directory, "unknown.dat")
            infile.write_text("hello\n", encoding="ascii")
            with self.assertRaises(ValueError):
                cli.inspect_py(str(infile), cli.STDOUT)


if __name__ == "__main__":
    unittest.main()

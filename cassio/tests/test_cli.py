import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from cassio import cli, raw
from cassio.framing import DecodeError
from cassio.transport import FakeTransport

ROOT = Path(__file__).resolve().parents[2]
GOLDEN = ROOT / "golden"
GOLDEN_HEX = (GOLDEN / "hi.hex").read_text(encoding="ascii")
GOLDEN_TXT = (GOLDEN / "hi.txt").read_text(encoding="ascii")
LEGACY_TXT = (GOLDEN / "hi.legacy.txt").read_text(encoding="ascii")


class EncodeDecodeCliTests(unittest.TestCase):
    def test_encode_golden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            cli.encode_py(str(GOLDEN / "hi.txt"), str(outfile))

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)

    def test_decode_golden(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.txt")
            cli.decode_py(str(GOLDEN / "hi.hex"), str(outfile))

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

    def test_encode_decode_multi_record_roundtrip(self) -> None:
        header = GOLDEN_TXT.split("\n\n")[0]
        text = header + "\n\n" + "A" * 255 + "B\n"

        encoded = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(text)), \
                redirect_stdout(encoded):
            cli.encode_py(cli.STDIN, cli.STDOUT)

        self.assertEqual(len(encoded.getvalue().splitlines()), 3)

        decoded = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(encoded.getvalue())), \
                redirect_stdout(decoded):
            cli.decode_py(cli.STDIN, cli.STDOUT)

        self.assertEqual(decoded.getvalue(), text)

    def test_encode_decode_empty_payload_roundtrip(self) -> None:
        lines = GOLDEN_TXT.splitlines()
        lines[3] = "0x0 0x0"
        header = "\n".join(lines[:7])
        text = header + "\n\n"

        encoded = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(text)), \
                redirect_stdout(encoded):
            cli.encode_py(cli.STDIN, cli.STDOUT)

        self.assertEqual(len(encoded.getvalue().splitlines()), 2)

        decoded = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(encoded.getvalue())), \
                redirect_stdout(decoded):
            cli.decode_py(cli.STDIN, cli.STDOUT)

        self.assertEqual(decoded.getvalue(), text)


class FrameUnframeCliTests(unittest.TestCase):
    def test_frame_writes_canonical_ticks_and_unframes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            raw_path = Path(directory, "hi.raw")
            out_path = Path(directory, "roundtrip.hex")
            cli.frame_py(str(GOLDEN / "hi.hex"), str(raw_path))

            with raw_path.open(encoding="ascii") as stream:
                ticks = raw.read_raw(stream)
            self.assertEqual(ticks[:2], [0, 1])

            cli.unframe_py(str(raw_path), str(out_path))
            self.assertEqual(out_path.read_text(encoding="ascii"), GOLDEN_HEX)

    def test_unframe_golden_hi_raw(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            cli.unframe_py(str(GOLDEN / "hi.raw"), str(outfile))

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
        with (GOLDEN / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)

        with tempfile.TemporaryDirectory() as directory, \
                redirect_stderr(io.StringIO()):
            outfile = Path(directory, "hi.hex")
            raw_outfile = Path(directory, "hi.raw")
            cli.save_py(
                "CAS1:HI", str(outfile), transport, mode=", B",
                raw_outfile=str(raw_outfile),
            )

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)
            self.assertEqual(
                raw_outfile.read_text(encoding="ascii"),
                (GOLDEN / "hi.raw").read_text(encoding="ascii"),
            )
        self.assertEqual(transport.capture_calls, [("CAS1:HI", ", B")])

    def test_save_writes_raw_before_unframe_failure(self) -> None:
        transport = FakeTransport(ticks=[0, 1, 1001])
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "bad.hex")
            raw_outfile = Path(directory, "bad.raw")
            stderr = io.StringIO()
            with self.assertRaises(DecodeError), redirect_stderr(stderr):
                cli.save_py(
                    "CAS1:BAD", str(outfile), transport,
                    raw_outfile=str(raw_outfile),
                )

            self.assertIn(
                f"raw evidence kept at {raw_outfile}", stderr.getvalue()
            )
            self.assertFalse(outfile.exists())
            self.assertEqual(
                raw_outfile.read_text(encoding="ascii"),
                "0,0\n1,1\n1001,0\n",
            )

    def test_main_save_wires_options(self) -> None:
        with (GOLDEN / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            raw_outfile = Path(directory, "hi.raw")
            argv = [
                "cassio", "save", "CAS1:HI",
                "-o", str(outfile),
                "--raw", str(raw_outfile),
                "--mode", ", B",
            ]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(
                        cli, "PigpioTransport", return_value=transport
                    ), redirect_stderr(io.StringIO()):
                cli.main()

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)
            self.assertTrue(raw_outfile.is_file())
        self.assertEqual(transport.capture_calls, [("CAS1:HI", ", B")])

    def test_main_save_wires_capture_params(self) -> None:
        with (GOLDEN / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            argv = [
                "cassio", "save", "CAS1:HI",
                "-o", str(outfile),
                "--glitch-us", "200",
                "--idle-ms", "10000",
                "--timeout-s", "30",
            ]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(
                        cli, "PigpioTransport", return_value=transport
                    ) as constructor:
                cli.main()

            constructor.assert_called_once_with(
                glitch_us=200, idle_ms=10000, timeout_s=30.0
            )

    def test_main_save_payload_wires_verbatim_payload(self) -> None:
        with (GOLDEN / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)
        payload = 'def seg= &hb860\nbsave "BINARY", 0, &h1000'
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            argv = [
                "cassio", "save",
                "-o", str(outfile),
                "--payload", payload,
            ]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(
                        cli, "PigpioTransport", return_value=transport
                    ), \
                    mock.patch.object(
                        transport, "capture", wraps=transport.capture
                    ) as capture:
                cli.main()

            self.assertEqual(outfile.read_text(encoding="ascii"), GOLDEN_HEX)
        self.assertEqual(capture.call_args.kwargs, {"payload": payload})

    def test_main_save_token_mode_sends_bare_save(self) -> None:
        with (GOLDEN / "hi.raw").open(encoding="ascii") as stream:
            ticks = raw.read_raw(stream)
        transport = FakeTransport(ticks=ticks)
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "hi.hex")
            argv = [
                "cassio", "save", "TOKEN",
                "--mode", "token",
                "-o", str(outfile),
            ]
            with mock.patch.object(sys, "argv", argv), \
                    mock.patch.object(
                        cli, "PigpioTransport", return_value=transport
                    ):
                cli.main()

        self.assertEqual(transport.capture_calls, [("TOKEN", "")])

    def test_main_save_bare_raw_derives_name(self) -> None:
        self.assertEqual(cli._resolve_raw_outfile("", "BINARY"), "BINARY.raw")
        with self.assertRaisesRegex(ValueError, "requires NAME"):
            cli._resolve_raw_outfile("", None)
        self.assertEqual(cli._resolve_raw_outfile("out.raw", None), "out.raw")

    def test_save_mode_suffix(self) -> None:
        self.assertEqual(cli._mode_suffix("A"), ", A")
        self.assertEqual(cli._mode_suffix(", B"), ", B")
        self.assertEqual(cli._mode_suffix("P"), ", P")
        self.assertEqual(cli._mode_suffix("token"), "")
        self.assertEqual(cli._mode_suffix("none"), "")

    def test_main_save_rejects_name_with_payload(self) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            with mock.patch.object(
                sys, "argv", ["cassio", "save", "BINARY", "--payload", "x"]
            ):
                cli.main()

    def test_main_save_rejects_missing_name_and_payload(self) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            with mock.patch.object(sys, "argv", ["cassio", "save"]):
                cli.main()


class InspectCliTests(unittest.TestCase):
    def test_inspect_writes_outfile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            outfile = Path(directory, "view.txt")
            cli.inspect_py(str(GOLDEN / "hi.hex"), str(outfile))

            text = outfile.read_text(encoding="ascii")
            self.assertIn("hex wire blocks: 2\n", text)

    def test_inspect_sniffs_stdin(self) -> None:
        for text, expected in (
            (GOLDEN_HEX, "hex wire blocks: 2"),
            (GOLDEN_TXT, "clean CasFile text"),
            ((GOLDEN / "hi.raw").read_text(encoding="ascii"), "raw capture"),
        ):
            out = io.StringIO()
            with mock.patch.object(sys, "stdin", io.StringIO(text)), \
                    redirect_stdout(out):
                cli.inspect_py(cli.STDIN, cli.STDOUT)
            self.assertIn(expected, out.getvalue())



class ParserTests(unittest.TestCase):
    def parse(self, argv: list[str]):
        return cli.build_parser().parse_args(argv)

    def parse_error(self, argv: list[str]) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            self.parse(argv)

    def test_file_commands_have_input_and_output(self) -> None:
        for command in ("encode", "decode", "frame", "unframe", "inspect"):
            with self.subTest(command=command):
                args = self.parse([command, "-i", "in", "-o", "out"])
                self.assertEqual((args.infile, args.outfile), ("in", "out"))
                self.assertFalse(hasattr(args, "fake"))

    def test_save_options(self) -> None:
        args = self.parse([
            "save", "CAS1:HI",
            "-o", "out.hex",
            "--raw", "out.raw",
            "--mode", ", B",
        ])
        self.assertEqual(args.name, "CAS1:HI")
        self.assertEqual(args.outfile, "out.hex")
        self.assertEqual(args.raw_outfile, "out.raw")
        self.assertEqual(args.mode, ", B")
        self.assertEqual(args.glitch_us, 150)
        self.assertEqual(args.idle_ms, 5000)
        self.assertEqual(args.timeout_s, 15.0)
        self.assertFalse(hasattr(args, "fake"))

    def test_load_options(self) -> None:
        args = self.parse(["load", "-i", "in.hex", "--fake"])
        self.assertEqual(args.infile, "in.hex")
        self.assertTrue(args.fake)
        self.assertFalse(hasattr(args, "outfile"))

    def test_load_rejects_outfile(self) -> None:
        self.parse_error(["load", "-i", "in.hex", "-o", "out"])

    def test_save_rejects_fake(self) -> None:
        self.parse_error(["save", "CAS1:HI", "--fake"])


if __name__ == "__main__":
    unittest.main()

"""
cli.py
Command-line interface for cassio.

Commands are named for the file boundary they cross:
    encode    .txt -> .hex
    decode    .hex -> .txt
    frame     .hex -> .raw (canonical)
    unframe   .raw -> .hex
    save      PCjr -> .hex (optional --raw evidence)
    load      .hex -> PCjr
    inspect   human-readable view (not a codec)

The CLI owns file serialization; library functions return blocks, ticks, or
durations, never formatted output that belongs to a command.
"""

import argparse
import io
import sys

from . import casfile, framing, inspect, raw
from .blocks import PaddedBlock
from .transport import FakeTransport, PigpioTransport, Transport

STDIN = "/dev/stdin"
STDOUT = "/dev/stdout"


def _read_text(path: str) -> str:
    if path == STDIN:
        return sys.stdin.read()
    with open(path, "r", encoding="ascii") as stream:
        return stream.read()


def _write_text(path: str, text: str) -> None:
    if path == STDOUT:
        sys.stdout.write(text)
        return
    with open(path, "w", encoding="ascii") as stream:
        stream.write(text)


def _parse_hex_blocks(text: str) -> list[PaddedBlock]:
    return [PaddedBlock.from_hex(line) for line in text.splitlines()]


def _render_hex(blocks: list[PaddedBlock]) -> str:
    return "".join(f"{block.to_hex()}\n" for block in blocks)


def _read_ticks(path: str) -> list[int]:
    if path == STDIN:
        return raw.read_raw(sys.stdin)
    with open(path, "r", encoding="ascii") as stream:
        return raw.read_raw(stream)


def _render_raw(ticks: list[int]) -> str:
    stream = io.StringIO()
    raw.write_raw(ticks, stream)
    return stream.getvalue()


def load_py(infile: str, transport: Transport) -> None:
    """.hex -> PaddedBlocks -> transport.send -> PCjr."""
    tx_blocks = _parse_hex_blocks(_read_text(infile))
    transport.send(tx_blocks)

    if transport.actual_s is not None:
        print(f"Actual tx time: {transport.actual_s:.3f}", file=sys.stderr)
    else:
        for i, block in enumerate(transport.sent[0]):
            print(f"Block #{i}:\n{block.to_hex()}", file=sys.stderr)
    print(f"Expected tx time: {transport.expected_s:.3f}", file=sys.stderr)


def encode_py(infile: str, outfile: str) -> None:
    """.txt -> CasFile -> logical blocks -> pad -> PaddedBlocks -> .hex."""
    cas = casfile.CasFile.from_txt(_read_text(infile))
    blocks = [block.pad() for block in cas.to_blocks()]
    _write_text(outfile, _render_hex(blocks))


def decode_py(infile: str, outfile: str) -> None:
    """.hex -> PaddedBlocks -> unpad -> CasFile -> .txt."""
    blocks = _parse_hex_blocks(_read_text(infile))
    if not blocks:
        raise ValueError("hex input must contain at least one block")
    logical = [blocks[0].unpad_header()]
    logical.extend(block.unpad_data() for block in blocks[1:])
    cas = casfile.CasFile.from_blocks(logical)
    _write_text(outfile, cas.to_txt())


def frame_py(infile: str, outfile: str) -> None:
    """.hex -> PaddedBlocks -> frame -> canonical .raw ticks."""
    blocks = _parse_hex_blocks(_read_text(infile))
    ticks = [0, 1]
    for duration in framing.frame(blocks):
        ticks.append(ticks[-1] + duration)
    _write_text(outfile, _render_raw(ticks))


def unframe_py(infile: str, outfile: str) -> None:
    """.raw -> ticks -> durations -> unframe -> PaddedBlocks -> .hex."""
    ticks = _read_ticks(infile)
    blocks = framing.unframe(raw.durations_from_ticks(ticks))
    _write_text(outfile, _render_hex(list(blocks)))


def _mode_suffix(mode: str) -> str:
    """Turn a mode name into the SAVE suffix; token/none means bare SAVE."""
    if mode.strip().lower() in ("", "none", "token", "tokenized"):
        return ""
    return ", " + mode.strip().strip(",").strip().upper()


def _resolve_raw_outfile(raw_outfile: str, name: str | None) -> str:
    """Resolve an explicit --raw path, or derive <NAME>.raw from a bare --raw."""
    if raw_outfile != "":
        return raw_outfile
    if name is None:
        raise ValueError("--raw without a path requires NAME")
    return f"{name}.raw"


def save_py(
    name: str | None,
    outfile: str,
    transport: Transport,
    mode: str = "A",
    raw_outfile: str | None = None,
    payload: str | None = None,
) -> None:
    """PCjr capture -> optional .raw evidence -> unframe -> .hex."""
    if payload is not None and name is not None:
        raise ValueError("save NAME cannot be combined with payload")
    if payload is None and name is None:
        raise ValueError("save requires NAME or payload")

    ticks = transport.capture(name or "", _mode_suffix(mode), payload=payload)
    if raw_outfile is not None:
        _write_text(raw_outfile, _render_raw(ticks))
        print(f"raw evidence: {raw_outfile}", file=sys.stderr)
    try:
        blocks = list(framing.unframe(raw.durations_from_ticks(ticks)))
    except Exception:
        if raw_outfile is not None:
            print(f"raw evidence kept at {raw_outfile}", file=sys.stderr)
        raise
    _write_text(outfile, _render_hex(blocks))


def inspect_py(infile: str, outfile: str = STDOUT) -> None:
    """Render a human-readable view of .raw, .hex, or .txt input."""
    text = _read_text(infile)
    kind = inspect.detect_format(infile, text)
    _write_text(outfile, inspect.render(text, kind))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)

    infile = argparse.ArgumentParser(add_help=False)
    infile.add_argument("-i", "--infile", default=STDIN)

    outfile = argparse.ArgumentParser(add_help=False)
    outfile.add_argument("-o", "--outfile", default=STDOUT)

    fake = argparse.ArgumentParser(add_help=False)
    fake.add_argument("--fake", action="store_true", default=False)

    for name, help_text in (
        ("encode", "encode .txt -> .hex"),
        ("decode", "decode .hex -> .txt"),
        ("frame", "frame .hex -> .raw"),
        ("unframe", "unframe .raw -> .hex"),
    ):
        commands.add_parser(name, help=help_text, parents=[infile, outfile])

    payload = argparse.ArgumentParser(add_help=False)
    payload.add_argument(
        "--payload",
        default=None,
        help="Verbatim command to type instead of a generated SAVE",
    )

    save = commands.add_parser(
        "save", help="save PCjr -> .hex", parents=[outfile, payload]
    )
    save.add_argument("name", nargs="?")
    save.add_argument(
        "--raw",
        dest="raw_outfile",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Write capture ticks to PATH; bare --raw derives <NAME>.raw",
    )
    save.add_argument(
        "--mode",
        default="A",
        help="SAVE mode: A (ASCII), P (protected), or token (bare SAVE)",
    )
    save.add_argument(
        "--glitch-us", type=int, default=150, help="Capture glitch filter in us"
    )
    save.add_argument(
        "--idle-ms", type=int, default=5000, help="Capture watchdog in ms"
    )
    save.add_argument(
        "--timeout-s", type=float, default=15.0, help="Capture inactivity timeout in s"
    )
    commands.add_parser(
        "load", help="load .hex -> PCjr", parents=[infile, fake]
    )
    commands.add_parser(
        "inspect",
        help="human-readable view (not a codec)",
        parents=[infile, outfile],
    )

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if getattr(args, "infile", None) == "-":
        args.infile = STDIN
    if getattr(args, "outfile", None) == "-":
        args.outfile = STDOUT
    if getattr(args, "raw_outfile", None) == "-":
        args.raw_outfile = STDOUT

    if getattr(args, "infile", None) == STDIN and sys.stdin.isatty():
        parser.error("no input file provided and nothing piped to stdin")

    if args.command == "encode":
        return encode_py(args.infile, args.outfile)
    elif args.command == "decode":
        return decode_py(args.infile, args.outfile)
    elif args.command == "frame":
        return frame_py(args.infile, args.outfile)
    elif args.command == "unframe":
        return unframe_py(args.infile, args.outfile)
    elif args.command == "save":
        if args.payload is not None and args.name is not None:
            parser.error("save NAME cannot be combined with --payload")
        if args.payload is None and args.name is None:
            parser.error("save requires NAME or --payload")
        try:
            raw_outfile = (
                None
                if args.raw_outfile is None
                else _resolve_raw_outfile(args.raw_outfile, args.name)
            )
        except ValueError as exc:
            parser.error(str(exc))
        if args.outfile == STDOUT and raw_outfile == STDOUT:
            parser.error("-o - and --raw - both write to stdout")
        return save_py(
            args.name,
            args.outfile,
            PigpioTransport(
                glitch_us=args.glitch_us,
                idle_ms=args.idle_ms,
                timeout_s=args.timeout_s,
            ),
            args.mode,
            raw_outfile,
            payload=args.payload,
        )
    elif args.command == "load":
        transport: Transport = FakeTransport() if args.fake else PigpioTransport()
        return load_py(args.infile, transport)
    elif args.command == "inspect":
        return inspect_py(args.infile, args.outfile)


if __name__ == "__main__":
    main()

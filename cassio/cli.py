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

from . import casfile, framing, raw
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
    """Minimal .hex -> PaddedBlock -> transport.send path."""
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


def save_py(
    name: str,
    outfile: str,
    transport: Transport,
    mode: str = "A",
    raw_outfile: str | None = None,
) -> None:
    """PCjr capture -> optional .raw evidence -> unframe -> .hex."""
    ticks = transport.capture(name, mode)
    if raw_outfile is not None:
        _write_text(raw_outfile, _render_raw(ticks))
    blocks = framing.unframe(raw.durations_from_ticks(ticks))
    _write_text(outfile, _render_hex(list(blocks)))


def _inspect_format(path: str, text: str) -> str:
    """Use a known suffix, otherwise sniff the first non-empty line."""
    base = path.rsplit("/", 1)[-1]
    if path != STDIN and "." in base:
        suffix = base.rsplit(".", 1)[-1].lower()
        if suffix in ("raw", "hex", "txt"):
            return suffix

    for line in text.splitlines():
        if not line.strip():
            continue
        if "," in line:
            return "raw"
        if line.startswith("0xa5"):
            return "txt"
        if line.startswith("0 "):
            return "hex"
        break
    raise ValueError("cannot determine inspect format; expected .raw, .hex, or .txt")


def _header_lines(header: casfile.Header) -> list[str]:
    return [
        f"name: {header.name!r}",
        f"type: {header.kind.name} (0x{int(header.kind):02x})",
        f"size: {header.size}",
        f"load: {header.load_seg:04x}:{header.load_offset:04x}",
        f"reserved: 0x{header.reserved:02x}",
    ]


def _inspect_raw(text: str) -> list[str]:
    ticks = raw.read_raw(io.StringIO(text))
    durations = raw.durations_from_ticks(ticks)
    gaps = sum(duration >= framing.BLOCK_GAP_US for duration in durations)
    lines = [
        "raw capture",
        f"ticks: {len(ticks)}",
    ]
    if ticks:
        lines.append(f"first tick: {ticks[0]}")
        lines.append(f"last tick: {ticks[-1]}")
    lines.append(f"normalized durations: {len(durations)}")
    lines.append(f"block gaps: {gaps}")
    if durations:
        lines.append(f"duration range: {min(durations)}..{max(durations)} us")
    return lines


def _inspect_hex(text: str) -> list[str]:
    blocks = _parse_hex_blocks(text)
    lines = [f"hex wire blocks: {len(blocks)}"]
    for index, block in enumerate(blocks):
        lines.append(f"block {index}: 259 bytes, sync 0x{block.wire[0]:02x}, crc ok")
        if index == 0:
            header = casfile.Header.from_bytes(block.unpad_header().data)
            lines.append("  header:")
            lines.extend(f"    {line}" for line in _header_lines(header))
        else:
            data = block.unpad_data().data
            lines.append(f"  data: {len(data)} bytes")
            lines.append(f"  payload: {data!r}")
    return lines


def _inspect_txt(text: str) -> list[str]:
    cas = casfile.CasFile.from_txt(text)
    record = cas.records[0]
    lines = ["clean CasFile text", "header:"]
    lines.extend(f"  {line}" for line in _header_lines(cas.header))
    lines.append(f"payload: {len(record.data)} bytes")
    lines.append(f"  {record.data!r}")
    return lines


def inspect_py(infile: str, outfile: str = STDOUT) -> None:
    """Render a human-readable view of .raw, .hex, or .txt input."""
    text = _read_text(infile)
    kind = _inspect_format(infile, text)
    if kind == "raw":
        lines = _inspect_raw(text)
    elif kind == "hex":
        lines = _inspect_hex(text)
    else:
        lines = _inspect_txt(text)
    _write_text(outfile, "\n".join(lines) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)

    io_parser = argparse.ArgumentParser(add_help=False)
    io_parser.add_argument("-i", "--infile", default=STDIN)
    io_parser.add_argument("-o", "--outfile", default=STDOUT)

    tx_parser = argparse.ArgumentParser(add_help=False)
    tx_parser.add_argument("--fake", action="store_true", default=False)

    commands.add_parser("encode", help="encode .txt -> .hex",
                        parents=[io_parser])
    commands.add_parser("decode", help="decode .hex -> .txt",
                        parents=[io_parser])
    commands.add_parser("frame", help="frame .hex -> .raw",
                        parents=[io_parser])
    commands.add_parser("unframe", help="unframe .raw -> .hex",
                        parents=[io_parser])

    save_parser = argparse.ArgumentParser(add_help=False)
    save_parser.add_argument("name")
    save_parser.add_argument("-o", "--outfile", default=STDOUT)
    save_parser.add_argument("--raw", dest="raw_outfile", default=None)
    save_parser.add_argument("--mode", default="A")
    save_parser.add_argument("--fake", action="store_true", default=False)

    commands.add_parser("save", help="save PCjr -> .hex",
                        parents=[save_parser])
    commands.add_parser("load", help="load .hex -> PCjr",
                        parents=[io_parser, tx_parser])
    commands.add_parser("inspect", help="human-readable view (not a codec)",
                        parents=[io_parser])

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
        transport = FakeTransport() if args.fake else PigpioTransport()
        return save_py(
            args.name,
            args.outfile,
            transport,
            args.mode,
            args.raw_outfile,
        )
    elif args.command == "load":
        transport: Transport = FakeTransport() if args.fake else PigpioTransport()
        return load_py(args.infile, transport)
    elif args.command == "inspect":
        return inspect_py(args.infile, args.outfile)


if __name__ == "__main__":
    main()

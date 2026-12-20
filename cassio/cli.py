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

Compatibility note: encode/load below still use the legacy Block and
parse_container paths; decode is the legacy .raw -> .txt path. They migrate
to this command matrix in the CLI step.
"""

import argparse
import sys

from .blocks import PaddedBlock
from .transport import Transport, FakeTransport, PigpioTransport

from . import raw, framing, casfile

STDIN = "/dev/stdin"
STDOUT = "/dev/stdout"


def load_py(infile: str, transport: Transport) -> None:
    """
    Minimal .hex -> PaddedBlock -> transport.send path; full CLI composition
    and output migration follow in the CLI step.
    """
    with open(infile, 'r') as f: lines = f.read().strip().splitlines()

    tx_blocks = [PaddedBlock.from_hex(b) for b in lines]
    transport.send(tx_blocks)

    if transport.actual_s is not None:
        print(f"Actual tx time: {transport.actual_s:.3f}", file=sys.stderr)
    else:
        for i,b in enumerate(transport.sent[0]):
            print(f"Block #{i}:\n{b.to_hex()}", file=sys.stderr)
    print(f"Expected tx time: {transport.expected_s:.3f}", file=sys.stderr)


def save_py(infile: str, mode: str, outfile: str, transport: Transport) -> None:
    """
    Minimal PCjr -> transport.capture path -> .hex; full CLI composition 
    and output migration follow in the CLI step.
    """
    raw = transport.capture(infile, mode)
    print(raw)
    exit()

def decode_py(infile: str, outfile: str, stop_after: str) -> None:
    """
    New decode
    .hex -> PaddedBlock -> unpad -> CasFile -> .txt
    """
    with open(infile, 'r') as f:
        lines = f.read().splitlines()

    blks = []
    for line in lines:
        blks += [PaddedBlock.from_hex(line)]

    unpad = [blks[0].unpad_header()] + [b.unpad_data() for b in blks[1:]]

    cf = casfile.CasFile.from_blocks(unpad)

    with open(outfile, 'w') as f:
        f.write(cf.to_txt())


def _decode_py(infile: str, outfile: str, stop_after: str) -> None:
    """
    Legacy .raw -> .txt decode path; replaced by unframe + decode in the CLI
    step.
    """

    with open(infile, 'r') as f:
        edges = [
                int(line.split(',')[0])
                for line in f
                ]

    from itertools import pairwise
    diffs = [(last-nxt) for nxt,last in pairwise(edges)]

    header, data = raw.split_blocks(diffs)
    print(f"Header: {len(header)}, Data: {len(data)}")
    header_halves = framing.durations_to_bits(header)
    header_bits = raw.half_bits_to_bits(header_halves)
    print(f"Header: {len(header_bits)}")
    h_pilot, h_data, h_trail = raw.sync_block(header_bits)

    h_data = bytearray(int(h_data[:], 2).to_bytes(len(h_data[:]) // 8, 'big'))

    hb = casfile.Header.from_bytes(h_data[1:18])
    print(hb)

    print("data")

    data_halves = framing.durations_to_bits(data)
    data_bits = raw.half_bits_to_bits(data_halves)
    print(f"Data: {len(data_bits)}")
    d_pilot, d_data, d_trail = raw.sync_block(data_bits)

    d_data = bytearray(int(d_data[:], 2).to_bytes(len(d_data[:]) // 8, 'big'))

    db = casfile.Record(d_data[1:],True)
    print(db)

    cas_file = casfile.CasFile(hb,[db,])
    print(cas_file)
    with open(outfile, 'w') as f:
        f.write(render_container(cas_file))

    """
    input is .raw: 'tick, level\n' lines
    to be useful, ticks need to be turned into diffs
    the list of diffs can then be split into blocks by duration
    Starting from the start, the first diff >= 0.45s and < idle is a block boundary
    block boundaries get consumed, leaving only bit timings.
    bit timings get read until the first '0' bit, which is consumed.
    the same bit timing block is parsed backwards from the boundary until >= 30 '1' bits
    Leaving only the 260 data bytes. 1 sync, 17 header, 239 padding, 2 crc.
    via classify. Classify should return only 0 and 1, anything else is an error
    the blocks of half bits are converted to blocks of bits
    the blocks of bits are converted to blocks of hex
    bits -> Block.parse

    """


def encode_py(infile: str, outfile: str) -> None:
    """
    New encode
    .txt -> CasFile -> HeaderBlock|DataBlock -> PaddedBlock -> .hex
    """
    with open(infile, 'r') as f: lines = f.read()
    cf = casfile.CasFile.from_txt(lines)
    padded = [b.pad() for b in cf.to_blocks()]
    with open(outfile, 'w') as f: 
        for b in padded: f.write(b.to_hex()+'\n')


def _encode_py(infile: str, outfile: str) -> None:
    """
    Legacy .txt -> .hex path using parse_container and the temporary old block
    encoder; migrates to CasFile and PaddedBlock in the CLI step.
    """
    from . import blocks
    from .casfile import parse_container

    with open(infile, 'r') as f: lines = f.read()

    casfile = parse_container(lines)
    blocks_list = blocks.encode_blocks(casfile)
    out = '\n'.join([b.render() for b in blocks_list]) + '\n'

    with open(outfile, 'w') as f: f.write(out)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)

    io_parser = argparse.ArgumentParser(add_help=False)
    io_parser.add_argument("-i", "--infile", default=STDIN)
    io_parser.add_argument("-o", "--outfile", default=STDOUT)

    tx_parser = argparse.ArgumentParser(add_help=False)
    tx_parser.add_argument("--fake", action="store_true", default=False)
    tx_parser.add_argument("--mode", default="A")

    decode_parser = argparse.ArgumentParser(add_help=False)
    decode_parser.add_argument("--stop-after", default=None, type=str)

    commands.add_parser("encode", help="decode .raw -> .hex",
                        parents=[io_parser])
    commands.add_parser("decode", help="encode .txt -> .hex",
                        parents=[io_parser, decode_parser])

    commands.add_parser("load", help="load .hex -> PCjr",
                        parents=[io_parser, tx_parser])
    commands.add_parser("save", help="save PCjr -> .hex (--raw optional)", 
                        parents=[io_parser, tx_parser])


    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.infile == "-":
        args.infile = STDIN
    if args.outfile == "-":
        args.outfile = STDOUT

    if args.infile == STDIN and sys.stdin.isatty():
        parser.error("no input file provided and nothing piped to stdin")

    if args.command == "encode":
        return encode_py(args.infile, args.outfile)
    elif args.command == "decode":
        return decode_py(args.infile, args.outfile, args.stop_after)
    elif args.command == "load":
        transport: Transport = FakeTransport() if args.fake else PigpioTransport()
        return load_py(args.infile, transport)
    elif args.command == "save":
        transport: Transport = FakeTransport() if args.fake else PigpioTransport()
        return save_py(args.infile, args.mode, args.outfile, transport)


if __name__ == "__main__":
    main()

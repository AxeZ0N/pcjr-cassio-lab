"""
cli.py
Interface to the functions of cassio.

Commands:
    encode    .txt -> .hex
    load      .hex -> PCjr
"""

import argparse
import sys

from .blocks import Block
from .transport import Transport, FakeTransport, PigpioTransport

STDIN = "/dev/stdin"
STDOUT = "/dev/stdout"

def save_py(name: str, mode: str, transport: Transport) -> None:
    """
    transport.capture(name, mode) -> PCjr -> .raw
    """
    events = transport.capture(name, mode)
    with open(f"{name}.raw.test", 'w') as f: 
        for t,l in events:
            f.write(f"{t},{l}\n")

    print(events)

def load_py(infile: str, transport: Transport) -> None:
    """
    .hex -> list[Block] -> transport.send(blocks)
    """
    with open(infile, 'r') as f: lines = f.read().strip().splitlines()

    tx_blocks = [Block.parse(b) for b in lines]
    transport.send(tx_blocks)

    if transport.actual_s is not None:
        print(f"Actual tx time: {transport.actual_s:.3f}", file=sys.stderr)
    else:
        for i,b in enumerate(transport.sent[0]):
            print(f"Block #{i}:\n{b.render()}", file=sys.stderr)
    print(f"Expected tx time: {transport.expected_s:.3f}", file=sys.stderr)



def encode_py(infile: str, outfile: str) -> None:
    """
    <filename> -> .hex
    Read file bytes
    """
    from . import blocks
    from .container import parse_container

    with open(infile, 'r') as f: lines = f.read()

    casfile = parse_container(lines)
    blocks_list = blocks.encode_blocks(casfile)
    out = '\n'.join([b.render() for b in blocks_list]) + '\n'

    with open(outfile, 'w') as f: f.write(out)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)

    file_io = argparse.ArgumentParser(add_help=False)
    file_io.add_argument("-i", "--infile", default=STDIN)
    file_io.add_argument("-o", "--outfile", default=STDOUT)

    tx_io = argparse.ArgumentParser(add_help=False)
    tx_io.add_argument("--fake", action="store_true")

    save_parser = argparse.ArgumentParser(add_help=False)
    save_parser.add_argument("--mode",default="A")

    commands.add_parser("encode", help="encode .txt -> .hex", parents=[file_io])
    commands.add_parser("load", help="load .hex -> PCjr", parents=[file_io, tx_io])
    commands.add_parser("save", help="save PCjr -> .raw", parents=[file_io, tx_io, save_parser])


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
    elif args.command == "load":
        transport: Transport = FakeTransport() if args.fake else PigpioTransport()
        return load_py(args.infile, transport)
    elif args.command == "save":
        transport: Transport = FakeTransport() if args.fake else PigpioTransport()
        return save_py(args.infile, args.mode, transport)

if __name__ == "__main__":
    main()

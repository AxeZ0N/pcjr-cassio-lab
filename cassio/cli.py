"""
cli.py
Interface to the functions of cassio
Options:
    --save [file: max 8 chars]
        Saves the currently loaded program from PCjr -> Pi
    --load [file: *.cas]
        Loads the .cas file Pi -> PCjr
    --encode [file: *.cas]
        Outputs raw hex data to be sent to PCjr
    --decode [file: *.raw]
        Outputs raw hex data from PCjr
    --inspect [file: *.cas]
        Outputs file properties and info in csv
"""
import argparse, sys

from . import blocks

STDIN = "/dev/stdin"
STDOUT = "/dev/stdout"


def load_py(args):
    """
    <filename>.cas -> .blocks -> .raw -> 'LOAD "CAS1:' -> send
    """
    raise NotImplementedError("transport slice")


def save_py(args):
    """
    'SAVE "<filename>", <mode>' -> recieve -> .raw -> .blocks -> <filename>.cas
    """
    raise NotImplementedError("transport slice")


def encode_py(infile, outfile):
    """
    <filename> -> .hex
    Read file bytes
    """
    from .container import parse_container

    with open(infile, 'r') as f: lines = f.read()

    casfile = parse_container(lines)
    blocks_list = blocks.encode_blocks(casfile)
    out = '\n'.join([b.render() for b in blocks_list]) + '\n'

    with open(outfile, 'w') as f:
        f.write(out)


def decode_py(args):
    """
    .raw -> <filename>
    """
    raise NotImplementedError("decode slice")


def inspect_py(args):
    """
    .cas -> csv (or stdout)
    """
    raise NotImplementedError("inspect slice")


def build_parser():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)

    io_parser = argparse.ArgumentParser(add_help=False)
    io_parser.add_argument("-i", "--infile", default=STDIN)
    io_parser.add_argument("-o", "--outfile", default=STDOUT)

    commands.add_parser("encode", help="encode .txt -> .hex", parents=[io_parser])
    return parser


def main():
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


if __name__ == "__main__":
    main()

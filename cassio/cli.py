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
import csv
from . import blocks, transport, container

def load_py(args):
    """
    <filename>.cas -> .blocks -> .raw -> 'LOAD "CAS1:' -> send
    """
    to_send = container.parse_container(args.file)

    hex_data = blocks.encode_blocks(to_send)
    raw_data = capture.write_raw(hex_data)

    TX = args.transporter
    TX.send(raw_data)


def save_py(args):
    """
    'SAVE "<filename>", <mode>' -> recieve -> .raw -> .blocks -> <filename>.cas
    """

    TX = args.transporter

    raw_data = TX.recieve(args.file)
    hex_data = blocks.decode_blocks(raw_data)

    file = container.render_container(args.file)
    return file


def encode_py(infile, outfile):
    """
    <filename> -> .raw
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
    hex_data = blocks.decode_blocks(raw_data)

    file = container.render_container(hex_data)
    return file


def inspect_py(args):
    """
    .cas -> csv (or stdout)
    """
    cas_data = csv.read_text(args.file)
    file = containers.parse_container(cas_data)
    ret = file.to_string()

def main():
    import argparse, sys
    parser = argparse.ArgumentParser()

    io_parser = argparse.ArgumentParser(add_help=False)
    io_parser.add_argument("-i","--infile", type=str, default='/dev/stdin')
    io_parser.add_argument("-o","--outfile", type=str, default='/dev/stdout')

    subparser = parser.add_subparsers(dest="command", required=True)
    encode_parser = subparser.add_parser("encode", help="Encode file to hex", parents=[io_parser])

    args = parser.parse_args()

    args.infile = "/dev/stdin" if args.infile == '-' else args.infile
    args.outfile = "/dev/stdin" if args.outfile == '-' else args.outfile
    if args.infile in ("-", "/dev/stdin") and sys.stdin.isatty():
        parser.error("no input file provided and nothing piped to stdin")

    match args.command:
        case "encode":
            return encode_py(infile=args.infile, outfile=args.outfile)

if __name__ == "__main__":
    main()

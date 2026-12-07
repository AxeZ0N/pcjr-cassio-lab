#!/usr/bin/env python3
import argparse, logging
from contextlib import contextmanager
from pathlib import Path
from core import io
from pycjr import PCjrEmulator

logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        )

logger = logging.getLogger(__name__)

# --- Basic --- #
def cmd_write(args: argparse.Namespace) -> None:
    logger.info(f"[write] Sending text to PCjr: {args.text!r}")

    io.write(args.text, emu=pcjr_emu)


@contextmanager
def pcjr_emu():
    """
    Build and tear down pycjr
    Output:
        PCjrEmulator object
    """
    try:
        pcjr = PCjrEmulator()
        pcjr.connect()
        yield pcjr
    finally:
        pcjr.close()


def cmd_save(args: argparse.Namespace) -> None:
    name = args.file.upper()[:8]
    logger.info(f"[save] Arming capture (stage={args.stage}) -> sending 'SAVE \"{name}\", A'")
    logger.info(f"[save] Writing output to {args.file}.{args.stage}")

    pcjr = pcjr_emu()
    raw_data = io.save(args.file, emu=pcjr_emu)
    return raw_data
# --- Basic --- #


# --- Debug --- #
def cmd_to_bits(args: argparse.Namespace) -> None:
    out = args.output or args.input.with_suffix(".bits")
    logger.info(f"[to-bits] Decoding edges {args.input} -> {out}")
    
    ts = []
    with open(args.input, 'r') as f:
        ts = [tuple(line.strip().split(',')) for line in f]

    bits = io.to_bits(ts, debug=False)
    return bits


def cmd_header(args: argparse.Namespace) -> None:
    out = args.output or args.input.with_suffix(".json")
    logger.info(f"[header] Extracting header {args.input} -> {out}")
    with open(args.input, 'r') as f:
        bits = f.read().strip()
    header, _ = bits.split('\n')
    logger.info(f"Len header: {len(header)}")
    header = io.trim_block(header)
    ret = io._trim_header(header)
    logger.info(f"Len header before decode: {len(header)}")
    logger.info(f"First: {header[:10]}, Last: {header[-10:]}")
    ret |= io.decode_data_bytes(header)
    return ret.items()


def cmd_data(args: argparse.Namespace) -> None:
    out = args.output or args.input.with_suffix(".txt")
    logger.info(f"[data] Extracting data {args.input} -> {out}")
    with open(args.input, 'r') as f:
        bits = f.read().strip()
    _, data = bits.split('\n')
    logger.info(f"Len data: {len(data)}")
    data = io.trim_block(data)
    logger.info(f"Len data before decode: {len(data)}")
    logger.info(f"First: {data[:10]}, Last: {data[-10:]}")
    ret = io.decode_data_bytes(data)
    return ret.items()
# --- Debug --- #


# --- Parser --- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pin_watcher.py",
        description="IBM PCjr Cassette Interface & Decoder (v1.0 - ASCII)",
    )
    # required=True ensures running with no arguments logger.infos clean usage help
    # dest="command" stores the chosen subcommand name cleanly
    subparsers = parser.add_subparsers(dest="command", required=True)

    # --- PCjr Write Interface ---
    p_write = subparsers.add_parser("write", help="Send keystrokes/text to PCjr")
    p_write.add_argument("text", help="Text string to type on PCjr")
    p_write.set_defaults(func=cmd_write)

    # --- Save Interface ---
    p_save = subparsers.add_parser("save", help='Trigger SAVE "<file>", A and capture')
    p_save.add_argument("file", help="PCjr cassette filename (up to 8 chars)")
    p_save.add_argument("--stage", type=str, default=None, help="One of {raw|bits|header|data|text}")
    p_save.set_defaults(func=cmd_save)

    # --- Debug Interface ---
    p_bits = subparsers.add_parser("to-bits", help="Convert <file>.raw edges to <file>.bits")
    p_bits.add_argument("input", type=Path, help="Input .raw edge file")
    p_bits.add_argument("-o", "--output", type=Path, help="Output .bits file (default: <input>.bits)")
    p_bits.set_defaults(func=cmd_to_bits)

    p_data = subparsers.add_parser("data", help="Decode data stream from <file>.bits to text")
    p_data.add_argument("input", type=Path, help="Input .bits file")
    p_data.add_argument("-o", "--output", type=Path, help="Output .txt file (default: <input>.txt)")
    p_data.set_defaults(func=cmd_data)

    p_hdr = subparsers.add_parser("header", help="Parse header stream from <file>.bits to JSON")
    p_hdr.add_argument("input", type=Path, help="Input .bits file")
    p_hdr.add_argument("-o", "--output", type=Path, help="Output .json file (default: <input>.json)")
    p_hdr.set_defaults(func=cmd_header)

    return parser
# --- Parser --- #


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    data = args.func(args)
    print(data)

if __name__ == "__main__":
    main()

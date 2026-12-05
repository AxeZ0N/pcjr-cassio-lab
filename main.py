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

    pcjr = setup_pcjr()
    io.write(args.text, emu=pcjr)

def cmd_save(args: argparse.Namespace) -> None:
    name = args.file.upper()[:8]
    logger.info(f"[save] Arming capture (raw={args.raw}) -> sending 'SAVE \"{name}\", A'")
    ext = 'raw' if args.raw else 'txt'
    logger.info(f"[save] Writing output to {args.file}.{ext}")

    pcjr = setup_pcjr()
    raw_data = io.save(args.file, args.raw, emu=pcjr)
    return raw_data

# --- Basic --- #

# --- Debug --- #
def data_pipeline(args, data, stage=None):
    if stage is None:
        stage = 'txt'

    if stage == 'raw':
        io._save_raw(data)
        return

def cmd_to_bits(args: argparse.Namespace) -> None:
    out = args.output or args.input.with_suffix(".bits")
    logger.info(f"[to-bits] Decoding edges {args.input} -> {out}")


def cmd_header(args: argparse.Namespace) -> None:
    out = args.output or args.input.with_suffix(".json")
    logger.info(f"[header] Extracting header {args.input} -> {out}")


def cmd_data(args: argparse.Namespace) -> None:
    out = args.output or args.input.with_suffix(".txt")
    logger.info(f"[data] Extracting data {args.input} -> {out}")
# --- Debug --- #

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
    p_save.add_argument("--raw", action="store_true", help="Also save edge timestamps to <file>.raw")
    p_save.set_defaults(func=cmd_save)

    # --- Debug Interface ---
    p_bits = subparsers.add_parser("to-bits", help="Convert <file>.raw edges to <file>.bits")
    p_bits.add_argument("input", type=Path, help="Input .raw edge file")
    p_bits.add_argument("-o", "--output", type=Path, help="Output .bits file (default: <input>.bits)")
    p_bits.set_defaults(func=cmd_to_bits)

    p_hdr = subparsers.add_parser("header", help="Parse header stream from <file>.bits to JSON")
    p_hdr.add_argument("input", type=Path, help="Input .bits file")
    p_hdr.add_argument("-o", "--output", type=Path, help="Output .json file (default: <input>.json)")
    p_hdr.set_defaults(func=cmd_header)

    p_data = subparsers.add_parser("data", help="Decode data stream from <file>.bits to text")
    p_data.add_argument("input", type=Path, help="Input .bits file")
    p_data.add_argument("-o", "--output", type=Path, help="Output .txt file (default: <input>.txt)")
    p_data.set_defaults(func=cmd_data)

    return parser

@contextmanager
def setup_pcjr():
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


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    data = args.func(args)

    if data is None: return

    data_pipeline(args, data, stage)

if __name__ == "__main__":
    main()

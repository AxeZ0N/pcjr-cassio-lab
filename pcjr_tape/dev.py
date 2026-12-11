from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from pathlib import Path

from .config import AppConfig, DecodeError, DecoderConfig
from .decoder import (
    footer_crc,
    parse_header_bytes,
    split_blocks,
    sync_header,
    to_diffs,
    to_bytes,
)
from .hardware import parse_events_csv

logger = logging.getLogger(__name__)

STAGES = ("diffs", "blocks", "sync", "bytes", "data")


def _configure_dev_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )


def build_dev_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pcjr-tape dev",
        description="Internal DSP timing and decoder pipeline stage debugger.",
    )
    parser.add_argument(
        "-i",
        "--input",
        dest="input_csv",
        metavar="CAPTURE_CSV",
        type=Path,
        default=None,
        help="Input tick,level CSV (defaults to .dev_out/last_capture.csv).",
    )
    parser.add_argument(
        "--stop-after",
        choices=STAGES,
        default="data",
        help="Pipeline stage to stop after and emit (default: data).",
    )
    parser.add_argument(
        "--min-pulse",
        type=int,
        default=None,
        metavar="US",
        help="Override DecoderConfig.min_pulse_us.",
    )
    parser.add_argument(
        "--zero-min",
        type=int,
        default=None,
        metavar="US",
        help="Override DecoderConfig.zero_min_us.",
    )
    parser.add_argument(
        "--zero-max",
        type=int,
        default=None,
        metavar="US",
        help="Override DecoderConfig.zero_max_us.",
    )
    parser.add_argument(
        "--one-min",
        type=int,
        default=None,
        metavar="US",
        help="Override DecoderConfig.one_min_us.",
    )
    parser.add_argument(
        "--one-max",
        type=int,
        default=None,
        metavar="US",
        help="Override DecoderConfig.one_max_us.",
    )
    parser.add_argument(
        "--gap-threshold",
        type=int,
        default=None,
        metavar="US",
        help="Override DecoderConfig.gap_threshold_us.",
    )
    parser.add_argument(
        "--min-leader",
        type=int,
        default=None,
        metavar="BITS",
        help="Override DecoderConfig.min_leader_bits.",
    )
    parser.add_argument(
        "--lenient",
        action="store_true",
        help="Log warnings instead of raising DecodeError on leader/CRC mismatches.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable DEBUG logging (default: INFO).",
    )
    return parser


def _apply_decoder_overrides(base: DecoderConfig, args: argparse.Namespace) -> DecoderConfig:
    updates: dict[str, object] = {}
    if args.min_pulse is not None:
        updates["min_pulse_us"] = args.min_pulse
    if args.zero_min is not None:
        updates["zero_min_us"] = args.zero_min
    if args.zero_max is not None:
        updates["zero_max_us"] = args.zero_max
    if args.one_min is not None:
        updates["one_min_us"] = args.one_min
    if args.one_max is not None:
        updates["one_max_us"] = args.one_max
    if args.gap_threshold is not None:
        updates["gap_threshold_us"] = args.gap_threshold
    if args.min_leader is not None:
        updates["min_leader_bits"] = args.min_leader
    if args.lenient:
        updates["lenient"] = True
    return replace(base, **updates) if updates else base


def run_dev_cli(argv: list[str], app_cfg: AppConfig) -> int:
    parser = build_dev_parser()
    args = parser.parse_args(argv)
    _configure_dev_logging(args.verbose)

    out_dir = app_cfg.dev_out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    input_path = args.input_csv if args.input_csv is not None else (out_dir / "last_capture.csv")
    dcfg = _apply_decoder_overrides(app_cfg.decoder, args)

    try:
        csv_text = input_path.read_text(encoding="utf-8")
        events = parse_events_csv(csv_text)

        diffs = to_diffs(events)
        if args.stop_after == "diffs":
            diffs_path = out_dir / "diffs.txt"
            diffs_path.write_text("\n".join(str(d) for d in diffs) + "\n", encoding="utf-8")
            print(f"[diffs] {len(diffs)} pulse deltas -> {diffs_path}")
            return 0

        blocks = split_blocks(diffs, dcfg)
        if args.stop_after == "blocks":
            blocks_path = out_dir / "blocks.json"
            blocks_payload = {
                "block_count": len(blocks),
                "block_lengths": [len(b) for b in blocks],
                "blocks": blocks,
            }
            blocks_path.write_text(json.dumps(blocks_payload, indent=2) + "\n", encoding="utf-8")
            print(
                f"[blocks] {len(blocks)} blocks (lengths: {[len(b) for b in blocks]}) -> {blocks_path}"
            )
            return 0

        if len(blocks) < 2:
            raise DecodeError(f"Expected header and data blocks, found {len(blocks)}")

        header_block, *data_blocks = blocks
        header_pulses = sync_header(header_block, dcfg)
        synced_data_pulses = [sync_header(b, dcfg) for b in data_blocks]

        if args.stop_after == "sync":
            synced_path = out_dir / "synced.json"
            synced_payload = {
                "header_pulse_count": len(header_pulses),
                "header_pulses": header_pulses,
                "data_block_count": len(synced_data_pulses),
                "data_block_pulse_counts": [len(b) for b in synced_data_pulses],
                "data_blocks": synced_data_pulses,
            }
            synced_path.write_text(json.dumps(synced_payload, indent=2) + "\n", encoding="utf-8")
            print(
                f"[sync] header={len(header_pulses)} pulses, {len(synced_data_pulses)} data blocks -> {synced_path}"
            )
            return 0

        header_bytes = to_bytes(header_pulses, dcfg)
        data_byte_blocks = [to_bytes(b, dcfg) for b in synced_data_pulses]

        if args.stop_after == "bytes":
            footer_crc(header_bytes, dcfg)
            header_info = parse_header_bytes(header_bytes)

            header_json_path = out_dir / "header.json"
            bytes_hex_path = out_dir / "bytes_hex.txt"

            header_json_path.write_text(json.dumps(header_info, indent=2) + "\n", encoding="utf-8")

            hex_lines: list[str] = ["[header]"]
            hex_lines.extend(f"{int(b, 2):02x}" for b in header_bytes)
            for idx, b_block in enumerate(data_byte_blocks):
                hex_lines.append(f"[data_{idx}]")
                hex_lines.extend(f"{int(b, 2):02x}" for b in b_block)
            bytes_hex_path.write_text("\n".join(hex_lines) + "\n", encoding="utf-8")

            print(
                f"[bytes] header={len(header_bytes)} bytes, {len(data_byte_blocks)} data blocks -> {header_json_path}, {bytes_hex_path}"
            )
            return 0

        # args.stop_after == "data"
        footer_crc(header_bytes, dcfg)
        _ = parse_header_bytes(header_bytes)

        chunks: list[str] = []
        for byte_block in data_byte_blocks:
            footer_crc(byte_block, dcfg)
            if not byte_block:
                continue
            size_d = int(byte_block[0], 2)
            payload = byte_block[1:]
            chars = [chr(int(x, 2)) for x in payload]
            chunks.append("".join(chars[: max(0, size_d - 1)]))

        decoded_text = "".join(chunks)
        decoded_path = out_dir / "decoded.bas"
        decoded_path.write_text(decoded_text, encoding="utf-8")
        print(
            f"[data] {len(data_byte_blocks)} data blocks, {len(decoded_text)} chars -> {decoded_path}"
        )
        return 0

    except DecodeError as exc:
        logger.error(f"Dev decode failed: {exc}")
        return 1
    except (RuntimeError, ValueError, OSError) as exc:
        logger.error(f"Dev error: {exc}")
        return 1

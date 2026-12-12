from __future__ import annotations
from contextlib import contextmanager

import argparse
import logging
import sys
from pathlib import Path
from typing import Callable, Any

from .config import AppConfig, DecodeError, GpioConfig
from .decoder import decode_events
from .hardware import format_events_csv, parse_events_csv, play_pulses, save_capture, write
from .replay import plan_capture_replay, plan_raw_replay

logger = logging.getLogger(__name__)


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )

@contextmanager
def _load_emulator_factory() -> Callable[[], Any]:
    """Lazily resolve PCjrEmulator from pycjr so offline commands do not require it."""
    try:
        from pycjr import PCjrEmulator  # type: ignore[import-not-found]
        emu = PCjrEmulator()
        emu.connect()
        yield emu

    except ImportError as exc:
        raise RuntimeError(
            "pycjr is required for PCjr keyboard/capture operations, but is not installed."
        ) from exc
    finally:
        emu.close()


def _write_output_file(out_path: Path, content: str, assume_yes: bool) -> None:
    """Write decoded output to disk, prompting before overwrite unless `-y/--yes` is set."""
    if out_path.is_file() and not assume_yes:
        reply = input(f"File: {out_path} exists! Overwrite? [y/N]: ").strip().lower()
        if reply not in ("y", "yes"):
            logger.info("File was not written.")
            return

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8", newline="")
    logger.info(f"Wrote decoded output to {out_path}")


def _cache_raw_capture(
    events: list[tuple[int, int]],
    raw_out: Path | None,
    default_cache_path: Path,
) -> Path:
    """Persist raw capture ticks before decoding so failed decodes never lose raw data."""
    target = raw_out if raw_out is not None else default_cache_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(format_events_csv(events) + "\n", encoding="utf-8")
    logger.debug(f"Cached raw capture ticks to {target}")
    return target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pcjr-tape",
        description="IBM PCjr cassette interface and FSK decoder CLI.",
    )

    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument(
        "--save",
        metavar="PCJR_NAME",
        help="Trigger SAVE on the PCjr, capture GPIO ticks, cache raw CSV, and decode.",
    )
    mode_group.add_argument(
        "-i",
        "--input",
        dest="input_csv",
        metavar="CAPTURE_CSV",
        type=Path,
        help="Offline decode a saved tick,level CSV file.",
    )
    mode_group.add_argument(
        "--write",
        metavar="TEXT_OR_DASH",
        help="Send keystrokes to the PCjr ('-' reads from stdin).",
    )
    mode_group.add_argument(
        "--replay",
        metavar="CAPTURE_CSV",
        type=Path,
        help="Decode a captured CSV, rebuild its records, and play them to the PCjr.",
    )

    parser.add_argument(
        "-o",
        "--output",
        dest="output_file",
        metavar="OUT_FILE",
        type=Path,
        help="Destination file for decoded output (required for --save and -i).",
    )
    parser.add_argument(
        "--raw-out",
        metavar="CSV_PATH",
        type=Path,
        default=None,
        help="Optional path for cached raw capture CSV (defaults to .dev_out/last_capture.csv).",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Overwrite existing output files without prompting.",
    )
    parser.add_argument(
        "--raw-timing",
        action="store_true",
        help="With --replay, play captured pulse widths unchanged for debugging.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable DEBUG logging (default: INFO).",
    )

    return parser


def _run_user_cli(argv: list[str], app_cfg: AppConfig) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.verbose)

    if args.write is not None:
        text = sys.stdin.read() if args.write == "-" else args.write
        emu_factory = _load_emulator_factory
        write(text, emu=emu_factory, cfg=app_cfg.gpio)
        return 0

    if args.replay is not None:
        events = parse_events_csv(args.replay.read_text(encoding="utf-8"))
        planner = plan_raw_replay if args.raw_timing else plan_capture_replay
        plan = planner(events, app_cfg.decoder, app_cfg.encoder)
        elapsed = play_pulses(
            plan.pulses,
            cfg=app_cfg.gpio,
            start_level=plan.start_level,
        )
        logger.info(
            f"Replayed {plan.block_count} records in {elapsed:.2f}s "
            f"({plan.total_seconds:.2f}s planned)"
        )
        return 0

    if args.output_file is None:
        parser.error("-o/--output is required when using --save or -i/--input.")

    if args.save is not None:
        emu_factory = _load_emulator_factory
        events = save_capture(args.save, emu=emu_factory, cfg=app_cfg.gpio)
        default_cache = app_cfg.dev_out_dir / "last_capture.csv"
        _cache_raw_capture(events, args.raw_out, default_cache)
    else:
        csv_text = args.input_csv.read_text(encoding="utf-8")
        events = parse_events_csv(csv_text)

    _, decoded_text = decode_events(events, app_cfg.decoder)
    _write_output_file(args.output_file, decoded_text, assume_yes=args.yes)
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    app_cfg = AppConfig()

    if raw_argv and raw_argv[0] == "dev":
        from .dev import run_dev_cli

        return run_dev_cli(raw_argv[1:], app_cfg)

    try:
        return _run_user_cli(raw_argv, app_cfg)
    except DecodeError as exc:
        logger.error(f"Decode failed: {exc}")
        return 1
    except (RuntimeError, TimeoutError, ValueError, OSError) as exc:
        logger.error(f"Error: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

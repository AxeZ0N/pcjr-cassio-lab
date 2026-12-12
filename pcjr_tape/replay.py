from __future__ import annotations

from dataclasses import dataclass

from .config import DecodeError, DecoderConfig, EncoderConfig
from .decoder import (
    footer_crc,
    split_blocks,
    split_blocks_with_gaps,
    sync_header,
    to_bytes,
    to_diffs,
)
from .encoder import encode_blocks


@dataclass(slots=True)
class ReplayPlan:
    """A decoded capture rebuilt as a hardware-independent pulse plan."""

    pulses: list[int]
    start_level: int
    block_count: int
    total_seconds: float


def _start_level(events: list[tuple[int, int]] | tuple[tuple[int, int], ...]) -> int:
    return events[0][1] if events else 0


def plan_capture_replay(
    events: list[tuple[int, int]] | tuple[tuple[int, int], ...],
    decoder_cfg: DecoderConfig | None = None,
    encoder_cfg: EncoderConfig | None = None,
) -> ReplayPlan:
    """Decode a capture, rebuild its records, and preserve its inter-block gaps."""
    dcfg = decoder_cfg or DecoderConfig()
    ecfg = encoder_cfg or EncoderConfig()
    diffs = to_diffs(events)
    blocks, gaps = split_blocks_with_gaps(diffs, dcfg)
    if not blocks:
        raise DecodeError("No cassette records found in capture")

    payloads: list[bytes] = []
    crcs: list[bytes] = []
    for block in blocks:
        payload = sync_header(block, dcfg)
        decoded = to_bytes(payload, dcfg)
        footer_crc(decoded, dcfg)
        if len(decoded) < 6:
            raise DecodeError(f"Record too short: {len(decoded)} bytes")
        payloads.append(bytes(int(bits, 2) for bits in decoded[:-6]))
        crcs.append(bytes(int(bits, 2) for bits in decoded[-6:-4]))

    pulses = encode_blocks(payloads, crcs=crcs, gaps=gaps, cfg=ecfg)
    return ReplayPlan(
        pulses=pulses,
        start_level=_start_level(events),
        block_count=len(blocks),
        total_seconds=sum(pulses) / 1_000_000,
    )


def plan_raw_replay(
    events: list[tuple[int, int]] | tuple[tuple[int, int], ...],
    decoder_cfg: DecoderConfig | None = None,
    encoder_cfg: EncoderConfig | None = None,
) -> ReplayPlan:
    """Replay captured pulse widths unchanged for bench debugging."""
    _ = encoder_cfg or EncoderConfig()
    dcfg = decoder_cfg or DecoderConfig()
    pulses = to_diffs(events)
    return ReplayPlan(
        pulses=pulses,
        start_level=_start_level(events),
        block_count=len(split_blocks(pulses, dcfg)),
        total_seconds=sum(pulses) / 1_000_000,
    )

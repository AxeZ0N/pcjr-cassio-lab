from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


class DecodeError(Exception):
    """Raised when FSK timing, framing, leader, sync, or CRC validation fails."""


@dataclass(slots=True)
class GpioConfig:
    """GPIO capture/playback and PCjr command timing parameters."""

    pin: int = 4
    playback_pin: int = 3
    glitch_us: int = 40
    idle_ms: int = 500
    capture_timeout: float = 10.0
    pre_command_delay: float = 0.5
    post_command_delay: float = 0.5


@dataclass(slots=True)
class DecoderConfig:
    """Pulse classification, framing, leader/sync, and CRC thresholds."""

    min_pulse_us: int = 100
    zero_min_us: int = 150
    zero_max_us: int = 350
    one_min_us: int = 400
    one_max_us: int = 600
    gap_threshold_us: int = 10000
    long_gap_us: int = 30000
    min_leader_bits: int = 1900
    max_leader_bits: int = 2048
    sync_byte: str = "00010110"
    expected_crc: int = 0x1D0F
    min_footer_bits: int = 30
    lenient: bool = False


@dataclass(slots=True)
class EncoderConfig:
    """Write-path pulse widths and record framing constants."""

    # Write the documented nominal waveform (report §8.2), not the capture
    # average: the read-side shifter makes individual half-bits uneven, but
    # the PCjr expects a clean 0.5 ms / 1.0 ms period.
    one_half_us: int = 500
    zero_half_us: int = 250
    leader_bits: int = 2048
    sync_bit: str = "0"
    sync_byte: str = "00010110"
    trailer_bits: int = 32
    default_gap_us: int = 450_000


@dataclass(slots=True)
class AppConfig:
    """Top-level configuration container for pcjr-tape."""

    gpio: GpioConfig = field(default_factory=GpioConfig)
    decoder: DecoderConfig = field(default_factory=DecoderConfig)
    encoder: EncoderConfig = field(default_factory=EncoderConfig)
    dev_out_dir: Path = Path(".dev_out")

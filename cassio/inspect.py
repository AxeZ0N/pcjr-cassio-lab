"""
inspect.py
Human-readable views of cassio file formats.

This is a viewer, not a codec: it validates input through the regular readers
and renders a translated summary without producing another file format.
"""

from __future__ import annotations

import io

from . import casfile, framing, raw
from .blocks import PaddedBlock


def detect_format(path: str, text: str) -> str:
    """Use a known suffix, otherwise sniff the first non-empty line."""
    base = path.rsplit("/", 1)[-1]
    if "." in base:
        suffix = base.rsplit(".", 1)[-1].lower()
        if suffix in ("raw", "hex", "txt"):
            return suffix

    for line in text.splitlines():
        if not line.strip():
            continue
        if "," in line:
            return "raw"
        if line.startswith("0xa5"):
            return "txt"
        if line.startswith("0 "):
            return "hex"
        break
    raise ValueError("cannot determine inspect format; expected .raw, .hex, or .txt")


def _header_lines(header: casfile.Header) -> list[str]:
    return [
        f"name: {header.name!r}",
        f"type: {header.kind.name} (0x{int(header.kind):02x})",
        f"size: {header.size}",
        f"load: {header.load_seg:04x}:{header.load_offset:04x}",
        f"reserved: 0x{header.reserved:02x}",
    ]


def _duration_span(values: list[int]) -> str:
    low, high = min(values), max(values)
    if low == high:
        return f"{low} us"
    return f"{low}..{high} us"


def _duration_average(values: list[int]) -> str:
    return f"{sum(values) / len(values):.1f} us"


def _pulse_line(
    label: str, limits: tuple[int, int], values: list[int]
) -> str:
    low, high = limits
    prefix = f"{label} ({low}..{high} us)"
    if not values:
        return f"{prefix}: count 0"
    return (
        f"{prefix}: count {len(values)}, {_duration_span(values)}, "
        f"avg {_duration_average(values)}"
    )


def _gap_line(values: list[int]) -> str:
    prefix = f"block gaps (>={framing.BLOCK_GAP_US} us)"
    if not values:
        return f"{prefix}: count 0"
    return f"{prefix}: count {len(values)}, {_duration_span(values)}"


def _other_line(values: list[int]) -> str:
    if not values:
        return "other durations: count 0"
    return (
        f"other durations: count {len(values)}, {_duration_span(values)}, "
        f"avg {_duration_average(values)}"
    )


def _in_range(duration: int, limits: tuple[int, int]) -> bool:
    return limits[0] <= duration <= limits[1]


def _inspect_raw(text: str) -> list[str]:
    ticks = raw.read_raw(io.StringIO(text))
    durations = raw.durations_from_ticks(ticks)
    zeros = [
        duration
        for duration in durations
        if _in_range(duration, framing.BIT_0_RANGE)
    ]
    ones = [
        duration
        for duration in durations
        if _in_range(duration, framing.BIT_1_RANGE)
    ]
    gaps = [
        duration for duration in durations if duration >= framing.BLOCK_GAP_US
    ]
    other = [
        duration
        for duration in durations
        if not (
            _in_range(duration, framing.BIT_0_RANGE)
            or _in_range(duration, framing.BIT_1_RANGE)
            or duration >= framing.BLOCK_GAP_US
        )
    ]
    lines = [
        "raw capture",
        f"ticks: {len(ticks)}",
    ]
    if ticks:
        lines.append(f"first tick: {ticks[0]}")
        lines.append(f"last tick: {ticks[-1]}")
    lines.append(f"normalized durations: {len(durations)}")
    lines.append(_pulse_line("zero halves", framing.BIT_0_RANGE, zeros))
    lines.append(_pulse_line("one halves", framing.BIT_1_RANGE, ones))
    lines.append(_gap_line(gaps))
    lines.append(_other_line(other))
    return lines


def _inspect_hex(text: str) -> list[str]:
    blocks = [PaddedBlock.from_hex(line) for line in text.splitlines()]
    lines = [f"hex wire blocks: {len(blocks)}"]
    for index, block in enumerate(blocks):
        lines.append(f"block {index}: 259 bytes, sync 0x{block.wire[0]:02x}, crc ok")
        if index == 0:
            header = casfile.Header.from_bytes(block.unpad_header().data)
            lines.append("  header:")
            lines.extend(f"    {line}" for line in _header_lines(header))
        else:
            data = block.unpad_data().data
            lines.append(f"  data: {len(data)} bytes")
            lines.append(f"  payload: {data!r}")
    return lines


def _inspect_txt(text: str) -> list[str]:
    cas = casfile.CasFile.from_txt(text)
    payload = b"".join(record.data for record in cas.records)
    lines = ["clean CasFile text", "header:"]
    lines.extend(f"  {line}" for line in _header_lines(cas.header))
    lines.append(f"records: {len(cas.records)}")
    lines.append(f"payload: {len(payload)} bytes")
    lines.append(f"  {payload!r}")
    return lines


def render(text: str, kind: str) -> str:
    """Render a human-readable view of .raw, .hex, or .txt input."""
    if kind == "raw":
        lines = _inspect_raw(text)
    elif kind == "hex":
        lines = _inspect_hex(text)
    elif kind == "txt":
        lines = _inspect_txt(text)
    else:
        raise ValueError(f"unknown inspect format: {kind!r}")
    return "\n".join(lines) + "\n"

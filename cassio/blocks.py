"""
blocks.py
Logical cassette blocks and their 259-byte wire form.

Logical blocks carry payload bytes only. Padding, length prefixes, sync byte,
and CRC belong to the padded wire block, and are derived at this boundary.
"""

from __future__ import annotations

from dataclasses import dataclass

from .crc import crc16

HEADER_BYTES = 17
DATA_BYTES = 256
MAX_DATA_BYTES = 254
WIRE_BYTES = 259
SYNC_BYTE = 0x16
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def _parse_hex_byte(token: str) -> int:
    if not token.startswith("0x"):
        raise ValueError(f"hex byte token must start with 0x: {token!r}")
    digits = token[2:]
    if not 1 <= len(digits) <= 2 or any(ch not in _HEX_DIGITS for ch in digits):
        raise ValueError(f"invalid hex byte token: {token!r}")
    return int(digits, 16)


@dataclass(frozen=True)
class HeaderBlock:
    """Logical header block: exactly 17 bytes, without padding or CRC."""

    data: bytes

    def __post_init__(self) -> None:
        if len(self.data) != HEADER_BYTES:
            raise ValueError(
                f"header must be exactly {HEADER_BYTES} bytes, got {len(self.data)}"
            )

    def pad(self) -> PaddedBlock:
        """Pad with 0x01 to 256 bytes and return the wire PaddedBlock."""
        padded = self.data + b"\x01" * (DATA_BYTES - HEADER_BYTES)
        return PaddedBlock(bytes([SYNC_BYTE]) + padded + crc16(padded))


@dataclass(frozen=True)
class DataBlock:
    """Logical data block: payload bytes, without length byte or padding."""

    data: bytes

    def __post_init__(self) -> None:
        if len(self.data) > MAX_DATA_BYTES:
            raise ValueError(
                f"data payload is {len(self.data)} bytes, max is {MAX_DATA_BYTES}"
            )

    def pad(self) -> PaddedBlock:
        """Prepend len+1, pad with 0x00 to 256 bytes, return PaddedBlock."""
        payload = bytes([len(self.data) + 1]) + self.data
        padded = payload + b"\x00" * (DATA_BYTES - len(payload))
        return PaddedBlock(bytes([SYNC_BYTE]) + padded + crc16(padded))


@dataclass(frozen=True)
class PaddedBlock:
    """259-byte wire block: 0x16 + 256 padded bytes + 2 CRC bytes."""

    wire: bytes

    def __post_init__(self) -> None:
        if len(self.wire) != WIRE_BYTES:
            raise ValueError(
                f"wire block must be exactly {WIRE_BYTES} bytes, got {len(self.wire)}"
            )
        if self.wire[0] != SYNC_BYTE:
            raise ValueError(
                f"wire block must start with sync byte {SYNC_BYTE:#x}, "
                f"got {self.wire[0]:#x}"
            )

        data = self.wire[1:1 + DATA_BYTES]
        crc = self.wire[1 + DATA_BYTES:]
        expected = crc16(data)
        if crc != expected:
            raise ValueError(
                f"block CRC mismatch: expected {expected.hex()}, got {crc.hex()}"
            )

    def unpad_header(self) -> HeaderBlock:
        """Validate header padding and return the 17-byte HeaderBlock."""
        padding = self.wire[1 + HEADER_BYTES:1 + DATA_BYTES]
        if any(byte != 0x01 for byte in padding):
            raise ValueError("header padding must be all 0x01")
        return HeaderBlock(self.wire[1:1 + HEADER_BYTES])

    def unpad_data(self) -> DataBlock:
        """Validate data length/padding and return the DataBlock."""
        length = self.wire[1]
        if length == 0:
            raise ValueError("data length byte must be at least 1")

        payload_size = length - 1
        payload = self.wire[2:2 + payload_size]
        padding = self.wire[2 + payload_size:1 + DATA_BYTES]
        if any(padding):
            raise ValueError("data padding must be all 0x00")
        return DataBlock(payload)

    @classmethod
    def from_hex(cls, line: str) -> PaddedBlock:
        """Parse one `0 0x16 ...` line, validating sync and CRC."""
        tokens = line.split()
        if len(tokens) != WIRE_BYTES + 1:
            raise ValueError(
                f"hex line must contain {WIRE_BYTES + 1} tokens, got {len(tokens)}"
            )
        if tokens[0] != "0":
            raise ValueError(f"hex line must start with sync bit 0, got {tokens[0]!r}")

        wire = bytes(_parse_hex_byte(token) for token in tokens[1:])
        return cls(wire)

    def to_hex(self) -> str:
        """Render one `0 0x16 ...` line."""
        return "0 " + " ".join(f"0x{byte:x}" for byte in self.wire)


# TEMPORARY compatibility path: old encode/load/transport still use these until
# casfile, transport, and CLI migrate in later steps. Delete after that move.


def crc_bytes(data: bytes) -> bytes:
    """CRC-16-CCITT over data, complemented and big-endian."""
    return crc16(data)


@dataclass(frozen=True)
class Block:
    """Old wire block: sync byte + 256 padded data + 2 CRC bytes."""

    data: bytes
    crc: bytes
    sync: int = 0x16

    def __post_init__(self):
        if (len(self.data), len(self.crc), self.sync) != (256, 2, 0x16):
            raise ValueError("block must be 256 data bytes, 2 CRC bytes, sync 0x16")
        expected = crc_bytes(self.data)
        if self.crc != expected:
            raise ValueError(
                f"block CRC mismatch: expected {expected.hex()}, got {self.crc.hex()}"
            )

    def render(self) -> str:
        return "0 " + " ".join(
            [hex(self.sync)] + [hex(byte) for byte in self.data + self.crc]
        )

    @classmethod
    def parse(cls, raw: str) -> Block:
        tokens = raw.split()
        if tokens[0:2] != ['0', '0x16']:
            raise ValueError("All TX blocks must begin with the sync bits: '0 0x16'")
        if len(tokens) != 260:
            raise ValueError("All TX blocks must be exactly 259 bytes + 1 bit")

        sync = int(tokens[1], 16)
        data = bytes(int(t, 16) for t in tokens[2:-2])
        crc = bytes(int(t, 16) for t in tokens[-2:])

        return Block(data, crc, sync)

    def to_bits(self) -> str:
        return "0" + f"{self.sync:08b}" + "".join(
            f"{byte:08b}" for byte in self.data + self.crc
        )


def pad_crc(data, padding=0):
    """Pad data to 256 and return the padded bytes plus CRC."""
    if len(data) > 256:
        raise ValueError(f"payload is {len(data)} bytes, max is 256")
    padded = data + bytes([padding]) * (256 - len(data))
    return padded, crc_bytes(padded)


def encode_blocks(file: CasFile) -> list[Block]:
    """Temporary old CasFile -> Block encoding path."""
    if len(file.records) != 1:
        raise ValueError("this slice: exactly one record")

    record = file.records[0]
    if record.last is not True:
        raise ValueError("this slice: record must be marked last")
    if not record.data:
        raise ValueError("this slice: non-empty payload")
    if len(record.data) > 254:
        raise ValueError("this slice: record is at most 254 bytes")

    header_payload = file.header.to_bytes()
    if len(header_payload) != 17:
        raise ValueError("header must be 17 bytes")

    data_payload = bytes([len(record.data) + 1]) + record.data

    header_pad, header_crc = pad_crc(header_payload, padding=1)
    data_pad, data_crc = pad_crc(data_payload, padding=0)

    return [Block(header_pad, header_crc), Block(data_pad, data_crc)]

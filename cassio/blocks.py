"""
blocks.py
Logical cassette blocks and their 259-byte wire form.

Logical blocks carry payload bytes only. Padding, length prefixes, sync byte,
and CRC belong to the padded wire block, and are derived at this boundary.
"""

from __future__ import annotations

from dataclasses import dataclass

from .crc import _update_crc, crc16

HEADER_BYTES = 17
DATA_BYTES = 256
WIRE_BYTES = 259
SYNC_BYTE = 0x16


@dataclass(frozen=True)
class HeaderBlock:
    """Logical header block: exactly 17 bytes, without padding or CRC."""

    def pad(self, with_=[0x01]) -> PaddedBlock:
        new_size = 256 - len(self.data)
        new_data = self.data + bytes(new_size * with_)
        return PaddedBlock(bytes([0x16]) + new_data + crc16(new_data))


@dataclass(frozen=True)
class DataBlock:
    """Logical data block: payload bytes, without length byte or padding."""

    def pad(self, with_=[0x00]) -> PaddedBlock:
        """Prepend len+1, pad with 0x00 to 256 bytes, return PaddedBlock."""
        d_len = len(self.data) + 1
        new_size = 256 - d_len
        new_data = bytes([d_len]) + self.data + bytes(new_size * with_)
        return PaddedBlock(bytes([0x16]) + new_data + crc16(new_data))


@dataclass(frozen=True)
class PaddedBlock:
    """259-byte wire block: 0x16 + 256 padded bytes + 2 CRC bytes."""

    def unpad_header(self) -> HeaderBlock:
        """Validate header padding and return the 17-byte HeaderBlock."""
        self._parse()
        return HeaderBlock(self.data[1:17+1])

    def unpad_data(self) -> DataBlock:
        """Validate data length/padding and return the DataBlock."""
        self._parse()
        data_len = self.data[1]-1
        return DataBlock(self.data[2:data_len+2])

    @classmethod
    def from_hex(cls, line: str) -> PaddedBlock:
        """Parse one `0 0x16 ...` line, validating sync and CRC."""
        tokens = line.strip().split()
        if int(tokens.pop(0)) != 0:
            raise RuntimeError(f"invalid sync bit: {sb}")

        tokens = bytes([int(x,16) for x in tokens])
        pb = cls(tokens)
        pb._parse()
        return pb

    def to_hex(self) -> str:
        """Render one `0 0x16 ...` line."""
        return '0 ' + ' '.join([str(hex(x)) for x in self.data])

    def _parse(self) -> bytes:
        sync, data, crc = self.data[0], self.data[1:-2], self.data[-2:]

        if sync != 0x16:
            raise RuntimeError(f"invalid sync byte: {sync}")

        if len(data) != 256:
            raise RuntimeError(f"invalid payload size: {len(data)}")

        if crc != (ccrc := crc16(data)):
            raise RuntimeError(f"invalid crc: {crc} != {ccrc}")

# TEMPORARY compatibility path: old encode/load/transport still use these until
# casfile, transport, and CLI migrate in later steps. Delete after that move.


def crc_bytes(data: bytes) -> bytes:
    """CRC-16-CCITT over data, complemented and big-endian."""
    rem = 0xFFFF
    for byte in data:
        rem = _update_crc(rem, byte)
    return (~rem & 0xFFFF).to_bytes(2, "big")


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
        return '0 ' + ' '.join([hex(self.sync)] + [hex(b) for b in self.data + self.crc])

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

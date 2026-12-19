import os
import unittest
from pathlib import Path

from cassio import framing, raw
from cassio.blocks import PaddedBlock
from cassio.framing import BIT_0_US, BIT_1_US, BLOCK_GAP_US, DecodeError

HEX_PATH = Path(__file__).resolve().parents[2] / "hi.hex"
RAW_PATH = Path(__file__).resolve().parents[2] / "hi.raw"
PENDING = os.environ.get("CASSIO_STEP4") != "1"
PENDING_REASON = "step 4 pending; run with CASSIO_STEP4=1"


def golden_blocks() -> list[PaddedBlock]:
    lines = HEX_PATH.read_text(encoding="ascii").splitlines()
    return [PaddedBlock.from_hex(line) for line in lines]


def bit_halves(wire: bytes) -> list[int]:
    halves = []
    for byte in wire:
        for shift in range(7, -1, -1):
            half = BIT_1_US if (byte >> shift) & 1 else BIT_0_US
            halves.extend((half, half))
    return halves


def framed(
    wire: bytes, leader: int = 4096, trailer: int = 60
) -> list[int]:
    return (
        [BIT_1_US] * leader
        + [BIT_0_US] * 2
        + bit_halves(wire)
        + [BIT_1_US] * trailer
    )


def golden_durations() -> list[int]:
    with RAW_PATH.open(encoding="ascii") as stream:
        ticks = raw.read_raw(stream)
    return raw.durations_from_ticks(ticks)


@unittest.skipIf(PENDING, PENDING_REASON)
class UnframeGoldenTests(unittest.TestCase):
    def test_unframe_golden_capture(self) -> None:
        blocks = list(framing.unframe(golden_durations()))

        self.assertEqual(blocks, golden_blocks())

    def test_unframe_single_block(self) -> None:
        wire = golden_blocks()[0].wire

        self.assertEqual(list(framing.unframe(framed(wire))), [PaddedBlock(wire)])

    def test_unframe_accepts_odd_leader(self) -> None:
        wire = golden_blocks()[1].wire

        blocks = list(framing.unframe(framed(wire, leader=4097)))

        self.assertEqual(blocks, [PaddedBlock(wire)])

    def test_unframe_splits_blocks_on_gap(self) -> None:
        wires = [block.wire for block in golden_blocks()]
        stream = framed(wires[0]) + [BLOCK_GAP_US] + framed(wires[1])

        blocks = list(framing.unframe(stream))

        self.assertEqual(blocks, [PaddedBlock(wire) for wire in wires])


@unittest.skipIf(PENDING, PENDING_REASON)
class UnframeRejectTests(unittest.TestCase):
    def test_rejects_short_leader(self) -> None:
        wire = golden_blocks()[0].wire

        with self.assertRaises(DecodeError):
            list(framing.unframe(framed(wire, leader=16)))

    def test_rejects_short_trailer(self) -> None:
        wire = golden_blocks()[0].wire

        with self.assertRaises(DecodeError):
            list(framing.unframe(framed(wire, trailer=59)))

    def test_rejects_nonzero_sync_half(self) -> None:
        wire = golden_blocks()[0].wire
        stream = (
            [BIT_1_US] * 4096
            + [BIT_0_US, BIT_1_US]
            + bit_halves(wire)
            + [BIT_1_US] * 60
        )

        with self.assertRaises(DecodeError):
            list(framing.unframe(stream))

    def test_rejects_mixed_half_pair(self) -> None:
        stream = framed(golden_blocks()[0].wire)
        body_start = 4096 + 2
        stream[body_start + 1] = BIT_1_US

        with self.assertRaises(DecodeError):
            list(framing.unframe(stream))

    def test_rejects_unknown_half_period(self) -> None:
        stream = framed(golden_blocks()[0].wire)
        body_start = 4096 + 2
        stream[body_start + 2] = 100

        with self.assertRaises(DecodeError):
            list(framing.unframe(stream))

    def test_rejects_truncated_block(self) -> None:
        stream = framed(golden_blocks()[0].wire)

        with self.assertRaises(DecodeError):
            list(framing.unframe(stream[:4096 + 2 + 20]))

    def test_rejects_bad_wire_crc(self) -> None:
        wire = bytearray(golden_blocks()[0].wire)
        wire[-1] ^= 0xFF

        with self.assertRaises(ValueError):
            list(framing.unframe(framed(bytes(wire))))

    def test_rejects_bad_wire_sync(self) -> None:
        wire = bytearray(golden_blocks()[0].wire)
        wire[0] = 0x17

        with self.assertRaises(ValueError):
            list(framing.unframe(framed(bytes(wire))))


if __name__ == "__main__":
    unittest.main()

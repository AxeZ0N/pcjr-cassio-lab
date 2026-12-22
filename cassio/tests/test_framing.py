import unittest
import warnings
from pathlib import Path

from cassio import framing, raw
from cassio.blocks import PaddedBlock
from cassio.framing import BIT_0_US, BIT_1_US, BLOCK_GAP_US, DecodeError

HEX_PATH = Path(__file__).resolve().parents[2] / "golden" / "hi.hex"
RAW_PATH = Path(__file__).resolve().parents[2] / "golden" / "hi.raw"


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


class FramingPhaseTests(unittest.TestCase):
    def test_leader_durations(self) -> None:
        self.assertEqual(framing.leader_durations(), [BIT_1_US] * 4096)

    def test_sync_durations(self) -> None:
        self.assertEqual(framing.sync_durations(), [BIT_0_US, BIT_0_US])

    def test_trailer_durations(self) -> None:
        self.assertEqual(framing.trailer_durations(), [BIT_1_US] * 64)

    def test_block_gap_us(self) -> None:
        self.assertEqual(framing.block_gap_us(), BLOCK_GAP_US)

    def test_wire_durations_most_significant_bit_first(self) -> None:
        self.assertEqual(
            framing.wire_durations(b"\x80"),
            [BIT_1_US, BIT_1_US] + [BIT_0_US, BIT_0_US] * 7,
        )

    def test_block_body_durations(self) -> None:
        block = golden_blocks()[0]
        body = framing.block_body_durations(block)

        self.assertEqual(len(body), 4146)
        self.assertEqual(body[:2], framing.sync_durations())
        self.assertEqual(body[2:], framing.wire_durations(block.wire))

    def test_bits_to_durations(self) -> None:
        self.assertEqual(
            framing.bits_to_durations([1, 0, 1]),
            [500, 500, 250, 250, 500, 500],
        )

    def test_bits_to_durations_rejects_non_bits(self) -> None:
        for bit in (-1, 2, None, "1"):
            with self.subTest(bit=bit):
                with self.assertRaises(ValueError):
                    framing.bits_to_durations([bit])


class FrameTests(unittest.TestCase):
    def test_frame_empty(self) -> None:
        self.assertEqual(list(framing.frame([])), [])

    def test_frame_canonical_phases(self) -> None:
        block = golden_blocks()[0]
        durations = list(framing.frame([block]))

        self.assertEqual(
            len(durations),
            len(framing.leader_durations())
            + len(framing.block_body_durations(block))
            + len(framing.trailer_durations()),
        )
        self.assertEqual(durations[:4096], [BIT_1_US] * 4096)
        self.assertEqual(durations[4096:4098], [BIT_0_US, BIT_0_US])
        self.assertEqual(
            durations[4098:4098 + 4144],
            framing.wire_durations(block.wire),
        )
        self.assertEqual(durations[-64:], [BIT_1_US] * 64)

    def test_frame_puts_one_gap_between_blocks(self) -> None:
        blocks = golden_blocks()
        durations = list(framing.frame(blocks))

        block_size = sum(
            (
                len(framing.leader_durations()),
                len(framing.block_body_durations(blocks[0])),
                len(framing.trailer_durations()),
            )
        )
        self.assertEqual(len(durations), 2 * block_size + 1)
        self.assertEqual(durations[block_size], BLOCK_GAP_US)

    def test_frame_accepts_iterator(self) -> None:
        blocks = golden_blocks()

        self.assertEqual(
            list(framing.frame(iter(blocks))),
            list(framing.frame(blocks)),
        )

    def test_frame_unframe_roundtrip(self) -> None:
        blocks = golden_blocks()

        self.assertEqual(list(framing.unframe(framing.frame(blocks))), blocks)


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

    def test_unframe_clean_trailer_does_not_warn(self) -> None:
        wire = golden_blocks()[0].wire

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            blocks = list(framing.unframe(framed(wire)))

        self.assertEqual(blocks, [PaddedBlock(wire)])
        self.assertEqual(caught, [])

    def test_unframe_ignores_fullb2_trailer_tail(self) -> None:
        wire = golden_blocks()[0].wire
        stream = (
            framed(wire)
            + [BLOCK_GAP_US]
            + framed(wire)
            + [505, 320]
            + [BLOCK_GAP_US]
            + framed(wire)
        )

        with self.assertWarnsRegex(
            RuntimeWarning, r"wire block 1 trailer half 61 is 320 us"
        ):
            blocks = list(framing.unframe(stream))

        self.assertEqual(blocks, [PaddedBlock(wire)] * 3)

    def test_unframe_ignores_unknown_trailer_tail_duration(self) -> None:
        wire = golden_blocks()[0].wire
        stream = framed(wire) + [100]

        with self.assertWarnsRegex(
            RuntimeWarning, r"wire block 0 trailer half 60 is 100 us"
        ):
            blocks = list(framing.unframe(stream))

        self.assertEqual(blocks, [PaddedBlock(wire)])

    def test_rejects_non_one_half_in_canonical_trailer(self) -> None:
        wire = golden_blocks()[0].wire
        stream = framed(wire)
        stream[-1] = BIT_0_US

        with self.assertRaisesRegex(DecodeError, "non-one half in trailer"):
            list(framing.unframe(stream))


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

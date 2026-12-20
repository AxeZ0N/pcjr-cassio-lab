import io
import os
import unittest
from pathlib import Path

from cassio.raw import durations_from_ticks, read_raw, write_raw

RAW_PATH = Path(__file__).resolve().parents[2] / "hi.raw"
PENDING = os.environ.get("CASSIO_STEP4") != "1"
PENDING_REASON = "step 4 pending; run with CASSIO_STEP4=1"


def golden_text() -> str:
    return RAW_PATH.read_text(encoding="ascii")


def read_text(text: str) -> list[int]:
    return read_raw(io.StringIO(text))


@unittest.skipIf(PENDING, PENDING_REASON)
class RawIoTests(unittest.TestCase):
    def test_read_golden_ticks(self) -> None:
        ticks = read_text(golden_text())

        self.assertEqual(len(ticks), 16608)
        self.assertEqual(ticks[0], 0)
        self.assertEqual(ticks[-1], 6829928)
        self.assertTrue(all(isinstance(tick, int) for tick in ticks))

    def test_read_ignores_levels(self) -> None:
        self.assertEqual(read_text("0,1\n466,0\n996,1\n"), [0, 466, 996])

    def test_read_empty_stream(self) -> None:
        self.assertEqual(read_text(""), [])

    def test_read_does_not_require_alternating_levels(self) -> None:
        # PLAN: level is validated as 0/1 only and otherwise ignored.
        self.assertEqual(read_text("0,0\n466,0\n996,1\n"), [0, 466, 996])

    def test_roundtrip_golden_byte_identical(self) -> None:
        text = golden_text()
        out = io.StringIO()

        write_raw(read_text(text), out)

        self.assertEqual(out.getvalue(), text)

    def test_write_alternates_levels_from_zero(self) -> None:
        out = io.StringIO()

        write_raw([0, 466, 996, 1496, 2000], out)

        self.assertEqual(
            out.getvalue(), "0,0\n466,1\n996,0\n1496,1\n2000,0\n"
        )

    def test_write_accepts_iterator(self) -> None:
        out = io.StringIO()

        write_raw(iter([0, 466]), out)

        self.assertEqual(out.getvalue(), "0,0\n466,1\n")

    def test_write_empty_ticks(self) -> None:
        out = io.StringIO()

        write_raw([], out)

        self.assertEqual(out.getvalue(), "")


@unittest.skipIf(PENDING, PENDING_REASON)
class RawRejectTests(unittest.TestCase):
    def test_rejects_bad_line_shape(self) -> None:
        for text in ("0\n", "0,0,0\n", "0,0\n\n466,1\n"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    read_text(text)

    def test_rejects_non_integer_fields(self) -> None:
        for text in ("abc,0\n", "0,x\n", "0,1.0\n"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    read_text(text)

    def test_rejects_loose_tick_syntax(self) -> None:
        cases = (
            "+0,0\n", " 0,0\n", "0 ,0\n", "1_0,1\n", "-1,0\n", "0x10,0\n",
        )
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    read_text(text)

    def test_rejects_bad_level(self) -> None:
        cases = ("0,2\n", "0,-1\n", "0, 0\n", "0,0 \n", "0,00\n", "0,+0\n")
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    read_text(text)

    def test_rejects_non_increasing_ticks(self) -> None:
        for text in ("10,0\n10,1\n", "10,0\n9,1\n"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    read_text(text)


@unittest.skipIf(PENDING, PENDING_REASON)
class DurationTests(unittest.TestCase):
    def test_drops_baseline_interval(self) -> None:
        self.assertEqual(durations_from_ticks([0, 466, 966, 1466]), [500, 500])

    def test_durations_need_two_edges_after_baseline(self) -> None:
        self.assertEqual(durations_from_ticks([]), [])
        self.assertEqual(durations_from_ticks([5]), [])
        self.assertEqual(durations_from_ticks([0, 466]), [])

    def test_prunes_glitch_and_merges_neighbors(self) -> None:
        ticks = [0, 466, 966, 1466, 1526, 2026]

        self.assertEqual(durations_from_ticks(ticks), [500, 1060])

    def test_prunes_repeated_glitches_until_stable(self) -> None:
        ticks = [0, 466, 966, 1026, 1526, 1586, 2086]

        self.assertEqual(durations_from_ticks(ticks), [1620])

    def test_prunes_glitch_at_end(self) -> None:
        ticks = [0, 466, 966, 1466, 1526]

        self.assertEqual(durations_from_ticks(ticks), [500])

    def test_pruning_threshold_is_strict(self) -> None:
        kept = [0, 466, 966, 1116, 1616]
        pruned = [0, 466, 966, 1115, 1615]

        self.assertEqual(durations_from_ticks(kept), [500, 150, 500])
        self.assertEqual(durations_from_ticks(pruned), [1149])

    def test_golden_durations(self) -> None:
        ticks = read_text(golden_text())
        durations = durations_from_ticks(ticks)

        self.assertEqual(len(durations), len(ticks) - 2)
        self.assertEqual(durations[0], 530)
        self.assertEqual(durations[-1], 460)
        self.assertGreaterEqual(min(durations), 150)


if __name__ == "__main__":
    unittest.main()

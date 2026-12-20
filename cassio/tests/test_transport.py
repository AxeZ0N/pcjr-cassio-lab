import contextlib
import io
import sys
import tempfile
import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

from cassio import cli, framing
from cassio.blocks import PaddedBlock
from cassio.transport import (
    FakeTransport,
    PigpioTransport,
    _pulse_specs,
)

HEX_PATH = Path(__file__).resolve().parents[2] / "hi.hex"


def golden_blocks() -> list[PaddedBlock]:
    lines = HEX_PATH.read_text(encoding="ascii").splitlines()
    return [PaddedBlock.from_hex(line) for line in lines]


@dataclass(frozen=True)
class FakePulse:
    gpio_on: int
    gpio_off: int
    delay_us: int


class FakePi:
    def __init__(
        self,
        *,
        connected: bool = True,
        rcs: dict[str, int] | None = None,
        add_override: int | None = None,
    ) -> None:
        self.connected = connected
        self.rcs = dict(rcs or {})
        self.add_override = add_override
        self.calls: list[tuple] = []
        self.added: list[list[FakePulse]] = []
        self.chains: list[list[int]] = []
        self.next_wid = 1
        self.stopped = False

    def _rc(self, name: str) -> int:
        return self.rcs.get(name, 0)

    def set_mode(self, pin: int, mode: int) -> int:
        self.calls.append(("set_mode", pin, mode))
        return self._rc("set_mode")

    def wave_clear(self) -> int:
        self.calls.append(("wave_clear",))
        return self._rc("wave_clear")

    def wave_add_generic(self, pulses: list[FakePulse]) -> int:
        self.calls.append(("wave_add_generic", len(pulses)))
        self.added.append(list(pulses))
        if self.add_override is not None:
            return self.add_override
        return self._rc("wave_add_generic") if "wave_add_generic" in self.rcs else len(pulses)

    def wave_create(self) -> int:
        self.calls.append(("wave_create",))
        if "wave_create" in self.rcs:
            return self.rcs["wave_create"]
        wid = self.next_wid
        self.next_wid += 1
        return wid

    def wave_chain(self, chain: list[int]) -> int:
        self.calls.append(("wave_chain", list(chain)))
        self.chains.append(list(chain))
        return self._rc("wave_chain")

    def wave_tx_busy(self) -> bool:
        self.calls.append(("wave_tx_busy",))
        return False

    def wave_delete(self, wid: int) -> int:
        self.calls.append(("wave_delete", wid))
        return self._rc("wave_delete")

    def stop(self) -> None:
        self.calls.append(("stop",))
        self.stopped = True


@contextlib.contextmanager
def fake_pigpio(pi: FakePi):
    module = types.ModuleType("pigpio")
    module.OUTPUT = 1
    module.INPUT = 0
    module.EITHER_EDGE = 1
    module.TIMEOUT = 24
    module.pulse = FakePulse
    module.pi = lambda: pi
    with mock.patch.dict(sys.modules, {"pigpio": module}):
        yield module


class EstimateTests(unittest.TestCase):
    def test_estimate_matches_framed_durations(self) -> None:
        blocks = golden_blocks()
        transport = FakeTransport()

        self.assertEqual(
            transport.estimate(blocks),
            sum(framing.frame(blocks)) / 1_000_000,
        )

    def test_estimate_empty_is_zero(self) -> None:
        self.assertEqual(FakeTransport().estimate([]), 0.0)

    def test_estimate_includes_gap_once_between_blocks(self) -> None:
        blocks = golden_blocks()
        transport = FakeTransport()

        self.assertAlmostEqual(
            transport.estimate(blocks)
            - transport.estimate([blocks[0]])
            - transport.estimate([blocks[1]]),
            framing.block_gap_us() / 1_000_000,
        )

    def test_estimate_golden_seconds(self) -> None:
        self.assertEqual(round(FakeTransport().estimate(golden_blocks()), 3), 6.853)


class FakeSendTests(unittest.TestCase):
    def test_send_records_wire_blocks_and_expected_time(self) -> None:
        blocks = golden_blocks()
        transport = FakeTransport()

        transport.send(blocks)

        self.assertEqual(transport.sent, [blocks])
        self.assertEqual(transport.expected_s, transport.estimate(blocks))
        self.assertIsNone(transport.actual_s)

    def test_send_rejects_empty(self) -> None:
        with self.assertRaises(ValueError):
            FakeTransport().send([])

    def test_cli_load_sends_wire_blocks(self) -> None:
        blocks = golden_blocks()
        transport = FakeTransport()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "hi.hex")
            path.write_text(
                "\n".join(block.to_hex() for block in blocks) + "\n",
                encoding="ascii",
            )
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                cli.load_py(str(path), transport)

        self.assertEqual(transport.sent, [blocks])
        output = stderr.getvalue()
        self.assertIn(f"Block #0:\n{blocks[0].to_hex()}\n", output)
        self.assertIn(f"Expected tx time: {transport.expected_s:.3f}", output)


class PulseTests(unittest.TestCase):
    def test_pulse_specs_alternate_high_and_low(self) -> None:
        self.assertEqual(
            _pulse_specs(0b100, [250, 250, 500]),
            [(0b100, 0, 250), (0, 0b100, 250), (0b100, 0, 500)],
        )

    def test_pulse_specs_empty(self) -> None:
        self.assertEqual(_pulse_specs(0b100, []), [])


class PigpioSendTests(unittest.TestCase):
    def test_send_chains_pilot_body_and_trailer(self) -> None:
        blocks = golden_blocks()
        pi = FakePi()
        transport = PigpioTransport(send_pin=4)
        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write") as write, \
                mock.patch("cassio.transport.time.sleep") as sleep, \
                mock.patch(
                    "cassio.transport.time.monotonic",
                    side_effect=[10.0, 12.5],
                ):
            transport.send(blocks)

        mask = 1 << 4
        self.assertEqual(transport.expected_s, transport.estimate(blocks))
        self.assertEqual(transport.actual_s, 2.5)
        write.assert_called_once_with('LOAD "CAS1:"\n')
        self.assertEqual(
            [call.args for call in sleep.call_args_list],
            [(0.5,), (0.45,)],
        )
        self.assertEqual(
            pi.calls,
            [
                ("set_mode", 4, 1),
                ("wave_clear",),
                ("wave_add_generic", 2),
                ("wave_create",),
                ("wave_add_generic", 4146),
                ("wave_create",),
                ("wave_chain", [255, 0, 1, 255, 1, 0, 8, 2, 255, 0, 1, 255, 1, 32, 0]),
                ("wave_tx_busy",),
                ("wave_delete", 2),
                ("wave_add_generic", 4146),
                ("wave_create",),
                ("wave_chain", [255, 0, 1, 255, 1, 0, 8, 3, 255, 0, 1, 255, 1, 32, 0]),
                ("wave_tx_busy",),
                ("wave_delete", 3),
                ("wave_clear",),
                ("stop",),
            ],
        )
        self.assertEqual(
            pi.added[0],
            [FakePulse(mask, 0, 500), FakePulse(0, mask, 500)],
        )
        self.assertEqual(
            pi.added[1][:10],
            [FakePulse(mask, 0, 250), FakePulse(0, mask, 250)] * 4
            + [FakePulse(mask, 0, 500), FakePulse(0, mask, 500)],
        )
        self.assertEqual(len(pi.added[1]), 4146)
        self.assertEqual(len(pi.added[2]), 4146)
        self.assertEqual(pi.stopped, True)

    def test_send_requires_daemon(self) -> None:
        pi = FakePi(connected=False)
        with fake_pigpio(pi):
            with self.assertRaisesRegex(RuntimeError, "pigpiod not running"):
                PigpioTransport().send(golden_blocks())
        self.assertFalse(pi.stopped)

    def test_send_checks_set_mode_and_cleans_up(self) -> None:
        pi = FakePi(rcs={"set_mode": -1})
        with fake_pigpio(pi):
            with self.assertRaisesRegex(RuntimeError, r"set_mode\(GPIO4, OUTPUT\) failed: -1"):
                PigpioTransport().send(golden_blocks())
        self.assertEqual(
            pi.calls,
            [("set_mode", 4, 1), ("wave_clear",), ("stop",)],
        )
        self.assertTrue(pi.stopped)

    def test_send_checks_wave_add_count_and_cleans_up(self) -> None:
        pi = FakePi(add_override=0)
        transport = PigpioTransport()
        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write"), \
                mock.patch("cassio.transport.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "wave_add_generic added 0"):
                transport.send([golden_blocks()[0]])
        self.assertTrue(pi.stopped)
        self.assertEqual(pi.calls[-1], ("stop",))
        self.assertEqual(pi.calls[-2], ("wave_clear",))

    def test_send_checks_wave_chain_and_cleans_up(self) -> None:
        pi = FakePi(rcs={"wave_chain": -2})
        transport = PigpioTransport()
        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write"), \
                mock.patch("cassio.transport.time.sleep"):
            with self.assertRaisesRegex(RuntimeError, "wave_chain failed: -2"):
                transport.send([golden_blocks()[0]])
        self.assertTrue(pi.stopped)
        self.assertEqual(pi.calls[-1], ("stop",))
        self.assertEqual(pi.calls[-2], ("wave_clear",))


if __name__ == "__main__":
    unittest.main()

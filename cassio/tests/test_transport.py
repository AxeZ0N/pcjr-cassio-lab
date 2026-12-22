import contextlib
import io
import sys
import tempfile
import threading
import time
import types
import unittest
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

from cassio import cli, framing
from cassio.blocks import PaddedBlock
from cassio.raw import durations_from_ticks
from cassio.transport import (
    FakeTransport,
    PigpioTransport,
    _CaptureSession,
    _pulse_specs,
)

HEX_PATH = Path(__file__).resolve().parents[2] / "golden" / "hi.hex"
TIMEOUT = 24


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
        tick_values: list[int] | None = None,
    ) -> None:
        self.connected = connected
        self.rcs = dict(rcs or {})
        self.add_override = add_override
        self.calls: list[tuple] = []
        self.added: list[list[FakePulse]] = []
        self.chains: list[list[int]] = []
        self.next_wid = 1
        self.stopped = False
        self.tick_values = list(tick_values or [100, 9000])
        self.tick_index = 0
        self.callback_fn = None

    def _rc(self, name: str, value: int | None = None) -> int:
        if value is not None and f"{name}:{value}" in self.rcs:
            return self.rcs[f"{name}:{value}"]
        return self.rcs.get(name, 0)

    def set_mode(self, pin: int, mode: int) -> int:
        self.calls.append(("set_mode", pin, mode))
        return self._rc("set_mode", mode)

    def set_glitch_filter(self, pin: int, glitch_us: int) -> int:
        self.calls.append(("set_glitch_filter", pin, glitch_us))
        return self._rc("set_glitch_filter", glitch_us)

    def set_watchdog(self, pin: int, timeout_ms: int) -> int:
        self.calls.append(("set_watchdog", pin, timeout_ms))
        return self._rc("set_watchdog", timeout_ms)

    def get_current_tick(self) -> int:
        index = min(self.tick_index, len(self.tick_values) - 1)
        tick = self.tick_values[index]
        self.tick_index += 1
        self.calls.append(("get_current_tick", tick))
        return tick

    def callback(self, pin: int, edge: int, callback_fn) -> None:
        self.calls.append(("callback", pin, edge))
        self.callback_fn = callback_fn

    def emit(self, level: int, tick: int) -> None:
        if self.callback_fn is None:
            raise AssertionError("no pigpio callback registered")
        self.callback_fn(0, level, tick)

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
    module.TIMEOUT = TIMEOUT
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
                ("wave_add_generic", 2),
                ("wave_create",),
                ("wave_add_generic", 4146),
                ("wave_create",),
                ("wave_chain", [255, 0, 1, 255, 1, 0, 8, 3, 255, 0, 2, 255, 1, 32, 0]),
                ("wave_tx_busy",),
                ("wave_delete", 3),
                ("wave_add_generic", 4146),
                ("wave_create",),
                ("wave_chain", [255, 0, 1, 255, 1, 0, 8, 4, 255, 0, 2, 255, 1, 32, 0]),
                ("wave_tx_busy",),
                ("wave_delete", 4),
                ("wave_clear",),
                ("stop",),
            ],
        )
        one_bit = [FakePulse(mask, 0, 500), FakePulse(0, mask, 500)]
        self.assertEqual(pi.added[0], one_bit)
        self.assertEqual(pi.added[1], one_bit)
        self.assertEqual(
            pi.added[2][:10],
            [FakePulse(mask, 0, 250), FakePulse(0, mask, 250)] * 4
            + [FakePulse(mask, 0, 500), FakePulse(0, mask, 500)],
        )
        self.assertEqual(len(pi.added[2]), 4146)
        self.assertEqual(len(pi.added[3]), 4146)
        self.assertTrue(pi.stopped)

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


class CaptureSessionTests(unittest.TestCase):
    def test_state_sequence_appends_edges_only(self) -> None:
        session = _CaptureSession()
        session.add_baseline(0)

        self.assertEqual(session.state, "syncing")
        session.record(True, 5)
        self.assertEqual(session.state, "syncing")
        session.arm()
        self.assertEqual(session.state, "armed")
        session.record(False, 20)
        self.assertEqual(session.state, "recording")
        session.record(False, 30)
        session.record(True, 40)

        self.assertEqual(session.state, "done")
        self.assertEqual(session.ticks, [0, 20, 30])
        self.assertEqual(session.edge_count, 2)
        session.wait(0)
        session.record(False, 50)
        self.assertEqual(session.ticks, [0, 20, 30])

    def test_timeout_while_armed_waits_for_first_edge(self) -> None:
        session = _CaptureSession()
        session.add_baseline(0)
        session.arm()
        session.record(True, 10)
        session.record(True, 20)
        session.record(True, 30)

        self.assertEqual(session.state, "armed")
        self.assertEqual(session.ticks, [0])
        self.assertEqual(session.edge_count, 0)
        with self.assertRaisesRegex(
            TimeoutError, "timed out while armed after 0 edges"
        ):
            session.wait(0)

        session.record(False, 40)
        session.record(True, 50)
        self.assertEqual(session.state, "done")
        self.assertEqual(session.ticks, [0, 40])
        self.assertEqual(session.edge_count, 1)
        session.wait(0)

    def test_wait_timeout_resets_on_edge_activity(self) -> None:
        session = _CaptureSession()
        session.add_baseline(0)
        session.arm()

        def produce() -> None:
            for tick in range(20, 100, 10):
                time.sleep(0.02)
                session.record(False, tick)
            time.sleep(0.02)
            session.record(True, 100)

        worker = threading.Thread(target=produce)
        worker.start()
        try:
            session.wait(0.1)
        finally:
            worker.join()

        self.assertEqual(session.state, "done")
        self.assertEqual(session.edge_count, 8)

    def test_stray_signal_fails_loudly(self) -> None:
        session = _CaptureSession()
        session.add_baseline(0)
        session.record(False, 10)

        with self.assertRaisesRegex(RuntimeError, "Stray signal"):
            session.wait(0)


class PigpioCaptureTests(unittest.TestCase):
    def test_capture_config_defaults(self) -> None:
        transport = PigpioTransport()

        self.assertEqual(transport.send_pin, 4)
        self.assertEqual(transport.capture_pin, 3)
        self.assertEqual(transport.glitch_us, 150)
        self.assertEqual(transport.idle_ms, 5000)
        self.assertEqual(transport.timeout_s, 15.0)

    def test_capture_mirrors_save_sequence_and_appends_closing_tick(self) -> None:
        pi = FakePi(tick_values=[100, 9000])
        transport = PigpioTransport()
        events = []

        def fake_sleep(seconds: float) -> None:
            events.append(("sleep", seconds))

        def fake_write(payload: str) -> None:
            events.append(("write", payload))
            pi.emit(TIMEOUT, 1000)
            pi.emit(0, 2000)
            pi.emit(1, 3000)
            pi.emit(TIMEOUT, 4000)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write", side_effect=fake_write), \
                mock.patch("cassio.transport.time.sleep", side_effect=fake_sleep):
            ticks = transport.capture("CAS1:TEST", ", B")

        self.assertEqual(ticks, [100, 2000, 3000, 9000])
        self.assertEqual(
            events,
            [
                ("sleep", 0.5),
                ("write", 'SAVE "CAS1:TEST", B\n'),
                ("sleep", 0.5),
            ],
        )
        self.assertEqual(
            pi.calls,
            [
                ("set_mode", 3, 0),
                ("set_glitch_filter", 3, 150),
                ("set_watchdog", 3, 5000),
                ("get_current_tick", 100),
                ("callback", 3, 1),
                ("get_current_tick", 9000),
                ("set_watchdog", 3, 0),
                ("set_glitch_filter", 3, 0),
                ("stop",),
            ],
        )
        self.assertTrue(pi.stopped)

    def test_capture_uses_configured_pin_and_windows(self) -> None:
        pi = FakePi(tick_values=[10, 90])
        transport = PigpioTransport(
            send_pin=5,
            capture_pin=6,
            glitch_us=20,
            idle_ms=200,
            timeout_s=1.5,
        )

        def fake_write(payload: str) -> None:
            pi.emit(TIMEOUT, 20)
            pi.emit(0, 30)
            pi.emit(TIMEOUT, 40)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write", side_effect=fake_write), \
                mock.patch("cassio.transport.time.sleep"):
            ticks = transport.capture("CAS1:TEST")

        self.assertEqual(ticks, [10, 30, 90])
        self.assertIn(("set_mode", 6, 0), pi.calls)
        self.assertIn(("set_glitch_filter", 6, 20), pi.calls)
        self.assertIn(("set_watchdog", 6, 200), pi.calls)
        self.assertIn(("set_watchdog", 6, 0), pi.calls)
        self.assertIn(("set_glitch_filter", 6, 0), pi.calls)

    def test_capture_requires_daemon(self) -> None:
        pi = FakePi(connected=False)
        with fake_pigpio(pi):
            with self.assertRaisesRegex(RuntimeError, "pigpiod not running"):
                PigpioTransport().capture("CAS1:TEST")
        self.assertFalse(pi.stopped)

    def test_capture_rejects_stray_signal_and_cleans_up(self) -> None:
        pi = FakePi()
        transport = PigpioTransport()
        emitted = False

        def fake_sleep(seconds: float) -> None:
            nonlocal emitted
            if not emitted:
                emitted = True
                pi.emit(0, 1000)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write"), \
                mock.patch("cassio.transport.time.sleep", side_effect=fake_sleep):
            with self.assertRaisesRegex(RuntimeError, "Stray signal"):
                transport.capture("CAS1:TEST")

        self.assertTrue(pi.stopped)
        self.assertIn(("set_watchdog", 3, 0), pi.calls)
        self.assertIn(("set_glitch_filter", 3, 0), pi.calls)
        self.assertEqual(pi.calls[-1], ("stop",))

    def test_capture_timeout_raises_and_cleans_up(self) -> None:
        pi = FakePi()
        transport = PigpioTransport(timeout_s=0.001)

        def fake_write(payload: str) -> None:
            pi.emit(TIMEOUT, 500)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write", side_effect=fake_write), \
                mock.patch("cassio.transport.time.sleep"):
            with self.assertRaises(TimeoutError):
                transport.capture("CAS1:TEST")

        self.assertTrue(pi.stopped)
        self.assertIn(("set_watchdog", 3, 0), pi.calls)
        self.assertIn(("set_glitch_filter", 3, 0), pi.calls)
        self.assertEqual(pi.calls[-1], ("stop",))

    def test_capture_checks_setup_rc_and_still_cleans_up(self) -> None:
        pi = FakePi(rcs={"set_mode": -3})
        transport = PigpioTransport()

        with fake_pigpio(pi):
            with self.assertRaisesRegex(
                RuntimeError, r"set_mode\(GPIO3, INPUT\) failed: -3"
            ):
                transport.capture("CAS1:TEST")

        self.assertEqual(
            pi.calls,
            [
                ("set_mode", 3, 0),
                ("set_watchdog", 3, 0),
                ("set_glitch_filter", 3, 0),
                ("stop",),
            ],
        )

    def test_capture_checks_cleanup_rc_after_success(self) -> None:
        pi = FakePi(rcs={"set_watchdog:0": -5})
        transport = PigpioTransport()

        def fake_write(payload: str) -> None:
            pi.emit(TIMEOUT, 20)
            pi.emit(0, 30)
            pi.emit(TIMEOUT, 40)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write", side_effect=fake_write), \
                mock.patch("cassio.transport.time.sleep"):
            with self.assertRaisesRegex(
                RuntimeError, r"set_watchdog\(GPIO3, 0\) failed: -5"
            ):
                transport.capture("CAS1:TEST")

        self.assertTrue(pi.stopped)
        self.assertIn(("set_glitch_filter", 3, 0), pi.calls)
        self.assertEqual(pi.calls[-1], ("stop",))

    def test_capture_ignores_extra_watchdog_timeouts_before_first_edge(self) -> None:
        pi = FakePi()
        transport = PigpioTransport()

        def fake_write(payload: str) -> None:
            pi.emit(TIMEOUT, 500)
            pi.emit(TIMEOUT, 1000)
            pi.emit(0, 1500)
            pi.emit(1, 2000)
            pi.emit(TIMEOUT, 2500)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write", side_effect=fake_write), \
                mock.patch("cassio.transport.time.sleep"):
            ticks = transport.capture("CAS1:TEST")

        self.assertEqual(ticks, [100, 1500, 2000, 9000])
        self.assertTrue(pi.stopped)
        self.assertIn(("set_watchdog", 3, 0), pi.calls)
        self.assertIn(("set_glitch_filter", 3, 0), pi.calls)

    def test_capture_timeout_with_no_edges_cleans_up(self) -> None:
        pi = FakePi()
        transport = PigpioTransport(timeout_s=0.001)

        def fake_write(payload: str) -> None:
            pi.emit(TIMEOUT, 500)
            pi.emit(TIMEOUT, 600)

        with fake_pigpio(pi), \
                mock.patch.object(transport, "_write", side_effect=fake_write), \
                mock.patch("cassio.transport.time.sleep"):
            with self.assertRaisesRegex(
                TimeoutError, "timed out while armed after 0 edges"
            ):
                transport.capture("CAS1:TEST")

        self.assertTrue(pi.stopped)
        self.assertIn(("set_watchdog", 3, 0), pi.calls)
        self.assertIn(("set_glitch_filter", 3, 0), pi.calls)


class FakeCaptureTests(unittest.TestCase):
    def test_capture_returns_copy_and_records_call(self) -> None:
        transport = FakeTransport(ticks=(10, 20, 30))

        ticks = transport.capture("CAS1:TEST", ", B")

        self.assertEqual(ticks, [10, 20, 30])
        self.assertEqual(transport.capture_calls, [("CAS1:TEST", ", B")])
        ticks.append(40)
        self.assertEqual(transport.capture("CAS1:TEST", ", B"), [10, 20, 30])

    def test_save_load_roundtrip_with_fake_transport(self) -> None:
        blocks = golden_blocks()
        durations = list(framing.frame(blocks))
        ticks = [0, 1]
        for duration in durations:
            ticks.append(ticks[-1] + duration)
        ticks.append(ticks[-1] + 500_000)

        captured = FakeTransport(ticks=ticks).capture("CAS1:HI", "A")
        normalized = durations_from_ticks(captured)
        decoded = list(framing.unframe(normalized))
        loader = FakeTransport()
        loader.send(decoded)

        self.assertEqual(normalized, durations + [500_000])
        self.assertEqual(decoded, blocks)
        self.assertEqual(loader.sent, [blocks])
        self.assertEqual(loader.expected_s, loader.estimate(blocks))
        self.assertIsNone(loader.actual_s)


if __name__ == "__main__":
    unittest.main()

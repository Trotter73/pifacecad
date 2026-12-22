"""PiFaceLCD against a model of the real hardware (see fake_hardware.py).

    PYTHONPATH=.:tests python3 -m unittest tests.test_lcd_fast_writes
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fake_hardware import FakePiFaceCAD  # noqa: E402

import pifacecad  # noqa: E402
import pifacecad.lcd as lcd_module  # noqa: E402


class LCDTests(unittest.TestCase):
    def setUp(self):
        self.hw = FakePiFaceCAD()
        self.hw.__enter__()
        self.addCleanup(self.hw.__exit__)
        self.cad = pifacecad.PiFaceCAD()
        self.lcd = self.cad.lcd

    def assertClean(self):
        self.assertEqual(self.hw.violations, [])

    def test_init_puts_lcd_in_4bit_mode_cleanly(self):
        self.assertTrue(self.hw.lcd.four_bit)
        self.assertClean()

    def test_text_lands_on_both_rows(self):
        self.lcd.clear()
        self.lcd.set_cursor(0, 0)
        self.lcd.write("Hello, world!")
        self.lcd.set_cursor(0, 1)
        self.lcd.write("Second row")
        row0, row1 = self.hw.lcd.rows()
        self.assertEqual(row0.rstrip(), "Hello, world!")
        self.assertEqual(row1.rstrip(), "Second row")
        self.assertClean()

    def test_newline_in_write(self):
        self.lcd.clear()
        self.lcd.write("top\nbottom")
        row0, row1 = self.hw.lcd.rows()
        self.assertEqual((row0.rstrip(), row1.rstrip()), ("top", "bottom"))

    def test_every_byte_value_survives(self):
        self.lcd.clear()
        for value in (0x00, 0x0F, 0x10, 0x5A, 0xA5, 0xF0, 0xFF):
            self.lcd.send_data(value)
        sent = [b for kind, b in self.hw.lcd.log if kind == "data"]
        self.assertEqual(sent, [0x00, 0x0F, 0x10, 0x5A, 0xA5, 0xF0, 0xFF])
        self.assertClean()

    def test_command_bytes_are_commands_and_data_bytes_are_data(self):
        self.hw.lcd.log[:] = []
        self.lcd.send_command(0x80)
        self.lcd.send_data(0x41)
        self.assertEqual(self.hw.lcd.log, [("cmd", 0x80), ("data", 0x41)])

    def test_custom_bitmap(self):
        bitmap = pifacecad.LCDBitmap([0x04, 0x0E, 0x1F, 0x0E, 0x04, 0, 0, 0])
        self.lcd.clear()
        self.lcd.store_custom_bitmap(3, bitmap)
        self.assertEqual(self.hw.lcd.cgram[24:32], list(bitmap))
        self.lcd.set_cursor(0, 0)
        self.lcd.write_custom_bitmap(3)
        self.assertEqual(self.hw.lcd.ddram[0], 3)
        self.assertClean()

    def test_backlight_toggles_without_disturbing_the_lcd(self):
        self.lcd.clear()
        self.lcd.write("keep me")
        self.lcd.backlight_on()
        self.assertTrue(self.hw.backlight)
        self.lcd.write("!")
        self.assertTrue(self.hw.backlight)  # writing text keeps it on
        self.lcd.backlight_off()
        self.assertFalse(self.hw.backlight)
        self.lcd.write("?")
        self.assertFalse(self.hw.backlight)
        self.assertTrue(self.hw.lcd.rows()[0].startswith("keep me!?"))
        self.assertClean()

    def test_one_read_per_call_not_per_signal(self):
        self.lcd.clear()
        self.hw.reads = 0
        self.lcd.write("x" * 16)
        self.assertEqual(self.hw.reads, 1)

    def test_transfers_per_character(self):
        self.lcd.clear()
        self.hw.transfers = 0
        self.lcd.write("x" * 16)
        # one set_ddram_address command + 16 characters, 6 transfers each,
        # plus the single read of the port at the start of the call
        self.assertEqual(self.hw.transfers, 17 * 6 + 1)

    def test_one_system_call_per_byte_and_per_write(self):
        self.lcd.clear()
        self.hw.calls = 0
        self.lcd.send_data(0x41)
        self.assertEqual(self.hw.calls, 2)  # read the port, send the byte
        self.hw.calls = 0
        self.lcd.write("x" * 16)  # address command + 16 characters
        self.assertEqual(self.hw.calls, 2)

    def test_batched_block_sends_both_rows_in_one_call(self):
        self.lcd.clear()
        self.hw.calls = 0
        with self.lcd.batched():
            self.lcd.set_cursor(0, 0)
            self.lcd.write("top row")
            self.lcd.set_cursor(0, 1)
            self.lcd.write("bottom row")
            self.assertEqual(self.hw.calls, 1)  # only the port read so far
        self.assertEqual(self.hw.calls, 2)
        row0, row1 = self.hw.lcd.rows()
        self.assertEqual((row0.rstrip(), row1.rstrip()), ("top row", "bottom row"))
        self.assertClean()

    def test_every_byte_ends_with_the_settle_delay(self):
        self.lcd.clear()
        self.hw.byte_end_delays[:] = []
        self.lcd.write("hello")
        self.assertEqual(len(self.hw.byte_end_delays), 6)  # address + 5
        self.assertTrue(all(d >= 37 for d in self.hw.byte_end_delays),
                        self.hw.byte_end_delays)

    def test_exception_inside_batch_sends_nothing_and_resyncs(self):
        self.lcd.clear()
        before = self.hw.writes
        with self.assertRaises(RuntimeError):
            with self.lcd.batched():
                self.lcd.send_data(0x41)
                raise RuntimeError("boom")
        self.assertEqual(self.hw.writes, before)  # nothing was written
        self.lcd.write("ok")  # still works afterwards
        self.assertTrue(self.hw.lcd.rows()[0].startswith("ok"))
        self.assertClean()

    def test_falls_back_without_write_many(self):
        # an older pifacecommon has no write_many: same result, one call each
        import pifacecommon.mcp23s17 as mcp
        with mock.patch.object(mcp.MCP23S17, "write_many", None, create=True):
            self.lcd.clear()
            self.hw.calls = 0
            self.lcd.write("fallback")
            self.assertEqual(self.hw.calls, 9 * 6 + 1)
        self.assertTrue(self.hw.lcd.rows()[0].startswith("fallback"))
        self.assertClean()

    def test_direct_port_writes_are_noticed_without_resync(self):
        self.lcd.backlight_on()
        self.cad.gpiob.value = 0  # someone else clears the whole port
        self.lcd.send_data(0x41)
        self.assertFalse(self.hw.backlight)  # not forced back on from a stale copy
        self.assertClean()

    def test_backlight_set_directly_survives_text_writes(self):
        self.lcd.write("a")
        self.cad.gpiob.bits[7].value = 1  # app switches backlight on by itself
        self.lcd.write("b")
        self.assertTrue(self.hw.backlight)
        self.assertTrue(self.hw.lcd.rows()[0].startswith("ab"))

    def test_data_port_then_pulse_clock_still_works(self):
        self.lcd.data_port.value = 0x5  # old-style direct use
        self.lcd.pulse_clock()
        self.assertEqual(self.hw.regs[0x13] & 0x0F, 0x5)
        self.assertClean()

    def test_resync_port_still_exists(self):
        self.lcd.resync_port()

    def test_pulse_clock_still_works(self):
        before = self.hw.writes
        self.lcd.pulse_clock()
        self.assertEqual(self.hw.writes - before, 2)

    def test_speed_hz_is_used(self):
        cad = pifacecad.PiFaceCAD(speed_hz=1000000)
        self.assertEqual(cad.speed_hz, 1000000)
        self.hw.speeds[:] = []
        cad.lcd.write("hi")
        self.assertEqual(set(self.hw.speeds), {1000000})

    def test_default_speed_unchanged(self):
        self.assertEqual(self.cad.speed_hz, 100000)

    def test_switches_still_read(self):
        self.hw.regs[0x12] = 0xFF ^ 0b00100000  # button 5 pressed (active low)
        self.assertEqual(self.cad.switch_port.value, 0b00100000)


if __name__ == "__main__":
    unittest.main()

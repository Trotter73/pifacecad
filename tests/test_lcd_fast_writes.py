"""PiFaceLCD against a model of the real hardware (see fake_hardware.py).

    PYTHONPATH=.:tests python3 -m unittest tests.test_lcd_fast_writes
"""
import os
import sys
import unittest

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

    def test_no_reads_while_writing(self):
        self.lcd.clear()
        self.hw.reads = 0
        self.lcd.write("x" * 16)
        self.assertEqual(self.hw.reads, 0)

    def test_transfers_per_character(self):
        self.lcd.clear()
        self.hw.transfers = 0
        self.lcd.write("x" * 16)
        # one set_ddram_address command + 16 characters, 6 transfers each
        self.assertEqual(self.hw.transfers, 17 * 6)

    def test_resync_after_direct_port_write(self):
        self.lcd.backlight_on()
        self.cad.gpiob.value = 0  # someone else clears the whole port
        self.lcd.resync_port()
        self.lcd.send_data(0x41)
        self.assertFalse(self.hw.backlight)
        self.assertClean()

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

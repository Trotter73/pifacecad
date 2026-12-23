"""A software model of a PiFace Control and Display, for tests.

It replaces the SPI transport (``SPIDevice.spisend``) with a model of the
MCP23S17 I/O expander wired to an HD44780 LCD the way the PiFace CAD does it,
so the real ``pifacecommon`` and ``pifacecad`` classes run unmodified:

* GPIOB bits 0-3 = LCD D4-D7, bit 4 = E, bit 5 = RW, bit 6 = RS, bit 7 = backlight
* the LCD latches a nibble on the *falling* edge of E

While running it checks the things that make real hardware misbehave and
records them in ``violations``: RS/RW/data changing in the same SPI transfer
as an E edge (no setup/hold time), RW being driven high, and bytes sent
before the LCD is in 4-bit mode.
"""
import sys
import types

# pifacecad imports lirc (optional on some branches); stand in for it.
sys.modules.setdefault("lirc", types.ModuleType("lirc"))

import pifacecommon.interrupts  # noqa: E402
import pifacecommon.spi  # noqa: E402
import pifacecommon.mcp23s17 as mcp  # noqa: E402

E, RW, RS, BACKLIGHT, DATA = 1 << 4, 1 << 5, 1 << 6, 1 << 7, 0x0F


class FakeLCD(object):
    def __init__(self):
        self.ddram = [0x20] * 128
        self.cgram = [0] * 64
        self.ac = 0
        self.in_ddram = True
        self.increment = True
        self.four_bit = False
        self.display_on = False
        self.pending_hi = None
        self.log = []  # ('cmd'|'data', byte)

    def nibble(self, n, rs, violations):
        if not self.four_bit:
            if rs:
                violations.append("data nibble sent before 4-bit mode")
            if n == 0x2:
                self.four_bit = True
            return
        if self.pending_hi is None:
            self.pending_hi = (n, rs)
            return
        hi, hi_rs = self.pending_hi
        self.pending_hi = None
        if hi_rs != rs:
            violations.append("RS changed between the two nibbles of a byte")
        self.byte((hi << 4) | n, rs)

    def byte(self, b, rs):
        if rs:
            self.log.append(("data", b))
            if self.in_ddram:
                self.ddram[self.ac & 0x7F] = b
                self.ac = (self.ac + (1 if self.increment else -1)) & 0x7F
            else:
                self.cgram[self.ac & 0x3F] = b & 0x1F
                self.ac = (self.ac + 1) & 0x3F
            return
        self.log.append(("cmd", b))
        if b == 0x01:
            self.ddram = [0x20] * 128
            self.ac, self.in_ddram, self.increment = 0, True, True
        elif b & 0xFE == 0x02:
            self.ac, self.in_ddram = 0, True
        elif b & 0xFC == 0x04:
            self.increment = bool(b & 0x02)
        elif b & 0xF8 == 0x08:
            self.display_on = bool(b & 0x04)
        elif b & 0xC0 == 0x40:
            self.in_ddram, self.ac = False, b & 0x3F
        elif b & 0x80:
            self.in_ddram, self.ac = True, b & 0x7F

    def rows(self):
        return ("".join(chr(c) for c in self.ddram[0x00:0x10]),
                "".join(chr(c) for c in self.ddram[0x40:0x50]))


class FakePiFaceCAD(object):
    """Install with ``with FakePiFaceCAD() as hw:`` then use the real
    ``pifacecad.PiFaceCAD()``."""
    def __init__(self):
        self.regs = {}
        self.lcd = FakeLCD()
        self.violations = []
        self.transfers = 0
        self.calls = 0  # system calls: one per spisend / spisend_many
        self.delay = 0  # delay_usecs of the transfer being handled
        self.byte_end_delays = []  # delay after the last E-fall of each byte
        self.reads = 0
        self.writes = 0
        self.speeds = []

    # --- context manager that patches the SPI layer
    def __enter__(self):
        Irq = pifacecommon.interrupts.GPIOInterruptDevice
        self._orig = (pifacecommon.spi.SPIDevice.open_fd,
                      pifacecommon.spi.SPIDevice.spisend,
                      getattr(pifacecommon.spi.SPIDevice, "spisend_many", None),
                      Irq.gpio_interrupts_enable,
                      Irq.gpio_interrupts_disable)
        hw = self
        Irq.gpio_interrupts_enable = lambda dev: None  # no sysfs in tests
        Irq.gpio_interrupts_disable = lambda dev: None

        def open_fd(dev, spi_device):
            dev.fd = -1

        def spisend(dev, data):
            hw.calls += 1
            hw.speeds.append(dev.speed_hz)
            return hw.transfer(bytes(bytearray(data)), count_call=False)

        def spisend_many(dev, frames, delays=None):
            hw.calls += 1
            delays = delays or [0] * len(frames)
            hw.speeds.append(dev.speed_hz)
            out = []
            for frame, delay in zip(frames, delays):
                hw.delay = delay
                out.append(hw.transfer(bytes(bytearray(frame)), count_call=False))
            hw.delay = 0
            return out

        pifacecommon.spi.SPIDevice.open_fd = open_fd
        pifacecommon.spi.SPIDevice.spisend = spisend
        pifacecommon.spi.SPIDevice.spisend_many = spisend_many
        return self

    def __exit__(self, *exc):
        Irq = pifacecommon.interrupts.GPIOInterruptDevice
        (pifacecommon.spi.SPIDevice.open_fd,
         pifacecommon.spi.SPIDevice.spisend,
         many,
         Irq.gpio_interrupts_enable,
         Irq.gpio_interrupts_disable) = self._orig
        if many is None:
            del pifacecommon.spi.SPIDevice.spisend_many
        else:
            pifacecommon.spi.SPIDevice.spisend_many = many

    # --- the chip
    def transfer(self, data, count_call=True):
        self.transfers += 1
        ctrl, addr, value = bytearray(data)
        if ctrl & 1:  # read
            self.reads += 1
            return bytes(bytearray((0, 0, self.regs.get(addr, 0))))
        self.writes += 1
        old = self.regs.get(addr, 0)
        self.regs[addr] = value
        if addr in (mcp.GPIOB, mcp.OLATB):
            self.regs[mcp.GPIOB] = self.regs[mcp.OLATB] = value
            self.gpiob_changed(old, value)
        return bytes(bytearray((0, 0, 0)))

    def gpiob_changed(self, old, new):
        if new & RW:
            self.violations.append("RW driven high")
        e_edge = (old ^ new) & E
        if e_edge and (old ^ new) & (DATA | RS | RW):
            self.violations.append(
                "data/RS changed in the same transfer as an E edge "
                "(old=%#04x new=%#04x)" % (old, new))
        if old & E and not new & E:  # falling edge latches the nibble
            was_second = self.lcd.pending_hi is not None
            self.lcd.nibble(new & DATA, bool(new & RS), self.violations)
            if was_second and self.lcd.four_bit:
                self.byte_end_delays.append(self.delay)

    @property
    def backlight(self):
        return bool(self.regs.get(mcp.GPIOB, 0) & BACKLIGHT)

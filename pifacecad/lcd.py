import math
import contextlib
import time
import pifacecommon.mcp23s17


# mcp23s17 GPIOB to HD44780 pin map
PH_PIN_D4 = 0
PH_PIN_D5 = 1
PH_PIN_D6 = 2
PH_PIN_D7 = 3
PH_PIN_ENABLE = 4
PH_PIN_RW = 5
PH_PIN_RS = 6
PH_PIN_LED_EN = 7

# commands
LCD_CLEARDISPLAY = 0x01
LCD_RETURNHOME = 0x02
LCD_ENTRYMODESET = 0x04
LCD_DISPLAYCONTROL = 0x08
LCD_CURSORSHIFT = 0x10
LCD_FUNCTIONSET = 0x20
LCD_SETCGRAMADDR = 0x40
LCD_SETDDRAMADDR = 0x80
LCD_NEWLINE = 0xC0

# flags for display entry mode
LCD_ENTRYRIGHT = 0x00
LCD_ENTRYLEFT = 0x02
LCD_ENTRYSHIFTINCREMENT = 0x01
LCD_ENTRYSHIFTDECREMENT = 0x00

# flags for display on/off control
LCD_DISPLAYON = 0x04
LCD_DISPLAYOFF = 0x00
LCD_CURSORON = 0x02
LCD_CURSOROFF = 0x00
LCD_BLINKON = 0x01
LCD_BLINKOFF = 0x00

# flags for display/cursor shift
LCD_DISPLAYMOVE = 0x08
LCD_CURSORMOVE = 0x00

# flags for display/cursor shift
LCD_DISPLAYMOVE = 0x08
LCD_CURSORMOVE = 0x00
LCD_MOVERIGHT = 0x04
LCD_MOVELEFT = 0x00

# flags for function set
LCD_8BITMODE = 0x10
LCD_4BITMODE = 0x00
LCD_2LINE = 0x08
LCD_1LINE = 0x00
LCD_5x10DOTS = 0x04
LCD_5x8DOTS = 0x00

ROW_OFFSETS = [0x00, 0x40, 0x14, 0x54]

LCD_MAX_LINES = 2
LCD_WIDTH = 16
LCD_RAM_WIDTH = 80

# \ 1M for microseconds
PULSE_DELAY = 0.45 / float(1000000)  # 1us - pulse width must be > 450ns
SETTLE_DELAY = 37 / float(1000000)  # commands need 37us to settle
CLEAR_DISPLAY_DELAY = 3000 / float(1000000)

MAX_CUSTOM_BITMAPS = 8


class HD44780DataPort(pifacecommon.mcp23s17.MCP23S17RegisterNibble):
    """Data Port for an HD44780 LCD display. Must have the following
    properties:

        - value

    """
    def __init__(self, chip):
        super(HD44780DataPort, self).__init__(
            pifacecommon.mcp23s17.LOWER_NIBBLE,
            pifacecommon.mcp23s17.GPIOB,
            chip)


class HD44780ControlPort(pifacecommon.mcp23s17.MCP23S17Register):
    """Control Port for an HD44780 LCD display. Must have the following
    properties:

        - backlight_pin
        - read_write_pin
        - register_select_pin
        - enable_pin

    """
    def __init__(self, chip):
        super(HD44780ControlPort, self).__init__(
            pifacecommon.mcp23s17.GPIOB, chip)

    @property
    def backlight_pin(self):
        return self.bits[PH_PIN_LED_EN]

    @property
    def read_write_pin(self):
        return self.bits[PH_PIN_RW]

    @property
    def register_select_pin(self):
        return self.bits[PH_PIN_RS]

    @property
    def enable_pin(self):
        return self.bits[PH_PIN_ENABLE]


class HD44780LCD4bitModeMixIn(object):
    def send_byte(self, b):
        """Send byte to LCD. Each nibble is sent individually followed by a
        clock pulse because we're in 4 bit mode.

        :param b: The byte to send.
        :type b: int
        """
        self.data_port.value = (b >> 4) & 0xF
        self.pulse_clock()
        self.data_port.value = b & 0xF
        self.pulse_clock()

    def _pre_init_sequence(self):
        # init sequence from p.46 of datasheet.
        # https://www.sparkfun.com/datasheets/LCD/HD44780.pdf
        time.sleep(0.015)
        self.data_port.value = 0x3
        self.pulse_clock()

        time.sleep(0.0041)
        self.data_port.value = 0x3
        self.pulse_clock()

        time.sleep(0.0001)
        self.data_port.value = 0x3
        self.pulse_clock()

        self.data_port.value = 0x2
        self.pulse_clock()


class HD44780LCD8bitModeMixIn(object):
    def send_byte(self, b):
        """Send byte to LCD. *I've not tested this!*

        :param b: The byte to send.
        :type b: int
        """
        self.data_port.value = b
        self.pulse_clock()

    def _pre_init_sequence(self):
        # init sequence from p.45 of datasheet.
        # https://www.sparkfun.com/datasheets/LCD/HD44780.pdf
        time.sleep(0.015)
        self.data_port.value = 0x30
        self.pulse_clock()

        time.sleep(0.0041)
        self.data_port.value = 0x30
        self.pulse_clock()

        time.sleep(0.0001)
        self.data_port.value = 0x30
        self.pulse_clock()

        self.data_port.value = 0x20
        self.pulse_clock()


class HD44780LCD(object):
    """Component part of an HD4780, must be combined with a 4 or 8 bit mixin.
    """
    def __init__(self, control_port, data_port, init_lcd=True):
        self.control_port = control_port
        self.data_port = data_port

        self._cursor_position = [0, 0]
        self._viewport_corner = 0  # top left corner

        self.numrows = LCD_MAX_LINES
        self.numcols = LCD_RAM_WIDTH

        self.displaycontrol = 0
        self.displayfunction = 0
        self.displaymode = 0

        if init_lcd:
            self._pre_init_sequence()  # either 4 bit or 8 bit mode
            self._init_sequence()
            self.displaycontrol = LCD_DISPLAYON | LCD_CURSORON | LCD_BLINKON
            self.update_display_control()

    def _init_sequence(self):
        self.displayfunction = LCD_4BITMODE | LCD_2LINE | LCD_5x8DOTS
        self.update_function_set()

        self.displaycontrol = LCD_DISPLAYOFF
        self.update_display_control()

        self.clear()

        self.displaymode = LCD_ENTRYLEFT | LCD_ENTRYSHIFTDECREMENT
        self.update_entry_mode()

    @property
    def viewport_corner(self):
        """The top left corner of the current viewport."""
        return self._viewport_corner

    @viewport_corner.setter
    def viewport_corner(self, position):
        delta = position - self._viewport_corner
        if delta > 0:
            for i in range(delta):
                self.move_left()
        elif delta < 0:
            for i in range(abs(delta)):
                self.move_right()
        self._viewport_corner = position

    def see_cursor(self, col=None):
        """Moves the viewport so that the cursor is visible."""
        if col is None:
            col, row = self.get_cursor()

        # if off screen, move screen
        if col < self.viewport_corner:
            self.viewport_corner = col
        elif col > (self.viewport_corner + LCD_WIDTH - 1):
            self.viewport_corner = col - (LCD_WIDTH - 1)

    def clear(self):
        """Clears the display."""
        self.send_command(LCD_CLEARDISPLAY)  # command to clear display
        # clearing the display takes a long time
        time.sleep(CLEAR_DISPLAY_DELAY)
        self._cursor_position = [0, 0]
        self._viewport_corner = 0

    def home(self):
        """Moves the cursor to the home position."""
        self.send_command(LCD_RETURNHOME)  # set cursor position to zero
        time.sleep(CLEAR_DISPLAY_DELAY)
        self._cursor_position = [0, 0]
        self._viewport_corner = 0

    # entry mode set
    def update_entry_mode(self):
        """Update entrymodeset to reflect the displaymode."""
        self.send_command(LCD_ENTRYMODESET | self.displaymode)

    def left_to_right(self):
        """Sets the text to flow from left to right."""
        self.displaymode |= LCD_ENTRYLEFT
        self.update_entry_mode()

    def right_to_left(self):
        """Sets the text to flow from right to left."""
        self.displaymode &= ~LCD_ENTRYLEFT
        self.update_entry_mode()

    def right_justify(self):
        """Right justifies text from the cursor."""
        self.displaymode |= LCD_ENTRYSHIFTINCREMENT
        self.update_entry_mode()

    def left_justify(self):
        """Left justifies text from the cursor."""
        self.displaymode &= ~LCD_ENTRYSHIFTINCREMENT
        self.update_entry_mode()

    # display control
    def update_display_control(self):
        """Update the display control to reflect the displaycontrol."""
        self.send_command(LCD_DISPLAYCONTROL | self.displaycontrol)

    def display_off(self):
        """Turns the display off (quickly)."""
        self.displaycontrol &= ~LCD_DISPLAYON
        self.update_display_control()

    def display_on(self):
        """Turns the display on (quickly)."""
        self.displaycontrol |= LCD_DISPLAYON
        self.update_display_control()

    def cursor_off(self):
        """Turns the underline cursor off."""
        self.displaycontrol &= ~LCD_CURSORON
        self.update_display_control()

    def cursor_on(self):
        """Turns the underline cursor on."""
        self.displaycontrol |= LCD_CURSORON
        self.update_display_control()

    def blink_off(self):
        """Turns off the blinking cursor."""
        self.displaycontrol &= ~LCD_BLINKON
        self.update_display_control()

    def blink_on(self):
        """Turns on the blinking cursor."""
        self.displaycontrol |= LCD_BLINKON
        self.update_display_control()

    # cursor or display shift
    def move_left(self):
        """Scrolls the display without changing the RAM."""
        self.send_command(LCD_CURSORSHIFT | LCD_DISPLAYMOVE | LCD_MOVELEFT)
        self._viewport_corner += 1

    def move_right(self):
        """Scrolls the display without changing the RAM."""
        self.send_command(LCD_CURSORSHIFT | LCD_DISPLAYMOVE | LCD_MOVERIGHT)
        self._viewport_corner -= 1

    # function set
    def update_function_set(self):
        """Updates the function set to reflect the current displayfunction."""
        self.send_command(LCD_FUNCTIONSET | self.displayfunction)

    # cgram address set
    def set_cgram_address(self, address=0):
        """Start using CGRAM at the given address.

        :param address: The address to start at (default: 0)
        :type address: int
        """
        self.send_command(LCD_SETCGRAMADDR | address)

    # ddram address set
    def set_ddram_address(self, address=None):
        """Start using DDRAM at the given address.

        :param address: The address to start at (default: current)
        :type address: int
        """
        if address is None:
            col, row = self.get_cursor()
            address = self.colrow2address(col, row)
        self.send_command(LCD_SETDDRAMADDR | address)

    def set_cursor(self, col, row):
        """Places the cursor at the specified column and row.

        :param col: The column.
        :type col: int
        :param row: The row.
        :type row: int
        """
        if col == 0 and row == 1:
            self.send_command(LCD_NEWLINE)
        else:
            col = max(0, min(col, self.numcols - 1))
            row = max(0, min(row, self.numrows - 1))
            self.set_ddram_address(self.colrow2address(col, row))
        self._cursor_position = [col, row]

    def get_cursor(self):
        """Returns the current column and row of the cursor. Also fixes
        internal value.

        :returns: (int, int) -- A tuple containing the column and row.
        """
        fixed_col = self._cursor_position[0] % LCD_RAM_WIDTH
        fixed_row = self._cursor_position[1] + \
            math.floor(self._cursor_position[0] / LCD_RAM_WIDTH)

        self._cursor_position[0] = fixed_col
        self._cursor_position[1] = fixed_row

        return (fixed_col, fixed_row)

    def colrow2address(self, col, row):
        """Returns address of column and row.

        :param col: The column.
        :param col: int
        :param row: The row.
        :param row: int
        :returns: The address of the column and row.
        """
        return col + ROW_OFFSETS[int(row)]

    # backlight
    def backlight_on(self):
        """Turn on the backlight."""
        self.control_port.backlight_pin.value = 1

    def backlight_off(self):
        """Turn on the backlight."""
        self.control_port.backlight_pin.value = 0

    # send commands/characters
    def send_command(self, command):
        """Send command byte to LCD.

        :param command: The command byte to be sent.
        :type command: int
        """
        self.control_port.register_select_pin.value = 0
        self.send_byte(command)
        time.sleep(SETTLE_DELAY)

    def send_data(self, data):
        """Send data byte to LCD.

        :param data: The data byte to be sent.
        :type data: int
        """
        self.control_port.register_select_pin.value = 1
        self.send_byte(data)
        time.sleep(SETTLE_DELAY)

    def pulse_clock(self):
        """Pulse the LCD clock for reading data."""
        self.control_port.enable_pin.value = 1
        time.sleep(PULSE_DELAY)
        self.control_port.enable_pin.value = 0
        time.sleep(PULSE_DELAY)

    def write(self, text):
        """Writes a string to the LCD screen.

        :param text: The text that will be written.
        :type text: string
        """
        self.set_ddram_address()
        for char in text:
            if '\n' in char:
                self.set_cursor(0, 1)
            else:
                self.send_data(ord(char))
                self._cursor_position[0] += 1  # LCD auto increments

    def write_custom_bitmap(self, char_bank, bitmap=None):
        """Writes the custom bitmap in CGRAM stored at char_bank. If a
        LCDBitmap is given, store it in the CGRAM address char_bank and then
        write it to the screen.

        :param char_bank: The bitmap bank to write the bitmap from
            (max: {max_custom_bitmaps})
        :type char_bank: int
        :param bitmap: The bitmap to store in the CGRAM address and write.
        :type bitmap: :class:`LCDBitmap`
        """.format(max_custom_bitmaps=MAX_CUSTOM_BITMAPS)

        self.char_bank_in_range_or_error(char_bank)
        if bitmap is not None:
            self.store_custom_bitmap(char_bank, bitmap)
        col, row = self.get_cursor()  # start using the correct ddram address
        self.set_cursor(col, row)
        self.send_data(char_bank)
        self._cursor_position[0] += 1  # LCD auto increments

    def store_custom_bitmap(self, char_bank, bitmap):
        """Stores a custom bitmap bitmap at char_bank.

        :param char_bank: The CGRAM address to use.
        :type char_bank: int
        :param bitmap: The bitmap to store.
        :type bitmap: :class:`LCDBitmap`
        """
        self.char_bank_in_range_or_error(char_bank)
        self.set_cgram_address(char_bank*8)
        for line in bitmap:
            self.send_data(line)

    def char_bank_in_range_or_error(self, char_bank):
        """Raises an exception if char_bank is out of bounds. Returns True
        otherwise.

        :param char_bank: The address to check.
        :type char_bank: int
        """
        if char_bank >= MAX_CUSTOM_BITMAPS or \
                char_bank < 0:
            raise Exception(
                "There are only {max} custom characters (You tried to access "
                "{cgramaddr}).".format(
                    max=MAX_CUSTOM_BITMAPS,
                    cgramaddr=char_bank,
                )
            )
        else:
            return True


class LCDBitmap(bytearray):
    """A custom bitmap for the LCD screen."""
    # TODO: More efficiend to store this sideways (LCDchar: 5x8, Bitmap: 8x...)
    def __init__(self, lines=list()):
        super(LCDBitmap, self).__init__(self)
        for line in lines:
            self.append(line)


class PiFaceLCD(HD44780LCD, HD44780LCD4bitModeMixIn):
    """An HD44780 LCD in 4-bit mode.

    Everything on the LCD hangs off one 8-bit port (GPIOB of the MCP23S17):
    the four data lines, enable, RW, RS and the backlight. The generic
    HD44780 code in this module reads the port, changes one bit and writes it
    back for *every* signal change, which is 14 SPI transfers for one
    character. This class keeps a copy ("shadow") of the port instead, so it
    never has to read it, and writes it with one transfer per change: 6
    transfers per character.

    The enable pulse is still done safely: the data lines and RS are put on
    the bus in one transfer, enable goes high in the next and low in a third,
    so the data is stable before, during and after the pulse.

    The transfers for a character (or for a whole :meth:`write`) are also
    sent to the kernel in a single system call, as separate SPI transactions,
    because on a slow Raspberry Pi the Python and system call overhead of each
    transfer costs far more than the transfer itself. Needs a pifacecommon
    with ``write_many``; with an older one it falls back to one call per
    transfer.

    The copy of the port is refreshed (one read) at the start of every public
    call, so code that also changes GPIOB directly (``cad.gpiob.value = ...``,
    ``data_port``, ``control_port``) between LCD calls keeps working. Only a
    change made *during* a :meth:`batched` block is not seen.
    """
    # bits of the port that are not data, RS or enable are kept as they are
    _DATA_MASK = 0x0F
    _ENABLE_MASK = 1 << PH_PIN_ENABLE
    _RS_MASK = 1 << PH_PIN_RS
    _BACKLIGHT_MASK = 1 << PH_PIN_LED_EN
    # most commands/data need 37us after the enable pulse; a little extra
    _SETTLE_US = 40

    def __init__(self, control_port, data_port, init_lcd=True):
        self._port = None  # shadow of GPIOB, read on first use
        self._pending = None  # (value, delay_us) writes held back by batched()
        super(PiFaceLCD, self).__init__(control_port, data_port, init_lcd)

    def resync_port(self):
        """Forget the copy of the port and read it again on next use. This
        now happens at the start of every call anyway; it is kept for code
        that already calls it."""
        self._port = None

    @contextlib.contextmanager
    def batched(self):
        """Send everything written inside the ``with`` block in one go.

        Use it around several LCD calls to update the display with one system
        call, e.g. ``with lcd.batched(): lcd.set_cursor(0, 0); lcd.write(a)``.
        Blocks may be nested; the outermost one sends. Don't use it around
        :meth:`clear` or :meth:`home`, which have to wait for the LCD.
        """
        if self._pending is not None:  # already batching: the outer one sends
            yield
            return
        # Anything else may have changed the port since we last looked (the
        # backlight bit, say, or the data lines via data_port), so read it
        # afresh once per call. Still one read instead of one per signal.
        self._port = None
        self._pending = []
        try:
            yield
        except BaseException:
            self._pending = None
            self._port = None  # what reached the port is no longer known
            raise
        pending, self._pending = self._pending, None
        self._flush(pending)

    def _flush(self, writes):
        if not writes:
            return
        chip = self.control_port.chip
        address = self.control_port.address
        many = getattr(chip, "write_many", None)
        if many is not None:
            many([(value, address) for value, _ in writes],
                 [delay for _, delay in writes])
        else:  # older pifacecommon: one call per transfer
            for value, delay in writes:
                chip.write(value, address)
                if delay:
                    time.sleep(delay / 1000000.0)

    def _port_value(self):
        if self._port is None:
            self._port = self.control_port.value
        return self._port

    def _write_port(self, value, delay_us=0):
        self._port = value
        if self._pending is not None:
            self._pending.append((value, delay_us))
        else:
            self._flush([(value, delay_us)])

    def _send_nibble(self, nibble, rs, delay_us=0):
        """Put a nibble (and RS) on the bus and pulse enable."""
        with self.batched():
            base = self._port_value() & ~(
                self._DATA_MASK | self._ENABLE_MASK | self._RS_MASK)
            value = base | (nibble & self._DATA_MASK)
            if rs:
                value |= self._RS_MASK
            self._write_port(value)  # data and RS settle with enable low
            self._write_port(value | self._ENABLE_MASK)  # enable high
            # enable low: the LCD latches the nibble
            self._write_port(value, delay_us)

    def _send_byte_rs(self, b, rs, delay_us=0):
        with self.batched():
            self._send_nibble((b >> 4) & 0xF, rs)
            self._send_nibble(b & 0xF, rs, delay_us)

    def send_command(self, command):
        self._send_byte_rs(command, 0, self._SETTLE_US)

    def send_data(self, data):
        self._send_byte_rs(data, 1, self._SETTLE_US)

    def send_byte(self, b):
        """Send a byte with RS as it currently is on the port."""
        with self.batched():
            self._send_byte_rs(b, self._port_value() & self._RS_MASK)

    def write(self, text):
        """Writes a string to the LCD screen.

        :param text: The text that will be written.
        :type text: string
        """
        with self.batched():  # all of the text in one system call
            super(PiFaceLCD, self).write(text)

    def pulse_clock(self):
        """Pulse the LCD clock for reading data."""
        with self.batched():
            value = self._port_value() & ~self._ENABLE_MASK
            self._write_port(value | self._ENABLE_MASK)
            self._write_port(value)

    def _pre_init_sequence(self):
        # init sequence from p.46 of datasheet, with RS low.
        time.sleep(0.015)
        self._send_nibble(0x3, 0)
        time.sleep(0.0041)
        self._send_nibble(0x3, 0)
        time.sleep(0.0001)
        self._send_nibble(0x3, 0)
        self._send_nibble(0x2, 0)

    def backlight_on(self):
        """Turn on the backlight."""
        with self.batched():
            self._write_port(self._port_value() | self._BACKLIGHT_MASK)

    def backlight_off(self):
        """Turn off the backlight."""
        with self.batched():
            self._write_port(self._port_value() & ~self._BACKLIGHT_MASK)

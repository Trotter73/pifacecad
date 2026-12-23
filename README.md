pifacecad
=========

PiFace Control and Display Python module.

Contrast is adjusted with screwdriver + screw by IR node.


Documentation
=============

[http://pifacecad.readthedocs.org/](http://pifacecad.readthedocs.org/)

That is the upstream documentation, and it still applies: this fork keeps the
same API. See "Changes from upstream" below for what is new.

Install
=======

This is a fork of [piface/pifacecad](https://github.com/piface/pifacecad) that
works on current Raspberry Pi OS and Python. Enable SPI first:

    $ sudo raspi-config        # Interface Options -> SPI -> Yes

then install straight from GitHub (`git` must be installed). This also installs
the [pifacecommon fork](https://github.com/Trotter73/pifacecommon) it depends on:

    $ sudo pip3 install git+https://github.com/Trotter73/pifacecad

If pip refuses with an "externally-managed-environment" error, use a
virtualenv instead (or, on a Pi that only runs one application, remove
`/usr/lib/python3.*/EXTERNALLY-MANAGED`):

    $ python3 -m venv --system-site-packages ~/piface-venv
    $ ~/piface-venv/bin/pip install git+https://github.com/Trotter73/pifacecad

To update to the latest commits of both libraries:

    $ sudo pip3 install --upgrade --force-reinstall --no-deps \
        git+https://github.com/Trotter73/pifacecommon \
        git+https://github.com/Trotter73/pifacecad

Test it:

    $ python3 -c "import pifacecad; pifacecad.PiFaceCAD().lcd.write('Hello')"

and try the programs in the `examples` directory, such as `examples/sysinfo.py`.
Contrast is adjusted with a screwdriver and the screw by the IR node.

Infra-red remote (optional)
---------------------------

The LCD and buttons do not need this. The steps below were tried on Raspberry
Pi OS Trixie (32-bit) with a PiFace CAD and ordinary NEC remotes. The
instructions for the old `lirc_rpi` module and `/etc/lirc/hardware.conf` (in the
upstream documentation, and the `bin/setup_pifacecad_lirc.sh` script that used
to be here) don't work on current kernels and LIRC, so don't follow those.

The idea is to let the kernel decode the remote and have LIRC read the key
events (the `devinput` driver). That avoids `irrecord`, which struggled with the
timings from this receiver.

**1. Enable the receiver.** On the PiFace CAD it is on GPIO 23. Add this to the
end of `/boot/firmware/config.txt` and reboot:

    dtoverlay=gpio-ir,gpio_pin=23

`sudo ir-keytable` (from `sudo apt install ir-keytable`) should now list a
`gpio_ir_recv` device with `/dev/lirc0`, and note its `Input device`
(`/dev/input/event0` here).

**2. Install the software.**

    $ sudo apt install gcc python3-dev liblirc-dev lirc ir-keytable
    $ sudo pip3 install "pifacecad[ir] @ git+https://github.com/Trotter73/pifacecad"

**3. Find your remote's codes.** Let the kernel decode it and press buttons:

    $ sudo systemctl stop lircd.socket lircd
    $ sudo ir-keytable -p all -t

You should see lines like `lirc protocol(nec): scancode = 0x411`. Ctrl-C to stop.

**4. Give the codes names.** Create `/etc/rc_keymaps/pifacecad.toml`, with one
line per button (use the protocol and scancodes you saw):

    [[protocols]]
    name = "pifacecad"
    protocol = "nec"
    [protocols.scancodes]
    0x411 = "KEY_1"
    0x412 = "KEY_2"
    0x413 = "KEY_3"
    0x414 = "KEY_4"

The names are the Linux key names (`ir-keytable` lists them; see also
`irrecord --list-namespace`). To have it loaded automatically, edit
`/etc/rc_maps.cfg` and change the stock line for `rc-rc6-mce`, which is the
default keymap of the `gpio_ir_recv` driver, so that it uses your file:

    *       rc-rc6-mce               pifacecad.toml

Apply it now without rebooting, and check with the second command:

    $ sudo ir-keytable -c
    $ sudo ir-keytable -a /etc/rc_maps.cfg -s rc0
    $ sudo ir-keytable -t

Pressing a mapped button should print `EV_KEY ... KEY_1`.

**5. Point LIRC at the key events.** In `/etc/lirc/lirc_options.conf` set:

    driver = devinput
    device = /dev/input/event0

using the input device from step 1. The stock `devinput.lircd.conf` in
`/etc/lirc/lircd.conf.d/` supplies the button names; you don't need to record a
remote. Restart in this order (the `lircd` service deletes `/run/lirc/`, and with
it the socket, whenever it stops, so the socket unit has to be started again):

    $ sudo systemctl stop lircd.socket lircd
    $ sudo systemctl start lircd.socket

**6. Test.** `irw` should print a line for each button press:

    $ irw
    0000000080010002 00 KEY_1 devinput-32

Then create `~/.lircrc` mapping a key to a string for your program:

    begin
      button = KEY_1
      prog = myprogram
      config = one
    end

and check the Python bindings (press the button when it waits):

    $ python3 -c "import lirc; lirc.init('myprogram'); print(lirc.nextcode()); lirc.deinit()"
    ['one']

`pifacecad.IREventListener(prog="myprogram")` calls the function you
`register()` for each `config` string, for example:

    import pifacecad
    cad = pifacecad.PiFaceCAD()
    listener = pifacecad.IREventListener(prog="myprogram")
    listener.register("one", lambda event: cad.lcd.write("one"))
    listener.activate()
    input("Press 1 on the remote, then Enter to stop\n")
    listener.deactivate()

Without python-lirc, creating an `IREventListener` raises an `ImportError`
saying what to install; importing `pifacecad` still works.

If `irw` is silent after a reboot, check that `sudo ir-keytable` still shows
`gpio_ir_recv` on `rc0` and the same input device, since those numbers can change.

Changes from upstream
=====================

Nothing has been removed or renamed, so programs written for the upstream
library keep working, including ones that change the backlight or data lines
directly through `cad.gpiob`, `data_port` or `control_port`. Python 2 is no
longer supported.

- **Faster LCD writes.** The library keeps a copy of the port, so writing a
  character is 6 SPI transfers instead of 14, and everything for a character
  (or a whole `write()`) goes to the kernel in one system call using
  `pifacecommon`'s batched SPI. The port is re-read once at the start of each
  public call, so other code touching it between calls is safe. Timings for
  writing a 16-character row, original Pi B, Python 3.13:

  | | wall | CPU |
  |---|---|---|
  | one system call per transfer | 258 ms | 187 ms |
  | batched, SPI at 100 kHz (default) | 64 ms | 35 ms |
  | batched, SPI at 1 MHz | 38 ms | 33 ms |

  On a Pi B the CPU time is mostly the kernel handling each transfer, so a
  faster SPI clock saves wall time but little CPU. A scrolling ticker that
  redraws one row per step (RSS-Ticker at its default scroll delay) went from
  about 75% of a Pi B to about 23%.
- **`lcd.batched()`.** Wrap several LCD calls to send them all in one go:

      with cad.lcd.batched():
          cad.lcd.set_cursor(0, 0)
          cad.lcd.write(top_line)
          cad.lcd.set_cursor(0, 1)
          cad.lcd.write(bottom_line)

  Blocks can be nested (the outermost one sends). If an exception escapes, none
  of it is sent. Don't use it around `clear()` or `home()`, which have to wait
  for the LCD.
- **SPI speed.** `PiFaceCAD(speed_hz=...)`, or set `cad.speed_hz` afterwards.
  The default is 100000. 1000000 works well and is a little quicker; there is
  little reason to go higher for a character display.
- **Optional lirc.** `import pifacecad` no longer needs `lirc` (see above).
- **Packaging.** Built with `pyproject.toml` and setuptools, since `distutils`
  was removed in Python 3.12.
- The fixes in [pifacecommon](https://github.com/Trotter73/pifacecommon)
  (button interrupts on kernel 6.x, Ctrl-C and `deactivate()` no longer hang).

Install from source
===================

    $ git clone https://github.com/Trotter73/pifacecad.git
    $ cd pifacecad
    $ sudo pip3 install .

Run the tests (they use a software model of the LCD and the SPI chip, so no
PiFace is needed; pifacecommon must be installed or on `PYTHONPATH`):

    $ python3 -m unittest discover -s tests

Hello world:

    >>> import pifacecad
    >>> cad = pifacecad.PiFaceCAD()    # create PiFace Control and Display object
    >>> cad.lcd.backlight_on()         # turns the backlight on
    >>> cad.lcd.write("Hello, world!") # writes hello world on to the LCD

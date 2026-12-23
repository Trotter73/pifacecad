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

The LCD and buttons do not need this. For the IR receiver you need the LIRC
library and the [python-lirc fork](https://github.com/Trotter73/python-lirc),
which the `ir` extra installs:

    $ sudo apt install gcc python3-dev liblirc-dev lirc
    $ sudo pip3 install "pifacecad[ir] @ git+https://github.com/Trotter73/pifacecad"

Then [configure the IR receiver](http://pifacecad.readthedocs.org/en/latest/lirc.html).
Without python-lirc, `pifacecad.IREventListener(...)` raises an `ImportError`
saying what to install when you create it; importing `pifacecad` still works.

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

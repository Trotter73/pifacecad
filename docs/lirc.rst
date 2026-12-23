####
LIRC
####

This page contains some information about `Linux Infrared Remote Control
(LIRC) <http://www.lirc.org/>`_ and how to set it up with PiFace CAD and
the Raspberry Pi.

LIRC looks something like this:

.. image:: images/lirc.png
    :width: 813px
    :height: 182px
    :align: center
    :alt: An image of PiFace Digital with a simple circuit connected.


Setting up the Infrared Receiver
================================

These steps were tried on Raspberry Pi OS Trixie (32-bit) with a PiFace CAD and
ordinary NEC remotes. Current kernels and LIRC no longer use the ``lirc_rpi``
module or ``/etc/lirc/hardware.conf``, so the older instructions for those
have been removed. The kernel decodes the remote and LIRC reads the key events
(the ``devinput`` driver), which avoids ``irrecord``.

.. _configuring-lirc:

1. Enable the receiver
----------------------

On the PiFace CAD it is on GPIO 23. Add this to the end of
``/boot/firmware/config.txt`` and reboot::

    dtoverlay=gpio-ir,gpio_pin=23

``sudo ir-keytable`` (from ``sudo apt install ir-keytable``) should now list a
``gpio_ir_recv`` device with ``/dev/lirc0``. Note its ``Input device``
(``/dev/input/event0`` here).

2. Install the software
-----------------------

::

    $ sudo apt install gcc python3-dev liblirc-dev lirc ir-keytable
    $ sudo pip3 install "pifacecad[ir] @ git+https://github.com/Trotter73/pifacecad"

3. Find your remote's codes
---------------------------

Let the kernel decode the remote and press buttons::

    $ sudo systemctl stop lircd.socket lircd
    $ sudo ir-keytable -p all -t

You should see lines like ``lirc protocol(nec): scancode = 0x411``. Press
Ctrl-C to stop.

4. Give the codes names
-----------------------

Create ``/etc/rc_keymaps/pifacecad.toml``, with one line per button (use the
protocol and scancodes you saw)::

    [[protocols]]
    name = "pifacecad"
    protocol = "nec"
    [protocols.scancodes]
    0x411 = "KEY_1"
    0x412 = "KEY_2"
    0x413 = "KEY_3"
    0x414 = "KEY_4"

The names are Linux key names. To have the keymap loaded automatically, edit
``/etc/rc_maps.cfg`` and change the stock line for ``rc-rc6-mce`` (the default
keymap of the ``gpio_ir_recv`` driver) so that it uses your file::

    *       rc-rc6-mce               pifacecad.toml

Apply it without rebooting, and check it::

    $ sudo ir-keytable -c
    $ sudo ir-keytable -a /etc/rc_maps.cfg -s rc0
    $ sudo ir-keytable -t

Pressing a mapped button should print ``EV_KEY ... KEY_1``.

5. Point LIRC at the key events
-------------------------------

In ``/etc/lirc/lirc_options.conf`` set::

    driver = devinput
    device = /dev/input/event0

using the input device from step 1. The stock ``devinput.lircd.conf`` in
``/etc/lirc/lircd.conf.d/`` supplies the button names. Restart in this order
(the ``lircd`` service deletes ``/run/lirc/``, and with it the socket, whenever
it stops, so the socket unit has to be started again)::

    $ sudo systemctl stop lircd.socket lircd
    $ sudo systemctl start lircd.socket

6. Test
-------

``irw`` should print a line for each button press::

    $ irw
    0000000080010002 00 KEY_1 devinput-32

If it is silent after a reboot, check that ``sudo ir-keytable`` still shows
``gpio_ir_recv`` on ``rc0`` and the same input device, since those numbers can
change.

Remotes the kernel cannot decode
--------------------------------

If ``ir-keytable -t`` shows nothing for your remote, you can record it with
``irrecord`` instead (stop ``lircd`` first, and leave the ``driver`` in
``lirc_options.conf`` as ``default``)::

    $ irrecord -f -d /dev/lirc0 myremote

then copy the file it writes to ``/etc/lirc/lircd.conf.d/``. This did not work
for the two NEC remotes tried here, which is why the kernel route is described
first.

~/.lircrc (or /etc/lirc/lircrc)
-------------------------------

The ``~/.lircrc`` file is used to configure what other programs see from LIRC.
See examples in :ref:`ref-irexec` and :ref:`ref-python-lirc`.

See also: http://www.lirc.org/html/configure.html#lircrc_format

.. _ref-irexec:

irexec
======

`irexec <See also: http://www.lirc.org/html/irexec.html>`_ is a program that runs commands mapped to IR signals. It is configured using the ~/.lircrc file.

Simple ~/.lircrc::

    begin
        prog = irexec
        button = KEY_1
        config = echo "You pressed one"
        repeat = 0
    end

Now when you run ``irexec`` and press 1 on the remote control *You pressed one*
will be printed to the console::

    $ irexec
    You pressed one
    You pressed one
    You pressed one

Here is another example that uses ``mpc`` to control `Music Player Daemon
<http://www.musicpd.org/>`_::

    begin
        prog = irexec
        button = KEY_PREVIOUSSONG
        config = mpc prev
        repeat = 0
    end
    begin
        prog = irexec
        button = KEY_NEXTSONG
        config = mpc next
        repeat = 0
    end
    begin
        prog = irexec
        button = KEY_PLAY
        config = mpc play
        repeat = 1
    end

.. _ref-python-lirc:

python-lirc
===========

`python-lirc <https://github.com/Trotter73/python-lirc>`_ is a Python
extension that allows us to access configs in ~/.lircrc when LIRC receives
a signal.

First we need to add more configurations to our ~/.lircrc::

    begin
        prog = irexec
        button = KEY_1
        config = echo "You pressed one"
        repeat = 0
    end

    begin
      prog = myprogram
      button = KEY_1
      config = one
    end

    begin
      prog = myprogram
      button = KEY_1
      config = two
    end

Then we can wait for IR codes in Python::

    $ python3
    >>> import lirc
    >>> sockid = lirc.init("myprogram")
    >>> lirc.nextcode()  # press 1 on remote after this
    ['one']
    >>> lirc.nextcode()  # press 2 on remote after this
    ['two']

PiFace CAD
==========

PiFace Control and Display provides a wrapper around python-lirc. An example of
how to use it can be found in `Examples <example.html#ir-receiver>`_.

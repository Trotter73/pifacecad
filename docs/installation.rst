############
Installation
############

Enable SPI (``sudo raspi-config``, Interface Options, SPI), then install
``pifacecad`` straight from GitHub. This also installs the
`pifacecommon fork <https://github.com/Trotter73/pifacecommon>`_ it depends on::

    $ sudo pip3 install git+https://github.com/Trotter73/pifacecad

If pip refuses with an "externally-managed-environment" error, use a
virtualenv (``python3 -m venv --system-site-packages ~/piface-venv``) and its
``pip`` instead.

Test it, and try the programs in the ``examples`` directory of the repository::

    $ python3 -c "import pifacecad; pifacecad.PiFaceCAD().lcd.write('Hello')"

The infra-red receiver is optional; see :doc:`lirc` to `set it up
<lirc.html#setting-up-the-infrared-receiver>`_.

SysInfo Service
===============

You can run `sysinfo` as a service using::

    $ sudo service pifacecadsysinfo start

You can stop the service with::

    $ sudo service pifacecadsysinfo stop

You can enable the service to run at boot (handy for headless Raspberry Pi's)::

    $ sudo update-rc.d pifacecadsysinfo defaults

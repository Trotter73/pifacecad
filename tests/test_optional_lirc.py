"""`import pifacecad` must work without the lirc module.

    PYTHONPATH=. python3 -m unittest tests.test_optional_lirc
"""
import importlib
import sys
import types
import unittest
from unittest import mock


def fresh_import(lirc_module):
    """Import pifacecad.ir from scratch with `lirc` set to lirc_module
    (None makes `import lirc` raise ImportError)."""
    for name in [m for m in sys.modules
                 if m == "pifacecad" or m.startswith("pifacecad.")]:
        del sys.modules[name]
    with mock.patch.dict(sys.modules, {"lirc": lirc_module}):
        import pifacecad
        import pifacecad.ir
        return pifacecad, importlib.import_module("pifacecad.ir")


class OptionalLirc(unittest.TestCase):
    def test_import_works_without_lirc(self):
        pifacecad, ir = fresh_import(None)
        self.assertIsNone(ir.lirc)
        self.assertTrue(hasattr(pifacecad, "PiFaceCAD"))
        self.assertTrue(hasattr(pifacecad, "IREventListener"))

    def test_ir_listener_explains_what_is_missing(self):
        pifacecad, ir = fresh_import(None)
        with self.assertRaises(ImportError) as ctx:
            pifacecad.IREventListener("prog")
        self.assertIn("python-lirc", str(ctx.exception))

    def test_ir_listener_works_when_lirc_present(self):
        fake = types.ModuleType("lirc")
        pifacecad, ir = fresh_import(fake)
        self.assertIs(ir.lirc, fake)
        listener = pifacecad.IREventListener("prog")
        listener.register("one", lambda e: None)
        self.assertEqual(len(listener.ir_function_maps), 1)


if __name__ == "__main__":
    unittest.main()

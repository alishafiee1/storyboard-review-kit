# -*- coding: utf-8 -*-
"""R2: optional libraries. Missing OpenCV or Pillow/numpy is a clear message, never a crash."""
import importlib, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402,F401
from fx import backend  # noqa: E402


class BackendTests(unittest.TestCase):
    def tearDown(self):
        importlib.reload(backend)

    def test_have_cv2_false_when_import_fails(self):
        with mock.patch.dict(sys.modules, {"cv2": None}):  # «import cv2» now raises ImportError
            importlib.reload(backend)
            self.assertFalse(backend.HAVE_CV2)
            self.assertIsNone(backend.cv2())
            self.assertTrue(backend.status()["pillow_numpy"] or not backend.HAVE_PIL_NP)
        importlib.reload(backend)
        try:
            import cv2  # noqa: F401
            self.assertTrue(backend.HAVE_CV2)  # and with the library present the flag is true
            self.assertIsNotNone(backend.cv2())
        except ImportError:
            self.assertFalse(backend.HAVE_CV2)

    def test_pillow_numpy_flag(self):
        importlib.reload(backend)
        self.assertTrue(backend.HAVE_PIL_NP)
        np, Image = backend.need_pil_np()
        self.assertTrue(hasattr(np, "zeros") and hasattr(Image, "fromarray"))
        with mock.patch.dict(sys.modules, {"PIL": None}):
            importlib.reload(backend)
            self.assertFalse(backend.HAVE_PIL_NP)
            self.assertFalse(backend.HAVE_CV2)  # OpenCV without Pillow+numpy is of no use here
            with self.assertRaises(backend.MissingLibrary) as cm:
                backend.need_pil_np()
            self.assertIn("pip install pillow numpy", str(cm.exception))

    def test_missing_library_message_has_install_hint(self):
        m = backend.missing_message()
        self.assertIn("pip install pillow numpy", m)
        self.assertIn("Pillow", m)
        self.assertTrue(any("؀" <= ch <= "ۿ" for ch in m))  # the Persian half is there too
        o = backend.missing_message("opencv")
        self.assertIn("pip install opencv-python-headless", o)
        self.assertNotIn("Traceback", m + o)

    def test_effects_list_without_any_library(self):
        """A machine without Pillow/numpy/OpenCV can still list and validate every effect (they import the libraries inside their functions)."""
        import subprocess
        code = ("import sys; sys.modules['cv2']=None; sys.modules['PIL']=None; sys.modules['numpy']=None\n"
                "from fx import registry, catalog\nprint(len(registry.load()), len(catalog.build()['effects']))")
        r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r)\n%s" % (K.TOOLS, code)], capture_output=True, text=True, cwd=K.TOOLS)
        self.assertEqual(r.returncode, 0, r.stderr)
        n = int(r.stdout.split()[0])
        self.assertGreaterEqual(n, 14)


if __name__ == "__main__":
    unittest.main()

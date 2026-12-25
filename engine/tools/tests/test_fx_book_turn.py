# -*- coding: utf-8 -*-
"""Card 28: the book_turn transition: registered, its parameters are checked, and a real Three.js render in headless Chrome gives different start / middle / end frames."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
from fx import backend, base, catalog, registry  # noqa: E402


def have_browser():
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:
        return False
    return backend.HAVE_PIL_NP


def pictures(w=192, h=108):
    import numpy as np
    a = np.zeros((h, w, 3), np.uint8)
    a[:, :] = (200, 60, 50)
    a[::12] = (255, 255, 255)
    b = np.zeros((h, w, 3), np.uint8)
    b[:, :] = (40, 90, 210)
    b[:, ::16] = (255, 255, 255)
    return a, b


class RegistrationTests(unittest.TestCase):
    def test_registered_as_transition(self):
        mod = registry.get("book_turn")
        self.assertEqual(base.kind_of(mod), "transition")
        self.assertEqual(mod.META["category"], "transition")
        self.assertEqual(mod.META["title_fa"], "ورق خوردن کتاب")
        self.assertEqual(mod.META["params"]["dir"]["default"], "rtl")
        self.assertIn("book_turn", catalog.by_id())

    def test_params_validated(self):
        meta = registry.get("book_turn").META
        self.assertEqual(base.fill(meta, None)["dir"], "rtl")
        self.assertEqual(base.fill(meta, {"dir": "ltr", "bend": 1.0, "shadow": 0.0})["dir"], "ltr")
        self.assertNotIn("nope", base.fill(meta, {"nope": 1}))
        for name, ok in (("dir", "ltr"), ("bend", 1.0), ("shadow", 0.8)):
            self.assertIsNone(base.check_param(name, meta["params"][name], ok))
        for name, bad in (("dir", "up"), ("bend", 2.0), ("shadow", -1), ("shadow", 0.9)):
            self.assertTrue(base.check_param(name, meta["params"][name], bad), name)

    def test_assets_are_local(self):
        d = os.path.join(K.TOOLS, "fx", "book_turn")
        self.assertGreater(os.path.getsize(os.path.join(d, "three.min.js")), 100000)
        with open(os.path.join(d, "page.html"), encoding="utf-8") as f:
            self.assertNotIn("http", f.read())


@unittest.skipUnless(have_browser(), "playwright / Pillow / numpy not installed")
class RenderTests(unittest.TestCase):
    def test_frames_differ_and_endpoints_exact(self):
        import numpy as np
        mod = registry.get("book_turn")
        a, b = pictures()
        params = base.fill(mod.META, None)
        try:
            frames = [mod.blend(a, b, p, params) for p in (0.0, 0.3, 0.5, 0.7, 1.0)]
        except backend.MissingLibrary as e:
            self.skipTest(str(e))
        self.assertTrue(all(f.shape == a.shape and f.dtype == np.uint8 for f in frames))
        self.assertTrue((frames[0] == a).all() and (frames[-1] == b).all())
        for i in range(len(frames) - 1):
            self.assertGreater(np.abs(frames[i].astype(int) - frames[i + 1].astype(int)).mean(), 1.0, i)
        mid = frames[2].astype(int)
        self.assertGreater(np.abs(mid - a.astype(int)).mean(), 5)
        self.assertGreater(np.abs(mid - b.astype(int)).mean(), 5)

    def test_direction_mirrors(self):
        import numpy as np
        mod = registry.get("book_turn")
        a, b = pictures()
        try:
            r = mod.blend(a, b, 0.5, base.fill(mod.META, {"dir": "rtl"}))
            l = mod.blend(a, b, 0.5, base.fill(mod.META, {"dir": "ltr"}))
        except backend.MissingLibrary as e:
            self.skipTest(str(e))
        self.assertGreater(np.abs(r.astype(int) - l.astype(int)).mean(), 5)


if __name__ == "__main__":
    unittest.main()

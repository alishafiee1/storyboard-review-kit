# -*- coding: utf-8 -*-
"""photo_drop effect: the picture falls, shakes, settles; stays; is deterministic; refuses paths outside the project."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
from fx import backend, catalog, compose, registry, scene as S  # noqa: E402
from fx import eff_photo_drop as PD  # noqa: E402

SIZE = (320, 180)


def params(**kw):
    p = {k: v["default"] for k, v in PD.META["params"].items()}
    p.update(image="images/p.png", x=0.5, y=0.5, width=0.4, rotation=6.0)
    p.update(kw)
    return p


class PhotoDropTests(unittest.TestCase):
    def setUp(self):
        self.ctx = K.project()
        self.root = self.ctx.__enter__()
        from PIL import Image
        os.makedirs(os.path.join(self.root, "images"), exist_ok=True)
        Image.new("RGB", (160, 90), (200, 30, 30)).save(os.path.join(self.root, "images", "p.png"))

    def tearDown(self):
        self.ctx.__exit__(None, None, None)

    def test_in_catalog_and_valid_scene(self):
        cat = catalog.by_id()
        self.assertIn("photo_drop", cat)
        s = S.empty_scene("IMG001")
        s["effects"] = [dict(id="e1", effect="photo_drop", type="live", params={"image": "images/p.png", "rotation": -6.0}, start=1.6, end=None)]
        S.validate(s, cat)

    def test_before_start_empty_then_lands_and_stays(self):
        p = params()
        self.assertEqual(int(PD.layer_rgba(-0.1, p, SIZE)[..., 3].max()), 0)
        mid = PD.layer_rgba(0.1, p, SIZE)
        end = PD.layer_rgba(3.0, p, SIZE)
        self.assertGreater(int(end[..., 3].max()), 200)
        self.assertEqual(end.shape, (SIZE[1], SIZE[0], 4))
        self.assertFalse((mid == end).all())  # moving while it falls
        self.assertTrue((PD.layer_rgba(2.0, p, SIZE) == end).all())  # still after the shake

    def test_falls_from_above_and_bigger(self):
        p = params()
        ys = lambda a: __import__("numpy").nonzero(a[..., 3] > 20)[0]
        early, late = PD.layer_rgba(0.05, p, SIZE), PD.layer_rgba(3.0, p, SIZE)
        self.assertLess(ys(early).mean(), ys(late).mean())
        self.assertGreater(len(ys(early)), 0)

    def test_deterministic_and_input_not_needed(self):
        p = params()
        self.assertTrue((PD.layer_rgba(0.2, p, SIZE) == PD.layer_rgba(0.2, dict(p), SIZE)).all())

    def test_white_border_and_red_frame(self):
        a = PD.layer_rgba(3.0, params(rotation=0.0, border=0.1, shadow=0.0), SIZE)
        self.assertTrue((a[90, 85:93, :3] > 235).all())  # left white border (x 83..96 of 320)
        r = PD.layer_rgba(3.0, params(rotation=0.0, border=0.1, shadow=0.0, red_frame=1.0), SIZE)
        self.assertFalse((a == r).all())

    def test_bad_paths_draw_nothing(self):
        for bad in ("", "../x.png", os.path.abspath(__file__), "images/missing.png"):
            self.assertEqual(int(PD.layer_rgba(3.0, params(image=bad), SIZE)[..., 3].max()), 0, bad)

    def test_compose_overlay_over_picture(self):
        s = S.empty_scene("IMG001")
        s["effects"] = [dict(id="e1", effect="photo_drop", type="live", params={"image": "images/p.png", "width": 0.5}, start=0.0, end=None)]
        base = os.path.join(self.root, "images", "bg.png")
        from PIL import Image
        Image.new("RGB", (320, 180), (10, 20, 30)).save(base)
        r = compose.ShotRenderer(s, "image", base, 2.0, SIZE, 25)
        f0, f1 = r.frame(1.5), r.frame(0.0)
        r.close()
        self.assertEqual(f0.shape, (180, 320, 3))
        self.assertFalse((f0 == f1).all())


if __name__ == "__main__":
    unittest.main()

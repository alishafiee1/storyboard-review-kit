# -*- coding: utf-8 -*-
"""Style flags in review.py status: yellow = style text changed since the picture was built (or no / missing style), red = no picture or image-stale.
Files only in temp folders.   Run:  python -m unittest engine/tools/tests/test_style_flags.py"""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import review  # noqa: E402


def put(root, rel, data, binary=False):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if binary:
        with open(p, "wb") as fh:
            fh.write(data)
    else:
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(data)


def model(ids_styles):
    return {i: dict(scene="SC", open=[], fields={"image-stale": "False", "style": st}) for i, st in ids_styles.items()}


class StyleFlags(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        put(self.root, "styles/zz-test-a.md", "## Prompt\nVERSION ONE\n")
        for i in ("IMG001", "IMG002", "IMG003"):
            put(self.root, "images/scenes/%s_x.png" % i, i.encode(), True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_flags(self, m):
        media = review.scan_media(self.root)
        flags, used = review.style_flags(self.root, m, media)
        review.save_style_used(self.root, used)
        return flags

    def test_first_run_is_clean_then_style_edit_is_yellow(self):
        m = model({"IMG001": "zz-test-a"})
        self.assertEqual(self.run_flags(m), {})
        put(self.root, "styles/zz-test-a.md", "## Prompt\nVERSION TWO\n")
        fl = self.run_flags(m)
        self.assertEqual(fl["IMG001"]["level"], "yellow")

    def test_rebuilt_picture_clears_yellow(self):
        m = model({"IMG001": "zz-test-a"})
        self.run_flags(m)
        put(self.root, "styles/zz-test-a.md", "## Prompt\nVERSION TWO\n")
        self.assertIn("IMG001", self.run_flags(m))
        put(self.root, "images/scenes/IMG001_x.png", b"new picture", True)
        self.assertEqual(self.run_flags(m), {})

    def test_missing_and_no_style_are_yellow(self):
        fl = self.run_flags(model({"IMG001": "nope-zz", "IMG002": ""}))
        self.assertEqual(fl["IMG001"]["level"], "yellow")
        self.assertIn("missing", fl["IMG001"]["why"])
        self.assertEqual(fl["IMG002"]["level"], "yellow")

    def test_red_no_picture_and_stale(self):
        m = model({"IMG001": "zz-test-a", "IMG004": "zz-test-a", "IMG003": "zz-test-a"})
        m["IMG003"]["fields"]["image-stale"] = "True"
        fl = self.run_flags(m)
        self.assertEqual(fl["IMG004"], dict(level="red", why="no picture file"))
        self.assertEqual(fl["IMG003"], dict(level="red", why="image-stale"))
        self.assertNotIn("IMG001", fl)

    def test_non_picture_shots_ignored(self):
        self.assertEqual(self.run_flags({"SC01": dict(scene="SC01", open=[], fields={"scene": "x"})}), {})


if __name__ == "__main__":
    unittest.main()

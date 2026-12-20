# -*- coding: utf-8 -*-
"""Style flags: yellow = the style text changed after the picture was built, red = no picture file or image-stale. Files only in temp folders.
Run:  python -m unittest discover -s engine/tools/tests -p "test_style_flags.py" -f"""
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


class StyleFlags(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        put(self.root, "styles/watercolor.md", "## Prompt\nVERSION ONE\n")
        put(self.root, "images/scenes/IMG001_x.png", b"one", True)
        put(self.root, "images/scenes/IMG003_x.png", b"three", True)
        self.pics = {"IMG001": dict(style="watercolor", stale=False)}

    def tearDown(self):
        self.tmp.cleanup()

    def flags(self, pics=None):
        return review.story_style_flags(self.root, pics or self.pics)

    def test_no_flag_same_style(self):
        self.assertEqual(self.flags(), {})
        self.assertEqual(self.flags(), {})

    def test_yellow_after_style_edit(self):
        self.flags()
        put(self.root, "styles/watercolor.md", "## Prompt\nVERSION TWO\n")
        self.assertEqual(self.flags()["IMG001"]["level"], "yellow")

    def test_rebuilt_picture_clears_yellow(self):
        self.flags()
        put(self.root, "styles/watercolor.md", "## Prompt\nVERSION TWO\n")
        self.assertIn("IMG001", self.flags())
        put(self.root, "images/scenes/IMG001_x.png", b"a new picture", True)
        self.assertEqual(self.flags(), {})

    def test_red_missing_picture(self):
        fl = self.flags({"IMG004": dict(style="watercolor", stale=False)})
        self.assertEqual(fl["IMG004"], dict(level="red", why="no picture file"))

    def test_red_image_stale(self):
        fl = self.flags({"IMG003": dict(style="watercolor", stale=True)})
        self.assertEqual(fl["IMG003"], dict(level="red", why="image-stale"))


if __name__ == "__main__":
    unittest.main()

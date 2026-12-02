# -*- coding: utf-8 -*-
"""loose_images / assign_file in a throw-away project."""
import os, re, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import media  # noqa: E402


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


class Assign(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-assign-")
        self.story = os.path.join(self.tmp, "scenario", "story.txt")
        write(self.story, "=== scene-01 | One | 0:00-0:10 ===\n[IMG001]\n[IMG002]\n".encode())
        write(self.p("images/scenes/b01/IMG001_hook_edfa6fe0.png"))
        write(self.p("images/scenes/b01/hero_shot.png"))
        write(self.p("inbox/x.png"))
        write(self.p("images/archive/old.png"))
        for pt in (mock.patch.object(media, "ROOT", self.tmp), mock.patch.object(media, "book_path", lambda b="story": self.story)):
            pt.start()
            self.addCleanup(pt.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def p(self, r):
        return os.path.join(self.tmp, *r.split("/"))

    def test_placed_version_refused(self):
        r = "images/scenes/b01/IMG001_x_deadbeef.png"
        write(self.p(r))
        with self.assertRaises(ValueError):
            media.assign_file(r, "IMG001")
        self.assertTrue(os.path.isfile(self.p(r)))

    def test_copy_from_other_picture(self):
        r = "images/scenes/b01/IMG001_hook_edfa6fe0.png"
        new, rid, s, d, c = media.assign_file(r, "IMG002")
        self.assertTrue(c)
        self.assertTrue(os.path.exists(self.p(r)))
        self.assertRegex(new, r"^images/scenes/b01/IMG002_[0-9a-f]{8}\.png$")
        self.assertTrue(os.path.exists(self.p(new)))

    def test_same_picture_refused(self):
        with self.assertRaises(ValueError):
            media.assign_file("images/scenes/b01/IMG001_hook_edfa6fe0.png", "IMG001")

    def test_loose_list(self):
        got = {f["path"] for f in media.loose_images()}
        self.assertEqual(got, {"images/scenes/b01/hero_shot.png", "inbox/x.png"})

    def test_assign_moves(self):
        new, rid, s, d, c = media.assign_file("images/scenes/b01/hero_shot.png", "IMG002")
        media.log_assign(s, d)
        self.assertRegex(new, r"^images/scenes/b01/IMG002_[0-9a-f]{8}\.png$")
        self.assertEqual(new.split("_")[1][:8], rid)
        self.assertTrue(os.path.exists(self.p(new)))
        self.assertFalse(os.path.exists(self.p("images/scenes/b01/hero_shot.png")))
        self.assertTrue(os.path.exists(self.p(".kit/assign-log.tsv")))
        self.assertFalse(c)

    def test_refuses(self):
        for bad in ("../x.png", "images/scenes/b01/nope.png", "images/archive/old.png", "scenario/story.txt"):
            with self.assertRaises(ValueError):
                media.assign_file(bad, "IMG002")

    def test_no_overwrite(self):
        a, _, _, _, _ = media.assign_file("inbox/x.png", "IMG002")
        write(self.p("inbox/y.png"), b"y")
        b, _, _, _, _ = media.assign_file("inbox/y.png", "IMG002")
        self.assertNotEqual(a, b)
        self.assertEqual(open(self.p(a), "rb").read(), b"x")


if __name__ == "__main__":
    unittest.main()

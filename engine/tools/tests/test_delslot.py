# -*- coding: utf-8 -*-
"""/api/delslot in a throw-away project."""
import os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import api, history, kitcore, media  # noqa: E402

STORY = "=== scene-01 | One | 0:00-0:10 ===\n[IMG001]\nstatus: ok\n[IMG002]\nnote: n\n[IMG003]\nsay: تست | سلام\n"


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())


class DelSlot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-delslot-")
        self.story = os.path.join(self.tmp, "scenario", "story.txt")
        self.prompts = os.path.join(self.tmp, "scenario", "prompts.txt")
        write(self.story, STORY)
        write(self.prompts, "")
        patches = [mock.patch.object(media, "ROOT", self.tmp), mock.patch.object(media, "book_path", lambda b="story": self.story),
                   mock.patch.object(api, "STORY", self.story), mock.patch.object(kitcore, "PROMPTS", self.prompts), mock.patch.object(kitcore, "ROOT", self.tmp)]
        for name, val in (("ROOT", self.tmp), ("DIR", os.path.join(self.tmp, ".kit", "history")), ("UNDONE", os.path.join(self.tmp, ".kit", "undone"))):
            patches.append(mock.patch.object(history, name, val))
        patches.append(mock.patch.object(history, "book_file", lambda b="story": self.story))
        for pt in patches:
            pt.start()
            self.addCleanup(pt.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def raw(self):
        return open(self.story, "rb").read()

    def test_empty_removed(self):
        api.handle("/api/delslot", {"id": "IMG002"})
        self.assertNotIn(b"[IMG002]", self.raw())
        self.assertNotIn(b"note: n", self.raw())
        self.assertIn(b"[IMG001]\nstatus: ok\n[IMG003]", self.raw())

    def test_undo_restores(self):
        api.handle("/api/delslot", {"id": "IMG002"})
        api.handle("/api/undo", {})
        self.assertEqual(self.raw(), STORY.encode())

    def refused(self, iid):
        before = self.raw()
        with self.assertRaises(ValueError):
            api.handle("/api/delslot", {"id": iid})
        self.assertEqual(self.raw(), before)

    def test_with_line(self):
        self.refused("IMG003")

    def test_with_version(self):
        write(os.path.join(self.tmp, "images", "scenes", "IMG002_x_deadbeef.png"), b"x")
        self.refused("IMG002")

    def test_with_prompt(self):
        write(self.prompts, "=== IMG002 ===\nA red fox\n")
        self.refused("IMG002")


if __name__ == "__main__":
    unittest.main()

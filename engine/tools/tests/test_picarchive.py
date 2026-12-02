# -*- coding: utf-8 -*-
"""/api/picarchive / picrestore in a throw-away project."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import api, history, kitcore, media, picstore  # noqa: E402

STORY = "=== scene-01 | One | 0:00-0:10 ===\n[IMG001]\nstatus: ok\n[IMG002]\nnote: n\nsay: تست | سلام\n[IMG003]\nsay: تست | بای\n"


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())


class PicArchive(unittest.TestCase):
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

    def lst(self):
        return [e["id"] for e in picstore.archived_pictures(open(self.story, encoding="utf-8").read().split("\n"))]

    def test_thumbnail_protected(self):
        st = "=== scene-00 | Thumb | 0:00-0:00 ===\n[IMG000]\n" + STORY
        write(self.story, st)
        with self.assertRaises(ValueError):
            api.handle("/api/picarchive", {"id": "IMG000"})
        with self.assertRaises(ValueError):
            api.handle("/api/image", {"id": "IMG000", "off": True, "status": ""})
        with self.assertRaises(ValueError):
            api.handle("/api/imagebulk", {"ids": ["IMG000"], "action": "off"})
        self.assertEqual(self.raw().decode(), st)
        api.handle("/api/image", {"id": "IMG000", "off": False, "status": ""})

    def test_flow(self):
        img = os.path.join(self.tmp, "images", "scenes", "IMG002_x_deadbeef.png")
        write(img, b"x")
        api.handle("/api/picarchive", {"id": "IMG002"})
        self.assertEqual(self.raw().decode(), STORY.replace("[IMG002]\nnote: n\nsay: تست | سلام\n", ""))
        e = json.load(open(os.path.join(self.tmp, ".kit", "archived-pictures", "IMG002.json"), encoding="utf-8"))
        self.assertEqual(e["lines"], ["[IMG002]", "note: n", "say: تست | سلام"])
        self.assertEqual((e["after"], e["scene"]), ("IMG001", "scene-01"))
        self.assertEqual(self.lst(), ["IMG002"])
        api.handle("/api/undo", {})
        self.assertEqual(self.raw(), STORY.encode())
        self.assertEqual(self.lst(), [])
        api.handle("/api/redo", {})
        self.assertEqual(self.lst(), ["IMG002"])
        api.handle("/api/picrestore", {"id": "IMG002"})
        self.assertEqual(self.raw(), STORY.encode())
        self.assertEqual(self.lst(), [])
        with self.assertRaises(ValueError):
            api.handle("/api/picrestore", {"id": "IMG002"})
        self.assertEqual(open(img, "rb").read(), b"x")

    def test_ids(self):
        api.handle("/api/picarchive", {"ids": ["IMG002", "IMG003"]})
        self.assertEqual(self.raw().decode(), "=== scene-01 | One | 0:00-0:10 ===\n[IMG001]\nstatus: ok\n")
        self.assertEqual(sorted(self.lst()), ["IMG002", "IMG003"])
        api.handle("/api/undo", {})
        self.assertEqual(self.raw(), STORY.encode())

    def test_bad_id_leaves_nothing(self):
        with self.assertRaises(ValueError):
            api.handle("/api/picarchive", {"ids": ["IMG001", "IMG999"]})
        self.assertEqual(self.raw(), STORY.encode())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".kit", "archived-pictures", "IMG001.json")))


if __name__ == "__main__":
    unittest.main()

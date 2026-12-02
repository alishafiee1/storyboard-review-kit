# -*- coding: utf-8 -*-
"""Named text backups in a throw-away project."""
import os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import backups, media  # noqa: E402


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data)


class Backups(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-bk-")
        self.story = os.path.join(self.tmp, "scenario", "story.txt")
        write(self.story, "old\n".encode())
        write(os.path.join(self.tmp, "prompts", "prompts.txt"), b"p\n")
        write(os.path.join(self.tmp, "images", "scenes", "IMG001.png"), b"PNG")
        p = mock.patch.object(media, "ROOT", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_save_list_restore(self):
        bid = backups.save("نسخهٔ اول")
        self.assertEqual(sorted(os.listdir(os.path.join(self.tmp, ".kit", "backups", bid))), ["meta.json", "prompts", "scenario"])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, ".kit", "backups", bid, "images")))
        self.assertEqual([b["id"] for b in backups.list_backups()], [bid])
        write(self.story, "new\n".encode())
        r = backups.restore(bid)
        self.assertEqual(open(self.story, "rb").read(), b"old\n")
        with open(os.path.join(self.tmp, ".kit", "backups", r["before"], "scenario", "story.txt"), "rb") as fh:
            self.assertEqual(fh.read(), b"new\n")
        self.assertIn("پیش از بازگردانی", [b["name"] for b in backups.list_backups()])

    def test_bad_id(self):
        with self.assertRaises(ValueError):
            backups.restore("../x")


class RestoreUndo(unittest.TestCase):
    NAMES = ["scenario/story.txt", "scenario/reference.txt", "prompts/prompts.txt", "prompts/video-prompts.txt"]

    def setUp(self):
        import api, history
        self.api, self.history = api, history
        self.tmp = tempfile.mkdtemp(prefix="srk-bku-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.P = {n: os.path.join(self.tmp, n) for n in self.NAMES}
        self.old = (history.STORY, api.STORY, history.DIR)
        history.STORY = api.STORY = self.P[self.NAMES[0]]
        history.DIR = os.path.join(self.tmp, ".kit", "history")
        p = mock.patch.object(media, "ROOT", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: (setattr(history, "STORY", self.old[0]), setattr(api, "STORY", self.old[1]), setattr(history, "DIR", self.old[2])))

    def put(self, i):
        for n in self.NAMES:
            write(self.P[n], ("%s-%d\n" % (n, i)).encode())

    def raw(self):
        return {n: open(self.P[n], "rb").read() for n in self.NAMES}

    def test_undo_redo_all_four(self):
        self.put(1)
        bk = self.raw()
        bid = backups.save("x")
        self.put(2)
        cur = self.raw()
        self.api.handle("/api/backuprestore", {"id": bid})
        self.assertEqual(self.raw(), bk)
        self.api.handle("/api/undo", {})
        self.assertEqual(self.raw(), cur)
        self.api.handle("/api/redo", {})
        self.assertEqual(self.raw(), bk)

    def test_story_identical(self):
        self.put(1)
        bid = backups.save("x")
        write(self.P["prompts/prompts.txt"], b"changed\n")
        cur = self.raw()
        self.api.handle("/api/backuprestore", {"id": bid})
        self.assertNotEqual(self.raw(), cur)
        self.api.handle("/api/undo", {})
        self.assertEqual(self.raw(), cur)


if __name__ == "__main__":
    unittest.main()

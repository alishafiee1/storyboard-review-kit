# -*- coding: utf-8 -*-
"""Unit tests of tools/inboxapi.py in a throw-away folder."""
import os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import kitcore  # noqa: E402
import api  # noqa: E402
import inboxapi  # noqa: E402


class InboxApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._root = (kitcore.ROOT, inboxapi.ROOT)
        kitcore.ROOT = inboxapi.ROOT = self.tmp
        os.makedirs(os.path.join(self.tmp, "inbox", "sub"))
        for n in ("a.mp3", "b.wav", "v.mp4", "i.png", "sub/c.mp3"):
            self.put(n, b"x")

    def tearDown(self):
        kitcore.ROOT, inboxapi.ROOT = self._root
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, n, data):
        with open(os.path.join(self.tmp, "inbox", n), "wb") as f:
            f.write(data)

    def has(self, *p):
        return os.path.isfile(os.path.join(self.tmp, *p))

    def test_send_refuse_overwrite_undo(self):
        inboxapi.inboxsend({"files": ["a.mp3"], "to": "music"})
        inboxapi.inboxsend({"files": ["b.wav"], "to": "sfx"})
        inboxapi.inboxsend({"files": ["v.mp4"], "to": "videos"})
        self.assertTrue(self.has("audio", "music", "a.mp3") and self.has("audio", "sfx", "b.wav") and self.has("videos", "v.mp4"))
        self.assertFalse(self.has("inbox", "a.mp3"))
        with self.assertRaises(ValueError):
            inboxapi.inboxsend({"files": ["i.png"], "to": "music"})
        with self.assertRaises(ValueError):
            inboxapi.inboxsend({"files": ["../x"], "to": "music"})
        self.put("a.mp3", b"y")
        inboxapi.inboxsend({"files": ["a.mp3"], "to": "music"})
        self.assertTrue(self.has("audio", "music", "a_2.mp3") and self.has("audio", "music", "a.mp3"))
        self.assertEqual(len(inboxapi._log()), 4)
        r = inboxapi.inboxundo({})
        self.assertEqual(r["restored"], 1)
        self.assertTrue(self.has("inbox", "a.mp3") and not self.has("audio", "music", "a_2.mp3"))
        self.assertEqual(len(inboxapi._log()), 3)

    def test_undo_skips_taken_name(self):
        inboxapi.inboxsend({"files": ["a.mp3"], "to": "music"})
        self.put("a.mp3", b"z")
        r = inboxapi.inboxundo({})
        self.assertEqual((r["restored"], r["skipped"]), (0, ["a.mp3"]))
        self.assertEqual(inboxapi._log(), [])


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import api, history
from kitcore import Conflict


class Redo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.old = (history.STORY, history.REFS_FILE, history.DIR, history.DIR_REFS, api.STORY)
        self.files = {"story": os.path.join(t, "story.txt"), "refs": os.path.join(t, "reference.txt")}
        history.STORY = api.STORY = self.files["story"]
        history.REFS_FILE = self.files["refs"]
        history.DIR, history.DIR_REFS = os.path.join(t, ".kit", "history"), os.path.join(t, ".kit", "history-refs")

    def tearDown(self):
        history.STORY, history.REFS_FILE, history.DIR, history.DIR_REFS, api.STORY = self.old
        self.tmp.cleanup()

    def put(self, book, data):
        open(self.files[book], "wb").write(data)

    def raw(self, book):
        return open(self.files[book], "rb").read()

    def edit(self, book, new):
        before = history.read_bytes(book)
        self.put(book, new)
        history.record("addimage", before, book=book)

    def cycle(self, book):
        a, b = b"one\n", b"one\ntwo\n"
        self.put(book, a)
        self.edit(book, b)
        history.undo(book=book)
        self.assertEqual(self.raw(book), a)
        self.assertEqual(len(history.redo_entries(book)), 1)
        history.redo(book=book)
        self.assertEqual(self.raw(book), b)
        history.undo(book=book)
        self.assertEqual(self.raw(book), a)
        history.redo(book=book)
        # new edit after undo clears redo
        history.undo(book=book)
        self.edit(book, b"other\n")
        self.assertEqual(history.redo_entries(book), [])
        with self.assertRaises(ValueError):
            history.redo(book=book)
        # conflict + force
        history.undo(book=book)
        self.put(book, b"changed\n")
        with self.assertRaises(Conflict):
            history.redo(book=book)
        history.redo(force=True, book=book)
        self.assertEqual(self.raw(book), b"other\n")

    def test_story(self):
        self.cycle("story")

    def test_refs(self):
        self.cycle("refs")


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import api, history


class LineUndo(unittest.TestCase):
    def test_line_edit_undo_byte_for_byte(self):
        self.assertIn("/api/line", api.STRUCTURAL)
        with tempfile.TemporaryDirectory() as t:
            old = (history.STORY, history.DIR, api.STORY)
            story = os.path.join(t, "story.txt")
            history.STORY = api.STORY = story
            history.DIR = os.path.join(t, ".kit", "history")
            try:
                a = b"one\n"
                open(story, "wb").write(a)
                before = history.read_bytes()
                open(story, "wb").write(b"two\n")
                self.assertTrue(history.record("line", before))
                self.assertEqual(history.record("line", b"two\n"), None)  # no change: nothing recorded
                history.undo()
                self.assertEqual(open(story, "rb").read(), a)
            finally:
                history.STORY, history.DIR, api.STORY = old


if __name__ == "__main__":
    unittest.main()

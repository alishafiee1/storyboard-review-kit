# -*- coding: utf-8 -*-
"""Card 056: sound start times stay in the existing sfx «at» field, and the dialog data includes the shot length."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import fxapi  # noqa: E402
from fx import scene as S  # noqa: E402


class SoundTiming(unittest.TestCase):
    def test_old_rows_are_read_and_timing_is_saved(self):
        with K.project() as root:
            before = fxapi.sound_get({"shot": "IMG002"})
            self.assertIn("dur", before)
            self.assertGreater(before["dur"], 0)
            self.assertIsInstance(before["urls"], dict)
            saved = fxapi.sound_save({"shot": "IMG002", "sfx": [
                {"file": "book_01", "at": 1.0, "gain_db": 0},
                {"file": "click_2", "at": 3.2, "gain_db": -4},
            ]})
            self.assertEqual([r["at"] for r in saved["sfx"]], [1.0, 3.2])
            self.assertEqual([r["gain_db"] for r in saved["sfx"]], [0, -4])
            again = fxapi.sound_get({"shot": "IMG002"})
            self.assertEqual([r["at"] for r in again["sfx"]], [1.0, 3.2])
            path = S.scene_path(root, "IMG002") if hasattr(S, "scene_path") else None
            if path and os.path.isfile(path):
                data = json.load(open(path, encoding="utf-8"))
                self.assertEqual(data["sfx"][1]["at"], 3.2)

    def test_negative_start_is_refused(self):
        with K.project():
            fxapi.sound_save({"shot": "IMG001", "sfx": [{"file": "click_2", "at": 0.4}]})
            with self.assertRaises(Exception):
                fxapi.sound_save({"shot": "IMG001", "sfx": [{"file": "click_2", "at": -1}]})
            again = fxapi.sound_get({"shot": "IMG001"})
            self.assertEqual(again["sfx"][0]["at"], 0.4)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Card 059: picture length, dialogue delay and the extra sound fields are saved and read back; old scenes stay readable."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import fxapi  # noqa: E402
import premiere_export  # noqa: E402
from fx import catalog, scene as S  # noqa: E402


class SoundDialogV2(unittest.TestCase):
    def test_old_scene_still_loads(self):
        cat = catalog.by_id()
        s = S.empty_scene("IMG001")
        s["sfx"] = [{"file": "click_2", "at": 0.4, "gain_db": 0}]
        S.validate(s, cat)
        out = S.canonical(s)
        self.assertNotIn("shot_dur", out)
        self.assertEqual(out["sfx"][0]["at"], 0.4)

    def test_new_fields_survive_save(self):
        with K.project() as root:
            saved = fxapi.sound_save({
                "shot": "IMG002",
                "sfx": [{"file": "click_2", "at": 0.5, "gain_db": -3, "fade_in": 0.2, "fade_out": 0.4, "lane": 2}],
                "shot_dur": 7.5,
                "dur_from": "fa",
                "voice_timing": {"fa": {"at": 0.3, "gain_db": -2, "fade_in": 0.1, "fade_out": 0.2}},
            })
            self.assertEqual(saved["shot_dur"], 7.5)
            self.assertEqual(saved["dur_from"], "fa")
            self.assertEqual(saved["sfx"][0]["lane"], 2)
            self.assertEqual(saved["voice_timing"]["fa"]["at"], 0.3)
            self.assertIn("voices", saved)
            path = os.path.join(root, "scenario", "fx", "IMG002.scene.json")
            data = json.load(open(path, encoding="utf-8"))
            self.assertEqual(data["shot_dur"], 7.5)
            self.assertEqual(data["sfx"][0]["fade_out"], 0.4)

    def test_manual_length_is_used_by_timeline(self):
        with K.project():
            before = next(e["dur"] for e in premiere_export.timeline("fa") if e["id"] == "IMG002")
            fxapi.sound_save({"shot": "IMG002", "sfx": [], "shot_dur": 1.1})
            after = next(e["dur"] for e in premiere_export.timeline("fa") if e["id"] == "IMG002")
            self.assertAlmostEqual(after, 1.1)
            self.assertNotAlmostEqual(before, 1.1)
            fxapi.sound_save({"shot": "IMG002", "shot_dur": None, "dur_from": None})
            back = next(e["dur"] for e in premiere_export.timeline("fa") if e["id"] == "IMG002")
            self.assertAlmostEqual(back, before)

    def test_dialogue_delay_moves_the_voice(self):
        with K.project() as root:
            os.makedirs(os.path.join(root, "audio", "fa"), exist_ok=True)
            fxapi.sound_save({"shot": "IMG001", "voice_timing": {"fa": {"at": 0.8}}})
            row = next(e for e in premiere_export.timeline("fa") if e["id"] == "IMG001")
            got = fxapi.sound_get({"shot": "IMG001"})
            self.assertEqual(got["voice_timing"]["fa"]["at"], 0.8)
            self.assertTrue(row["dur"] > 0)

    def test_bad_length_is_refused(self):
        with K.project():
            with self.assertRaises(Exception):
                fxapi.sound_save({"shot": "IMG001", "shot_dur": 0.01})

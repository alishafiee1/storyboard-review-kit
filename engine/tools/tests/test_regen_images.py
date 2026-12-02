# -*- coding: utf-8 -*-
import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import jobs


class RegenImages(unittest.TestCase):
    def stale(self, scene="", image="", book="story"):
        return {"IMG001": [dict(id="a", scene="scene-01", stale=["fa", "en"])], "IMG002": [dict(id="b", scene="scene-01", stale=["fa"])]}.get(image, [])

    def test_count_only_starts_nothing(self):
        before = dict(jobs.JOB)
        with mock.patch.object(jobs, "story_stale", self.stale), mock.patch.object(jobs.threading, "Thread") as th:
            r = jobs.api_regen({"images": ["IMG001", "IMG002", "IMG001"], "count_only": True})
        self.assertEqual(r, {"lines": 3})
        th.assert_not_called()
        self.assertEqual(jobs.JOB["state"], before["state"])

    def test_bad_image_and_union(self):
        with self.assertRaises(ValueError):
            jobs.api_regen({"images": ["nope"], "count_only": True})
        with mock.patch.object(jobs, "story_stale", self.stale):
            self.assertEqual([i["id"] for i in jobs.images_stale("", "", ["IMG001", "IMG002", "IMG001"], "story")], ["a", "b"])

    def test_estimate_covers_the_ticked_pictures(self):
        """cycle 026: the selection bar's confirm shows the same estimate as the line dialog, for all ticked pictures."""
        import tts
        lines = {"fa": [dict(id="a", spoken="سلام", model="m", voice="v", tone=""), dict(id="b", spoken="خوبی", model="m", voice="v", tone="")],
                 "en": [dict(id="a", spoken="hi", model="m", voice="v", tone="")]}
        with mock.patch.object(jobs, "story_stale", self.stale), mock.patch("story.spoken_lines", lambda lg, book="story": lines.get(lg, [])), \
                mock.patch.object(tts, "voice_problem", lambda m, v: None), mock.patch.object(tts.voices, "load_config", lambda: {"models": {"m": {"price": 10}}}):
            r = tts.estimate({"images": ["IMG001", "IMG002"]})
        self.assertEqual(r["lines"], 3)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Card 18: play one shot with sound (render.shot_play_plan / render_shot_play). Needs real ffmpeg + ffprobe (tiny pictures)."""
import json, os, shutil, subprocess, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import render as R  # noqa: E402
from fx import catalog, project, scene as S  # noqa: E402

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")


@unittest.skipUnless(FFMPEG and FFPROBE, "needs ffmpeg and ffprobe")
class ShotPlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = K.project()
        cls.root = cls.ctx.__enter__()
        os.makedirs(os.path.join(cls.root, "audio", "music"), exist_ok=True)
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=4", os.path.join(cls.root, "audio", "music", "main.mp3")], check=True)
        os.makedirs(os.path.join(cls.root, "scenario"), exist_ok=True)
        json.dump(dict(music=dict(main="main")), open(os.path.join(cls.root, "scenario", "audio.json"), "w", encoding="utf-8"))
        S.save(cls.root, dict(S.empty_scene("IMG002"), transition_in=dict(effect="dissolve", dur=0.8)), catalog.by_id())
        cls.tl = R.tag_scenes(project.timeline("fa", cls.root))

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def test_range_starts_at_cut(self):
        e = next(x for x in self.tl if x["id"] == "IMG002")
        a, b, _ = R.shot_play_plan(self.tl, "IMG002", self.root)
        self.assertAlmostEqual(a, e["start"] - 0.4, places=3)
        self.assertAlmostEqual(b, e["start"] + e["dur"], places=3)

    def test_music_offset(self):
        a, _b, off = R.shot_play_plan(self.tl, "IMG002", self.root)
        self.assertEqual(off, a)
        self.assertGreater(off, 0.0)

    def test_has_audio_stream(self):
        r = R.render_shot_play("IMG002", root=self.root)
        out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", r["path"]], capture_output=True, text=True).stdout
        self.assertIn("audio", out)

    def test_cache_hit(self):
        first = R.render_shot_play("IMG002", root=self.root)
        m = os.path.getmtime(first["path"])
        second = R.render_shot_play("IMG002", root=self.root)
        self.assertTrue(second["cached"])
        self.assertEqual(os.path.getmtime(second["path"]), m)

    def test_scene_change_not_served_stale(self):
        first = R.render_shot_play("IMG002", root=self.root)
        self.assertTrue(R.render_shot_play("IMG002", root=self.root, peek=True)["cached"])
        S.save(self.root, dict(S.empty_scene("IMG002"), transition_in=dict(effect="dissolve", dur=0.6)), catalog.by_id())
        try:
            now = R.render_shot_play("IMG002", root=self.root, peek=True)
            self.assertNotEqual(now["key"], first["key"])
            self.assertFalse(now["cached"])
        finally:
            S.save(self.root, dict(S.empty_scene("IMG002"), transition_in=dict(effect="dissolve", dur=0.8)), catalog.by_id())


if __name__ == "__main__":
    unittest.main()

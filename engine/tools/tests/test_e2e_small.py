# -*- coding: utf-8 -*-
"""Card 27: end-to-end check on a tiny 3-shot temp project (no network): render with sound, play one shot, Premiere export + check, fa-only subtitles."""
import json, os, shutil, subprocess, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import render as R  # noqa: E402
import premiere_check as PC  # noqa: E402
import subtitles as SUB  # noqa: E402
from fx import catalog, export as FE, scene as S  # noqa: E402

FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
CAT = catalog.by_id()


def scene_of(shot, effects=(), tin=None):
    s = S.empty_scene(shot)
    s["effects"] = [dict(id="e%d" % (i + 1), effect=e, type=CAT[e]["type"], params={}, start=0.0, end=None) for i, e in enumerate(effects)]
    if tin:
        s["transition_in"] = tin
    return s


def streams(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return r.split()


@unittest.skipUnless(FFMPEG and FFPROBE, "needs ffmpeg and ffprobe")
class E2ESmall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = K.project()
        cls.root = cls.ctx.__enter__()
        os.makedirs(os.path.join(cls.root, "audio", "music"), exist_ok=True)
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=4", os.path.join(cls.root, "audio", "music", "main.mp3")], check=True)
        json.dump(dict(music=dict(main="main")), open(os.path.join(cls.root, "scenario", "audio.json"), "w", encoding="utf-8"))
        S.save(cls.root, scene_of("IMG001", ("kenburns",)), CAT)
        S.save(cls.root, scene_of("IMG002", ("title",), dict(effect="dissolve", dur=0.6)), CAT)
        S.save(cls.root, scene_of("IMG003", ("checklist",)), CAT)

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def test_e2e_render_and_shot_play(self):
        r = R.render(preview=True, audio=True, root=self.root, log=lambda *_: None)
        self.assertTrue(os.path.getsize(r["out"]) > 0)
        st = streams(r["out"])
        self.assertIn("video", st)
        self.assertIn("audio", st)
        p = R.render_shot_play("IMG002", root=self.root)
        self.assertTrue(p["path"].endswith(".mp4"))
        st = streams(p["path"])
        self.assertIn("video", st)
        self.assertIn("audio", st)

    def test_e2e_premiere_export_and_check(self):
        out = os.path.join(self.root, "premiere", "e2e_fx.xml")
        path, _warns, _rep = FE.build("fa", False, 25, out, "prores", FE.SIZE, self.root)
        self.assertTrue(os.path.isfile(path))
        c = PC.check(path)
        self.assertEqual(c["missing"], [])
        self.assertEqual(PC.structure(path, strict=True), [])

    def test_e2e_subtitles_fa_only(self):
        d = os.path.join(self.root, "subtitles")
        with mock.patch.object(SUB, "OUT", d):
            SUB.build("fa")
        fa = os.path.join(d, "fa.srt")
        self.assertTrue(os.path.isfile(fa) and os.path.getsize(fa) > 0)
        self.assertFalse(os.path.exists(os.path.join(d, "en.srt")))


if __name__ == "__main__":
    unittest.main()

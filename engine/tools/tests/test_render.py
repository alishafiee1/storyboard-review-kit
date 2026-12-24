# -*- coding: utf-8 -*-
"""The full render without Premiere: audioplan.py (config, «صدا:» map, music sections, ffmpeg graph, Premiere tracks) and render.py (cache, partial render, mix).
The sound parts are pure; the end-to-end class needs real ffmpeg (tiny 96x54 pictures)."""
import json, os, re, shutil, subprocess, sys, unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import audioplan as A  # noqa: E402
import premiere_check as PC  # noqa: E402
import premiere_export as PE  # noqa: E402
import render as R  # noqa: E402
from fx import catalog, scene as S  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
CAT = catalog.by_id()
CFG = dict(sfx={"بیپ": dict(file="alert_beep"), "بلیپ": dict(file="ui_blip", per_callout=True), "ووش سرعت": "whoosh_speed", "ووش": "whoosh_soft",
                "باد": dict(file="wind", loop=True)}, ignore=["موسیقی", "بدون افکت"])


def cfg(**over):
    c = json.loads(json.dumps(A.DEFAULTS))
    c.update(json.loads(json.dumps(CFG)))
    c["music"]["main"] = "main"
    c.update(over)
    return c


class Text(unittest.TestCase):
    def test_norm_and_parts(self):
        self.assertEqual(A.norm("ضربهٔ بم"), A.norm("ضربة بم".replace("ة", "ه")))
        self.assertEqual(A.norm("تیک‌تیک"), "تیکتیک")
        self.assertEqual(A.sound_parts("حرکت: زوم؛ صدا: بیپ کوتاه، بلیپ سبک (اختیاری)؛ گذار: دیزالو."), ["بیپ کوتاه", "بلیپ سبک"])
        self.assertEqual(A.sound_parts("صدا: الف؛ کارت (ثانیهٔ ۵)؛ صدا: ب"), ["الف", "ب"])
        self.assertEqual(A.sound_parts("بدون صدا"), [])

    def test_callouts_persian_digits(self):
        self.assertEqual(A.callout_seconds("کارت ۱ (بالا، ثانیهٔ ۲)؛ کارت ۲ (از ثانیهٔ ۵)؛ کارت ۳ (ثانیهٔ ۲)"), [2.0, 5.0])

    def test_longest_keyword_wins_and_ignore(self):
        c = cfg()
        hits, ok = A.match_fragment("ووش سرعت", c)
        self.assertEqual([h["file"] for h in hits], ["whoosh_speed"])
        hits, ok = A.match_fragment("ووش نرم", c)
        self.assertEqual([h["file"] for h in hits], ["whoosh_soft"])
        self.assertEqual(A.match_fragment("فقط موسیقی", c), ([], True))  # music only: nothing to place, nothing to report
        self.assertEqual(A.match_fragment("قلم روی کاغذ", c), ([], False))  # unknown: reported

    def test_transition_from_text(self):
        t = A.text_transition
        self.assertEqual(t("صدا: x؛ گذار: دیزالو."), ("dissolve", 0.6))
        self.assertEqual(t("گذار: دیزالو (۱ ثانیه) به زیر آب"), ("dissolve", 1.0))
        self.assertEqual(t("گذار: دیزالو آهسته به IMG030"), ("dissolve", 1.0))
        self.assertEqual(t("گذار: برش تند به سفید (dip_to_white)"), ("dip_to_white", 0.5))
        self.assertIsNone(t("گذار: برش مستقیم"))
        self.assertIsNone(t("بدون گذار"))


class Plan(unittest.TestCase):
    def setUp(self):
        self.ctx = K.project()
        self.root = self.ctx.__enter__()
        for d, names in (("sfx", ("alert_beep", "ui_blip", "whoosh_speed", "whoosh_soft", "wind")), ("music", ("main", "alt", "alt2"))):
            os.makedirs(os.path.join(self.root, "audio", d), exist_ok=True)
            for n in names:
                with open(os.path.join(self.root, "audio", d, n + ".mp3"), "wb") as f:
                    f.write(b"x")
        self.shots = [dict(id="IMG001", start=0.0, dur=10.0, fx="کارت (ثانیهٔ ۲)؛ کارت (ثانیهٔ ۵)؛ صدا: بلیپ، بیپ؛ گذار: دیزالو.", voices=[dict(path="v1.mp3", start=1.0, dur=3.0, speaker="s")],
                           scene=dict(id="scene-01", title="a", fx="")),
                      dict(id="IMG002", start=10.0, dur=5.0, fx="صدا: باد و ووش سرعت، قلم روی کاغذ", voices=[], scene=dict(id="scene-02", title="b", fx="")),
                      dict(id="IMG003", start=15.0, dur=5.0, fx="", voices=[], scene=dict(id="scene-03", title="c", fx=""))]

    def tearDown(self):
        self.ctx.__exit__(None, None, None)

    def test_events_unmapped_and_missing(self):
        c = cfg()
        c["sfx"]["هیچ"] = "no_such_file"
        p = A.plan(self.shots, c, self.root, {"IMG001": ("dissolve", 0.6)})
        files = [(e["file"], round(e["start"], 2)) for e in p["sfx"]]
        self.assertIn(("ui_blip", 2.0), files)  # one blip at every callout second
        self.assertIn(("ui_blip", 5.0), files)
        self.assertIn(("alert_beep", 0.0), files)
        self.assertIn(("whoosh_soft", 9.55), files)  # the dissolve whoosh, centred on the cut (offset -0.15)
        self.assertEqual(p["unmapped"], [("IMG002", "قلم روی کاغذ")])
        wind = [e for e in p["sfx"] if e["file"] == "wind"][0]
        self.assertTrue(wind["loop"])
        self.assertEqual((wind["start"], wind["dur"]), (10.0, 5.0))  # a loop lasts for the shot
        self.assertEqual(p["total"], 20.0)
        c["sfx"]["بلیپ"]["file"] = "gone"
        self.assertEqual(A.plan(self.shots, c, self.root)["missing"], ["gone"])  # reported, no crash

    def _sfx_scene(self, shot, rows):
        sc = S.empty_scene(shot)
        if rows is not None:
            sc["sfx"] = rows
        S.save(self.root, sc, CAT)

    def test_shot_sfx_list_replaces_text(self):
        self._sfx_scene("IMG002", [{"file": "alert_beep", "at": 2.5, "gain_db": -4}])
        p = A.plan(self.shots, cfg(), self.root)
        e2 = [(e["file"], e["start"], e["gain_db"]) for e in p["sfx"] if e["shot"] == "IMG002"]
        self.assertEqual(e2, [("alert_beep", 12.5, cfg()["sfx_db"] - 4)])  # shot start 10 + at 2.5; the «صدا:» text of IMG002 is ignored
        self.assertEqual(p["unmapped"], [])
        self.assertIn(("ui_blip", 2.0), [(e["file"], round(e["start"], 2)) for e in p["sfx"]])  # IMG001 has no list: the old way
        self.assertEqual(p["sfx"], [e for e in A.plan(self.shots, cfg(), self.root)["sfx"]])

    def test_shot_sfx_empty_list_and_missing_file(self):
        self._sfx_scene("IMG002", [])
        self.assertEqual([e for e in A.plan(self.shots, cfg(), self.root)["sfx"] if e["shot"] == "IMG002"], [])
        self._sfx_scene("IMG002", [{"file": "gone", "at": 1}])
        self.assertEqual(A.plan(self.shots, cfg(), self.root)["missing"], ["gone"])

    def test_shot_sfx_invalid_row_rejected(self):
        base = S.empty_scene("IMG002")
        for row, field in (({"file": "", "at": 1}, "sfx[0].file"), ({"file": "a", "at": -1}, "sfx[0].at"), ({"file": "a", "at": 1, "bogus": 1}, "sfx[0].bogus")):
            with self.assertRaises(S.SceneError) as cm:
                S.validate(dict(base, sfx=[row]), CAT)
            self.assertEqual(cm.exception.field, field)
        S.validate(base, CAT)  # no sfx key: still valid

    def test_shot_sfx_premiere_tracks_same_times(self):
        self._sfx_scene("IMG002", [{"file": "alert_beep", "at": 2.5}])
        p = A.plan(self.shots, cfg(), self.root)
        tr = A.premiere_tracks(p, {e["path"]: 1.0 for e in p["sfx"]})
        starts = [round(c[1], 2) for n, clips in tr if n.startswith("sfx") for c in clips if os.path.basename(c[0]) == "alert_beep.mp3" and c[1] >= 10]
        self.assertEqual(starts, [12.5])

    def test_music_sections(self):
        c = cfg()
        c["music"].update(main="main", sections=[dict(track="alt", from_scene="scene-02", to_scene="scene-03"), dict(track="alt2", from_shot="IMG003")], gain_db={"alt2": 5})
        p = A.plan(self.shots, c, self.root)
        self.assertEqual([(os.path.basename(m["path"]), m["start"], m["end"], m["gain_db"]) for m in p["music"]],
                         [("main.mp3", 0.0, 10.0, 0.0), ("alt.mp3", 10.0, 15.0, 0.0), ("alt2.mp3", 15.0, 20.0, 5.0)])
        self.assertEqual(p["music"][0]["offset"], 0.0)

    def test_graph_and_premiere_tracks(self):
        c = cfg()
        p = A.plan(self.shots, c, self.root, {"IMG001": ("dissolve", 0.6)})
        inputs, graph, label = A.mix_graph(p, c, {})
        self.assertEqual(label, "[aout]")
        for word in ("sidechaincompress", "adelay=", "amix=", "afade=", "aloop="):
            self.assertIn(word, graph)
        self.assertEqual(len(inputs), len(p["voices"]) + len(p["music"]) + len(p["sfx"]))
        durs = {e["path"]: 1.0 for e in p["sfx"]}
        durs.update({m["path"]: 100.0 for m in p["music"]})
        tracks = A.premiere_tracks(p, durs)
        self.assertEqual(tracks[0][0], "music")
        for name, clips in tracks:  # no two clips of one track overlap
            for a, b in zip(clips, clips[1:]):
                self.assertLessEqual(a[1] + a[2], b[1] + 1e-6, name)

    def test_no_voice_no_music_graph_is_valid(self):
        c = cfg()
        c["music"]["main"] = None
        p = A.plan([dict(self.shots[2])], c, self.root)
        _, graph, _ = A.mix_graph(p, c, {})
        self.assertIn("anullsrc", graph)
        self.assertIn("anullsink", graph)


class Config(unittest.TestCase):
    def test_default_and_broken_config(self):
        with K.project() as root:
            c, present = A.load_config(root)
            self.assertFalse(present)
            self.assertEqual(c["music"]["main"], "main_jellyfish-in-space.mp3")
            os.makedirs(os.path.join(root, "scenario"), exist_ok=True)
            path = os.path.join(root, "scenario", "audio.json")
            open(path, "w", encoding="utf-8").write('{"music": {"duck_db": 6}, "sfx": {"باد": "wind"}}')
            c, present = A.load_config(root)
            self.assertTrue(present)
            self.assertEqual((c["music"]["duck_db"], c["music"]["fade_in"], c["sfx"]), (6, 2.0, {"باد": "wind"}))  # merged over the defaults
            open(path, "w", encoding="utf-8").write("{broken")
            with self.assertRaises(ValueError):
                A.load_config(root)


@unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
class Duck(unittest.TestCase):
    def test_music_gets_quieter_under_the_voice(self):
        import tempfile
        d = tempfile.mkdtemp(prefix="srk-duck-")
        try:
            def tone(name, hz, secs, vol):
                subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=%d:duration=%d" % (hz, secs), "-af", "volume=%s" % vol, os.path.join(d, name)], check=True)
            tone("music.wav", 220, 12, "1.6")
            tone("voice.wav", 1000, 3, "2.8")  # realistic levels: the ducking depth depends on how loud the voice is
            c = cfg()
            c["music"].update(main="music.wav")
            p = dict(total=12.0, voices=[dict(path=os.path.join(d, "voice.wav"), start=5.0, dur=3.0, gain_db=0.0)], sfx=[],
                     music=[dict(path=os.path.join(d, "music.wav"), start=0.0, end=12.0, offset=0.0, gain_db=0.0, track="music.wav")])
            inputs, graph, label = A.mix_graph(p, c, {})
            out = os.path.join(d, "mix.wav")
            cmd = [FFMPEG, "-y", "-loglevel", "error"]
            for i in inputs:
                cmd += ["-i", i]
            open(os.path.join(d, "g.txt"), "w").write(graph)
            subprocess.run(cmd + ["-/filter_complex", os.path.join(d, "g.txt"), "-map", label, out], check=True)

            def level(a, b, hz):  # loudness of one tone inside a time window (bandpass around hz)
                r = subprocess.run([FFMPEG, "-hide_banner", "-ss", str(a), "-t", str(b - a), "-i", out, "-af", "bandpass=f=%d:width_type=h:w=60,volumedetect" % hz, "-f", "null", "-"], capture_output=True, text=True)
                return float(re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr).group(1))
            before, during = level(1, 3, 220), level(6, 7.5, 220)
            self.assertLess(during, before - 8, "the music must drop at least 8 dB under the voice (%.1f -> %.1f)" % (before, during))
            self.assertGreater(level(5.5, 7.5, 1000), -30)  # and the voice itself is there
        finally:
            shutil.rmtree(d, ignore_errors=True)


@unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = K.project()
        cls.root = cls.ctx.__enter__()
        for n in ("alert_beep", "wind"):
            os.makedirs(os.path.join(cls.root, "audio", "sfx"), exist_ok=True)
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=600:duration=1", os.path.join(cls.root, "audio", "sfx", n + ".mp3")], check=True)
        os.makedirs(os.path.join(cls.root, "audio", "music"), exist_ok=True)
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=4", os.path.join(cls.root, "audio", "music", "main.mp3")], check=True)
        os.makedirs(os.path.join(cls.root, "videos", "clips"))
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=96x54:r=25", "-t", "6", "-pix_fmt", "yuv420p", os.path.join(cls.root, "videos", "clips", "IMG003.mp4")], check=True)
        story = os.path.join(cls.root, "scenario", "story.txt")
        text = open(story, encoding="utf-8").read().replace("fx: زوم آهسته و گرد و غبار", "fx: صدا: بیپ کوتاه، قلم؛ گذار: دیزالو.")
        open(story, "w", encoding="utf-8", newline="\n").write(text)
        os.makedirs(os.path.join(cls.root, "scenario"), exist_ok=True)
        json.dump(dict(music=dict(main="main"), sfx={"بیپ": "alert_beep"}), open(os.path.join(cls.root, "scenario", "audio.json"), "w", encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def info(self, path):
        r = subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True, text=True)
        d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
        return int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)), "Video: h264" in r.stderr, "Audio: aac" in r.stderr, re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", r.stderr).groups()

    def test_full_cycle(self):
        log = []
        r = R.render("fa", True, root=self.root, log=log.append)
        secs, vid, aud, wh = self.info(r["out"])
        self.assertTrue(vid and aud)
        self.assertEqual(wh, ("960", "540"))
        self.assertAlmostEqual(secs, r["seconds"], delta=0.2)
        self.assertEqual(len(r["rendered"]), 3)
        self.assertEqual(r["unmapped"], [("IMG001", "قلم")])
        self.assertTrue(r["out"].endswith(os.path.join("videos", "render", "preview_540p.mp4")))
        # same inputs: everything from the cache
        r2 = R.render("fa", True, root=self.root, log=log.append)
        self.assertEqual((r2["rendered"], len(r2["cached"])), ([], 3))
        # change ONE shot: only that shot is drawn again
        S.save(self.root, dict(S.empty_scene("IMG002"), effects=[dict(id="e1", effect="vignette", type=CAT["vignette"]["type"], params={}, start=0.0, end=None)]), CAT)
        r3 = R.render("fa", True, root=self.root, log=log.append)
        self.assertEqual(r3["rendered"], ["IMG002"])
        # one shot or one scene alone, and sound only
        r4 = R.render("fa", True, shots=["IMG003"], root=self.root, log=log.append)
        self.assertEqual(r4["rendered"] + r4["cached"], ["IMG003"])
        self.assertIn("IMG003", r4["out"])
        r5 = R.render("fa", True, scenes=["scene-01"], root=self.root, log=log.append)
        self.assertEqual(r5["rendered"] + r5["cached"], ["IMG001", "IMG002"])
        r6 = R.render("fa", True, video=False, root=self.root, log=log.append)
        self.assertTrue(r6["out"].endswith(".m4a") and os.path.isfile(r6["out"]))
        with self.assertRaises(R.FxError):
            R.render("fa", True, shots=["IMG999"], root=self.root)

    def test_premiere_has_music_and_sfx_tracks_and_stays_valid(self):
        out = os.path.join(self.root, "premiere", "premiere_fa.xml")
        PE.build("fa", False, 25, out)
        names = [os.path.basename(f.findtext("pathurl")) for f in ET.parse(out).getroot().iter("file") if f.findtext("pathurl")]
        self.assertIn("main.mp3", names)
        self.assertIn("alert_beep.mp3", names)
        tracks = ET.parse(out).getroot().find("sequence/media/audio").findall("track")
        self.assertGreaterEqual(len(tracks), 2)  # music + sfx (the test project has no voice files)
        self.assertEqual(PC.check(out)["missing"], [])
        fx = os.path.join(self.root, "premiere", "premiere_fa_fx.xml")
        from fx import export as FE
        FE.build("fa", False, 10, fx, "prores", (96, 54), self.root)
        self.assertEqual(PC.structure(fx, strict=True), [])


if __name__ == "__main__":
    unittest.main()

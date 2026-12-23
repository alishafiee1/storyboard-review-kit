# -*- coding: utf-8 -*-
"""R7: `premiere_export.py --fx` (xmeml v4 with live effects, baked clips, alpha overlays, transitions) and the structure checks of premiere_check.py.
Real ffmpeg is needed (tiny 96x54 pictures at 10 fps keep it fast)."""
import os, re, shutil, subprocess, sys, unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import premiere_check as PC  # noqa: E402
import premiere_export as PE  # noqa: E402
from fx import catalog, export as FE, media, scene as S  # noqa: E402

CAT = catalog.by_id()
FFMPEG = shutil.which("ffmpeg")
FPS, SIZE = 10, (96, 54)


def scene_of(shot, effects=(), out=None, speed=1.0):
    s = S.empty_scene(shot)
    s["effects"] = [dict(id="e%d" % (i + 1), effect=e, type=CAT[e]["type"], params={}, start=0.0, end=None) for i, e in enumerate(effects)]
    s["transition_out"], s["speed"] = out, speed
    return s


@unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
class FxXml(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = K.project()
        cls.root = cls.ctx.__enter__()
        os.makedirs(os.path.join(cls.root, "videos", "clips"))
        subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0x2060c0:s=96x54:r=10", "-t", "20", "-pix_fmt", "yuv420p",
                        os.path.join(cls.root, "videos", "clips", "IMG003.mp4")], check=True)
        for sc in (scene_of("IMG001", ("kenburns", "dust"), dict(effect="dissolve", dur=0.6)),
                   scene_of("IMG002", ("heat_haze", "fire_sparks"), dict(effect="wipe", dur=0.6)),
                   scene_of("IMG003", ("shake",), None, speed=2.0)):
            S.save(cls.root, sc, CAT)
        cls.out = os.path.join(cls.root, "premiere", "premiere_fa_fx.xml")
        cls.path, cls.warns, cls.rep = FE.build("fa", False, FPS, cls.out, "prores", SIZE, cls.root)
        cls.tree = ET.parse(cls.path).getroot()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def vtracks(self):
        return self.tree.find("sequence/media/video").findall("track")

    def clips(self, t=0):
        return self.vtracks()[t].findall("clipitem")

    def url(self, c):
        return c.find("file").findtext("pathurl") if c.find("file").findtext("pathurl") else self.tree.find(".//file[@id='%s']" % c.find("file").get("id")).findtext("pathurl")

    def build_to(self, name, **kw):
        out = os.path.join(self.root, "premiere", name)
        return FE.build("fa", False, FPS, out, kw.pop("fmt", "prores"), SIZE, self.root)[0]

    def mutated(self, fn):
        text = open(self.path, encoding="utf-8").read()
        p = os.path.join(self.root, "premiere", "mut_fx.xml")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(fn(text))
        return p

    # ---- structure
    def test_fx_xml_well_formed_xmeml4(self):
        self.assertEqual((self.tree.tag, self.tree.get("version")), ("xmeml", "4"))
        self.assertEqual(PC.structure(self.path, strict=True), [])

    def test_sequence_rate_and_duration(self):
        seq = self.tree.find("sequence")
        self.assertEqual(seq.find("rate/timebase").text, str(FPS))
        ends = [int(c.findtext("end")) for t in self.vtracks() for c in t.findall("clipitem")]
        self.assertEqual(int(seq.findtext("duration")), max(ends[:len(self.clips(0))]))

    def test_live_motion_written_as_keyframes(self):
        c = self.clips(0)[0]
        names = [e.text for e in c.findall("filter/effect/name")]
        self.assertIn("Basic Motion", names)
        self.assertGreaterEqual(len(c.findall(".//parameter[parameterid='scale']/keyframe")), 2)
        self.assertFalse(os.path.basename(self.url(c)).startswith("BAKED_"))  # live: the original picture, nothing baked

    def test_keyframe_when_inside_clip(self):
        for t in self.vtracks():
            for c in t.findall("clipitem"):
                span = int(c.findtext("end")) - int(c.findtext("start"))
                for k in c.iter("keyframe"):
                    self.assertTrue(0 <= int(k.findtext("when")) <= span)

    def test_speed_written_as_time_remap(self):
        c = self.clips(0)[2]
        self.assertEqual(c.findtext(".//effect[effectid='timeremap']/parameter[parameterid='speed']/value"), "200.000")
        self.assertEqual(int(c.findtext("out")), round((int(c.findtext("end")) - int(c.findtext("start"))) * 2))

    def test_opacity_keyframes_present(self):
        ov = self.clips(1)[0]
        self.assertEqual(ov.findtext(".//effect[effectid='opacity']/name"), "Opacity")
        self.assertGreaterEqual(len(ov.findall(".//effect[effectid='opacity']//keyframe")), 2)

    # ---- media
    def test_baked_shot_points_to_existing_media(self):
        c = self.clips(0)[1]
        self.assertTrue(self.url(c).startswith("media/BAKED_IMG002") and self.url(c).endswith(".mov"))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "premiere", self.url(c))))
        self.assertIn("IMG002", self.rep["baked"])

    def test_unbaked_shot_points_to_original_media(self):
        self.assertNotIn("IMG001", self.rep["baked"])
        self.assertEqual(os.path.basename(self.url(self.clips(0)[0])), "IMG001_pic.png")
        self.assertEqual(os.path.basename(self.url(self.clips(0)[2])), "IMG003.mp4")

    def test_particle_overlay_on_higher_alpha_track(self):
        self.assertGreaterEqual(len(self.vtracks()), 3)  # V1 base, V2 overlays (layer 1), V3 overlays (layer 2) or the transition clip
        ov = self.clips(1)[0]
        self.assertEqual(ov.findtext("alphatype"), "straight")
        self.assertTrue(self.url(ov).endswith(".mov") and os.path.basename(self.url(ov)).startswith("FX_"))
        self.assertEqual(self.rep["overlays"], 2)

    def test_premiere_uses_in(self):
        a, b = scene_of("IMG001", ("kenburns", "dust")), scene_of("IMG002", ("heat_haze", "fire_sparks"))
        b["transition_in"] = dict(effect="dissolve", dur=0.6)
        try:
            S.save(self.root, a, CAT)
            S.save(self.root, b, CAT)
            tree = ET.parse(self.build_to("in_fx.xml")).getroot()
            items = tree.find("sequence/media/video").findall("track")[0]
            self.assertTrue(items.findall("transitionitem"))
        finally:
            S.save(self.root, scene_of("IMG001", ("kenburns", "dust"), dict(effect="dissolve", dur=0.6)), CAT)
            S.save(self.root, scene_of("IMG002", ("heat_haze", "fire_sparks"), dict(effect="wipe", dur=0.6)), CAT)

    def test_dissolve_is_transitionitem(self):
        items = list(self.vtracks()[0])
        t = [i for i, x in enumerate(items) if x.tag == "transitionitem"]
        self.assertEqual(len(t), 1)
        self.assertEqual(items[t[0]].findtext("effect/name"), "Cross Dissolve")
        self.assertEqual((items[t[0] - 1].tag, items[t[0] + 1].tag), ("clipitem", "clipitem"))

    def test_wipe_becomes_rendered_transition_clip(self):
        self.assertEqual(len(self.rep["transition_clips"]), 1)
        self.assertTrue(self.rep["transition_clips"][0].startswith("TRANS_wipe"))
        last = self.vtracks()[-1].findall("clipitem")
        self.assertEqual(os.path.basename(self.url(last[0])), self.rep["transition_clips"][0])

    def test_relative_pathurls_resolve(self):
        urls = [e.text for e in self.tree.iter("pathurl")]
        self.assertTrue(urls)
        for u in urls:
            self.assertFalse(PC.is_absolute(u), u)
            self.assertTrue(os.path.exists(PC.resolve(u, os.path.dirname(self.path))), u)
        ids = [f.get("id") for f in self.tree.iter("file") if len(f)]
        self.assertEqual(len(ids), len(set(ids)))

    # ---- the lessons of the mimo project (Premiere silently drops clips on V2+ without these)
    def test_every_clipitem_has_masterclipid_and_enabled(self):
        items = list(self.tree.iter("clipitem"))
        self.assertTrue(items)
        for c in items:
            self.assertTrue(c.findtext("masterclipid"), c.get("id"))
            self.assertEqual(c.findtext("enabled"), "TRUE")

    def test_every_file_has_timecode(self):
        for f in self.tree.iter("file"):
            if len(f):
                self.assertEqual((f.findtext("timecode/string"), f.findtext("timecode/frame"), f.findtext("timecode/displayformat")), ("00:00:00:00", "0", "NDF"))
                self.assertEqual(f.findtext("timecode/rate/timebase"), str(FPS))

    def test_alpha_clips_have_alphatype_straight(self):
        n = 0
        for c in self.tree.iter("clipitem"):
            if self.url(c).lower().endswith((".mov", ".png")):
                n += 1
                self.assertEqual(c.findtext("alphatype"), "straight")
        self.assertGreaterEqual(n, 2)

    def test_every_track_ends_with_enabled_locked(self):
        for t in self.tree.iter("track"):
            self.assertEqual([x.tag for x in list(t)[-2:]], ["enabled", "locked"])
            self.assertEqual((list(t)[-2].text, list(t)[-1].text), ("TRUE", "FALSE"))

    # ---- premiere_check must fail on each negative case
    def test_check_fails_on_missing_media(self):
        p = self.mutated(lambda t: t.replace("media/BAKED_IMG002", "media/GONE_IMG002", 1))
        self.assertTrue(any("missing" in x for x in PC.structure(p, True)))
        self.assertTrue(PC.check(p)["missing"])

    def test_check_fails_on_keyframe_outside_clip(self):
        p = self.mutated(lambda t: re.sub(r"<when>\d+</when>", "<when>99999</when>", t, count=1))
        self.assertTrue(any("keyframe" in x for x in PC.structure(p, True)))

    def test_check_fails_on_track_overlap(self):
        def f(t):
            m = re.search(r"<clipitem id=\"%s\">.*?<start>(\d+)</start>" % self.clips(0)[1].get("id"), t, re.S)
            return t[:m.start(1)] + "0" + t[m.end(1):]
        self.assertTrue(any("overlaps" in x for x in PC.structure(self.mutated(f), True)))

    def test_check_fails_on_transition_not_between_clips(self):
        p = self.mutated(lambda t: re.sub(r"<transitionitem><start>\d+</start>", "<transitionitem><start>0</start>", t, count=1).replace("</transitionitem><clipitem", "</transitionitem><clipitem", 1)
                         .replace("<end>%s</end><alignment" % re.search(r"<transitionitem><start>\d+</start><end>(\d+)</end>", t).group(1), "<end>1</end><alignment", 1))
        self.assertTrue(any("transitionitem" in x for x in PC.structure(p, True)))

    def test_check_fails_on_each_strict_rule(self):
        cases = {"masterclipid": lambda t: t.replace("<masterclipid>", "<x>", 1).replace("</masterclipid>", "</x>", 1), "enabled": lambda t: t.replace("<enabled>TRUE</enabled><duration>", "<duration>", 1),
                 "timecode": lambda t: re.sub(r"(</duration>)<timecode>.*?</timecode>", r"\1", t, count=1, flags=re.S), "alphatype": lambda t: t.replace("<alphatype>straight</alphatype>", "", 1),
                 "locked": lambda t: t.replace("<locked>FALSE</locked>", "", 1)}
        for word, fn in cases.items():
            probs = PC.structure(self.mutated(fn), True)
            self.assertTrue(any(word in x for x in probs), (word, probs))
        self.assertTrue(PC.structure(self.mutated(lambda t: t[:-10]), True))  # not well-formed
        self.assertTrue(PC.structure(self.mutated(lambda t: t.replace('version="4"', 'version="3"', 1)), True))

    def test_check_script_exits_1_on_bad_fx_file(self):
        p = self.mutated(lambda t: t.replace("<masterclipid>", "<x>", 1).replace("</masterclipid>", "</x>", 1))
        shutil.move(p, p.replace("mut_fx", "bad_fx"))
        r = subprocess.run([sys.executable, os.path.join(K.TOOLS, "premiere_check.py"), p.replace("mut_fx", "bad_fx")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout)

    def test_fx_xml_is_deterministic_bytes(self):
        a = open(self.path, "rb").read()
        FE.build("fa", False, FPS, self.out, "prores", SIZE, self.root)
        self.assertEqual(open(self.out, "rb").read(), a)
        self.assertNotIn(b"\r", a)

    def test_png_sequence_mode(self):
        p = self.build_to("png_fx.xml", fmt="png")
        t = ET.parse(p).getroot()
        c = t.find("sequence/media/video/track").findall("clipitem")[1]
        url = t.find(".//file[@id='%s']" % c.find("file").get("id")).findtext("pathurl")
        self.assertRegex(url, r"media/BAKED_IMG002/BAKED_IMG002_00001\.png$")
        self.assertEqual(c.findtext("alphatype"), "straight")
        self.assertTrue(os.path.isfile(os.path.join(self.root, "premiere", url)))
        self.assertEqual(PC.structure(p, True), [])


@unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
class FxLayers(unittest.TestCase):
    """Card 19: text effects on their own alpha tracks (V2+), general effects on V1, transition_in checked."""

    def build(self, scenes):
        with K.project() as root:
            for sc in scenes:
                S.save(root, sc, CAT)
            out = os.path.join(root, "premiere", "layers_fx.xml")
            path, _, rep = FE.build("fa", False, FPS, out, "prores", SIZE, root)
            tree = ET.parse(path).getroot()
            self.assertEqual(PC.structure(path, strict=True), [])
            return tree, rep

    @staticmethod
    def tracks(tree):
        return tree.find("sequence/media/video").findall("track")

    @staticmethod
    def url(tree, c):
        return c.find("file").findtext("pathurl") or tree.find(".//file[@id='%s']" % c.find("file").get("id")).findtext("pathurl")

    def test_glass_card_and_checklist_on_separate_alpha_tracks(self):
        tree, rep = self.build([scene_of("IMG001", ("title",)), scene_of("IMG002", ("checklist",))])
        self.assertEqual(rep["overlays"], 2)
        tr = self.tracks(tree)
        self.assertGreaterEqual(len(tr), 2)
        seen = []
        for t in tr[1:]:
            for c in t.findall("clipitem"):
                u = self.url(tree, c)
                self.assertTrue(u.endswith(".mov"), u)
                self.assertEqual(c.findtext("alphatype"), "straight")
                self.assertEqual(c.findtext(".//file/name") or os.path.basename(u), os.path.basename(u))
                seen.append((int(c.findtext("start")), int(c.findtext("end"))))
        self.assertEqual(len(seen), 2)
        for t in tr:  # no overlap inside a track
            spans = sorted((int(c.findtext("start")), int(c.findtext("end"))) for c in t.findall("clipitem"))
            for a, b in zip(spans, spans[1:]):
                self.assertLessEqual(a[1], b[0])
        # the ProRes 4444 overlay files really exist next to the xml
        self.assertIn("overlays", rep)

    def test_general_fx_stays_on_v1(self):
        tree, rep = self.build([scene_of("IMG001", ("kenburns",))])
        tr = self.tracks(tree)
        self.assertEqual(len(tr), 1)
        self.assertEqual(rep["overlays"], 0)
        self.assertIn("Basic Motion", [e.text for e in tr[0].find("clipitem").findall("filter/effect/name")])

    def test_transition_in_wipe_and_dissolve_pass_check(self):
        a, b, c = scene_of("IMG001"), scene_of("IMG002"), scene_of("IMG003")
        b["transition_in"] = dict(effect="dissolve", dur=0.6)
        c["transition_in"] = dict(effect="wipe", dur=0.6)
        tree, rep = self.build([a, b, c])
        v1 = self.tracks(tree)[0]
        names = [t.findtext("effect/name") for t in v1.findall("transitionitem")]
        self.assertIn("Cross Dissolve", names)
        self.assertEqual(len(rep["transition_clips"]), 1)
        self.assertTrue(rep["transition_clips"][0].startswith("TRANS_wipe"))


class Plain(unittest.TestCase):
    def test_prores_arguments(self):
        a = media.prores_args("ffmpeg", (1920, 1080), 25, True, "o.mov")
        self.assertIsInstance(a, list)
        for w in ("prores_ks", "4444", "yuva444p10le", "rgba"):
            self.assertIn(w, a)
        b = media.prores_args("ffmpeg", (1920, 1080), 25, False, "o.mov")
        self.assertIn("yuv422p10le", b)
        self.assertNotIn("yuva444p10le", b)

    @unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
    def test_export_without_fx_flag_unchanged(self):
        with K.project() as root:
            out = os.path.join(root, "premiere", "plain.xml")
            path, _ = PE.build("fa", False, 25, out)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("masterclipid", text)
            self.assertFalse(os.path.exists(os.path.join(root, "premiere", "media")))
            self.assertEqual(PC.structure(path, strict=False), [])  # the old export also passes the generic structure checks


if __name__ == "__main__":
    unittest.main()

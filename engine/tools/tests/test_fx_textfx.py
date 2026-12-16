# -*- coding: utf-8 -*-
"""Text effects (callout, numbered, title): Persian shaping + right-to-left order, positions, scene.json schema, a rendered frame of each effect, and the Premiere export
as a transparent overlay layer. Pillow + numpy are needed; the export tests also need ffmpeg."""
import copy, os, shutil, sys, tempfile, unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import premiere_check as PC  # noqa: E402
from fx import base, catalog, compose, glass, persian, positions, registry, scene as S  # noqa: E402
from fx import export as FE  # noqa: E402

CAT = catalog.by_id()
FFMPEG = shutil.which("ffmpeg")
TEXT_IDS = ("callout", "numbered", "title")
SAMPLE_TEXT = "موتور Mk-3 با ۲۵۰ اسب"


def is_arabic_form(ch):
    return 0xFB50 <= ord(ch) <= 0xFDFF or 0xFE70 <= ord(ch) <= 0xFEFF


def scene_with(shot, eid, params, start=0.0, end=None):
    s = S.empty_scene(shot)
    s["effects"] = [dict(id="e1", effect=eid, type="live", params=params, start=start, end=end)]
    return s


class ShapingTests(unittest.TestCase):
    def test_shaped_differs_from_naive_and_uses_presentation_forms(self):
        for word in ("بنا", "سامان", "دریچه", "پروانه", "گچ", "زیردریایی", "ژاله"):
            shaped = persian.shape(word)
            self.assertNotEqual(shaped, word, word)
            self.assertTrue(any(is_arabic_form(c) for c in shaped), word)
            self.assertEqual(len(shaped), len(word), word)  # one glyph per letter (no ligature here)

    def test_joining_forms_are_the_right_ones(self):
        sh = persian.shape("بنا")  # beh (initial) + noon (medial) + alef (final)
        self.assertEqual(sh, "ﺑﻨﺎ")
        self.assertEqual(persian.shape("ب"), "ﺏ")      # alone: isolated
        self.assertEqual(persian.shape("ا ب"), "ﺍ ﺏ")  # a space breaks the joining
        self.assertEqual(persian.shape("دب"), "ﺩﺏ")  # dal never joins the next letter
        self.assertEqual(persian.shape("می‌روم")[2], "‌")  # ZWNJ is kept by shape() ...
        self.assertNotIn("‌", persian.reorder(persian.shape("می‌روم")))  # ... and removed before drawing

    def test_persian_only_letters_are_shaped(self):
        for ch, forms in (("پ", "ﭖﭘ"), ("چ", "ﭺﭼ"), ("ژ", "ﮊ"), ("گ", "ﮒﮔ"), ("ک", "ﮎ")):
            self.assertTrue(is_arabic_form(persian.shape(ch)), ch)

    def test_lam_alef_ligature_and_arabic_letters_normalised(self):
        self.assertEqual(persian.shape("لا"), "ﻻ")
        self.assertEqual(persian.shape("كي"), persian.shape("کی"))  # Arabic kaf / yeh typed on an Arabic keyboard

    def test_visual_pure_persian_is_reversed_shaped(self):
        self.assertEqual(persian.visual("اب"), persian.shape("اب")[::-1])
        self.assertEqual(persian.visual("پروانه"), persian.shape("پروانه")[::-1])

    def test_visual_is_rtl_ordered_with_latin_and_digits(self):
        v = persian.visual("موتور Mk-3 با 250 اسب")
        self.assertIn("Mk-3", v)            # a Latin word keeps its own left-to-right order
        self.assertIn("250", v)             # so does a number
        self.assertNotIn("kM", v)
        # visual order = the logical order read from the right: the first word is the rightmost, the last word the leftmost
        self.assertTrue(v.index("Mk-3") > v.index("250"))     # «Mk-3» comes BEFORE «250» in reading order, so it sits to the right of it
        self.assertTrue(v.endswith(persian.shape("موتور")[::-1]))
        self.assertTrue(v.startswith(persian.shape("اسب")[::-1]))
        self.assertNotEqual(v, SAMPLE_TEXT)

    def test_digit_after_latin_stays_with_the_word_and_digits_stay_ltr(self):
        self.assertIn("A320", persian.visual("هواپیمای A320 ما"))
        self.assertIn("12:30", persian.visual("ساعت 12:30 شد"))
        self.assertIn("1,200", persian.visual("قیمت 1,200 تومان"))

    def test_persian_digits_option(self):
        self.assertIn("۲۵۰", persian.visual("وزن 250 تن", "persian"))
        self.assertIn("250", persian.visual("وزن 250 تن", "keep"))
        self.assertIn("Mk-3", persian.visual("مدل Mk-3 تازه", "persian"))  # a number inside a Latin name is not touched
        self.assertIn("A320", persian.visual("مدل A320 تازه", "persian"))

    def test_brackets_are_mirrored(self):
        v = persian.visual("سلام (دنیا)")
        self.assertTrue(v.startswith("(") and v.index("(") < v.index(")"))  # drawn left to right the glyphs are swapped, so the group still looks like «(دنیا)»

    def test_latin_only_text_is_untouched(self):
        for t in ("Rescue Mk-3", "42", "Hello, world!"):
            self.assertEqual(persian.visual(t), t)

    def test_wrap_splits_long_text_at_spaces(self):
        lines = persian.wrap("این یک متن بلند فارسی برای شکستن در چند خط است", lambda s: len(s) * 10, 150)
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(lines), "این یک متن بلند فارسی برای شکستن در چند خط است")

    def test_font_is_bundled_and_has_the_shaped_glyphs(self):
        self.assertTrue(os.path.isfile(glass.font_path(False)) and os.path.isfile(glass.font_path(True)))
        self.assertTrue(os.path.isfile(os.path.join(glass.FONT_DIR, "OFL.txt")))
        f = glass.font(40)
        for ch in persian.shape("پروانه چگونه ژاله کی"):
            if ch != " ":
                self.assertNotEqual(f.getmask(ch).getbbox(), None, hex(ord(ch)))

    def test_drawn_persian_differs_from_drawn_naive_text(self):
        f = glass.font(40)
        good = glass.text_tile([persian.visual("سلام دنیا")], f, (255, 255, 255))
        naive = glass.text_tile(["سلام دنیا"], f, (255, 255, 255))
        self.assertNotEqual(good.tobytes(), naive.tobytes())
        self.assertNotEqual(good.size, naive.size)  # connected letters are narrower than the isolated ones

    def test_persian_descender_not_cut(self):
        f = glass.font(48)
        tile = glass.text_tile([persian.visual("یجژ")], f, (255, 255, 255))
        self.assertIsNone(tile.getchannel("A").crop((0, tile.height - 1, tile.width, tile.height)).getbbox())

    def test_line_height_at_least_125(self):
        for size in (24, 48, 96):
            f = glass.font(size)
            self.assertGreaterEqual(glass.measure(["یجژ"], f)[2], 1.25 * size - 1)


class PositionTests(unittest.TestCase):
    def test_presets_english_and_persian(self):
        self.assertEqual(positions.preset("bottom-center"), "bottom-center")
        self.assertEqual(positions.preset("وسط پایین"), "bottom-center")
        self.assertEqual(positions.preset("پایین وسط"), "bottom-center")
        self.assertEqual(positions.preset("Top_Left"), "top-left")
        self.assertEqual(positions.preset("بالا چپ"), "top-left")
        self.assertEqual(positions.preset("وسط"), "center")
        for fa in positions.NAMES_FA:
            self.assertIn(positions.preset(fa), positions.PRESETS, fa)

    def test_every_preset_resolves_inside_the_frame(self):
        for name in positions.NAMES:
            x0, y0, x1, y1 = positions.box_at(name, 640, 360, 200, 60)
            self.assertTrue(0 <= x0 < x1 <= 640 and 0 <= y0 < y1 <= 360, name)
        x0, y0, x1, y1 = positions.box_at("bottom-center", 640, 360, 200, 60)
        self.assertAlmostEqual((x0 + x1) / 2, 320)
        self.assertGreater(y0, 360 / 2)
        x0, y0, x1, y1 = positions.box_at("top-left", 640, 360, 200, 60)
        self.assertLess(x0, 640 / 4)
        self.assertLess(y0, 360 / 4)

    def test_normalized_point_centres_the_box_and_is_kept_inside(self):
        x0, y0, x1, y1 = positions.box_at([0.5, 0.5], 640, 360, 100, 40)
        self.assertEqual((x0, y0, x1, y1), (270, 160, 370, 200))
        x0, y0, x1, y1 = positions.box_at([1.0, 1.0], 640, 360, 100, 40)
        self.assertEqual((x1, y1), (640, 360))  # pushed inside, never cut off

    def test_bad_positions_are_refused(self):
        for bad in ("nowhere", "", [0.5], [1.5, 0.2], [-0.1, 0.2], ["a", "b"], 5, None, [True, 0.5]):
            self.assertIsNotNone(positions.check(bad), repr(bad))
        for good in ("center", "وسط راست", [0, 0], [1, 1], (0.2, 0.9)):
            self.assertIsNone(positions.check(good), repr(good))


class SchemaTests(unittest.TestCase):
    def valid(self, eid, params):
        return S.validate(scene_with("IMG001", eid, params), CAT)

    def bad(self, eid, params):
        with self.assertRaises(S.SceneError) as cm:
            self.valid(eid, params)
        return cm.exception

    def test_catalog_has_the_three_text_effects(self):
        self.assertIn("text", [c["id"] for c in catalog.build()["categories"]])
        for eid in TEXT_IDS:
            self.assertEqual((CAT[eid]["category"], CAT[eid]["type"]), ("text", "live"))
            self.assertTrue(CAT[eid]["title_fa"])

    def test_valid_scenes(self):
        self.valid("callout", {"items": [{"text": "دریچه", "x": 0.3, "y": 0.6}, {"text": "پروانه", "x": 0.5, "y": 0.8, "at": "وسط پایین"}], "stagger": 0.8})
        self.valid("numbered", {"items": [{"text": "الف", "x": 0, "y": 1}], "legend": [0.8, 0.2]})
        self.valid("title", {"text": "زیردریایی نجات", "subtitle": "زیر", "position": "bottom-center"})
        self.valid("title", {"text": "Title", "position": "وسط"})

    def test_items_errors_name_the_field(self):
        e = self.bad("callout", {"items": [{"text": "الف", "x": 0.3, "y": 0.6}, {"text": "ب", "x": 1.4, "y": 0.1}]})
        self.assertEqual(e.field, "effects[0].params.items")
        self.assertIn("items[1].x", str(e))
        self.assertIn("items[0].y", str(self.bad("callout", {"items": [{"text": "الف", "x": 0.1}]})))
        self.assertIn("items[0].text", str(self.bad("callout", {"items": [{"text": "  ", "x": 0.1, "y": 0.1}]})))
        self.assertIn("items[0].text", str(self.bad("callout", {"items": [{"text": "x" * 200, "x": 0.1, "y": 0.1}]})))
        self.assertIn("items[0].at", str(self.bad("callout", {"items": [{"text": "الف", "x": 0.1, "y": 0.1, "at": "nowhere"}]})))
        self.assertIn("unknown field", str(self.bad("callout", {"items": [{"text": "الف", "x": 0.1, "y": 0.1, "color": "red"}]})))
        self.assertIn("items[0]", str(self.bad("callout", {"items": ["text"]})))
        self.assertIn("must be a list", str(self.bad("callout", {"items": "text"})))
        self.assertIn("at most", str(self.bad("callout", {"items": [{"text": "a", "x": 0, "y": 0}] * 9})))
        self.assertIn("at most", str(self.bad("numbered", {"items": [{"text": "a", "x": 0, "y": 0}] * 13})))

    def test_text_and_position_errors(self):
        self.assertEqual(self.bad("title", {"text": 5}).field, "effects[0].params.text")
        self.assertEqual(self.bad("title", {"text": "x" * 500}).field, "effects[0].params.text")
        self.assertEqual(self.bad("title", {"position": "nowhere"}).field, "effects[0].params.position")
        self.assertEqual(self.bad("title", {"position": [2, 2]}).field, "effects[0].params.position")
        self.assertEqual(self.bad("callout", {"stagger": 99}).field, "effects[0].params.stagger")
        self.assertEqual(self.bad("callout", {"tone": "red"}).field, "effects[0].params.tone")
        self.assertEqual(self.bad("title", {"bogus": 1}).field, "effects[0].params.bogus")

    def test_scene_round_trips_with_persian_text(self):
        s = scene_with("IMG001", "callout", {"items": [{"text": SAMPLE_TEXT, "x": 0.3, "y": 0.6}]})
        text = S.text_of(s)
        self.assertIn(SAMPLE_TEXT, text)  # written as readable Persian, not \\u escapes
        import json
        self.assertEqual(S.canonical(json.loads(text)), S.canonical(s))
        self.assertEqual(S.canonical_hash(json.loads(text)), S.canonical_hash(s))
        s2 = copy.deepcopy(s)
        s2["effects"][0]["params"]["items"][0]["x"] = 0.31
        self.assertNotEqual(S.canonical_hash(s2), S.canonical_hash(s))

    def test_filled_defaults_are_copies(self):
        mod = registry.get("callout")
        p = base.fill(mod.META, {})
        p["items"].append({"text": "x", "x": 0, "y": 0})
        self.assertEqual(mod.META["params"]["items"]["default"], [])
        self.assertEqual(base.fill(mod.META, {})["items"], [])

    def test_sample_params_are_valid(self):
        for eid in TEXT_IDS:
            self.valid(eid, registry.get(eid).META["sample"])


class RenderTests(unittest.TestCase):
    SIZE = (640, 360)

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="srk-textfx-")
        cls.img = os.path.join(cls.dir, "pic.png")
        K.make_image(cls.img, (200, 160, 90), (640, 360))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def frame(self, eid, t, params=None, **kw):
        sc = scene_with("IMG001", eid, dict(registry.get(eid).META["sample"], **(params or {})), **kw)
        r = compose.ShotRenderer(sc, "image", self.img, 6.0, self.SIZE, 10)
        try:
            return r.frame(t)
        finally:
            r.close()

    def plain(self):
        r = compose.ShotRenderer(S.empty_scene("IMG001"), "image", self.img, 6.0, self.SIZE, 10)
        try:
            return r.frame(0.0)
        finally:
            r.close()

    def changed(self, a, b):
        return int((abs(a.astype(int) - b.astype(int)).sum(axis=2) > 12).sum())

    def test_each_effect_draws_something_on_the_picture(self):
        base_ = self.plain()
        for eid in TEXT_IDS:
            f = self.frame(eid, 4.0)
            self.assertEqual(f.shape, base_.shape)
            self.assertGreater(self.changed(f, base_), 1500, eid)
            from PIL import Image
            Image.fromarray(f).save(os.path.join(self.dir, "%s.png" % eid))  # a frame of each effect

    def test_nothing_before_start_and_after_end(self):
        base_ = self.plain()
        for eid in TEXT_IDS:
            self.assertEqual(self.changed(self.frame(eid, 0.5, start=1.0, end=5.0), base_), 0, eid)
            self.assertEqual(self.changed(self.frame(eid, 5.5, start=1.0, end=5.0), base_), 0, eid)
            self.assertGreater(self.changed(self.frame(eid, 4.0, start=1.0, end=5.0), base_), 500, eid)

    def test_callouts_come_one_after_another(self):
        base_ = self.plain()
        n = [self.changed(self.frame("callout", t, {"stagger": 1.0}), base_) for t in (0.2, 1.0, 2.0, 3.5)]
        self.assertGreater(n[0], 0)
        self.assertTrue(n[0] < n[1] < n[2] < n[3], n)

    def test_numbered_legend_and_markers(self):
        base_ = self.plain()
        f = self.frame("numbered", 4.0)
        h, w = f.shape[:2]
        corner = self.changed(f[: h // 3, w * 2 // 3:], base_[: h // 3, w * 2 // 3:])  # the legend sits top-right
        self.assertGreater(corner, 800)
        f2 = self.frame("numbered", 4.0, {"legend": "bottom-left"})
        self.assertGreater(self.changed(f2[h * 2 // 3:, : w // 3], base_[h * 2 // 3:, : w // 3]), 800)
        self.assertLess(self.changed(f2[: h // 4, w * 3 // 4:], base_[: h // 4, w * 3 // 4:]), 100)

    def test_title_positions(self):
        base_ = self.plain()
        h, w = base_.shape[:2]
        for pos, rows in (("bottom-center", slice(h * 2 // 3, h)), ("وسط پایین", slice(h * 2 // 3, h)), ("top-center", slice(0, h // 3)), ("center", slice(h // 3, h * 2 // 3))):
            f = self.frame("title", 4.0, {"position": pos})
            self.assertGreater(self.changed(f[rows], base_[rows]), 1000, pos)
        f = self.frame("title", 4.0, {"position": "bottom-center"})
        self.assertEqual(self.changed(f[: h // 3], base_[: h // 3]), 0)
        f = self.frame("title", 4.0, {"position": [0.25, 0.25]})
        self.assertGreater(self.changed(f[: h // 2, : w // 2], base_[: h // 2, : w // 2]), 1000)

    def test_glass_blurs_the_picture_under_the_box(self):
        import numpy as np
        stripes = np.zeros((360, 640, 3), dtype=np.uint8)
        stripes[:, ::2] = 255  # vertical stripes: sharp edges everywhere
        mod = registry.get("title")
        p = base.fill(mod.META, {"text": "عنوان", "position": "center"})
        sharp = np.abs(np.diff(stripes[165].astype(int), axis=0)).mean()
        out = mod.layer_rgba(4.0, p, (640, 360), backdrop=stripes, dur=None)
        row = out[165]
        rgb = row[row[:, 3] > 200][:, :3].astype(int)
        self.assertGreater(len(rgb), 40)  # a row through the card's top padding (no text there)
        self.assertLess(np.abs(np.diff(rgb, axis=0)).mean(), sharp / 6)  # the stripes under the card are blurred away

    def test_overlay_without_backdrop_is_transparent_rgba(self):
        import numpy as np
        for eid in TEXT_IDS:
            mod = registry.get(eid)
            p = base.fill(mod.META, mod.META["sample"])
            out = mod.layer_rgba(4.0, p, (640, 360), backdrop=None, dur=6.0)
            self.assertEqual((out.shape, out.dtype), ((360, 640, 4), np.uint8))
            self.assertEqual(int(out[0, 0, 3]), 0, eid + ": the corner must stay transparent")
            self.assertGreater(int((out[..., 3] > 100).sum()), 500, eid)
            again = mod.layer_rgba(4.0, p, (640, 360), backdrop=None, dur=6.0)
            self.assertTrue((out == again).all(), eid + ": not deterministic")

    def test_empty_items_draw_nothing_and_do_not_crash(self):
        import numpy as np
        for eid in ("callout", "numbered"):
            mod = registry.get(eid)
            out = mod.layer_rgba(3.0, base.fill(mod.META, {}), (320, 180), dur=5.0)
            self.assertEqual(int(out[..., 3].max()), 0)
        out = registry.get("title").layer_rgba(3.0, base.fill(registry.get("title").META, {}), (320, 180))
        self.assertEqual(int(np.asarray(out)[..., 3].max()), 0)

    def test_labels_stay_inside_the_frame_and_off_each_other(self):
        items = [{"text": "برچسب بلند شمارهٔ %d" % i, "x": 0.5, "y": 0.5} for i in range(5)] + [{"text": "گوشه", "x": 0.99, "y": 0.99}]
        from fx import eff_callout as C
        f = glass.font(36 * 640 / 1920 * 360 / 360)
        laid = C.place(items, (640, 360), 360 / 1080.0, f, 0.30 * 640)
        for _, box, _, end in laid:
            self.assertTrue(0 <= box[0] and box[2] <= 640 and 0 <= box[1] and box[3] <= 360, box)
            self.assertTrue(box[0] <= end[0] <= box[2] and box[1] <= end[1] <= box[3])
        for i in range(len(laid)):
            for j in range(i):
                a, b = laid[i][1], laid[j][1]
                self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3], (i, j))

    def test_missing_font_gives_a_plain_message(self):
        from unittest import mock
        with mock.patch.object(glass, "FONT_DIR", os.path.join(self.dir, "nofont")), mock.patch.object(glass, "SYSTEM_FONTS", ()):
            with self.assertRaises(glass.TextFxError) as cm:
                glass.font_path(False)
        self.assertIn("Vazirmatn", str(cm.exception))


@unittest.skipUnless(FFMPEG, "ffmpeg is not installed")
class ChecklistTests(unittest.TestCase):
    SIZE = (640, 360)

    def layer(self, t, n=3, dur=8.0):
        mod = registry.get("checklist")
        items = [{"text": "کار %d" % i, "x": 0.5, "y": 0.5} for i in range(n)]
        return mod.layer_rgba(t, base.fill(mod.META, {"items": items}), self.SIZE, backdrop=None, dur=dur)

    def test_checklist_registered(self):
        self.assertEqual((CAT["checklist"]["category"], CAT["checklist"]["type"]), ("text", "live"))

    def test_checklist_max_three(self):
        items = [{"text": "الف", "x": 0.5, "y": 0.5}] * 4
        with self.assertRaises(S.SceneError) as cm:
            S.validate(scene_with("IMG001", "checklist", {"items": items}), CAT)
        self.assertIn("حداکثر", str(cm.exception))
        S.validate(scene_with("IMG001", "checklist", {"items": items[:3]}), CAT)

    def test_checklist_tick_green(self):
        out = self.layer(4.0)  # all three ticks are fully drawn
        r, g, b, a = [out[..., i].astype(int) for i in range(4)]
        self.assertGreater(int(((a > 200) & (g > r + 60) & (g > b + 40)).sum()), 300)

    def test_checklist_overlay_alpha(self):
        self.assertEqual(int(self.layer(0.0)[..., 3].max()), 0)  # before the first card appears: fully transparent
        self.assertGreater(int(self.layer(4.0)[..., 3].max()), 100)


class ExportTests(unittest.TestCase):
    FPS, SIZE = 10, (320, 180)

    @classmethod
    def setUpClass(cls):
        cls.ctx = K.project()
        cls.root = cls.ctx.__enter__()
        S.save(cls.root, scene_with("IMG001", "callout", dict(registry.get("callout").META["sample"], stagger=0.4), 0.5, 4.0), CAT)
        s2 = scene_with("IMG002", "numbered", registry.get("numbered").META["sample"])
        s2["effects"].append(dict(id="e2", effect="title", type="live", params=registry.get("title").META["sample"], start=0.0, end=None))
        S.save(cls.root, s2, CAT)
        cls.out = os.path.join(cls.root, "premiere", "premiere_fa_fx.xml")
        cls.path, cls.warns, cls.rep = FE.build("fa", False, cls.FPS, cls.out, "prores", cls.SIZE, cls.root)
        cls.tree = ET.parse(cls.path).getroot()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.__exit__(None, None, None)

    def test_text_effects_become_alpha_overlay_clips(self):
        self.assertEqual(self.rep["overlays"], 3)
        tracks = self.tree.find("sequence/media/video").findall("track")
        self.assertGreaterEqual(len(tracks), 3)
        overlays = [c for t in tracks[1:] for c in t.findall("clipitem")]
        self.assertEqual(len(overlays), 3)
        for c in overlays:
            self.assertEqual(c.findtext("alphatype"), "straight")
            url = self.tree.find(".//file[@id='%s']" % c.find("file").get("id")).findtext("pathurl")
            self.assertTrue(url.endswith(".mov") and "/FX_" in url, url)
        names = sorted(f for f in os.listdir(os.path.join(self.root, "premiere", "media")) if f.startswith("FX_"))
        self.assertEqual([n.split("_")[1] for n in names], ["callout", "numbered", "title"])

    def test_overlay_clip_has_alpha_and_covers_the_effect_window(self):
        media_dir = os.path.join(self.root, "premiere", "media")
        mov = next(os.path.join(media_dir, f) for f in os.listdir(media_dir) if f.startswith("FX_callout"))
        import subprocess
        info = subprocess.run([FFMPEG, "-hide_banner", "-i", mov], capture_output=True, text=True).stderr
        self.assertIn("prores", info)
        self.assertIn("yuva444p", info)  # with an alpha channel
        track_clip = [c for t in self.tree.find("sequence/media/video").findall("track")[1:] for c in t.findall("clipitem") if "callout" in c.findtext("name")][0]
        v1 = self.tree.find("sequence/media/video").findall("track")[0].findall("clipitem")[0]
        self.assertEqual((int(track_clip.findtext("start")), int(track_clip.findtext("end"))), (5, int(v1.findtext("end"))))  # from 0.5 s to the end of the shot, one copy
        self.assertEqual(int(track_clip.findtext("out")), int(track_clip.findtext("end")) - 5)  # played once from its first frame (no loop copies)

    def test_overlay_opacity_is_constant(self):
        for t in self.tree.find("sequence/media/video").findall("track")[1:]:
            for c in t.findall("clipitem"):
                vals = {kf.findtext("value") for kf in c.iter("keyframe")} if c.find(".//keyframe") is not None else set()
                self.assertLessEqual(len(vals), 1, vals)

    def test_structure_check_stays_green(self):
        self.assertEqual(PC.structure(self.path, True), [])

    def test_export_is_deterministic(self):
        a = open(self.path, "rb").read()
        FE.build("fa", False, self.FPS, self.out, "prores", self.SIZE, self.root)
        self.assertEqual(open(self.out, "rb").read(), a)


if __name__ == "__main__":
    unittest.main()

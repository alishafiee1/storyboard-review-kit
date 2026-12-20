# -*- coding: utf-8 -*-
"""R2/R3: the effects library as data: every effect file is complete and consistent, the committed catalog is exactly what META says."""
import glob, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
from fx import base, catalog, registry  # noqa: E402

TOOLS = K.TOOLS
FX_DIR = os.path.join(TOOLS, "fx")


def effects():
    return registry.load()


class RegistryTests(unittest.TestCase):
    def test_every_effect_has_complete_meta(self):
        self.assertGreaterEqual(len(effects()), 14)
        for eid, mod in effects().items():
            m = mod.META
            for k in ("id", "category", "type", "title_fa", "title_en", "params", "backend", "fallback", "sample"):
                self.assertIn(k, m, eid)
            base.validate_meta(m, mod)
            for name, p in m["params"].items():
                self.assertTrue(p["label_fa"] and "default" in p and p["type"] in base.PARAM_TYPES, "%s.%s" % (eid, name))
            base.kind_of(mod)  # exactly one of render / layer_rgba / keyframes / blend
        # the validator is real: each of these broken metas is refused
        mod = effects()["vignette"]
        for mutate in (lambda m: m.pop("sample"), lambda m: m.update(category="nope"), lambda m: m.update(type="both"), lambda m: m.update(backend="opencv", fallback=False),
                       lambda m: m["params"]["strength"].update(default=5.0), lambda m: m["params"]["strength"].update(type="matrix"), lambda m: m.update(id="Bad Id"),
                       lambda m: m["sample"].update(unknown=1), lambda m: m.update(type="live")):
            bad = {k: (dict(v) if isinstance(v, dict) else v) for k, v in mod.META.items()}
            bad["params"] = {k: dict(v) for k, v in mod.META["params"].items()}
            mutate(bad)
            with self.assertRaises(ValueError):
                base.validate_meta(bad, mod)

    def test_effect_ids_unique_and_match_filenames(self):
        files = sorted(os.path.basename(f) for f in glob.glob(os.path.join(FX_DIR, "eff_*.py")))
        self.assertEqual(files, sorted("eff_%s.py" % i for i in effects()))
        self.assertEqual(len(files), len({m.META["id"] for m in effects().values()}))
        self.assertEqual(files, registry.files())

    def test_type_is_baked_or_live(self):
        for eid, mod in effects().items():
            self.assertIn(mod.META["type"], ("baked", "live"), eid)
            self.assertEqual(mod.META["type"] == "baked", base.kind_of(mod) == "baked", eid)  # baked = pixel work (render); everything else is live

    def test_category_in_allowed_set(self):
        allowed = {"light_color", "motion", "particles", "transition", "texture", "text"}
        self.assertEqual(set(base.CATEGORIES), allowed)
        for eid, mod in effects().items():
            self.assertIn(mod.META["category"], allowed, eid)
        kind_cat = {"motion": "motion", "particle": "particles", "transition": "transition"}
        for eid, mod in effects().items():
            if base.kind_of(mod) in kind_cat:
                ok = {kind_cat[base.kind_of(mod)]} | ({"text"} if getattr(mod, "TEXT_FX", False) else set())  # a text effect is a live overlay of the category «text»
                self.assertIn(mod.META["category"], ok, eid)

    def test_param_defaults_inside_range(self):
        n = 0
        for eid, mod in effects().items():
            for name, p in mod.META["params"].items():
                n += 1
                self.assertIsNone(base.check_param(name, p, p["default"]), "%s.%s default" % (eid, name))
                if p["type"] in ("float", "int"):
                    self.assertLess(p["min"], p["max"], "%s.%s" % (eid, name))
            for name, v in mod.META["sample"].items():
                self.assertIsNone(base.check_param(name, mod.META["params"][name], v), "%s sample %s" % (eid, name))
        self.assertGreater(n, 40)

    def test_minimum_effect_counts_per_kind(self):
        kinds = {}
        for eid, mod in effects().items():
            kinds.setdefault(base.kind_of(mod), set()).add(eid)
        self.assertGreaterEqual(len(effects()), 14)
        self.assertTrue({"heat_haze", "color_grade", "vignette", "film_grain", "blur_focus"} <= kinds["baked"])
        self.assertTrue({"kenburns", "shake", "rotate_drift"} <= kinds["motion"])
        self.assertTrue({"dissolve", "wipe", "drawer", "dip_to_white"} <= kinds["transition"])
        self.assertTrue({"bubbles_up", "fire_sparks", "leaves_fall", "dust", "fog"} <= kinds["particle"])
        self.assertEqual(effects()["heat_haze"].META["backend"], "opencv")
        self.assertTrue(effects()["heat_haze"].META["fallback"])

    def test_catalog_json_matches_meta(self):
        with open(catalog.CATALOG_PATH, "rb") as f:
            raw = f.read()
        self.assertEqual(raw.decode("utf-8"), catalog.render_text(), "run: python engine/tools/fx/catalog.py --write")
        self.assertNotIn(b"\r", raw)
        cat = catalog.build()
        self.assertEqual([e["id"] for e in cat["effects"]], sorted(effects()))
        self.assertEqual([c["id"] for c in cat["categories"]], list(base.CATEGORIES))
        for e in cat["effects"]:
            self.assertEqual(e["params"], effects()[e["id"]].META["params"])
            self.assertIn(e["kind"], ("baked", "particle", "motion", "transition"))

    def test_fx_files_within_line_limits(self):
        py = glob.glob(os.path.join(FX_DIR, "*.py")) + [os.path.join(TOOLS, f) for f in ("fxapi.py", "premiere_export.py", "premiere_check.py", "jobs.py", "api.py")]
        for f in py:
            with open(f, encoding="utf-8") as fh:
                self.assertLessEqual(sum(1 for _ in fh), 600, f)
        for f in glob.glob(os.path.join(TOOLS, "ui", "fx*.js")):
            with open(f, encoding="utf-8") as fh:
                self.assertLessEqual(sum(1 for _ in fh), 700, f)
        self.assertTrue(glob.glob(os.path.join(TOOLS, "ui", "fxpane.js")) and glob.glob(os.path.join(TOOLS, "ui", "fxparams.js")))

    def test_catalog_styles_are_valid_and_unknown_parts_refused(self):
        cat = catalog.by_id()
        styles = catalog.styles()
        self.assertGreaterEqual(len(styles), 3)
        good = styles["warm_cinematic"]
        for mutate in (lambda s: s["defaults"].append({"effect": "nope"}), lambda s: s["defaults"].append({"effect": "dissolve"}), lambda s: s["avoid"].append("nope"),
                       lambda s: s.update(transition_default="dust"), lambda s: s["defaults"].append({"effect": "vignette", "params": {"strength": 5}}), lambda s: s.pop("avoid")):
            bad = {k: (list(v) if isinstance(v, list) else v) for k, v in good.items()}
            mutate(bad)
            with self.assertRaises(ValueError):
                catalog.validate_style(bad, cat)

    def _style(self, **kw):
        s = dict(catalog.styles()["warm_cinematic"])
        s.update(kw)
        return s

    def test_style_requires_version_status(self):
        s = self._style()
        del s["version"]
        with self.assertRaisesRegex(ValueError, "version"):
            catalog.validate_style(s)

    def test_style_bad_status(self):
        with self.assertRaisesRegex(ValueError, "status"):
            catalog.validate_style(self._style(status="old"))

    def test_style_rules_path_must_exist(self):
        with self.assertRaisesRegex(ValueError, "rules"):
            catalog.validate_style(self._style(rules="no_such_file.md"))

    def test_retired_style_listed(self):
        path = os.path.join(catalog.STYLES_DIR, "zz_retired_tmp.json")
        s = self._style(id="zz_retired_tmp", status="retired")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(s, f)
        try:
            self.assertEqual(catalog.styles()["zz_retired_tmp"]["status"], "retired")
        finally:
            os.remove(path)

    def test_current_styles_pass_validate_style(self):
        for sid, s in catalog.styles().items():
            catalog.validate_style(s)
            self.assertEqual((s["version"], s["status"]), (1, "active"), sid)

    def test_glass_style_valid(self):
        s = catalog.styles()["submarine_glass_cards"]
        catalog.validate_style(s)
        self.assertEqual(s["rules"], "submarine_glass_cards.md")

    def test_glass_style_rules_sections(self):
        with open(os.path.join(catalog.STYLES_DIR, "submarine_glass_cards.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("## قانون‌ها", text)
        self.assertIn("## اشتباه‌ها", text)
        mistakes = text.split("## اشتباه‌ها")[1]
        for key in ("مختصات حدسی", "۴ تا ۱۳", "بریده شدن", "kenburns", "حباب", "لرزش آب",
                    "قبل از خواندن", "کارت روی سوژه", "Bold"):
            self.assertIn(key, mistakes)
    def test_recipe_styles_present(self):
        ids = {"recipe_a", "recipe_b", "recipe_c", "recipe_d", "recipe_e", "glass_talking_head"}
        styles = catalog.styles()
        self.assertTrue(ids <= set(styles))
        for sid in ids:
            catalog.validate_style(styles[sid])
            self.assertTrue(os.path.isfile(os.path.join(catalog.STYLES_DIR, styles[sid]["rules"])), sid)


if __name__ == "__main__":
    unittest.main()

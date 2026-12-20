# -*- coding: utf-8 -*-
"""R4: the AI skill file and the project styles agree with the catalog; the manifest lists every new file."""
import os, re, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
from fx import catalog, scene as S  # noqa: E402

ENGINE = os.path.dirname(K.TOOLS)
KIT = os.path.dirname(ENGINE)


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return f.read()


class SkillTests(unittest.TestCase):
    def test_skill_lists_every_effect_id(self):
        text = read(ENGINE, "fx", "SKILL.md")
        for eid in catalog.by_id():
            self.assertRegex(text, r"(?m)^- %s: " % eid, eid)

    def test_styles_validate_against_catalog(self):
        cat = catalog.by_id()
        self.assertTrue(catalog.styles())
        for sid, st in catalog.styles().items():
            self.assertTrue(st["title_fa"] and st["title_en"], sid)
            scene = S.empty_scene("IMG001")
            scene["effects"] = [dict(id="e%d" % (i + 1), effect=d["effect"], type=cat[d["effect"]]["type"], params=d["params"], start=0.0, end=None) for i, d in enumerate(st["defaults"])]
            S.validate(scene, cat)

    def test_style_defaults_reference_real_effects(self):
        cat = catalog.by_id()
        for sid, st in catalog.styles().items():
            for d in st["defaults"]:
                self.assertIn(d["effect"], cat, sid)
            self.assertIn(st["transition_default"], cat, sid)
            self.assertEqual(cat[st["transition_default"]]["category"], "transition")
            for a in st["avoid"]:
                self.assertIn(a, cat, sid)
                self.assertNotIn(a, [d["effect"] for d in st["defaults"]], "%s uses what it avoids" % sid)

    def test_skill_states_baked_live_rule(self):
        text = read(ENGINE, "fx", "SKILL.md")
        self.assertRegex(text, r"(?s)BAKED.*LIVE|LIVE.*BAKED")
        self.assertIn("When unsure: LIVE", text)
        self.assertIn("never write Python", text.replace("you never write Python", "never write Python"))

    def test_engine_manifest_lists_all_new_files(self):
        files = {l.strip() for l in read(KIT, "ENGINE.txt").splitlines() if l.strip() and not l.startswith("#")}
        want = ["engine/tools/fxapi.py", "engine/tools/ui/fxpane.js", "engine/tools/ui/fxparams.js", "engine/skills/ai/fx.md", "engine/fx/SKILL.md", "engine/fx/catalog.json"]
        for d, _, fs in os.walk(os.path.join(K.TOOLS, "fx")):
            want += [os.path.relpath(os.path.join(d, f), KIT).replace(os.sep, "/") for f in fs if f.endswith(".py")]
        want += ["engine/fx/styles/" + f for f in os.listdir(os.path.join(ENGINE, "fx", "styles")) if f.endswith(".json")]
        for w in want:
            self.assertIn(w, files, w)
            self.assertTrue(os.path.exists(os.path.join(KIT, *w.split("/"))), w)

    def test_ai_skill_file_exists_for_fx_job(self):
        text = read(ENGINE, "skills", "ai", "fx.md")
        self.assertIn("catalog", text)
        self.assertIsNotNone(re.search(r"transition_out", text))

    def test_kit_map_listed(self):
        files = {l.strip() for l in read(KIT, "ENGINE.txt").splitlines() if l.strip() and not l.startswith("#")}
        self.assertIn("engine/skills/kit-map.md", files)

    def test_kit_map_paths_exist(self):
        text = read(ENGINE, "skills", "kit-map.md")
        for p in re.findall(r"`(engine/[^`]*)`", text):
            if "*" in p:  # a glob like engine/skills/ai/*.md: its folder must exist
                p = os.path.dirname(p)
            self.assertTrue(os.path.exists(os.path.join(KIT, *p.strip("/").split("/"))), p)

    def test_kit_map_covers_catalog(self):
        text = read(ENGINE, "skills", "kit-map.md")
        rows = [l for l in text.splitlines() if l.startswith("| **")]
        self.assertEqual(len(rows), 3)
        seen = {}
        for r in rows:
            for eid in re.findall(r"`([a-z_]+)`", r.split("|")[2]):
                seen[eid] = seen.get(eid, 0) + 1
        for eid in catalog.by_id():
            self.assertEqual(seen.get(eid, 0), 1, "افکت %s باید دقیقاً در یک دستهٔ kit-map باشد" % eid)
    def test_ref_rule_text(self):
        text = read(ENGINE, "skills", "how-to-write-prompts-for-flow.md")
        self.assertNotIn("سقف ۱۰", text)
        self.assertIn("حداکثر ۵", text)

    def test_no_style_anchor_in_skills(self):
        base = os.path.join(ENGINE, "skills")
        for root, _, files in os.walk(base):
            for fn in files:
                if fn.endswith(".md"):
                    self.assertNotIn("STYLE_ANCHOR", read(root, fn), fn)


if __name__ == "__main__":
    unittest.main()

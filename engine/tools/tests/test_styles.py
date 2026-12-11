# -*- coding: utf-8 -*-
"""Unit tests of the picture styles: the «style:» key (parse + round-trip) and styles.py (resolve order, idempotent apply, reports). Files only in temp folders.
Run:  python -m unittest engine/tools/tests/test_styles.py"""
import os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import edits, story, styles  # noqa: E402

STORY = """=== scene-01 | غار | 0:00-0:10 ===
[IMG001]
style: watercolor
status: redo
[IMG002]
style: nope
[IMG003]
[IMG004]
style: flat-vector
"""
PROMPTS = """=== IMG001 ===
[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]
A cave.

=== IMG002 ===
A river.

=== IMG003 ===
[REFS TO ATTACH: CH_ALI]
A tree.

=== CH_ALI ===
A man.
"""


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8", newline="").write(text)


class Key(unittest.TestCase):
    def test_parse_and_roundtrip(self):
        ls = STORY.split("\n")
        ims = {i["id"]: i for sc in story.story_scenes(ls) for b in sc["blocks"] for i in b["images"]}
        self.assertEqual((ims["IMG001"]["style"], ims["IMG002"]["style"], ims["IMG003"]["style"]), ("watercolor", "nope", ""))
        self.assertEqual(ims["IMG001"]["status"], "redo")  # the key does not swallow its neighbours
        self.assertEqual(ims["IMG001"]["issues"] + ims["IMG004"]["issues"], [])
        edits.patch_image(ls, "IMG001", note="n")
        self.assertIn("style: watercolor", ls)  # untouched by another edit
        edits.patch_image(ls, "IMG003", style="cinematic")
        edits.patch_image(ls, "IMG002", style="")
        again = {i["id"]: i["style"] for sc in story.story_scenes(ls) for b in sc["blocks"] for i in b["images"]}
        self.assertEqual(again, {"IMG001": "watercolor", "IMG002": "", "IMG003": "cinematic", "IMG004": "flat-vector"})
        self.assertIn("style", edits.IMG_KEYS)


class Apply(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root, self.eng = os.path.join(self.t.name, "p"), os.path.join(self.t.name, "k")
        put(os.path.join(self.root, "scenario", "story.txt"), STORY)
        put(os.path.join(self.root, "prompts", "prompts.txt"), PROMPTS)
        put(os.path.join(self.eng, "styles", "watercolor.md"), "# watercolor\nKit watercolor.\n\n## Prompt\nKIT WATER\n\n## Notes\nnot in prompt\n")
        put(os.path.join(self.eng, "styles", "flat-vector.md"), "# f\n\n## Prompt\nKIT FLAT\n")
        self.pf = os.path.join(self.root, "prompts", "prompts.txt")

    def tearDown(self):
        self.t.cleanup()

    def run_apply(self, **kw):
        return styles.apply(self.root, self.eng, **kw)

    def text(self):
        return open(self.pf, encoding="utf-8").read()

    def test_order_project_then_kit_then_legacy(self):
        self.assertEqual(styles.resolve("watercolor", self.root, self.eng), ("KIT WATER", "kit"))
        put(os.path.join(self.root, "styles", "watercolor.md"), "## Prompt\nPROJECT WATER\n## Characters\nاصلی‌ها: علی، فرعی‌ها: …\n")
        self.assertEqual(styles.resolve("watercolor", self.root, self.eng), ("PROJECT WATER", "project"))  # the placeholder line is skipped
        self.assertEqual(styles.resolve("", self.root, self.eng)[0], "")  # no key, no old file
        put(os.path.join(self.root, "skills", "image-style-skill.txt"), "Old single style.\n")
        self.assertEqual(styles.resolve("", self.root, self.eng), ("Old single style.", "image-style-skill.txt"))
        self.assertEqual(styles.resolve("nope", self.root, self.eng)[0], "")  # a wrong name does not silently fall back
        self.assertEqual(styles.resolve("../x", self.root, self.eng)[1], "bad name")

    def test_apply_writes_header_after_refs_and_is_idempotent(self):
        put(os.path.join(self.root, "skills", "image-style-skill.txt"), "Old single style.\n")
        r = self.run_apply()
        self.assertEqual((r["changed"], r["no_prompt"]), (["IMG001", "IMG003"], ["IMG004"]))
        self.assertEqual(list(r["missing"]), ["IMG002"])
        t = self.text()
        self.assertIn("[REFS TO ATTACH: STYLE_ANCHOR| CH_ALI]\n[STYLE: watercolor]\nKIT WATER\n[/STYLE]\nA cave.", t)
        self.assertIn("[STYLE: image-style-skill]\nOld single style.\n[/STYLE]\nA tree.", t)
        self.assertIn("=== IMG002 ===\nA river.", t)  # missing style: block untouched
        self.assertIn("=== CH_ALI ===\nA man.", t)  # reference blocks are not pictures
        once = t
        r = self.run_apply()
        self.assertEqual((r["changed"], r["same"]), ([], ["IMG001", "IMG003"]))
        self.assertEqual(self.text(), once)
        self.assertEqual(once.count("[STYLE:"), 2)

    def test_changed_style_replaces_not_repeats(self):
        self.run_apply()
        put(os.path.join(self.root, "styles", "watercolor.md"), "## Prompt\nNEW TEXT\n")
        r = self.run_apply()
        self.assertEqual(r["changed"], ["IMG001"])
        t = self.text()
        self.assertEqual(t.count("[STYLE: watercolor]"), 1)
        self.assertIn("NEW TEXT", t)
        self.assertNotIn("KIT WATER", t)

    def test_dry_run_and_block_without_refs_line(self):
        before = self.text()
        self.assertEqual(self.run_apply(dry=True)["changed"], ["IMG001"])
        self.assertEqual(self.text(), before)
        put(os.path.join(self.root, "scenario", "story.txt"), STORY.replace("style: nope", "style: flat-vector"))
        self.run_apply()
        self.assertIn("=== IMG002 ===\n[STYLE: flat-vector]\nKIT FLAT\n[/STYLE]\nA river.", self.text())

    def test_starter_template_is_not_a_style_and_list_shows_sources(self):
        put(os.path.join(self.root, "styles", "example.md"), "# e\nnote\n## Prompt\nWrite the picture style here: one English paragraph.\n")
        self.assertEqual(styles.resolve("example", self.root, self.eng)[0], "")
        put(os.path.join(self.root, "styles", "watercolor.md"), "## Prompt\nP\n")
        got = {(s["name"], s["source"]): s["shadowed"] for s in styles.listing(self.root, self.eng)}
        self.assertTrue(got[("watercolor", "kit")] and not got[("watercolor", "project")])


if __name__ == "__main__":
    unittest.main()

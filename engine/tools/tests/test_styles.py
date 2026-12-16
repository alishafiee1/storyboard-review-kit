# -*- coding: utf-8 -*-
"""Unit tests of the picture styles: the «style:» key (parse + round-trip), the prefix put in front of a prompt only when it is copied or sent,
and that prompts.txt is never touched. Files only in temp folders.
Run:  python -m unittest discover -s engine/tools/tests -p "test_styles.py" -f"""
import json, os, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import batch, edits, flow_submit, flowname, imagegenapi, kitcore, picapi, story, styles  # noqa: E402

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
[REFS TO ATTACH: CH_ALI]
A cave.

=== IMG002 ===
A river.

=== IMG003 ===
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
        edits.patch_image(ls, "IMG003", style="flat-vector")
        self.assertIn("style: flat-vector", ls[ls.index("[IMG003]"):ls.index("[IMG004]")])


class Prefix(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.t.name, "p")
        self.eng = os.path.join(self.t.name, "k")
        put(os.path.join(self.root, "scenario", "story.txt"), STORY)
        put(os.path.join(self.root, "prompts", "prompts.txt"), PROMPTS)
        put(os.path.join(self.root, "kit-config.json"), json.dumps({"style_default": "flat-vector"}))
        put(os.path.join(self.eng, "styles", "watercolor.md"), "# w\n\n## Prompt\nWATER TEXT\n")
        put(os.path.join(self.eng, "styles", "flat-vector.md"), "# f\n\n## Prompt\nFLAT TEXT\n")
        self.saved = (kitcore.ROOT, kitcore.STORY, kitcore.PROMPTS, flowname.ROOT, batch.STORY, kitcore.ENGINE)

    def tearDown(self):
        kitcore.ROOT, kitcore.STORY, kitcore.PROMPTS, flowname.ROOT, batch.STORY, kitcore.ENGINE = self.saved
        self.t.cleanup()

    def use_project(self):
        """Point the modules that copy or send prompts at the temp project."""
        kitcore.ROOT = flowname.ROOT = self.root
        kitcore.ENGINE = self.eng
        kitcore.STORY = batch.STORY = os.path.join(self.root, "scenario", "story.txt")
        kitcore.PROMPTS = os.path.join(self.root, "prompts", "prompts.txt")

    def pre(self, id_):
        return styles.prefix_for(id_, self.root, self.eng)

    def test_prefix_picture_own_style(self):
        self.assertEqual(self.pre("IMG001"), "WATER TEXT\n\n")
        self.assertEqual(self.pre("IMG001_cave"), "WATER TEXT\n\n")  # the key of a prompt block may carry the slug

    def test_prefix_picture_default(self):
        self.assertEqual(self.pre("IMG003"), "FLAT TEXT\n\n")

    def test_prefix_reference(self):
        self.assertEqual(self.pre("CH_ALI"), "FLAT TEXT\n\n")

    def test_prompts_file_untouched(self):
        self.use_project()
        pf = os.path.join(self.root, "prompts", "prompts.txt")
        before = open(pf, "rb").read()
        r = batch.ids_text(["IMG001", "CH_ALI"])
        self.assertIn("=== IMG001 ===\n[REFS TO ATTACH: CH_ALI]\nWATER TEXT\n\nA cave.", r["text"])  # refs line first, then style, then the prompt
        self.assertIn("FLAT TEXT\n\nA man.", r["text"])
        self.assertIn("WATER TEXT", picapi.promptcopy({"ids": ["IMG001"]})["text"])
        self.assertEqual(open(pf, "rb").read(), before)
        self.assertNotIn(b"[STYLE", before)
        self.assertNotIn(b"[STYLE", open(pf, "rb").read())

    def test_flow_submit_text_starts_with_style(self):
        segs = flow_submit.segment_prompt("[REFS TO ATTACH: CH_ALI]\nA cave.", ["CH_ALI"], self.pre("IMG001"))
        self.assertEqual(segs[0]["type"], "text")
        self.assertTrue(segs[0]["value"].startswith("WATER TEXT"))
        self.assertNotIn("[REFS TO ATTACH", "".join(s["value"] for s in segs))
        self.assertEqual(flow_submit.segment_prompt("A cave.", [], ""), [{"type": "text", "value": "A cave."}])  # no style = as before

    def test_imagegen_item_starts_with_style(self):
        self.use_project()
        items, _ = imagegenapi.build_items(["IMG001"])
        self.assertTrue(items[0]["prompt"].startswith("WATER TEXT\n\n"))

    def test_no_style_no_prefix(self):
        os.remove(os.path.join(self.root, "kit-config.json"))
        with self.assertLogs("styles", level="WARNING") as cm:
            self.assertEqual(self.pre("IMG003"), "")
        self.assertIn("IMG003", cm.output[0])
        with self.assertLogs("styles", level="WARNING"):
            self.assertEqual(self.pre("IMG002"), "")  # «style: nope» names no file

    def test_starter_template_is_not_a_style_and_list_shows_sources(self):
        put(os.path.join(self.root, "styles", "flat-vector.md"), "# mine\n\n## Prompt\nMINE\n")
        put(os.path.join(self.eng, "styles", "blank.md"), "# b\n\n## Prompt\nWrite the picture style here.\n")
        self.assertEqual(self.pre("IMG003"), "MINE\n\n")  # the project style wins
        rows = {(s["name"], s["source"]): s for s in styles.listing(self.root, self.eng)}
        self.assertTrue(rows[("flat-vector", "kit")]["shadowed"])
        self.assertEqual(styles.resolve("blank", self.root, self.eng)[0], "")


if __name__ == "__main__":
    unittest.main()

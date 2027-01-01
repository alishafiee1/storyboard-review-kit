# -*- coding: utf-8 -*-
"""Card 052: styles stored in prompts.txt, consistent copying and sending, and the first save of a missing prompt."""
import json, os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import api, backups, batch, flow_state, flow_submit, flow_sync, flowname, imagegenapi, kitcore, media, picapi, promptstyle, settings, story  # noqa: E402
from kitcore import Conflict

STORY = """=== scene-01 | غار | 0:00-0:10 ===
[IMG001]
[IMG002]
style: flat-vector
[IMG003]
[IMG004]
"""
PROMPTS = """# prompts header

=== IMG001 ===
[REFS TO ATTACH: CH_ALI]
A cave.

Second paragraph.
[OUTPUT NAME: IMG001_cave]

=== IMG002 ===
A river.

=== IMG004 ===

=== CH_ALI ===
A man.
"""


class StoredStyles(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="srk-style-")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.pf = os.path.join(self.root, "prompts", "prompts.txt")
        self.sf = os.path.join(self.root, "scenario", "story.txt")
        self.put(self.pf, PROMPTS)
        self.put(self.sf, STORY)
        self.put(os.path.join(self.root, "kit-config.json"), "{}")
        patches = []
        for mod, names in (
            (kitcore, dict(ROOT=self.root, STORY=self.sf, PROMPTS=self.pf)),
            (api, dict(STORY=self.sf, PROMPTS=self.pf, REFS_FILE=os.path.join(self.root, "scenario", "reference.txt"))),
            (flowname, dict(ROOT=self.root)),
            (batch, dict(STORY=self.sf)),
            (media, dict(ROOT=self.root)),
            (settings, dict(ROOT=self.root, CFG=os.path.join(self.root, "kit-config.json"))),
        ):
            for k, v in names.items():
                patches.append(mock.patch.object(mod, k, v))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        import styles
        self.water = styles.resolve("watercolor")[0]
        self.flat = styles.resolve("flat-vector")[0]
        self.cine = styles.resolve("cinematic")[0]

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def read(self):
        with open(self.pf, encoding="utf-8") as f:
            return f.read()

    def prompts(self):
        return story.parse_prompts()

    def choose(self, name):
        return api.handle("/api/settings", {"style_default": name})

    def block(self, style):
        return "[STYLE START]\n" + style + "\n[STYLE END]\n\n"

    def test_write_replace_repeat_and_remove(self):
        self.choose("watercolor")
        p = self.prompts()
        self.assertTrue(p["IMG001"]["prompt"].startswith("[REFS TO ATTACH: CH_ALI]\n" + self.block(self.water) + "A cave."))
        self.assertEqual(p["IMG001"]["refs"], ["CH_ALI"])
        self.assertTrue(p["IMG002"]["prompt"].startswith(self.block(self.flat) + "A river."))
        self.assertEqual(p["IMG004"]["prompt"], "")
        self.assertIn(self.water, p["CH_ALI"]["prompt"])
        first = self.read()
        n = len(backups.list_backups())

        self.choose("watercolor")
        self.assertEqual(self.read(), first)
        self.assertEqual(len(backups.list_backups()), n)

        self.choose("cinematic")
        text = self.read()
        self.assertEqual(text.count("[STYLE START]"), 3)
        self.assertEqual(text.count("[STYLE END]"), 3)
        self.assertNotIn(self.water, text)
        self.assertIn(self.cine, self.prompts()["IMG001"]["prompt"])
        self.assertIn(self.flat, self.prompts()["IMG002"]["prompt"])

        self.choose("")
        self.assertNotIn("[STYLE START]", self.prompts()["IMG001"]["prompt"])
        self.assertEqual(promptstyle.extract(self.read())[1], PROMPTS)
        self.assertIn(self.flat, self.prompts()["IMG002"]["prompt"])

    def test_backup_and_history(self):
        self.choose("watercolor")
        saved = backups.list_backups()
        self.assertEqual(len(saved), 1)
        with open(os.path.join(self.root, ".kit", "backups", saved[0]["id"], "prompts", "prompts.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), PROMPTS)
        d = os.path.join(self.root, ".kit", "prompt-history")
        with open(os.path.join(d, "history.jsonl"), encoding="utf-8") as f:
            entry = json.loads(f.readline())
        self.assertEqual(entry["style"], "watercolor")
        with open(os.path.join(d, entry["snapshot"]), encoding="utf-8") as f:
            self.assertEqual(f.read(), PROMPTS)

        settings.save({"watch_downloads": False})
        self.assertEqual(len(backups.list_backups()), 1)

    def test_copy_and_send_have_one_style(self):
        original = self.prompts()
        # Before the style is written, both copy paths give the same style (existing projects).
        self.put(os.path.join(self.root, "kit-config.json"), json.dumps({"style_default": "watercolor"}))
        legacy = picapi.promptstylecopy({"id": "IMG001", "text": original["IMG001"]["prompt"]})["text"]
        self.assertEqual(legacy.count(self.water), 1)

        self.choose("watercolor")
        before = self.read()
        p = self.prompts()["IMG001"]["prompt"]
        single = picapi.promptstylecopy({"id": "IMG001", "text": p})["text"]
        self.assertEqual(single, legacy)
        many = batch.ids_text(["IMG001", "IMG002", "CH_ALI"])["text"]
        self.assertEqual(many.count(self.water), 2)
        self.assertEqual(many.count(self.flat), 1)
        self.assertIn("[REFS TO ATTACH: CH_ALI]\n" + self.water + "\n\nA cave.", many)

        items, _ = imagegenapi.build_items(["IMG001"])
        self.assertEqual(items[0]["prompt"].count(self.water), 1)
        self.assertEqual(items[0]["refs"], ["CH_ALI"])

        queue, _ = flow_sync.compute_queue(self.root)
        item = next(q for q in queue if q["output_name"] == "IMG001")
        segs = flow_submit.segment_prompt(item["raw_prompt"], item["refs"], item["style"])
        sent = "".join(s["value"] for s in segs if s["type"] == "text")
        self.assertEqual(sent.count(self.water), 1)
        self.assertNotIn("[STYLE", sent + single + many + items[0]["prompt"])
        self.assertEqual(self.read(), before)
        # Storing the style must not make Flow regenerate existing pictures.
        self.assertEqual(flow_state.compute_prompt_hash(p), flow_state.compute_prompt_hash(original["IMG001"]["prompt"]))

    def test_first_save_creates_prompt_and_second_save_works(self):
        self.choose("watercolor")
        r = api.handle("/api/prompt", {"id": "IMG003", "old": "", "new": "A tree."})
        self.assertEqual(r["prompt"], self.block(self.water) + "A tree.")
        self.assertEqual(self.read().count("=== IMG003 ==="), 1)
        r2 = api.handle("/api/prompt", {"id": "IMG003", "old": r["prompt"], "new": r["prompt"].replace("A tree.", "Two trees.")})
        self.assertEqual(r2["prompt"], self.block(self.water) + "Two trees.")
        self.assertIn("image-stale: yes", self.story_text())
        with self.assertRaises(Conflict):
            api.handle("/api/prompt", {"id": "IMG003", "old": "old text", "new": "other"})

    def story_text(self):
        with open(self.sf, encoding="utf-8") as f:
            return f.read()

    def test_first_save_without_file(self):
        shutil.rmtree(os.path.dirname(self.pf))
        r = api.handle("/api/prompt", {"id": "IMG003", "old": "", "new": "A tree."})
        self.assertEqual(r["prompt"], "A tree.")
        self.assertEqual(self.prompts()["IMG003"]["prompt"], "A tree.")

    def test_duplicates_and_broken_markers(self):
        dup = self.block("OLD") + self.block("OTHER") + "Body."
        self.assertEqual(promptstyle.apply(dup, "NEW"), self.block("NEW") + "Body.")
        self.choose("watercolor")
        before = self.read() + "\n=== IMG003 ===\n[STYLE START]\nBroken\n"
        self.put(self.pf, before)
        with self.assertRaises(ValueError):
            self.choose("cinematic")
        self.assertEqual(self.read(), before)
        self.assertEqual(settings.get()["style_default"], "watercolor")


if __name__ == "__main__":
    unittest.main()

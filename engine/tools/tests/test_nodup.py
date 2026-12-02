# -*- coding: utf-8 -*-
"""Guard for the owner-reported duplicate («adding an already used image adds its scenario/dialogue again»); NOT reproduced at API level.
These tests pass today and pin the rule: adding / assigning / moving / archiving / restoring a picture never duplicates say/en/act/fx/env
lines or `id:` lines, and a new slot holds only its marker plus pick:/title: lines. Temp project, no browser, no network."""
import collections, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import api, history, kitcore, media  # noqa: E402

CONTENT = re.compile(r"\s*(say|en|act|fx|env):")
PLACED = "images/scenes/b01/IMG001_hook_edfa6fe0.png"


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else data.encode())


class Base:
    FIXTURE = "story.txt"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-nodup-")
        self.story = os.path.join(self.tmp, "scenario", "story.txt")
        self.prompts = os.path.join(self.tmp, "scenario", "prompts.txt")
        write(self.story, open(os.path.join(HERE, "fixture", self.FIXTURE), "rb").read())
        write(self.prompts, "")
        for r in (PLACED, "inbox/x.png", "inbox/y.png"):
            write(os.path.join(self.tmp, *r.split("/")), b"x" + r.encode())
        ps = [mock.patch.object(media, "ROOT", self.tmp), mock.patch.object(media, "book_path", lambda b="story": self.story),
              mock.patch.object(api, "STORY", self.story), mock.patch.object(kitcore, "PROMPTS", self.prompts), mock.patch.object(kitcore, "ROOT", self.tmp),
              mock.patch.object(history, "ROOT", self.tmp), mock.patch.object(history, "DIR", os.path.join(self.tmp, ".kit", "history")),
              mock.patch.object(history, "UNDONE", os.path.join(self.tmp, ".kit", "undone")), mock.patch.object(history, "book_file", lambda b="story": self.story)]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.first = self.lines()
        self.scene = next(re.match(r"=== (scene-0[1-9])", l).group(1) for l in self.first if re.match(r"=== scene-0[1-9]", l))

    def lines(self):
        return open(self.story, encoding="utf-8").read().split("\n")

    def content(self, ls):
        return collections.Counter(l.strip() for l in ls if CONTENT.match(l))

    def check(self, before, allow_lost=(), allow_new_slot=None):
        after = self.lines()
        lost, gained = self.content(before) - self.content(after), self.content(after) - self.content(before)
        self.assertEqual(gained, collections.Counter(), "duplicated content")
        self.assertEqual(lost, collections.Counter(l.strip() for l in allow_lost), "content lost")
        ids = [l.strip() for l in after if l.strip().startswith("id:")]
        self.assertEqual([k for k, n in collections.Counter(ids).items() if n > 1], [], "duplicate id: line")
        if allow_new_slot:
            i = after.index("[%s]" % allow_new_slot)
            body = []
            for l in after[i + 1:]:
                if l.startswith("[IMG") or l.startswith("==="):
                    break
                if l.strip():
                    body.append(l.strip())
            self.assertTrue(all(re.match(r"(pick|title):", l) for l in body), body)
        return after

    def call(self, path, d):
        return api.handle(path, d)

    def block(self, iid):
        ls = self.lines()
        i = ls.index("[%s]" % iid)
        j = next((k for k in range(i + 1, len(ls)) if ls[k].startswith("[IMG") or ls[k].startswith("===")), len(ls))
        return ls[i + 1:j]

    def test_assign_copy_of_a_placed_file_to_a_new_slot(self):
        for k in ("scene", "after", "before"):
            before = self.lines()
            r = self.call("/api/assign", {"file": PLACED, k: self.scene if k == "scene" else "IMG002"})
            self.check(before, allow_new_slot=r["id"])

    def test_addimage_new_slot_and_unplaced_id(self):
        for d in ({"scene": self.scene}, {"after": "IMG001"}, {"before": "IMG002"}, {"scene": self.scene, "id": "IMG045"}, {"after": "IMG001", "id": "IMG046"}):
            before = self.lines()
            r = self.call("/api/addimage", d)
            self.check(before, allow_new_slot=r["id"])

    def test_move_keeps_the_same_lines(self):
        for d in ({"ids": ["IMG001"], "after": "IMG002"}, {"ids": ["IMG002"], "before": "IMG001"}, {"ids": ["IMG001"], "to_end_of_scene": "scene-02"}):
            before = self.lines()
            self.call("/api/move", d)
            self.check(before)

    def test_archive_then_add_loose_file_as_new_slot(self):
        before = self.lines()
        gone = [l for l in self.block("IMG001") if CONTENT.match(l)]
        self.call("/api/picarchive", {"id": "IMG001"})
        mid = self.check(before, allow_lost=gone)
        r = self.call("/api/assign", {"file": "inbox/x.png", "after": "IMG002"})
        self.check(mid, allow_new_slot=r["id"])
        self.assertEqual(self.content(self.lines()), self.content(mid))

    def test_archive_restore_once_and_second_restore_refused(self):
        before = self.lines()
        self.call("/api/picarchive", {"id": "IMG001"})
        self.call("/api/picrestore", {"id": "IMG001"})
        done = self.check(before)
        self.assertEqual(self.content(done), self.content(before))
        self.assertEqual(sum(l.strip() == "[IMG001]" for l in done), 1)
        with self.assertRaises(ValueError):
            self.call("/api/picrestore", {"id": "IMG001"})
        self.assertEqual(self.lines(), done)


class Modern(Base, unittest.TestCase):
    FIXTURE = "story.txt"


class Legacy(Base, unittest.TestCase):
    FIXTURE = "story-legacy.txt"


if __name__ == "__main__":
    unittest.main()

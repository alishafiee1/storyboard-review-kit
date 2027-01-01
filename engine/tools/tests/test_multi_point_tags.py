# -*- coding: utf-8 -*-
"""Card 055: several point tags per picture, compatible with the old single tag."""
import os, shutil, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import api, edits, review, story  # noqa: E402
from kitcore import Conflict

OLD = "0.4200 0.3100 فنجان | روی میز"
STORY = """=== scene-01 | غار | 0:00-0:10 ===
[IMG001]
status: ok
tag: """ + OLD + """
[IMG002]
"""


class MultiPointTags(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-points-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.path = os.path.join(self.tmp, "story.txt")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(STORY)
        p = mock.patch.object(api, "STORY", self.path)
        p.start()
        self.addCleanup(p.stop)

    def lines(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read().split("\n")

    def img(self, id_="IMG001"):
        return next(im for sc in story.story_scenes(self.lines()) for b in sc["blocks"] for im in b["images"] if im["id"] == id_)

    def add(self, name, id_="IMG001"):
        api.handle("/api/pointtag", dict(id=id_, add=True, x=0.6, y=0.7, name=name, text="توضیح"))

    def test_old_single_point_is_read(self):
        im = self.img()
        self.assertEqual(im["tag"], OLD)
        self.assertEqual(im["tags"], [OLD])
        self.assertEqual(self.img("IMG002")["tags"], [])

    def test_add_and_remove_individual_points(self):
        self.add("دوم")
        self.add("سوم")
        tags = self.img()["tags"]
        self.assertEqual(len(tags), 3)
        self.assertEqual(tags[0], OLD)
        self.assertEqual(self.img("IMG002")["tags"], [])

        ls = self.lines()
        edits.patch_image(ls, "IMG001", note="یادداشت")
        parsed = story.story_scenes(ls)[0]["blocks"][0]["images"][0]
        self.assertEqual(parsed["tags"], tags)

        fields = review.build_model({review.STORY_REL: "\n".join(self.lines())})["IMG001"]["fields"]
        self.assertEqual([fields["tag"], fields["tag 2"], fields["tag 3"]], tags)

        api.handle("/api/pointtag", dict(id="IMG001", clear=True, index=1, old=tags[1]))
        self.assertEqual(self.img()["tags"], [tags[0], tags[2]])
        with self.assertRaises(Conflict):
            api.handle("/api/pointtag", dict(id="IMG001", clear=True, index=1, old=tags[1]))
        self.assertEqual(self.img()["tags"], [tags[0], tags[2]])

        api.handle("/api/pointtag", dict(id="IMG001", clear=True, index=0, old=OLD))
        self.assertEqual(self.img()["tag"], tags[2])
        api.handle("/api/pointtag", dict(id="IMG001", clear=True, index=0))
        self.assertEqual(self.img()["tags"], [])
        self.assertEqual(self.img()["tag"], "")
        self.assertEqual(self.img()["status"], "ok")

    def test_invalid_addition_changes_nothing(self):
        before = self.lines()
        with self.assertRaises(ValueError):
            api.handle("/api/pointtag", dict(id="IMG001", add=True, x=2, y=0.5, name="بد"))
        self.assertEqual(self.lines(), before)


if __name__ == "__main__":
    unittest.main()

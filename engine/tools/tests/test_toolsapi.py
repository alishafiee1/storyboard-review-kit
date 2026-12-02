# -*- coding: utf-8 -*-
"""Unit tests of tools/toolsapi.py in a throw-away folder (nothing is really opened)."""
from unittest import mock
import os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import api  # noqa: E402,F401
import toolsapi  # noqa: E402


class ToolsApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._root = toolsapi.ROOT
        toolsapi.ROOT = self.tmp
        os.environ["STORYBOARD_NO_OPEN"] = "1"
        toolsapi.OPENED.clear()

    def tearDown(self):
        toolsapi.ROOT = self._root
        for k in ("STORYBOARD_NO_OPEN", "STORYBOARD_UPDATE_SCRIPT"):
            os.environ.pop(k, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def put(self, rel, data="x"):
        p = os.path.join(self.tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write(data)

    def test_folders(self):
        for t, rel in (("images", "images"), ("audio", "audio"), ("voices", "voices"), ("inbox", "inbox"), ("docs", "docs")):
            r = toolsapi.open_route({"target": t})
            self.assertEqual(r, {"ok": True, "path": rel})
            self.assertTrue(os.path.isdir(os.path.join(self.tmp, rel)))
            self.assertEqual(toolsapi.OPENED[-1], os.path.join(self.tmp, rel))
        toolsapi.open_route({"target": "project"})
        self.assertEqual(toolsapi.OPENED[-1], self.tmp)

    def test_files(self):
        with self.assertRaises(ValueError):
            toolsapi.open_route({"target": "scenario"})
        self.put("scenario/story.txt")
        self.put("prompts/prompts.txt")
        r = toolsapi.open_route({"target": "scenario"})
        self.assertEqual(r["path"], "scenario/story.txt")
        self.assertEqual(toolsapi.OPENED[-1], os.path.join(self.tmp, "scenario", "story.txt"))
        toolsapi.open_route({"target": "prompts"})
        with self.assertRaises(ValueError):
            toolsapi.open_route({"target": "reference"})

    def test_bad_targets(self):
        for t in ("nope", "../x", "/etc", os.path.join(self.tmp, "images"), None, ""):
            with self.assertRaises(ValueError):
                toolsapi.open_route({"target": t})
        self.assertEqual(toolsapi.OPENED, [])

    def stub(self, text):
        p = os.path.join(self.tmp, "stub.py")
        with open(p, "w") as f:
            f.write("print(%r)\n" % text)
        os.environ["STORYBOARD_UPDATE_SCRIPT"] = p

    def test_update_check(self):
        rel = {"version": "2.9.0", "tag": "v2.9.0", "zip_url": "x", "source": "release"}
        with mock.patch.dict(os.environ, {"STORYBOARD_UPDATE_CHECK": "force"}), mock.patch("settings.version", return_value="2.8.0"):
            with mock.patch.object(toolsapi.update, "latest_release", return_value=rel):
                self.assertEqual(toolsapi.api_update({"check": True}), {"installed": "2.8.0", "latest": "2.9.0", "up_to_date": False})
            toolsapi.CACHE.update(at=0.0, latest=None, source=None)
            with mock.patch.object(toolsapi.update, "latest_release", return_value=None):
                with self.assertRaises(ValueError):
                    toolsapi.api_update({"check": True})

    def test_update_apply(self):
        eng = os.path.join(self.tmp, "engine")
        os.makedirs(eng)
        self._eng = toolsapi.ENGINE
        toolsapi.ENGINE = eng
        try:
            mark = os.path.join(eng, "mark.txt")
            open(mark, "w").write("a")
            p = os.path.join(self.tmp, "stub.py")
            with open(p, "w") as f:
                f.write("open(%r, 'w').write('b')\nprint('Updated 2.8.0 -> 2.9.0: a, b')\n" % mark)
            os.environ["STORYBOARD_UPDATE_SCRIPT"] = p
            r = toolsapi.api_update({"apply": True})
            self.assertTrue(r["ok"] and r["restart"] and r["changed"])
            self.stub("Das ist schon aktuell (2.8.0).")  # other language, nothing changes
            r = toolsapi.api_update({"apply": True})
            self.assertTrue(r["ok"])
            self.assertFalse(r["restart"] or r["changed"])
        finally:
            toolsapi.ENGINE = self._eng


if __name__ == "__main__":
    unittest.main()

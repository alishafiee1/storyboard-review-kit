# -*- coding: utf-8 -*-
"""Unit tests of tools/imagegen + tools/imagegenapi.py + settings.save {service}."""
import os, shutil, sys, tempfile, unittest

os.environ["STORYBOARD_IMAGEGEN_MOCK"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import kitcore  # noqa: E402
import api  # noqa: E402
import imagegen  # noqa: E402
import imagegenapi  # noqa: E402
import settings  # noqa: E402
import flowname  # noqa: E402
from imagegen.base import Provider  # noqa: E402

STORY = """=== scene-00 | Thumb | 0:00-0:01 ===
[IMG000]
=== scene-01 | One | 0:00-0:10 ===
[IMG001]
[IMG002]
[IMG003]
"""
PROMPTS = """=== IMG001_cave ===
a cave

=== IMG002 ===
a hill
"""


class Fake(Provider):
    name, label, key_env = "fakekey", "Fake", "FAKE_API_KEY"


class ImageGen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        if "mock" not in imagegen.PROVIDERS:  # another test module may have imported imagegen before the env switch was set
            imagegen.PROVIDERS["mock"] = imagegen.MockProvider()
            self.addCleanup(imagegen.PROVIDERS.pop, "mock", None)
        self.saved = (kitcore.ROOT, kitcore.STORY, getattr(kitcore, "PROMPTS", None), settings.ENV, settings.CFG, flowname.ROOT)
        os.makedirs(os.path.join(self.tmp, "prompts"))
        kitcore.ROOT = flowname.ROOT = self.tmp
        kitcore.STORY = os.path.join(self.tmp, "story.txt")
        kitcore.PROMPTS = os.path.join(self.tmp, "prompts", "prompts.txt")
        settings.ENV, settings.CFG = os.path.join(self.tmp, ".env"), os.path.join(self.tmp, "kit-config.json")
        open(kitcore.STORY, "w", encoding="utf-8").write(STORY)
        open(kitcore.PROMPTS, "w", encoding="utf-8").write(PROMPTS)
        imagegen.PROVIDERS["fakekey"] = Fake()
        imagegen.get("mock").calls.clear()

    def tearDown(self):
        kitcore.ROOT, kitcore.STORY, kitcore.PROMPTS, settings.ENV, settings.CFG, flowname.ROOT = self.saved
        imagegen.PROVIDERS.pop("fakekey", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_registry(self):
        names = [p["name"] for p in imagegen.list()]
        self.assertIn("flow", names)
        self.assertIn("mock", names)
        self.assertEqual(set(imagegen.list()[0]), {"name", "label", "key_env", "ready", "note"})

    def test_count_only_and_validation(self):
        r = api.ROUTES["/api/imagegen/start"]({"ids": ["IMG001", "IMG003"], "count_only": True})
        self.assertEqual((r["count"], r["missing_prompt"]), (1, ["IMG003"]))
        self.assertIn("est_usd", r)
        r = api.ROUTES["/api/imagegen/start"]({"ids": ["IMG001", "IMG002"], "count_only": True, "provider": "openrouter"})
        self.assertEqual((r["est_usd"], r["label"]), (0.01, "OpenRouter"))
        for bad in (["IMG000"], ["IMG099"], ["x"], []):
            with self.assertRaises(ValueError):
                api.ROUTES["/api/imagegen/start"]({"ids": bad, "count_only": True})

    def test_openrouter_provider(self):
        import time
        os.environ["STORYBOARD_AI_MOCK"] = "1"
        self.addCleanup(os.environ.pop, "STORYBOARD_AI_MOCK", None)
        os.environ.pop("OPENROUTER_API_KEY", None)
        p = imagegen.get("openrouter")
        self.assertEqual(p.ready(self.tmp)[0], False)
        open(os.path.join(self.tmp, ".env"), "w").write("OPENROUTER_API_KEY=abc\n")
        self.assertEqual(p.ready(self.tmp)[0], True)
        items = [dict(id="IMG001", output_name="IMG001_cave", prompt="a cave", refs=[])]
        for n in (1, 2):
            p.start(self.tmp, items)
            for _ in range(100):
                st = p.status()
                if st["state"] != "running":
                    break
                time.sleep(0.05)
            self.assertEqual((st["state"], st["done"], len(st["files"])), ("done", 1, 1))
        names = os.listdir(os.path.join(self.tmp, "inbox"))
        self.assertEqual(len(names), 2)  # never overwritten
        self.assertTrue(all(n.startswith("IMG001_cave_") and n.endswith(".png") for n in names))
        self.assertEqual(open(os.path.join(self.tmp, "inbox", names[0]), "rb").read()[:4], b"\x89PNG")
        self.assertEqual(imagegenapi.providers()["providers"][-1].get("cost_per_image") is not None, True)

    def test_start_mock_records_items(self):
        r = api.ROUTES["/api/imagegen/start"]({"ids": ["IMG001", "IMG002"], "provider": "mock"})
        self.assertEqual((r["ok"], r["provider"], r["count"]), (True, "mock", 2))
        items = imagegen.get("mock").calls[-1]
        self.assertEqual([i["output_name"] for i in items], ["IMG001_cave", "IMG002"])
        self.assertEqual(items[0]["prompt"], "a cave")

    def test_not_ready_refused(self):
        with self.assertRaises(ValueError):
            api.ROUTES["/api/imagegen/start"]({"ids": ["IMG001"], "provider": "fakekey"})

    def test_service_key_and_default(self):
        settings.save({"key": "abcdefgh12345", "service": "fakekey"})
        self.assertIn("FAKE_API_KEY=abcdefgh12345", open(settings.ENV, encoding="utf-8").read())
        self.assertNotIn("OPENROUTER", open(settings.ENV, encoding="utf-8").read())
        self.assertTrue(next(p for p in imagegen.list() if p["name"] == "fakekey")["ready"])
        with self.assertRaises(ValueError):
            settings.save({"key": "abcdefgh12345", "service": "nope"})
        settings.save({"image_provider": "mock"})
        self.assertEqual(imagegenapi.default_name(), "mock")
        self.assertNotIn("abcdefgh12345", str(settings.get()))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""The local server never hands out the key file, .kit/ or its own sources — not under another name of the same file either."""
import os, sys, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run  # noqa: E402  (Proj: a temp project with its server; playwright is not needed)


class Hidden(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proj = run.Proj()
        root = cls.proj.root
        with open(os.path.join(root, ".env"), "w") as f:
            f.write("OPENROUTER_API_KEY=test-only-value\n")
        os.makedirs(os.path.join(root, ".kit"), exist_ok=True)
        with open(os.path.join(root, ".kit", "ai.json"), "w") as f:
            f.write("{}")
        alias = os.path.join(root, "alias")
        try:
            os.symlink(os.path.join(root, ".kit"), alias, target_is_directory=True)
        except OSError:  # Windows without the symlink right
            import _winapi
            _winapi.CreateJunction(os.path.join(root, ".kit"), alias)

    @classmethod
    def tearDownClass(cls):
        os.rmdir(os.path.join(cls.proj.root, "alias")) if os.name == "nt" else os.remove(os.path.join(cls.proj.root, "alias"))
        cls.proj.close()

    def status(self, path, method="GET"):
        try:
            with urllib.request.urlopen(urllib.request.Request(self.proj.url + path, method=method), timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_hidden_files_stay_hidden(self):
        for p in ("/.env", "/.kit/ai.json", "/engine/tools/api.py", "/alias/ai.json", "/ENV~1", "/KIT~1/ai.json"):
            for m in ("GET", "HEAD"):
                self.assertEqual(self.status(p, m), 404, m + " " + p)

    def test_no_folder_listing(self):
        for p in ("/scenario/", "/images/"):
            self.assertEqual(self.status(p), 404, p)

    def test_project_files_are_still_served(self):
        for p in ("/review.html", "/scenario/story.txt", "/images/scenes/IMG001_start.png", "/tools/ui/main.js"):
            self.assertEqual(self.status(p), 200, p)


if __name__ == "__main__":
    unittest.main()

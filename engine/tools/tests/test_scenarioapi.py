# -*- coding: utf-8 -*-
"""Scenario upload through a real server on a throw-away project: replace + backup + undo, inbox, empty, size limits."""
import json, os, shutil, signal, sys, tempfile, time, unittest, urllib.error, urllib.request, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from run import build_project  # noqa: E402
from test_multiserve import free_base  # noqa: E402


class ScenarioUpload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-scen-")
        self.root = os.path.join(self.tmp, "p0")
        os.makedirs(self.root)
        build_project(self.root)
        env = {k: v for k, v in os.environ.items() if k != "PORT"}
        env.update(SRK_PORT_BASE=str(free_base()), IDLE_SECONDS="30", STORYBOARD_NO_WATCH="1", STORYBOARD_NO_OPEN="1", STORYBOARD_HOME=os.path.join(self.tmp, "home"), PYTHONIOENCODING="utf-8")
        self.proc = subprocess.Popen([sys.executable, os.path.join(self.root, "engine", "tools", "serve.py")], cwd=self.root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.story = os.path.join(self.root, "scenario", "story.txt")
        for _ in range(150):
            try:
                self.port = json.load(open(os.path.join(self.root, ".kit", "server.json")))["port"]
                break
            except Exception:
                time.sleep(0.1)
        else:
            self.fail("no server")

    def tearDown(self):
        try:
            os.kill(json.load(open(os.path.join(self.root, ".kit", "server.json")))["pid"], signal.SIGTERM)
        except Exception:
            pass
        self.proc.kill()
        self.proc.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, path, body):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def valid(self, pad=0):
        t = open(self.story, encoding="utf-8").read().replace("شروع", "آغاز تازه", 1)
        return t + ("\n" + "# " + "x" * 100) * (pad // 100) if pad else t

    def test_valid_replaces_and_undo(self):
        old = open(self.story, "rb").read()
        c, r = self.call("/api/scenario/upload", {"name": "../my story.txt", "text": self.valid()})
        self.assertEqual((c, r["kind"]), (200, "confirm"))
        self.assertEqual(open(self.story, "rb").read(), old)
        c, r = self.call("/api/scenario/upload", {"name": "../my story.txt", "text": self.valid(), "replace": True})
        self.assertEqual((c, r["kind"]), (200, "story"))
        self.assertGreaterEqual(r["scenes"], 1)
        self.assertIn("آغاز تازه", open(self.story, encoding="utf-8").read())
        self.assertTrue(os.path.isdir(os.path.join(self.root, ".kit", "backups", r["backup"])))
        c, _ = self.call("/api/undo", {})
        self.assertEqual(c, 200)
        self.assertEqual(open(self.story, "rb").read(), old)

    def test_invalid_goes_to_inbox(self):
        old = open(self.story, "rb").read()
        c, r = self.call("/api/scenario/upload", {"name": "a/b\\script?.txt", "text": "hello world\nline two"})
        self.assertEqual((c, r["kind"]), (200, "inbox"))
        self.assertTrue(r["path"].startswith("inbox/") and r["path"].endswith("_script.txt"), r["path"])
        self.assertEqual(open(os.path.join(self.root, *r["path"].split("/")), encoding="utf-8").read(), "hello world\nline two")
        self.assertEqual(open(self.story, "rb").read(), old)

    def test_empty_refused(self):
        c, r = self.call("/api/scenario/upload", {"name": "x.txt", "text": "  \n"})
        self.assertEqual(c, 400)
        self.assertIn("خالی", r["error"])

    def test_size_limits(self):
        c, r = self.call("/api/scenario/upload", {"name": "big.txt", "text": self.valid(300000), "replace": True})
        self.assertEqual((c, r.get("kind")), (200, "story"))
        c, _ = self.call("/api/settings", {"pad": "x" * 300000})
        self.assertEqual(c, 400)


if __name__ == "__main__":
    unittest.main()

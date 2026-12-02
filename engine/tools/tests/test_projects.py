# -*- coding: utf-8 -*-
"""Recent projects, new project, open project (second server on another port)."""
import json, os, shutil, signal, sys, tempfile, time, unittest, urllib.request, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
from run import build_project  # noqa: E402
from test_multiserve import free_base  # noqa: E402


class Projects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-proj-")
        self.home = os.path.join(self.tmp, "home")
        self.roots = []
        env = {k: v for k, v in os.environ.items() if k != "PORT"}
        env.update(SRK_PORT_BASE=str(free_base()), IDLE_SECONDS="30", STORYBOARD_NO_WATCH="1", STORYBOARD_NO_OPEN="1", STORYBOARD_HOME=self.home, PYTHONIOENCODING="utf-8")
        self.env = env
        os.environ["STORYBOARD_HOME"] = self.home
        self.root = os.path.join(self.tmp, "p0")
        os.makedirs(self.root)
        build_project(self.root)
        self.roots.append(self.root)
        self.proc = subprocess.Popen([sys.executable, os.path.join(self.root, "engine", "tools", "serve.py")], cwd=self.root, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.port = self.wait_port(self.root)
        os.environ.update({k: env[k] for k in ("SRK_PORT_BASE", "IDLE_SECONDS", "STORYBOARD_NO_WATCH", "STORYBOARD_NO_OPEN")})

    def tearDown(self):
        for r in self.roots:
            try:
                os.kill(json.load(open(os.path.join(r, ".kit", "server.json")))["pid"], signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)
            except Exception:
                pass
        self.proc.kill()
        self.proc.wait()
        for k in ("STORYBOARD_HOME", "SRK_PORT_BASE", "IDLE_SECONDS", "STORYBOARD_NO_WATCH", "STORYBOARD_NO_OPEN"):
            os.environ.pop(k, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def wait_port(self, root):
        for _ in range(150):
            try:
                return json.load(open(os.path.join(root, ".kit", "server.json")))["port"]
            except Exception:
                time.sleep(0.1)
        self.fail("no server")

    def call(self, path, body=None, port=None):
        url = "http://127.0.0.1:%d%s" % (port or self.port, path)
        req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            return 200, json.load(urllib.request.urlopen(req, timeout=30))
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_flow(self):
        c, r = self.call("/api/projects")
        self.assertEqual(c, 200)
        self.assertEqual(os.path.realpath(r["current"]), os.path.realpath(self.root))
        self.assertTrue(r["items"][0]["current"])
        for bad in ("", "a/b", "a:b", "..", ".", "x" * 61, "a?"):
            self.assertNotEqual(self.call("/api/projects/new", {"parent": self.tmp, "name": bad})[0], 200, bad)
        self.assertNotEqual(self.call("/api/projects/new", {"parent": os.path.join(self.tmp, "nope"), "name": "q"})[0], 200)
        c, r = self.call("/api/projects/new", {"parent": self.tmp, "name": "newone"})
        self.assertEqual(c, 200, r)
        new = r["path"]
        self.roots.append(new)
        for f in ("engine/tools/serve.py", "scenario/story.txt", "click-for-review.bat"):
            self.assertTrue(os.path.exists(os.path.join(new, f)), f)
        self.assertFalse(os.path.exists(os.path.join(new, "engine", "tools", "tests")))
        self.assertNotEqual(self.call("/api/projects/new", {"parent": self.tmp, "name": "p0"})[0], 200)
        c, r = self.call("/api/projects/open", {"path": new})
        self.assertEqual(c, 200, r)
        self.assertNotEqual(r["port"], self.port)
        who = json.load(urllib.request.urlopen("http://127.0.0.1:%d/api/whoami" % r["port"], timeout=3))
        self.assertEqual(os.path.realpath(who["root"]), os.path.realpath(new))
        c, r2 = self.call("/api/projects/open", {"path": new})
        self.assertEqual(r2["port"], r["port"])
        c, r3 = self.call("/api/projects/open", {"path": self.root})
        self.assertTrue(r3.get("same"))
        empty = os.path.join(self.tmp, "plain")
        os.makedirs(empty)
        self.assertNotEqual(self.call("/api/projects/open", {"path": empty})[0], 200)
        self.assertTrue(any(os.path.realpath(i["path"]) == os.path.realpath(new) for i in self.call("/api/projects")[1]["items"]))
        self.assertEqual(self.call("/api/projects/forget", {"path": new})[0], 200)
        self.assertFalse(any(os.path.realpath(i["path"]) == os.path.realpath(new) for i in self.call("/api/projects")[1]["items"]))

    def test_reserved_and_cleanup(self):
        for bad in ("CON", "nul.txt", "com1", "Lpt9.x", "abc ", "abc."):
            self.assertNotEqual(self.call("/api/projects/new", {"parent": self.tmp, "name": bad})[0], 200, bad)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, bad)))
        import projects
        orig = projects._copy_engine
        def boom(target):
            os.makedirs(os.path.join(target, "x"))
            raise OSError("boom")
        projects._copy_engine = boom
        try:
            with self.assertRaises(ValueError):
                projects.api_new({"parent": self.tmp, "name": "willfail"})
        finally:
            projects._copy_engine = orig
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "willfail")))
        with self.assertRaises(ValueError):
            projects.api_new({"parent": os.path.join(projects.ENGINE, "tools"), "name": "inside"})

    def test_open_child_crash(self):
        bad = os.path.join(self.tmp, "crashy")
        os.makedirs(os.path.join(bad, "engine", "tools"))
        with open(os.path.join(bad, "engine", "tools", "serve.py"), "w") as fh:
            fh.write("raise RuntimeError('kaboom-at-import')\n")
        t0 = time.time()
        c, r = self.call("/api/projects/open", {"path": bad})
        self.assertNotEqual(c, 200)
        self.assertLess(time.time() - t0, 10)
        self.assertIn("kaboom", json.dumps(r, ensure_ascii=False))

    def test_child_env(self):
        import projects
        saved = {k: os.environ.pop(k, None) for k in ("STORYBOARD_NO_OPEN", "PORT")}
        try:
            os.environ["PORT"] = "1"
            e = projects.child_env()
            self.assertNotIn("STORYBOARD_NO_OPEN", e)
            self.assertNotIn("PORT", e)
            os.environ["STORYBOARD_NO_OPEN"] = "1"
            self.assertEqual(projects.child_env().get("STORYBOARD_NO_OPEN"), "1")
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()

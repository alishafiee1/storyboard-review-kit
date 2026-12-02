# -*- coding: utf-8 -*-
"""The engine/ layout: project root resolution (new and legacy), static files from engine/, ENGINE.txt and VERSION."""
import os, shutil, subprocess, sys, tempfile, unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ENG = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(ENG)
CODE = "import sys; sys.path.insert(0,%r); import kitcore; print(kitcore.ROOT)"
IGN = shutil.ignore_patterns("tests", "__pycache__")


def real(p):
    return os.path.realpath(p)


class Roots(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-layout-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def root_of(self, root, rel):
        r = subprocess.run([sys.executable, "-c", CODE % rel], cwd=root, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr[-500:])
        return r.stdout.strip()

    def test_new_layout(self):
        shutil.copytree(ENG, os.path.join(self.tmp, "engine"), ignore=IGN)
        self.assertEqual(real(self.root_of(self.tmp, "engine/tools")), real(self.tmp))

    def test_legacy_layout(self):
        shutil.copytree(os.path.join(ENG, "tools"), os.path.join(self.tmp, "tools"), ignore=IGN)
        self.assertEqual(real(self.root_of(self.tmp, "tools")), real(self.tmp))


class Serving(unittest.TestCase):
    def test_static_files_come_from_engine(self):
        from run import build_project
        tmp = tempfile.mkdtemp(prefix="srk-layout-")
        proc = None
        try:
            build_project(tmp)
            s = socket_free()
            env = dict(os.environ, PORT=str(s), IDLE_SECONDS="3600", STORYBOARD_NO_WATCH="1", PYTHONIOENCODING="utf-8")
            proc = subprocess.Popen([sys.executable, os.path.join(tmp, "engine", "tools", "serve.py")], cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            base = "http://127.0.0.1:%d" % s
            import time
            for _ in range(60):
                try:
                    urllib.request.urlopen(base + "/api/ping", timeout=1)
                    break
                except Exception:
                    time.sleep(0.2)
            for p in ("/review.html", "/tools/ui/main.js"):
                self.assertEqual(urllib.request.urlopen(base + p, timeout=5).status, 200, p)
            for p in ("/tools/serve.py", "/engine/tools/serve.py"):
                with self.assertRaises(urllib.error.HTTPError) as c:
                    urllib.request.urlopen(base + p, timeout=5)
                self.assertEqual(c.exception.code, 404, p)
        finally:
            if proc:
                proc.kill()
                proc.wait()
            shutil.rmtree(tmp, ignore_errors=True)


def socket_free():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Manifest(unittest.TestCase):
    def test_every_listed_file_exists(self):
        for l in open(os.path.join(REPO, "ENGINE.txt"), encoding="utf-8").read().splitlines():
            if l.strip() and not l.startswith("#"):
                self.assertTrue(os.path.exists(os.path.join(REPO, *l.strip().split("/"))), l)

    def test_versions_match(self):
        a = open(os.path.join(REPO, "VERSION"), encoding="utf-8").read().strip()
        b = open(os.path.join(ENG, "VERSION"), encoding="utf-8").read().strip()
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()

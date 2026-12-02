# -*- coding: utf-8 -*-
"""engine/tools/layout.py: tidy an old project into the engine/ layout, with undo."""
import http.server, json, os, shutil, sys, tempfile, threading, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ENG, "tools"))
import layout  # noqa: E402

IGN = shutil.ignore_patterns("tests", "__pycache__")


def tree(root, skip=(".engine-backup",)):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in skip and x != "__pycache__"]
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, root)] = fh.read()
    return out


def write(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as fh:
        fh.write(data)


class Layout(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="srk-tidy-")
        shutil.copytree(ENG, os.path.join(self.root, "engine"), ignore=IGN)
        shutil.copy2(os.path.join(os.path.dirname(ENG), "ENGINE.txt"), self.root)
        for rel in layout.legacy_files(self.root):
            shutil.copy2(os.path.join(self.root, "engine", *rel.split("/")), os.path.join(self.root, *rel.split("/"))) \
                if os.path.isdir(os.path.dirname(os.path.join(self.root, *rel.split("/")))) else (
                os.makedirs(os.path.dirname(os.path.join(self.root, *rel.split("/")))),
                shutil.copy2(os.path.join(self.root, "engine", *rel.split("/")), os.path.join(self.root, *rel.split("/"))))
        write(self.root, "click-for-review.bat", b"@echo off\n")
        write(self.root, "scenario/story.txt", "داستان\n".encode("utf-8"))
        write(self.root, "images/scenes/1.png", b"\x89PNG data")
        write(self.root, "tools/my_script.py", b"print('mine')\n")
        write(self.root, "skills/project-scripts.md", b"# mine\n")
        write(self.root, ".env", b"X=1\n")
        self.srv = None

    def tearDown(self):
        if self.srv:
            self.srv.shutdown()
        shutil.rmtree(self.root, ignore_errors=True)

    def test_dry_run(self):
        before = tree(self.root)
        self.assertGreater(layout.plan(self.root)["count"], 20)
        self.assertEqual(layout.main(["--root", self.root]), 0)
        self.assertEqual(tree(self.root), before)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".engine-backup")))

    def test_apply_and_undo(self):
        before = tree(self.root)
        legacy = layout.plan(self.root)["files"]
        r = layout.apply(self.root)
        self.assertTrue(r["ok"], r["msg"])
        self.assertEqual(r["count"], len(legacy))
        after = tree(self.root)
        for rel in legacy:
            self.assertNotIn(os.path.normpath(rel), after)
        for rel in ("tools/my_script.py", "skills/project-scripts.md", ".env", "scenario/story.txt", "click-for-review.bat"):
            self.assertEqual(after[os.path.normpath(rel)], before[os.path.normpath(rel)])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "engine", "tools", "serve.py")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "tools", "ui")))
        self.assertEqual(layout.apply(self.root)["count"], 0)  # already tidy: no-op
        u = layout.undo(self.root)
        self.assertTrue(u["ok"], u["msg"])
        self.assertEqual(tree(self.root), before)
        self.assertEqual(layout.undo(self.root)["code"], 1)

    def test_undo_refuses_differing(self):
        layout.apply(self.root)
        write(self.root, "review.html", b"changed")
        self.assertEqual(layout.undo(self.root)["code"], 2)
        self.assertTrue(layout.undo(self.root, force=True)["ok"])

    def test_live_server(self):
        root = self.root

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(s):
                b = json.dumps({"root": root}).encode()
                s.send_response(200)
                s.end_headers()
                s.wfile.write(b)

            def log_message(s, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        write(self.root, ".kit/server.json", json.dumps({"port": self.srv.server_address[1]}).encode())
        before = tree(self.root)
        self.assertEqual(layout.apply(self.root)["code"], 3)
        self.assertEqual(tree(self.root), before)
        write(self.root, ".kit/server.json", b'{"port": 1}')  # stale: fine
        self.assertTrue(layout.apply(self.root)["ok"])

    def _serve(self, body, status=200):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(s):
                s.send_response(status)
                s.end_headers()
                s.wfile.write(body)

            def log_message(s, *a):
                pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        write(self.root, ".kit/server.json", json.dumps({"port": self.srv.server_address[1]}).encode())

    def test_live_any_answer_but_other_root(self):
        self._serve(b"nope", 404)
        self.assertTrue(layout.live_server(self.root))
        self.srv.shutdown(); self._serve(b"{}")
        self.assertTrue(layout.live_server(self.root))
        self.srv.shutdown(); self._serve(json.dumps({"root": self.root + "-other"}).encode())
        self.assertFalse(layout.live_server(self.root))

    def test_undo_refuses_live(self):
        self.assertTrue(layout.apply(self.root)["ok"])
        self._serve(b"{}")
        self.assertEqual(layout.undo(self.root)["code"], 3)

    def test_no_engine_copy_is_kept(self):
        os.remove(os.path.join(self.root, "engine", "review.html"))
        pl = layout.plan(self.root)
        self.assertIn("review.html", pl["kept"])
        self.assertTrue(layout.apply(self.root)["ok"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "review.html")))

    def test_delete_failure_rolls_back(self):
        before = tree(self.root)
        real, n = os.remove, [0]

        def bad(p, *a, **k):
            n[0] += 1
            if n[0] == 3:
                raise PermissionError("locked")
            return real(p, *a, **k)
        os.remove = bad
        try:
            r = layout.apply(self.root)
        finally:
            os.remove = real
        self.assertEqual(r["code"], 4)
        self.assertIn("PermissionError", r["msg"])
        self.assertEqual(tree(self.root), before)

    def test_pycache_next_to_kept_script_stays(self):
        write(self.root, "tools/__pycache__/x.pyc", b"1")
        self.assertTrue(layout.apply(self.root)["ok"])
        self.assertTrue(os.path.isfile(os.path.join(self.root, "tools", "__pycache__", "x.pyc")))


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""update.py: versions, releases, fetch, release build, old-layout and new-layout updates. No network."""
import contextlib, hashlib, importlib.util, io, os, shutil, subprocess, sys, tempfile, unittest, zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = os.path.dirname(os.path.dirname(HERE))
REPO = os.path.dirname(ENG)
sys.path.insert(0, os.path.join(ENG, "tools"))
sys.path.insert(0, os.path.join(REPO, ".github"))
import update  # noqa: E402
import build_release  # noqa: E402

OLD = os.path.join(HERE, "fixture", "old_update_9adfe96.py")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def zip_fetch(path):
    def f():
        z = zipfile.ZipFile(path)
        return z, z.namelist()[0].split("/")[0] + "/"
    return f


def sha_tree(root, skip=(".engine-backup",)):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in skip and x != "__pycache__"]
        for f in files:
            p = os.path.join(d, f)
            out[os.path.relpath(p, root)] = hashlib.sha1(open(p, "rb").read()).hexdigest()
    return out


def quiet(fn, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **k)


class Versions(unittest.TestCase):
    def test_parse(self):
        for s, want in (("v2.9.0", (2, 9, 0)), ("2.9.0", (2, 9, 0)), ("2.9", (2, 9, 0)), ("0.0.0-dev", (0, 0, 0)), ("v2.10.1-rc1", (2, 10, 1)),
                        ("none", None), ("", None), ("garbage", None), (None, None), ("v", None)):
            self.assertEqual(update.parse_version(s), want, s)

    def test_is_newer(self):
        for r, l, want in (("2.10.0", "2.9.0", True), ("2.9.0", "2.10.0", False), ("2.9.0", "2.9.0", False), ("v3.0.0", "2.9.9", True),
                           ("2.9.0", "0.0.0-dev", True), ("2.9.0", "none", True), ("2.9.0", "junk", True), ("junk", "2.9.0", False),
                           ("none", "none", False), ("0.0.0-dev", "0.0.0-dev", False)):
            self.assertEqual(update.is_newer(r, l), want, (r, l))


class LatestRelease(unittest.TestCase):
    def run_with(self, table):
        def gj(url, timeout):
            v = table[url.split("/repos/o/r/", 1)[1]]
            if isinstance(v, Exception):
                raise v
            return v
        with mock.patch.dict(os.environ, {"STORYBOARD_KIT_API": "https://api.test/repos/o/r"}), mock.patch.object(update, "_get_json", gj):
            return update.latest_release()

    def test_release_with_zip_asset(self):
        r = self.run_with({"releases/latest": {"tag_name": "v2.9.0", "zipball_url": "zb", "assets": [
            {"name": "x.txt", "browser_download_url": "no"}, {"name": "kit.zip", "browser_download_url": "https://dl/kit.zip"}]}})
        self.assertEqual(r, {"version": "2.9.0", "tag": "v2.9.0", "zip_url": "https://dl/kit.zip", "source": "release"})

    def test_release_without_asset_uses_zipball(self):
        r = self.run_with({"releases/latest": {"tag_name": "v2.9.0", "zipball_url": "https://zb", "assets": []}})
        self.assertEqual((r["zip_url"], r["source"]), ("https://zb", "release"))

    def test_404_falls_to_highest_tag(self):
        r = self.run_with({"releases/latest": OSError("404"), "tags": [{"name": "v2.9.0"}, {"name": "v2.10.0"}, {"name": "nightly"}, {"name": "v2.8.1"}]})
        self.assertEqual((r["version"], r["source"]), ("2.10.0", "tag"))
        self.assertTrue(r["zip_url"].endswith("/archive/refs/tags/v2.10.0.zip"))

    def test_garbage_tag_falls_to_tags(self):
        r = self.run_with({"releases/latest": {"tag_name": "weird", "zipball_url": "z"}, "tags": [{"name": "v1.2.3"}]})
        self.assertEqual((r["version"], r["source"]), ("1.2.3", "tag"))

    def test_both_fail_is_none(self):
        self.assertIsNone(self.run_with({"releases/latest": OSError("x"), "tags": ValueError("y")}))

    def test_offline_never_raises(self):
        with mock.patch.object(update.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertIsNone(update.latest_release())


class Fetch(unittest.TestCase):
    def mkzip(self, top, files):
        import io as _io
        b = _io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for k, v in files.items():
                z.writestr(top + "/" + k, v)
        return b.getvalue()

    def test_release_path(self):
        data = self.mkzip("kit-2.9.0", {"VERSION": "0.0.0-dev\n"})
        rel = {"version": "2.9.0", "tag": "v2.9.0", "zip_url": "http://z", "source": "release"}
        with mock.patch.object(update, "latest_release", return_value=rel), mock.patch.object(update, "download", return_value=data) as d:
            z, pre = update.fetch()
        d.assert_called_once_with("http://z")
        self.assertEqual(pre, "kit-2.9.0/")
        self.assertEqual(update.FETCHED, {"version": "2.9.0", "source": "release"})

    def test_main_path(self):
        data = self.mkzip("kit-main", {"VERSION": "3.1.0\n"})
        with mock.patch.object(update, "latest_release", return_value=None), mock.patch.object(update, "download", return_value=data) as d:
            z, pre = update.fetch()
        self.assertIn("heads/main.zip", d.call_args[0][0])
        self.assertEqual(update.FETCHED, {"version": "3.1.0", "source": "main"})

    def test_failed_release_download_falls_back_to_main(self):
        data = self.mkzip("kit-main", {"VERSION": "3.1.0\n"})
        rel = {"version": "2.9.0", "tag": "v2.9.0", "zip_url": "http://z", "source": "tag"}
        with mock.patch.object(update, "latest_release", return_value=rel), \
                mock.patch.object(update, "download", side_effect=[OSError("x"), data]):
            update.fetch()
        self.assertEqual(update.FETCHED["source"], "main")


class Release(unittest.TestCase):
    def test_build(self):
        d = tempfile.mkdtemp(prefix="srk-rel-")
        out = os.path.join(d, "r.zip")
        build_release.build("v2.9.0", out)
        z = zipfile.ZipFile(out)
        names = z.namelist()
        self.assertTrue(all(n.startswith("storyboard-review-kit-2.9.0/") for n in names))
        rel = [n.split("/", 1)[1] for n in names]
        self.assertEqual(z.read("storyboard-review-kit-2.9.0/VERSION"), b"2.9.0\n")
        self.assertEqual(z.read("storyboard-review-kit-2.9.0/engine/VERSION"), b"2.9.0\n")
        self.assertIn("ENGINE.txt", rel)
        for bad in ("tests", "rodo", ".github", "graphify-out"):
            self.assertFalse([r for r in rel if bad in r.split("/")], bad)
        for l in open(os.path.join(REPO, "ENGINE.txt"), encoding="utf-8").read().splitlines():
            if l.strip() and not l.startswith("#"):
                self.assertIn(l.strip(), rel)
        with self.assertRaises(SystemExit):
            build_release.build("vbad", out)
        z.close()  # Windows cannot delete an open zip
        shutil.rmtree(d)


class Projects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="srk-upd-")
        cls.zip = os.path.join(cls.tmp, "rel.zip")
        build_release.build("v2.9.0", cls.zip)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="srk-proj-")
        update.FETCHED.update(version="", source="")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def put(self, rel, data):
        p = os.path.join(self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)

    def data(self):
        self.put("scenario/story.txt", "داستان\n".encode("utf-8"))
        self.put("prompts/prompts.txt", b"p\n")
        self.put("images/x.png", b"\x89PNG")
        self.put("audio/a.mp3", b"ID3")
        self.put(".env", b"KEY=fake\n")
        self.put("click-for-review.bat", b"old bat\n")

    def data_hashes(self):
        return {k: v for k, v in sha_tree(self.root).items() if k.split(os.sep)[0] in ("scenario", "prompts", "images", "audio") or k == ".env"}

    def test_old_layout_update(self):
        self.data()
        self.put("tools/update.py", open(OLD, "rb").read())
        tools = os.path.join(ENG, "tools")
        for f in os.listdir(tools):
            if f.endswith(".py") and f != "update.py":
                shutil.copy2(os.path.join(tools, f), os.path.join(self.root, "tools", f))
        shutil.copy2(os.path.join(ENG, "review.html"), os.path.join(self.root, "review.html"))
        data = self.data_hashes()
        old = load(os.path.join(self.root, "tools", "update.py"), "old_updater")
        self.assertEqual(os.path.realpath(old.ROOT), os.path.realpath(self.root))
        with mock.patch.object(old, "fetch", zip_fetch(self.zip)):
            quiet(old.update)
        r = lambda *p: os.path.join(self.root, *p)
        self.assertTrue(os.path.isfile(r("engine", "tools", "serve.py")))
        self.assertEqual(open(r("tools", "update.py"), "rb").read(), open(os.path.join(REPO, "tools", "update.py"), "rb").read())
        self.assertEqual(open(r("click-for-review.bat"), "rb").read(), open(os.path.join(REPO, "click-for-review.bat"), "rb").read())
        self.assertEqual(self.data_hashes(), data)
        baks = [os.path.join(r(".engine-backup"), d, "tools", "update.py") for d in os.listdir(r(".engine-backup"))]
        baks = [b for b in baks if os.path.isfile(b)]
        self.assertTrue(baks)
        self.assertEqual(open(baks[0], "rb").read(), open(OLD, "rb").read())
        # now the new updater (from the project's engine/) runs and tidies
        new = load(r("engine", "tools", "update.py"), "new_updater")
        with mock.patch.object(new, "fetch", zip_fetch(self.zip)), mock.patch("layout.live_server", return_value=False):
            quiet(new.update)
        self.assertEqual([n for n in os.listdir(r("tools")) if n != "__pycache__"], ["update.py"])
        self.assertTrue([d for d in os.listdir(r(".engine-backup")) if d.startswith("layout-")])
        self.assertEqual(self.data_hashes(), data)
        self.assertFalse(os.path.exists(r("review.html")))
        # the shim forwards --help
        p = subprocess.run([sys.executable, "tools/update.py", "--help"], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Usage", p.stdout)

    def test_new_layout_update(self):
        z = zipfile.ZipFile(self.zip)
        pre = z.namelist()[0].split("/")[0] + "/"
        # create the project from the release zip
        for rel in [l.strip() for l in z.read(pre + "ENGINE.txt").decode().splitlines() if l.strip() and not l.startswith("#")]:
            if rel != "tools/update.py":
                self.put(rel, z.read(pre + rel))
        self.data()
        data = self.data_hashes()
        # a second zip whose review.html differs
        z2 = os.path.join(self.tmp, "rel2.zip")
        with zipfile.ZipFile(z2, "w") as out:
            for n in z.namelist():
                b = z.read(n)
                if n.endswith("/engine/review.html"):
                    b += b"<!-- v2.9.1 -->"
                out.writestr(n, b)
        upd = load(os.path.join(self.root, "engine", "tools", "update.py"), "proj_upd")
        def fetch2():
            upd.FETCHED.update(version="2.9.1", source="release")
            return zip_fetch(z2)()
        with mock.patch.object(upd, "fetch", fetch2):
            quiet(upd.update)
        r = lambda *p: os.path.join(self.root, *p)
        self.assertTrue(open(r("engine", "review.html"), "rb").read().endswith(b"<!-- v2.9.1 -->"))
        self.assertTrue(any(os.path.isfile(os.path.join(r(".engine-backup"), d, "engine", "review.html")) for d in os.listdir(r(".engine-backup"))))
        self.assertEqual(self.data_hashes(), data)
        self.assertFalse(os.path.exists(r("tools")))
        self.assertEqual(open(r("engine", "VERSION")).read(), "2.9.1\n")


if __name__ == "__main__":
    unittest.main()

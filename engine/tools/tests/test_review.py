# -*- coding: utf-8 -*-
"""engine/tools/review.py: checkpoint baseline, status, done, resolve."""
import json, os, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import review  # noqa: E402
from story import parse_scene, scene_ranges  # noqa: E402

FIX = os.path.join(HERE, "fixture")
HAS_GIT = shutil.which("git") is not None


def write(root, rel, data, mode="w"):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, mode, **({} if "b" in mode else {"encoding": "utf-8", "newline": "\n"})) as fh:
        fh.write(data)


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def git(cwd, *a):
    return subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True, encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.outer = os.path.realpath(self.tmp.name)  # a monorepo; the project lives inside it
        self.root = os.path.join(self.outer, "proj")
        for d, src in (("scenario", "story.txt"), ("prompts", "prompts.txt"), ("prompts", "video-prompts.txt")):
            os.makedirs(os.path.join(self.root, d), exist_ok=True)
            shutil.copy2(os.path.join(FIX, src), os.path.join(self.root, d, src))
        write(self.root, "images/scenes/IMG001_start.png", b"one", "wb")
        write(self.root, "images/scenes/IMG002_sign.png", b"two", "wb")
        write(self.root, "videos/clips/VID002_sign.mp4", b"clip", "wb")

    def tearDown(self):
        self.tmp.cleanup()

    def story(self):
        return os.path.join(self.root, "scenario", "story.txt")

    def edit_story(self, old, new):
        s = read(self.story()).replace("\r\n", "\n")
        self.assertIn(old, s)
        write(self.root, "scenario/story.txt", s.replace(old, new, 1))

    def img(self, id_):
        lines = read(self.story()).split("\n")
        for sid, a, b in scene_ranges(lines):
            for blk in parse_scene(lines[a:b])["blocks"]:
                for im in blk["images"]:
                    if im["id"] == id_:
                        return im

    def fields(self, res, id_):
        return {c["field"] for c in res["shots"].get(id_, {}).get("changes", [])}


@unittest.skipUnless(HAS_GIT, "git is not installed")
class WithGit(Base):
    def test_baseline_never_touches_the_parent_repo(self):
        git(self.outer, "init", "-q")
        git(self.outer, "config", "user.email", "t@t")
        git(self.outer, "config", "user.name", "t")
        write(self.outer, "README.txt", "outer")
        git(self.outer, "add", "-A")
        git(self.outer, "commit", "-q", "-m", "outer")
        head = git(self.outer, "rev-parse", "HEAD").stdout
        res = review.status(self.root)
        self.assertTrue(res["created"])
        self.assertEqual(res["backend"], "git")
        self.assertTrue(os.path.isdir(os.path.join(self.root, ".kit", "review.git")))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".git")))
        self.assertEqual(git(self.outer, "rev-parse", "HEAD").stdout, head)  # no new commit up there
        self.assertEqual(git(self.outer, "rev-list", "--count", "HEAD").stdout.strip(), "1")
        self.assertEqual(git(self.outer, "stash", "list").stdout, "")
        # the parent does not see the baseline files (only the project's own data and the tiny .kit ignore list)
        for p in (".kit/review.git/HEAD", ".kit/review-media.json"):
            self.assertEqual(git(self.outer, "check-ignore", "proj/" + p).returncode, 0, p)
        # the baseline holds the text only, the media are in the manifest
        tracked = git(self.root, "--git-dir=.kit/review.git", "--work-tree=.", "ls-files").stdout.split()
        self.assertIn("scenario/story.txt", tracked)
        self.assertIn("prompts/prompts.txt", tracked)
        self.assertFalse([t for t in tracked if t.startswith(("images/", "videos/"))])
        man = json.load(open(os.path.join(self.root, ".kit", "review-media.json"), encoding="utf-8"))["files"]
        self.assertEqual(set(man), {"images/scenes/IMG001_start.png", "images/scenes/IMG002_sign.png", "videos/clips/VID002_sign.mp4"})
        self.assertEqual(man["images/scenes/IMG001_start.png"]["size"], 3)

    def test_first_run_reports_open_items_without_changes(self):
        res = review.status(self.root)
        self.assertEqual(res["summary"]["changes"], 0)
        self.assertEqual(res["summary"]["media"], 0)
        opens = {i: " | ".join(s["open"]) for i, s in res["shots"].items() if s["open"]}
        self.assertIn("note: رنگ‌ها شاد باشه", opens["IMG001"])
        self.assertIn("voice-stale", opens["IMG001"])
        self.assertIn("image-stale", opens["IMG002"])
        self.assertIn("status: redo", opens["IMG003"])
        self.assertNotIn("IMG000", opens)
        out = review.render(res)
        self.assertIn("IMG003", out)
        self.assertIn("git", out)

    def test_refs_over_five_warns(self):
        def put(n):
            refs = "| ".join("CH_R%d" % k for k in range(n))
            write(self.root, "prompts/prompts.txt", "=== IMG002 ===\n[REFS TO ATTACH: %s]\nPrompt.\n" % refs)
            return " | ".join(review.status(self.root)["shots"].get("IMG002", {}).get("open", []))
        self.assertIn("IMG002: 6 مرجع؛ حداکثر 5", put(6))
        self.assertNotIn("مرجع؛ حداکثر", put(5))

    def test_status_does_not_move_the_checkpoint(self):
        review.status(self.root)
        write(self.root, "prompts/prompts.txt", read(os.path.join(self.root, "prompts", "prompts.txt")).replace("picture 1.", "picture 1, changed."))
        a, b = review.status(self.root), review.status(self.root)
        self.assertEqual(a["summary"], b["summary"])
        self.assertEqual(self.fields(b, "IMG001"), {"prompt"})

    def test_status_detects_note_redo_text_and_media(self):
        review.status(self.root)
        self.edit_story("note: رنگ‌ها شاد باشه", "note: رنگ‌ها شادتر")
        self.edit_story("status: redo", "status: ok")
        self.edit_story("این علیه.", "این علیه!")
        write(self.root, "prompts/video-prompts.txt", read(os.path.join(self.root, "prompts", "video-prompts.txt")).replace("picture 1.", "picture 1!"))
        write(self.root, "images/scenes/IMG001_start.png", b"changed!", "wb")        # changed
        write(self.root, "images/scenes/IMG003_sea.png", b"new", "wb")               # added
        os.remove(os.path.join(self.root, "videos", "clips", "VID002_sign.mp4"))     # removed
        res = review.status(self.root)
        self.assertFalse(res["created"])
        self.assertEqual(self.fields(res, "IMG001"), {"note", "say IMG001_1", "video-prompt"})
        self.assertEqual(self.fields(res, "IMG003"), {"status"})
        c = {x["field"]: x for x in res["shots"]["IMG001"]["changes"]}["note"]
        self.assertEqual((c["old"], c["new"]), ("رنگ‌ها شاد باشه", "رنگ‌ها شادتر"))
        media = {m["path"]: m["change"] for s in res["shots"].values() for m in s["media"]}
        self.assertEqual(media, {"images/scenes/IMG001_start.png": "changed", "images/scenes/IMG003_sea.png": "added", "videos/clips/VID002_sign.mp4": "removed"})
        self.assertEqual([m["change"] for m in res["shots"]["IMG003"]["media"]], ["added"])
        self.assertEqual([m["change"] for m in res["shots"]["IMG002"]["media"]], ["removed"])  # VID002 maps to IMG002
        out = review.render(res)
        self.assertIn("added", out)
        self.assertIn("IMG003_sea.png", out)

    def test_done_clears_changes_but_open_items_stay(self):
        review.status(self.root)
        self.edit_story("note: رنگ‌ها شاد باشه", "note: رنگ‌ها شادتر")
        write(self.root, "images/scenes/IMG003_sea.png", b"new", "wb")
        self.assertGreater(review.status(self.root)["summary"]["changes"], 0)
        d = review.done(self.root, "after round one")
        self.assertEqual(d["backend"], "git")
        self.assertGreaterEqual(d["open"], 3)
        res = review.status(self.root)
        self.assertEqual((res["summary"]["changes"], res["summary"]["media"]), (0, 0))
        self.assertIn("note: رنگ‌ها شادتر", res["shots"]["IMG001"]["open"])      # still open
        self.assertIn("status: redo", res["shots"]["IMG003"]["open"])
        log = git(self.root, "--git-dir=.kit/review.git", "--work-tree=.", "log", "--format=%s").stdout.split("\n")
        self.assertIn("after round one", log)

    def test_resolve_archives_note_and_clears_redo(self):
        review.status(self.root)
        self.edit_story("[IMG003]\nstatus: redo", "[IMG003]\nstatus: redo\nnote: موج بزرگ‌تر")
        r = review.resolve(self.root, "IMG003")
        self.assertEqual(r["did"], ["redo cleared", "note archived"])
        im = self.img("IMG003")
        self.assertEqual((im["status"], im["note"], im["note_done"]), ("", "", "موج بزرگ‌تر"))
        res = review.status(self.root)
        self.assertNotIn("IMG003", [i for i, s in res["shots"].items() if s["open"]])  # nothing open any more
        self.assertEqual(self.fields(res, "IMG003"), {"status", "note-done"})
        # the archive survives another parse and a patch (round trip) and is not an open item
        text = read(self.story())
        self.assertIn("note-done: موج بزرگ‌تر", text)
        self.assertEqual(review.resolve(self.root, "IMG003")["did"], [])
        self.assertEqual(read(self.story()), text)

    def test_resolve_keep_note_and_errors(self):
        review.status(self.root)
        r = review.resolve(self.root, "IMG001", keep_note=True)
        self.assertEqual(r["did"], [])
        self.assertEqual(self.img("IMG001")["note"], "رنگ‌ها شاد باشه")
        r = review.resolve(self.root, "IMG003", keep_note=True)
        self.assertEqual(r["did"], ["redo cleared"])
        with self.assertRaises(ValueError):
            review.resolve(self.root, "IMG999")
        with self.assertRaises(ValueError):
            review.resolve(self.root, "bad id")

    def test_cli_and_json(self):
        py, tool = sys.executable, os.path.join(os.path.dirname(HERE), "review.py")
        p = subprocess.run([py, "-I", tool, "--root", self.root, "status", "--json"], capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json.loads(p.stdout)["created"])
        p = subprocess.run([py, "-I", tool, "--root", self.root, "resolve", "IMG003"], capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("redo cleared", p.stdout)
        p = subprocess.run([py, "-I", tool, "--root", self.root, "resolve", "IMG999"], capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, 2)

    def test_the_projects_own_gitignore_cannot_hide_the_text(self):
        write(self.root, ".gitignore", "scenario/\nprompts/\n")
        review.status(self.root)
        self.edit_story("این علیه.", "این علیه!")
        self.assertIn("say IMG001_1", self.fields(review.status(self.root), "IMG001"))


class Snapshot(Base):
    def setUp(self):
        super().setUp()
        self.orig = review.git_ok
        review.git_ok = lambda: False

    def tearDown(self):
        review.git_ok = self.orig
        super().tearDown()

    def test_fallback_without_git(self):
        res = review.status(self.root)
        self.assertEqual(res["backend"], "snapshot")
        self.assertIn("snapshot", review.render(res))
        self.assertTrue(os.path.isfile(os.path.join(self.root, ".kit", "review-snapshot", "scenario", "story.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".kit", "review.git")))
        self.edit_story("status: redo", "status: ok")
        write(self.root, "images/scenes/IMG003_sea.png", b"new", "wb")
        res = review.status(self.root)
        self.assertEqual(self.fields(res, "IMG003"), {"status"})
        self.assertEqual(res["shots"]["IMG003"]["media"][0]["change"], "added")
        d = review.done(self.root)
        self.assertEqual(d["backend"], "snapshot")
        self.assertEqual(review.status(self.root)["summary"]["changes"], 0)


if __name__ == "__main__":
    unittest.main()

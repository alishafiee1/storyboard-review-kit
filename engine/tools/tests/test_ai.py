# -*- coding: utf-8 -*-
"""Unit tests of the AI core (card 031-A): aiguard limits, key priority, set_job validation, mock chat + spend log. No network."""
import json, os, sys, tempfile, unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import aicore, aiguard, flowname, kitcore  # noqa: E402


class AiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="srk-ai-"))
        os.makedirs(os.path.join(self.tmp, "scenario"))
        open(os.path.join(self.tmp, "scenario", "story.txt"), "w").write("x")
        ps = [mock.patch.object(kitcore, "ROOT", self.tmp), mock.patch.object(flowname, "ROOT", self.tmp),
              mock.patch.dict(os.environ, {"STORYBOARD_AI_MOCK": "1"}, clear=False)]
        for p in ps:
            p.start()
        os.environ.pop("STORYBOARD_AI_MOCK_FILE", None)
        os.environ.pop("OPENROUTER_API_KEY", None)
        os.environ.pop("OPENROUTER_API_KEY_ASK", None)
        aicore.MOCK_CALLS.clear()
        self.addCleanup(lambda: [p.stop() for p in ps])

    def env(self, text):
        open(os.path.join(self.tmp, ".env"), "w").write(text)

    def test_guard_refuses(self):
        outside = tempfile.mkdtemp(prefix="srk-out-")
        link = os.path.join(self.tmp, "link")
        try:
            os.symlink(outside, link)
        except OSError:  # Windows without the symlink right: a junction escapes the folder the same way
            import _winapi
            _winapi.CreateJunction(outside, link)
        for bad in ("../x", "/etc/passwd", "C:\\x", "C:/x", ".env", ".env.local", ".kit/a", ".git/config", "engine/tools/api.py",
                    "scenario\\..\\..\\x", "a\0b", "link/file.txt", ""):
            with self.assertRaises(ValueError, msg=bad):
                aiguard.safe_path(bad)
        self.assertTrue(aiguard.safe_path("scenario/story.txt").endswith("story.txt"))
        self.assertTrue(aiguard.safe_path("scenario\\story.txt", write=True).endswith("story.txt"))
        self.assertEqual(aiguard.read_text("scenario/story.txt"), "x")
        with self.assertRaises(ValueError):
            aiguard.safe_path("prompts/prompts.txt", write=True)

    def test_key_priority_and_no_key_in_config(self):
        os.environ["OPENROUTER_API_KEY"] = "envkey-1234567"
        self.assertEqual(aicore.key_for("ask"), "envkey-1234567")
        self.assertEqual(aicore.get_config()["ask"]["key_source"], "env")
        self.env("OPENROUTER_API_KEY=filekey-1234567\n")
        self.assertEqual(aicore.key_for("ask"), "filekey-1234567")
        self.assertEqual(aicore.get_config()["ask"]["key_source"], ".env")
        aicore.set_job("ask", key="ownkey-1234567")
        self.assertEqual(aicore.key_for("ask"), "ownkey-1234567")
        self.assertEqual(aicore.key_for("translate"), "filekey-1234567")
        self.assertEqual(aicore.get_config()["ask"]["key_env"], "OPENROUTER_API_KEY_ASK")
        dump = json.dumps(aicore.get_config())
        for k in ("envkey", "filekey", "ownkey"):
            self.assertNotIn(k, dump)
        aicore.set_job("ask", key="")
        self.assertEqual(aicore.key_for("ask"), "filekey-1234567")
        self.assertEqual(aicore.get_config()["ask"]["key_env"], "OPENROUTER_API_KEY")
        self.assertIn("OPENROUTER_API_KEY=filekey", open(os.path.join(self.tmp, ".env")).read())

    def test_set_job_validation(self):
        for kw in (dict(model="x"), dict(model="a b c"), dict(provider="nope"), dict(key="has space"), dict(key="k" * 201)):
            with self.assertRaises(ValueError, msg=str(kw)):
                aicore.set_job("ask", **kw)
        with self.assertRaises(ValueError):
            aicore.set_job("nojob", model="abc/def")
        c = aicore.set_job("ask", model="openai/gpt-4o-mini:free")
        self.assertEqual(c["ask"]["model"], "openai/gpt-4o-mini:free")
        self.assertEqual(aicore.get_config()["review"]["model"], "google/gemini-2.5-flash-lite")
        self.assertEqual(aicore.get_config()["image"]["model"], "google/gemini-3.1-flash-lite-image")
        self.assertEqual(list(aicore.JOBS), ["convert", "ask", "translate", "voice", "review", "image", "place"])

    def test_mock_chat_no_socket_and_spend(self):
        f = os.path.join(self.tmp, "mock.json")
        json.dump({"ask": ["one", "two"]}, open(f, "w"))
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network")):
            r = aicore.chat("convert", [{"role": "user", "content": "hi"}])
            self.assertIn("```story", r["text"])
            self.assertEqual(r["cost_usd"], 0.0)
            os.environ["STORYBOARD_AI_MOCK_FILE"] = f
            self.assertEqual(aicore.chat("ask", [])["text"], "one")
            self.assertEqual(aicore.chat("ask", [])["text"], "two")
        self.assertEqual([c["job"] for c in aicore.MOCK_CALLS], ["convert", "ask", "ask"])
        rows = json.load(open(os.path.join(self.tmp, ".kit", "ai", "spend.json")))
        self.assertEqual(len(rows), 3)
        self.assertEqual(aicore.spend_total(), 0)

    def test_real_call_without_key_and_skills(self):
        with mock.patch.dict(os.environ, {"STORYBOARD_AI_MOCK": ""}):
            with self.assertRaises(ValueError) as cm:
                aicore.chat("ask", [])
        self.assertIn("کلید", str(cm.exception))
        for j in aicore.JOBS:
            self.assertIn("Job", aicore.skill(j))


if __name__ == "__main__":
    unittest.main()


import shutil, signal, subprocess, time, urllib.error, urllib.request  # noqa: E402
from run import build_project  # noqa: E402
from test_multiserve import free_base  # noqa: E402
import aijobs, media, story  # noqa: E402

MIMO = os.path.join(HERE, "fixture", "mimo-sample")
GOOD = "```story\n=== scene-01 | تازه | - ===\n[IMG001]\nact: صحنهٔ تازه\n```"


class AiJobsServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="srk-aij-")
        self.root = os.path.join(self.tmp, "p0")
        os.makedirs(self.root)
        build_project(self.root)
        self.mockf = os.path.join(self.tmp, "mock.json")
        self.mock({})
        env = {k: v for k, v in os.environ.items() if k != "PORT"}
        env.update(SRK_PORT_BASE=str(free_base()), IDLE_SECONDS="30", STORYBOARD_NO_WATCH="1", STORYBOARD_NO_OPEN="1", STORYBOARD_HOME=os.path.join(self.tmp, "home"),
                   PYTHONIOENCODING="utf-8", STORYBOARD_AI_MOCK="1", STORYBOARD_AI_MOCK_FILE=self.mockf)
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

    def mock(self, d):
        json.dump(d, open(self.mockf, "w", encoding="utf-8"), ensure_ascii=False)

    def call(self, path, body):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_convert_apply_undo(self):
        old = open(self.story, "rb").read()
        self.mock({"convert": GOOD})
        c, p = self.call("/api/ai/run", {"job": "convert", "text": "سناریوی خام"})
        self.assertEqual(c, 200)
        self.assertNotIn("after", p["changes"][0])
        self.assertIn("+act: صحنهٔ تازه", p["changes"][0]["diff"])
        self.assertEqual(open(self.story, "rb").read(), old)
        c, r = self.call("/api/ai/apply", {"id": p["id"]})
        self.assertEqual(c, 200)
        self.assertEqual(r["applied"], 1)
        self.assertIn("صحنهٔ تازه", open(self.story, encoding="utf-8").read())
        self.assertEqual(self.call("/api/ai/apply", {"id": p["id"]})[0], 400)  # second apply
        self.assertEqual(self.call("/api/undo", {})[0], 200)
        self.assertEqual(open(self.story, "rb").read(), old)

    def test_convert_bad_reply(self):
        self.mock({"convert": "```story\nhello\n```"})
        c, r = self.call("/api/ai/run", {"job": "convert", "text": "x"})
        self.assertEqual(c, 400)
        self.assertIn("قالب سناریو", r["error"])
        self.assertEqual(self.call("/api/ai/run", {"job": "voice"})[0], 400)

    def test_apply_conflict_and_discard(self):
        self.mock({"convert": GOOD})
        _, p = self.call("/api/ai/run", {"job": "convert", "text": "x"})
        open(self.story, "a", encoding="utf-8").write("# changed\n")
        self.assertEqual(self.call("/api/ai/apply", {"id": p["id"]})[0], 409)
        self.assertEqual(self.call("/api/ai/discard", {"id": p["id"]})[0], 200)
        self.assertEqual(self.call("/api/ai/apply", {"id": p["id"]})[0], 400)

    def test_place_filters_and_inboxundo(self):
        os.makedirs(os.path.join(self.root, "inbox"), exist_ok=True)
        open(os.path.join(self.root, "inbox", "theme.mp3"), "wb").write(b"abc")
        self.mock({"place": json.dumps({"moves": [
            {"file": "theme.mp3", "to": "music", "why_fa": "آهنگ"}, {"file": "ghost.mp3", "to": "sfx"},
            {"file": "theme.mp3", "to": "image:IMG999"}]})})
        c, p = self.call("/api/ai/run", {"job": "place"})
        self.assertEqual((c, [m["to"] for m in p["moves"]], p["changes"]), (200, ["music"], []))
        c, r = self.call("/api/ai/apply", {"id": p["id"]})
        self.assertEqual((c, r["moved"]), (200, 1))
        self.assertTrue(os.path.exists(os.path.join(self.root, "audio", "music", "theme.mp3")))
        self.assertEqual(self.call("/api/inboxundo", {})[0], 200)
        self.assertTrue(os.path.exists(os.path.join(self.root, "inbox", "theme.mp3")))

    def test_translate_only_after_sent_lines(self):
        shutil.copy2(os.path.join(MIMO, "scenario", "story.txt"), self.story)
        lines = open(self.story, encoding="utf-8").read().split("\n")
        say = [i + 1 for i, l in enumerate(lines) if l.startswith("say:")]
        self.mock({"translate": json.dumps({"lines": [{"n": 99999, "en": "ghost"}, {"n": 5, "en": "wrong"}]})})
        c, p = self.call("/api/ai/run", {"job": "translate", "scene": "scene-01"})
        self.assertEqual((c, p["changes"]), (200, []))  # every say there already has an en: line, bad n ignored
        stripped = [l for l in lines if not l.startswith("en:")]
        open(self.story, "w", encoding="utf-8").write("\n".join(stripped))
        sl = [i + 1 for i, l in enumerate(stripped) if l.startswith("say:")]
        self.mock({"translate": json.dumps({"lines": [{"n": sl[0], "en": "Hello"}, {"n": 5, "en": "x"}]})})
        c, p = self.call("/api/ai/run", {"job": "translate", "scene": "scene-01"})
        self.assertEqual(c, 200)
        added = [l for l in p["changes"][0]["diff"].split("\n") if l.startswith("+") and not l.startswith("+++")]
        self.assertEqual(added, ["+en: Hello"])

    def test_apply_failing_move_leaves_files_untouched(self):
        old = open(self.story, "rb").read()
        pid = "abcdef012345"
        pd = os.path.join(self.root, ".kit", "ai", "proposals")
        os.makedirs(pd, exist_ok=True)
        import hashlib
        ch = dict(path="scenario/story.txt", book="story", before_sha1=hashlib.sha1(old).hexdigest(), after="=== a | b | - ===\n[IMG001]\nact: x\n", diff="")
        json.dump(dict(id=pid, job="place", answer_fa="", changes=[ch], moves=[dict(file="ghost.mp3", to="music")]), open(os.path.join(pd, pid + ".json"), "w", encoding="utf-8"))
        self.assertEqual(self.call("/api/ai/apply", {"id": pid})[0], 400)
        self.assertEqual(open(self.story, "rb").read(), old)
        self.assertEqual(self.call("/api/ai/apply", {"id": pid, "moves": [0, 0]})[0], 400)
        self.assertEqual(self.call("/api/ai/apply", {"id": pid, "moves": [True]})[0], 400)
        self.assertEqual(open(self.story, "rb").read(), old)


class AiJobUnits(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="srk-aiu-"))
        shutil.copytree(MIMO, self.tmp, dirs_exist_ok=True)
        ps = [mock.patch.object(m, "ROOT", self.tmp) for m in (kitcore, flowname, media)]
        ps += [mock.patch.object(kitcore, n, os.path.join(self.tmp, *r)) for n, r in (("STORY", ("scenario", "story.txt")), ("PROMPTS", ("prompts", "prompts.txt")), ("REFS_FILE", ("scenario", "reference.txt")))]
        ps += [mock.patch.object(story, "STORY", os.path.join(self.tmp, "scenario", "story.txt"), create=True), mock.patch.dict(os.environ, {"STORYBOARD_AI_MOCK": "1"})]
        for p in ps:
            p.start()
        os.environ.pop("STORYBOARD_AI_MOCK_FILE", None)
        aicore.MOCK_CALLS.clear()
        self.addCleanup(lambda: [p.stop() for p in ps])
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_ask_message_has_context(self):
        d = dict(question="چند صحنه دارد؟", context=dict(view="story", book="refs", scene="scene-01", line="x" * 900, images=["IMG001"] * 80, bad=1))
        msgs = aijobs.ask_messages(d)
        u = msgs[1]["content"]
        self.assertIn('"scene": "scene-01"', u)
        self.assertNotIn('"bad"', u)
        self.assertIn("reference.txt:", u)
        self.assertNotIn("x" * 501, u)
        self.assertEqual(len(aijobs.clean_context(d["context"])["images"]), 50)

    def test_ask_story_change(self):
        with mock.patch.dict(os.environ, {"STORYBOARD_AI_MOCK_FILE": os.path.join(self.tmp, "m.json")}):
            json.dump({"ask": "انجام شد.\n" + GOOD}, open(os.path.join(self.tmp, "m.json"), "w", encoding="utf-8"))
            p = aijobs.ask(dict(question="عوضش کن", context={}))
        self.assertEqual(p["changes"][0]["path"], "scenario/story.txt")
        self.assertEqual(p["answer_fa"], "انجام شد.")

    def test_review_sends_one_image(self):
        p = aijobs.review({"id": "IMG001"})
        self.assertEqual(len(aicore.MOCK_CALLS), 1)
        self.assertEqual(len(aicore.MOCK_CALLS[0]["images"]), 1)
        self.assertIn("IMG001", aicore.MOCK_CALLS[0]["images"][0])
        self.assertEqual(p["changes"], [])
        with self.assertRaises(ValueError):
            aijobs.review({"id": "IMG777"})

    def test_bad_json_body(self):
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def read(s): return b"<html>"
        with mock.patch.dict(os.environ, {"STORYBOARD_AI_MOCK": "0", "OPENROUTER_API_KEY": "k-12345678"}), mock.patch("urllib.request.urlopen", return_value=R()):
            with self.assertRaisesRegex(ValueError, "خوانا نبود"):
                aicore.chat("ask", [{"role": "user", "content": "x"}])

    def mockfile(self, d):
        f = os.path.join(self.tmp, "m.json")
        json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
        return mock.patch.dict(os.environ, {"STORYBOARD_AI_MOCK_FILE": f})

    def test_ask_refuses_change_when_cut_or_refs_unsent(self):
        with self.mockfile({"ask": "ok\n" + GOOD}), mock.patch.object(aijobs, "MAX_CTX", 100):
            p = aijobs.ask(dict(question="عوضش کن", context={}))
        self.assertEqual(p["changes"], [])
        self.assertIn("کامل فرستاده شود", p["answer_fa"])
        with self.mockfile({"ask": "ok\n```refs\nCH_X | a\n```"}):
            p = aijobs.ask(dict(question="عوضش کن", context={}))
        self.assertEqual(p["changes"], [])
        self.assertIn("پذیرفته نشد", p["answer_fa"])

    def test_place_enforces_type(self):
        os.makedirs(os.path.join(self.tmp, "inbox"), exist_ok=True)
        for n in ("pic.png", "a.mp3", "v.mp4", "n.txt"):
            open(os.path.join(self.tmp, "inbox", n), "wb").write(b"x")
        mv = [dict(file="pic.png", to="music"), dict(file="a.mp3", to="music"), dict(file="v.mp4", to="image:IMG001"), dict(file="n.txt", to="scenario")]
        with self.mockfile({"place": json.dumps({"moves": mv})}):
            p = aijobs.place({})
        self.assertEqual({m["file"]: m["to"] for m in p["moves"]}, {"pic.png": "keep", "a.mp3": "music", "v.mp4": "keep", "n.txt": "scenario"})

    def test_review_src_forms(self):
        real = media.resolve("image", "IMG001", book="story")
        for src in (real["path"], "/" + real["src"]):
            aicore.MOCK_CALLS.clear()
            with mock.patch.object(media, "resolve", return_value=dict(real, src=src)):
                aijobs.review({"id": "IMG001"})
            self.assertEqual(aicore.MOCK_CALLS[0]["images"], [real["src"]])

    def test_translate_empty_en_counts_missing(self):
        sp = os.path.join(self.tmp, "scenario", "story.txt")
        lines = open(sp, encoding="utf-8").read().split("\n")
        i = next(k for k, l in enumerate(lines) if l.startswith("say:"))
        j = next((k for k in range(i + 1, i + 4) if lines[k].startswith("en:")), None)
        if j is None:
            lines.insert(i + 1, "en:")
        else:
            lines[j] = "en:"
        open(sp, "w", encoding="utf-8").write("\n".join(lines))
        with self.mockfile({"translate": json.dumps({"lines": [{"n": i + 1, "en": "Hi"}]})}):
            p = aijobs.translate({"only_missing": True})
        self.assertIn("+en: Hi", p["changes"][0]["diff"])

    def test_translate_sends_reference_and_convert_says_replace(self):
        sp = os.path.join(self.tmp, "scenario", "story.txt")
        lines = [l for l in open(sp, encoding="utf-8").read().split("\n") if not l.startswith("en:")]
        open(sp, "w", encoding="utf-8").write("\n".join(lines))
        open(os.path.join(self.tmp, "scenario", "reference.txt"), "w", encoding="utf-8").write("=== ref-01 | شخصیت‌ها | - ===\n[CH_MIMO]\nprompt: Mimo, a young MALE robot boy\n")
        n = next(i + 1 for i, l in enumerate(lines) if l.startswith("say:"))
        with self.mockfile({"translate": json.dumps({"lines": [{"n": n, "en": "Hi"}]})}):
            aijobs.translate({})
        sent = "\n".join(m["content"] for m in aicore.MOCK_CALLS[0]["messages"])
        self.assertIn("CH_MIMO", sent)
        self.assertIn("gender", sent)  # the skill says to respect it
        self.assertIn("جایگزین", aijobs.CONVERT_MSG)

    def test_place_always_has_reason(self):
        os.makedirs(os.path.join(self.tmp, "inbox"), exist_ok=True)
        for n in ("a.mp3", "b.mp3", "c.mp3", "pic.png"):
            open(os.path.join(self.tmp, "inbox", n), "wb").write(b"x")
        mv = [dict(file="a.mp3", to="music"), dict(file="b.mp3", to="sfx", why_fa="  افکت \n کوتاه  "), dict(file="pic.png", to="music", why_fa="x")]
        with self.mockfile({"place": json.dumps({"moves": mv})}):
            p = aijobs.place({})
        by = {m["file"]: m for m in p["moves"]}
        self.assertEqual(set(by), {"a.mp3", "b.mp3", "c.mp3", "pic.png"})
        self.assertTrue(all(m["why_fa"].strip() for m in p["moves"]))
        self.assertEqual((by["b.mp3"]["why_fa"], by["pic.png"]["to"], by["c.mp3"]["to"]), ("افکت کوتاه", "keep", "keep"))
        self.assertIn("2 فایل", p["answer_fa"])

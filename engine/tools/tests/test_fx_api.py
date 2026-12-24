# -*- coding: utf-8 -*-
"""R4: the /api/fx/... endpoints, called in-process on a throw-away project (the AI is always the mock; nothing needs a key or ffmpeg)."""
import io, json, os, sys, time, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import aicore, api, fxapi, jobs  # noqa: E402
from fx import cache, catalog, scene as S  # noqa: E402
from fx import compile as C  # noqa: E402
from test_fx_compile import Fake, fake_encode, scene_of  # noqa: E402

CAT = catalog.by_id()


def good_scene():
    return scene_of("IMG002", [("kenburns", {"zoom_to": 1.2}), ("vignette", {"strength": 0.5})], out={"effect": "dissolve", "dur": 0.8})


class FakeHandler:
    def __init__(self, path, rng=None):
        self.path, self.headers, self.wfile, self.status, self.sent = path, {"Range": rng} if rng else {}, io.BytesIO(), None, {}

    def send_response(self, s):
        self.status = s

    def send_header(self, k, v):
        self.sent[k] = v

    def end_headers(self):
        pass

    def _json(self, s, body):
        self.status, self.json = s, body


class ApiTests(unittest.TestCase):
    def setUp(self):
        jobs.FXJOBS.clear()
        for k in ("OPENROUTER_API_KEY", "STORYBOARD_AI_MOCK_FILE", "STORYBOARD_AI_MOCK"):
            self.addCleanup(os.environ.pop, k, None)
            os.environ.pop(k, None)

    def mock_ai(self, root, reply):
        f = os.path.join(root, "ai-mock.json")
        with open(f, "w", encoding="utf-8") as fh:
            json.dump({"ask": reply}, fh, ensure_ascii=False)
        os.environ.update(STORYBOARD_AI_MOCK="1", STORYBOARD_AI_MOCK_FILE=f)
        aicore.MOCK_CALLS.clear()

    def wait(self, shot):
        end = time.time() + 30
        while fxapi.fx_status({"shot": shot})["state"] == "running" and time.time() < end:
            time.sleep(0.02)
        return fxapi.fx_status({"shot": shot})

    def test_catalog_has_sample_url(self):
        r = fxapi.fx_catalog({})
        active = [s for s in r["styles"] if s.get("status") == "active"]
        self.assertTrue(active)
        for s in active:
            self.assertEqual(s["sample_url"], "/api/fx/sample/%s.mp4" % s["id"])
            h = FakeHandler(s["sample_url"])
            fxapi.send_sample(h)
            self.assertEqual((h.status, h.sent["Content-Type"]), (200, "video/mp4"))
            self.assertGreater(len(h.wfile.getvalue()), 0)
        h = FakeHandler("/api/fx/sample/nope.mp4")
        fxapi.send_sample(h)
        self.assertEqual(h.status, 404)

    def test_sound_get_and_save(self):
        with K.project() as root:
            os.makedirs(os.path.join(root, "audio", "music"))
            os.makedirs(os.path.join(root, "audio", "sfx"))
            for p in ("music/a.mp3", "sfx/hit.mp3"):
                open(os.path.join(root, "audio", *p.split("/")), "wb").close()
            cfgp = os.path.join(root, "scenario", "audio.json")
            r = fxapi.sound_get({"shot": "IMG002"})
            self.assertFalse(r["present"])
            self.assertEqual((r["music_files"].count("a.mp3"), r["sfx_files"].count("hit.mp3"), r["sfx"]), (1, 1, None))  # project files + the kit's default library (card 035)
            r = fxapi.sound_save({"shot": "IMG002", "music": {"track": "a.mp3", "from_shot": "IMG002", "to_shot": "IMG003"}})
            self.assertEqual((r["music"]["track"], r["music"]["from_shot"], r["music"]["to_shot"], r["music"]["manual"]), ("a.mp3", "IMG002", "IMG003", True))
            with open(cfgp, encoding="utf-8") as f:
                sec = json.load(f)["music"]["sections"]
            self.assertEqual(sec, [{"track": "a.mp3", "from_shot": "IMG002", "to_shot": "IMG003", "manual": True}])
            self.assertEqual(fxapi.sound_get({"shot": "IMG001"})["music"]["section"], None)
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx", "IMG002.scene.json")))  # music only: the shot's scene.json is not made
            self.assertIsNone(r["sfx"])
            r = fxapi.sound_save({"shot": "IMG002", "sfx": [{"file": "hit.mp3", "at": 1.5, "gain_db": -3}]})
            self.assertEqual(r["sfx"], [{"file": "hit.mp3", "at": 1.5, "gain_db": -3, "manual": True}])
            with open(os.path.join(root, "scenario", "fx", "IMG002.scene.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["sfx"][0]["manual"], True)
            with open(cfgp, "rb") as f:
                before = f.read()
            with self.assertRaises(S.SceneError):
                fxapi.sound_save({"shot": "IMG002", "sfx": [{"file": "hit.mp3", "at": -1}]})
            with self.assertRaises(S.SceneError):
                fxapi.sound_save({"shot": "IMG002", "music": {"track": "a.mp3", "from_shot": "IMG003", "to_shot": "IMG002"}})
            with open(cfgp, "rb") as f:
                self.assertEqual(f.read(), before)
            self.assertEqual(fxapi.sound_get({"shot": "IMG002"})["sfx"][0]["at"], 1.5)

    def test_text_sfx_at_end(self):
        cfg = {"sfx_db": 0, "sfx": {}}
        hit = {"file": "hit.mp3", "at": "end", "offset": 0.2}
        with mock.patch("audioplan.sound_parts", return_value=["x"]), mock.patch("audioplan.match_fragment", return_value=([hit], True)):
            self.assertEqual(fxapi._text_sfx(cfg, "t", 4.0)[0]["at"], 3.7)  # shot length - 0.5 + offset, like plan()
            self.assertEqual(fxapi._text_sfx(cfg, "t", 0.0)[0]["at"], 0.0)

    def test_set_edit_style(self):
        import settings
        sid = next(s["id"] for s in fxapi.fx_catalog({})["styles"] if s.get("status") == "active")
        with K.project() as root:
            with mock.patch.object(settings, "CFG", os.path.join(root, "kit-config.json")):
                self.assertEqual(settings.get()["edit_style"], "")
                self.assertEqual(fxapi.fx_edit_style({"style": sid})["edit_style"], sid)
                self.assertEqual(settings.get()["edit_style"], sid)
                self.assertEqual(fxapi.fx_catalog({})["edit_style"], sid)
                with self.assertRaises(S.SceneError):
                    fxapi.fx_edit_style({"style": "no-such-style"})

    def test_get_empty_default_scene(self):
        with K.project() as root:
            r = fxapi.fx_get({"shot": "IMG001"})
            self.assertEqual((r["source"], r["legacy"], r["stale"], r["problem"]), ("empty", False, False, ""))
            self.assertEqual(r["scene"]["effects"], [])
            self.assertEqual(r["scene"]["shot"], "IMG001")
            self.assertEqual(r["request"], "زوم آهسته و گرد و غبار")
            self.assertEqual(r["scene"]["request_hash"], S.request_hash(r["request"]))
            self.assertEqual((r["compile"]["state"], r["output"], r["video"]), ("idle", None, None))
            self.assertEqual(set(r["libs"]), {"ffmpeg", "pillow_numpy", "opencv"})
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx")))  # reading writes nothing

    def test_save_then_get_roundtrip(self):
        with K.project() as root:
            r = fxapi.fx_save({"shot": "IMG002", "scene": good_scene()})
            self.assertTrue(r["ok"])
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertEqual((g["source"], g["stale"]), ("file", False))
            self.assertEqual(g["scene"], r["scene"])
            self.assertEqual([e["effect"] for e in g["scene"]["effects"]], ["kenburns", "vignette"])
            self.assertEqual(g["scene"]["request_hash"], S.request_hash(""))  # IMG002 has no fx: text; the hash of «no request» is what is stored
            story = os.path.join(root, "scenario", "story.txt")
            fxapi.fx_save({"shot": "IMG001", "scene": dict(scene_of("IMG001", [("dust", {})]), shot="IMG999")})  # the shot in the request wins over the one in the scene
            self.assertTrue(os.path.isfile(os.path.join(root, "scenario", "fx", "IMG001.scene.json")))
            self.assertFalse(fxapi.fx_get({"shot": "IMG001"})["stale"])
            text = open(story, encoding="utf-8").read().replace("زوم آهسته و گرد و غبار", "زوم خیلی سریع")
            open(story, "w", encoding="utf-8", newline="\n").write(text)
            g = fxapi.fx_get({"shot": "IMG001"})
            self.assertTrue(g["stale"])  # the request text changed after the effects were set
            self.assertEqual(g["request"], "زوم خیلی سریع")
            fxapi.fx_save({"shot": "IMG001", "scene": g["scene"]})  # saving again acknowledges the new text
            self.assertFalse(fxapi.fx_get({"shot": "IMG001"})["stale"])

    def test_cut_in_uses_old_transition_out_and_none_wins(self):
        with K.project() as root:
            a = scene_of("IMG001", [("dust", {})])
            a["transition_out"] = {"effect": "dissolve", "dur": 0.5}
            fxapi.fx_save({"shot": "IMG001", "scene": a})
            self.assertIsNone(fxapi.fx_get({"shot": "IMG001"})["cut_in"])
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertEqual((g["cut_in"]["effect"], g["cut_in"]["dur"]), ("dissolve", 0.5))
            self.assertIsNone(g["scene"]["transition_in"])  # reading changes no file
            fxapi.fx_save({"shot": "IMG002", "scene": dict(g["scene"], transition_in="none")})
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertEqual(g["scene"]["transition_in"], "none")
            self.assertIsNone(g["cut_in"])

    def test_cut_in_first_shot_without_img000(self):
        story = K.STORY.replace("=== scene-00 | تامبنیل | - ===\n[IMG000]\nact: x\n\n", "")
        self.assertNotIn("IMG000", story)
        with K.project(story=story) as root:
            a = scene_of("IMG001", [("dust", {})])
            a["transition_in"] = {"effect": "dissolve", "dur": 0.5}
            fxapi.fx_save({"shot": "IMG001", "scene": a})
            g = fxapi.fx_get({"shot": "IMG001"})
            self.assertEqual((g["cut_in"]["effect"], g["cut_in"]["dur"]), ("dissolve", 0.5))
            fxapi.fx_save({"shot": "IMG001", "scene": dict(a, transition_in="none", transition_out={"effect": "dissolve", "dur": 0.5})})
            self.assertIsNone(fxapi.fx_get({"shot": "IMG001"})["cut_in"])
            g2 = fxapi.fx_get({"shot": "IMG002"})  # the cut into IMG002 still comes from the shot before it
            self.assertEqual((g2["cut_in"]["effect"], g2["cut_in"]["dur"]), ("dissolve", 0.5))

    def test_save_invalid_returns_field_error(self):
        with K.project() as root:
            bad = good_scene()
            bad["effects"][0]["params"]["zoom_to"] = 99
            with self.assertRaises(S.SceneError) as cm:
                fxapi.fx_save({"shot": "IMG002", "scene": bad})
            self.assertEqual(cm.exception.field, "effects[0].params.zoom_to")
            self.assertIn("effects[0].params.zoom_to", str(cm.exception))
            for scene in (None, "text", [], {"v": 1}):
                with self.assertRaises(ValueError):
                    fxapi.fx_save({"shot": "IMG002", "scene": scene})
            with self.assertRaises(ValueError):
                api.handle("/api/fx/save", {"shot": "IMG002", "scene": bad})  # through the same door the server uses
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx", "IMG002.scene.json")))  # nothing written
            self.assertEqual(fxapi.fx_get({"shot": "IMG002"})["source"], "empty")

    def test_shot_id_path_traversal_rejected(self):
        with K.project() as root:
            before = K.tree(root, skip=())
            for bad in ("../story", "..\\..\\x", "IMG001/../../scenario/story", "IMG001\x00", "/etc/passwd", "IMG1", "", None, 7, ["IMG001"], "IMG001.scene"):
                for fn, body in ((fxapi.fx_get, {"shot": bad}), (fxapi.fx_save, {"shot": bad, "scene": good_scene()}), (fxapi.fx_compile, {"shot": bad}),
                                 (fxapi.fx_status, {"shot": bad}), (fxapi.fx_suggest, {"shot": bad}), (fxapi.fx_convert, {"shot": bad})):
                    with self.assertRaises(ValueError, msg="%s %r" % (fn.__name__, bad)):
                        fn(body)
            for fn in (fxapi.fx_get, fxapi.fx_save, fxapi.fx_compile):
                with self.assertRaises(ValueError):
                    fn(None)
            self.assertEqual(K.tree(root, skip=()), before)
            self.assertEqual(jobs.FXJOBS, {})

    def test_catalog_endpoint_lists_all_categories(self):
        r = fxapi.fx_catalog({})
        self.assertEqual([c["id"] for c in r["categories"]], ["light_color", "motion", "particles", "transition", "texture", "text"])
        self.assertTrue(all(c["title_fa"] for c in r["categories"]))
        self.assertGreaterEqual(len(r["effects"]), 14)
        self.assertEqual({e["category"] for e in r["effects"]}, {c["id"] for c in r["categories"]})
        self.assertTrue(all(e["type"] in ("baked", "live") and e["params"] and e["title_fa"] for e in r["effects"] if e["category"] != "transition" or e["params"]))
        self.assertGreaterEqual(len(r["styles"]), 3)
        self.assertEqual({s["id"] for s in r["styles"]} >= {"warm_cinematic", "calm_documentary", "watercolor_storybook"}, True)
        self.assertEqual(set(r["libs"]), {"ffmpeg", "pillow_numpy", "opencv"})

    def test_suggest_sends_picture(self):
        with K.project() as root:
            self.mock_ai(root, json.dumps({"speed": 1.0, "effects": [], "transition_out": None}))
            r = fxapi.fx_suggest({"shot": "IMG001"})
            imgs = aicore.MOCK_CALLS[-1]["images"]
            self.assertEqual(len(imgs), 1)
            self.assertTrue(imgs[0].endswith("IMG001_pic.png"))
            self.assertNotIn("warning", r)

    def test_suggest_without_picture(self):
        with K.project() as root:
            os.remove(os.path.join(root, "images", "scenes", "IMG001_pic.png"))
            self.mock_ai(root, json.dumps({"speed": 1.0, "effects": [], "transition_out": None}))
            r = fxapi.fx_suggest({"shot": "IMG001"})
            self.assertEqual(aicore.MOCK_CALLS[-1]["images"], [])
            self.assertIn("warning", r)

    def test_fx_md_mentions_xy(self):
        with open(os.path.join(os.path.dirname(fxapi.__file__), "..", "skills", "ai", "fx.md"), encoding="utf-8") as f:
            self.assertIn("x, y", f.read())

    def test_suggest_uses_mock_and_saves_nothing(self):
        with K.project() as root:
            S.set_style(root, "warm_cinematic", set(catalog.styles()))
            self.mock_ai(root, json.dumps({"speed": 1.0, "effects": [{"effect": "kenburns", "params": {"zoom_to": 1.15}}, {"effect": "dust", "params": {"count": 40}, "start": 0.5}],
                                           "transition_in": {"effect": "dissolve", "dur": 0.8}, "transition_out": {"effect": "wipe", "dur": 0.5}}))
            before = K.tree(root, skip=(".kit",))
            r = fxapi.fx_suggest({"shot": "IMG001"})
            self.assertEqual((r["ok"], r["saved"], r["source"]), (True, False, "ai"))
            s = r["scene"]
            self.assertEqual([(e["id"], e["effect"], e["type"]) for e in s["effects"]], [("e1", "kenburns", "live"), ("e2", "dust", "live")])
            self.assertEqual(s["effects"][1]["start"], 0.5)
            self.assertEqual((s["shot"], s["style"], s["request_hash"]), ("IMG001", "warm_cinematic", S.request_hash("زوم آهسته و گرد و غبار")))
            self.assertEqual(s["transition_in"], {"effect": "dissolve", "dur": 0.8})
            self.assertNotIn("transition_out", s)
            S.validate(s, CAT)
            self.assertEqual(K.tree(root, skip=(".kit",)), before)  # not saved
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx", "IMG001.scene.json")))
            sent = json.dumps(aicore.MOCK_CALLS[-1]["messages"], ensure_ascii=False)
            self.assertEqual(aicore.MOCK_CALLS[-1]["job"], "ask")
            for need in ("زوم آهسته و گرد و غبار", "warm_cinematic", "kenburns", "heat_haze", "baked", "fx_request", "SKILL"):
                self.assertIn(need, sent)

    def test_suggest_rejects_invalid_ai_output(self):
        with K.project() as root:
            cases = {"not json at all": None,
                     json.dumps({"effects": [{"effect": "sparkle_9000"}]}): "effects[0].effect",
                     json.dumps({"effects": [{"effect": "kenburns", "params": {"zoom_to": 50}}]}): "effects[0].params.zoom_to",
                     json.dumps({"effects": [{"effect": "dissolve"}]}): "effects[0].effect",
                     json.dumps({"effects": [{"effect": "vignette", "type": "live"}]}): "effects[0].type",
                     json.dumps({"effects": "kenburns"}): "scene",
                     json.dumps([1, 2]): "scene",
                     json.dumps({"effects": [], "speed": 100}): "speed",
                     json.dumps({"effects": [{"effect": "dust", "start": 3, "end": 1}]}): "effects[0].end"}
            for reply, field in cases.items():
                self.mock_ai(root, reply)
                with self.assertRaises(ValueError, msg=reply) as cm:
                    fxapi.fx_suggest({"shot": "IMG001"})
                self.assertNotIn("Traceback", str(cm.exception))
                if field:
                    self.assertEqual(getattr(cm.exception, "field", None), field, reply)
                    self.assertIn(field, str(cm.exception))
            self.mock_ai(root, "```json\n" + json.dumps({"effects": [{"effect": "fog"}]}) + "\n```")  # a fenced answer is fine when the content is valid
            self.assertEqual(fxapi.fx_suggest({"shot": "IMG001"})["scene"]["effects"][0]["effect"], "fog")
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx")))

    def test_suggest_without_key_gives_plain_message(self):
        with K.project() as root:
            with self.assertRaises(ValueError) as cm:
                fxapi.fx_suggest({"shot": "IMG001"})
            self.assertIn("کلید", str(cm.exception))
            self.assertNotIn("Traceback", str(cm.exception))
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx")))

    def test_compile_unknown_shot_error(self):
        with K.project() as root:
            with self.assertRaises(ValueError) as cm:
                fxapi.fx_compile({"shot": "IMG099"})
            self.assertIn("IMG099", str(cm.exception))
            self.assertEqual(jobs.FXJOBS, {})
            with self.assertRaises(ValueError):
                fxapi.fx_get({"shot": "IMG099"})
            self.assertEqual(fxapi.fx_status({"shot": "IMG001"})["state"], "idle")

    def test_status_after_compile_has_cached_flag(self):
        with K.project() as root, Fake(root):
            fxapi.fx_save({"shot": "IMG002", "scene": good_scene()})
            r = fxapi.fx_compile({"shot": "IMG002", "handles": 1})
            self.assertEqual((r["ok"], r["state"], r["handles"]), (True, "running", 1.0))
            st = self.wait("IMG002")
            self.assertEqual(st["state"], "done", st["error"])
            self.assertFalse(st["result"]["cached"])
            self.assertEqual((st["result"]["pre"], st["result"]["post"]), (1.0, 1.0))
            self.assertTrue(st["result"]["url"].startswith("/api/fx/file?p="))
            fxapi.fx_compile({"shot": "IMG002", "handles": 1})
            st = self.wait("IMG002")
            self.assertTrue(st["result"]["cached"])  # the same render found in the cache
            self.assertEqual(len(fake_encode.calls), 1)
            jobs.FXJOBS.clear()  # a page reload / server restart: the newest compile is still found through the cache
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertTrue(g["output"]["current"] and g["output"]["main"] > 0)
            changed = good_scene()
            changed["effects"][0]["params"]["zoom_to"] = 1.4
            fxapi.fx_save({"shot": "IMG002", "scene": changed})
            self.assertFalse(fxapi.fx_get({"shot": "IMG002"})["output"]["current"])  # effects changed after the compile: the page can say «old»
            self.assertEqual(fxapi.fx_compile({"shot": "IMG002", "handles": 99})["handles"], 5.0)
            self.wait("IMG002")

    def test_compile_failure_is_a_plain_message(self):
        with K.project() as root:
            with mock.patch.object(C, "find_ffmpeg", lambda: None):
                fxapi.fx_compile({"shot": "IMG002"})
                st = self.wait("IMG002")
            self.assertEqual(st["state"], "failed")
            self.assertIn("ffmpeg", st["error"])
            self.assertNotIn("Traceback", st["error"])
            self.assertIsNone(st["result"])

    def test_cache_route_blocks_outside_path(self):
        with K.project() as root, Fake(root):
            fxapi.fx_compile({"shot": "IMG002"})
            res = self.wait("IMG002")["result"]
            good = cache.safe_path(root, res["file"])
            self.assertTrue(os.path.isfile(good))
            for bad in ("scenario/story.txt", "../story.txt", "..\\..\\x", "/etc/passwd", os.path.join(root, "scenario", "story.txt"), ".kit/fx-cache", ".kit/fx-cache/", ".kit/fx-cache/../../scenario/story.txt",
                        ".kit/server.json", "", None, ".kit/fx-cache/nope/preview.mp4", ".kit\\fx-cache\\..\\..\\scenario\\story.txt"):
                with self.assertRaises(ValueError, msg=str(bad)):
                    cache.safe_path(root, bad)
            h = FakeHandler("/api/fx/file?p=" + "scenario%2Fstory.txt")
            fxapi.send_file(h)
            self.assertEqual(h.status, 404)
            h = FakeHandler(fxapi._file_url(res["file"]).replace("/api/fx/file", "/api/fx/file"))
            fxapi.send_file(h)
            self.assertEqual((h.status, h.sent["Content-Type"]), (200, "video/mp4"))
            body = h.wfile.getvalue()
            self.assertEqual(body, open(good, "rb").read())
            h = FakeHandler(fxapi._file_url(res["file"]), rng="bytes=2-4")
            fxapi.send_file(h)
            self.assertEqual((h.status, h.wfile.getvalue(), h.sent["Content-Range"]), (206, body[2:5], "bytes 2-4/%d" % len(body)))
            h = FakeHandler(fxapi._file_url(res["file"]), rng="bytes=9999999-")
            fxapi.send_file(h)
            self.assertEqual(h.status, 416)

    def test_fx_endpoints_registered_in_routes(self):
        for p in ("catalog", "get", "save", "style", "suggest", "compile", "status", "convert"):
            self.assertIn("/api/fx/" + p, api.ROUTES, p)
            self.assertTrue(callable(api.ROUTES["/api/fx/" + p]))
        self.assertTrue(api.handle("/api/fx/catalog", {})["ok"])
        self.assertNotIn("/api/fx/file", api.ROUTES)  # the file route is a GET in serve.py, not a write route
        src = open(os.path.join(K.TOOLS, "serve.py"), encoding="utf-8").read()
        self.assertIn('"/api/fx/file"', src)

    def test_style_and_convert_endpoints(self):
        with K.project() as root:
            self.assertEqual(fxapi.fx_style({"style": "calm_documentary"})["style"], "calm_documentary")
            self.assertEqual(fxapi.fx_get({"shot": "IMG001"})["style"], "calm_documentary")
            with self.assertRaises(S.SceneError):
                fxapi.fx_style({"style": "../../x"})
            self.assertEqual(fxapi.fx_style({"style": ""})["style"], "")
            with open(os.path.join(root, "scenario", "fx-layers.json"), "w", encoding="utf-8") as f:
                json.dump({"IMG002": {"fx": [{"kind": "bubbles_up", "x": [0.3, 0.7], "count": 9}]}}, f)
            legacy_bytes = open(os.path.join(root, "scenario", "fx-layers.json"), "rb").read()
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertEqual((g["source"], g["legacy"]), ("legacy", True))  # shown read-only
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx", "IMG002.scene.json")))
            r = fxapi.fx_convert({"shot": "IMG002"})
            self.assertEqual(r["scene"]["effects"][0]["params"]["count"], 9)
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertEqual((g["source"], g["legacy"]), ("file", False))
            self.assertEqual(open(os.path.join(root, "scenario", "fx-layers.json"), "rb").read(), legacy_bytes)  # the old file is kept
            with self.assertRaises(ValueError):
                fxapi.fx_convert({"shot": "IMG002"})  # already converted
            with self.assertRaises(ValueError):
                fxapi.fx_convert({"shot": "IMG003"})  # nothing to convert

    def test_apply_scene_api(self):
        with K.project() as root:
            S.save(root, good_scene(), catalog.by_id())  # IMG002 is manual
            r = fxapi.fx_apply_scene({"shot": "IMG001", "style": "calm_documentary"})
            self.assertEqual((r["ok"], r["filled"], r["skipped"]), (True, ["IMG001"], ["IMG002"]))

    def test_damaged_scene_file_shows_problem_not_a_crash(self):
        with K.project() as root:
            p = S.scene_path(root, "IMG002")
            os.makedirs(os.path.dirname(p))
            open(p, "w").write(json.dumps(dict(S.empty_scene("IMG002"), effects=[{"id": "e1", "effect": "nope", "type": "live", "params": {}, "start": 0, "end": None}])))
            g = fxapi.fx_get({"shot": "IMG002"})
            self.assertIn("effects[0].effect", g["problem"])
            self.assertEqual(g["scene"]["effects"], [])
            open(p, "w").write("{broken")
            self.assertIn("file", fxapi.fx_get({"shot": "IMG002"})["problem"])

    def test_sound_save_does_not_send_sfx_when_shot_has_no_list(self):
        here = os.path.dirname(os.path.abspath(__file__))
        src = open(os.path.join(here, "..", "ui", "soundpane.js"), encoding="utf-8").read()
        body_line = [l for l in src.splitlines() if "const body" in l][0]
        self.assertIn("d.sfx === null ? {}", body_line)
        self.assertNotIn("fromText ?", body_line)


if __name__ == "__main__":
    unittest.main()

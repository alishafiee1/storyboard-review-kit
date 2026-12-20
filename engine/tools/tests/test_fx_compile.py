# -*- coding: utf-8 -*-
"""R5: per-shot compile (preview) and its cache. Real ffmpeg is used where it is installed (skipUnless); the rest runs with a fake encoder."""
import json, os, re, shutil, subprocess, sys, time, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import numpy as np  # noqa: E402
import jobs  # noqa: E402
from fx import cache, catalog, compose, scene as S  # noqa: E402
from fx import compile as C  # noqa: E402

CAT = catalog.by_id()
FFMPEG = shutil.which("ffmpeg")
needs_ffmpeg = unittest.skipUnless(FFMPEG, "ffmpeg is not installed")


def scene_of(shot, effects=(), out=None, speed=1.0):
    s = S.empty_scene(shot)
    s["effects"] = [dict(id="e%d" % (i + 1), effect=e, type=CAT[e]["type"], params=p, start=0.0, end=None) for i, (e, p) in enumerate(effects)]
    s["transition_out"], s["speed"] = out, speed
    return s


def fake_encode(frame_iter, size, fps, out, ffmpeg):
    n = sum(1 for _ in frame_iter)
    with open(out, "wb") as f:
        f.write(("fake-%d" % n).encode())
    fake_encode.calls.append(n)


fake_encode.calls = []


class Fake:
    def __init__(self, root):
        self.root = root

    def __enter__(self):
        fake_encode.calls.clear()
        self.ps = [mock.patch.object(C, "encode", fake_encode), mock.patch.object(C, "find_ffmpeg", lambda: "ffmpeg-fake")]
        for p in self.ps:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self.ps:
            p.stop()


def decode(path, size):
    """All frames of a video as (n, h, w, 3) uint8 through ffmpeg."""
    r = subprocess.run([FFMPEG, "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    w, h = size
    return np.frombuffer(r.stdout, dtype=np.uint8).reshape(-1, h, w, 3)


class CompileRealTests(unittest.TestCase):
    @needs_ffmpeg
    def test_compile_makes_playable_mp4_with_handles(self):
        with K.project() as root:
            r = C.compile_shot(root, "IMG002", handles=1)
            self.assertTrue(r["ok"] and not r["cached"])
            path = os.path.join(root, r["file"])
            self.assertEqual(open(path, "rb").read(12)[4:8], b"ftyp")
            self.assertEqual((r["pre"], r["post"]), (1.0, 1.0))
            self.assertGreater(r["main"], 0)
            frames = decode(path, r["size"])
            n = round((r["pre"] + r["main"] + r["post"]) * 25)
            self.assertEqual(len(frames), n)
            means = [frames[i].reshape(-1, 3).mean(axis=0) for i in (2, 25 + 3, n - 3)]  # inside the handle before, the main part, the handle after
            from PIL import Image
            for m, shot in zip(means, K.SHOTS):
                want = np.asarray(Image.open(os.path.join(root, "images", "scenes", shot + "_pic.png")).convert("RGB")).reshape(-1, 3).mean(axis=0)
                self.assertLess(float(np.abs(m - want).max()), 30, "%s: %s vs %s" % (shot, m, want))  # each part shows the right shot
            self.assertEqual(json.load(open(os.path.join(root, ".kit", "fx-cache", r["key"], "meta.json")))["pre"], 1.0)

    @needs_ffmpeg
    def test_handles_zero_means_main_only(self):
        with K.project() as root:
            r = C.compile_shot(root, "IMG002", handles=0)
            self.assertEqual((r["pre"], r["post"]), (0.0, 0.0))
            self.assertEqual(len(decode(os.path.join(root, r["file"]), r["size"])), round(r["main"] * 25))

    @needs_ffmpeg
    def test_video_shot_uses_clip_as_input(self):
        with K.project() as root:
            os.makedirs(os.path.join(root, "videos", "clips"))
            clip = os.path.join(root, "videos", "clips", "IMG002_walk.mp4")
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=0xff0000:s=96x54:r=25", "-t", "2", "-pix_fmt", "yuv420p", clip], check=True)
            plan = C.make_plan(root, "IMG002", handles=0)
            self.assertEqual((plan["shots"]["cur"]["kind"], plan["shots"]["cur"]["path"]), ("video", clip))
            r = C.compile_shot(root, "IMG002", handles=0)
            m = decode(os.path.join(root, r["file"]), r["size"])[5].reshape(-1, 3).mean(axis=0)
            self.assertGreater(m[0], 180)  # the red clip, not the picture of the shot
            self.assertLess(m[1] + m[2], 80)

    @needs_ffmpeg
    def test_compile_reports_progress_through_jobs(self):
        with K.project() as root:
            seen = []

            def work(progress):
                def spy(d, t):
                    seen.append((d, t))
                    progress(d, t)
                return C.compile_shot(root, "IMG001", handles=0.5, progress=spy)
            job = jobs.start_fx_job("IMG001", work)
            with self.assertRaises(ValueError):  # a second start of the same shot is refused while it runs
                if job["state"] == "running":
                    jobs.start_fx_job("IMG001", work)
                else:
                    raise ValueError("finished before the second start")
            end = time.time() + 60
            while jobs.FXJOBS["IMG001"]["state"] == "running" and time.time() < end:
                time.sleep(0.05)
            j = jobs.FXJOBS["IMG001"]
            self.assertEqual(j["state"], "done", j["error"])
            self.assertGreater(j["total"], 10)
            self.assertEqual(j["done"], j["total"])
            self.assertEqual(seen[0][1], seen[-1][1])
            self.assertLess(seen[0][0], seen[-1][0])
            self.assertTrue(os.path.isfile(os.path.join(root, j["result"]["file"])))
            bad = jobs.start_fx_job("IMG009", lambda progress: C.compile_shot(root, "IMG009"))  # not in the story: the job ends as failed with a plain message
            while bad["state"] == "running":
                time.sleep(0.02)
            self.assertEqual(bad["state"], "failed")
            self.assertIn("IMG009", bad["error"])
            self.assertNotIn("Traceback", bad["error"])


class CompileLogicTests(unittest.TestCase):
    def test_handles_clamped_0_to_5(self):
        self.assertEqual((C.clamp_handles(9), C.clamp_handles(-3), C.clamp_handles(2.5), C.clamp_handles("x"), C.clamp_handles(None)), (5.0, 0.0, 2.5, 2.0, 2.0))
        with K.project() as root:
            self.assertEqual(C.make_plan(root, "IMG002", handles=99)["handles"], 5.0)
            self.assertEqual(C.make_plan(root, "IMG002", handles=-1)["n_pre"], 0)

    def test_first_shot_has_no_pre_handle(self):
        with K.project() as root:
            p = C.make_plan(root, "IMG001", handles=3)
            self.assertEqual(p["n_pre"], 0)
            self.assertIsNone(p["shots"]["prev"])
            self.assertGreater(p["n_post"], 0)

    def test_last_shot_has_no_post_handle(self):
        with K.project() as root:
            p = C.make_plan(root, "IMG003", handles=3)
            self.assertEqual(p["n_post"], 0)
            self.assertIsNone(p["shots"]["next"])
            self.assertGreater(p["n_pre"], 0)
            self.assertLessEqual(p["n_pre"], round(p["shots"]["prev"]["dur"] * 25))  # never more than the previous shot has

    def test_handle_uses_neighbor_scene_and_transition(self):
        with K.project() as root:
            S.save(root, scene_of("IMG001", [("color_grade", {"saturation": 0.0})], out={"effect": "dissolve", "dur": 0.8}), CAT)  # the previous shot is gray, and dissolves out
            S.save(root, scene_of("IMG002", out={"effect": "dissolve", "dur": 0.8}), CAT)
            p = C.make_plan(root, "IMG002", handles=1)
            self.assertEqual(p["tr_in"], {"effect": "dissolve", "dur": 0.8})  # the transition of the PREVIOUS shot into this one
            self.assertEqual(p["tr_out"], {"effect": "dissolve", "dur": 0.8})
            fr = list(C.frames(p, None))
            self.assertEqual(len(fr), p["n_pre"] + p["n_main"] + p["n_post"])
            self.assertTrue(np.array_equal(fr[0][..., 0], fr[0][..., 1]))  # the handle before shows the previous shot WITH its own gray effect
            plain = compose.ShotRenderer(S.empty_scene("IMG001"), "image", p["shots"]["prev"]["path"], 3, p["size"], 25).frame(0)
            self.assertFalse(np.array_equal(plain[..., 0], plain[..., 1]))
            h1, n = round(0.8 * 25 / 2), p["n_pre"]
            mid = fr[n]  # the first main frame is inside the transition window: a blend, neither the plain previous nor the plain current shot
            cur0 = compose.ShotRenderer(S.empty_scene("IMG002"), "image", p["shots"]["cur"]["path"], 3, p["size"], 25).frame(0)
            self.assertFalse(np.array_equal(mid, cur0))
            self.assertTrue(np.array_equal(fr[n + h1 + 1], cur0))  # after the window the main part is the shot itself
            self.assertTrue(np.array_equal(fr[n - h1][..., 0], fr[n - h1][..., 1]))  # the window opens exactly on the (gray) previous shot ...
            self.assertFalse(np.array_equal(mid[..., 0], mid[..., 1]))  # ... and has turned colourful half-way through

    def test_preview_has_label(self):
        with K.project() as root:
            p = C.make_plan(root, "IMG002", handles=1)
            plain = list(C.frames(p, None))[0]
            lab = next(C.frames(p, None, label=True))
            h, w = plain.shape[:2]
            corner = (slice(0, h // 8), slice(w * 3 // 4, w))
            self.assertFalse(np.array_equal(plain[corner], lab[corner]))

    def test_final_has_no_label(self):
        with K.project() as root:
            p = C.make_plan(root, "IMG002", handles=1)
            a = next(C.frames(p, None))
            b = next(C.frames(p, None, label=False))
            h, w = a.shape[:2]
            self.assertTrue(np.array_equal(a[:h // 8, w * 3 // 4:], b[:h // 8, w * 3 // 4:]))

    def test_cache_hit_skips_ffmpeg(self):
        with K.project() as root, Fake(root):
            a = C.compile_shot(root, "IMG002", handles=1)
            b = C.compile_shot(root, "IMG002", handles=1)
            self.assertFalse(a["cached"])
            self.assertTrue(b["cached"])
            self.assertEqual(len(fake_encode.calls), 1)  # the encoder ran once
            self.assertEqual((a["key"], a["file"]), (b["key"], b["file"]))
            with mock.patch.object(C, "find_ffmpeg", lambda: None):  # a cache hit needs no ffmpeg at all
                self.assertTrue(C.compile_shot(root, "IMG002", handles=1)["cached"])
            C.compile_shot(root, "IMG002", handles=2)
            self.assertEqual(len(fake_encode.calls), 2)  # other handles: a different key, a new render

    def key(self, root, shot="IMG002", handles=1):
        return C.plan_key(root, C.make_plan(root, shot, handles))

    def test_cache_key_changes_with_scene(self):
        with K.project() as root:
            k0 = self.key(root)
            S.save(root, scene_of("IMG002", [("vignette", {})]), CAT)
            k1 = self.key(root)
            S.save(root, scene_of("IMG002", [("vignette", {"strength": 0.9})]), CAT)
            k2 = self.key(root)
            S.save(root, scene_of("IMG002", [("vignette", {"strength": 0.9})], speed=2.0), CAT)
            k3 = self.key(root)
            self.assertEqual(len({k0, k1, k2, k3}), 4)
            S.save(root, scene_of("IMG002", [("vignette", {"strength": 0.9})], speed=2.0), CAT)
            self.assertEqual(self.key(root), k3)  # the same scene saved again: the same key

    def test_cache_key_changes_with_input_bytes(self):
        with K.project() as root:
            k0 = self.key(root)
            K.make_image(os.path.join(root, "images", "scenes", "IMG002_pic.png"), (10, 10, 10))
            self.assertNotEqual(self.key(root), k0)
            k1 = self.key(root)
            self.assertNotEqual(self.key(root, handles=2), k1)

    def test_cache_key_changes_with_neighbor_scene(self):
        with K.project() as root:
            k0 = self.key(root)
            S.save(root, scene_of("IMG001", [("film_grain", {})]), CAT)  # the previous shot is part of this render (its tail)
            k1 = self.key(root)
            S.save(root, scene_of("IMG003", [("fog", {})]), CAT)  # and so is the next one
            k2 = self.key(root)
            K.make_image(os.path.join(root, "images", "scenes", "IMG003_pic.png"), (1, 2, 3))
            k3 = self.key(root)
            self.assertEqual(len({k0, k1, k2, k3}), 4)
            self.assertEqual(self.key(root, "IMG001", 0), C.plan_key(root, C.make_plan(root, "IMG001", 0)))
            k_far = self.key(root, "IMG001", 0)
            S.save(root, scene_of("IMG003", [("fog", {"density": 0.5})]), CAT)  # IMG003 is not a neighbour of IMG001: its key must not move
            self.assertEqual(self.key(root, "IMG001", 0), k_far)

    def test_cache_key_stable_across_runs(self):
        with K.project() as root:
            S.save(root, scene_of("IMG002", [("kenburns", {"zoom_to": 1.2}), ("dust", {})], out={"effect": "wipe", "dur": 1.0}), CAT)
            k = self.key(root)
        code = ("import sys, os\nsys.path.insert(0, %r)\nimport fx_testkit as K\nfrom fx import compile as C, scene as S, catalog\n"
                "CAT = catalog.by_id()\nwith K.project() as root:\n    s = S.empty_scene('IMG002')\n"
                "    s['effects'] = [dict(id='e1', effect='kenburns', type='live', params={'zoom_to': 1.2}, start=0.0, end=None), dict(id='e2', effect='dust', type='live', params={}, start=0.0, end=None)]\n"
                "    s['transition_out'] = {'effect': 'wipe', 'dur': 1.0}\n    S.save(root, s, CAT)\n    print(C.plan_key(root, C.make_plan(root, 'IMG002', 1)))\n") % os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=K.TOOLS, env=dict(os.environ, PYTHONHASHSEED="123"))
        self.assertEqual(r.stdout.strip(), k, r.stderr)
        self.assertTrue(re.fullmatch(r"[0-9a-f]{64}", k))

    def test_missing_ffmpeg_gives_clear_error(self):
        with K.project() as root:
            with mock.patch.object(C, "find_ffmpeg", lambda: None):
                with self.assertRaises(C.FxError) as cm:
                    C.compile_shot(root, "IMG002")
            msg = str(cm.exception)
            self.assertIn("ffmpeg", msg)
            self.assertIn("winget install ffmpeg", msg)
            self.assertNotIn("Traceback", msg)
            self.assertFalse(os.path.exists(os.path.join(root, ".kit", "fx-cache", self.key(root, handles=2))))  # nothing half-made

    def test_ffmpeg_called_with_list_args_no_shell(self):
        calls = []

        class FakeProc:
            def __init__(self, args, **kw):
                calls.append((args, kw))
                self.stdin = type("W", (), {"write": lambda s, b: None, "close": lambda s: None})()
                self.stderr = type("E", (), {"read": lambda s: b""})()

            def wait(self):
                return 0

            def kill(self):
                pass
        with K.project() as root:
            with mock.patch.object(C, "find_ffmpeg", lambda: "ffmpeg-fake"), mock.patch.object(C.subprocess, "Popen", FakeProc), mock.patch.object(C.os, "replace", lambda a, b: None):
                try:
                    C.compile_shot(root, "IMG002", handles=0.2)
                except OSError:
                    pass
        self.assertEqual(len(calls), 1)
        args, kw = calls[0]
        self.assertIsInstance(args, list)
        self.assertTrue(all(isinstance(a, str) for a in args))
        self.assertFalse(kw.get("shell", False))
        self.assertEqual(args[0], "ffmpeg-fake")
        for need in ("libx264", "yuv420p", "28", "-crf", "rawvideo"):
            self.assertIn(need, args)
        w, h = args[args.index("-s") + 1].split("x")
        self.assertLessEqual(int(w), 640)

    def test_preview_width_capped_640(self):
        self.assertEqual(C.preview_size(4000), (640, 360))
        self.assertEqual(C.preview_size(641), (640, 360))
        self.assertEqual(C.preview_size(320), (320, 180))
        self.assertEqual(C.preview_size("junk"), (640, 360))
        self.assertEqual(C.preview_size(1), (64, 36))
        with K.project() as root:
            w, h = C.make_plan(root, "IMG002", width=9999)["size"]
            self.assertLessEqual(w, 640)
            self.assertEqual((w % 2, h % 2), (0, 0))  # yuv420p needs even sizes

    def test_compile_changes_only_kit_cache(self):
        with K.project() as root, Fake(root):
            S.save(root, scene_of("IMG002", [("heat_haze", {}), ("dust", {})]), CAT)
            before = K.tree(root, skip=())
            C.compile_shot(root, "IMG002", handles=1)
            after = K.tree(root, skip=())
            self.assertEqual({k: v for k, v in after.items() if not k.startswith(".kit/fx-cache/")}, before)  # every project file is untouched
            self.assertTrue([k for k in after if k.startswith(".kit/fx-cache/")])
            self.assertEqual({k for k in after if k.startswith(".kit/")} - {k for k in after if k.startswith(".kit/fx-cache/")}, set())

    def test_unknown_shot_and_missing_picture_errors(self):
        with K.project() as root:
            with self.assertRaises(ValueError) as cm:
                C.make_plan(root, "IMG099")
            self.assertIn("IMG099", str(cm.exception))
            os.remove(os.path.join(root, "images", "scenes", "IMG002_pic.png"))
            with self.assertRaises(C.FxError) as cm:
                C.make_plan(root, "IMG002")
            self.assertIn("IMG002", str(cm.exception))
            self.assertEqual(C.make_plan(root, "IMG003", 1)["shots"]["prev"], None)  # a neighbour without a picture simply gives no handle
            self.assertEqual(C.make_plan(root, "IMG003", 1)["n_pre"], 0)


class RendererTests(unittest.TestCase):
    SIZE = (96, 54)

    def renderer(self, root, effects=(), speed=1.0, dur=3.0, **kw):
        return compose.ShotRenderer(scene_of("IMG002", effects, speed=speed), "image", os.path.join(root, "images", "scenes", "IMG002_pic.png"), dur, self.SIZE, 25, **kw)

    def test_baked_applies_to_pixels_and_live_motion_moves_the_picture(self):
        with K.project() as root:
            base = self.renderer(root).frame(1.0)
            gray = self.renderer(root, [("color_grade", {"saturation": 0.0})]).frame(1.0)
            self.assertTrue(np.array_equal(gray[..., 0], gray[..., 1]))
            self.assertFalse(np.array_equal(base, gray))
            zoom = self.renderer(root, [("kenburns", {"zoom_from": 1.0, "zoom_to": 2.0})])
            self.assertTrue(np.array_equal(zoom.frame(0.0), base))  # zoom starts at 100 %
            self.assertFalse(np.array_equal(zoom.frame(3.0), base))
            self.assertFalse(np.array_equal(zoom.frame(1.5), zoom.frame(3.0)))

    def test_overlay_is_composited_and_window_is_respected(self):
        with K.project() as root:
            base = self.renderer(root).frame(1.0)
            r = compose.ShotRenderer(dict(scene_of("IMG002", [("dust", {"count": 300, "opacity": 1.0})]), effects=[dict(scene_of("IMG002", [("dust", {"count": 300})])["effects"][0], start=1.0, end=2.0)]),
                                     "image", os.path.join(root, "images", "scenes", "IMG002_pic.png"), 3.0, self.SIZE, 25)
            self.assertTrue(np.array_equal(r.frame(0.5), base))  # before the effect's start
            self.assertFalse(np.array_equal(r.frame(1.5), base))
            self.assertTrue(np.array_equal(r.frame(2.5), base))  # after its end

    def test_speed_scales_effect_time_not_shot_length(self):
        with K.project() as root:
            fast = self.renderer(root, [("film_grain", {"strength": 1.0})], speed=2.0)
            slow = self.renderer(root, [("film_grain", {"strength": 1.0})], speed=1.0)
            self.assertFalse(np.array_equal(fast.frame(0.04), slow.frame(0.04)))  # frame 1 of the fast shot shows effect time 0.08
            self.assertTrue(np.array_equal(fast.frame(0.04), self.renderer(root, [("film_grain", {"strength": 1.0})]).frame(0.08)))
            self.assertEqual(fast.dur, 3.0)

    def test_motion_curves_combine_and_stay_in_shot_time(self):
        a = compose.resolve(scene_of("IMG002", [("kenburns", {"zoom_from": 1.0, "zoom_to": 1.5}), ("kenburns", {"zoom_from": 1.0, "zoom_to": 1.2}), ("shake", {"delay": 1.0})]), 2.0)
        cur = compose.motion_curves(a, 25)
        self.assertAlmostEqual(compose.sample(cur, "scale", 2.0), 1.5 * 1.2)  # scales multiply
        self.assertAlmostEqual(compose.sample(cur, "scale", 0.0), 1.0)
        self.assertEqual(compose.sample(cur, "rotation", 0.5), 0.0)  # the shake has not started
        self.assertNotEqual(compose.sample(cur, "rotation", 1.04), 0.0)
        self.assertEqual(compose.sample({}, "scale", 1.0), 1.0)
        for name, rows in cur.items():
            self.assertTrue(all(b[0] > c[0] for c, b in zip(rows, rows[1:])), name)

    def test_returned_frames_are_copies(self):
        with K.project() as root:
            r = self.renderer(root)
            f = r.frame(0.5)
            f[:] = 0
            self.assertGreater(int(r.frame(0.5).max()), 0)


if __name__ == "__main__":
    unittest.main()

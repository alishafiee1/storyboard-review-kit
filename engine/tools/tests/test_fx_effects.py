# -*- coding: utf-8 -*-
"""R2: what every kind of effect must guarantee: shapes, determinism, input never changed, loops, exact transition ends, OpenCV only inside functions."""
import ast, glob, hashlib, os, subprocess, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import numpy as np  # noqa: E402
from fx import backend, base, registry  # noqa: E402

SIZE = (96, 54)  # w, h
FPS = 25


def frame(seed=1):
    a = np.random.default_rng(seed).integers(0, 255, (SIZE[1], SIZE[0], 3), dtype=np.uint8)
    a.setflags(write=False)  # an effect that writes into its input raises
    return a


def of_kind(kind):
    return {i: m for i, m in registry.load().items() if base.kind_of(m) == kind}


def params(mod, sample=True):
    return base.fill(mod.META, mod.META["sample"] if sample else {})


def sha(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


CTX = dict(size=SIZE, fps=FPS, dur=3.0)


class BakedTests(unittest.TestCase):
    def test_baked_output_shape_dtype(self):
        self.assertGreaterEqual(len(of_kind("baked")), 5)
        for eid, mod in of_kind("baked").items():
            for sample in (True, False):
                out = mod.render(frame(), 0.8, params(mod, sample), CTX)
                self.assertEqual(out.shape, (SIZE[1], SIZE[0], 3), eid)
                self.assertEqual(out.dtype, np.uint8, eid)

    def test_baked_deterministic_sha256(self):
        for eid, mod in of_kind("baked").items():
            p = params(mod)
            first = sha(mod.render(frame(), 1.24, p, CTX))
            mod.render(frame(7), 5.0, p, CTX)  # another call in between must not matter (no global state)
            self.assertEqual(first, sha(mod.render(frame(), 1.24, p, CTX)), eid)

    def test_baked_input_not_mutated(self):
        for eid, mod in of_kind("baked").items():
            f = frame().copy()
            ref = f.copy()
            mod.render(f, 0.5, params(mod), CTX)
            self.assertTrue(np.array_equal(f, ref), eid)
            out = mod.render(frame(), 0.5, params(mod, False), CTX)  # even the identity case returns a new array
            self.assertFalse(np.shares_memory(out, frame()), eid)

    def test_heat_haze_changes_pixels(self):
        mod = registry.get("heat_haze")
        f = frame()
        out = mod.render(f, 0.9, params(mod), CTX)
        self.assertGreater(int(np.abs(out.astype(int) - f.astype(int)).max()), 20)
        self.assertTrue(np.array_equal(mod.render(f, 0.9, dict(params(mod), strength=0.0), CTX), f))  # strength 0 = the picture
        a, b = mod.render(f, 0.1, params(mod), CTX), mod.render(f, 0.7, params(mod), CTX)
        self.assertFalse(np.array_equal(a, b))  # it moves with time

    def test_heat_haze_numpy_fallback_without_cv2(self):
        mod = registry.get("heat_haze")
        f = frame()
        with mock.patch.object(backend, "HAVE_CV2", False), mock.patch.dict(sys.modules, {"cv2": None}):
            self.assertIsNone(backend.cv2())
            out = mod.render(f, 0.9, params(mod), CTX)  # works, and cv2 could not even be imported
        self.assertEqual(out.shape, f.shape)
        self.assertGreater(int(np.abs(out.astype(int) - f.astype(int)).max()), 20)
        mx, my = mod.field(SIZE[1], SIZE[0], 0.9, params(mod))
        self.assertTrue(np.array_equal(out, mod.warp_numpy(f, mx, my)))

    @unittest.skipUnless(backend.HAVE_CV2, "OpenCV is not installed")
    def test_heat_haze_cv2_close_to_numpy(self):
        mod = registry.get("heat_haze")
        f = np.asarray(frame())
        f = np.ascontiguousarray(np.stack([np.tile(np.linspace(0, 255, SIZE[0]), (SIZE[1], 1))] * 3, axis=2).astype(np.uint8))  # a smooth picture: the two warps must agree closely
        a = mod.render(f, 0.9, params(mod), CTX)
        with mock.patch.object(backend, "HAVE_CV2", False):
            b = mod.render(f, 0.9, params(mod), CTX)
        self.assertFalse(np.array_equal(a, f))
        self.assertLess(float(np.abs(a.astype(int) - b.astype(int)).mean()), 1.5)

    def test_color_grade_neutral_is_identity(self):
        mod = registry.get("color_grade")
        f = frame()
        self.assertTrue(np.array_equal(mod.render(f, 0, params(mod, False), CTX), f))
        warm = mod.render(f, 0, dict(params(mod, False), warmth=0.6), CTX).astype(int)
        self.assertGreater(warm[..., 0].mean(), f[..., 0].mean())  # warmer = more red, less blue
        self.assertLess(warm[..., 2].mean(), f[..., 2].mean())
        gray = mod.render(f, 0, dict(params(mod, False), saturation=0.0), CTX)
        self.assertTrue(np.array_equal(gray[..., 0], gray[..., 1]))
        self.assertGreater(mod.render(f, 0, dict(params(mod, False), brightness=0.3), CTX).mean(), f.mean())

    def test_vignette_darkens_corners_only(self):
        mod = registry.get("vignette")
        f = np.full((SIZE[1], SIZE[0], 3), 128, dtype=np.uint8)
        out = mod.render(f, 0, dict(params(mod, False), strength=0.8), CTX)
        h, w = f.shape[:2]
        for y, x in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
            self.assertLess(int(out[y, x, 0]), 60)
        cy, cx = h // 2, w // 2
        self.assertTrue(np.array_equal(out[cy - 8:cy + 8, cx - 15:cx + 15], f[cy - 8:cy + 8, cx - 15:cx + 15]))  # the middle is exactly as before
        self.assertTrue(np.all(out <= f))  # it never brightens anything

    def test_film_grain_same_seed_same_pixels(self):
        mod = registry.get("film_grain")
        f, p = frame(), dict(params(mod), strength=0.6)
        a, b = mod.render(f, 0.4, p, CTX), mod.render(f, 0.4, p, CTX)
        self.assertTrue(np.array_equal(a, b))
        self.assertFalse(np.array_equal(a, mod.render(f, 0.4, dict(p, seed=8), CTX)))  # another seed: another grain
        self.assertFalse(np.array_equal(a, mod.render(f, 0.44, p, CTX)))  # next frame: new grain
        self.assertTrue(np.array_equal(mod.render(f, 0.4, dict(p, strength=0.0), CTX), f))
        self.assertGreater(float(np.abs(a.astype(int) - f.astype(int)).mean()), 3)

    def test_blur_focus_keeps_center_sharp(self):
        mod = registry.get("blur_focus")
        f = frame()
        out = mod.render(f, 0, dict(params(mod, False), blur=12.0, radius=0.2), CTX)
        h, w = f.shape[:2]
        cy, cx = h // 2, w // 2
        self.assertTrue(np.array_equal(out[cy - 5:cy + 5, cx - 5:cx + 5], f[cy - 5:cy + 5, cx - 5:cx + 5]))  # sharp, byte for byte
        corner = (slice(0, 10), slice(0, 10))
        self.assertLess(float(out[corner].astype(float).std()), float(f[corner].astype(float).std()) * 0.6)  # the corners are blurred
        self.assertTrue(np.array_equal(mod.render(f, 0, dict(params(mod, False), blur=0.0), CTX), f))


def looping_particles():
    """The particle effects that loop every base.LOOP seconds (the text effects play once: tests in test_fx_textfx.py)."""
    return {k: m for k, m in of_kind("particle").items() if not getattr(m, "TEXT_FX", False)}


class ParticleTests(unittest.TestCase):
    def test_particle_layer_rgba_range_and_shape(self):
        self.assertGreaterEqual(len(looping_particles()), 5)
        for eid, mod in looping_particles().items():
            out = mod.layer_rgba(1.3, params(mod), SIZE)
            self.assertEqual(out.shape, (SIZE[1], SIZE[0], 4), eid)
            self.assertEqual(out.dtype, np.uint8, eid)
            a = out[..., 3]
            self.assertGreater(int(a.max()), 0, eid + ": nothing visible")
            self.assertLess(float((a > 0).mean()), 0.95, eid + ": covers the whole picture")
            self.assertTrue(np.all(out[a == 0][:, :3] <= 255))
            self.assertEqual(mod.layer_rgba(1.3, dict(params(mod), opacity=0.0), SIZE)[..., 3].max() if "opacity" in mod.META["params"] else 0, 0, eid + ": opacity 0 must hide it")

    def test_particle_layer_deterministic(self):
        for eid, mod in looping_particles().items():
            p = params(mod)
            a = mod.layer_rgba(2.2, p, SIZE)
            mod.layer_rgba(5.5, p, SIZE)
            self.assertEqual(sha(a), sha(mod.layer_rgba(2.2, p, SIZE)), eid)
            if "seed" in p and eid not in ("dust",):
                self.assertNotEqual(sha(a), sha(mod.layer_rgba(2.2, dict(p, seed=p["seed"] + 5), SIZE)), eid + ": seed ignored")

    def test_particle_layer_loops_seamlessly(self):
        for eid, mod in looping_particles().items():
            p = params(mod)
            for t in (0.5, 3.3):
                self.assertEqual(sha(mod.layer_rgba(t, p, SIZE)), sha(mod.layer_rgba(t + base.LOOP, p, SIZE)), "%s at %s" % (eid, t))
                self.assertEqual(sha(mod.layer_rgba(t, p, SIZE)), sha(mod.layer_rgba(t + 2 * base.LOOP, p, SIZE)), eid)
            self.assertNotEqual(sha(mod.layer_rgba(0.5, p, SIZE)), sha(mod.layer_rgba(0.5 + base.LOOP / 2, p, SIZE)), eid + ": it never moves")


class MotionAndTransitionTests(unittest.TestCase):
    def test_kenburns_keyframes_monotonic_in_range(self):
        mod = registry.get("kenburns")
        for ease in ("linear", "smooth", "in"):
            for z0, z1 in ((1.0, 1.3), (1.4, 1.1)):
                k = mod.keyframes(dict(params(mod, False), zoom_from=z0, zoom_to=z1, ease=ease, pan_x=0.1), 3.0, FPS)
                sc = [x for x in k if x["param"] == "scale"]
                when = [x["when"] for x in sc]
                self.assertEqual(when[0], 0.0)
                self.assertAlmostEqual(when[-1], 3.0)
                self.assertTrue(all(b > a for a, b in zip(when, when[1:])), "time must grow")
                v = [x["value"] for x in sc]
                step = [b - a for a, b in zip(v, v[1:])]
                self.assertTrue(all(s >= -1e-9 for s in step) if z1 > z0 else all(s <= 1e-9 for s in step), (ease, z0, z1))
                self.assertTrue(min(z0, z1) - 1e-9 <= min(v) and max(v) <= max(z0, z1) + 1e-9)
                self.assertAlmostEqual(v[0], z0)
                self.assertAlmostEqual(v[-1], z1)
                self.assertTrue(all(x["interp"] == "linear" for x in k))
                px = [x["value"] for x in k if x["param"] == "center_x"]
                self.assertAlmostEqual(px[-1], min(0.1, (z1 - 1) / 2))
        self.assertFalse([x for x in mod.keyframes(params(mod, False), 2.0, FPS) if x["param"] != "scale"])  # no pan asked: no position keys

    def test_kenburns_no_zoom_below_one(self):
        mod = registry.get("kenburns")
        self.assertTrue(base.check_param("zoom_to", mod.META["params"]["zoom_to"], 0.8))
        self.assertTrue(base.check_param("zoom_from", mod.META["params"]["zoom_from"], 0.8))
        self.assertFalse(base.check_param("zoom_to", mod.META["params"]["zoom_to"], 1.0))

    def test_kenburns_pan_clamped(self):
        mod = registry.get("kenburns")
        k = mod.keyframes(dict(params(mod, False), zoom_from=1.0, zoom_to=1.1, pan_x=0.3, pan_y=-0.3), 3.0, FPS)
        pans = [x["value"] for x in k if x["param"] in ("center_x", "center_y")]
        self.assertTrue(pans)
        self.assertTrue(all(abs(v) <= 0.05 + 1e-9 for v in pans), max(abs(v) for v in pans))
        for x in k:  # at every moment the shift stays inside that moment's own room
            if x["param"] != "scale":
                z = [y["value"] for y in k if y["param"] == "scale" and y["when"] == x["when"]][0]
                self.assertLessEqual(abs(x["value"]), (z - 1) / 2 + 1e-9)

    def test_kenburns_no_black_edge(self):
        import tempfile
        from fx import compose, scene as S
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pic.png")
            Image.new("RGB", (640, 360), (200, 180, 160)).save(path)
            sc = S.empty_scene("IMG001")
            sc["effects"] = [{"id": "e1", "effect": "kenburns", "type": "live", "params": {"zoom_to": 1.1, "pan_x": 0.05, "pan_y": 0.05}, "start": 0.0, "end": None}]
            r = compose.ShotRenderer(sc, "image", path, 2.0, (640, 360), FPS)
            try:
                for t in (0.0, 1.0, 2.0):
                    f = r.frame(t)
                    for y, x in ((0, 0), (0, 639), (359, 0), (359, 639)):
                        self.assertGreater(int(f[y, x].sum()), 0, "black corner at t=%s (%s,%s)" % (t, y, x))
            finally:
                r.close()

    def test_shake_keyframes_seeded(self):
        mod = registry.get("shake")
        p = dict(params(mod), amount=3.0)
        a = mod.keyframes(p, 4.0, FPS)
        self.assertEqual(a, mod.keyframes(p, 4.0, FPS))
        self.assertNotEqual(a, mod.keyframes(dict(p, seed=99), 4.0, FPS))
        for name in ("rotation", "center_x", "center_y"):
            row = [x for x in a if x["param"] == name]
            self.assertEqual((row[0]["when"], row[0]["value"]), (0.0, 0.0))
            self.assertEqual(row[-1]["value"], 0.0)  # it settles
            self.assertTrue(all(b["when"] > c["when"] for c, b in zip(row, row[1:])))
            self.assertTrue(all(0 <= x["when"] <= 4.0 for x in row))
        self.assertLessEqual(max(abs(x["value"]) for x in a if x["param"] == "rotation"), 3.0)
        late = mod.keyframes(dict(p, delay=2.0), 4.0, FPS)
        self.assertTrue(all(x["value"] == 0.0 for x in late if x["when"] <= 2.0))  # nothing moves before the delay
        self.assertTrue(any(x["value"] != 0.0 for x in late))
        short = mod.keyframes(p, 0.2, FPS)  # a very short shot: keys stay inside it
        self.assertTrue(all(x["when"] <= 0.2 + 1e-9 for x in short))

    def test_rotate_drift_keeps_corners_covered(self):
        mod = registry.get("rotate_drift")
        k = mod.keyframes(dict(params(mod, False), angle=4.0), 3.0, FPS)
        self.assertLessEqual(max(abs(x["value"]) for x in k if x["param"] == "rotation"), 4.0)
        self.assertGreater(min(x["value"] for x in k if x["param"] == "scale"), 1.0)

    def test_transition_endpoints_exact(self):
        self.assertGreaterEqual(len(of_kind("transition")), 3)
        a, b = frame(1), frame(2)
        for eid, mod in of_kind("transition").items():
            for sample in (True, False):
                p = params(mod, sample)
                self.assertTrue(np.array_equal(mod.blend(a, b, 0.0, p), a), eid)
                self.assertTrue(np.array_equal(mod.blend(a, b, 1.0, p), b), eid)
                self.assertTrue(np.array_equal(mod.blend(a, b, -0.5, p), a), eid)
                self.assertTrue(np.array_equal(mod.blend(a, b, 1.5, p), b), eid)
                mid = mod.blend(a, b, 0.5, p)
                self.assertEqual((mid.shape, mid.dtype), (a.shape, np.uint8), eid)
                self.assertFalse(np.array_equal(mid, a) or np.array_equal(mid, b), eid)
        d = registry.get("dissolve")
        self.assertTrue(np.array_equal(d.blend(a, b, 0.5, dict(params(d, False))), np.rint((a.astype(float) + b.astype(float)) / 2).astype(np.uint8)))
        w = registry.get("dip_to_white")
        self.assertTrue(np.all(w.blend(a, b, 0.5, params(w, False)) == 255))  # at the middle of a dip the picture is pure white
        self.assertGreater(w.blend(a, b, 0.25, params(w, False)).mean(), a.mean())  # on the way there it brightens

    def test_no_effect_imports_cv2_at_module_top(self):
        for f in glob.glob(os.path.join(K.TOOLS, "fx", "*.py")):
            tree = ast.parse(open(f, encoding="utf-8").read())
            for node in tree.body:  # only module-level statements: imports inside functions are the rule
                names = [a.name.split(".")[0] for a in node.names] if isinstance(node, ast.Import) else ([node.module.split(".")[0]] if isinstance(node, ast.ImportFrom) and node.module else [])
                self.assertNotIn("cv2", names, f)
        code = "import sys; sys.modules['cv2']=None\nfrom fx import registry\nm=registry.load()\nprint(len(m))"
        r = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r)\n%s" % (K.TOOLS, code)], capture_output=True, text=True, cwd=K.TOOLS)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""R1: scene.json (schema, validation, canonical bytes, hash, stale flag, legacy fx-layers.json conversion)."""
import copy, json, os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
from fx import catalog, scene as S  # noqa: E402

CAT = catalog.by_id()


def make(effects=None, **kw):
    s = S.empty_scene("IMG001", "زوم آهسته")
    s["effects"] = effects if effects is not None else [{"id": "e1", "effect": "kenburns", "type": "live", "params": {"zoom_to": 1.2}, "start": 0.0, "end": None}]
    s.update(kw)
    return s


def field_of(scene):
    try:
        S.validate(scene, CAT)
    except S.SceneError as e:
        return e.field, str(e)
    raise AssertionError("scene was accepted")


class SceneTests(unittest.TestCase):
    def test_scene_roundtrip_bytes_lf_utf8(self):
        with K.project() as root:
            s = make(style="سبک گرم")
            path = S.save(root, s, CAT)
            raw = open(path, "rb").read()
            self.assertNotIn(b"\r", raw)
            self.assertTrue(raw.endswith(b"}\n") and not raw.endswith(b"\n\n"))
            self.assertIn("سبک گرم".encode("utf-8"), raw)  # real UTF-8, not \u escapes
            self.assertEqual(json.loads(raw.decode("utf-8")), S.canonical(s))
            self.assertEqual(S.load(root, "IMG001"), S.canonical(s))
            self.assertEqual(list(json.loads(raw)), list(S.KEY_ORDER))
            self.assertTrue(raw.decode().startswith('{\n  "v": 1,\n  "shot": "IMG001"'))  # indent 2, fixed key order

    def test_scene_validate_rejects_unknown_effect(self):
        f, msg = field_of(make([{"id": "e1", "effect": "sparkle_9000", "type": "live", "params": {}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].effect")
        self.assertIn("effects[0].effect", msg)

    def test_scene_validate_rejects_kenburns_pan_too_large(self):
        f, msg = field_of(make([{"id": "e1", "effect": "kenburns", "type": "live", "params": {"zoom_to": 1.1, "pan_x": 0.4}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].params.pan_x")
        self.assertIn("جابه‌جایی", msg)

    def test_scene_validate_rejects_out_of_range_param(self):
        f, msg = field_of(make([{"id": "e1", "effect": "kenburns", "type": "live", "params": {"zoom_to": 9.0}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].params.zoom_to")
        self.assertIn("between", msg)
        f, _ = field_of(make([{"id": "e1", "effect": "kenburns", "type": "live", "params": {"ease": "wobble"}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].params.ease")
        f, _ = field_of(make([{"id": "e1", "effect": "dust", "type": "live", "params": {"count": 2.5}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].params.count")
        f, _ = field_of(make([{"id": "e1", "effect": "dust", "type": "live", "params": {"nope": 1}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].params.nope")

    def test_scene_validate_rejects_bad_shot_id(self):
        for bad in ("IMG1", "img001", "IMG001/../x", "../IMG001", "IMG00A", "", None, 5):
            s = make()
            s["shot"] = bad
            self.assertEqual(field_of(s)[0], "shot", bad)
        for ok in ("IMG001", "IMG0010", "IMG12345"):
            S.validate(dict(make(), shot=ok), CAT)
        with self.assertRaises(S.SceneError):
            S.scene_path("/x", "..\\IMG001")

    def test_scene_validate_type_must_match_catalog(self):
        f, msg = field_of(make([{"id": "e1", "effect": "kenburns", "type": "baked", "params": {}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].type")
        self.assertIn("live", msg)
        f, _ = field_of(make([{"id": "e1", "effect": "vignette", "type": "live", "params": {}, "start": 0.0, "end": None}]))
        self.assertEqual(f, "effects[0].type")

    def test_scene_validate_ids_times_and_transitions(self):
        e = {"id": "e1", "effect": "dust", "type": "live", "params": {}, "start": 0.0, "end": None}
        self.assertEqual(field_of(make([e, dict(e)]))[0], "effects[1].id")
        self.assertEqual(field_of(make([dict(e, start=2.0, end=1.0)]))[0], "effects[0].end")
        self.assertEqual(field_of(make([dict(e, start=-1)]))[0], "effects[0].start")
        self.assertEqual(field_of(make([dict(e, effect="dissolve")]))[0], "effects[0].effect")  # a transition is not an effect of the shot
        self.assertEqual(field_of(make(transition_out={"effect": "dust", "dur": 1}))[0], "transition_out.effect")
        self.assertEqual(field_of(make(transition_out={"effect": "dissolve", "dur": 9}))[0], "transition_out.dur")
        self.assertEqual(field_of(make(speed=0))[0], "speed")
        S.validate(make(transition_out={"effect": "wipe", "dur": 0.8, "params": {"roughness": 0.05}}), CAT)

    def test_cut_in_only(self):
        a, b = make(), make(transition_in={"effect": "wipe", "dur": 0.8})
        self.assertEqual(S.cut_transition(a, b)["effect"], "wipe")

    def test_cut_out_fallback(self):
        a, b = make(transition_out={"effect": "dissolve", "dur": 0.8}), make()
        self.assertEqual(S.cut_transition(a, b)["effect"], "dissolve")
        self.assertIsNone(S.cut_transition(make(), make()))

    def test_transition_in_valid(self):
        self.assertEqual(field_of(make(transition_in={"effect": "dust", "dur": 1}))[0], "transition_in.effect")
        S.validate(make(transition_in={"effect": "dissolve", "dur": 0.8}), CAT)

    def test_scene_hash_stable_across_key_order(self):
        a = make([{"id": "e1", "effect": "kenburns", "type": "live", "params": {"zoom_to": 1.2, "pan_x": 0.1}, "start": 0.0, "end": None}])
        b = {k: a[k] for k in reversed(list(a))}
        b["effects"] = [{k: e[k] for k in reversed(list(e))} for e in b["effects"]]
        b["effects"][0]["params"] = {"pan_x": 0.1, "zoom_to": 1.2}
        self.assertEqual(list(b)[0], "transition_out")
        self.assertEqual(S.canonical_hash(a), S.canonical_hash(b))

    def test_scene_hash_changes_on_param_change(self):
        a = make()
        b = copy.deepcopy(a)
        b["effects"][0]["params"]["zoom_to"] = 1.3
        self.assertNotEqual(S.canonical_hash(a), S.canonical_hash(b))
        c = copy.deepcopy(a)
        c["transition_out"] = {"effect": "dissolve", "dur": 0.8}
        self.assertNotEqual(S.canonical_hash(a), S.canonical_hash(c))

    def test_scene_atomic_save_keeps_old_on_failure(self):
        with K.project() as root:
            path = S.save(root, make(), CAT)
            old = open(path, "rb").read()
            new = make([{"id": "e1", "effect": "dust", "type": "live", "params": {"count": 50}, "start": 0.0, "end": None}])
            with mock.patch("fx.scene.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    S.save(root, new, CAT)
            self.assertEqual(open(path, "rb").read(), old)
            self.assertEqual(os.listdir(os.path.dirname(path)), ["IMG001.scene.json"])  # no half-written temp file left
            with self.assertRaises(S.SceneError):  # an invalid scene is refused before anything is written
                S.save(root, make([{"id": "e1", "effect": "nope", "type": "live", "params": {}, "start": 0, "end": None}]), CAT)
            self.assertEqual(open(path, "rb").read(), old)

    def test_scene_stale_when_request_text_changes(self):
        s = S.empty_scene("IMG001", "زوم آهسته")
        self.assertFalse(S.is_stale(s, "زوم آهسته"))
        self.assertFalse(S.is_stale(s, "  زوم آهسته \n"))  # only real changes count
        self.assertTrue(S.is_stale(s, "زوم سریع"))
        self.assertFalse(S.is_stale(S.empty_scene("IMG001", ""), "هر چیزی"))  # no request was recorded: nothing to compare

    def _legacy(self, root, data):
        os.makedirs(os.path.join(root, "scenario"), exist_ok=True)
        with open(os.path.join(root, "scenario", "fx-layers.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_legacy_fx_layers_converted_in_memory(self):
        with K.project() as root:
            self._legacy(root, {"IMG001": {"cam": {"zoom": [1.0, 1.7], "focus": [0.5, 0.9], "shake": 1.0},
                                           "fx": [{"kind": "leaves_blow", "count": 5, "y": [0.25, 0.75], "dir": 1}, {"kind": "lamp_flicker", "x": 0.7, "y": 0.3, "mode": "flicker"},
                                                  {"kind": "steam", "x": 0.2, "y": 0.8}, {"kind": "stars_twinkle", "region": [0.1, 0.1, 0.9, 0.3]}, {"kind": "bubbles_up", "x": [0.3, 0.7]},
                                                  {"kind": "fire_sparks", "x": 0.5, "y": 0.4}, {"kind": "papers_fly", "x": 0.6, "y": 0.2}, {"kind": "wind_streaks"},
                                                  {"kind": "smoke_puffs", "x": 0.7, "y": 0.2}, {"kind": "glow_pulse", "x": 0.5, "y": 0.5, "r": 0.6, "alpha": 0.1, "color": [255, 190, 120]},
                                                  {"kind": "shimmer", "region": [0.2, 0.2, 0.8, 0.8]}, {"kind": "leaves_fall", "x": [0.4, 0.9]}, {"kind": "unknown_kind"}]}})
            s = S.legacy_to_scene(root, "IMG001", CAT)
            S.validate(s, CAT)  # an equivalent scene that is valid
            got = [(e["effect"], e["params"].get("mode") or e["params"].get("style")) for e in s["effects"]]
            self.assertEqual(got, [("kenburns", None), ("shake", None), ("leaves_fall", "blow"), ("glow_pulse", "flicker"), ("smoke", "steam"), ("shimmer", "stars"), ("bubbles_up", None),
                                   ("fire_sparks", None), ("papers_fly", None), ("wind_streaks", None), ("smoke", "smoke"), ("glow_pulse", "pulse"), ("shimmer", "shimmer"), ("leaves_fall", "fall")])
            kb = s["effects"][0]["params"]
            self.assertEqual((kb["zoom_from"], kb["zoom_to"]), (1.0, 1.7))
            self.assertAlmostEqual(kb["pan_y"], (0.5 - 0.9) * 0.7)  # the focus point stays put while zooming
            self.assertEqual(s["effects"][1]["params"]["delay"], 1.0)
            self.assertIsNone(S.legacy_to_scene(root, "IMG002", CAT))

    def test_legacy_conversion_writes_nothing(self):
        with K.project() as root:
            self._legacy(root, {"IMG001": {"fx": [{"kind": "bubbles_up", "x": [0.3, 0.7], "count": 99}]}})
            before = K.tree(root, skip=())
            s = S.legacy_to_scene(root, "IMG001", CAT)
            self.assertEqual(s["effects"][0]["params"]["count"], 60)  # clamped into the catalog range, so the result stays valid
            self.assertEqual(K.tree(root, skip=()), before)  # not a byte changed, nothing added, the old file still there
            self.assertFalse(os.path.exists(os.path.join(root, "scenario", "fx")))
            self.assertIsNone(S.load(root, "IMG001"))

    def test_scene_save_never_touches_story_txt(self):
        with K.project() as root:
            story = os.path.join(root, "scenario", "story.txt")
            before = open(story, "rb").read()
            mtime = os.stat(story).st_mtime_ns
            S.save(root, make(), CAT)
            S.set_style(root, "warm_cinematic", set(catalog.styles()))
            self.assertEqual(open(story, "rb").read(), before)
            self.assertEqual(os.stat(story).st_mtime_ns, mtime)
            self.assertEqual(sorted(os.listdir(os.path.join(root, "scenario", "fx"))), ["IMG001.scene.json", "_project.json"])

    def test_project_style_roundtrip_and_unknown_style(self):
        with K.project() as root:
            self.assertEqual(S.get_style(root), "")
            S.set_style(root, "calm_documentary", set(catalog.styles()))
            self.assertEqual(S.get_style(root), "calm_documentary")
            self.assertEqual(json.load(open(S.project_path(root))), {"v": 1, "style": "calm_documentary"})
            with self.assertRaises(S.SceneError):
                S.set_style(root, "no_such_style", set(catalog.styles()))
            self.assertEqual(S.get_style(root), "calm_documentary")

    def test_damaged_scene_file_is_a_plain_error(self):
        with K.project() as root:
            p = S.scene_path(root, "IMG001")
            os.makedirs(os.path.dirname(p))
            open(p, "w").write("{not json")
            with self.assertRaises(S.SceneError) as cm:
                S.load(root, "IMG001")
            self.assertEqual(cm.exception.field, "file")

    def test_apply_scene_fills_empty(self):
        from fx import project
        with K.project() as root:
            res = [project.apply_scene_defaults(s, style="calm_documentary") for s in ("scene-01", "scene-02")]
            self.assertEqual(res[0]["filled"] + res[1]["filled"], ["IMG001", "IMG002", "IMG003"])
            st = catalog.styles()["calm_documentary"]
            for shot in K.SHOTS:
                s = S.load(root, shot)
                self.assertEqual([e["effect"] for e in s["effects"]], [d["effect"] for d in st["defaults"]])
                self.assertEqual(s["style"], "calm_documentary")
                self.assertEqual(s["transition_in"]["effect"], st["transition_default"])
                self.assertIsNone(s["transition_out"])

    def test_old_out_is_next_in_and_none_overrides(self):
        a, b = make(), make()
        a["transition_out"] = {"effect": "dissolve", "dur": 0.5}
        self.assertEqual(S.cut_transition(a, b)["effect"], "dissolve")
        b["transition_in"] = "none"
        S.validate(dict(b, shot="IMG002"), CAT)
        self.assertEqual(S.canonical(b)["transition_in"], "none")
        self.assertIsNone(S.cut_transition(a, b))
        with K.project() as root:
            b["shot"] = "IMG002"
            S.save(root, b, CAT)
            self.assertIsNone(S.cut_transition(a, S.load(root, "IMG002")))

    def test_apply_scene_keeps_manual(self):
        from fx import project
        with K.project() as root:
            path = S.save(root, make(), CAT)
            before = open(path, "rb").read()
            r = project.apply_scene_defaults("scene-01", style="calm_documentary")
            self.assertEqual((r["filled"], r["skipped"]), (["IMG002"], ["IMG001"]))
            self.assertEqual(open(path, "rb").read(), before)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
"""Card 057: the live preview reads existing scenes, including legacy transitions, without changing project data."""
import json, os, shutil, subprocess, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fx_testkit as K  # noqa: E402
import fxapi  # noqa: E402
from fx import catalog, scene as S  # noqa: E402

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui")


class LiveFx(unittest.TestCase):
    def setUp(self):
        self.ctx = K.project()
        self.root = self.ctx.__enter__()

    def tearDown(self):
        self.ctx.__exit__(None, None, None)

    def write(self, shot, **kw):
        d = S.empty_scene(shot)
        d.update(kw)
        path = S.scene_path(self.root, shot)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        return path

    def test_existing_and_legacy_data_are_read_without_writing(self):
        self.write("IMG001", transition_out={"effect": "dissolve", "dur": 0.6})
        path = self.write("IMG002", effects=[
            {"id": "e1", "effect": "heat_haze", "type": "baked", "params": {}, "start": 0, "end": None}
        ], sfx=[{"file": "book_01", "at": 1.0}])
        self.write("IMG003", transition_in="none")
        with open(path, "rb") as f:
            before = f.read()
        d = fxapi.fx_live({})["shots"]
        self.assertEqual(d["IMG002"]["transition"], {"effect": "dissolve", "dur": 0.6})
        self.assertEqual(d["IMG002"]["prev"], "IMG001")
        self.assertEqual(d["IMG002"]["scene"]["effects"][0]["effect"], "heat_haze")
        self.assertIsNone(d["IMG003"]["transition"])
        self.assertGreater(d["IMG002"]["dur"], 0)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_book_turn_saved_in_existing_scene(self):
        self.write("IMG002", sfx=[{"file": "book_01", "at": 1.0}])
        scene = fxapi.fx_get({"shot": "IMG002"})["scene"]
        scene = dict(scene, transition_in={"effect": "book_turn", "dur": 0.8})
        fxapi.fx_save({"shot": "IMG002", "scene": scene})
        d = fxapi.fx_live({})["shots"]["IMG002"]
        self.assertEqual(d["transition"]["effect"], "book_turn")
        self.assertEqual(d["scene"]["sfx"], [{"file": "book_01", "at": 1.0}])

    def test_damaged_scene_is_reported(self):
        path = self.write("IMG002")
        with open(path, "w", encoding="utf-8") as f:
            f.write("{broken")
        d = fxapi.fx_live({})["shots"]["IMG002"]
        self.assertTrue(d["problem"])

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_every_catalog_effect_has_a_preview_classification(self):
        with open(os.path.join(UI, "livefx.js"), encoding="utf-8") as f:
            source = f.read()
        start = source.index("const RENDER")
        end = source.index("const CSS")
        ids = list(catalog.by_id())
        js = source[start:end].replace("export function", "function") + "\nconst ids=" + json.dumps(ids) + ";console.log(JSON.stringify(Object.fromEntries(ids.map(i=>[i,previewKind(i)]))));"
        out = json.loads(subprocess.check_output(["node", "-e", js], text=True))
        self.assertEqual({k for k, v in out.items() if v == "render"}, {"heat_haze", "color_grade"})


if __name__ == "__main__":
    unittest.main()

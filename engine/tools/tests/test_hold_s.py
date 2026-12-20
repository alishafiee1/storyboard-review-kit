"""hold_s: the shot stays longer after its last text (a number of seconds, or "auto"); render and Premiere read the same timeline()."""
import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import premiere_export, render  # noqa: E402
from fx import catalog, scene as sc  # noqa: E402
from test_shot_gap import run_tl, scenes  # noqa: E402


def with_scene(hold, text="ا" * 20, start=3.0):
    s = sc.empty_scene("IMG001")
    s["hold_s"] = hold
    s["effects"] = [dict(id="e1", effect="callout", type="live", params={"items": [dict(text=text, x=0.3, y=0.4)]}, start=start, end=None)]
    return s


def tl_with(scene):
    with mock.patch.object(premiere_export, "ROOT", "/nowhere"), mock.patch("fx.scene.load", side_effect=lambda r, shot: scene if shot == "IMG001" else None):
        return run_tl(0.0, scenes())


class HoldS(unittest.TestCase):
    def test_hold_manual(self):
        base = tl_with(with_scene(0))[0]["dur"]
        self.assertAlmostEqual(tl_with(with_scene(2))[0]["dur"] - base, 2.0)

    def test_hold_auto(self):
        self.assertGreaterEqual(tl_with(with_scene("auto"))[0]["dur"], 3 + 1.6 - 1e-9)

    def test_hold_out_of_range(self):
        cat = catalog.by_id()
        for bad in (9, -1, "x"):
            with self.assertRaises(sc.SceneError):
                sc.validate(with_scene(bad), cat)
        sc.validate(with_scene(8), cat)
        sc.validate(with_scene("auto"), cat)

    def test_render_premiere_same_length(self):
        scene = with_scene(2)
        tl = tl_with(scene)
        with mock.patch("fx.project.scene_for", return_value=(scene, "file")):
            shots = render.prepare(tl, 25, catalog.by_id(), "/nowhere")
        xml = premiere_export.clip(1, "a", "u", tl[0]["start"], tl[0]["dur"], 25, "video")
        self.assertEqual(shots[0]["L"], round(tl[1]["start"] * 25))  # render: the shot lasts until the next one starts
        self.assertIn("<end>%d</end>" % shots[0]["L"], xml)  # Premiere: same frames


if __name__ == "__main__":
    unittest.main()

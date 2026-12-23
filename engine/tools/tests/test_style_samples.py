import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import style_samples as ss  # noqa: E402


def load(sid):
    with open(os.path.join(ss.STYLES, sid + ".json"), encoding="utf-8") as f:
        return json.load(f)


class StyleSamples(unittest.TestCase):
    def test_plan_uses_style_defaults(self):
        style = load("calm_documentary")
        plan = ss.plan_sample(style)
        self.assertEqual(len(plan["shots"]), 3)
        want = [(d["effect"], d["params"]) for d in style["defaults"]]
        for s in plan["shots"]:
            self.assertEqual([(e["effect"], e["params"]) for e in s["scene"]["effects"]], want)
        self.assertEqual(plan["shots"][0]["scene"]["transition_out"]["effect"], style["transition_default"])

    def test_sample_length(self):
        ffprobe = shutil.which("ffprobe")
        if not ffprobe:
            self.skipTest("no ffprobe")
        p = os.path.join(ss.STYLES, "samples", "calm_documentary.mp4")
        out = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                             capture_output=True, text=True, check=True).stdout
        self.assertTrue(9 <= float(out) <= 11, out)

    def test_sample_key_points_to_file(self):
        for sid in ss.active_ids():
            d = load(sid)
            self.assertIn("sample", d, sid)
            p = os.path.join(ss.STYLES, d["sample"])
            self.assertTrue(os.path.isfile(p), p)
            self.assertLess(os.path.getsize(p), 1024 * 1024, p)


if __name__ == "__main__":
    unittest.main()

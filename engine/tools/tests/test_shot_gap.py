"""shot_gap_s: silence between the last narrator line of a shot and the first of the next; the previous shot gets longer."""
import json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audioplan, premiere_export  # noqa: E402


def scenes(second_has_voice=True):
    say = lambda i: dict(k="say", id=i, fa="یک دو سه", en="", sp="a")
    img = lambda i: dict(id=i, off=False, pick="", fx="")
    blocks = [dict(items=[say("V1")], images=[img("IMG001")]), dict(items=[say("V2")] if second_has_voice else [], images=[img("IMG002")])]
    return [dict(id="scene-01", title="t", fx="", off=False, voice_pick={}, blocks=blocks)]


def run_tl(shot, sc):
    with mock.patch.object(premiere_export, "scan_images", return_value={}), mock.patch.object(premiere_export, "audio_index", return_value={}), \
            mock.patch.object(premiere_export, "story_scenes", return_value=sc), mock.patch.object(premiere_export, "read_lines", return_value=[]), \
            mock.patch.object(premiere_export, "resolve", side_effect=lambda k, i, *a, **kw: dict(path="/x/%s.mp3" % i) if k == "voice" else None), \
            mock.patch.object(premiere_export, "mp3_seconds", return_value=2.0), \
            mock.patch.object(audioplan, "voice_gap", return_value=0.6), mock.patch.object(audioplan, "shot_gap", return_value=shot):
        return premiere_export.timeline("fa")


class ShotGap(unittest.TestCase):
    def test_default_is_08(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(audioplan.shot_gap(d), 0.8)

    def test_read_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "scenario"))
            for val, want in ((1.5, 1.5), (-1, 0.8), ("x", 0.8), (None, 0.8)):
                json.dump(dict(shot_gap_s=val), open(os.path.join(d, "scenario", "audio.json"), "w"))
                self.assertEqual(audioplan.shot_gap(d), want)

    def test_previous_shot_longer(self):
        a, b = run_tl(0.0, scenes()), run_tl(0.8, scenes())
        self.assertAlmostEqual(b[0]["dur"] - a[0]["dur"], 0.8)
        self.assertAlmostEqual(b[1]["dur"], a[1]["dur"])
        self.assertAlmostEqual(b[1]["start"], 2.8)
        self.assertAlmostEqual(b[1]["voices"][0]["start"], 2.8)

    def test_no_gap_when_next_shot_silent(self):
        self.assertAlmostEqual(run_tl(0.8, scenes(False))[0]["dur"], 2.0)


if __name__ == "__main__":
    unittest.main()

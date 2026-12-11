"""voice_gap_s: silence between narrator lines, one timeline for the render and the Premiere XML."""
import json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audioplan, premiere_export  # noqa: E402


def scenes():
    items = [dict(k="say", id="V1", fa="یک دو سه", en="", sp="a"), dict(k="say", id="V2", fa="چهار پنج شش", en="", sp="a")]
    return [dict(id="scene-01", title="t", fx="", off=False, voice_pick={}, blocks=[dict(items=items, images=[dict(id="IMG001", off=False, pick="", fx="")])])]


class VoiceGap(unittest.TestCase):
    def run_tl(self, gap):
        with mock.patch.object(premiere_export, "scan_images", return_value={}), mock.patch.object(premiere_export, "audio_index", return_value={}), \
                mock.patch.object(premiere_export, "story_scenes", return_value=scenes()), mock.patch.object(premiere_export, "read_lines", return_value=[]), \
                mock.patch.object(premiere_export, "resolve", return_value=None), mock.patch.object(audioplan, "voice_gap", return_value=gap):
            return premiere_export.timeline("fa")[0]

    def test_default_is_06(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(audioplan.voice_gap(d), 0.6)

    def test_read_from_audio_json(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "scenario"))
            json.dump(dict(voice_gap_s=1.25), open(os.path.join(d, "scenario", "audio.json"), "w"))
            self.assertEqual(audioplan.voice_gap(d), 1.25)

    def test_shot_longer_by_one_gap(self):
        base, gapped = self.run_tl(0.0), self.run_tl(0.6)
        self.assertAlmostEqual(gapped["dur"] - base["dur"], 0.6)

    def test_voices_start_after_gap(self):
        with mock.patch.object(premiere_export, "resolve", side_effect=lambda k, i, *a, **kw: dict(path="/x/%s.mp3" % i)), \
                mock.patch.object(premiere_export, "mp3_seconds", return_value=2.0):
            with mock.patch.object(premiere_export, "scan_images", return_value={}), mock.patch.object(premiere_export, "audio_index", return_value={}), \
                    mock.patch.object(premiere_export, "story_scenes", return_value=scenes()), mock.patch.object(premiere_export, "read_lines", return_value=[]), \
                    mock.patch.object(audioplan, "voice_gap", return_value=0.6):
                e = premiere_export.timeline("fa")[0]
        self.assertEqual([v["start"] for v in e["voices"]], [0.0, 2.6])
        self.assertAlmostEqual(e["dur"], 4.6)


if __name__ == "__main__":
    unittest.main()

# -*- coding: utf-8 -*-
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import jobs, samples

MODEL, VOICE = "elevenlabs/eleven-v4-turbo", "george"


class SampleReuse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for p in (mock.patch.object(samples, "store_dir", return_value=os.path.join(self.tmp.name, "store")),
                  mock.patch.object(samples, "ROOT", self.tmp.name),
                  mock.patch("tts.voice_problem", return_value=""),
                  mock.patch("voices.load_key", return_value="k")):
            p.start()
            self.addCleanup(p.stop)

    def call(self, **kw):
        return jobs.api_sample(dict(model=MODEL, voice=VOICE, **kw))

    def test_second_call_does_not_synth_and_spaces_are_normalised(self):
        with mock.patch("tts.synth", return_value=b"ID3abc") as s:
            a = self.call(lang="en", text="hi   there")
            b = self.call(lang="en", text=" hi there ")
            self.assertEqual(s.call_count, 1)
            self.assertEqual(a["url"], b["url"])
            self.assertTrue(b["cached"])
            self.call(lang="fa", text="hi there")  # other language = other sample
            self.assertEqual(s.call_count, 2)

    def test_legacy_project_file_is_default_persian_sample(self):
        d = os.path.join(self.tmp.name, "audio", "_samples")
        os.makedirs(d)
        name = "elevenlabs_eleven-v4-turbo__george.mp3".replace("elevenlabs_", "elevenlabs_")
        name = samples._safe(MODEL) + "__" + VOICE + ".mp3"
        open(os.path.join(d, name), "wb").write(b"ID3")
        with mock.patch("tts.synth") as s:
            r = self.call()
            s.assert_not_called()
        self.assertEqual(r["url"], "audio/_samples/" + name)
        self.assertEqual(len(jobs.api_sample_list(dict(model=MODEL, voice=VOICE))["samples"]), 1)

    def test_list_only_same_model_and_voice(self):
        with mock.patch("tts.synth", return_value=b"ID3"):
            self.call(lang="en")
            self.call(lang="en", text="custom words")
            jobs.api_sample(dict(model=MODEL, voice="other"))
        rows = jobs.api_sample_list(dict(model=MODEL, voice=VOICE))["samples"]
        self.assertEqual(sorted(r["text"] for r in rows), sorted([samples.TEXTS["en"], "custom words"]))
        self.assertEqual(len(jobs.api_sample_list(dict(model=MODEL, voice="nobody"))["samples"]), 0)

    def test_file_path_rejects_traversal(self):
        self.assertIsNone(samples.file_path("../x.mp3"))


if __name__ == "__main__":
    unittest.main()

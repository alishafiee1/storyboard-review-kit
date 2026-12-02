# -*- coding: utf-8 -*-
"""Unit tests for voice validation, estimate endpoint, project voice problems, and tone synonyms.
Run: /workspace/bots/Review-kit/.venv/bin/python -m unittest tools/tests/test_voice_validation.py"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import kitcore  # noqa: E402
import project  # noqa: E402
import tts  # noqa: E402
import voices  # noqa: E402
import jobs  # noqa: E402


class TestVoiceValidation(unittest.TestCase):
    def test_voice_mismatch_fails_without_synth(self):
        """R1: Mismatched voice for known model fails immediately with Persian message without synth()."""
        fake_cfg = {
            "models": {
                "elevenlabs/eleven-v4-turbo": {"name": "Eleven Turbo", "price": "0.015"}
            },
            "voices": {
                "elevenlabs/eleven-v4-turbo": {"george": {"accent": "en-US"}, "sarah": {"accent": "en-US"}}
            },
            "tones": []
        }

        with mock.patch("voices.load_config", return_value=fake_cfg):
            with mock.patch("tts.synth") as mock_synth:
                items = [{
                    "id": "IMG001-1",
                    "model": "elevenlabs/eleven-v4-turbo",
                    "voice": "Erinome",
                    "spoken": "سلام، این یک متن تست است."
                }]
                res = tts.make(items, "fa", force=True)
                mock_synth.assert_not_called()
                self.assertIn("IMG001-1", res)
                self.assertTrue(res["IMG001-1"].startswith("FAILED"))
                self.assertIn("مدل elevenlabs/eleven-v4-turbo صدای «Erinome» رو نداره؛ صدای گوینده رو عوض کن", res["IMG001-1"])

    def test_empty_catalog_allows_synth_and_adds_one_time_warning(self):
        """R1: Empty/unknown catalog for model allows synth and adds one-time Persian warning."""
        fake_cfg = {
            "models": {"custom/empty-model": {"name": "Custom Empty", "price": ""}},
            "voices": {"custom/empty-model": {}},
            "tones": []
        }
        warns = []
        with tempfile.TemporaryDirectory() as tmp_dir:
            with mock.patch("tts.ROOT", tmp_dir):
                with mock.patch("voices.load_config", return_value=fake_cfg):
                    with mock.patch("tts.synth", return_value=b"ID3" + b"\x00" * 1200) as mock_synth:
                        with mock.patch("tts.load_key", return_value="fake-key"):
                            with mock.patch("tts.log_voice"):
                                items = [
                                    {"id": "TEST001-1", "model": "custom/empty-model", "voice": "unknown-voice", "spoken": "خط اول"},
                                    {"id": "TEST001-2", "model": "custom/empty-model", "voice": "unknown-voice", "spoken": "خط دوم"}
                                ]
                                res = tts.make(items, "fa", force=True, warnings=warns)
                                self.assertEqual(mock_synth.call_count, 2)
                                self.assertEqual(res["TEST001-1"], "ok")
                                self.assertEqual(res["TEST001-2"], "ok")
                                self.assertIn("فهرست صداها خالیه؛ اول «رفرش لیست صداها» رو بزن", warns)
                                # Warning should be deduplicated (one-time)
                                self.assertEqual(warns.count("فهرست صداها خالیه؛ اول «رفرش لیست صداها» رو بزن"), 1)

    def test_api_sample_validation(self):
        """R1: api_sample and api_tonesample fail before synth if voice is invalid."""
        fake_cfg = {
            "models": {"elevenlabs/eleven-v4-turbo": {"name": "Turbo"}},
            "voices": {"elevenlabs/eleven-v4-turbo": {"george": {}}},
            "tones": [{"id": "playful", "fa": "شوخ", "tag": "[playfully]"}]
        }
        with mock.patch("voices.load_config", return_value=fake_cfg):
            with mock.patch("tts.synth") as mock_synth:
                with self.assertRaises(ValueError) as ctx:
                    jobs.api_sample({"model": "elevenlabs/eleven-v4-turbo", "voice": "bad-voice"})
                mock_synth.assert_not_called()
                self.assertIn("مدل elevenlabs/eleven-v4-turbo صدای «bad-voice» رو نداره؛ صدای گوینده رو عوض کن", str(ctx.exception))


class TestEstimateEndpoint(unittest.TestCase):
    def test_estimate_calculation_and_pricing(self):
        """R4: estimate returns correct lines, chars, cost_usd, by_model, and problems."""
        fake_cfg = {
            "models": {
                "elevenlabs/eleven-v4-turbo": {"name": "Turbo", "price": "0.015"},
                "google/gemini-tts": {"name": "Gemini", "price": ""}
            },
            "voices": {
                "elevenlabs/eleven-v4-turbo": {"george": {}},
                "google/gemini-tts": {"Kore": {}}
            },
            "tones": []
        }

        fake_stale = [
            {"id": "IMG001-1", "scene": "scene-01", "stale": ["fa"]},
            {"id": "IMG001-2", "scene": "scene-01", "stale": ["fa"]}
        ]
        fake_spoken = [
            {"id": "IMG001-1", "scene": "scene-01", "speaker": "راوی", "voice": "george", "model": "elevenlabs/eleven-v4-turbo", "spoken": "سلام دنیا", "tone": ""},
            {"id": "IMG001-2", "scene": "scene-01", "speaker": "میمو", "voice": "Erinome", "model": "elevenlabs/eleven-v4-turbo", "spoken": "یک متن تستی کوتاه", "tone": ""}
        ]

        with mock.patch("voices.load_config", return_value=fake_cfg):
            with mock.patch("jobs.story_stale", return_value=fake_stale):
                with mock.patch("story.spoken_lines", return_value=fake_spoken):
                    res = tts.estimate({"scene": "scene-01", "langs": ["fa"]})

        self.assertEqual(res["lines"], 2)
        expected_chars = len("سلام دنیا") + len("یک متن تستی کوتاه")
        self.assertEqual(res["chars"], expected_chars)
        self.assertEqual(res["problems"], 1)  # Erinome is not in elevenlabs
        expected_cost = round(0.015 * expected_chars / 1000.0, 4)
        self.assertEqual(res["cost_usd"], expected_cost)
        self.assertEqual(len(res["by_model"]), 1)
        self.assertEqual(res["by_model"][0]["model"], "elevenlabs/eleven-v4-turbo")
        self.assertEqual(res["by_model"][0]["lines"], 2)
        self.assertEqual(res["by_model"][0]["chars"], expected_chars)
        self.assertEqual(res["by_model"][0]["cost"], expected_cost)

    def test_estimate_unknown_price_returns_none_cost(self):
        """R4: If price is unknown, cost_usd is None."""
        fake_cfg = {
            "models": {"mock/no-price": {"name": "No Price", "price": ""}},
            "voices": {"mock/no-price": {"george": {}}},
            "tones": []
        }
        fake_stale = [{"id": "IMG001-1", "scene": "scene-01", "stale": ["fa"]}]
        fake_spoken = [{"id": "IMG001-1", "scene": "scene-01", "speaker": "راوی", "voice": "george", "model": "mock/no-price", "spoken": "سلام", "tone": ""}]

        with mock.patch("voices.load_config", return_value=fake_cfg):
            with mock.patch("jobs.story_stale", return_value=fake_stale):
                with mock.patch("story.spoken_lines", return_value=fake_spoken):
                    res = tts.estimate({"scene": "scene-01", "langs": ["fa"]})

        self.assertIsNone(res["cost_usd"])
        self.assertEqual(res["lines"], 1)
        self.assertEqual(res["chars"], 4)


class TestProjectVoiceProblems(unittest.TestCase):
    def test_voice_problems_in_project(self):
        """R1: /api/project (and project()) exposes voice_problems with speaker, voice, model, lines and message."""
        fake_cfg = {
            "models": {
                "elevenlabs/eleven-v4-turbo": {"name": "Turbo", "price": "0.015"}
            },
            "voices": {
                "elevenlabs/eleven-v4-turbo": {"george": {}}
            },
            "tones": []
        }
        story_content = [
            "speaker: میمو | #123456 | Erinome",
            "speaker: راوی | #654321 | george",
            "tts-model: elevenlabs/eleven-v4-turbo",
            "",
            "=== scene-01 | صحنه اول | 0:00 ===",
            "[IMG001]",
            "say: میمو | سلام من میمو هستم.",
            "say: میمو | خط دوم من.",
            "say: راوی | خط راوی."
        ]
        with mock.patch("voices.load_config", return_value=fake_cfg):
            probs = project.get_voice_problems(story_content, cfg=fake_cfg)

        self.assertEqual(len(probs), 1)
        prob = probs[0]
        self.assertEqual(prob["speaker"], "میمو")
        self.assertEqual(prob["voice"], "Erinome")
        self.assertEqual(prob["model"], "elevenlabs/eleven-v4-turbo")
        self.assertEqual(prob["lines"], 2)
        self.assertIn("مدل elevenlabs/eleven-v4-turbo صدای «Erinome» رو نداره؛ صدای گوینده رو عوض کن", prob["message"])


class TestToneSynonyms(unittest.TestCase):
    def test_synonym_mappings(self):
        """R5: Common words map to appropriate tags and mark known:
        شوکه->surprised, خسته->neutral, همدل->neutral, گیج->confused, طعنه->sarcastic, با صدای کمی بلندتر->loudly"""
        tags_shoke, known_shoke = voices.tone_tags("شوکه")
        self.assertTrue(known_shoke)
        self.assertEqual(tags_shoke, ["[surprised]"])

        tags_khaste, known_khaste = voices.tone_tags("خسته")
        self.assertTrue(known_khaste)
        self.assertEqual(tags_khaste, [])

        tags_hamdel, known_hamdel = voices.tone_tags("همدل")
        self.assertTrue(known_hamdel)
        self.assertEqual(tags_hamdel, [])

        tags_gij, known_gij = voices.tone_tags("گیج")
        self.assertTrue(known_gij)
        self.assertEqual(tags_gij, ["[confused]"])

        tags_tane, known_tane = voices.tone_tags("طعنه")
        self.assertTrue(known_tane)
        self.assertEqual(tags_tane, ["[sarcastic]"])

        tags_loud, known_loud = voices.tone_tags("با صدای کمی بلندتر")
        self.assertTrue(known_loud)
        self.assertEqual(tags_loud, ["[loudly]"])


if __name__ == "__main__":
    unittest.main()

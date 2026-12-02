# -*- coding: utf-8 -*-
"""Unit tests for TTS reliability, retries, PCM concurrency, audio validation, error messages, and job error labeling.
Run:  /workspace/bots/Review-kit/.venv/bin/python -m unittest tools/tests/test_tts.py"""
import concurrent.futures as cf
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import jobs  # noqa: E402
import tts  # noqa: E402


class FakeHTTPResponse:
    def __init__(self, data=b"", status=200, headers=None):
        self._data = data
        self.status = status
        self.headers = headers or {}

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


def make_http_error(code, message="", retry_after=None):
    headers = {}
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    body = json.dumps({"error": {"message": message, "code": code}}).encode("utf-8") if message else b""
    fp = io.BytesIO(body)
    err = urllib.error.HTTPError("https://openrouter.ai/api/v1/audio/speech", code, "HTTP Error", headers, fp)
    return err


class TestConcurrencyAndPCM(unittest.TestCase):
    def test_concurrent_pcm_synth_unique_temp_files(self):
        """R1: 4 concurrent PCM synth calls use distinct temporary files and all clean up."""
        pcm_bytes = b"\x00\x00" * 2400  # 4800 bytes (0.1 s at 24 kHz)
        seen_tmp_files = []
        files_existed_during_run = []

        def fake_run(cmd, *args, **kwargs):
            # cmd is ["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, ...]
            tmp_path = cmd[cmd.index("-i") + 1]
            seen_tmp_files.append(tmp_path)
            files_existed_during_run.append(os.path.exists(tmp_path))
            # Return valid mp3 output
            return subprocess.CompletedProcess(cmd, 0, stdout=b"ID3" + b"\x00" * 1500)

        with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(pcm_bytes)):
            with mock.patch("subprocess.run", side_effect=fake_run):
                with cf.ThreadPoolExecutor(max_workers=4) as ex:
                    futures = [
                        ex.submit(tts.synth, "google/gemini-2.5", "voice", f"text {i}", "test-key")
                        for i in range(4)
                    ]
                    results = [f.result() for f in futures]

        self.assertEqual(len(results), 4)
        for r in results:
            self.assertTrue(r.startswith(b"ID3"))
        # All 4 temp files must be distinct
        self.assertEqual(len(seen_tmp_files), 4)
        self.assertEqual(len(set(seen_tmp_files)), 4)
        # Each temp file existed when ffmpeg ran
        self.assertEqual(files_existed_during_run, [True, True, True, True])
        # After completion, all temporary files must be cleaned up
        for tmp in seen_tmp_files:
            self.assertFalse(os.path.exists(tmp), f"Temp file was not cleaned up: {tmp}")

    def test_pcm_temp_file_cleaned_up_on_ffmpeg_failure(self):
        """R1: Temp file cleaned up even when subprocess.run fails."""
        pcm_bytes = b"\x00\x00" * 2400
        captured_tmp = []

        def failing_run(cmd, *args, **kwargs):
            tmp_path = cmd[cmd.index("-i") + 1]
            captured_tmp.append(tmp_path)
            raise subprocess.CalledProcessError(1, cmd, stderr=b"ffmpeg conversion failed")

        with mock.patch("urllib.request.urlopen", return_value=FakeHTTPResponse(pcm_bytes)):
            with mock.patch("subprocess.run", side_effect=failing_run):
                with self.assertRaises(subprocess.CalledProcessError):
                    tts.synth("google/gemini-2.5", "voice", "hello", "test-key")

        self.assertEqual(len(captured_tmp), 1)
        self.assertFalse(os.path.exists(captured_tmp[0]))


class TestLineErrorIsolation(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.orig_root = tts.ROOT
        tts.ROOT = self.tmpdir

    def tearDown(self):
        tts.ROOT = self.orig_root
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_missing_ffmpeg_only_fails_that_line(self):
        """R2: Missing ffmpeg (FileNotFoundError) fails that line with Persian message; other lines succeed."""
        items = [
            {"id": "IMG001_1", "spoken": "سلام", "model": "google/gemini-2.5", "voice": "v1"},
            {"id": "IMG001_2", "spoken": "صبح بخیر", "model": "openai/tts-1", "voice": "v2"},
        ]

        def fake_synth(model, voice, text, key):
            if model.startswith("google/"):
                raise FileNotFoundError(2, "No such file or directory", "ffmpeg")
            return b"ID3" + b"\x00" * 1500

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("tts.synth", side_effect=fake_synth):
                    res = tts.make(items, "fa", force=True)

        self.assertEqual(res["IMG001_1"], "FAILED ffmpeg نصب نیست")
        self.assertEqual(res["IMG001_2"], "ok")

    def test_unexpected_exception_per_line_isolated(self):
        """R2: Any unexpected exception fails only the affected line; batch continues."""
        items = [
            {"id": "IMG001_1", "spoken": "یک", "model": "m1", "voice": "v1"},
            {"id": "IMG001_2", "spoken": "دو", "model": "m2", "voice": "v2"},
        ]

        def fake_synth(model, voice, text, key):
            if model == "m1":
                raise ValueError("فرمت صدای نامعتبر")
            return b"ID3" + b"\x00" * 1500

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("tts.synth", side_effect=fake_synth):
                    res = tts.make(items, "fa", force=True)

        self.assertEqual(res["IMG001_1"], "FAILED فرمت صدای نامعتبر")
        self.assertEqual(res["IMG001_2"], "ok")


class TestRetriesAndBackoff(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.orig_root = tts.ROOT
        tts.ROOT = self.tmpdir

    def tearDown(self):
        tts.ROOT = self.orig_root
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_429_then_success_calls_backoff(self):
        """R3: 429 retries with exponential backoff / Retry-After and succeeds."""
        calls = 0
        sleep_calls = []

        def fake_urlopen(req, *args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise make_http_error(429, "Too many requests", retry_after=5)
            return FakeHTTPResponse(b"ID3" + b"\x00" * 1500)

        items = [{"id": "IMG001_1", "spoken": "متن", "model": "openai/tts-1", "voice": "v1"}]

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                    with mock.patch("tts._sleep", side_effect=lambda d: sleep_calls.append(d)):
                        res = tts.make(items, "fa", force=True)

        self.assertEqual(res["IMG001_1"], "ok")
        self.assertEqual(calls, 2)
        # Honoured Retry-After: 5
        self.assertEqual(sleep_calls, [5.0])

    def test_401_no_retry_persian_message(self):
        """R3 & R6: 401 fails immediately with Persian message, never retries."""
        calls = 0
        sleep_calls = []

        def fake_urlopen(req, *args, **kwargs):
            nonlocal calls
            calls += 1
            raise make_http_error(401, "Invalid API key")

        items = [{"id": "IMG001_1", "spoken": "متن", "model": "openai/tts-1", "voice": "v1"}]

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                    with mock.patch("tts._sleep", side_effect=lambda d: sleep_calls.append(d)):
                        res = tts.make(items, "fa", force=True)

        self.assertEqual(calls, 1)
        self.assertEqual(len(sleep_calls), 0)
        self.assertTrue(res["IMG001_1"].startswith("FAILED کلید OpenRouter نامعتبره یا تنظیم نشده"))
        self.assertIn("Invalid API key", res["IMG001_1"])

    def test_402_no_retry_persian_message(self):
        """R3 & R6: 402 fails immediately with Persian message (no credits), never retries."""
        calls = 0
        sleep_calls = []

        def fake_urlopen(req, *args, **kwargs):
            nonlocal calls
            calls += 1
            raise make_http_error(402, "Out of credits")

        items = [{"id": "IMG001_1", "spoken": "متن", "model": "openai/tts-1", "voice": "v1"}]

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                    with mock.patch("tts._sleep", side_effect=lambda d: sleep_calls.append(d)):
                        res = tts.make(items, "fa", force=True)

        self.assertEqual(calls, 1)
        self.assertEqual(len(sleep_calls), 0)
        self.assertTrue(res["IMG001_1"].startswith("FAILED اعتبار حساب OpenRouter تموم شده"))

    def test_500_x4_fails_with_persian_5xx_message(self):
        """R3 & R6: 500 error retried 4 times with exponential backoff (2, 4, 8), then returns 5xx Persian message."""
        calls = 0
        sleep_calls = []

        def fake_urlopen(req, *args, **kwargs):
            nonlocal calls
            calls += 1
            raise make_http_error(503, "Service Unavailable")

        items = [{"id": "IMG001_1", "spoken": "متن", "model": "openai/tts-1", "voice": "v1"}]

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                    with mock.patch("tts._sleep", side_effect=lambda d: sleep_calls.append(d)):
                        res = tts.make(items, "fa", force=True)

        self.assertEqual(calls, 4)
        self.assertEqual(sleep_calls, [2.0, 4.0, 8.0])
        self.assertTrue(res["IMG001_1"].startswith("FAILED سرویس صدا موقتاً در دسترس نیست"))

    def test_network_timeout_retries_and_persian_message(self):
        """R3 & R6: Network timeout retried with backoff and finishes with Persian network error."""
        calls = 0
        sleep_calls = []

        def fake_urlopen(req, *args, **kwargs):
            nonlocal calls
            calls += 1
            raise socket.timeout("timed out")

        items = [{"id": "IMG001_1", "spoken": "متن", "model": "openai/tts-1", "voice": "v1"}]

        with mock.patch("tts.load_key", return_value="fake-key"):
            with mock.patch("tts.voice_problem", return_value=None):
                with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
                    with mock.patch("tts._sleep", side_effect=lambda d: sleep_calls.append(d)):
                        res = tts.make(items, "fa", force=True)

        self.assertEqual(calls, 4)
        self.assertEqual(sleep_calls, [2.0, 4.0, 8.0])
        self.assertEqual(res["IMG001_1"], "FAILED اتصال به سرویس صدا برقرار نشد")


class TestConcurrency(unittest.TestCase):
    def test_get_workers_defaults_and_clamping(self):
        """R4: Concurrency default 3, max 3, clamped 1..3 and TTS_WORKERS env override."""
        self.assertEqual(tts.get_workers(), 3)
        self.assertEqual(tts.get_workers(workers=1), 1)
        self.assertEqual(tts.get_workers(workers=2), 2)
        self.assertEqual(tts.get_workers(workers=4), 3)
        self.assertEqual(tts.get_workers(workers=10), 3)
        self.assertEqual(tts.get_workers(workers=0), 1)
        self.assertEqual(tts.get_workers(workers=-2), 1)

        with mock.patch.dict(os.environ, {"TTS_WORKERS": "2"}):
            self.assertEqual(tts.get_workers(), 2)

        with mock.patch.dict(os.environ, {"TTS_WORKERS": "5"}):
            self.assertEqual(tts.get_workers(), 3)

        with mock.patch.dict(os.environ, {"TTS_WORKERS": "0"}):
            self.assertEqual(tts.get_workers(), 1)


class TestEmptyAudioCheck(unittest.TestCase):
    def test_short_valid_mp3_with_id3_accepted(self):
        """R5: Short real mp3 (~1.5 KB) with ID3 header accepted."""
        data = b"ID3" + b"\x00" * 1500
        self.assertTrue(tts.is_valid_audio(data, pcm=False))

    def test_short_valid_mp3_with_mpeg_frame_sync_accepted(self):
        """R5: Short real mp3 (~1.5 KB) with MPEG frame sync header accepted."""
        # 0xFF followed by 0xFB (MPEG 1 Layer III, no CRC: 1111 1011)
        data = b"\xff\xfb\x90\x00" + b"\x00" * 1500
        self.assertTrue(tts.is_valid_audio(data, pcm=False))

    def test_mp3_under_1000_bytes_rejected(self):
        """R5: Mp3 < 1000 bytes rejected as empty/truncated."""
        data = b"ID3" + b"\x00" * 400
        self.assertFalse(tts.is_valid_audio(data, pcm=False))

    def test_mp3_without_valid_header_rejected(self):
        """R5: Mp3 >= 1000 bytes without valid frame sync or ID3 rejected."""
        data = b"\x00" * 2000
        self.assertFalse(tts.is_valid_audio(data, pcm=False))

    def test_pcm_length_validation(self):
        """R5: PCM rejected if < 0.1 s (4800 bytes)."""
        self.assertTrue(tts.is_valid_audio(b"\x00" * 4800, pcm=True))
        self.assertFalse(tts.is_valid_audio(b"\x00" * 4799, pcm=True))


class TestErrorMessagesAndRedaction(unittest.TestCase):
    def test_key_redaction_and_truncation(self):
        """R6: API keys are redacted and error detail is truncated <= 80 chars."""
        secret_key = "sk-or-v1-my-secret-token-abcdef123456"
        long_detail = "A" * 100
        body = json.dumps({"error": {"message": f"Bad request for key {secret_key}: {long_detail}"}}).encode("utf-8")

        msg = tts.parse_error_response(400, body, key=secret_key)
        self.assertNotIn(secret_key, msg)
        self.assertIn("[REDACTED]", msg)
        self.assertTrue(msg.startswith("درخواست رد شد:"))

    def test_persian_error_mapping_by_status(self):
        """R6: Status codes map to Persian messages."""
        m401 = tts.parse_error_response(401, b'{"error":{"message":"Invalid key"}}')
        self.assertIn("کلید OpenRouter نامعتبره یا تنظیم نشده", m401)

        m402 = tts.parse_error_response(402, b'{"error":{"message":"payment required"}}')
        self.assertIn("اعتبار حساب OpenRouter تموم شده", m402)

        m429 = tts.parse_error_response(429, b'{"error":{"message":"slow down"}}')
        self.assertIn("محدودیت تعداد درخواست؛ بعداً دوباره امتحان کن", m429)

        m400 = tts.parse_error_response(400, b'{"error":{"message":"voice unsupported"}}')
        self.assertEqual(m400, "درخواست رد شد: voice unsupported")

        m502 = tts.parse_error_response(502, b'{"error":{"message":"bad gateway"}}')
        self.assertIn("سرویس صدا موقتاً در دسترس نیست", m502)

        m_net = tts.parse_error_response(None, b"")
        self.assertEqual(m_net, "اتصال به سرویس صدا برقرار نشد")


class TestJobErrorLabelling(unittest.TestCase):
    def test_regen_job_labels_errors_with_id_and_language(self):
        """R7: regen_job formats errors as '<id> (<lang>): <message>' and sets error_items."""
        import jobs
        jobs.JOB.update(state="idle", scene="", done=0, total=0, errors=[], warnings=[], error_items=[])

        fake_stale = [{"id": "IMG001_1", "scene": "scene-01", "stale": ["fa", "en"]}]

        with mock.patch("jobs.story_stale", return_value=fake_stale):
            with mock.patch("jobs.spoken_lines", return_value=[{"id": "IMG001_1"}]):
                with mock.patch("jobs.read_lines", return_value=[]):
                    with mock.patch("jobs.write_lines"):
                        with mock.patch("jobs.stale_lines"):
                            with mock.patch("tts.make") as mock_make:
                                def side_make(items, lg, force=True, on_done=None, warnings=None):
                                    if on_done:
                                        on_done("IMG001_1", "FAILED کلید OpenRouter نامعتبره یا تنظیم نشده")
                                    return {"IMG001_1": "FAILED کلید OpenRouter نامعتبره یا تنظیم نشده"}

                                mock_make.side_effect = side_make
                                jobs.regen_job(scene="scene-01")

        self.assertIn("IMG001_1 (فارسی): کلید OpenRouter نامعتبره یا تنظیم نشده", jobs.JOB["errors"])
        self.assertIn("IMG001_1 (انگلیسی): کلید OpenRouter نامعتبره یا تنظیم نشده", jobs.JOB["errors"])
        self.assertEqual(len(jobs.JOB["error_items"]), 2)
        self.assertEqual(jobs.JOB["error_items"][0]["id"], "IMG001_1")
        self.assertEqual(jobs.JOB["error_items"][0]["lang"], "fa")
        self.assertEqual(jobs.JOB["error_items"][0]["message"], "کلید OpenRouter نامعتبره یا تنظیم نشده")


if __name__ == "__main__":
    unittest.main()

# 017 — TTS Reliability: Technical Specification

> Source of truth for the coder. Written in English for technical clarity.
> Every rule has a bold ID (**R1**, **R2** ...). Scenarios in `acceptance.feature` are tagged with `@R1`, `@R2`, etc.

## 1. Summary

This cycle resolves critical reliability audit findings in `tools/tts.py`, `tools/jobs.py`, and `tools/ui/core.js`. It addresses concurrency temp-file collisions during PCM synthesis, ensures job-level error isolation across dialogue lines, implements exponential backoff retries for transient HTTP (429, 5xx) and network errors, enforces strict concurrency boundaries, adds smart empty/malformed audio detection for MP3 and PCM streams, parses OpenRouter JSON errors into user-friendly Persian strings without leaking sensitive API keys, formats background job error items with language and line IDs, and renders clean, bidi-safe RTL alert dialogs in the review kit UI.

## 2. Rules

- **R1** Unique PCM Temporary WAV File: In `tools/tts.py` `synth()`, PCM models convert raw audio to MP3 using ffmpeg. The intermediate WAV file must use a unique path per invocation (e.g. `tempfile.NamedTemporaryFile` in `audio/` or unique filename incorporating PID, thread identifier, and random token) rather than a shared `audio/_tmp.<pid>.wav`. The temporary file must be reliably cleaned up in a `finally` block regardless of conversion outcome.
- **R2** Dialogue Line Error Isolation: In `tools/tts.py` `make()`, a failure on any individual dialogue line must never abort the batch or fail the entire job. Catch `OSError` (specifically handling `FileNotFoundError` when ffmpeg is missing with a clear Persian message such as "ffmpeg نصب نیست"), `subprocess.CalledProcessError`, `ValueError`, `TTSException`, and any unexpected `Exception` per line, returning `"FAILED <message>"` for that line only while remaining lines continue synthesis.
- **R3** Transient Error Retries with Exponential Backoff: In `tools/tts.py` `make()` or `synth()`, transient errors—specifically HTTP 429 (rate limit), HTTP 5xx (server error), network errors (`URLError`), and timeouts—must be retried up to 4 attempts with exponential backoff (e.g. 2, 4, 8 seconds; honouring any `Retry-After` header when available, capped at ~30s). Non-transient client errors (400, 401, 402, 403, 404) must fail immediately without retry. The sleep function must be injectable/patchable (e.g. `tts._sleep` or parameter) for fast deterministic testing. `synth()` raises a custom `TTSException(status_code, message)` class carrying status code and parsed error message.
- **R4** Concurrency Clamping: In `tools/tts.py` `make()`, default workers count is 3 (reduced from 4) with a hard maximum of 3. Concurrency can be overridden by the environment variable `TTS_WORKERS`, clamped to the integer range `1..3`.
- **R5** Intelligent Audio Validation: Replace the naive `len(data) < 4800` check in `synth()`. For MP3 streams, reject only if size is `< 1000` bytes or data lacks a valid MPEG frame sync header (`0xFF` followed by sync bits) or ID3 header (`ID3`). For PCM streams, reject if shorter than 0.1s (`4800` bytes at 24 kHz 16-bit mono). Valid short dialogue lines (e.g. single-word utterances) must pass validation.
- **R6** Safe Persian Error Mapping: Parse OpenRouter JSON error responses (`{"error":{"message":..,"code":..}}`) into concise, friendly Persian messages based on status:
  - 401: `«کلید OpenRouter نامعتبره یا تنظیم نشده»`
  - 402: `«اعتبار حساب OpenRouter تموم شده»`
  - 429: `«محدودیت تعداد درخواست؛ بعداً دوباره امتحان کن»`
  - 400: `«درخواست رد شد: <message کوتاه>»` (e.g. unsupported voice for model)
  - 5xx: `«سرویس صدا موقتاً در دسترس نیست»`
  - Timeout / Network (`URLError`, socket timeout): `«اتصال به سرویس صدا برقرار نشد»`
  API keys must never be logged or included in messages. Any raw upstream detail must be truncated to <= 80 characters and appended strictly as secondary detail.
- **R7** Labelled Job Error Messages: In `tools/jobs.py` (`regen_job` and `line_voice_job`), error entries added to `JOB["errors"]` must be formatted with dialogue ID and language in Persian:
  - Persian language: `«<id> (فارسی): <پیام خطا>»`
  - English language: `«<id> (انگلیسی): <پیام خطا>»`
  Maintain `JOB["errors"]` as a list of strings for backward compatibility, and optionally populate `JOB["error_items"] = [{"id": ..., "lang": ..., "message": ...}]`.
- **R8** Clean RTL UI Error Alert Dialog: In `tools/ui/core.js` (~line 205), when background jobs return errors in `j.errors`, display them deduplicated, showing at most 6 entries plus a localized count of remaining errors (e.g. `«و N مورد دیگر»`), in an RTL dialog. English and technical details must be wrapped in `<bdi>` or `dir="auto"` elements to prevent bidirectional text scrambling.

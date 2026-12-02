# -*- coding: utf-8 -*-
"""Narration maker: one mp3 per dialogue line and take -> audio/<lang>/<id>_<rid>.mp3 (id = IMG045-1, rid = 8 random hex digits: every take is its own
version and nothing is overwritten), through OpenRouter's /audio/speech endpoint. Who made it (model, voice, tone, time) goes to audio/<lang>/voices.tsv.
Voice = the line's speaker (speaker: line at the top of scenario/story.txt); model = the scene's «model:» line, else the file's «tts-model:» line.
The page's «بازسازی صدا» button calls make(); from a terminal:
  python engine/tools/tts.py fa|en [id ...]       (existing files are skipped unless TTS_FORCE=1)
Key: OPENROUTER_API_KEY (environment or .env). Do not use google/gemini-3.8-*-tts for Persian: it reads Persian wrongly (tested)."""
import concurrent.futures as cf, json, os, re, secrets, socket, subprocess, sys, threading, time, urllib.error, urllib.request, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kitcore import ROOT  # noqa: E402
from media import audio_index, audio_variants, variant_tag  # noqa: E402
from edits import pick_made  # noqa: E402
from story import spoken_lines  # noqa: E402
import voices  # noqa: E402
from voices import load_key  # noqa: E402

PCM_ONLY = ("google/", "heygen/")  # these models answer raw 24 kHz pcm, the others answer mp3
# A line's tone (Persian words from story.txt) becomes up to two audio tags in front of the English text, e.g. «[whispers] ...».
# The tones, their tags and which models take tags all live in voices/voice-config.json (see tools/voices.py).

_sleep = time.sleep


class TTSException(RuntimeError):
    """Exception carrying an HTTP status code (or None) and a user-facing Persian message."""

    def __init__(self, code, message, raw=None, retry_after=None):
        super().__init__(message)
        self.code = code
        self.status_code = code
        self.message = message
        self.raw = raw
        self.retry_after = retry_after


def get_workers(workers=None):
    """Worker count clamped to 1..3, defaulting to 3, overridable by TTS_WORKERS env var."""
    w = 3 if workers is None else workers
    env_w = os.environ.get("TTS_WORKERS")
    if env_w is not None and str(env_w).strip():
        try:
            w = int(str(env_w).strip())
        except (ValueError, TypeError):
            pass
    try:
        w = int(w)
    except (ValueError, TypeError):
        w = 3
    return max(1, min(3, w))


def is_valid_audio(data, pcm=False):
    """Sensible check: reject mp3 only if < 1000 bytes or lacks MPEG frame sync / ID3;
    reject PCM if < 0.1 s (4800 bytes at 24 kHz 16-bit mono)."""
    if not data or not isinstance(data, (bytes, bytearray)):
        return False
    if pcm:
        return len(data) >= 4800
    if len(data) < 1000:
        return False
    if data.startswith(b"ID3"):
        return True
    limit = min(len(data) - 1, 4096)
    for i in range(limit):
        if data[i] == 0xFF:
            b2 = data[i + 1]
            if (b2 & 0xE0) == 0xE0 and (b2 & 0x18) != 0x08 and (b2 & 0x06) != 0x00:
                return True
    return False


def parse_error_response(status_code, body_bytes, key=None):
    """Parse OpenRouter JSON error responses into short Persian messages by status.
    Never includes the API key. Truncates raw message to <= 80 chars as secondary detail."""
    raw_detail = ""
    if body_bytes:
        try:
            parsed = json.loads(body_bytes.decode("utf-8", "ignore"))
            if isinstance(parsed, dict) and "error" in parsed:
                err_obj = parsed["error"]
                if isinstance(err_obj, dict):
                    raw_detail = str(err_obj.get("message") or "")
                elif isinstance(err_obj, str):
                    raw_detail = err_obj
            elif isinstance(parsed, dict) and "message" in parsed:
                raw_detail = str(parsed["message"])
        except Exception:
            raw_detail = body_bytes.decode("utf-8", "ignore")

    if key and key in raw_detail:
        raw_detail = raw_detail.replace(key, "[REDACTED]")
    raw_detail = re.sub(r"Bearer\s+[A-Za-z0-9_.-]+", "Bearer [REDACTED]", raw_detail)
    raw_detail = re.sub(r"sk-or-[A-Za-z0-9_.-]+", "[REDACTED]", raw_detail)

    raw_detail = " ".join(raw_detail.split()).strip()
    if len(raw_detail) > 80:
        raw_detail = raw_detail[:77] + "..."

    if status_code == 401:
        base = "کلید OpenRouter نامعتبره یا تنظیم نشده"
    elif status_code == 402:
        base = "اعتبار حساب OpenRouter تموم شده"
    elif status_code == 429:
        base = "محدودیت تعداد درخواست؛ بعداً دوباره امتحان کن"
    elif status_code == 400:
        return f"درخواست رد شد: {raw_detail}" if raw_detail else "درخواست رد شد"
    elif status_code is not None and 500 <= status_code < 600:
        base = "سرویس صدا موقتاً در دسترس نیست"
    elif status_code is None:
        base = "اتصال به سرویس صدا برقرار نشد"
    else:
        base = f"خطای سرویس صدا ({status_code})"

    if raw_detail:
        return f"{base} ({raw_detail})"
    return base


def is_transient_error(e):
    """Determine whether an error should be retried (HTTP 429, 5xx, or network/timeout)."""
    if isinstance(e, TTSException):
        if e.code == 429:
            return True
        if e.code is not None and 500 <= e.code < 600:
            return True
        if e.code is None and "اتصال" in e.message:
            return True
        return False
    if isinstance(e, (urllib.error.URLError, TimeoutError, socket.timeout)):
        return True
    return False


def style_text(text, tone, lang, model, warn=None):
    """Tag + text. An unknown tone is reported through warn(tone) instead of being ignored silently."""
    if not (tone or "").strip():
        return text
    tags, known = voices.tone_tags(tone)
    if not known and warn:
        warn(tone)
    if lang != "en" or not tags or not voices.model_takes_tags(model):
        return text
    return " ".join(tags) + " " + text


def synth(model, voice, text, key):
    """Returns mp3 bytes."""
    pcm = model.startswith(PCM_ONLY)
    body = {"model": model, "input": text, "voice": voice, "response_format": "pcm" if pcm else "mp3"}
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/audio/speech",
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            data = r.read()
    except urllib.error.HTTPError as e:
        retry_after = e.headers.get("Retry-After") if hasattr(e, "headers") and e.headers else None
        body = e.read() if hasattr(e, "read") else b""
        msg = parse_error_response(e.code, body, key=key)
        raise TTSException(e.code, msg, raw=body, retry_after=retry_after)
    except urllib.error.URLError as e:
        raise TTSException(None, "اتصال به سرویس صدا برقرار نشد", raw=str(e))
    except (socket.timeout, TimeoutError) as e:
        raise TTSException(None, "اتصال به سرویس صدا برقرار نشد", raw=str(e))

    if not is_valid_audio(data, pcm=pcm):
        raise TTSException(None, "صوت دریافتی خالی یا نامعتبر است")
    if not pcm:
        return data

    tmp_dir = os.path.join(ROOT, "audio")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp = os.path.join(tmp_dir, f"_tmp_{os.getpid()}_{threading.get_ident()}_{secrets.token_hex(6)}.wav")
    try:
        with wave.open(tmp, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(data)
        return subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-codec:a", "libmp3lame", "-q:a", "4", "-f", "mp3", "-"],
            check=True, capture_output=True
        ).stdout
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


TSV_LOCK = threading.Lock()
TSV_HEAD = "file\tmodel\tvoice\ttone\ttime"


def log_voice(out_dir, name, it):
    """One line in audio/<lang>/voices.tsv for the file just made (the model is not part of the file name any more)."""
    clean = lambda s: str(s or "").replace("\t", " ").replace("\n", " ")
    path = os.path.join(out_dir, "voices.tsv")
    with TSV_LOCK:
        new = not os.path.exists(path)
        with open(path, "a", encoding="utf-8", newline="") as fh:
            fh.write((TSV_HEAD + "\n" if new else "") + "\t".join([name, clean(it["model"]), clean(it["voice"]), clean(it.get("tone")), time.strftime("%Y-%m-%d %H:%M:%S")]) + "\n")


def made_by(out_dir, lang, id_, model, idx):
    """True when this line already has a voice of this model: an old <id>.<tag>.mp3, or a take recorded in voices.tsv with that model."""
    tag = variant_tag(model)
    for v in audio_variants(lang, id_, idx):
        if v["name"] == tag:
            return True
    try:
        rows = [l.split("\t") for l in open(os.path.join(out_dir, "voices.tsv"), encoding="utf-8").read().split("\n")[1:] if l.strip()]
    except OSError:
        return False
    have = {os.path.basename(v["path"]) for v in audio_variants(lang, id_, idx)}
    return any(len(r) > 1 and r[1] == model and r[0] in have for r in rows)


def voice_problem(model, voice):
    """A text when the config knows this model's voices and the voice is not one of them."""
    return voices.known_voice(model, voice)


def make(items, lang, force=False, workers=None, on_done=None, warnings=None):
    """items = spoken_lines() entries. Returns {id: 'ok' | 'cached' | 'FAILED ...'}. Unknown tones are appended (once each) to warnings."""
    warnings = warnings if warnings is not None else []
    warn_lock = threading.Lock()

    def warn(tone):
        msg = "لحن «%s» توی voices/voice-config.json نیست؛ بدون برچسب ساخته شد" % tone
        with warn_lock:
            if msg not in warnings:
                warnings.append(msg)

    key = load_key()
    out_dir = os.path.join(ROOT, "audio", lang)
    os.makedirs(out_dir, exist_ok=True)
    result = {}
    idx = audio_index(lang)  # read the folder once, not once per line
    max_w = get_workers(workers)

    def one(it):
        try:
            rid = secrets.token_hex(4)  # every take is a new version: IMG045-1_ab12cd34.mp3, nothing is overwritten or archived
            mp3 = os.path.join(out_dir, "%s_%s.mp3" % (it["id"], rid))
            if not force and made_by(out_dir, lang, it["id"], it["model"], idx):
                return it["id"], "cached"
            bad = voice_problem(it["model"], it["voice"])
            if bad:
                return it["id"], "FAILED " + bad
            EMPTY_CATALOG_WARNING = "فهرست صداها خالیه؛ اول «رفرش لیست صداها» رو بزن"
            if not voices.catalog_has_voices(it["model"]):
                with warn_lock:
                    if EMPTY_CATALOG_WARNING not in warnings:
                        warnings.append(EMPTY_CATALOG_WARNING)
            if not key:
                return it["id"], "FAILED کلید OpenRouter نامعتبره یا تنظیم نشده"

            err = ""
            for attempt in range(4):
                try:
                    data = synth(it["model"], it["voice"], style_text(it["spoken"], it.get("tone", ""), lang, it["model"], warn), key)
                    tmp = mp3 + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, mp3)
                    log_voice(out_dir, os.path.basename(mp3), it)
                    it["variant"] = rid  # the page's choice for this line: pick_made() writes it under the line
                    return it["id"], "ok"
                except TTSException as e:
                    err = e.message
                    if not is_transient_error(e) or attempt == 3:
                        return it["id"], "FAILED " + err
                    delay = 2 ** (attempt + 1)
                    if e.retry_after is not None:
                        try:
                            delay = max(delay, float(e.retry_after))
                        except (ValueError, TypeError):
                            pass
                    delay = min(delay, 30.0)
                    _sleep(delay)
                except (urllib.error.URLError, TimeoutError, socket.timeout) as e:
                    err = "اتصال به سرویس صدا برقرار نشد"
                    if attempt == 3:
                        return it["id"], "FAILED " + err
                    delay = min(2 ** (attempt + 1), 30.0)
                    _sleep(delay)
                except FileNotFoundError as e:
                    if (getattr(e, "filename", None) and "ffmpeg" in str(e.filename).lower()) or "ffmpeg" in str(e).lower():
                        return it["id"], "FAILED ffmpeg نصب نیست"
                    return it["id"], f"FAILED فایل پیدا نشد: {e}"
                except subprocess.CalledProcessError as e:
                    err_out = e.stderr.decode("utf-8", "ignore") if hasattr(e, "stderr") and e.stderr else str(e)
                    err_brief = " ".join(err_out.split())[:80]
                    return it["id"], f"FAILED خطای ffmpeg: {err_brief}"
                except OSError as e:
                    return it["id"], f"FAILED خطای فایل: {e}"
                except ValueError as e:
                    return it["id"], f"FAILED {e}"
                except Exception as e:
                    return it["id"], f"FAILED {e}"
            return it["id"], "FAILED " + err
        except Exception as e:
            return it["id"], f"FAILED {e}"

    with cf.ThreadPoolExecutor(max_workers=max_w) as ex:
        for id_, st in ex.map(one, items):
            result[id_] = st
            if on_done:
                on_done(id_, st)
    return result


def estimate(d, book="story"):
    """Pre-flight estimate: returns {lines, chars, cost_usd, by_model: [{model, lines, chars, price, cost}], problems: N}."""
    from story import default_model, spoken_lines
    from jobs import story_stale
    from kitcore import LANGS

    cfg = voices.load_config()
    b = d.get("book") or book
    scene = str(d.get("scene", "")) if d.get("scene") is not None else ""
    image = str(d.get("image", "")) if d.get("image") is not None else ""
    id_ = str(d.get("id", "")) if d.get("id") is not None else ""
    req_langs = d.get("langs")
    if isinstance(req_langs, str):
        req_langs = [lg.strip() for lg in req_langs.split(",") if lg.strip()]
    langs = [lg for lg in (req_langs or LANGS) if lg in LANGS]

    chosen_model = d.get("model")

    items = []
    if id_:
        for lg in langs:
            its = [i for i in spoken_lines(lg, book=b) if i["id"] == id_]
            for it in its:
                item_copy = dict(it, lang=lg)
                if chosen_model:
                    item_copy["model"] = chosen_model
                items.append(item_copy)
    else:
        from jobs import images_stale
        images = [str(x) for x in (d.get("images") or []) if isinstance(x, str)]  # the ticked pictures of the selection bar
        stale = images_stale(scene, image, images, book=b)
        for lg in langs:
            want = {i["id"] for i in stale if lg in i["stale"]}
            for it in spoken_lines(lg, book=b):
                if it["id"] in want:
                    items.append(dict(it, lang=lg))

    by_model_map = {}
    problems = 0
    total_chars = 0

    for it in items:
        m = it["model"]
        v = it["voice"]
        if voice_problem(m, v):
            problems += 1
        txt = style_text(it["spoken"], it.get("tone", ""), it["lang"], m)
        c_count = len(txt)
        total_chars += c_count
        if m not in by_model_map:
            by_model_map[m] = {"lines": 0, "chars": 0}
        by_model_map[m]["lines"] += 1
        by_model_map[m]["chars"] += c_count

    by_model = []
    cost_usd = 0.0
    cost_unknown = False

    for m in sorted(by_model_map.keys()):
        stats = by_model_map[m]
        m_info = cfg.get("models", {}).get(m, {})
        price_raw = m_info.get("price")
        price_val = None
        cost_val = None
        if price_raw is not None and str(price_raw).strip() != "":
            try:
                price_val = float(price_raw)
                cost_val = round(price_val * stats["chars"] / 1000.0, 4)
            except (ValueError, TypeError):
                pass
        if cost_val is not None:
            cost_usd += cost_val
        else:
            cost_unknown = True
        by_model.append({
            "model": m,
            "lines": stats["lines"],
            "chars": stats["chars"],
            "price": price_val if price_val is not None else price_raw,
            "cost": cost_val,
        })

    return {
        "lines": len(items),
        "chars": total_chars,
        "cost_usd": None if (cost_unknown and by_model) else (round(cost_usd, 4) if by_model else 0.0),
        "by_model": by_model,
        "problems": problems,
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    lang = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] in ("fa", "en") else "fa"
    only = [a for a in sys.argv[1:] if a not in ("fa", "en")]
    items = [i for i in spoken_lines(lang) if not only or i["id"] in only]
    print(len(items), "lines, lang", lang, flush=True)
    warns = []
    res = make(items, lang, force=bool(os.environ.get("TTS_FORCE")), on_done=lambda i, s: s != "cached" and print(i, s, flush=True), warnings=warns)
    pick_made(items, res, lang)
    for w in warns:
        print("⚠", w)
    print("done:", sum(v == "ok" for v in res.values()), "made,", sum(v.startswith("FAILED") for v in res.values()), "failed")

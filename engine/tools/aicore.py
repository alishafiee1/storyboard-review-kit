# -*- coding: utf-8 -*-
"""AI services core: jobs, per-job config (kit-config.json "ai"), keys (.env), the OpenRouter chat client, the mock mode and the spend log."""
import base64, json, os, re, time, urllib.error, urllib.request
import aiguard, kitcore, settings
from flowname import config
from imagegen.base import env_key

PROVIDERS = {"openrouter": "OpenRouter"}
SHARED_ENV = "OPENROUTER_API_KEY"
SRC_FA = {".env": "فایل .env پروژه", "env": "متغیر محیطی ویندوز"}  # key order: the project's .env first, then the environment variable (same rule as imagegen/base.py env_key)
URL = "https://openrouter.ai/api/v1/chat/completions"
TEXT_MODEL = "google/gemini-2.5-flash-lite"
JOBS = {
    "convert": {"label": "تبدیل سناریو", "model": TEXT_MODEL},
    "ask": {"label": "پرسش و کار روی پروژه", "model": TEXT_MODEL},
    "translate": {"label": "ترجمه", "model": TEXT_MODEL},
    "voice": {"label": "ساخت صدا", "model": kitcore.DEFAULT_MODEL},
    "review": {"label": "بررسی تصویر", "model": TEXT_MODEL},
    "image": {"label": "ساخت تصویر", "model": "google/gemini-3.1-flash-lite-image"},
    "place": {"label": "چیدن فایل‌های inbox", "model": TEXT_MODEL},
}
MOCK_CALLS = []
_MOCK_COUNT = {}
CANNED = {
    "convert": "```story\n=== scene-01 | نمونه | - ===\n[IMG001]\nact: نمونه\n```",
    "ask": "این یک پاسخ آزمایشی است.",
    "translate": '{"lines": []}',
    "voice": "ok",
    "review": '{"verdict": "ok", "notes_fa": "مشکلی دیده نشد.", "issues": []}',
    "image": "ok",
    "place": '{"moves": []}',
}
IMG_TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def _job(job):
    if job not in JOBS:
        raise ValueError("کار ناشناخته است")
    return JOBS[job]


def own_env(job):
    return SHARED_ENV + "_" + job.upper()


def _cfg(job):
    c = config().get("ai")
    c = c.get(job) if isinstance(c, dict) else None
    return c if isinstance(c, dict) else {}


def key_env(job):
    k = _cfg(job).get("key_env")
    return k if isinstance(k, str) and re.fullmatch(r"[A-Z0-9_]{3,60}", k) else SHARED_ENV


def _source(name):
    if env_key(name, kitcore.ROOT) == "":
        return ""
    p = os.path.join(kitcore.ROOT, ".env")
    if os.path.exists(p) and re.search(r"(?m)^\s*%s\s*=\s*\S" % re.escape(name), open(p, encoding="utf-8").read()):
        return ".env"
    return "env"


def _effective_env(job):
    e = key_env(job)
    return e if env_key(e, kitcore.ROOT) else SHARED_ENV


def key_for(job):
    return env_key(_effective_env(job), kitcore.ROOT)


def get_config():
    out = {}
    for job, d in JOBS.items():
        c = _cfg(job)
        prov = c.get("provider") if c.get("provider") in PROVIDERS else "openrouter"
        model = c.get("model") if isinstance(c.get("model"), str) and c.get("model") else d["model"]
        src = _source(_effective_env(job))
        eff = _effective_env(job)
        out[job] = dict(label=d["label"], provider=prov, model=model, key_env=eff, key_source=src, has_key=bool(src), own_key_missing=eff != key_env(job))
    return out


def _save_ai(ai):
    path = os.path.join(kitcore.ROOT, "kit-config.json")
    cfg = config()
    cfg["ai"] = ai
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    kitcore.replace_file(tmp, path)


def set_job(job, model=None, provider=None, key=None, own_key=None):
    _job(job)
    if model is not None and not (isinstance(model, str) and re.fullmatch(r"[\w.\-/:]{3,80}", model)):
        raise ValueError("اسم مدل درست نیست")
    if provider is not None and provider not in PROVIDERS:
        raise ValueError("سرویس ناشناخته است")
    if key is not None:
        if isinstance(key, str) and key != "" and not key.strip():
            raise ValueError("کلید خالی است")
        if not isinstance(key, str) or re.search(r"\s", key.strip()) or len(key.strip()) > 200:
            raise ValueError("کلید درست به نظر نمی‌رسه (بدون فاصله، حداکثر ۲۰۰ نویسه)")
        key = key.strip()
    ai = config().get("ai")
    ai = dict(ai) if isinstance(ai, dict) else {}
    c = dict(ai.get(job) if isinstance(ai.get(job), dict) else {})
    env_path = os.path.join(kitcore.ROOT, ".env")
    own = own_env(job)
    if key == "":
        c["key_env"] = SHARED_ENV
    elif key:
        c["key_env"] = own
    if own_key is True:
        c["key_env"] = own
    elif own_key is False:
        c["key_env"] = SHARED_ENV
    if model is not None:
        c["model"] = model
    if provider is not None:
        c["provider"] = provider
    c.setdefault("provider", "openrouter")
    c.setdefault("model", JOBS[job]["model"])
    c.setdefault("key_env", SHARED_ENV)
    ai[job] = c
    _save_ai(ai)  # the config first, then the key file
    if key == "":
        settings._env_lines(own, None, env_path)
    elif key:
        settings._set_key(key, own, env_path)
    return get_config()


def _spend_file():
    return os.path.join(kitcore.ROOT, ".kit", "ai", "spend.json")


def _spend_list():
    try:
        v = json.load(open(_spend_file(), encoding="utf-8"))
        return v if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def _log(job, model, cost):
    rows = (_spend_list() + [dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), job=job, model=model, cost_usd=cost)])[-500:]
    p = _spend_file()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rows, fh, ensure_ascii=False)
    kitcore.replace_file(tmp, p)


def test_key(job):
    """One tiny request with the key of this job; {ok, message}. Never returns the key."""
    _job(job)
    try:
        chat(job, [{"role": "user", "content": "ping"}], max_tokens=1)
    except ValueError as e:
        return dict(ok=False, message=str(e))
    return dict(ok=True, message="کلید درسته")


def log_spend(job, model, cost):
    _log(job, model, cost)


def spend_total():
    return round(sum(r.get("cost_usd") or 0 for r in _spend_list() if isinstance(r, dict)), 6)


def skill(job):
    _job(job)
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "ai", job + ".md")
    with open(p, encoding="utf-8") as fh:
        return fh.read()


def _images(paths):
    parts = []
    for rel in paths or []:
        p = aiguard.safe_path(rel)
        ext = os.path.splitext(p)[1].lower()
        if ext not in IMG_TYPES:
            raise ValueError("فقط تصویر jpg، png یا webp پذیرفته می‌شود")
        if not os.path.isfile(p) or os.path.getsize(p) > 8 * 1024 * 1024:
            raise ValueError("تصویر پیدا نشد یا بزرگ‌تر از ۸ مگابایت است")
        b = base64.b64encode(open(p, "rb").read()).decode()
        parts.append({"type": "image_url", "image_url": {"url": "data:%s;base64,%s" % (IMG_TYPES[ext], b)}})
    return parts


def _mock(job, messages, image_paths):
    _images(image_paths)  # the same checks as a real call
    MOCK_CALLS.append(dict(job=job, messages=messages, images=list(image_paths or [])))
    try:  # tests read what was sent
        os.makedirs(os.path.join(kitcore.ROOT, ".kit", "ai"), exist_ok=True)
        with open(os.path.join(kitcore.ROOT, ".kit", "ai", "mock-calls.json"), "w", encoding="utf-8") as fh:
            json.dump(MOCK_CALLS, fh, ensure_ascii=False)
    except OSError:
        pass
    reply = CANNED[job]
    f = os.environ.get("STORYBOARD_AI_MOCK_FILE")
    if f:
        r = json.load(open(f, encoding="utf-8")).get(job, reply)
        if isinstance(r, list):
            n = _MOCK_COUNT.get(job, 0)
            _MOCK_COUNT[job] = n + 1
            r = r[min(n, len(r) - 1)] if r else reply
        reply = r
    return reply, 0.0


def chat(job, messages, image_paths=None, max_tokens=4000, json_mode=False):
    _job(job)
    model = get_config()[job]["model"]
    if os.environ.get("STORYBOARD_AI_MOCK") == "1":
        text, cost = _mock(job, messages, image_paths)
        _log(job, model, cost)
        return {"text": text, "cost_usd": cost, "model": model}
    key = key_for(job)
    if not key:
        raise ValueError("کلید هوش مصنوعی تنظیم نشده")
    msgs = [dict(m) for m in messages]
    imgs = _images(image_paths)
    if imgs:
        for m in reversed(msgs):
            if m.get("role") == "user":
                c = m.get("content")
                m["content"] = ([{"type": "text", "text": c}] if isinstance(c, str) else list(c or [])) + imgs
                break
    body = {"model": model, "messages": msgs, "max_tokens": max_tokens, "usage": {"include": True}}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise ValueError({401: "کلید هوش مصنوعی قبول نشد · منبع کلید: " + SRC_FA.get(_source(_effective_env(job)), "؟") + " (%s)" % _effective_env(job), 402: "اعتبار حساب تمام شده", 429: "درخواست‌ها زیاد است، کمی بعد دوباره امتحان کن"}.get(e.code, "خطای سرویس هوش مصنوعی (%d)" % e.code))
    except (urllib.error.URLError, OSError, ValueError):
        raise ValueError("اتصال به سرویس هوش مصنوعی برقرار نشد")
    try:
        d = json.loads(raw)
    except ValueError:
        raise ValueError("پاسخ سرویس خوانا نبود")
    try:
        text = d["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise ValueError("پاسخ سرویس هوش مصنوعی قابل فهم نبود")
    cost = (d.get("usage") or {}).get("cost")
    cost = float(cost) if isinstance(cost, (int, float)) else None
    _log(job, model, cost)
    return {"text": text, "cost_usd": cost, "model": model}

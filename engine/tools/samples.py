# -*- coding: utf-8 -*-
"""Voice samples (card 37): one sample per (model, voice, lang, text), made once and played again from disk.
New samples live in %LOCALAPPDATA%/storyboard-review-kit/voice-samples with an index.json; the old per-project
audio/_samples/<model>__<voice>.mp3 is the default Persian sample and is read too."""
import hashlib, json, os, re, time

from kitcore import ROOT

TEXTS = {
    "fa": "سلام، این یه نمونهٔ صداست. امروز می‌خوام یه چیز جالب بهت نشون بدم.",
    "en": "Hello, this is a voice sample. Today I want to show you something interesting.",
}
MAX_TEXT = 300


def store_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, "storyboard-review-kit", "voice-samples")


def _safe(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", s)


def norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def clean(d):
    """(lang, text) from a request; nothing given = the old behaviour (Persian, the fixed sentence)."""
    lang = str(d.get("lang") or "fa")
    if lang not in TEXTS:
        raise ValueError("زبان باید فارسی یا انگلیسی باشد")
    text = norm(d.get("text")) or TEXTS[lang]
    if len(text) > MAX_TEXT:
        raise ValueError("متن نمونه خیلی بلنده (حداکثر %d حرف)" % MAX_TEXT)
    return lang, text


def _key(model, voice, lang, text):
    return hashlib.sha1("\n".join((model, voice, lang, norm(text))).encode("utf-8")).hexdigest()[:16]


def _legacy_path(model, voice):
    return os.path.join(ROOT, "audio", "_samples", _safe(model) + "__" + _safe(voice) + ".mp3")


def _read_index():
    try:
        with open(os.path.join(store_dir(), "index.json"), encoding="utf-8") as f:
            v = json.load(f)
        return v if isinstance(v, list) else []
    except (OSError, ValueError):
        return []


def find(model, voice, lang, text):
    """URL of the sample if it already exists, else None (never calls the voice service)."""
    key = _key(model, voice, lang, text)
    for r in _read_index():
        if r.get("key") == key and os.path.isfile(os.path.join(store_dir(), str(r.get("file", "")))):
            return url_for(r["file"])
    if lang == "fa" and norm(text) == norm(TEXTS["fa"]) and os.path.isfile(_legacy_path(model, voice)):
        return "audio/_samples/" + os.path.basename(_legacy_path(model, voice))
    return None


def url_for(fname):
    return "/api/sample/file?n=" + fname


def save(model, voice, lang, text, data):
    key = _key(model, voice, lang, text)
    fname = "%s__%s__%s__%s.mp3" % (_safe(model), _safe(voice), lang, key)
    os.makedirs(store_dir(), exist_ok=True)
    with open(os.path.join(store_dir(), fname), "wb") as f:
        f.write(data)
    rows = [r for r in _read_index() if r.get("key") != key]
    rows.append(dict(key=key, file=fname, model=model, voice=voice, lang=lang, text=norm(text), time=int(time.time())))
    with open(os.path.join(store_dir(), "index.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    return url_for(fname)


def listing(model, voice):
    """Earlier samples of exactly this model + voice, newest first (the old project sample included)."""
    rows = [dict(lang=r.get("lang", "fa"), text=r.get("text", ""), time=r.get("time", 0), url=url_for(r["file"]))
            for r in _read_index()
            if r.get("model") == model and r.get("voice") == voice and os.path.isfile(os.path.join(store_dir(), str(r.get("file", ""))))]
    lp = _legacy_path(model, voice)
    if os.path.isfile(lp) and not any(r["lang"] == "fa" and norm(r["text"]) == norm(TEXTS["fa"]) for r in rows):
        rows.append(dict(lang="fa", text=TEXTS["fa"], time=int(os.path.getmtime(lp)), url="audio/_samples/" + os.path.basename(lp)))
    return sorted(rows, key=lambda r: -r["time"])


def file_path(name):
    """Absolute path of a stored sample by bare file name, or None."""
    n = str(name or "")
    if n != os.path.basename(n) or not n.endswith(".mp3"):
        return None
    p = os.path.join(store_dir(), n)
    return p if os.path.isfile(p) else None

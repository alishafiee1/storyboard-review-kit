# -*- coding: utf-8 -*-
"""OpenRouter image provider: one background thread, one picture at a time, files land in inbox/ (never overwritten).
STORYBOARD_AI_MOCK=1: no network, a tiny valid PNG per item."""
import base64, json, os, re, struct, threading, time, urllib.error, urllib.request, zlib
from .base import Provider

COSTS = {"google/gemini-3.1-flash-lite-image": 0.005, "google/gemini-2.5-flash-image": 0.04, "google/gemini-3.1-flash-image": 0.04}
_ST = {"state": "idle", "done": 0, "total": 0, "files": [], "cost_usd": 0.0}
_LOCK = threading.Lock()


def _mock_png():
    def ch(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\xc9\x82\x2b" * 16 for _ in range(9))
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", 16, 9, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw)) + ch(b"IEND", b"")


def _model():
    import aicore
    return aicore.get_config()["image"]["model"]


def _target(root, name):
    d = os.path.join(root, "inbox")
    os.makedirs(d, exist_ok=True)
    base = "%s_%s" % (re.sub(r"[^\w.-]", "_", name), time.strftime("%Y%m%d-%H%M%S"))
    n, p = 0, os.path.join(d, base + ".png")
    while os.path.exists(p):
        n += 1
        p = os.path.join(d, "%s-%d.png" % (base, n))
    return p


def _generate(key, model, system, item):
    import aicore
    refs = [r for r in item.get("refs", [])[:3] if r]
    ok = []
    for r in refs:
        try:
            aicore._images([r])
            ok.append(r)
        except (ValueError, OSError):
            pass
    parts = [{"type": "text", "text": item["prompt"]}] + aicore._images(ok)
    body = {"model": model, "modalities": ["image", "text"], "usage": {"include": True},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": parts}]}
    req = urllib.request.Request(aicore.URL, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            raw = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise ValueError({401: "کلید قبول نشد", 402: "اعتبار حساب تمام شده", 429: "درخواست‌ها زیاد است"}.get(e.code, "خطای سرویس (%d)" % e.code))
    except (urllib.error.URLError, OSError):
        raise ValueError("اتصال به سرویس برقرار نشد")
    except UnicodeDecodeError:
        raise ValueError("پاسخ سرویس خوانا نبود")
    try:
        d = json.loads(raw)
        if not isinstance(d, dict):
            raise ValueError("bad")
    except ValueError:
        raise ValueError("پاسخ سرویس خوانا نبود")
    try:
        url = d["choices"][0]["message"]["images"][0]["image_url"]["url"]
        data = base64.b64decode(url.split(",", 1)[1])
    except (KeyError, IndexError, TypeError, ValueError):
        raise ValueError("سرویس تصویری نفرستاد")
    cost = (d.get("usage") or {}).get("cost")
    return data, float(cost) if isinstance(cost, (int, float)) else None


def _run(root, items):
    import aicore
    try:
        mock = os.environ.get("STORYBOARD_AI_MOCK") == "1"
        model = _model()
        system = aicore.skill("image") if not mock else ""
        key = "" if mock else aicore.key_for("image")
        for it in items:
            if mock:
                data, cost = _mock_png(), 0.0
            else:
                data, cost = _generate(key, model, system, it)
            p = _target(root, it["output_name"])
            with open(p, "wb") as fh:
                fh.write(data)
            aicore.log_spend("image", model, cost)
            with _LOCK:
                _ST["files"].append(os.path.relpath(p, root).replace(os.sep, "/"))
                _ST["done"] += 1
                _ST["cost_usd"] = round(_ST["cost_usd"] + (cost or 0), 6)
        with _LOCK:
            _ST["state"] = "done"
    except Exception as e:
        msg = str(e) if isinstance(e, ValueError) and str(e) else "ساخت تصویر نشد"
        with _LOCK:
            _ST.update(state="error", error=msg)


class OpenRouterProvider(Provider):
    name = "openrouter"
    label = "OpenRouter"

    def ready(self, root):
        import aicore
        if aicore.key_for("image"):
            return True, ""
        return False, "کلید تنظیم نشده"

    def cost_per_image(self):
        try:
            return COSTS.get(_model(), 0.04)
        except Exception:
            return 0.04

    def start(self, root, items):
        with _LOCK:
            if _ST["state"] == "running":
                raise ValueError("ساخت تصویر در جریان است")
            _ST.clear()
            _ST.update(state="running", done=0, total=len(items), files=[], cost_usd=0.0)
        threading.Thread(target=_run, args=(root, list(items)), daemon=True).start()
        return {"ok": True}

    def status(self):
        with _LOCK:
            return dict(_ST, files=list(_ST["files"]))

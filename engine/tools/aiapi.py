# -*- coding: utf-8 -*-
"""Routes of the AI services: config, per-job settings, run / apply / discard of proposals (the jobs are in aijobs.py)."""
import hashlib, os
from api import route
import aicore, aiguard, aijobs, history, kitcore, scenarioapi


def _state():
    return dict(jobs=aicore.get_config(), providers=aicore.PROVIDERS, spend_usd=aicore.spend_total())


@route("/api/ai/config")
def ai_config_route(d):
    return _state()


@route("/api/ai/setjob")
def ai_setjob_route(d):
    d = d or {}
    aicore.set_job(d.get("job"), model=d.get("model"), provider=d.get("provider"), key=d.get("key"), own_key=d.get("own_key"))
    return _state()


@route("/api/ai/testkey")
def ai_testkey_route(d):
    return aicore.test_key((d or {}).get("job"))


@route("/api/ai/run")
def ai_run_route(d):
    return aijobs.public(aijobs.run(d))


@route("/api/ai/discard")
def ai_discard_route(d):
    aijobs.load((d or {}).get("id"))
    os.remove(os.path.join(aijobs._pdir(), d["id"] + ".json"))


def _apply_move(m):
    import api
    to, f = m["to"], m["file"]
    if to in ("music", "sfx", "videos"):
        api.handle("/api/inboxsend", {"to": to, "files": [f]})
    elif to.startswith("image:"):
        api.handle("/api/assign", {"id": to[6:], "file": "inbox/" + f})


def _pick_moves(p, sel):
    n = len(p["moves"])
    if sel is None:
        return list(range(n))
    if not isinstance(sel, list) or any(not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < n for i in sel) or len(set(sel)) != len(sel):
        raise ValueError("شمارهٔ جابه‌جایی درست نیست")
    return sel


def _check_move(m):
    f = m.get("file")
    if not isinstance(f, str) or not aijobs.move_fits(f, m.get("to")):
        raise ValueError("نوع فایل با جای پیشنهادی نمی‌خواند: %s" % f)
    if not os.path.isfile(aiguard.safe_path("inbox/" + f.replace("\\", "/").lstrip("/"))):
        raise ValueError("فایل دیگر در inbox نیست: %s" % f)


@route("/api/ai/apply")
def ai_apply_route(d):
    d = d or {}
    p = aijobs.load(d.get("id"))
    if p.get("applied"):
        raise ValueError("این پیشنهاد قبلاً اعمال شده")
    idx = _pick_moves(p, d.get("moves"))
    todo = []
    for c in p["changes"]:  # 1. validate everything, touch nothing
        path = aiguard.safe_path(c["path"], write=True)
        cur = history.read_bytes(c["book"]) or b""
        if hashlib.sha1(cur).hexdigest() != c["before_sha1"]:
            raise kitcore.Conflict("فایل بعد از پیشنهاد عوض شده؛ دوباره بپرس")
        todo.append((c, path, cur))
    for i in idx:
        _check_move(p["moves"][i])
    done, nxt = [], []
    try:
        for i in idx:  # 2. moves
            m = p["moves"][i]
            if m["to"] == "scenario":
                nxt.append(m["file"])
            elif m["to"] != "keep":
                _apply_move(m)
                done.append("جابه‌جایی " + m["file"])
        for c, path, cur in todo:  # 3. files
            text = c["after"].replace("\r\n", "\n")
            if b"\r\n" in cur:
                text = text.replace("\n", "\r\n")
            scenarioapi.write_bytes_atomic(path, text.encode("utf-8"))
            history.record("ai", cur, book=c["book"])
            done.append("نوشتن " + c["path"])
    except Exception as e:
        if done:  # partial work: mark applied so it is not run twice
            p["applied"] = True
            aijobs.save(p)
            raise ValueError("اعمال نیمه‌کاره ماند (%s). انجام‌شده: %s" % (e, "، ".join(done)))
        raise
    p["applied"] = True  # 4. mark applied
    aijobs.save(p)
    return dict(ok=True, applied=len(todo), moved=sum(1 for x in done if x.startswith("جابه")), convert_next=nxt)

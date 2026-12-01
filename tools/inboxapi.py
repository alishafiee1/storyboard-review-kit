# -*- coding: utf-8 -*-
"""Inbox file manager endpoints (registered by api.py importing this module): send inbox/ files to audio/music, audio/sfx or videos/, and undo the last send."""
import datetime, json, os
from api import route
from kitcore import ROOT
from media import INBOX_KINDS

DEST = {"music": ("audio", os.path.join("audio", "music")), "sfx": ("audio", os.path.join("audio", "sfx")), "videos": ("video", "videos")}
LOG = os.path.join(".kit", "inbox-sent.json")


def _log():
    try:
        with open(os.path.join(ROOT, LOG), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def _save(recs):
    p = os.path.join(ROOT, LOG)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(recs[-20:], f, ensure_ascii=False)


def _kind(name):
    ext = os.path.splitext(name)[1].lower()
    return next((k for k, e in INBOX_KINDS if ext in e), "other")


def _free(path):
    base, ext = os.path.splitext(path)
    n, p = 2, path
    while os.path.exists(p):
        p = "%s_%d%s" % (base, n, ext)
        n += 1
    return p


@route("/api/inboxsend")
def inboxsend(d):
    """move audio/video files {files:[names relative to inbox/]} to {to:'music'|'sfx'|'videos'}; never overwrites; one undo record."""
    to, files = d.get("to"), d.get("files")
    if to not in DEST:
        raise ValueError("مقصد نامعتبر است")
    if not isinstance(files, list) or not files:
        raise ValueError("فایلی انتخاب نشده")
    kind, folder = DEST[to]
    inbox = os.path.realpath(os.path.join(ROOT, "inbox"))
    srcs = []
    for n in files:
        n = str(n).replace("\\", "/")
        p = os.path.realpath(os.path.join(inbox, n))
        if n.startswith("/") or ".." in n.split("/") or os.path.isabs(n) or not p.startswith(inbox + os.sep) or not os.path.isfile(p):
            raise ValueError("نام فایل نامعتبر است: %s" % n)
        if _kind(n) != kind:
            raise ValueError("نوع فایل با مقصد نمی‌خواند: %s" % n)
        if all(p != q for _, q in srcs):  # the same file twice is sent once
            srcs.append((n, p))
    out = os.path.join(ROOT, folder)
    os.makedirs(out, exist_ok=True)
    moves = []
    try:
        for n, p in srcs:
            dst = _free(os.path.join(out, os.path.basename(n)))
            os.replace(p, dst)
            moves.append([n, os.path.relpath(dst, ROOT).replace("\\", "/")])
    finally:  # what moved before an error can still be undone
        if moves:
            recs = _log()
            recs.append({"time": datetime.datetime.now().isoformat(timespec="seconds"), "moves": moves})
            _save(recs)
    return {"ok": True, "moved": len(moves), "moves": moves}


@route("/api/inboxundo")
def inboxundo(d):
    """move the files of the last send back to inbox/ (skips a file that is gone or whose inbox name is taken) and drop the record."""
    recs = _log()
    if not recs:
        raise ValueError("چیزی برای برگرداندن نیست")
    rec, skipped, back = recs.pop(), [], 0
    for src, dst in rec["moves"]:
        a, b = os.path.realpath(os.path.join(ROOT, dst)), os.path.realpath(os.path.join(ROOT, "inbox", src))
        inside = lambda x, top: x.startswith(os.path.realpath(os.path.join(ROOT, top)) + os.sep)
        if not (inside(a, "audio") or inside(a, "videos")) or not inside(b, "inbox") or not os.path.isfile(a) or os.path.exists(b):
            skipped.append(src)
            continue
        os.makedirs(os.path.dirname(b), exist_ok=True)
        os.replace(a, b)
        back += 1
    _save(recs)
    return {"ok": True, "restored": back, "skipped": skipped}

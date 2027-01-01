# -*- coding: utf-8 -*-
"""Named TEXT backups (scenario + prompts, never images/audio): .kit/backups/<id>/ with the files and meta.json."""
import datetime, json, os, re, shutil
import media
from history import keep_out_of_git

FILES = ["scenario/story.txt", "scenario/reference.txt", "prompts/prompts.txt", "prompts/video-prompts.txt"]


def folder(root=None):
    return os.path.join(root or media.ROOT, ".kit", "backups")


def _slug(name):
    s = re.sub(r"[^\w-]", "", re.sub(r"\s+", "-", (name or "").strip()[:40]))
    return s or "backup"


def save(name, root=None):
    name = (name or "").strip()[:80] or "backup"
    base = datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + "_" + _slug(name)
    bid, n = base, 1
    while os.path.exists(os.path.join(folder(root), bid)):
        n += 1
        bid = "%s-%d" % (base, n)
    dest = os.path.join(folder(root), bid)
    os.makedirs(dest)
    keep_out_of_git(folder(root))
    got, size = [], 0
    for rel in FILES:
        src = os.path.join(root or media.ROOT, rel)
        if os.path.isfile(src):
            os.makedirs(os.path.dirname(os.path.join(dest, rel)), exist_ok=True)
            shutil.copyfile(src, os.path.join(dest, rel))
            got.append(rel)
            size += os.path.getsize(src)
    with open(os.path.join(dest, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(name=name, time=datetime.datetime.now().isoformat(timespec="seconds"), files=got, size=size), fh, ensure_ascii=False)
    return bid


def list_backups():
    out = []
    for bid in (os.listdir(folder()) if os.path.isdir(folder()) else []):
        try:
            with open(os.path.join(folder(), bid, "meta.json"), encoding="utf-8") as fh:
                m = json.load(fh)
            out.append(dict(id=bid, name=m.get("name", ""), time=m.get("time", ""), files=m.get("files", []), size=m.get("size", 0)))
        except (OSError, ValueError):
            pass
    return sorted(out, key=lambda e: e["id"], reverse=True)


def restore(bid):
    bid = str(bid or "")
    if not bid or bid in (".", "..") or "/" in bid or "\\" in bid or ".." in bid or not os.path.isfile(os.path.join(folder(), bid, "meta.json")):
        raise ValueError("نسخه پیدا نشد")
    with open(os.path.join(folder(), bid, "meta.json"), encoding="utf-8") as fh:
        files = [r for r in json.load(fh).get("files", []) if r in FILES]
    before = save("پیش از بازگردانی")
    for rel in files:
        src = os.path.join(folder(), bid, rel)
        if os.path.isfile(src):
            dst = os.path.join(media.ROOT, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst + ".tmp")
            os.replace(dst + ".tmp", dst)
    return dict(ok=True, before=before)

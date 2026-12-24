# -*- coding: utf-8 -*-
"""Sound library (card 035): /api/sound/library upload remove restore.
The kit's default sounds (engine/audio/catalog.json) plus the files the user added to audio/music and audio/sfx of the project.
A default is never deleted, only hidden (scenario/audio-library.json {"hidden": [id]}); a user's file is deleted. Every error is a plain Persian message (ValueError)."""
import base64, binascii, json, os, re, shutil

import kitcore
from api import route
from fx import project, scene as sc

KINDS = ("music", "sfx")
EXTS = (".mp3", ".wav", ".ogg", ".m4a")
MAX_BYTES = 20 * 1024 * 1024
HIDDEN_REL = os.path.join("scenario", "audio-library.json")
MAIN = "موسیقی اصلی"


def _stem(name):
    n = str(name or "").strip().lower()
    base, ext = os.path.splitext(n)
    return base if ext in (".mp3", ".wav", ".ogg") else n  # like find() of audioplan.plan()


def _kind(d):
    k = (d or {}).get("kind")
    if k not in KINDS:
        raise ValueError("نوع صدا باید موسیقی یا افکت باشد / kind must be music or sfx")
    return k


def _defaults(kind):
    """The kit's default rows of this kind whose file really exists."""
    try:
        with open(os.path.join(kitcore.ENGINE, "audio", "catalog.json"), encoding="utf-8") as f:
            rows = json.load(f).get(kind) or []
    except (OSError, ValueError):
        return []
    out = []
    for r in rows:
        if isinstance(r, dict) and r.get("file") and r.get("status", "active") == "active" and os.path.isfile(os.path.join(kitcore.ENGINE, "audio", *r["file"].split("/"))):
            out.append(dict(r, name=os.path.basename(r["file"])))
    return out


def _hidden(root):
    try:
        with open(os.path.join(root, HIDDEN_REL), encoding="utf-8") as f:
            h = json.load(f).get("hidden")
    except (OSError, ValueError, AttributeError):
        return []
    return [x for x in h if isinstance(x, str)] if isinstance(h, list) else []


def _write_hidden(root, ids):
    sc.write_atomic(os.path.join(root, HIDDEN_REL), json.dumps(dict(hidden=sorted(set(ids))), ensure_ascii=False, indent=2) + "\n")


def _project_files(root, kind):
    d = os.path.join(root, "audio", kind)
    return sorted(n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n)) and n.lower().endswith(EXTS)) if os.path.isdir(d) else []


def _used(root):
    """{stem: [where it is used]}: music.main, music sections, the sfx map, dissolve_whoosh of scenario/audio.json and the sfx list of every shot's scene.json."""
    import audioplan
    cfg, _present = audioplan.load_config(root)
    use = {}

    def add(name, who):
        if isinstance(name, str) and name.strip():
            lst = use.setdefault(_stem(name), [])
            if who not in lst:
                lst.append(who)
    m = cfg.get("music") if isinstance(cfg.get("music"), dict) else {}
    add(m.get("main"), MAIN)
    for sec in m.get("sections") or []:
        if isinstance(sec, dict):
            add(sec.get("track"), "موسیقی از " + str(sec.get("from_shot") or sec.get("from_scene") or "اول"))
    for v in (cfg.get("sfx") or {}).values():
        add(v.get("file") if isinstance(v, dict) else v, "نگاشت افکت‌ها")
    w = cfg.get("dissolve_whoosh")
    add(w.get("file") if isinstance(w, dict) else None, "گذار")
    for s in project.story_shots():
        try:
            sc_ = sc.load(root, s["id"])
        except sc.SceneError:
            continue
        for r in (sc_.get("sfx") if isinstance(sc_, dict) else None) or []:
            if isinstance(r, dict):
                add(r.get("file"), s["id"])
    return use


def _cat_fa(kind):
    try:
        with open(os.path.join(kitcore.ENGINE, "audio", "catalog.json"), encoding="utf-8") as f:
            cats = json.load(f).get("categories", {}).get(kind) or []
    except (OSError, ValueError, AttributeError):
        return {}
    return {c["id"]: c.get("title_fa") for c in cats if isinstance(c, dict) and c.get("id")}


def _rows(root):
    """(visible rows, hidden default rows). Each row: kind file title_fa category category_fa origin id used_by url."""
    use = _used(root)
    hidden = set(_hidden(root))
    vis, hid = [], []
    for kind in KINDS:
        known = set()
        fa = _cat_fa(kind)
        for r in _defaults(kind):
            known.add(r["name"])
            cat = r.get("category", "")
            row = dict(kind=kind, file=r["name"], title_fa=r.get("title_fa") or r["name"], category=cat, category_fa=fa.get(cat) or cat, origin="engine", id=r.get("id", r["name"]),
                       used_by=use.get(_stem(r["name"]), []), url="/engine/audio/" + r["file"])
            (hid if row["id"] in hidden else vis).append(row)
        for n in _project_files(root, kind):
            if n not in known:
                vis.append(dict(kind=kind, file=n, title_fa=n, category="", category_fa="", origin="user", id=n, used_by=use.get(_stem(n), []), url="/audio/%s/%s" % (kind, n)))
    return vis, hid


def files(root, kind):
    """File names a shot can pick: the visible library plus what is already in the project folder (no repeats)."""
    d = os.path.join(root, "audio", kind)
    have = {n for n in os.listdir(d) if os.path.isfile(os.path.join(d, n))} if os.path.isdir(d) else set()
    return sorted(have | {r["file"] for r in _rows(root)[0] if r["kind"] == kind})


def ensure_copy(root, kind, name):
    """A default sound picked for a shot is copied into the project's audio folder (so the preview and the render find it)."""
    if not isinstance(name, str) or re.search(r"[\\/]", name) or not name.strip():
        return
    dst = os.path.join(root, "audio", kind, name)
    if os.path.isfile(dst):
        return
    for r in _defaults(kind):
        if r["name"] == name:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(os.path.join(kitcore.ENGINE, "audio", *r["file"].split("/")), dst)
            return


@route("/api/sound/library")
def library(d):
    root = project.root()
    vis, hid = _rows(root)
    return dict(ok=True, library=vis, used=[r for r in vis if r["used_by"]], hidden=hid)


def _clean(name):
    base = re.split(r"[\\/]", str(name or ""))[-1]
    base = re.sub(r"[^\w.\- ]", "", base).strip().lstrip(".")[:80].strip()
    if not base or base.startswith(".") or ".." in base or not base.lower().endswith(EXTS):
        raise ValueError("پسوند فایل باید mp3، wav، ogg یا m4a باشد / only mp3 wav ogg m4a files")
    return base


@route("/api/sound/upload")
def upload(d):
    d = d or {}
    kind = _kind(d)
    name = _clean(d.get("name"))
    try:
        data = base64.b64decode(d.get("data") or "", validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise ValueError("فایل خوانده نشد / the file data is not valid")
    if not data:
        raise ValueError("فایل خالی است / the file is empty")
    if len(data) > MAX_BYTES:
        raise ValueError("فایل از ۲۰ مگابایت بزرگ‌تر است / the file is larger than 20 MB")
    root = project.root()
    path = os.path.join(root, "audio", kind, name)
    if os.path.exists(path) or any(r["name"] == name for r in _defaults(kind)):
        raise ValueError("فایلی با این نام هست؛ نام را عوض کن / a file with this name exists")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return dict(ok=True, file=name, kind=kind)


@route("/api/sound/remove")
def remove(d):
    d = d or {}
    kind = _kind(d)
    name = d.get("file")
    if not isinstance(name, str) or not name or re.search(r"[\\/]", name) or name.startswith("."):
        raise ValueError("نام فایل درست نیست / the file name is not valid")
    root = project.root()
    default = next((r for r in _defaults(kind) if r["name"] == name), None)
    path = os.path.join(root, "audio", kind, name)
    if default is None and not os.path.isfile(path):
        raise ValueError("این صدا پیدا نشد / sound not found")
    by = _used(root).get(_stem(name), [])
    if by and not d.get("confirm"):
        return dict(ok=False, used=True, used_by=by)
    if default is not None:
        _write_hidden(root, _hidden(root) + [default.get("id", name)])
        return dict(ok=True, hidden=True)
    os.remove(path)
    return dict(ok=True, removed=True)


@route("/api/sound/restore")
def restore(d):
    i = (d or {}).get("id")
    root = project.root()
    _write_hidden(root, [x for x in _hidden(root) if x != i])
    return dict(ok=True)

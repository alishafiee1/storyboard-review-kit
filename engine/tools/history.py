# -*- coding: utf-8 -*-
"""Snapshots of scenario/story.txt for «undo»: before every structural edit (add / delete a line, add a picture or scene, move or set aside a scene)
the whole file is copied, byte for byte, to .kit/history/ (the last 30 are kept). undo() puts the newest copy back and removes it from the history.
The file name tells what is needed to judge a restore: <time>_<what was done>_<first 8 hex of the sha1 of story.txt right after that edit>.txt.
The folder starts with a dot, so the server never serves it, and it carries its own .gitignore (projects updated from older versions need nothing)."""
import datetime, hashlib, json, os, re
from kitcore import Conflict, REFS_FILE, ROOT, STORY, book_path, replace_file

DIR = os.path.join(ROOT, ".kit", "history")
DIR_REFS = os.path.join(ROOT, ".kit", "history-refs")
UNDONE = os.path.join(ROOT, ".kit", "undone")  # what the file looked like just before an undo (so an undo can itself be taken back by hand)
UNDONE_REFS = os.path.join(ROOT, ".kit", "undone-refs")
KEEP = 30
NAME = re.compile(r"^(\d{8}-\d{6}-\d{6})_([a-z]+)_([0-9a-f]{8})\.txt$")


def history_dir(book="story"):
    import kitcore
    if book == "refs":
        if DIR_REFS != os.path.join(ROOT, ".kit", "history-refs"):
            return DIR_REFS
        root = getattr(kitcore, "ROOT", ROOT)
        return os.path.join(root, ".kit", "history-refs")
    if DIR != os.path.join(ROOT, ".kit", "history"):
        return DIR
    root = getattr(kitcore, "ROOT", ROOT)
    return os.path.join(root, ".kit", "history")


def undone_dir(book="story"):
    import kitcore
    if book == "refs":
        if UNDONE_REFS != os.path.join(ROOT, ".kit", "undone-refs"):
            return UNDONE_REFS
        root = getattr(kitcore, "ROOT", ROOT)
        return os.path.join(root, ".kit", "undone-refs")
    if UNDONE != os.path.join(ROOT, ".kit", "undone"):
        return UNDONE
    root = getattr(kitcore, "ROOT", ROOT)
    return os.path.join(root, ".kit", "undone")


def redo_dir(book="story"):
    """.kit/redo (.kit/redo-refs): what undo() took away, next to the history folder."""
    return os.path.join(os.path.dirname(history_dir(book)), "redo-refs" if book == "refs" else "redo")


def book_file(book="story"):
    import kitcore
    if book == "refs":
        if REFS_FILE != os.path.join(ROOT, "scenario", "reference.txt"):
            return REFS_FILE
        return kitcore.book_path("refs")
    if STORY != os.path.join(ROOT, "scenario", "story.txt"):
        return STORY
    return kitcore.book_path("story")


def read_bytes(book="story"):
    """The raw bytes of story.txt / reference.txt, or None when missing."""
    try:
        return open(book_file(book), "rb").read()
    except OSError:
        return None


def read_story(book="story"):
    return read_bytes(book)


def digest(data):
    return hashlib.sha1(data).hexdigest()[:8]


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    open(tmp, "wb").write(data)
    replace_file(tmp, path)


def keep_out_of_git(folder):
    mark = os.path.join(folder, ".gitignore")
    os.makedirs(folder, exist_ok=True)
    if not os.path.exists(mark):
        open(mark, "w", encoding="utf-8", newline="\n").write("# snapshots are a safety net on this computer, not part of the project\n*\n")


def entries(book="story", d=None):
    """[{id, label, time, after}] oldest first (id = file name without .txt)."""
    d = d or history_dir(book)
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        m = NAME.match(f)
        if m:
            out.append(dict(id=f[:-4], label=m.group(2), time=m.group(1), after=m.group(3)))
    return out


def trim(folder):
    names = sorted(f for f in os.listdir(folder) if f.endswith(".txt"))
    for f in names[:-KEEP]:
        os.remove(os.path.join(folder, f))
    for f in os.listdir(folder):  # a sidecar whose snapshot is gone
        if f.endswith(".json") and f[:-5] + ".txt" not in names[-KEEP:]:
            os.remove(os.path.join(folder, f))


def redo_entries(book="story"):
    return entries(book, redo_dir(book))


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def record(label, before, book="story", force=False):
    """Call after an edit that started from the bytes `before`: when the file really changed, keep `before` as a snapshot."""
    if before is None:
        before = b""
    after = read_bytes(book)
    if after is None or (after == before and not force):
        return None
    d = history_dir(book)
    name = "%s_%s_%s.txt" % (stamp(), re.sub(r"[^a-z]", "", label.lower()) or "edit", digest(after))
    try:
        keep_out_of_git(d)
        write_bytes(os.path.join(d, name), before)
        trim(d)
        rd = redo_dir(book)  # a new edit ends the redo line
        for f in os.listdir(rd) if os.path.isdir(rd) else []:
            if NAME.match(f):
                os.remove(os.path.join(rd, f))
    except OSError:  # the edit itself is already saved: a full disk or a locked folder must not turn it into an error
        return None
    return name[:-4]


def side_files(src_id, move_to):
    """Copy the 3 non-story files of a restore from backup `src_id`; the sidecar json moves to `move_to` (a path without extension)."""
    import backups
    for rel in backups.FILES[1:]:
        src = os.path.join(backups.folder(), src_id, rel)
        if os.path.isfile(src):
            write_bytes(os.path.join(backups.media.ROOT, rel), open(src, "rb").read())


def sidecar(folder, eid):
    p = os.path.join(folder, eid + ".json")
    if not os.path.isfile(p):
        return None, p
    try:
        return json.load(open(p, encoding="utf-8")), p
    except (OSError, ValueError):
        return None, p


def move_sidecar(meta, old, new):
    if meta is not None:
        write_bytes(new + ".json", json.dumps(meta).encode("utf-8"))
    if os.path.exists(old):
        os.remove(old)


def undo(expect=None, force=False, book="story"):
    """Restore the newest snapshot byte for byte and remove it from the history. Returns what was undone.
    409 (Conflict) when the page's idea of «the newest» differs (`expect` = the snapshot id it knows), or when story.txt / reference.txt is no longer the file
    that edit produced (it was edited since, in the page or outside it) and `force` is not set; the file as it was is kept in .kit/undone/."""
    ents = entries(book)
    if not ents:
        raise ValueError("چیزی برای برگرداندن نیست")
    last = ents[-1]
    if expect and expect != last["id"]:
        raise Conflict("آخرین تغییر عوض شده؛ صفحه را دوباره بارگذاری کن.")
    now = read_bytes(book)
    if now is not None and digest(now) != last["after"] and not force:
        raise Conflict("فایل بعد از آن تغییر دوباره عوض شده (در صفحه یا بیرون از آن)؛ اگه می‌خوای باز هم برگردد، با force بفرست.")
    d = history_dir(book)
    path = os.path.join(d, last["id"] + ".txt")
    data = open(path, "rb").read()
    if now is not None:
        u = undone_dir(book)
        keep_out_of_git(u)
        write_bytes(os.path.join(u, "%s_%s.txt" % (stamp(), digest(now))), now)
        trim(u)
    rd = redo_dir(book)
    keep_out_of_git(rd)
    rpath = os.path.join(rd, "%s_%s_%s.txt" % (stamp(), last["label"], digest(data)))
    write_bytes(rpath, now if now is not None else b"")
    trim(rd)
    meta, mpath = sidecar(d, last["id"])
    try:
        put_back(book, data)
        if meta and meta.get("before"):
            side_files(meta["before"], None)
    except Exception:
        if os.path.exists(rpath):
            os.remove(rpath)
        raise
    os.remove(path)
    move_sidecar(meta, mpath, rpath[:-4])
    return dict(id=last["id"], label=last["label"], time=last["time"])


def put_back(book, data):
    bf = book_file(book)
    if not data and book == "refs":
        if os.path.exists(bf):
            os.remove(bf)
    else:
        write_bytes(bf, data)


def redo(expect=None, force=False, book="story"):
    """Take back the newest undo: the file must still be the state that undo produced (else Conflict unless force)."""
    ents = redo_entries(book)
    if not ents:
        raise ValueError("چیزی برای دوباره انجام دادن نیست")
    last = ents[-1]
    if expect and expect != last["id"]:
        raise Conflict("آخرین برگرداندن عوض شده؛ صفحه را دوباره بارگذاری کن.")
    now = read_bytes(book)
    cur = now if now is not None else b""
    if digest(cur) != last["after"] and not force:
        raise Conflict("فایل بعد از برگرداندن دوباره عوض شده (در صفحه یا بیرون از آن)؛ اگه می‌خوای باز هم انجام شود، با force بفرست.")
    path = os.path.join(redo_dir(book), last["id"] + ".txt")
    data = open(path, "rb").read()
    d = history_dir(book)
    keep_out_of_git(d)
    hpath = os.path.join(d, "%s_%s_%s.txt" % (stamp(), last["label"], digest(data)))
    write_bytes(hpath, cur)
    trim(d)
    meta, mpath = sidecar(redo_dir(book), last["id"])
    try:
        put_back(book, data)
        if meta and meta.get("restored"):
            side_files(meta["restored"], None)
    except Exception:
        if os.path.exists(hpath):
            os.remove(hpath)
        raise
    os.remove(path)
    move_sidecar(meta, mpath, hpath[:-4])
    return dict(id=last["id"], label=last["label"], time=last["time"])

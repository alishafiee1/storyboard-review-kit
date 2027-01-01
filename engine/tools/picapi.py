# -*- coding: utf-8 -*-
"""Picture-slot endpoints kept out of api.py (it registers them by importing this module as its last line)."""
import datetime, json, os, re
from history import keep_out_of_git
from api import route, req_book, book_file
from kitcore import BOOK_RULES, KEYLINE, read_lines, write_lines
from edits import IMG_KEYS, image_range
from media import archived_images, scan_images
from story import parse_prompts


@route("/api/delslot", snapshot=True)
def delslot(d):
    """delete an EMPTY picture slot {id}: no lines, no files, no archive, no prompt. Only story.txt changes."""
    if req_book(d) != "story":
        raise ValueError("حذف جای خالی فقط برای تصویرهای داستان ممکن است")
    iid = str(d.get("id") or "")
    path = book_file("story")
    lines = read_lines(path)
    _, _, i, end = image_range(lines, iid)
    for l in lines[i + 1:end]:
        kv = KEYLINE.match(l.strip())
        if l.strip() and not (kv and kv.group(1) in IMG_KEYS):
            raise ValueError("این تصویر خالی نیست")
    if scan_images("story").get(iid, {}).get("versions") or archived_images(iid) or iid in parse_prompts():
        raise ValueError("این تصویر خالی نیست")
    del lines[i:end]
    write_lines(path, lines)


@route("/api/promptstylecopy")
def promptstylecopy(d):
    """read-only: one prompt as it is in the editor now, with its style exactly once."""
    import promptstyle
    id_, text = str(d.get("id") or ""), d.get("text")
    if not any(BOOK_RULES[b]["item_re"].fullmatch(id_) for b in ("story", "refs")) or not isinstance(text, str):
        raise ValueError("شناسهٔ تصویر نامعتبر است")
    return dict(ok=True, text=promptstyle.outgoing(id_, text))


@route("/api/promptcopy")
def promptcopy(d):
    """read-only: the copy-ready prompt text (as /api/batch) of the pictures {ids}, in the order given."""
    import batch
    ids = d.get("ids")
    ok = lambda i: any(BOOK_RULES[b]["item_re"].fullmatch(str(i)) for b in ("story", "refs"))  # a picture (IMG045) or a reference (CH_MIMO)
    if not isinstance(ids, list) or not ids or not all(ok(i) for i in ids):
        raise ValueError("شناسهٔ تصویر نامعتبر است")
    return batch.ids_text(list(dict.fromkeys(str(i) for i in ids)))


def _store_path(iid):
    import picstore
    if not re.fullmatch(r"IMG\d{3,4}", iid):
        raise ValueError("شناسهٔ تصویر نامعتبر است")
    return os.path.join(picstore.folder(), iid + ".json")


@route("/api/picarchive", snapshot=True)
def picarchive(d):
    """take a whole picture {id} (marker + its lines) out of story.txt into .kit/archived-pictures/<id>.json."""
    if req_book(d) != "story":
        raise ValueError("آرشیو کامل تصویر فقط برای داستان ممکن است")
    ids = [str(x) for x in d["ids"]] if isinstance(d.get("ids"), list) else [str(d.get("id") or "")]
    path = book_file("story")
    lines = read_lines(path)
    if len(set(ids)) != len(ids):
        raise ValueError("شناسهٔ تصویر تکراری است")
    for iid in ids:
        if image_range(lines, iid)[0] == "scene-00":
            raise ValueError("تامبنیل آرشیو نمی‌شود")
    for iid in ids:
        _archive_one(lines, iid)
    write_lines(path, lines)


def _archive_one(lines, iid):
    import picstore
    sid, s, i, end = image_range(lines, iid)
    prev = [m.group(1) for l in lines[s + 1:i] for m in [picstore.MARK.match(l)] if m]
    title = next((l.split(":", 1)[1].strip() for l in lines[i + 1:end] if l.strip().startswith("title:")), "")
    sp = _store_path(iid)
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    keep_out_of_git(os.path.dirname(sp))
    with open(sp, "w", encoding="utf-8") as fh:
        json.dump(dict(id=iid, scene=sid, after=prev[-1] if prev else None, lines=lines[i:end], title=title,
                       time=datetime.datetime.now().isoformat(timespec="microseconds")), fh, ensure_ascii=False)
    del lines[i:end]




@route("/api/picrestore", snapshot=True)
def picrestore(d):
    """put an archived picture {id} back: after its old neighbour, else at the end of its scene, else of the last scene."""
    import picstore
    from kitcore import BOOK_RULES
    from story import scene_ranges
    iid = str(d.get("id") or "")
    try:
        with open(_store_path(iid), encoding="utf-8") as fh:
            e = json.load(fh)
    except OSError:
        raise ValueError("این تصویر در آرشیو نیست")
    path = book_file("story")
    lines = read_lines(path)
    if any(picstore.MARK.match(l) and l.strip() == f"[{iid}]" for l in lines):
        raise ValueError("این تصویر همین حالا در صفحه است")
    at = None
    if e.get("after"):
        try:
            sid, _, _, end = image_range(lines, e["after"])
            at = end if sid == e["scene"] else None
        except ValueError:
            pass
    if at is None:
        rs = scene_ranges(lines)
        r = next((x for x in rs if x[0] == e["scene"]), rs[-1] if rs else None)
        if r is None:
            raise ValueError("صحنه‌ای برای برگرداندن نیست")
        at = r[2]
        while at > r[1] + 1 and not lines[at - 1].strip():
            at -= 1
    lines[at:at] = e["lines"]
    write_lines(path, lines)


@route("/api/backup")
def backup_save(d):
    """save a named text backup {name} of scenario + prompts (no images/audio)."""
    import backups
    return dict(ok=True, id=backups.save(str(d.get("name") or "")))


@route("/api/backuprestore", snapshot=True)
def backup_restore(d):
    """put a text backup {id} back; the current texts are saved first as «پیش از بازگردانی»."""
    import backups
    return backups.restore(d.get("id"))

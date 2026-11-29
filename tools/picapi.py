# -*- coding: utf-8 -*-
"""Picture-slot endpoints kept out of api.py (it registers them by importing this module as its last line)."""
from api import route, req_book, book_file
from kitcore import KEYLINE, read_lines, write_lines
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

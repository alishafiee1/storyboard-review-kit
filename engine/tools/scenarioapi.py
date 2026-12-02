# -*- coding: utf-8 -*-
"""Scenario upload (registered by api.py importing this module): POST /api/scenario/upload {name, text}.
A text that is a valid kit story replaces scenario/story.txt (after a named backup, undoable); anything else is kept in inbox/."""
import datetime, os, re
import backups, history, kitcore, story
from api import route
from kitcore import BOOK_RULES, ROOT, replace_file

MAX_TEXT = 1_500_000
UPLOAD_PATH = "/api/scenario/upload"


def clean_name(name):
    base = re.split(r"[\\/]", str(name or ""))[-1]
    base = re.sub(r"[^\w.\- ]", "", base).strip().lstrip(".")[:80].strip()
    return base or "scenario.txt"


def is_kit_story(lines):
    hr = BOOK_RULES["story"]["header_re"]
    return any(hr.match(l.strip()) for l in lines) and len(story.story_scenes(lines)) >= 1


def write_bytes_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    replace_file(tmp, path)


@route(UPLOAD_PATH)
def upload(d):
    d = d or {}
    text = d.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("فایل خالی است")
    if len(text.encode("utf-8")) > MAX_TEXT:
        raise ValueError("فایل بزرگ‌تر از ۱٫۵ مگابایت است")
    name = clean_name(d.get("name"))
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if is_kit_story(lines):
        if d.get("replace") is not True:  # replacing story.txt needs the page to confirm first
            return dict(ok=True, kind="confirm", scenes=len(story.story_scenes(lines)))
        bid = backups.save("پیش از آپلود سناریو")
        before = history.read_bytes()
        write_bytes_atomic(kitcore.book_path("story"), (text.rstrip("\n") + "\n").encode("utf-8"))
        history.record("upload", before)
        return dict(ok=True, kind="story", scenes=len(story.story_scenes(lines)), backup=bid)
    base, ext = os.path.splitext("inbox/%s_%s" % (datetime.datetime.now().strftime("%Y%m%d-%H%M%S"), name))
    rel, n = base + ext, 1
    while os.path.exists(os.path.join(ROOT, *rel.split("/"))):  # two uploads of the same name in one second
        n += 1
        rel = "%s-%d%s" % (base, n, ext)
    write_bytes_atomic(os.path.join(ROOT, *rel.split("/")), text.encode("utf-8"))
    return dict(ok=True, kind="inbox", path=rel)

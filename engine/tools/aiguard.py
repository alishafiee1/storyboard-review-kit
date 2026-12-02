# -*- coding: utf-8 -*-
"""The project-folder limit for the AI, enforced in code: every path the AI may read or write goes through safe_path()."""
import os, re
import kitcore

WRITABLE = ("scenario/story.txt", "scenario/reference.txt")  # the two files history.py can undo
OUT = "مسیر بیرون از پروژه است"
NO_WRITE = "هوش مصنوعی اجازهٔ نوشتن این فایل را ندارد"


def safe_path(rel, write=False):
    """Absolute path of a project-relative `rel`, or ValueError (Persian message)."""
    if not isinstance(rel, str) or not rel.strip() or "\0" in rel:
        raise ValueError(OUT)
    rel = rel.strip()
    if rel.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", rel) or os.path.isabs(rel):
        raise ValueError(OUT)
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or ".." in parts:
        raise ValueError(OUT)
    low = [p.lower() for p in parts]
    if low[0].startswith(".env") or low[-1].startswith(".env") or low[0] in (".kit", ".git", "engine"):
        raise ValueError(OUT)
    norm = "/".join(parts)
    if write and norm not in WRITABLE:
        raise ValueError(NO_WRITE)
    root = os.path.realpath(kitcore.ROOT)
    full = os.path.realpath(os.path.join(root, *parts))
    if full != root and not full.startswith(root + os.sep):
        raise ValueError(OUT)
    rl = os.path.relpath(full, root).replace(os.sep, "/").split("/")[0].lower()
    if rl.startswith(".env") or rl in (".kit", ".git", "engine"):
        raise ValueError(OUT)
    return full


def read_text(rel, limit=400_000):
    with open(safe_path(rel), encoding="utf-8", errors="replace") as fh:
        return fh.read(limit)

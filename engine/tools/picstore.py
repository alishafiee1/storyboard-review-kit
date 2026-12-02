# -*- coding: utf-8 -*-
"""Archived pictures store: .kit/archived-pictures/<id>.json (the picture's exact story lines). Image files are never touched."""
import json, os, re
import media

MARK = re.compile(r"^\s*\[(IMG\d{3,4})\]\s*$")


def folder():
    return os.path.join(media.ROOT, ".kit", "archived-pictures")


def entries():
    """All store entries, newest first."""
    out = []
    for f in (os.listdir(folder()) if os.path.isdir(folder()) else []):
        if f.endswith(".json"):
            try:
                with open(os.path.join(folder(), f), encoding="utf-8") as fh:
                    out.append(json.load(fh))
            except (OSError, ValueError):
                pass
    return sorted(out, key=lambda e: e.get("time", ""), reverse=True)


def archived_pictures(lines):
    """Store entries whose id is not a marker in `lines` (so undo/redo stay consistent), newest first."""
    placed = {m.group(1) for l in lines for m in [MARK.match(l)] if m}
    return [e for e in entries() if e.get("id") not in placed]

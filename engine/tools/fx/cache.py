# -*- coding: utf-8 -*-
"""Compile cache: .kit/fx-cache/<sha256>/preview.mp4 + meta.json. The key covers everything that changes the picture, so the same key means the same video.
Output is served only through safe_path(), which rejects anything outside .kit/fx-cache."""
import hashlib, json, os

FX_VERSION = "1"  # bump when an effect's output changes: every old cache entry then becomes a miss
CACHE_REL = os.path.join(".kit", "fx-cache")
_SHA = {}


def cache_root(root):
    return os.path.join(root, CACHE_REL)


def file_sha256(path):
    """sha256 of a file's bytes (remembered while size and mtime stay the same)."""
    st = os.stat(path)
    k = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    if k not in _SHA:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        _SHA[k] = h.hexdigest()
    return _SHA[k]


def make_key(parts):
    """sha256 over the canonical json of `parts` (a dict of plain values; key order does not matter)."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def entry_dir(root, key):
    return os.path.join(cache_root(root), key)


def lookup(root, key, name="preview.mp4"):
    """The meta dict of a finished cache entry, or None."""
    d = entry_dir(root, key)
    try:
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
    except (OSError, ValueError):
        return None
    return meta if os.path.isfile(os.path.join(d, name)) else None


def store_meta(root, key, meta):
    d = entry_dir(root, key)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, "meta.json.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, os.path.join(d, "meta.json"))


def rel_path(key, name="preview.mp4"):
    return (CACHE_REL + "/" + key + "/" + name).replace("\\", "/")


def safe_path(root, rel):
    """Absolute path of a file inside .kit/fx-cache, or ValueError. Folders, '..', links out of the folder and anything else are refused."""
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        raise ValueError("مسیر درست نیست / bad path")
    base = os.path.realpath(cache_root(root))
    p = os.path.realpath(os.path.join(root, rel.replace("\\", "/")))
    if os.path.commonpath([p, base]) != base or p == base or not os.path.isfile(p):
        raise ValueError("این فایل در پوشهٔ کش افکت‌ها نیست / not a file of the effects cache")
    return p

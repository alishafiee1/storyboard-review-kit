# -*- coding: utf-8 -*-
"""Review checkpoint: what changed since the last review, and what is still open, grouped by shot.
  python engine/tools/review.py status [--json]        changes since the checkpoint + every open item (first run creates the checkpoint)
  python engine/tools/review.py done [-m message]       move the checkpoint to now
  python engine/tools/review.py resolve IMG012 [--keep-note]   clear «status: redo», archive «note:» as «note-done:»
The baseline lives in a hidden git dir  .kit/review.git  (work-tree = the project folder), used ONLY with
  git --git-dir=.kit/review.git --work-tree=.
so it never touches the parent repo. Only text is tracked (scenario/, prompts/, styles/). Pictures and videos are not in
git: .kit/review-media.json keeps path -> size, sha1. Without git the text is copied to .kit/review-snapshot/ instead.
Nothing here runs by itself: the checkpoint moves only when you run `done` (or the first `status`)."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from kitcore import BOOK_RULES, IMG_EXT, ROOT as KIT_ROOT, VID_EXT, read_lines, write_lines  # noqa: E402
from story import parse_prompts, parse_scene, scene_ranges  # noqa: E402
from edits import patch_image  # noqa: E402
from flowname import config  # noqa: E402
import styles  # noqa: E402

GITDIR = ".kit/review.git"
MEDIA = ".kit/review-media.json"
STYLE_USED = ".kit/style-used.json"
SNAP = ".kit/review-snapshot"
TEXT_EXT = (".txt", ".md", ".json")
MEDIA_DIRS = ("images", "videos")
STORY_REL, REFS_REL = "scenario/story.txt", "scenario/reference.txt"
PROMPT_FILES = (("prompts/prompts.txt", "prompt"), ("prompts/video-prompts.txt", "video-prompt"))
KIT_IGNORE = "review.git/\nreview-media.json\nreview-snapshot/\n"
EMPTY = "(بدون ورودی / none)"


# ---------- files ----------
def _p(root, rel):
    return os.path.join(root, *rel.split("/"))


def text_files(root):
    """Posix relative paths of the tracked text: everything in scenario/ and prompts/, and styles/."""
    out = []
    for top in ("scenario", "prompts", "styles"):
        for d, dirs, files in os.walk(_p(root, top)):
            dirs[:] = [x for x in dirs if not x.startswith(".") and x != "__pycache__"]
            out += [os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/") for f in files if f.lower().endswith(TEXT_EXT) and not f.endswith(".tmp")]
    return sorted(out)


def read_text(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().replace("\r\n", "\n")


def current_texts(root):
    return {r: read_text(_p(root, r)) for r in text_files(root)}


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def scan_media(root, old=None):
    """{rel: {size, sha1, mtime}} for pictures and videos. A file whose size and mtime did not change keeps its old sha1 (no re-reading)."""
    old, out = old or {}, {}
    exts = tuple(IMG_EXT + VID_EXT)
    for top in MEDIA_DIRS:
        for d, dirs, files in os.walk(_p(root, top)):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for f in files:
                if not f.lower().endswith(exts):
                    continue
                path = os.path.join(d, f)
                rel = os.path.relpath(path, root).replace(os.sep, "/")
                st = os.stat(path)
                prev = old.get(rel)
                same = prev and prev.get("size") == st.st_size and prev.get("mtime") == st.st_mtime_ns
                out[rel] = dict(size=st.st_size, sha1=prev["sha1"] if same else _sha1(path), mtime=st.st_mtime_ns)
    return out


def load_manifest(root):
    try:
        with open(_p(root, MEDIA), encoding="utf-8") as fh:
            return json.load(fh).get("files", {})
    except (OSError, ValueError, AttributeError):
        return None


def save_manifest(root, files):
    os.makedirs(_p(root, ".kit"), exist_ok=True)
    tmp = _p(root, MEDIA) + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict(version=1, time=time.strftime("%Y-%m-%d %H:%M:%S"), files=files), fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, _p(root, MEDIA))


# ---------- baseline store: git (preferred) or a plain snapshot ----------
def git_ok():
    return shutil.which("git") is not None


def _git(root, *args, input=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", "--git-dir=" + GITDIR, "--work-tree=."] + list(args), cwd=root, capture_output=True, env=env, input=input)


def _git_has_commit(root):
    return os.path.isdir(_p(root, GITDIR)) and git_ok() and _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode == 0


def backend_of(root):
    """'git' / 'snapshot' when a baseline exists, else None."""
    if _git_has_commit(root):
        return "git"
    return "snapshot" if os.path.isdir(_p(root, SNAP)) else None


def _keep_out_of_parent(root):
    """The parent repo (a monorepo above the project, or the project's own git) must never pick these up."""
    os.makedirs(_p(root, ".kit"), exist_ok=True)
    p = _p(root, ".kit/.gitignore")
    cur = read_text(p) if os.path.exists(p) else ""
    add = [x for x in KIT_IGNORE.split() if x not in cur.split()]
    if add:
        with open(p, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(("\n" if cur and not cur.endswith("\n") else "") + "\n".join(add) + "\n")


def _chunks(items, n=40):
    for i in range(0, len(items), n):
        yield items[i:i + n]


def _git_save(root, msg):
    if not os.path.isdir(_p(root, GITDIR)):
        os.makedirs(_p(root, ".kit"), exist_ok=True)
        r = _git(root, "init", "-q")
        if r.returncode:
            raise RuntimeError("git init failed: " + r.stderr.decode("utf-8", "replace").strip())
        for k, v in (("user.name", "kit-review"), ("user.email", "kit-review@localhost"), ("commit.gpgsign", "false"),
                     ("core.autocrlf", "false"), ("core.quotepath", "false")):
            _git(root, "config", k, v)
    files = text_files(root)
    for part in _chunks(files):
        r = _git(root, "add", "-f", "--", *part)  # -f: the project's own .gitignore must not hide the tracked text
        if r.returncode:
            raise RuntimeError("git add failed: " + r.stderr.decode("utf-8", "replace").strip())
    tracked = [x for x in _git(root, "ls-files").stdout.decode("utf-8", "replace").split("\n") if x]
    gone = [x for x in tracked if x not in set(files)]
    for part in _chunks(gone):
        _git(root, "rm", "--cached", "-q", "--ignore-unmatch", "--", *part)
    r = _git(root, "commit", "-q", "--allow-empty", "-m", msg)
    if r.returncode:
        raise RuntimeError("git commit failed: " + (r.stderr + r.stdout).decode("utf-8", "replace").strip())
    return _git(root, "rev-parse", "--short", "HEAD").stdout.decode().strip()


def _snap_save(root):
    d = _p(root, SNAP)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    for rel in text_files(root):
        dest = os.path.join(d, *rel.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(_p(root, rel), dest)
    return time.strftime("%Y%m%d-%H%M%S")


def save_baseline(root, msg="review checkpoint"):
    """Move the checkpoint to the current state. Returns (backend, id)."""
    _keep_out_of_parent(root)
    if git_ok():
        try:
            ident = _git_save(root, msg)
            shutil.rmtree(_p(root, SNAP), ignore_errors=True)  # an old snapshot must not shadow the git baseline
            save_manifest(root, scan_media(root, load_manifest(root)))
            return "git", ident
        except RuntimeError:
            if _git_has_commit(root):
                raise
    ident = _snap_save(root)
    save_manifest(root, scan_media(root, load_manifest(root)))
    return "snapshot", ident


def baseline_texts(root):
    """{rel: text} as of the checkpoint."""
    be = backend_of(root)
    out = {}
    if be == "git":
        names = [x for x in _git(root, "ls-tree", "-r", "--name-only", "HEAD").stdout.decode("utf-8", "replace").split("\n") if x]
        for n in names:
            out[n] = _git(root, "show", "HEAD:" + n).stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    elif be == "snapshot":
        d = _p(root, SNAP)
        for dd, _, files in os.walk(d):
            for f in files:
                out[os.path.relpath(os.path.join(dd, f), d).replace(os.sep, "/")] = read_text(os.path.join(dd, f))
    return out


MAX_REFS = 5  # more references than this on one picture -> a warning in status


# ---------- reading the text into a per-shot model ----------
def build_model(texts):
    """{shot_id: {scene, fields: {name: text}, open: [text]}} from {rel: text}."""
    shots = {}

    def shot(i, scene=""):
        s = shots.setdefault(i, dict(scene=scene, fields={}, open=[]))
        s["scene"] = s["scene"] or scene
        return s

    def issues(s, objs):
        s["open"] += ["format-issue: " + x["msg"] for o in objs for x in o.get("issues", [])]

    for book, rel in (("story", STORY_REL), ("refs", REFS_REL)):
        if rel not in texts:
            continue
        lines = texts[rel].split("\n")
        for sid, a, b in scene_ranges(lines, book=book):
            sc = parse_scene(lines[a:b], book=book)
            ss = shot(sid, sid)
            ss["fields"]["scene"] = " | ".join([sc["title"], sc["time"], "model=" + sc["model"], "fx=" + sc["fx"], "off=%s" % sc["off"]] + [e["text"] for e in sc["env"]])
            issues(ss, [sc] + sc["env"] + sc["warnings"])
            for blk in sc["blocks"]:
                for im in blk["images"]:
                    s = shot(im["id"], sid)
                    f = s["fields"]
                    f.update({"status": im["status"], "note": im["note"], "note-done": im["note_done"], "title": im["title"], "image-stale": str(im["stale"]),
                              "fx": im["fx"], "pick": im["pick"], "off": str(im["off"]), "style": im["style"],
                              "tag": im.get("tag", "")})
                    for n, extra in enumerate(im.get("tags", [])[1:], start=2):
                        f[f"tag {n}"] = extra
                    if im["note"]:
                        s["open"].append("note: " + im["note"])
                    if im["status"] == "redo":
                        s["open"].append("status: redo")
                    if im["stale"]:
                        s["open"].append("image-stale")
                    issues(s, [im])
                acts = []
                for it in blk["items"]:
                    s = shot(it["img"] or sid, sid)
                    if it["k"] == "act":
                        acts.append((it["label"] or "") + "|" + it["fa"])
                    else:
                        s["fields"]["say " + it["id"]] = "%s: %s / %s" % (it["sp"], it["fa"], it["en"] or "")
                        s["fields"]["voice " + it["id"]] = json.dumps(it["voice"], sort_keys=True, ensure_ascii=False)
                        s["fields"]["voice-stale " + it["id"]] = ",".join(it["stale_own"])
                        if it["vstale"]:
                            s["open"].append("voice-stale: %s (%s)" % (it["id"], ",".join(it["vstale"])))
                    issues(s, [it])
                    if acts:
                        s["fields"]["act"] = "\n".join(acts)
    for rel, key in PROMPT_FILES:
        if rel in texts:
            for i, d in parse_prompts(texts[rel].split("\n")).items():
                shot(i)["fields"][key] = d["prompt"]
                refs = [r for r in d["refs"] if r]
                if len(refs) > MAX_REFS and re.match(r"IMG\d", i):
                    msg = "%s: %d مرجع؛ حداکثر %d" % (i, len(refs), MAX_REFS)
                    if msg not in shot(i)["open"]:
                        shot(i)["open"].append(msg)
    return shots


def diff_models(old, new):
    """{shot_id: [{field, old, new}]} (old / new None = the shot or field did not exist)."""
    out = {}
    for i in sorted(set(old) | set(new)):
        a, b = old.get(i), new.get(i)
        if a is None:
            ch = [dict(field="new shot", old=None, new=None)]
        elif b is None:
            ch = [dict(field="removed shot", old=None, new=None)]
        else:
            ch = [dict(field=k, old=a["fields"].get(k), new=b["fields"].get(k))
                  for k in sorted(set(a["fields"]) | set(b["fields"])) if a["fields"].get(k) != b["fields"].get(k)]
        if ch:
            out[i] = ch
    return out


# ---------- media ----------
def media_shot(rel):
    """Shot id of a picture / video file from its name: IMG012_x.png, VID012_x.mp4 -> IMG012; refs: CH_ALI_ab12cd34_2K.png -> CH_ALI."""
    name = os.path.basename(rel)
    m = re.match(r"(?:IMG|VID)(\d{3,4})(?!\d)", name)
    if m:
        return "IMG" + m.group(1)
    m = re.match(r"([A-Z][A-Z0-9]*_[A-Z0-9]+(?:_[A-Z0-9]+)*)", name)
    return m.group(1) if m else "(other)"


def diff_media(old, new):
    """[(rel, 'added' / 'changed' / 'removed')]. With no old manifest there is nothing to compare."""
    if old is None:
        return []
    out = [(r, "added") for r in sorted(set(new) - set(old))]
    out += [(r, "changed") for r in sorted(set(new) & set(old)) if new[r]["sha1"] != old[r]["sha1"] or new[r]["size"] != old[r]["size"]]
    out += [(r, "removed") for r in sorted(set(old) - set(new))]
    return out


# ---------- style flags ----------
def style_hash(text):
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def load_style_used(root):
    try:
        with open(_p(root, STYLE_USED), encoding="utf-8") as fh:
            return json.load(fh).get("pictures", {})
    except (OSError, ValueError, AttributeError):
        return {}


def save_style_used(root, pics):
    os.makedirs(_p(root, ".kit"), exist_ok=True)
    tmp = _p(root, STYLE_USED) + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dict(version=1, pictures=pics), fh, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, _p(root, STYLE_USED))


def style_flags(root, pics, media):
    """({id: {level, why}}, new record) for every picture of the story. `pics` = {id: dict(style=<name from story.txt>, stale=bool)}.
    The record {id: {style, hash, image}} keeps the hash of the style text (name = the picture's own style, else style_default) as of the moment the
    picture file was first seen or changed (= built), so a later edit of the style file shows.
    red = no picture file, or image-stale.  yellow = the style text changed after the picture was built."""
    used, new_used, flags = load_style_used(root), {}, {}
    imgs = {}
    for rel, m in media.items():
        if rel.startswith("images/") and rel.lower().endswith(tuple(IMG_EXT)):
            imgs.setdefault(media_shot(rel), []).append("%s:%s" % (m["size"], m["mtime"]))
    default = str(config(root).get("style_default") or "")
    for i, p in pics.items():
        name = p.get("style") or default
        text = styles.resolve(name, root)[0]
        h = style_hash(text) if text else ""
        image = ",".join(sorted(imgs.get(i, [])))
        prev = used.get(i)
        rec = prev if prev and prev.get("image") == image and prev.get("style") == name else dict(style=name, hash=h, image=image)
        new_used[i] = rec
        if not image:
            flags[i] = dict(level="red", why="no picture file")
        elif p.get("stale"):
            flags[i] = dict(level="red", why="image-stale")
        elif text and rec["hash"] and rec["hash"] != h:
            flags[i] = dict(level="yellow", why="style text changed since the picture was built (%s)" % name)
    return flags, new_used


def story_style_flags(root, pics):
    """style_flags for the pictures on disk, and the record saved (the stamp is written here, when a picture shows up)."""
    media = {}
    for d, dirs, files in os.walk(_p(root, "images")):  # size + mtime only: the page must not read every picture
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        for f in files:
            st = os.stat(os.path.join(d, f))
            media[os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")] = dict(size=st.st_size, mtime=st.st_mtime_ns)
    flags, used = style_flags(root, pics, media)
    save_style_used(root, used)
    return flags


# ---------- the three commands ----------
def status(root):
    be = backend_of(root)
    created = be is None
    if created:
        be, ident = save_baseline(root, "first review checkpoint")
    new = build_model(current_texts(root))
    old = new if created else build_model(baseline_texts(root))
    changes = diff_models(old, new)
    media = [] if created else diff_media(load_manifest(root), scan_media(root, load_manifest(root)))
    shots = {}
    flags = story_style_flags(root, {i: dict(style=s["fields"]["style"], stale=s["fields"]["image-stale"] == "True")
                                     for i, s in new.items() if "image-stale" in s["fields"]})
    for i, s in new.items():
        if s["open"]:
            shots.setdefault(i, dict(scene=s["scene"], changes=[], media=[], open=[]))["open"] = s["open"]
    for i, fl in flags.items():
        shots.setdefault(i, dict(scene=(new.get(i) or {}).get("scene", ""), changes=[], media=[], open=[]))["style_flag"] = fl
    for i, ch in changes.items():
        shots.setdefault(i, dict(scene=(new.get(i) or old.get(i))["scene"], changes=[], media=[], open=[]))["changes"] = ch
    for rel, how in media:
        i = media_shot(rel)
        shots.setdefault(i, dict(scene=(new.get(i) or {}).get("scene", ""), changes=[], media=[], open=[]))["media"].append(dict(path=rel, change=how))
    return dict(backend=be, created=created, shots=shots,
                summary=dict(shots=len(shots), changes=sum(len(v["changes"]) for v in shots.values()), media=len(media),
                             open=sum(len(v["open"]) for v in shots.values()), open_shots=sum(1 for v in shots.values() if v["open"]),
                             style_red=sum(1 for f in flags.values() if f["level"] == "red"), style_yellow=sum(1 for f in flags.values() if f["level"] == "yellow")))


def _natural(s):
    return re.sub(r"\d+", lambda m: m.group().zfill(6), s)


def _clip(v, n=50):
    v = " ".join((v or EMPTY).split())
    return v if len(v) <= n else v[:n - 1] + "…"


def _around(a, b, n=50):
    """Both texts clipped around the first place they differ (a long prompt with one changed word shows that word)."""
    a, b = " ".join((a or "").split()), " ".join((b or "").split())
    if max(len(a), len(b)) <= n:
        return a or EMPTY, b or EMPTY
    k = next((i for i in range(min(len(a), len(b))) if a[i] != b[i]), min(len(a), len(b)))
    s = max(0, k - 15)
    cut = lambda x: ("…" if s else "") + x[s:s + n] + ("…" if len(x) > s + n else "") if x else EMPTY
    return cut(a), cut(b)


def render(res):
    lines = []
    where = "git (.kit/review.git)" if res["backend"] == "git" else "snapshot (.kit/review-snapshot) — git نیست / git not found"
    if res["created"]:
        lines.append("نقطهٔ بازبینی ساخته شد / checkpoint created: %s" % where)
        lines.append("بار اول است: همهٔ موارد باز در زیر. / first run: all open items below.")
    else:
        lines.append("مقایسه با نقطهٔ بازبینی / compared with the checkpoint: %s" % where)
    for i in sorted(res["shots"], key=_natural):
        s = res["shots"][i]
        lines.append("")
        lines.append("== %s%s" % (i, "  (%s)" % s["scene"] if s["scene"] and s["scene"] != i else ""))
        for c in s["changes"]:
            if c["old"] is None and c["new"] is None:
                lines.append("  تغییر / changed: " + c["field"])
            else:
                a, b = _around(c["old"], c["new"])
                lines.append("  تغییر / changed: %s: %s -> %s" % (c["field"], a, b))
        for m in s["media"]:
            lines.append("  مدیا / media %s: %s" % (m["change"], m["path"]))
        for o in s["open"]:
            lines.append("  باز / open: " + _clip(o, 90))
        fl = s.get("style_flag")
        if fl:
            lines.append("  %s سبک / style %s: %s" % ("🔴" if fl["level"] == "red" else "🟡", fl["level"], fl["why"]))
    sm = res["summary"]
    lines += ["", "جمع / total: %d shots · %d changes · %d media · %d open (listed above: %d lines, in %d shots)" % (sm["shots"], sm["changes"], sm["media"], sm["open"], sum(len(x["open"]) for x in res["shots"].values()), sm["open_shots"])]
    if sm.get("style_red") or sm.get("style_yellow"):
        lines.append("سبک / style: %d red · %d yellow" % (sm["style_red"], sm["style_yellow"]))
    if not res["shots"]:
        lines.insert(1, "هیچ تغییر و مورد بازی نیست. / nothing changed, nothing open.")
    return "\n".join(lines)


def done(root, msg=""):
    texts_before = current_texts(root)
    be, ident = save_baseline(root, msg or "review checkpoint " + time.strftime("%Y-%m-%d %H:%M:%S"))
    still = sum(len(s["open"]) for s in build_model(texts_before).values())
    return dict(backend=be, id=ident, open=still, files=len(texts_before))


def resolve(root, shot_id, keep_note=False):
    """Clear «status: redo» and archive «note:» as «note-done:» through patch_image. Returns what was done."""
    book = "story" if BOOK_RULES["story"]["item_re"].fullmatch(shot_id) else "refs"
    if not BOOK_RULES[book]["item_re"].fullmatch(shot_id):
        raise ValueError("bad id: " + shot_id)
    path = _p(root, STORY_REL if book == "story" else REFS_REL)
    lines = read_lines(path)
    cur = None
    for sid, a, b in scene_ranges(lines, book=book):
        for blk in parse_scene(lines[a:b], book=book)["blocks"]:
            cur = cur or next((im for im in blk["images"] if im["id"] == shot_id), None)
    if cur is None:
        raise ValueError("%s not in %s" % (shot_id, os.path.basename(path)))
    did = []
    kw = {}
    if cur["status"] == "redo":
        kw["status"] = ""
        did.append("redo cleared")
    if cur["note"] and not keep_note:
        kw.update(note="", note_done=(cur["note_done"] + " / " if cur["note_done"] else "") + cur["note"])
        did.append("note archived")
    if kw:
        patch_image(lines, shot_id, book=book, **kw)
        write_lines(path, lines)
    return dict(id=shot_id, did=did)


def main(argv=None):
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=KIT_ROOT, help="the project folder (default: this project)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("status")
    a.add_argument("--json", action="store_true")
    d = sub.add_parser("done")
    d.add_argument("-m", "--message", default="")
    r = sub.add_parser("resolve")
    r.add_argument("id")
    r.add_argument("--keep-note", action="store_true")
    args = ap.parse_args(argv)
    root = os.path.abspath(args.root)
    try:
        if args.cmd == "status":
            res = status(root)
            print(json.dumps(res, ensure_ascii=False, indent=1) if args.json else render(res))
        elif args.cmd == "done":
            res = done(root, args.message)
            print("نقطهٔ بازبینی جلو رفت / checkpoint moved: %s %s (%d text files). هنوز باز / still open: %d" % (res["backend"], res["id"], res["files"], res["open"]))
        else:
            res = resolve(root, args.id, args.keep_note)
            print("%s: %s" % (res["id"], ", ".join(res["did"]) or "چیزی برای بستن نبود / nothing to resolve"))
    except (ValueError, RuntimeError) as e:
        print("خطا / error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

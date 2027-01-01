# -*- coding: utf-8 -*-
"""Picture styles: a short name -> one full style text. Choosing a style writes it at the START of each prompt in prompts/prompts.txt (see promptstyle.py).
  python engine/tools/styles.py list            the styles you can use (project and kit)
A picture picks its style with «style: <name>» under its [IMG###] in story.txt; no key = the project default («style_default» in kit-config.json).
A reference (CH_, LOC_, CAR_, PROP_, GRP_) always gets the project default. A name is looked for in <project>/styles/<name>.md, then engine/styles/<name>.md
(the kit's). No style found = no prefix and one warning, never an error."""
import logging, os, re, sys
import kitcore
from kitcore import read_lines
from flowname import config
from story import story_scenes

NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
PICTURE_RE = re.compile(r"IMG\d{3,4}")
log = logging.getLogger("styles")


def dirs(root=None, engine=None):
    root, engine = root or kitcore.ROOT, engine or kitcore.ENGINE
    return os.path.join(root, "styles"), os.path.join(engine, "styles")


def sections(text):
    """{'': text before the first «## », 'prompt': ..., 'notes': ..., 'characters': ...} (section names lower-cased)."""
    out, cur = {"": []}, ""
    for l in text.replace("\r\n", "\n").split("\n"):
        m = re.match(r"^##\s+(.+?)\s*$", l)
        if m:
            cur = m.group(1).strip().lower()
            out.setdefault(cur, [])
        else:
            out[cur].append(l)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def one_line(t):
    return re.sub(r"\s+", " ", t).strip()


def read_style_file(path):
    """dict(text, desc) from a <name>.md: the «## Prompt» section (else the whole file without «#» headings), plus the optional «## Characters» rules
    (lines still holding the placeholder «…» are ignored)."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    sec = sections(raw)
    head = "\n".join(l for l in sec[""].split("\n") if not l.startswith("#")).strip()
    body = sec.get("prompt") or sec.get("پرامپت") or head
    chars = " ".join(l.strip() for l in (sec.get("characters") or sec.get("شخصیت‌ها") or "").split("\n") if l.strip() and "…" not in l)
    text = one_line(body)
    if text.lower().startswith("write the picture style here"):  # the untouched starter template is not a style
        text = ""
    if text and chars:
        text += " Character rules: " + one_line(chars)
    return dict(text=text, desc=one_line(head) if sec.get("prompt") else "")


def resolve(name, root=None, engine=None):
    """(text, source) of a style name. text '' = nothing found (source says why)."""
    if not name:
        return "", "no style"
    if not NAME_RE.fullmatch(name):
        return "", "bad name"
    for src, d in zip(("project", "kit"), dirs(root, engine)):
        f = os.path.join(d, name + ".md")
        if os.path.isfile(f):
            t = read_style_file(f)["text"]
            return (t, src) if t else ("", src + " (empty file)")
    return "", "missing"


def listing(root=None, engine=None):
    """[dict(name, source, desc, shadowed)] project styles first, then kit styles (a kit style with the same name is shadowed)."""
    out, seen = [], set()
    for src, d in zip(("project", "kit"), dirs(root, engine)):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            n = f[:-3]
            if f.endswith(".md") and NAME_RE.fullmatch(n):
                info = read_style_file(os.path.join(d, f))
                out.append(dict(name=n, source=src, desc=info["desc"] or info["text"][:70], shadowed=n in seen))
                seen.add(n)
    return out


def picture_styles(story_lines):
    return {im["id"]: im["style"] for sc in story_scenes(story_lines) for b in sc["blocks"] for im in b["images"]}


def prefix_for(id_, root=None, engine=None):
    """The style text + one empty line to put in front of the prompt of `id_` (IMG045, IMG045_slug, CH_ALI), or '' (and one warning) when no style applies.
    A picture: its «style:» key in story.txt, else style_default. A reference (CH_, LOC_, CAR_, PROP_, GRP_): style_default."""
    story_file = os.path.join(root, "scenario", "story.txt") if root else kitcore.STORY
    root = root or kitcore.ROOT
    name = ""
    m = PICTURE_RE.match(id_ or "")
    if m:
        name = picture_styles(read_lines(story_file)).get(m.group(0), "")
    name = name or str(config(root).get("style_default") or "")
    text, why = resolve(name, root, engine)
    if not text:
        log.warning("no style for %s (%s: %s); the prompt is used without one", id_, name or "-", why)
        return ""
    return text + "\n\n"


def main(argv):
    if len(argv) > 1 and argv[1] == "list":
        for s in listing():
            print("%-24s %-10s %s%s" % (s["name"], s["source"], s["desc"], "  (hidden by the project style of the same name)" if s["shadowed"] else ""))
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

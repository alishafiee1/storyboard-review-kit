# -*- coding: utf-8 -*-
"""Picture styles: a short name -> one full style text, written at the START of every picture prompt in prompts/prompts.txt.
  python engine/tools/styles.py list            the styles you can use (project, kit, and the old single style file)
  python engine/tools/styles.py apply           write the style of every picture into its prompt block (safe to run again)
  python engine/tools/styles.py apply --dry     only report, change nothing
A picture picks its style with «style: <name>» under its [IMG###] in story.txt; no key = the old skills/image-style-skill.txt.
Where a name is looked for: <project>/styles/<name>.md, then engine/styles/<name>.md (the kit's), then (only for pictures without a key, or the name
«image-style-skill») skills/image-style-skill.txt. A missing style is only reported, never an error. The written block is
  [STYLE: name] / the style text / [/STYLE]      (right under the [REFS TO ATTACH: ...] line) and is replaced, not repeated, on the next run."""
import os, re, sys
import kitcore
from kitcore import PHEADER, read_lines, write_lines
from story import prompt_ranges, story_scenes

NAME_RE = re.compile(r"[A-Za-z0-9_-]{1,40}")
LEGACY = "image-style-skill"
REFS_LINE = re.compile(r"^\[REFS TO ATTACH:[^\]]*\]$")
OPEN_RE = re.compile(r"^\[STYLE:[^\]]*\]$")
CLOSE = "[/STYLE]"
PLACEHOLDER = "write your picture style here"


def dirs(root=None, engine=None):
    root, engine = root or kitcore.ROOT, engine or kitcore.ENGINE
    return os.path.join(root, "styles"), os.path.join(engine, "styles"), os.path.join(root, "skills", "image-style-skill.txt")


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


def read_legacy(path):
    try:
        with open(path, encoding="utf-8") as f:
            t = one_line(f.read())
    except OSError:
        return ""
    return "" if not t or t.lower().startswith(PLACEHOLDER) else t


def resolve(name, root=None, engine=None):
    """(text, source) of a style name; name '' = a picture without a key. text '' = nothing found (source says why)."""
    pdir, kdir, legacy = dirs(root, engine)
    if name and name != LEGACY:
        if not NAME_RE.fullmatch(name):
            return "", "bad name"
        for src, d in (("project", pdir), ("kit", kdir)):
            f = os.path.join(d, name + ".md")
            if os.path.isfile(f):
                t = read_style_file(f)["text"]
                return (t, src) if t else ("", src + " (empty file)")
        return "", "missing"
    t = read_legacy(legacy)
    return (t, "image-style-skill.txt") if t else ("", "no style" if not name else "missing")


def listing(root=None, engine=None):
    """[dict(name, source, desc, shadows)] project styles first, then kit styles (a kit style with the same name is shadowed), then the old file."""
    pdir, kdir, legacy = dirs(root, engine)
    out, seen = [], set()
    for src, d in (("project", pdir), ("kit", kdir)):
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            n = f[:-3]
            if f.endswith(".md") and NAME_RE.fullmatch(n):
                info = read_style_file(os.path.join(d, f))
                out.append(dict(name=n, source=src, desc=info["desc"] or info["text"][:70], shadowed=n in seen))
                seen.add(n)
    if read_legacy(legacy):
        out.append(dict(name=LEGACY, source="image-style-skill.txt", desc=read_legacy(legacy)[:70], shadowed=False))
    return out


def picture_styles(story_lines):
    return {im["id"]: im["style"] for sc in story_scenes(story_lines) for b in sc["blocks"] for im in b["images"]}


def put_style(lines, id_, name, text):
    """Write (or replace) the style block in one prompt block; True when the file lines changed."""
    s, e = prompt_ranges(lines)[id_]
    old = list(lines)
    i = next((k for k in range(s + 1, e) if OPEN_RE.fullmatch(lines[k].strip())), None)
    if i is not None:  # drop the old block (header .. footer); a header without a footer only loses its header and one text line
        j = next((k for k in range(i + 1, e) if lines[k].strip() == CLOSE), None)
        del lines[i:(j + 1 if j is not None else min(i + 2, e))]
        e = prompt_ranges(lines)[id_][1]
    at = s + 1
    first = next((k for k in range(s + 1, e) if lines[k].strip()), None)
    if first is not None and REFS_LINE.fullmatch(lines[first].strip()):
        at = first + 1
    lines[at:at] = ["[STYLE: %s]" % name, text, CLOSE]
    return lines != old


def apply(root=None, engine=None, dry=False):
    """dict(changed, same, no_prompt, missing): ids written / already right / pictures with no prompt block / {id: why} with no usable style."""
    root = root or kitcore.ROOT
    story = read_lines(os.path.join(root, "scenario", "story.txt"))
    pfile = os.path.join(root, "prompts", "prompts.txt")
    lines = read_lines(pfile)
    have = prompt_ranges(lines)
    res = dict(changed=[], same=[], no_prompt=[], missing={})
    for id_, name in picture_styles(story).items():
        if id_ not in have:
            res["no_prompt"].append(id_)
            continue
        text, src = resolve(name, root, engine)
        if not text:
            res["missing"][id_] = "%s: %s" % (name or "-", src)
            continue
        (res["changed"] if put_style(lines, id_, name or LEGACY, text) else res["same"]).append(id_)
    if res["changed"] and not dry:
        write_lines(pfile, lines)
    return res


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "list":
        for s in listing():
            print("%-24s %-22s %s%s" % (s["name"], s["source"], s["desc"], "  (hidden by the project style of the same name)" if s["shadowed"] else ""))
        return 0
    if cmd == "apply":
        r = apply(dry="--dry" in argv)
        print("%s: %d written, %d already right" % ("dry run" if "--dry" in argv else "apply", len(r["changed"]), len(r["same"])))
        if r["no_prompt"]:
            print("no prompt block yet: " + ", ".join(r["no_prompt"]))
        for k, v in r["missing"].items():
            print("no style for %s (%s)" % (k, v))
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

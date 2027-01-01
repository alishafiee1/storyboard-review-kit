# -*- coding: utf-8 -*-
"""Managed style blocks inside prompts/prompts.txt. The [REFS TO ATTACH: ...] line stays first, because readers expect it there."""
import datetime, json, os, re
import kitcore
from flowname import config

START = "[STYLE START]"
END = "[STYLE END]"
REFS = re.compile(r"\[REFS TO ATTACH:[^\]]*\]")
KEEP = 30


def extract(text, strict=False):
    """(list of stored style texts, the prompt without managed blocks). Removes the blank separator written after each block."""
    lines = (text or "").replace("\r\n", "\n").split("\n")
    out, found, i = [], [], 0
    while i < len(lines):
        if lines[i].strip() == START:
            j = i + 1
            while j < len(lines) and lines[j].strip() not in (START, END):
                j += 1
            if j < len(lines) and lines[j].strip() == END:
                found.append("\n".join(lines[i + 1:j]).strip())
                i = j + 1
                if i < len(lines) and not lines[i].strip():
                    i += 1
                continue
            if strict:
                raise ValueError("نشانهٔ شروع و پایان سبک در پرامپت ناقص است؛ آن را درست کن.")
        elif strict and lines[i].strip() == END:
            raise ValueError("نشانهٔ شروع و پایان سبک در پرامپت ناقص است؛ آن را درست کن.")
        out.append(lines[i])
        i += 1
    return found, "\n".join(out)


def parts(text):
    """(reference lines at the beginning, remaining prompt) without changing the lines themselves."""
    lines = text.split("\n")
    first = next((i for i, l in enumerate(lines) if l.strip()), None)
    if first is None:
        return lines, []
    pos = first + 1 if REFS.fullmatch(lines[first].strip()) else first
    return lines[:pos], lines[pos:]


def apply(text, style):
    """Put one style block at the start of the prompt (after the reference line); empty style removes it."""
    found, base = extract(text, strict=True)
    head, rest = parts(base)
    if not any(l.strip() for l in rest):
        return base if found else text
    if not style:
        return base if found else text
    return "\n".join(head + [START] + style.strip().split("\n") + [END, ""] + rest)


class Resolver:
    def __init__(self, root=None, story_file=None, default=None, use_default=False):
        import styles
        self.styles = styles
        same = root is None or os.path.abspath(root) == os.path.abspath(kitcore.ROOT)
        self.root = root or kitcore.ROOT
        self.story_file = story_file or (kitcore.STORY if same else os.path.join(self.root, "scenario", "story.txt"))
        self.default = default if use_default else str(config(self.root).get("style_default") or "")
        self.own = styles.picture_styles(kitcore.read_lines(self.story_file))
        self.cache = {}

    def get(self, id_):
        m = self.styles.PICTURE_RE.match(id_ or "")
        name = (self.own.get(m.group(0), "") if m else "") or self.default or ""
        if name not in self.cache:
            self.cache[name] = self.styles.resolve(name, self.root)[0]
        if not self.cache[name] and name:
            self.styles.log.warning("no style for %s (%s); the prompt is used without one", id_, name)
        return self.cache[name]


def for_save(id_, text):
    return apply(text, Resolver().get(id_))


def content(text):
    return extract(text)[1].strip()


def outgoing(id_, text, root=None, separate=False):
    """Copy/send text with exactly one style. Old prompts without a block still get the current style.
    separate=True puts the style before everything (image generation); otherwise it follows the reference line."""
    import styles
    text = text or ""
    if not text.strip():
        return text
    found, base = extract(text)
    head, rest = parts(base)
    if not any(l.strip() for l in rest):
        return base
    if found:
        style = found[0]
    else:
        style = styles.prefix_for(id_, root) if root else styles.prefix_for(id_)
    style = style.strip()
    if separate:
        return (style + "\n\n" if style else "") + base
    if not found and not style:
        return text
    if not head:
        return (style + "\n\n" if style else "") + "\n".join(rest)
    return "\n".join(head) + "\n" + (style + "\n\n" if style else "") + "\n".join(rest)


def flow_style(key, raw_prompt, root):
    import styles
    found, _ = extract(raw_prompt)
    if found:
        return found[0] + "\n\n" if found[0] else ""
    return styles.prefix_for(key, root)


def prepare(root, default):
    """New lines of prompts/prompts.txt for this default style, or None when nothing changes."""
    from story import prompt_ranges
    same = os.path.abspath(root) == os.path.abspath(kitcore.ROOT)
    path = kitcore.PROMPTS if same else os.path.join(root, "prompts", "prompts.txt")
    if not os.path.isfile(path):
        return path, None, None
    with open(path, "rb") as f:
        before = f.read()
    lines = before.decode("utf-8").replace("\r\n", "\n").split("\n")
    resolver = Resolver(root=root, default=default, use_default=True)
    changed = False
    for id_, (s, e) in reversed(list(prompt_ranges(lines).items())):
        old = "\n".join(lines[s + 1:e])
        new = apply(old, resolver.get(id_))
        if new != old:
            lines[s + 1:e] = new.split("\n")
            changed = True
    return path, (lines if changed else None), before


def record_before(root, before, default):
    """Restorable backup, a copy of the previous file and one history entry."""
    import backups, history
    bid = backups.save("پیش از تغییر سبک", root=root)
    folder = os.path.join(root, ".kit", "prompt-history")
    history.keep_out_of_git(folder)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    name = stamp + "_prompts.txt"
    history.write_bytes(os.path.join(folder, name), before)
    with open(os.path.join(folder, "history.jsonl"), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(dict(time=datetime.datetime.now().isoformat(timespec="seconds"), action="style", style=default or "",
                                before=str(config(root).get("style_default") or ""), snapshot=name, backup=bid), ensure_ascii=False) + "\n")
    old = sorted(n for n in os.listdir(folder) if n.endswith("_prompts.txt"))
    for n in old[:-KEEP]:
        os.remove(os.path.join(folder, n))
    return bid

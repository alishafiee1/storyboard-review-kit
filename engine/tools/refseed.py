# -*- coding: utf-8 -*-
"""Build reference.txt from the reference pictures / prompts (the «ساخت از پوشهٔ رفرنس‌ها» button)."""
import re
from kitcore import BOOK_RULES

LABELS = {"CH": "کاراکترها", "LOC": "مکان‌ها", "PROP": "وسیله‌ها", "STYLE": "سبک", "GRP": "گروه‌ها", "CAR": "ماشین‌ها"}
HEADER = [
    "# کتابچهٔ رفرنس‌ها: هر بخش یک دسته است و هر [نام] یک صفحه.",
    "# قالب بخش:  === ref-01 | عنوان | - ===",
    "# زیر هر [نام] خط  act: توضیح  کنار تصویر نمایش داده می‌شود.",
]
_HDR = re.compile(r"^=== ref-\d{2,3} \| (.*?) \| .*? ===$")


def _desc(prompt):
    t = re.sub(r"\s+", " ", prompt or "").strip()
    m = re.match(r".*?[.!?؟](?=\s|$)", t)
    return (m.group(0) if m else t)[:200]


def seed_refs(lines, refs):
    """Append every ref (scan_refs entries) without a marker, one section per kind. Returns the number added."""
    mk = BOOK_RULES["refs"]["marker_re"]
    have = {m.group(1) for l in lines if (m := mk.match(l.strip()))}
    kinds = {}
    for r in refs:
        if r["name"] not in have:
            kinds.setdefault(r["kind"], []).append(r)
    if not lines:
        lines += HEADER
    added = 0
    for kind, rs in kinds.items():
        heads = [i for i, l in enumerate(lines) if _HDR.match(l)]
        at = next((k for k, i in enumerate(heads) if _HDR.match(lines[i]).group(1).endswith(f"({kind})")), None)
        block = []
        for r in rs:
            block.append(f"[{r['name']}]")
            d = _desc(r.get("prompt"))
            if d:
                block.append(f"act: {d}")
            block.append("")
            added += 1
        if at is None:
            nums = [int(re.search(r"ref-(\d+)", lines[i]).group(1)) for i in heads]
            while lines and not lines[-1].strip():
                lines.pop()
            lines += [""] + [f"=== ref-%02d | {LABELS.get(kind, kind)} ({kind}) | - ===" % (max(nums or [0]) + 1)] + block
        else:
            e = heads[at + 1] if at + 1 < len(heads) else len(lines)
            while e > heads[at] + 1 and not lines[e - 1].strip():
                e -= 1
            lines[e:e] = [""] + block[:-1] + ([""] if e < len(lines) else [])
    while lines and not lines[-1].strip():
        lines.pop()
    return added

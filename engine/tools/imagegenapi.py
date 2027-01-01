# -*- coding: utf-8 -*-
"""«ساخت تصویر» endpoints (registered by api.py importing this module; the two GETs are called from serve.py):
POST /api/imagegen/start {ids, provider?, count_only?} · GET /api/imagegen/providers · GET /api/imagegen/status"""
import re
import imagegen
import kitcore
import styles
import promptstyle
from api import route
from edits import image_range
from flowname import config
from kitcore import read_lines
from story import parse_prompts


def providers():
    out = imagegen.list()
    for o in out:
        p = imagegen.PROVIDERS[o["name"]]
        o["cost_per_image"] = p.cost_per_image() if hasattr(p, "cost_per_image") else 0.0
        if o["name"] == "flow":
            o["cost_note"] = "با حساب Flow"
    return {"providers": out, "default": default_name()}


def default_name():
    n = config().get("image_provider")
    return n if n in imagegen.PROVIDERS else "flow"


def status(name=None):
    return imagegen.get(name or default_name()).status()


def build_items(ids):
    """items [{id, output_name, prompt, refs}] for the ids that have a prompt, and the ids that have none. The output name is the key of
    the prompt in prompts.txt (IMG045_slug), as Flow expects it."""
    if not isinstance(ids, list) or not ids or not all(re.fullmatch(r"IMG\d{3,4}", str(i)) for i in ids):
        raise ValueError("شناسهٔ تصویر نامعتبر است")
    ids = list(dict.fromkeys(str(i) for i in ids))
    lines = read_lines(kitcore.STORY)
    for i in ids:
        if image_range(lines, i)[0] == "scene-00":
            raise ValueError("تامبنیل ساخته نمی‌شود")
    prompts = parse_prompts()
    items, missing = [], []
    for i in ids:
        key = next((k for k in prompts if k == i or k.startswith(i + "_")), None)
        if not key or not prompts[key]["prompt"].strip():
            missing.append(i)
            continue
        items.append(dict(id=i, output_name=key, prompt=promptstyle.outgoing(i, prompts[key]["prompt"], separate=True), refs=prompts[key]["refs"]))
    return items, missing


@route("/api/imagegen/start")
def start(d):
    items, missing = build_items(d.get("ids"))
    if d.get("count_only"):
        p = imagegen.get(d.get("provider") or default_name())
        c = p.cost_per_image() if hasattr(p, "cost_per_image") else 0.0
        return dict(count=len(items), missing_prompt=missing, est_usd=round(len(items) * c, 4), provider=p.name, label=p.label)
    if not items:
        raise ValueError("هیچ‌کدام از تصویرهای انتخاب‌شده پرامپت ندارد")
    p = imagegen.get(d.get("provider") or default_name())
    ok, note = p.ready(kitcore.ROOT)
    if not ok:
        raise ValueError("%s آماده نیست: %s" % (p.label, note))
    p.start(kitcore.ROOT, items)
    return dict(ok=True, provider=p.name, count=len(items))

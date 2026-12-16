# -*- coding: utf-8 -*-
"""The effect catalog (engine/fx/catalog.json) generated from the META of every effect file, and the styles (engine/fx/styles/*.json).
  python engine/tools/fx/catalog.py --write      regenerate engine/fx/catalog.json (a test fails when the committed file differs from META)
  python engine/tools/fx/catalog.py              print it"""
import json, os, sys

if __name__ == "__main__":  # run as a script: this folder is on sys.path first and its media.py / xml.py would hide the engine's modules
    _here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [os.path.dirname(_here)] + [p for p in sys.path if os.path.abspath(p or ".") != _here]

from fx import base, registry  # noqa: E402

ENGINE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # engine/ (or the project root in the old layout)
CATALOG_PATH = os.path.join(ENGINE_DIR, "fx", "catalog.json")
STYLES_DIR = os.path.join(ENGINE_DIR, "fx", "styles")
NAMES_FA = {"light_color": "نور و رنگ", "motion": "حرکت دوربین", "particles": "ذرات", "transition": "گذار", "texture": "بافت", "text": "متن و برچسب"}


def entry(mod):
    m = mod.META
    return dict(id=m["id"], category=m["category"], type=m["type"], kind=base.kind_of(mod), title_fa=m["title_fa"], title_en=m["title_en"],
                backend=m["backend"], fallback=m["fallback"], params=m["params"], sample=m["sample"])


def build():
    """The catalog as a dict, built from META (never from the json file)."""
    effects = [entry(registry.load()[i]) for i in sorted(registry.load())]
    return {"v": 1, "categories": [{"id": c, "title_fa": NAMES_FA[c]} for c in base.CATEGORIES], "effects": effects}


def by_id(cat=None):
    """{effect id: entry}: what scene.validate() checks a scene against."""
    return {e["id"]: e for e in (cat or build())["effects"]}


def render_text(cat=None):
    return json.dumps(cat or build(), ensure_ascii=False, indent=2) + "\n"


def write(path=CATALOG_PATH):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(render_text())
    return path


def styles():
    """{style id: style dict} from engine/fx/styles/*.json."""
    out = {}
    if os.path.isdir(STYLES_DIR):
        for f in sorted(os.listdir(STYLES_DIR)):
            if f.endswith(".json"):
                with open(os.path.join(STYLES_DIR, f), encoding="utf-8") as fh:
                    s = json.load(fh)
                out[s["id"]] = s
    return out


def validate_style(style, cat=None):
    """Raise ValueError (naming the field) when a style refers to an unknown effect or a bad parameter."""
    cat = cat or by_id()
    for k in ("id", "title_fa", "title_en", "defaults", "transition_default", "avoid"):
        if k not in style:
            raise ValueError("style.%s: missing" % k)
    v = style.get("version")
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise ValueError("style.version: must be an integer >= 1")
    if style.get("status") not in ("active", "retired"):
        raise ValueError("style.status: must be 'active' or 'retired'")
    rules = style.get("rules")
    if rules is not None and (not isinstance(rules, str) or not rules.endswith(".md")
                              or not os.path.isfile(os.path.join(STYLES_DIR, rules))):
        raise ValueError("style.rules: %r is not an existing .md file next to the style" % (rules,))
    sample = style.get("sample")
    if sample is not None and (not isinstance(sample, str) or not sample.strip()):
        raise ValueError("style.sample: must be a video path")
    for i, d in enumerate(style["defaults"]):
        e = cat.get(d.get("effect"))
        if e is None or e["category"] == "transition":
            raise ValueError("style.defaults[%d].effect: unknown effect %r" % (i, d.get("effect")))
        for name, v in (d.get("params") or {}).items():
            if name not in e["params"] or base.check_param(name, e["params"][name], v):
                raise ValueError("style.defaults[%d].params.%s: not valid for %s" % (i, name, e["id"]))
    t = style["transition_default"]
    if t and (t not in cat or cat[t]["category"] != "transition"):
        raise ValueError("style.transition_default: %r is not a transition" % t)
    for a in style["avoid"]:
        if a not in cat:
            raise ValueError("style.avoid: unknown effect %r" % a)


if __name__ == "__main__":
    if "--write" in sys.argv:
        print("written:", write())
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(render_text())
